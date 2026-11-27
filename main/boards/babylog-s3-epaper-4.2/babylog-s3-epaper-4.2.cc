#include <driver/gpio.h>
#include <driver/i2c_master.h>
#include <esp_adc/adc_cali.h>
#include <esp_adc/adc_cali_scheme.h>
#include <esp_adc/adc_oneshot.h>
#include <esp_log.h>
#include <esp_sleep.h>
#include <esp_timer.h>
#include <sys/time.h>
#include <time.h>

#include <memory>

#include "application.h"
#include "board.h"
#include "board_power_bsp.h"
#include "boards/common/i2c_bus_lock.h"
#include "boards/babylog/babylog_nfc.h"
#include "button.h"
#include "charge_status.h"
#include "codecs/es8311_audio_codec.h"
#include "config.h"
#include "custom_lcd_display.h"
#include "network_interface.h"
#include "rtc_pcf8563.h"

namespace {

constexpr char kTag[] = "BabyLogFtBoard";
constexpr uint16_t kNavLongPressMs = 1000;
// Idle time before the screensaver activates.
constexpr int64_t kScreensaverTimeoutMs = 60 * 1000;

class NullNetworkInterface : public NetworkInterface {
public:
    std::unique_ptr<Http> CreateHttp(int connect_id = -1) override {
        (void)connect_id;
        return nullptr;
    }

    std::unique_ptr<Tcp> CreateTcp(int connect_id = -1) override {
        (void)connect_id;
        return nullptr;
    }

    std::unique_ptr<Tcp> CreateSsl(int connect_id = -1) override {
        (void)connect_id;
        return nullptr;
    }

    std::unique_ptr<Udp> CreateUdp(int connect_id = -1) override {
        (void)connect_id;
        return nullptr;
    }

    std::unique_ptr<Mqtt> CreateMqtt(int connect_id = -1) override {
        (void)connect_id;
        return nullptr;
    }

    std::unique_ptr<WebSocket> CreateWebSocket(int connect_id = -1) override {
        (void)connect_id;
        return nullptr;
    }
};

class CustomBoard : public Board {
public:
    CustomBoard()
        : up_button_(TODO_UP_BUTTON_GPIO, false, kNavLongPressMs),
          down_button_(TODO_DOWN_BUTTON_GPIO, false, kNavLongPressMs),
          confirm_button_(BOOT_BUTTON_GPIO, false, kNavLongPressMs) {
        InitializePower();
        InitializeI2c();
        InitializeRtc();
        InitializeNfc();
        InitializeChargeStatus();
        InitializeLcdDisplay();
        InitializeButtons();
        StartTimeUpdateTimer();
    }

    std::string GetBoardType() override {
        return "babylog-s3-epaper-4.2";
    }

    AudioCodec* GetAudioCodec() override {
        static Es8311AudioCodec codec(i2c_bus_,
                                      I2C_NUM_0,
                                      AUDIO_INPUT_SAMPLE_RATE,
                                      AUDIO_OUTPUT_SAMPLE_RATE,
                                      AUDIO_I2S_GPIO_MCLK,
                                      AUDIO_I2S_GPIO_BCLK,
                                      AUDIO_I2S_GPIO_WS,
                                      AUDIO_I2S_GPIO_DOUT,
                                      AUDIO_I2S_GPIO_DIN,
                                      AUDIO_CODEC_PA_PIN,
                                      AUDIO_CODEC_ES8311_ADDR);
        return &codec;
    }

    Display* GetDisplay() override {
        return display_;
    }

    NetworkInterface* GetNetwork() override {
        return &network_;
    }

    void StartNetwork() override {
    }

    void EnterNormalFlow() override {
        if (display_ == nullptr) {
            return;
        }
        const UiPageId initial = Application::GetInstance().IsFirstBoot()
                                     ? UiPageId::Welcome
                                     : UiPageId::BabyLog;
        display_->SwitchPage(initial);
        display_->RequestUrgentRefresh();
    }

    const char* GetNetworkStateIcon() override {
        return nullptr;
    }

    bool GetBatteryLevel(int& level, bool& charging, bool& discharging) override {
        ChargeStatus::Snapshot snapshot = charge_status_.Get();
        charging = snapshot.charging;
        discharging = !snapshot.power_present;

        uint16_t voltage_mv = 0;
        uint8_t percent = 0;
        const bool ok = ReadBatteryStatus(voltage_mv, percent);
        level = static_cast<int>(percent);
        return ok;
    }

    void SetPowerSaveLevel(PowerSaveLevel level) override {
        (void)level;
    }

    std::string GetBoardJson() override {
        return R"({"type":"babylog-s3-epaper-4.2","mode":"babylog"})";
    }

    std::string GetDeviceStatusJson() override {
        return R"({"mode":"babylog"})";
    }

    RtcPcf8563* GetRtc() {
        return rtc_.get();
    }

    void SyncRtcFromSystem() override {
        if (!rtc_) return;
        time_t now = time(nullptr);
        tm local_tm = {};
        localtime_r(&now, &local_tm);
        rtc_->SetTime(local_tm);
        ESP_LOGI(kTag, "RTC synced from system: %04d-%02d-%02d %02d:%02d:%02d",
                 local_tm.tm_year + 1900, local_tm.tm_mon + 1, local_tm.tm_mday,
                 local_tm.tm_hour, local_tm.tm_min, local_tm.tm_sec);
    }

    BabyLogNfc* GetNfc() {
        return nfc_.get();
    }

    ChargeStatus::Snapshot GetChargeSnapshot() const {
        return charge_status_.Get();
    }

private:
    static int64_t GetNowMs() {
        return esp_timer_get_time() / 1000;
    }

    void MarkUserInput() {
        last_user_input_ms_ = GetNowMs();
        ScheduleScreensaverCheck();
    }

    // Any key press leaves the screensaver and returns to the main page. The
    // guard suppresses the click/long-press action that follows the same key
    // press, so waking up does not also scroll or open Settings.
    bool WakeFromScreensaver() {
        if (display_ == nullptr || display_->GetActivePageId() != UiPageId::Screensaver) {
            return false;
        }
        display_->SwitchPage(UiPageId::BabyLog);
        display_->RequestUrgentRefresh();
        screensaver_wake_guard_until_ms_ = GetNowMs() + kNavLongPressMs + 300;
        // Restart a station suspended by the screensaver (posted; runs on
        // the internal-stack dispatcher after any pending suspend job).
        Application::GetInstance().OnScreensaverWake();
        return true;
    }

    bool IgnoreInputAfterScreensaverWake() const {
        return GetNowMs() < screensaver_wake_guard_until_ms_;
    }

    bool ShouldEnterScreensaver(int64_t now_ms) const {
        if (display_ == nullptr || power_off_pending_) {
            return false;
        }
        const UiPageId active = display_->GetActivePageId();
        return active != UiPageId::Welcome &&
               active != UiPageId::Screensaver &&
               now_ms - last_user_input_ms_ >= kScreensaverTimeoutMs;
    }

    void InitializePower() {
        power_ = std::make_unique<BoardPowerBsp>(EPD_PWR_PIN,
                                                 Audio_PWR_PIN,
                                                 Audio_AMP_PIN,
                                                 VBAT_PWR_PIN,
                                                 &charge_status_);
        power_->VbatPowerOn();
        power_->PowerAudioOn();
        power_->PowerEpdOn();
        while (!gpio_get_level(VBAT_PWR_GPIO)) {
            vTaskDelay(pdMS_TO_TICKS(10));
        }
    }

    void InitializeI2c() {
        ScopedI2cBusLock bus_lock("CustomBoard::InitializeI2c");
        ESP_ERROR_CHECK(bus_lock.status());

        i2c_master_bus_config_t i2c_bus_cfg = {};
        i2c_bus_cfg.i2c_port = static_cast<i2c_port_t>(0);
        i2c_bus_cfg.sda_io_num = AUDIO_CODEC_I2C_SDA_PIN;
        i2c_bus_cfg.scl_io_num = AUDIO_CODEC_I2C_SCL_PIN;
        i2c_bus_cfg.clk_source = I2C_CLK_SRC_DEFAULT;
        i2c_bus_cfg.glitch_ignore_cnt = 7;
        i2c_bus_cfg.intr_priority = 0;
        i2c_bus_cfg.trans_queue_depth = 0;
        i2c_bus_cfg.flags.enable_internal_pullup = 1;
        ESP_ERROR_CHECK(i2c_new_master_bus(&i2c_bus_cfg, &i2c_bus_));
    }

    void InitializeRtc() {
        rtc_ = std::make_unique<RtcPcf8563>(i2c_bus_, RTC_I2C_ADDR);
        if (!rtc_->Init(RTC_INT_GPIO)) {
            ESP_LOGW(kTag, "RTC init failed");
            return;
        }

        // Set timezone to Pacific (handles DST automatically)
        setenv("TZ", "PST8PDT,M3.2.0,M11.1.0", 1);
        tzset();

        // Read RTC time
        tm rtc_time = {};
        rtc_->GetTime(rtc_time);

        // If RTC year is invalid (< 2025), or time is off by >1 hour from build time,
        // set it from build time (__DATE__/__TIME__ are in local time)
        {
            const char* months = "JanFebMarAprMayJunJulAugSepOctNovDec";
            char mon_str[4] = {0};
            int day, year, hour, min, sec;
            sscanf(__DATE__, "%3s %d %d", mon_str, &day, &year);
            sscanf(__TIME__, "%d:%d:%d", &hour, &min, &sec);
            const char* p = strstr(months, mon_str);
            int mon = p ? (p - months) / 3 : 0;

            tm build_time = {};
            build_time.tm_year = year - 1900;
            build_time.tm_mon = mon;
            build_time.tm_mday = day;
            build_time.tm_hour = hour;
            build_time.tm_min = min;
            build_time.tm_sec = sec;
            build_time.tm_isdst = -1;

            time_t build_epoch = mktime(&build_time);
            time_t rtc_epoch = mktime(&rtc_time);
            bool needs_set = (rtc_time.tm_year + 1900 < 2025) ||
                             (difftime(build_epoch, rtc_epoch) > 3600) ||
                             (difftime(rtc_epoch, build_epoch) > 3600);
            if (needs_set) {
                ESP_LOGW(kTag, "RTC time invalid or stale, setting from build time");
                rtc_->SetTime(build_time);
                rtc_time = build_time;
            }
        }

        // Sync system clock from RTC
        // RTC stores local time, convert to UTC for settimeofday
        time_t local_epoch = mktime(&rtc_time);
        // mktime treats tm as local time, so local_epoch is UTC seconds
        struct timeval tv = { .tv_sec = (long)local_epoch, .tv_usec = 0 };
        settimeofday(&tv, nullptr);
        ESP_LOGI(kTag, "System clock synced from RTC: %04d-%02d-%02d %02d:%02d:%02d",
                 rtc_time.tm_year + 1900, rtc_time.tm_mon + 1, rtc_time.tm_mday,
                 rtc_time.tm_hour, rtc_time.tm_min, rtc_time.tm_sec);
    }

    void InitializeNfc() {
        nfc_ = std::make_unique<BabyLogNfc>(i2c_bus_,
                                            NFC_I2C_ADDR,
                                            NFC_PWR_GPIO,
                                            NFC_FD_GPIO,
                                            NFC_FD_ACTIVE_LEVEL);
        if (!nfc_->Init()) {
            ESP_LOGW(kTag, "NFC init failed");
            nfc_.reset();
        }
    }

    void InitializeChargeStatus() {
        charge_status_.Init(CHARGE_DETECT_GPIO, CHARGE_FULL_GPIO, GetNowMs());
    }

    void InitializeLcdDisplay() {
        custom_lcd_spi_t lcd_spi_data = {};
        lcd_spi_data.cs = EPD_CS_PIN;
        lcd_spi_data.dc = EPD_DC_PIN;
        lcd_spi_data.rst = EPD_RST_PIN;
        lcd_spi_data.busy = EPD_BUSY_PIN;
        lcd_spi_data.mosi = EPD_MOSI_PIN;
        lcd_spi_data.scl = EPD_SCK_PIN;
        lcd_spi_data.power = EPD_PWR_PIN;
        lcd_spi_data.spi_host = EPD_SPI_NUM;
        lcd_spi_data.buffer_len = ((EXAMPLE_LCD_WIDTH + 7) / 8) * EXAMPLE_LCD_HEIGHT;
        display_ = new CustomLcdDisplay(nullptr,
                                        nullptr,
                                        EXAMPLE_LCD_WIDTH,
                                        EXAMPLE_LCD_HEIGHT,
                                        DISPLAY_OFFSET_X,
                                        DISPLAY_OFFSET_Y,
                                        DISPLAY_MIRROR_X,
                                        DISPLAY_MIRROR_Y,
                                        DISPLAY_SWAP_XY,
                                        lcd_spi_data);
    }

    void InitializeButtons() {
        up_button_.OnPressDown([this]() {
            MarkUserInput();
            if (WakeFromScreensaver()) {
                return;
            }
            if (power_off_pending_) {
                CancelPowerOff();
                return;
            }
            DispatchButtonEvent(UiPageEventType::NavUp);
        });

        // Long-press UP opens/closes the Settings menu (toggles between the
        // BabyLog page and the Settings page).
        up_button_.OnLongPress([this]() {
            if (IgnoreInputAfterScreensaverWake()) {
                return;
            }
            if (display_ == nullptr) {
                return;
            }
            const UiPageId active = display_->GetActivePageId();
            // Don't allow Settings access during first-boot Welcome wizard.
            if (active == UiPageId::Welcome) {
                return;
            }
            const UiPageId next = (active == UiPageId::Settings) ? UiPageId::BabyLog
                                                                 : UiPageId::Settings;
            display_->SwitchPage(next);
            display_->RequestUrgentRefresh();
        });

        down_button_.OnPressDown([this]() {
            MarkUserInput();
            if (WakeFromScreensaver()) {
                return;
            }
            if (power_off_pending_) {
                CancelPowerOff();
                return;
            }
            DispatchButtonEvent(UiPageEventType::NavDown);
        });

        // Long-press DOWN shows the power-off confirmation overlay.
        // Press BOOT (HOME) to confirm, or any other button to cancel.
        down_button_.OnLongPress([this]() {
            if (IgnoreInputAfterScreensaverWake()) {
                return;
            }
            if (display_ != nullptr && display_->GetActivePageId() == UiPageId::Welcome) {
                return;
            }
            ShowPowerOffConfirm();
        });

        // Short click confirm: confirm/activate the selected BabyLog column,
        // or activate the selected Settings item. If a Settings item requested
        // a "back" navigation, switch to the BabyLog page.
        // If a power-off confirmation is pending, BOOT confirms power-off.
        confirm_button_.OnClick([this]() {
            if (IgnoreInputAfterScreensaverWake()) {
                return;
            }
            if (power_off_pending_) {
                DoPowerOff();
                return;
            }
            DispatchButtonEvent(UiPageEventType::ConfirmClick);
            if (display_ != nullptr && display_->ConsumeActivePageBackRequest()) {
                display_->SwitchPage(UiPageId::BabyLog);
                display_->RequestUrgentRefresh();
            }
        });

        // Long-press confirm (BOOT): start push-to-talk voice input. The
        // recognizer runs until it detects a command (or times out after 12s),
        // then auto-stops — no need to hold the button while speaking.
        confirm_button_.OnLongPress([this]() {
            if (IgnoreInputAfterScreensaverWake()) {
                return;
            }
            if (display_ != nullptr && display_->GetActivePageId() == UiPageId::Welcome) {
                return;
            }
            Application::GetInstance().StartListening();
        });

        // LED: on while BOOT is held, off when released (only when not charging).
        confirm_button_.OnPressDown([this]() {
            MarkUserInput();
            if (WakeFromScreensaver()) {
                return;
            }
            ESP_LOGI(kTag, "BOOT pressed → LED on");
            if (power_) power_->SetButtonLed(true);
        });
        confirm_button_.OnPressUp([this]() {
            ESP_LOGI(kTag, "BOOT released → LED off");
            if (power_) power_->SetButtonLed(false);
        });
    }

    // Forward a button event to the active page and trigger an e-paper refresh.
    void DispatchButtonEvent(UiPageEventType type) {
        if (display_ == nullptr) {
            return;
        }
        UiPageEvent event;
        event.type = type;
        display_->DispatchPageEvent(event, /*only_active=*/true);
        display_->RequestUrgentRefresh();
    }

    static void TimeUpdateCallback(void *arg) {
        CustomBoard *self = static_cast<CustomBoard *>(arg);
        if (self->display_ == nullptr) {
            return;
        }

        UiPageEvent event;
        event.type = UiPageEventType::TimeTick;
        self->display_->DispatchPageEvent(event, /*only_active=*/true);
        // The Welcome page may request navigation to BabyLog after WiFi
        // connects or setup completes during a TimeTick. No key press is
        // involved, so restart the idle countdown from this moment.
        if (self->display_->ConsumeActivePageBackRequest()) {
            self->display_->SwitchPage(UiPageId::BabyLog);
            self->MarkUserInput();
        }
        self->display_->RequestUrgentRefresh();
    }

    // (Re)arm the one-shot timer that enters the screensaver exactly one
    // timeout after the most recent user input. A periodic timer would wake
    // the chip every second; the one-shot costs nothing between key presses.
    void ScheduleScreensaverCheck() {
        if (screensaver_timer_ == nullptr) {
            return;
        }
        (void)esp_timer_stop(screensaver_timer_);
        if (esp_timer_start_once(screensaver_timer_, kScreensaverTimeoutMs * 1000) ==
            ESP_ERR_INVALID_STATE) {
            // Rare race with another task's MarkUserInput: it re-armed the
            // timer between our stop and start. Re-arm once for this input.
            (void)esp_timer_stop(screensaver_timer_);
            (void)esp_timer_start_once(screensaver_timer_, kScreensaverTimeoutMs * 1000);
        }
    }

    static void ScreensaverCallback(void *arg) {
        CustomBoard *self = static_cast<CustomBoard *>(arg);
        if (self->ShouldEnterScreensaver(GetNowMs())) {
            self->display_->SwitchPage(UiPageId::Screensaver);
            self->display_->RequestUrgentRefresh();
            // Suspend Wi-Fi (and release the speech models) when running on
            // battery to maximize standby time; USB-docked keeps everything
            // alive. Runs on the esp_timer task, so it only posts a job.
            const bool on_battery = !self->charge_status_.Get().power_present;
            Application::GetInstance().OnScreensaverEntered(on_battery);
        }
    }

    void StartTimeUpdateTimer() {
        last_user_input_ms_ = GetNowMs();

        esp_timer_create_args_t timer_args = {};
        timer_args.callback = &TimeUpdateCallback;
        timer_args.arg = this;
        timer_args.name = "time_update";
        ESP_ERROR_CHECK(esp_timer_create(&timer_args, &time_update_timer_));
        // Page time labels update once a minute.
        ESP_ERROR_CHECK(esp_timer_start_periodic(time_update_timer_, 60 * 1000 * 1000));

        esp_timer_create_args_t screensaver_args = {};
        screensaver_args.callback = &ScreensaverCallback;
        screensaver_args.arg = this;
        screensaver_args.name = "screensaver";
        ESP_ERROR_CHECK(esp_timer_create(&screensaver_args, &screensaver_timer_));
        ScheduleScreensaverCheck();
    }

    uint16_t ReadBatteryVoltage() {
        static bool initialized = false;
        static adc_oneshot_unit_handle_t adc_handle = nullptr;
        static adc_cali_handle_t cali_handle = nullptr;

        if (!initialized) {
            adc_oneshot_unit_init_cfg_t init_config = {
                .unit_id = ADC_UNIT_1,
                .ulp_mode = ADC_ULP_MODE_DISABLE,
            };
            if (adc_oneshot_new_unit(&init_config, &adc_handle) != ESP_OK) return 0;

            adc_oneshot_chan_cfg_t ch_config = {
                .atten = ADC_ATTEN_DB_12,
                .bitwidth = ADC_BITWIDTH_12,
            };
            if (adc_oneshot_config_channel(adc_handle, ADC_CHANNEL_3, &ch_config) != ESP_OK) return 0;

            adc_cali_curve_fitting_config_t cali_config = {
                .unit_id = ADC_UNIT_1,
                .chan = ADC_CHANNEL_3,
                .atten = ADC_ATTEN_DB_12,
                .bitwidth = ADC_BITWIDTH_12,
            };
            if (adc_cali_create_scheme_curve_fitting(&cali_config, &cali_handle) == ESP_OK) {
                initialized = true;
            }
        }

        if (!initialized) {
            return 0;
        }

        int raw_value = 0;
        int raw_voltage = 0;
        // Use non-fatal error checking — ADC reads can fail under PM light sleep
        if (adc_oneshot_read(adc_handle, ADC_CHANNEL_3, &raw_value) != ESP_OK) return 0;
        if (adc_cali_raw_to_voltage(cali_handle, raw_value, &raw_voltage) != ESP_OK) return 0;
        return static_cast<uint16_t>(raw_voltage * 2);
    }

    bool ReadBatteryStatus(uint16_t& voltage_mv, uint8_t& percent) {
        int voltage_sum = 0;
        int valid_reads = 0;
        for (int i = 0; i < 10; ++i) {
            uint16_t v = ReadBatteryVoltage();
            if (v > 0) {
                voltage_sum += v;
                ++valid_reads;
            }
        }

        if (valid_reads == 0) {
            voltage_mv = 0;
            percent = 0;
            return false;
        }

        const int average_voltage = voltage_sum / valid_reads;
        if (average_voltage <= 0) {
            voltage_mv = 0;
            percent = 0;
            return false;
        }

        int computed_percent =
            (-1 * average_voltage * average_voltage + 9016 * average_voltage - 19189000) / 10000;
        computed_percent = computed_percent > 100 ? 100 : (computed_percent < 0 ? 0 : computed_percent);

        voltage_mv = static_cast<uint16_t>(average_voltage);
        percent = static_cast<uint8_t>(computed_percent);
        return true;
    }

    NullNetworkInterface network_;
    CustomLcdDisplay* display_ = nullptr;
    std::unique_ptr<BoardPowerBsp> power_;
    i2c_master_bus_handle_t i2c_bus_ = nullptr;
    std::unique_ptr<RtcPcf8563> rtc_;
    std::unique_ptr<BabyLogNfc> nfc_;
    ChargeStatus charge_status_;
    Button up_button_;
    Button down_button_;
    Button confirm_button_;
    esp_timer_handle_t time_update_timer_ = nullptr;
    esp_timer_handle_t screensaver_timer_ = nullptr;
    bool power_off_pending_ = false;
    int64_t last_user_input_ms_ = 0;
    int64_t screensaver_wake_guard_until_ms_ = 0;

    void ShowPowerOffConfirm() {
        power_off_pending_ = true;
        const bool is_chinese =
            Application::GetInstance().GetLanguage().find("zh") != std::string::npos;
        const char* msg = is_chinese
            ? "请按HOME键确认关机"
            : "Please press HOME to turn off";
        if (display_ != nullptr) {
            // Center the text on the 400x300 e-paper display.
            Display::TextItem item;
            item.content = msg;
            item.x = 40;
            item.y = 140;
            item.size = 24;
            display_->DrawTexts({item}, /*clear=*/true);
        }
    }

    void CancelPowerOff() {
        if (!power_off_pending_) {
            return;
        }
        power_off_pending_ = false;
        // Re-render the active page to restore the screen.
        if (display_ != nullptr) {
            const UiPageId active = display_->GetActivePageId();
            display_->SwitchPage(active);
            display_->RequestUrgentRefresh();
        }
    }

    void DoPowerOff() {
        power_off_pending_ = false;
        ESP_LOGI(kTag, "Powering off...");
        // Clear the screen to white before cutting power so no ghost image
        // remains on the e-paper while the device is off.
        if (display_ != nullptr) {
            display_->DrawTexts({}, /*clear=*/true);
            // Wait for the refresh to finish before powering off.
            vTaskDelay(pdMS_TO_TICKS(2000));
        }

        // Check if USB/external power is present. If the device is on battery
        // only, cutting VBAT kills the ESP32 — gpio_hold_en must NOT be used
        // because the RTC domain can survive briefly on decoupling caps and
        // hold GPIO17 LOW, preventing the hardware power button from
        // re-enabling VBAT on the next boot.
        const bool usb_powered = charge_status_.Get().power_present;
        ESP_LOGI(kTag, "Power off: usb_powered=%d", usb_powered);

        // Cut VBAT power (GPIO17 LOW).
        gpio_hold_dis((gpio_num_t)VBAT_PWR_PIN);
        gpio_set_level((gpio_num_t)VBAT_PWR_PIN, 0);

        if (usb_powered) {
            // ESP32 stays alive — hold GPIO17 LOW and enter deep sleep with
            // GPIO18 (DOWN / power button) as the ext0 wake source. Pressing
            // DOWN reboots the chip → InitializePower() → VbatPowerOn().
            gpio_hold_en((gpio_num_t)VBAT_PWR_PIN);
            esp_sleep_enable_ext0_wakeup(VBAT_PWR_GPIO, 0);  // Wake on LOW
            esp_deep_sleep_start();
        } else {
            // Battery-only: the ESP32 will lose power within milliseconds.
            // Do NOT enable gpio_hold — the hardware power button (GPIO18)
            // will re-enable VBAT, and InitializePower() will latch it HIGH.
            // Loop here in case the ESP32 survives longer than expected
            // (decoupling caps); keep GPIO17 LOW until power is gone.
            for (;;) {
                gpio_set_level((gpio_num_t)VBAT_PWR_PIN, 0);
                vTaskDelay(pdMS_TO_TICKS(10));
            }
        }
    }
};

}  // namespace

DECLARE_BOARD(CustomBoard);

extern "C" void BoardOnNetworkConnected() {
}

extern "C" void BoardOnNetworkDisconnected() {
}

extern "C" RtcPcf8563* BabyLogGetRtc() {
    auto& board = static_cast<CustomBoard&>(Board::GetInstance());
    return board.GetRtc();
}

extern "C" ChargeStatus::Snapshot BabyLogGetChargeSnapshot() {
    auto& board = static_cast<CustomBoard&>(Board::GetInstance());
    return board.GetChargeSnapshot();
}

extern "C" BabyLogNfc* BabyLogGetNfc() {
    auto& board = static_cast<CustomBoard&>(Board::GetInstance());
    return board.GetNfc();
}

extern "C" bool BabyLogGetBatteryLevel(int* level, bool* charging, bool* discharging) {
    auto& board = static_cast<CustomBoard&>(Board::GetInstance());
    int lvl = 0;
    bool chg = false, dis = false;
    bool ok = board.GetBatteryLevel(lvl, chg, dis);
    if (level) *level = lvl;
    if (charging) *charging = chg;
    if (discharging) *discharging = dis;
    return ok;
}

// Safe battery percent read for non-LVGL tasks (PowerLedTask on core 0).
// Returns 0-100, or 255 if read failed.
// Uses its own static ADC handle — does NOT call Board::GetInstance() to avoid
// potential issues with singleton access from the LED task.
extern "C" uint8_t BabyLogReadBatteryPercent(void) {
    static adc_oneshot_unit_handle_t adc_handle = nullptr;
    static adc_cali_handle_t cali_handle = nullptr;
    static bool initialized = false;

    if (!initialized) {
        adc_oneshot_unit_init_cfg_t init_config = {
            .unit_id = ADC_UNIT_1,
            .ulp_mode = ADC_ULP_MODE_DISABLE,
        };
        if (adc_oneshot_new_unit(&init_config, &adc_handle) != ESP_OK) return 255;

        adc_oneshot_chan_cfg_t ch_config = {
            .atten = ADC_ATTEN_DB_12,
            .bitwidth = ADC_BITWIDTH_12,
        };
        if (adc_oneshot_config_channel(adc_handle, ADC_CHANNEL_3, &ch_config) != ESP_OK) return 255;

        adc_cali_curve_fitting_config_t cali_config = {
            .unit_id = ADC_UNIT_1,
            .chan = ADC_CHANNEL_3,
            .atten = ADC_ATTEN_DB_12,
            .bitwidth = ADC_BITWIDTH_12,
        };
        if (adc_cali_create_scheme_curve_fitting(&cali_config, &cali_handle) != ESP_OK) return 255;
        initialized = true;
    }

    int voltage_sum = 0;
    int valid_reads = 0;
    for (int i = 0; i < 10; ++i) {
        int raw_value = 0;
        int raw_voltage = 0;
        if (adc_oneshot_read(adc_handle, ADC_CHANNEL_3, &raw_value) == ESP_OK &&
            adc_cali_raw_to_voltage(cali_handle, raw_value, &raw_voltage) == ESP_OK) {
            voltage_sum += raw_voltage * 2;
            ++valid_reads;
        }
    }

    if (valid_reads == 0) return 255;

    int avg_voltage = voltage_sum / valid_reads;
    if (avg_voltage <= 0) return 255;

    int pct = (-1 * avg_voltage * avg_voltage + 9016 * avg_voltage - 19189000) / 10000;
    if (pct > 100) pct = 100;
    if (pct < 0) pct = 0;
    return static_cast<uint8_t>(pct);
}

#include <driver/gpio.h>
#include <driver/i2c_master.h>
#include <esp_log.h>
#include <esp_timer.h>
#include <sys/time.h>
#include <time.h>

#include <memory>

#include "application.h"
#include "board.h"
#include "axp2101.h"
#include "boards/common/i2c_bus_lock.h"
#include "button.h"
#include "charge_status.h"
#include "codecs/es8311_audio_codec.h"
#include "config.h"
#include "custom_lcd_display.h"
#include "network_interface.h"
#include "rtc_pcf85063.h"
#include "display/pages/babylog/babylog_header_cache.h"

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

class Pmic : public Axp2101 {
public:
    Pmic(i2c_master_bus_handle_t i2c_bus, uint8_t addr) : Axp2101(i2c_bus, addr) {
        // Waveshare's reference initialization for the onboard TG28.
        WriteReg(0x22, 0x06);  // PWRON > OFFLEVEL as a power-off source
        WriteReg(0x27, 0x10);  // 4-second hardware hold powers off
        WriteReg(0x80, 0x01);  // Keep DC1 enabled
        WriteReg(0x90, 0x00);
        WriteReg(0x91, 0x00);
        WriteReg(0x82, (3300 - 1500) / 100);  // DC1 = 3.3V
        WriteReg(0x92, (3300 - 500) / 100);   // ALDO1 = 3.3V
        WriteReg(0x93, (3300 - 500) / 100);   // ALDO2 = 3.3V
        WriteReg(0x94, (3300 - 500) / 100);   // ALDO3 = 3.3V
        WriteReg(0x90, 0x07);                 // Enable ALDO1-3
        WriteReg(0x64, 0x03);                 // Charge to 4.2V
        WriteReg(0x61, 0x02);                 // 50mA precharge
        WriteReg(0x62, 0x08);                 // 200mA fast charge
        WriteReg(0x63, 0x01);                 // 25mA termination
    }

    bool IsPowerPresent() {
        return (ReadReg(0x00) & 0x20) != 0;  // VBUS power-good
    }
};

class CustomBoard : public Board {
public:
    CustomBoard()
        : up_button_(TODO_UP_BUTTON_GPIO, false, kNavLongPressMs),
          down_button_(TODO_DOWN_BUTTON_GPIO, false, kNavLongPressMs),
          confirm_button_(TODO_CONFIRM_BUTTON_GPIO, false, kNavLongPressMs),
          boot_button_(BOOT_BUTTON_GPIO, false, kNavLongPressMs),
          pwr_button_(PWR_BUTTON_GPIO, PWR_BUTTON_ACTIVE_LEVEL, kNavLongPressMs) {
        InitializeI2c();
        InitializePmic();
        InitializeRtc();
        InitializeLcdDisplay();
        InitializeButtons();
        StartTimeUpdateTimer();
    }

    std::string GetBoardType() override {
        return "babylog-s3-epaper-3.97";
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
        UpdatePowerStatus();
        const ChargeStatus::Snapshot snapshot = charge_status_.Get();
        level = snapshot.percent;
        charging = snapshot.charging;
        discharging = pmic_ && pmic_->IsDischarging();
        return pmic_ != nullptr;
    }

    void SetPowerSaveLevel(PowerSaveLevel level) override {
        (void)level;
    }

    std::string GetBoardJson() override {
        return R"({"type":"babylog-s3-epaper-3.97","mode":"babylog"})";
    }

    std::string GetDeviceStatusJson() override {
        return R"({"mode":"babylog"})";
    }

    RtcPcf85063* GetRtc() {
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

        const struct { uint8_t address; const char* name; } devices[] = {
            {PMIC_I2C_ADDR, "TG28/AXP2101"},
            {RTC_I2C_ADDR, "PCF85063"},
            {0x18, "ES8311"},
            {0x70, "SHTC3"},
        };
        for (const auto& device : devices) {
            const esp_err_t ret = i2c_master_probe(i2c_bus_, device.address, 100);
            ESP_LOGI(kTag, "I2C %s (0x%02X): %s", device.name, device.address,
                     esp_err_to_name(ret));
        }
    }

    void InitializePmic() {
        pmic_ = std::make_unique<Pmic>(i2c_bus_, PMIC_I2C_ADDR);
        UpdatePowerStatus();
        ESP_LOGI(kTag, "PMIC initialized");
    }

    void UpdatePowerStatus() {
        if (!pmic_) {
            return;
        }
        const bool power_present = pmic_->IsPowerPresent();
        const bool charging = pmic_->IsCharging();
        const bool full = pmic_->IsChargingDone();
        int percent = pmic_->GetBatteryLevel();
        if (percent < 0) percent = 0;
        if (percent > 100) percent = 100;
        charge_status_.Update(power_present, charging, full, false,
                              static_cast<uint8_t>(percent));
        babylog_set_charge_state(charging, full, power_present);
        babylog_set_battery_percent(static_cast<uint8_t>(percent));
    }

    void InitializeRtc() {
        rtc_ = std::make_unique<RtcPcf85063>(i2c_bus_, RTC_I2C_ADDR);
        if (!rtc_->Init(RTC_INT_GPIO)) {
            ESP_LOGW(kTag, "RTC init failed");
            return;
        }

        // Set timezone to Pacific (handles DST automatically)
        setenv("TZ", "PST8PDT,M3.2.0,M11.1.0", 1);
        tzset();

        // Read RTC time. The PCF85063 reports an oscillator-stop condition.
        tm rtc_time = {};
        const bool rtc_valid = rtc_->GetTime(rtc_time);

        // If RTC time is invalid, use the firmware build time as a fallback.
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
            const bool needs_set = !rtc_valid || rtc_time.tm_year + 1900 < 2025 ||
                                   build_epoch == static_cast<time_t>(-1) ||
                                   rtc_epoch == static_cast<time_t>(-1);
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

    void InitializeLcdDisplay() {
        custom_lcd_spi_t lcd_spi_data = {};
        lcd_spi_data.cs = EPD_CS_PIN;
        lcd_spi_data.dc = EPD_DC_PIN;
        lcd_spi_data.rst = EPD_RST_PIN;
        lcd_spi_data.busy = EPD_BUSY_PIN;
        lcd_spi_data.mosi = EPD_MOSI_PIN;
        lcd_spi_data.scl = EPD_SCK_PIN;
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

        // The rotary press (GPIO5) is the normal confirm/Home control. BOOT is
        // also mapped to the same actions for development and recovery.
        auto configure_confirm_button = [this](Button& button) {
            button.OnPressDown([this]() {
                MarkUserInput();
                WakeFromScreensaver();
            });
            button.OnClick([this]() {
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
            button.OnLongPress([this]() {
                if (IgnoreInputAfterScreensaverWake()) {
                    return;
                }
                if (display_ != nullptr && display_->GetActivePageId() == UiPageId::Welcome) {
                    return;
                }
                Application::GetInstance().StartListening();
            });
        };
        configure_confirm_button(confirm_button_);
        configure_confirm_button(boot_button_);

        pwr_button_.OnClick([this]() {
            MarkUserInput();
            if (WakeFromScreensaver()) {
                return;
            }
            ShowPowerOffConfirm();
        });
        pwr_button_.OnLongPress([this]() {
            DoPowerOff();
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

        esp_timer_create_args_t power_args = {};
        power_args.callback = &PowerStatusCallback;
        power_args.arg = this;
        power_args.name = "power_status";
        ESP_ERROR_CHECK(esp_timer_create(&power_args, &power_status_timer_));
        ESP_ERROR_CHECK(esp_timer_start_periodic(power_status_timer_, 2 * 1000 * 1000));
    }

    static void PowerStatusCallback(void* arg) {
        CustomBoard* self = static_cast<CustomBoard*>(arg);
        const uint32_t old_state = g_babylog_charge_state;
        self->UpdatePowerStatus();
        if (old_state != g_babylog_charge_state && self->display_ != nullptr) {
            UiPageEvent event;
            event.type = UiPageEventType::TimeTick;
            self->display_->DispatchPageEvent(event, true);
            self->display_->RequestUrgentRefresh();
        }
    }

    NullNetworkInterface network_;
    CustomLcdDisplay* display_ = nullptr;
    i2c_master_bus_handle_t i2c_bus_ = nullptr;
    std::unique_ptr<Pmic> pmic_;
    std::unique_ptr<RtcPcf85063> rtc_;
    ChargeStatus charge_status_;
    Button up_button_;
    Button down_button_;
    Button confirm_button_;
    Button boot_button_;
    Button pwr_button_;
    esp_timer_handle_t time_update_timer_ = nullptr;
    esp_timer_handle_t screensaver_timer_ = nullptr;
    esp_timer_handle_t power_status_timer_ = nullptr;
    bool power_off_pending_ = false;
    int64_t last_user_input_ms_ = 0;
    int64_t screensaver_wake_guard_until_ms_ = 0;

    void ShowPowerOffConfirm() {
        power_off_pending_ = true;
        const bool is_chinese = Application::GetInstance().GetLanguage() != "en";
        const char* msg = is_chinese
            ? "请按确认键关机"
            : "Press function to power off";
        if (display_ != nullptr) {
            Display::TextItem item;
            item.content = msg;
            item.x = is_chinese ? 316 : 250;
            item.y = 228;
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
        ESP_LOGI(kTag, "Powering off through PMIC");
        if (display_ != nullptr) {
            display_->DrawTexts({}, true);
            display_->RequestUrgentFullRefresh();
            const int64_t deadline = GetNowMs() + 20000;
            while (display_->IsRefreshPending() && GetNowMs() < deadline) {
                vTaskDelay(pdMS_TO_TICKS(50));
            }
        }
        if (pmic_) {
            pmic_->PowerOff();
        }
        // Normally the PMIC removes system power immediately. Keep the fallback
        // nonfatal if USB power allows the MCU to remain alive briefly.
        for (;;) {
            vTaskDelay(pdMS_TO_TICKS(1000));
        }
    }
};

}  // namespace

DECLARE_BOARD(CustomBoard);

extern "C" void BoardOnNetworkConnected() {
}

extern "C" void BoardOnNetworkDisconnected() {
}

extern "C" RtcPcf85063* BabyLogGetRtc() {
    auto& board = static_cast<CustomBoard&>(Board::GetInstance());
    return board.GetRtc();
}

extern "C" ChargeStatus::Snapshot BabyLogGetChargeSnapshot() {
    auto& board = static_cast<CustomBoard&>(Board::GetInstance());
    return board.GetChargeSnapshot();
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

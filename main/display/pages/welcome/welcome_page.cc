#include "welcome_page.h"

#include "application.h"
#include "lcd_display.h"
#include "boards/common/board.h"

#include <esp_log.h>
#include <esp_lvgl_port.h>
#include <esp_timer.h>
#include <qrcode.h>

#include <cstring>

#include <lvgl.h>

LV_FONT_DECLARE(BUILTIN_TEXT_FONT);
LV_FONT_DECLARE(SourceHanSansSC_Medium_slim);

namespace {

constexpr char kTag[] = "WelcomePage";

constexpr int kScreenWidth = 800;
constexpr int kScreenHeight = 480;
constexpr int kTitleH = 72;
constexpr int kItemWidth = 600;
constexpr int kItemHeight = 74;
constexpr int kItemX = (kScreenWidth - kItemWidth) / 2;
constexpr int kItemY0 = 170;
constexpr int kItemPitch = 100;

// A version-10 QR code has 57 modules. Five pixels per module keeps even the
// largest supported code above the status labels on the 800×480 panel.
constexpr int kQrScale = 5;
constexpr int kQrMaxModules = 57;  // version 10
constexpr int kQrMaxPixels = kQrMaxModules * kQrScale;  // 285

// Static canvas buffer (RGB565 = 2 bytes/pixel), too large for stack.
static uint8_t qr_canvas_buf[kQrMaxPixels * kQrMaxPixels * 2];

// Pointer to the active WelcomePage instance so the C-style QR display
// callback can reach back into the class to render modules while the
// esp_qrcode handle is still valid (it is only valid during the callback).
WelcomePage* g_active_welcome = nullptr;       // for QR callback (valid during esp_qrcode_generate)
WelcomePage* g_wifi_poll_page = nullptr;       // for WiFi poll timer (valid while WiFi step active)

// When true, OnShow() skips the language step and starts WiFi setup directly.
// Set by SettingsPage before navigating to the Welcome page.
bool g_wifi_only_mode = false;

// Fast polling timer (3 s) to detect WiFi connection without waiting for
// the 60-second TimeTick.
esp_timer_handle_t g_wifi_poll_timer = nullptr;

void WifiPollCallback(void* /*arg*/) {
    if (g_wifi_poll_page != nullptr) {
        g_wifi_poll_page->CheckWifiConnected();
    }
}

}  // namespace

void WelcomePage::QrDisplayCallback(esp_qrcode_handle_t qrcode) {
    if (g_active_welcome != nullptr) {
        g_active_welcome->DrawQrModules(qrcode);
    }
}

WelcomePage::~WelcomePage() {
    if (screen_ != nullptr) {
        lv_obj_delete(screen_);
        screen_ = nullptr;
    }
}

void WelcomePage::Build() {
    if (screen_ != nullptr) {
        return;
    }

    screen_ = lv_obj_create(nullptr);
    lv_obj_set_size(screen_, kScreenWidth, kScreenHeight);
    lv_obj_set_style_bg_color(screen_, lv_color_make(0xFF, 0xFF, 0xFF), 0);
    lv_obj_set_style_pad_all(screen_, 0, 0);
    lv_obj_set_style_border_width(screen_, 0, 0);

    BuildLanguageStep();
    BuildWifiStep();

    ShowStep(Step::Language);
}

void WelcomePage::BuildLanguageStep() {
    // Title
    lv_obj_t* title = lv_label_create(screen_);
    lv_obj_set_style_text_font(title, &SourceHanSansSC_Medium_slim, 0);
    lv_obj_set_style_text_color(title, lv_color_make(0x00, 0x00, 0x00), 0);
    lv_label_set_text(title, "Welcome / 欢迎");
    lv_obj_set_pos(title, 32, 22);

    lv_obj_t* divider = lv_obj_create(screen_);
    lv_obj_set_size(divider, kScreenWidth, 2);
    lv_obj_set_pos(divider, 0, kTitleH);
    lv_obj_set_style_bg_color(divider, lv_color_make(0x80, 0x80, 0x80), 0);
    lv_obj_set_style_border_width(divider, 0, 0);
    lv_obj_set_style_pad_all(divider, 0, 0);

    lv_obj_t* subtitle = lv_label_create(screen_);
    lv_obj_set_style_text_font(subtitle, &SourceHanSansSC_Medium_slim, 0);
    lv_obj_set_style_text_color(subtitle, lv_color_make(0x40, 0x40, 0x40), 0);
    lv_label_set_text(subtitle, "Choose Language / 选择语言");
    lv_obj_set_pos(subtitle, 32, 96);
    const char* labels[2] = {"中文", "English"};
    for (int i = 0; i < 2; ++i) {
        lang_items_[i] = lv_obj_create(screen_);
        lv_obj_set_size(lang_items_[i], kItemWidth, kItemHeight);
        lv_obj_set_pos(lang_items_[i], kItemX, kItemY0 + i * kItemPitch);
        lv_obj_set_style_border_width(lang_items_[i], 0, 0);
        lv_obj_set_style_radius(lang_items_[i], 4, 0);
        lv_obj_set_style_pad_all(lang_items_[i], 16, 0);

        lang_labels_[i] = lv_label_create(lang_items_[i]);
        lv_obj_set_style_text_font(lang_labels_[i], &SourceHanSansSC_Medium_slim, 0);
        lv_label_set_text(lang_labels_[i], labels[i]);
        lv_obj_center(lang_labels_[i]);
    }
}

void WelcomePage::BuildWifiStep() {
    wifi_step_ = lv_obj_create(screen_);
    lv_obj_set_size(wifi_step_, kScreenWidth, kScreenHeight);
    lv_obj_set_pos(wifi_step_, 0, 0);
    lv_obj_set_style_bg_color(wifi_step_, lv_color_make(0xFF, 0xFF, 0xFF), 0);
    lv_obj_set_style_border_width(wifi_step_, 0, 0);
    lv_obj_set_style_pad_all(wifi_step_, 0, 0);
    lv_obj_add_flag(wifi_step_, LV_OBJ_FLAG_HIDDEN);

    lv_obj_t* title = lv_label_create(wifi_step_);
    lv_obj_set_style_text_font(title, &SourceHanSansSC_Medium_slim, 0);
    lv_obj_set_style_text_color(title, lv_color_make(0x00, 0x00, 0x00), 0);
    lv_label_set_text(title, "WiFi Setup / WiFi设置");
    lv_obj_set_pos(title, 32, 22);

    lv_obj_t* divider = lv_obj_create(wifi_step_);
    lv_obj_set_size(divider, kScreenWidth, 2);
    lv_obj_set_pos(divider, 0, kTitleH);
    lv_obj_set_style_bg_color(divider, lv_color_make(0x80, 0x80, 0x80), 0);
    lv_obj_set_style_border_width(divider, 0, 0);
    lv_obj_set_style_pad_all(divider, 0, 0);

    // QR code canvas — created later in RenderQrCode, placeholder position.
    // Centered horizontally, below the title.
    qr_canvas_ = nullptr;  // will be created in RenderQrCode

    wifi_ssid_label_ = lv_label_create(wifi_step_);
    lv_obj_set_style_text_font(wifi_ssid_label_, &BUILTIN_TEXT_FONT, 0);
    lv_obj_set_style_text_color(wifi_ssid_label_, lv_color_make(0x00, 0x00, 0x00), 0);
    lv_label_set_text(wifi_ssid_label_, "AP: ---");
    lv_obj_set_pos(wifi_ssid_label_, 32, kScreenHeight - 72);

    wifi_status_label_ = lv_label_create(wifi_step_);
    lv_obj_set_style_text_font(wifi_status_label_, &BUILTIN_TEXT_FONT, 0);
    lv_obj_set_style_text_color(wifi_status_label_, lv_color_make(0x40, 0x40, 0x40), 0);
    lv_label_set_text(wifi_status_label_, "Scan QR / BOOT=skip");
    lv_obj_set_pos(wifi_status_label_, 32, kScreenHeight - 40);
}

void WelcomePage::DrawQrModules(esp_qrcode_handle_t qr) {
    int qr_size = esp_qrcode_get_size(qr);
    int canvas_size = qr_size * kQrScale;
    if (canvas_size > kQrMaxPixels) {
        canvas_size = kQrMaxPixels;
    }

    if (qr_canvas_ == nullptr) {
        qr_canvas_ = lv_canvas_create(wifi_step_);
    }

    lv_canvas_set_buffer(qr_canvas_, qr_canvas_buf, canvas_size, canvas_size,
                         LV_COLOR_FORMAT_RGB565);
    lv_canvas_fill_bg(qr_canvas_, lv_color_white(), LV_OPA_COVER);

    for (int y = 0; y < qr_size; ++y) {
        for (int x = 0; x < qr_size; ++x) {
            if (esp_qrcode_get_module(qr, x, y)) {
                for (int dy = 0; dy < kQrScale; ++dy) {
                    for (int dx = 0; dx < kQrScale; ++dx) {
                        int px = x * kQrScale + dx;
                        int py = y * kQrScale + dy;
                        if (px < canvas_size && py < canvas_size) {
                            lv_canvas_set_px(qr_canvas_, px, py,
                                             lv_color_black(), LV_OPA_COVER);
                        }
                    }
                }
            }
        }
    }

    // Center horizontally below the title bar.
    int px = (kScreenWidth - canvas_size) / 2;
    int py = kTitleH + 16;
    lv_obj_set_pos(qr_canvas_, px, py);

    lv_obj_invalidate(qr_canvas_);

    ESP_LOGI(kTag, "QR code rendered: %d modules, %dpx canvas", qr_size, canvas_size);
}

void WelcomePage::RenderQrCode(const char* text) {
    if (wifi_step_ == nullptr) {
        return;
    }

    esp_qrcode_config_t cfg = {};
    cfg.display_func = QrDisplayCallback;
    cfg.max_qrcode_version = 10;
    cfg.qrcode_ecc_level = ESP_QRCODE_ECC_MED;

    g_active_welcome = this;
    esp_err_t ret = esp_qrcode_generate(&cfg, text);
    g_active_welcome = nullptr;

    if (ret != ESP_OK) {
        ESP_LOGE(kTag, "QR code generation failed: %s", esp_err_to_name(ret));
    }
}

void WelcomePage::ShowStep(Step step) {
    step_ = step;
    const bool is_lang = (step == Step::Language);
    for (int i = 0; i < 2; ++i) {
        if (lang_items_[i]) {
            if (is_lang) {
                lv_obj_clear_flag(lang_items_[i], LV_OBJ_FLAG_HIDDEN);
            } else {
                lv_obj_add_flag(lang_items_[i], LV_OBJ_FLAG_HIDDEN);
            }
        }
        if (lang_labels_[i]) {
            if (is_lang) {
                lv_obj_clear_flag(lang_labels_[i], LV_OBJ_FLAG_HIDDEN);
            } else {
                lv_obj_add_flag(lang_labels_[i], LV_OBJ_FLAG_HIDDEN);
            }
        }
    }
    // Hide the title/subtitle of the language step when on WiFi step
    // (they are direct children of screen_, indexed 0..3)
    lv_obj_t* title = lv_obj_get_child(screen_, 0);
    lv_obj_t* divider = lv_obj_get_child(screen_, 1);
    lv_obj_t* subtitle = lv_obj_get_child(screen_, 2);
    if (title) (is_lang ? lv_obj_clear_flag : lv_obj_add_flag)(title, LV_OBJ_FLAG_HIDDEN);
    if (divider) (is_lang ? lv_obj_clear_flag : lv_obj_add_flag)(divider, LV_OBJ_FLAG_HIDDEN);
    if (subtitle) (is_lang ? lv_obj_clear_flag : lv_obj_add_flag)(subtitle, LV_OBJ_FLAG_HIDDEN);

    if (wifi_step_) {
        if (is_lang) {
            lv_obj_add_flag(wifi_step_, LV_OBJ_FLAG_HIDDEN);
        } else {
            lv_obj_clear_flag(wifi_step_, LV_OBJ_FLAG_HIDDEN);
        }
    }

    if (is_lang) {
        UpdateLanguageSelection();
    }
}

void WelcomePage::UpdateLanguageSelection() {
    for (int i = 0; i < 2; ++i) {
        if (lang_items_[i] == nullptr) {
            continue;
        }
        const bool active = (i == lang_index_);
        lv_obj_set_style_bg_color(lang_items_[i],
                                  active ? lv_color_make(0x00, 0x00, 0x00)
                                         : lv_color_make(0xE0, 0xE0, 0xE0), 0);
        if (lang_labels_[i] != nullptr) {
            lv_obj_set_style_text_color(lang_labels_[i],
                                        active ? lv_color_make(0xFF, 0xFF, 0xFF)
                                               : lv_color_make(0x00, 0x00, 0x00), 0);
        }
    }
}

void WelcomePage::SetWifiOnlyMode(bool on) {
    g_wifi_only_mode = on;
}

void WelcomePage::OnShow() {
    ESP_LOGI(kTag, "Welcome page shown (wifi_only=%d)", g_wifi_only_mode ? 1 : 0);
    back_requested_ = false;
    wifi_ap_started_ = false;
    if (g_wifi_only_mode) {
        // Skip language selection — go straight to WiFi setup.
        lang_index_ = (Application::GetInstance().GetLanguage() == "en") ? 1 : 0;
        ShowStep(Step::Wifi);
        StartWifiApAndQr();
    } else {
        step_ = Step::Language;
        lang_index_ = (Application::GetInstance().GetLanguage() == "en") ? 1 : 0;
        ShowStep(Step::Language);
    }
}

bool WelcomePage::HandleEvent(const UiPageEvent& event) {
    switch (event.type) {
        case UiPageEventType::NavUp:
            if (step_ == Step::Language) {
                lang_index_ = (lang_index_ + 1) % 2;
                UpdateLanguageSelection();
            }
            return true;
        case UiPageEventType::NavDown:
            if (step_ == Step::Language) {
                lang_index_ = (lang_index_ + 1) % 2;
                UpdateLanguageSelection();
            }
            return true;
        case UiPageEventType::ConfirmClick:
            if (step_ == Step::Language) {
                // Apply language choice and advance to WiFi step.
                Application::GetInstance().SetLanguage(lang_index_ == 1 ? "en" : "cn");
                ShowStep(Step::Wifi);
                // Start WiFi config AP and render QR code immediately
                // instead of waiting for the next 60-second TimeTick.
                StartWifiApAndQr();
            } else {
                // WiFi step — BOOT = skip
                FinishSetup();
            }
            return true;
        case UiPageEventType::TimeTick:
            if (step_ == Step::Wifi) {
                if (!wifi_ap_started_) {
                    StartWifiApAndQr();
                }
                if (Application::GetInstance().IsWifiConnected()) {
                    if (wifi_status_label_) {
                        lv_label_set_text(wifi_status_label_, "Connected! / 已连接!");
                    }
                    FinishSetup();
                }
            }
            return true;
        default:
            return false;
    }
}

void WelcomePage::StartWifiApAndQr() {
    Application::GetInstance().StartWifiConfigAp();
    wifi_ap_started_ = true;
    wifi_connected_seen_ = false;
    g_wifi_poll_page = this;  // enable WiFi poll callback
    std::string ssid = Application::GetInstance().GetApSsid();
    std::string url = Application::GetInstance().GetApWebUrl();
    if (wifi_ssid_label_) {
        lv_label_set_text_fmt(wifi_ssid_label_, "AP: %s", ssid.c_str());
    }
    RenderQrCode(url.c_str());
    StartWifiPollTimer();
}

void WelcomePage::StartWifiPollTimer() {
    if (g_wifi_poll_timer == nullptr) {
        esp_timer_create_args_t args = {};
        args.callback = &WifiPollCallback;
        args.name = "wifi_poll";
        esp_timer_create(&args, &g_wifi_poll_timer);
    }
    esp_timer_start_periodic(g_wifi_poll_timer, 3 * 1000 * 1000);  // 3 seconds
}

void WelcomePage::StopWifiPollTimer() {
    if (g_wifi_poll_timer != nullptr) {
        esp_timer_stop(g_wifi_poll_timer);
    }
    g_wifi_poll_page = nullptr;
}

void WelcomePage::CheckWifiConnected() {
    if (step_ != Step::Wifi || !wifi_ap_started_) {
        return;
    }
    if (!Application::GetInstance().IsWifiConnected()) {
        return;
    }
    if (!wifi_connected_seen_) {
        // First detection — show "Connected!" and wait one more poll cycle
        // so the user can see the success message before the page switches.
        wifi_connected_seen_ = true;
        if (lvgl_port_lock(100)) {
            if (wifi_status_label_) {
                lv_label_set_text(wifi_status_label_, "Connected! / 已连接!");
            }
            lvgl_port_unlock();
        }
        ESP_LOGI(kTag, "WiFi connected, showing confirmation");
        return;
    }
    // Second check — finish setup and switch to BabyLog
    ESP_LOGI(kTag, "WiFi connected, finishing setup");
    StopWifiPollTimer();
    FinishSetup();
    // Switch page directly since we're not in a button/TimeTick handler
    Display* display = Board::GetInstance().GetDisplay();
    auto* lcd = static_cast<LcdDisplay*>(display);
    if (lcd != nullptr) {
        lcd->SwitchPage(UiPageId::BabyLog);
        lcd->RequestUrgentRefresh();
    }
}

void WelcomePage::FinishSetup() {
    StopWifiPollTimer();
    if (wifi_ap_started_) {
        Application::GetInstance().StopWifiConfigAp();
        wifi_ap_started_ = false;
    }
    if (!g_wifi_only_mode) {
        Application::GetInstance().MarkSetupDone();
    }
    g_wifi_only_mode = false;  // reset for next time
    back_requested_ = true;
}

bool WelcomePage::ConsumeBackRequest() {
    if (back_requested_) {
        back_requested_ = false;
        return true;
    }
    return false;
}
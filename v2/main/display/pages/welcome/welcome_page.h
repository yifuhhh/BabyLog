#ifndef WELCOME_PAGE_H_
#define WELCOME_PAGE_H_

#include "ui_page.h"

#include <qrcode.h>

// First-boot setup wizard shown when the device has not yet been configured
// (NVS `setup_done` flag is unset). Two steps:
//
//   Step 0 — Language: choose 中文 or English (UP/DOWN + BOOT).
//   Step 1 — WiFi:     starts a config AP so the user can enter WiFi
//                       credentials via a phone web browser. BOOT skips.
//                       Auto-advances when WiFi connects.
//
// On completion the page marks setup done and requests navigation back to
// the BabyLog page.
class WelcomePage : public IUiPage {
public:
    WelcomePage() = default;
    ~WelcomePage() override;

    UiPageId Id() const override { return UiPageId::Welcome; }
    const char* Name() const override { return "Welcome"; }
    void Build() override;
    lv_obj_t* Screen() const override { return screen_; }
    void OnShow() override;
    bool HandleEvent(const UiPageEvent& event) override;
    bool ConsumeBackRequest() override;

    // Called by the WiFi polling timer (public so the free callback can reach it)
    void CheckWifiConnected();

    // When enabled, the wizard skips the language step and goes straight to
    // the WiFi setup. Used by the Settings "Reset WiFi" action to let users
    // reconfigure WiFi without repeating the full first-boot flow.
    static void SetWifiOnlyMode(bool on);

private:
    enum class Step : uint8_t { Language = 0, Wifi = 1 };

    void ShowStep(Step step);
    void UpdateLanguageSelection();
    void BuildLanguageStep();
    void BuildWifiStep();
    void RenderQrCode(const char* text);
    void DrawQrModules(esp_qrcode_handle_t qr);
    static void QrDisplayCallback(esp_qrcode_handle_t qrcode);
    void StartWifiApAndQr();
    void StartWifiPollTimer();
    void StopWifiPollTimer();
    void FinishSetup();

    lv_obj_t* screen_ = nullptr;
    // Language step widgets
    lv_obj_t* lang_items_[2] = {nullptr};
    lv_obj_t* lang_labels_[2] = {nullptr};
    // WiFi step widgets
    lv_obj_t* wifi_step_ = nullptr;
    lv_obj_t* qr_canvas_ = nullptr;
    lv_obj_t* wifi_ssid_label_ = nullptr;
    lv_obj_t* wifi_status_label_ = nullptr;

    Step step_ = Step::Language;
    int lang_index_ = 0;  // 0=中文, 1=English
    bool back_requested_ = false;
    bool wifi_ap_started_ = false;
    bool wifi_connected_seen_ = false;
};

#endif  // WELCOME_PAGE_H_
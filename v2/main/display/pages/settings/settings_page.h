#ifndef SETTINGS_PAGE_H_
#define SETTINGS_PAGE_H_

#include <string>

#include "ui_page.h"

// Settings menu page. Opened by long-pressing the UP button.
//
// List items:
//   0 — Language / 语言    : toggles between 中文 and English (BOOT confirms)
//   1 — Reset WiFi / 重置WiFi : starts WiFi config AP with QR code (BOOT confirms)
//   2 — Back / 返回        : returns to the BabyLog page (BOOT confirms)
//
// UP/DOWN move the selection; BOOT (ConfirmClick) activates the selected item.
// Long-pressing UP (handled by the board) also exits back to BabyLog.
class SettingsPage : public IUiPage {
public:
    SettingsPage() = default;
    ~SettingsPage() override;

    UiPageId Id() const override { return UiPageId::Settings; }
    const char* Name() const override { return "Settings"; }
    void Build() override;
    lv_obj_t* Screen() const override { return screen_; }
    void OnShow() override;
    bool HandleEvent(const UiPageEvent& event) override;
    bool ConsumeBackRequest() override;

private:
    static constexpr int kNumItems = 3;
    static constexpr int kResetWifiIndex = 1;
    static constexpr int kBackIndex = 2;

    void RefreshLanguageValue();
    void UpdateSelection();

    lv_obj_t* screen_ = nullptr;
    lv_obj_t* items_[kNumItems] = {nullptr};
    lv_obj_t* item_labels_[kNumItems] = {nullptr};
    lv_obj_t* lang_value_label_ = nullptr;
    int active_index_ = 0;
    bool back_requested_ = false;
};

#endif  // SETTINGS_PAGE_H_
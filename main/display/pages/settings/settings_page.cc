#include "settings_page.h"

#include <application.h>
#include <lcd_display.h>
#include <boards/common/board.h>
#include <pages/welcome/welcome_page.h>

#include <esp_log.h>

#include <lvgl.h>

LV_FONT_DECLARE(BUILTIN_TEXT_FONT);
LV_FONT_DECLARE(SourceHanSansSC_Medium_slim);

namespace {

constexpr char kTag[] = "SettingsPage";

constexpr int kScreenWidth = 800;
constexpr int kScreenHeight = 480;
constexpr int kTitleH = 72;
constexpr int kItemW = 600;
constexpr int kItemH = 72;
constexpr int kItemX = (kScreenWidth - kItemW) / 2;
constexpr int kItemY0 = 110;

}  // namespace

SettingsPage::~SettingsPage() {
    if (screen_ != nullptr) {
        lv_obj_delete(screen_);
        screen_ = nullptr;
    }
}

void SettingsPage::Build() {
    if (screen_ != nullptr) {
        return;
    }

    screen_ = lv_obj_create(nullptr);
    lv_obj_set_size(screen_, kScreenWidth, kScreenHeight);
    lv_obj_set_style_bg_color(screen_, lv_color_make(0xFF, 0xFF, 0xFF), 0);
    lv_obj_set_style_pad_all(screen_, 0, 0);
    lv_obj_set_style_border_width(screen_, 0, 0);

    // Title bar.
    lv_obj_t* title = lv_label_create(screen_);
    lv_obj_set_style_text_font(title, &SourceHanSansSC_Medium_slim, 0);
    lv_obj_set_style_text_color(title, lv_color_make(0x00, 0x00, 0x00), 0);
    lv_label_set_text(title, "Settings / 设置");
    lv_obj_set_pos(title, 32, 22);

    lv_obj_t* divider = lv_obj_create(screen_);
    lv_obj_set_size(divider, kScreenWidth, 2);
    lv_obj_set_pos(divider, 0, kTitleH);
    lv_obj_set_style_bg_color(divider, lv_color_make(0x80, 0x80, 0x80), 0);
    lv_obj_set_style_border_width(divider, 0, 0);
    lv_obj_set_style_pad_all(divider, 0, 0);

    // Item 0 — Language toggle.
    items_[0] = lv_obj_create(screen_);
    lv_obj_set_size(items_[0], kItemW, kItemH);
    lv_obj_set_pos(items_[0], kItemX, kItemY0);
    lv_obj_set_style_border_width(items_[0], 0, 0);
    lv_obj_set_style_radius(items_[0], 4, 0);
    lv_obj_set_style_pad_all(items_[0], 16, 0);
    lv_obj_set_flex_flow(items_[0], LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(items_[0], LV_FLEX_ALIGN_SPACE_BETWEEN,
                          LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);

    item_labels_[0] = lv_label_create(items_[0]);
    lv_obj_set_style_text_font(item_labels_[0], &SourceHanSansSC_Medium_slim, 0);
    lv_label_set_text(item_labels_[0], "Language / 语言");

    lang_value_label_ = lv_label_create(items_[0]);
    lv_obj_set_style_text_font(lang_value_label_, &SourceHanSansSC_Medium_slim, 0);
    lv_label_set_text(lang_value_label_, "中文");

    // Item 1 — Reset WiFi.
    items_[1] = lv_obj_create(screen_);
    lv_obj_set_size(items_[1], kItemW, kItemH);
    lv_obj_set_pos(items_[1], kItemX, kItemY0 + kItemH + 20);
    lv_obj_set_style_border_width(items_[1], 0, 0);
    lv_obj_set_style_radius(items_[1], 4, 0);
    lv_obj_set_style_pad_all(items_[1], 16, 0);

    item_labels_[1] = lv_label_create(items_[1]);
    lv_obj_set_style_text_font(item_labels_[1], &SourceHanSansSC_Medium_slim, 0);
    lv_label_set_text(item_labels_[1], "Reset WiFi / 重置WiFi");
    lv_obj_center(item_labels_[1]);

    // Item 2 — Back.
    items_[2] = lv_obj_create(screen_);
    lv_obj_set_size(items_[2], kItemW, kItemH);
    lv_obj_set_pos(items_[2], kItemX, kItemY0 + 2 * (kItemH + 20));
    lv_obj_set_style_border_width(items_[2], 0, 0);
    lv_obj_set_style_radius(items_[2], 4, 0);
    lv_obj_set_style_pad_all(items_[2], 16, 0);

    item_labels_[2] = lv_label_create(items_[2]);
    lv_obj_set_style_text_font(item_labels_[2], &SourceHanSansSC_Medium_slim, 0);
    lv_label_set_text(item_labels_[2], "Back / 返回");
    lv_obj_center(item_labels_[2]);

    UpdateSelection();
}

void SettingsPage::OnShow() {
    ESP_LOGI(kTag, "Settings page shown");
    back_requested_ = false;
    active_index_ = 0;
    RefreshLanguageValue();
    UpdateSelection();
}

void SettingsPage::RefreshLanguageValue() {
    if (lang_value_label_ == nullptr) {
        return;
    }
    const std::string lang = Application::GetInstance().GetLanguage();
    lv_label_set_text(lang_value_label_, (lang == "en") ? "English" : "中文");
}

bool SettingsPage::HandleEvent(const UiPageEvent& event) {
    switch (event.type) {
        case UiPageEventType::NavUp:
            active_index_ = (active_index_ + kNumItems - 1) % kNumItems;
            UpdateSelection();
            return true;
        case UiPageEventType::NavDown:
            active_index_ = (active_index_ + 1) % kNumItems;
            UpdateSelection();
            return true;
        case UiPageEventType::ConfirmClick:
            if (active_index_ == 0) {
                // Toggle language.
                const std::string cur = Application::GetInstance().GetLanguage();
                Application::GetInstance().SetLanguage(cur == "en" ? "cn" : "en");
                RefreshLanguageValue();
            } else if (active_index_ == kResetWifiIndex) {
                // Reset WiFi — switch to Welcome page in WiFi-only mode.
                WelcomePage::SetWifiOnlyMode(true);
                Display* display = Board::GetInstance().GetDisplay();
                auto* lcd = static_cast<LcdDisplay*>(display);
                if (lcd != nullptr) {
                    lcd->SwitchPage(UiPageId::Welcome);
                    lcd->RequestUrgentRefresh();
                }
            } else {
                // Back.
                back_requested_ = true;
            }
            return true;
        default:
            return false;
    }
}

bool SettingsPage::ConsumeBackRequest() {
    if (back_requested_) {
        back_requested_ = false;
        return true;
    }
    return false;
}

void SettingsPage::UpdateSelection() {
    for (int i = 0; i < kNumItems; ++i) {
        if (items_[i] == nullptr) {
            continue;
        }
        const bool active = (i == active_index_);
        lv_obj_set_style_bg_color(items_[i],
                                  active ? lv_color_make(0x00, 0x00, 0x00)
                                         : lv_color_make(0xE0, 0xE0, 0xE0), 0);
        if (item_labels_[i] != nullptr) {
            lv_obj_set_style_text_color(item_labels_[i],
                                        active ? lv_color_make(0xFF, 0xFF, 0xFF)
                                               : lv_color_make(0x00, 0x00, 0x00), 0);
        }
    }
    if (lang_value_label_ != nullptr) {
        lv_obj_set_style_text_color(lang_value_label_,
                                    (active_index_ == 0)
                                        ? lv_color_make(0xFF, 0xFF, 0xFF)
                                        : lv_color_make(0x00, 0x00, 0x00), 0);
    }
}
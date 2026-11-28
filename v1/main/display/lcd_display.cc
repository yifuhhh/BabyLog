#include "lcd_display.h"

#include "application.h"
#include "lvgl_theme.h"
#include "pages/babylog/babylog_page.h"
#include "pages/settings/settings_page.h"
#include "pages/screensaver/screensaver_page.h"
#include "pages/welcome/welcome_page.h"
#include "settings.h"

#include <esp_log.h>
#include <esp_lvgl_port.h>
#include <font_babylog.h>

LV_FONT_DECLARE(BUILTIN_TEXT_FONT);
LV_FONT_DECLARE(BUILTIN_ICON_FONT);
LV_FONT_DECLARE(font_babylog_48_1);
LV_FONT_DECLARE(SourceHanSansSC_Medium_slim);

namespace {

constexpr char kTag[] = "LcdDisplay";

void InitializeLcdThemes() {
    static bool initialized = false;
    if (initialized) {
        return;
    }

    auto text_font = std::make_shared<LvglBuiltInFont>(&BUILTIN_TEXT_FONT);
    auto icon_font = std::make_shared<LvglBuiltInFont>(&BUILTIN_ICON_FONT);
    auto large_icon_font = std::make_shared<LvglBuiltInFont>(&font_babylog_48_1);
    auto reminder_font = std::make_shared<LvglBuiltInFont>(&SourceHanSansSC_Medium_slim);

    auto* light_theme = new LvglTheme("light");
    light_theme->set_background_color(lv_color_hex(0xFFFFFF));
    light_theme->set_text_color(lv_color_hex(0x000000));
    light_theme->set_border_color(lv_color_hex(0x000000));
    light_theme->set_low_battery_color(lv_color_hex(0x000000));
    light_theme->set_text_font(text_font);
    light_theme->set_reminder_text_font(reminder_font);
    light_theme->set_icon_font(icon_font);
    light_theme->set_large_icon_font(large_icon_font);

    auto* dark_theme = new LvglTheme("dark");
    dark_theme->set_background_color(lv_color_hex(0x000000));
    dark_theme->set_text_color(lv_color_hex(0xFFFFFF));
    dark_theme->set_border_color(lv_color_hex(0xFFFFFF));
    dark_theme->set_low_battery_color(lv_color_hex(0xFFFFFF));
    dark_theme->set_text_font(text_font);
    dark_theme->set_reminder_text_font(reminder_font);
    dark_theme->set_icon_font(icon_font);
    dark_theme->set_large_icon_font(large_icon_font);

    auto& theme_manager = LvglThemeManager::GetInstance();
    theme_manager.RegisterTheme("light", light_theme);
    theme_manager.RegisterTheme("dark", dark_theme);
    initialized = true;
}

}  // namespace

LcdDisplay::LcdDisplay(esp_lcd_panel_io_handle_t panel_io,
                       esp_lcd_panel_handle_t panel,
                       int width,
                       int height)
    : panel_io_(panel_io), panel_(panel) {
    width_ = width;
    height_ = height;

    InitializeLcdThemes();

    Settings settings("display", false);
    std::string theme_name = settings.GetString("theme", "light");
    current_theme_ = LvglThemeManager::GetInstance().GetTheme(theme_name);
    if (current_theme_ == nullptr) {
        current_theme_ = LvglThemeManager::GetInstance().GetTheme("light");
    }
}

LcdDisplay::~LcdDisplay() {
    {
        DisplayLockGuard lock(this);
        page_registry_.Reset();
        ui_setup_done_ = false;
        if (factory_test_screen_ != nullptr) {
            lv_obj_del(factory_test_screen_);
            factory_test_screen_ = nullptr;
        }
    }

    if (display_ != nullptr) {
        lv_display_delete(display_);
        display_ = nullptr;
    }
    if (panel_ != nullptr) {
        esp_lcd_panel_del(panel_);
        panel_ = nullptr;
    }
    if (panel_io_ != nullptr) {
        esp_lcd_panel_io_del(panel_io_);
        panel_io_ = nullptr;
    }
}

bool LcdDisplay::Lock(int timeout_ms) {
    return lvgl_port_lock(timeout_ms);
}

void LcdDisplay::Unlock() {
    lvgl_port_unlock();
}

void LcdDisplay::ShowScreen(lv_obj_t* scr) {
    if (scr != nullptr) {
        lv_screen_load(scr);
    }
}

bool LcdDisplay::RegisterPageLocked(std::unique_ptr<IUiPage> page) {
    return page_registry_.Register(std::move(page));
}

bool LcdDisplay::RegisterPage(std::unique_ptr<IUiPage> page) {
    DisplayLockGuard lock(this);
    return RegisterPageLocked(std::move(page));
}

bool LcdDisplay::SwitchPageLocked(UiPageId id) {
    return page_registry_.SwitchTo(id);
}

bool LcdDisplay::SwitchPage(UiPageId id) {
    DisplayLockGuard lock(this);
    return SwitchPageLocked(id);
}

UiPageId LcdDisplay::GetActivePageId() const {
    DisplayLockGuard lock(const_cast<LcdDisplay*>(this));
    return page_registry_.ActiveId();
}

void LcdDisplay::DispatchPageEvent(const UiPageEvent& e, bool only_active) {
    DisplayLockGuard lock(this);
    page_registry_.Dispatch(e, only_active);
}

bool LcdDisplay::ConsumeActivePageBackRequest() {
    DisplayLockGuard lock(this);
    IUiPage* page = page_registry_.Active();
    if (page == nullptr) {
        return false;
    }
    return page->ConsumeBackRequest();
}

void LcdDisplay::SetupUI() {
    DisplayLockGuard lock(this);
    if (ui_setup_done_) {
        return;
    }

    auto babylog_page = std::make_unique<BabyLogPage>();
    BabyLogPage* babylog_page_ptr = babylog_page.get();
    if (!RegisterPageLocked(std::move(babylog_page))) {
        ESP_LOGW(kTag, "Failed to register BabyLog page");
        return;
    }

    auto settings_page = std::make_unique<SettingsPage>();
    if (!RegisterPageLocked(std::move(settings_page))) {
        ESP_LOGW(kTag, "Failed to register Settings page");
        return;
    }

    auto welcome_page = std::make_unique<WelcomePage>();
    if (!RegisterPageLocked(std::move(welcome_page))) {
        ESP_LOGW(kTag, "Failed to register Welcome page");
        return;
    }

    auto screensaver_page = std::make_unique<ScreensaverPage>(babylog_page_ptr);
    if (!RegisterPageLocked(std::move(screensaver_page))) {
        ESP_LOGW(kTag, "Failed to register Screensaver page");
        return;
    }

    // Initial page: Welcome on first boot, BabyLog otherwise.
    // EnterNormalFlow() may override this.
    const UiPageId initial = Application::GetInstance().IsFirstBoot()
                                 ? UiPageId::Welcome
                                 : UiPageId::BabyLog;
    if (!SwitchPageLocked(initial)) {
        ESP_LOGW(kTag, "Failed to switch to initial page");
        return;
    }

    ui_setup_done_ = true;
}

void LcdDisplay::SetEmotion(const char* emotion) {
    (void)emotion;
}

void LcdDisplay::SetChatMessage(const char* role, const char* content) {
    if (content == nullptr || content[0] == '\0') {
        return;
    }

    ESP_LOGI(kTag, "Chat role=%s: %s", role ? role : "?", content);

    // Route recognized text into the active page (e.g. BabyLog voice entries).
    UiPageEvent event;
    event.type = UiPageEventType::Custom;
    event.text = content;
    DispatchPageEvent(event, /*only_active=*/true);
}

void LcdDisplay::SetPreviewImage(std::unique_ptr<LvglImage> image) {
    (void)image;
}

void LcdDisplay::SetTheme(Theme* theme) {
    Display::SetTheme(theme);
}

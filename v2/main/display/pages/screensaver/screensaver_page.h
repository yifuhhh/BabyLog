#ifndef SCREENSAVER_PAGE_H_
#define SCREENSAVER_PAGE_H_

#include "ui_page.h"

#include <array>
#include <string>

class BabyLogPage;

// Low-information screensaver. Shows the current date/time and the most recent
// time for five baby-care events. The board switches here after one minute of
// inactivity; any key returns to the BabyLog page.
class ScreensaverPage : public IUiPage {
public:
    explicit ScreensaverPage(BabyLogPage* babylog_page);
    ~ScreensaverPage() override;

    UiPageId Id() const override { return UiPageId::Screensaver; }
    const char* Name() const override { return "Screensaver"; }
    void Build() override;
    lv_obj_t* Screen() const override { return screen_; }
    void OnShow() override;
    bool HandleEvent(const UiPageEvent& event) override;

private:
    static constexpr int kNumEvents = 5;

    void UpdateClock();
    void UpdateEvents();
    void UpdateLanguage();

    BabyLogPage* babylog_page_ = nullptr;
    lv_obj_t* screen_ = nullptr;
    lv_obj_t* date_label_ = nullptr;
    lv_obj_t* time_label_ = nullptr;
    std::array<lv_obj_t*, kNumEvents> event_bullets_ = {nullptr};
    std::array<lv_obj_t*, kNumEvents> event_labels_ = {nullptr};
    std::array<lv_obj_t*, kNumEvents> event_values_ = {nullptr};
};

#endif  // SCREENSAVER_PAGE_H_

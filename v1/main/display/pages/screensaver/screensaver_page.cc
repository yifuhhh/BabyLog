#include "screensaver_page.h"

#include "pages/babylog/babylog_page.h"

#include "application.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <esp_log.h>

#include <lvgl.h>

LV_FONT_DECLARE(BUILTIN_TEXT_FONT);
LV_FONT_DECLARE(SourceHanSansSC_Regular_slim);
LV_FONT_DECLARE(font_babylog_time_80_1);

namespace {

constexpr char kTag[] = "ScreensaverPage";
constexpr int kScreenWidth = 400;
constexpr int kScreenHeight = 300;
constexpr int kNumEvents = 5;

// Layout of the idle screen: a centred oversized clock, a smaller centred date
// and five bullet rows made of a label column followed by an elapsed-time
// column. The whole row block is centred on the screen: its widest realistic
// row (4 px bullet + 17 px gap + 96 px label + 6 px gap + 112 px value,
// e.g. "上次换尿布：23小时59分钟前") spans 235 px, so the grid starts at
// (400 - 235) / 2 = 82 and columns stay aligned across rows.
constexpr int kBodyFontHeight = 16;   // SourceHanSansSC_Regular_slim
constexpr int kClockFontHeight = 59;  // line height of font_babylog_time_80_1
constexpr int kDateY = 34;
constexpr int kClockY = 77;
constexpr int kFirstRowY = 165;
constexpr int kRowPitch = 19;
constexpr int kBulletX = 82;
constexpr int kBulletSize = 4;
constexpr int kLabelX = 103;
constexpr int kLabelWidth = 100;
constexpr int kValueX = 209;      // 6 px after the label column
constexpr int kValueWidth = 139;  // right edge at 348

std::string LowerAscii(std::string text) {
    std::transform(text.begin(), text.end(), text.begin(),
                   [](unsigned char ch) { return static_cast<char>(std::tolower(ch)); });
    return text;
}

bool ContainsAny(const std::string& text, const char* const* keywords, size_t count) {
    const std::string lower = LowerAscii(text);
    for (size_t i = 0; i < count; ++i) {
        if (lower.find(LowerAscii(keywords[i])) != std::string::npos) {
            return true;
        }
    }
    return false;
}

// Wall-clock epoch values below this predate any plausible log entry (they
// come from the old uptime-based field) and are treated as unknown.
constexpr int64_t kMinPlausibleEpochMs = 1600000000000LL;  // 2020-09-13

// Minutes elapsed since an entry was logged. New entries carry a wall-clock
// epoch, so the gap is exact across midnight and over multiple days. Entries
// persisted by older firmware only have an HH:MM stamp; for those fall back
// to the wrap-past-midnight heuristic. Returns -1 when nothing can be parsed.
int ElapsedMinutes(const BabyLogEntry& entry, int64_t now_ms) {
    if (static_cast<int64_t>(entry.epoch_ms) >= kMinPlausibleEpochMs) {
        int64_t diff_ms = now_ms - static_cast<int64_t>(entry.epoch_ms);
        if (diff_ms < 0) {
            return 0;  // wall clock jumped forward (time sync); treat as now
        }
        return static_cast<int>(diff_ms / 60000);
    }

    int entry_hour = 0;
    int entry_minute = 0;
    if (sscanf(entry.time.c_str(), "%d:%d", &entry_hour, &entry_minute) != 2) {
        return -1;
    }
    tm timeinfo = {};
    const time_t now_sec = static_cast<time_t>(now_ms / 1000);
    localtime_r(&now_sec, &timeinfo);

    int minutes = (timeinfo.tm_hour * 60 + timeinfo.tm_min) - (entry_hour * 60 + entry_minute);
    if (minutes < 0) {
        minutes += 24 * 60;
    }
    return minutes;
}

// Widest results are "23小时59分钟前" (112 px) / "23d 23h ago" (88 px), which
// fit the value column.
void FormatElapsed(int minutes, bool en, char* buf, size_t size) {
    if (minutes <= 0) {
        snprintf(buf, size, "%s", en ? "just now" : "刚刚");
    } else if (minutes < 60) {
        if (en) {
            snprintf(buf, size, "%dm ago", minutes);
        } else {
            snprintf(buf, size, "%d分钟前", minutes);
        }
    } else {
        const int days = minutes / (24 * 60);
        const int hours = (minutes % (24 * 60)) / 60;
        const int rest = minutes % 60;
        if (days == 0) {
            if (en) {
                if (rest == 0) {
                    snprintf(buf, size, "%dh ago", hours);
                } else {
                    snprintf(buf, size, "%dh %dm ago", hours, rest);
                }
            } else if (rest == 0) {
                snprintf(buf, size, "%d小时前", hours);
            } else {
                snprintf(buf, size, "%d小时%d分钟前", hours, rest);
            }
        } else {
            // Day-scale gaps drop the minutes.
            if (en) {
                if (hours == 0) {
                    snprintf(buf, size, "%dd ago", days);
                } else {
                    snprintf(buf, size, "%dd %dh ago", days, hours);
                }
            } else if (hours == 0) {
                snprintf(buf, size, "%d天前", days);
            } else {
                snprintf(buf, size, "%d天%d小时前", days, hours);
            }
        }
    }
}

struct EventQuery {
    BabyLogEntryType type;
    const char* const* include;
    size_t include_count;
    const char* const* exclude;
    size_t exclude_count;
};

const char* kSleepInclude[] = {"睡", "睡覺", "小睡", "午睡", "sleep", "nap", "bed", "asleep", "doze"};
const char* kSleepExclude[] = {"醒", "起床", "wake", "awake", "get up"};
const char* kMilkInclude[] = {"奶", "milk", "feed", "bottle", "formula", "breastfeed", "nurse"};
const char* kWaterInclude[] = {"水", "water"};
const char* kDiaperInclude[] = {"尿布", "diaper", "change"};
const char* kPoopInclude[] = {"臭臭", "大便", "拉屎", "屎", "poop", "stool"};

const EventQuery kEventQueries[kNumEvents] = {
    {BabyLogEntryType::Sleeping, kSleepInclude, sizeof(kSleepInclude) / sizeof(kSleepInclude[0]),
     kSleepExclude, sizeof(kSleepExclude) / sizeof(kSleepExclude[0])},
    {BabyLogEntryType::Feeding, kMilkInclude, sizeof(kMilkInclude) / sizeof(kMilkInclude[0]), nullptr, 0},
    {BabyLogEntryType::Feeding, kWaterInclude, sizeof(kWaterInclude) / sizeof(kWaterInclude[0]), nullptr, 0},
    {BabyLogEntryType::Excreting, kDiaperInclude, sizeof(kDiaperInclude) / sizeof(kDiaperInclude[0]), nullptr, 0},
    {BabyLogEntryType::Excreting, kPoopInclude, sizeof(kPoopInclude) / sizeof(kPoopInclude[0]), nullptr, 0},
};

}  // namespace

ScreensaverPage::ScreensaverPage(BabyLogPage* babylog_page)
    : babylog_page_(babylog_page) {}

ScreensaverPage::~ScreensaverPage() {
    if (screen_ != nullptr) {
        lv_obj_delete(screen_);
        screen_ = nullptr;
    }
}

void ScreensaverPage::Build() {
    if (screen_ != nullptr) {
        return;
    }

    screen_ = lv_obj_create(nullptr);
    lv_obj_set_size(screen_, kScreenWidth, kScreenHeight);
    lv_obj_set_style_bg_color(screen_, lv_color_make(0xFF, 0xFF, 0xFF), 0);
    lv_obj_set_style_pad_all(screen_, 0, 0);
    lv_obj_set_style_border_width(screen_, 0, 0);

    date_label_ = lv_label_create(screen_);
    lv_obj_set_size(date_label_, kScreenWidth, kBodyFontHeight);
    lv_obj_set_pos(date_label_, 0, kDateY);
    lv_obj_set_style_text_font(date_label_, &SourceHanSansSC_Regular_slim, 0);
    lv_obj_set_style_text_color(date_label_, lv_color_make(0x00, 0x00, 0x00), 0);
    lv_label_set_text(date_label_, "--");
    lv_obj_set_style_text_align(date_label_, LV_TEXT_ALIGN_CENTER, 0);

    time_label_ = lv_label_create(screen_);
    lv_obj_set_size(time_label_, kScreenWidth, kClockFontHeight);
    lv_obj_set_pos(time_label_, 0, kClockY);
    lv_obj_set_style_text_font(time_label_, &font_babylog_time_80_1, 0);
    lv_obj_set_style_text_color(time_label_, lv_color_make(0x00, 0x00, 0x00), 0);
    lv_label_set_text(time_label_, "00 : 00");
    lv_obj_set_style_text_align(time_label_, LV_TEXT_ALIGN_CENTER, 0);

    for (int i = 0; i < kNumEvents; ++i) {
        const int row_y = kFirstRowY + i * kRowPitch;

        event_bullets_[i] = lv_obj_create(screen_);
        lv_obj_set_size(event_bullets_[i], kBulletSize, kBulletSize);
        lv_obj_set_pos(event_bullets_[i], kBulletX, row_y + (kBodyFontHeight - kBulletSize) / 2);
        lv_obj_set_style_radius(event_bullets_[i], LV_RADIUS_CIRCLE, 0);
        lv_obj_set_style_bg_color(event_bullets_[i], lv_color_make(0x00, 0x00, 0x00), 0);
        lv_obj_set_style_bg_opa(event_bullets_[i], LV_OPA_COVER, 0);
        lv_obj_set_style_border_width(event_bullets_[i], 0, 0);
        lv_obj_set_style_pad_all(event_bullets_[i], 0, 0);

        event_labels_[i] = lv_label_create(screen_);
        lv_obj_set_size(event_labels_[i], kLabelWidth, kBodyFontHeight);
        lv_obj_set_pos(event_labels_[i], kLabelX, row_y);
        lv_obj_set_style_text_font(event_labels_[i], &SourceHanSansSC_Regular_slim, 0);
        lv_obj_set_style_text_color(event_labels_[i], lv_color_make(0x00, 0x00, 0x00), 0);
        lv_label_set_long_mode(event_labels_[i], LV_LABEL_LONG_CLIP);
        lv_label_set_text(event_labels_[i], "--");

        event_values_[i] = lv_label_create(screen_);
        lv_obj_set_size(event_values_[i], kValueWidth, kBodyFontHeight);
        lv_obj_set_pos(event_values_[i], kValueX, row_y);
        lv_obj_set_style_text_font(event_values_[i], &SourceHanSansSC_Regular_slim, 0);
        lv_obj_set_style_text_color(event_values_[i], lv_color_make(0x00, 0x00, 0x00), 0);
        lv_label_set_long_mode(event_values_[i], LV_LABEL_LONG_CLIP);
        lv_label_set_text(event_values_[i], "--");
    }

    UpdateLanguage();
    UpdateClock();
    UpdateEvents();
}

void ScreensaverPage::OnShow() {
    ESP_LOGI(kTag, "Screensaver page shown");
    UpdateLanguage();
    UpdateClock();
    UpdateEvents();
}

bool ScreensaverPage::HandleEvent(const UiPageEvent& event) {
    if (event.type == UiPageEventType::TimeTick) {
        UpdateClock();
        UpdateEvents();
        return true;
    }
    return false;
}

void ScreensaverPage::UpdateClock() {
    if (date_label_ == nullptr || time_label_ == nullptr) {
        return;
    }

    const time_t now = time(nullptr);
    tm timeinfo = {};
    localtime_r(&now, &timeinfo);

    char date_buf[40] = {0};
    char time_buf[16] = {0};
    if (Application::GetInstance().GetLanguage() == "en") {
        char month_buf[16] = {0};
        strftime(month_buf, sizeof(month_buf), "%b", &timeinfo);
        snprintf(date_buf, sizeof(date_buf), "%s %d, %d", month_buf, timeinfo.tm_mday,
                 timeinfo.tm_year + 1900);
    } else {
        snprintf(date_buf, sizeof(date_buf), "%d年%d月%d日", timeinfo.tm_year + 1900,
                 timeinfo.tm_mon + 1, timeinfo.tm_mday);
    }
    // The clock font only carries digits, ':' and ' ', hence the spaced colon.
    strftime(time_buf, sizeof(time_buf), "%H : %M", &timeinfo);

    lv_label_set_text(date_label_, date_buf);
    lv_label_set_text(time_label_, time_buf);
}

void ScreensaverPage::UpdateEvents() {
    if (babylog_page_ == nullptr) {
        return;
    }

    const bool en = (Application::GetInstance().GetLanguage() == "en");
    const int64_t now_ms = static_cast<int64_t>(time(nullptr)) * 1000;

    for (int i = 0; i < kNumEvents; ++i) {
        if (event_values_[i] == nullptr) {
            continue;
        }

        const auto& entries = babylog_page_->GetEntries(kEventQueries[i].type);
        const BabyLogEntry* latest = nullptr;
        for (const auto& entry : entries) {
            if (!ContainsAny(entry.content, kEventQueries[i].include, kEventQueries[i].include_count)) {
                continue;
            }
            if (kEventQueries[i].exclude != nullptr &&
                ContainsAny(entry.content, kEventQueries[i].exclude, kEventQueries[i].exclude_count)) {
                continue;
            }
            // Entries are stored chronologically, so the last match is the
            // most recent one.
            latest = &entry;
        }

        if (latest == nullptr) {
            lv_label_set_text(event_values_[i], "--");
            continue;
        }

        const int minutes = ElapsedMinutes(*latest, now_ms);
        if (minutes < 0) {
            lv_label_set_text(event_values_[i], "--");
            continue;
        }

        char value_buf[32] = {0};
        FormatElapsed(minutes, en, value_buf, sizeof(value_buf));
        lv_label_set_text(event_values_[i], value_buf);
    }
}

void ScreensaverPage::UpdateLanguage() {
    static const char* titles_cn[kNumEvents] = {
        "上次睡觉：", "上次喝奶：", "上次喝水：", "上次换尿布：", "上次拉臭臭："
    };
    static const char* titles_en[kNumEvents] = {
        "Last sleep:", "Last milk:", "Last water:", "Last diaper:", "Last poop:"
    };
    const bool en = (Application::GetInstance().GetLanguage() == "en");
    for (int i = 0; i < kNumEvents; ++i) {
        if (event_labels_[i] != nullptr) {
            lv_label_set_text(event_labels_[i], en ? titles_en[i] : titles_cn[i]);
        }
    }
}

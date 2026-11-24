#include "babylog_page.h"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <esp_log.h>

#include <ctime>
#include "settings.h"
#include "boards/babylog-s3-epaper-3.97/rtc_pcf85063.h"
#include "boards/babylog-s3-epaper-3.97/charge_status.h"

#include <lvgl.h>

#include "application.h"
#include "display.h"

// C accessors from board
extern "C" RtcPcf85063* BabyLogGetRtc();
extern "C" ChargeStatus::Snapshot BabyLogGetChargeSnapshot();

#include "babylog_header_cache.h"
volatile uint32_t g_babylog_charge_state = 0;

LV_FONT_DECLARE(BUILTIN_TEXT_FONT);
LV_FONT_DECLARE(SourceHanSansSC_Medium_slim);
LV_FONT_DECLARE(SourceHanSansSC_Regular_slim);

namespace {

constexpr char kTag[] = "BabyLogPage";

constexpr int kScreenWidth = 800;
constexpr int kScreenHeight = 480;
constexpr int kSideMargin = 16;
constexpr int kColumnGap = 12;
constexpr int kColumnWidth = (kScreenWidth - 2 * kSideMargin - 2 * kColumnGap) / 3;
constexpr int kColumnY = 56;
constexpr int kColumnHeight = kScreenHeight - kColumnY - kSideMargin;
constexpr int kColumnHeaderHeight = 52;
constexpr int kEntryHeight = 34;
constexpr int kScrollStepPx = kEntryHeight;

// Chinese keywords for intent recognition
const char* kFeedingKeywordsCN[] = {"奶", "牛奶", "喂奶", "吃奶", "水", "喝水", "辅食", "米粉", "粥", "食物", "吃饭", "吃"};
const char* kExcretingKeywordsCN[] = {"尿", "尿布", "大便", "拉屎", "排便", "嘘嘘", "臭臭", "粑粑", "尿尿", "换尿布"};
const char* kSleepingKeywordsCN[] = {"睡", "睡觉", "午睡", "小睡", "醒了", "醒来", "起床", "打盹", "打瞌睡"};

// English keywords for intent recognition
const char* kFeedingKeywordsEN[] = {"milk", "feed", "bottle", "water", "food", "eat", "hungry", "formula", "breastfeed", "nurse"};
const char* kExcretingKeywordsEN[] = {"poop", "pee", "diaper", "wet", "dirty", "stool", "change", "wet diaper", "poopy", "pooped"};
const char* kSleepingKeywordsEN[] = {"sleep", "nap", "bed", "asleep", "wake", "awake", "sleeping", "snooze", "rest", "doze"};

bool ContainsKeyword(const std::string& text, const char* const* keywords, size_t count) {
    std::string lower_text = text;
    std::transform(lower_text.begin(), lower_text.end(), lower_text.begin(), ::tolower);
    
    for (size_t i = 0; i < count; ++i) {
        std::string keyword = keywords[i];
        std::transform(keyword.begin(), keyword.end(), keyword.begin(), ::tolower);
        if (lower_text.find(keyword) != std::string::npos) {
            return true;
        }
    }
    return false;
}

}  // namespace

BabyLogPage::BabyLogPage()
    : feeding_entries_(), excreting_entries_(), sleeping_entries_() {
    LoadEntriesFromFlash();
}

BabyLogPage::~BabyLogPage() {
    if (screen_ != nullptr) {
        lv_obj_delete(screen_);
        screen_ = nullptr;
    }
}

void BabyLogPage::Build() {
    if (screen_ != nullptr) {
        return;
    }
    
    screen_ = lv_obj_create(nullptr);
    lv_obj_set_size(screen_, kScreenWidth, kScreenHeight);
    lv_obj_set_style_bg_color(screen_, lv_color_make(0xFF, 0xFF, 0xFF), 0);
    lv_obj_set_style_pad_all(screen_, 0, 0);
    lv_obj_set_style_border_width(screen_, 0, 0);
    
    // Header: two labels directly on screen (no container to avoid layout issues)
    time_label_ = lv_label_create(screen_);
    lv_obj_set_style_text_font(time_label_, &BUILTIN_TEXT_FONT, 0);
    lv_obj_set_pos(time_label_, kSideMargin, 13);
    lv_label_set_text(time_label_, "--:--");

    battery_label_ = lv_label_create(screen_);
    lv_obj_set_style_text_font(battery_label_, &lv_font_montserrat_14, 0);
    lv_obj_set_pos(battery_label_, 724, 13);
    lv_label_set_text(battery_label_, "?%");

    // WiFi status label (left of battery)
    wifi_label_ = lv_label_create(screen_);
    lv_obj_set_style_text_font(wifi_label_, &lv_font_montserrat_14, 0);
    lv_obj_set_pos(wifi_label_, 676, 13);
    lv_label_set_text(wifi_label_, "");

    for (int i = 0; i < kNumColumns; ++i) {
        int x = kSideMargin + i * (kColumnWidth + kColumnGap);
        
        // Column container
        column_containers_[i] = lv_obj_create(screen_);
        lv_obj_set_size(column_containers_[i], kColumnWidth, kColumnHeight);
        lv_obj_set_pos(column_containers_[i], x, kColumnY);
        lv_obj_set_style_bg_color(column_containers_[i], lv_color_make(0xFF, 0xFF, 0xFF), 0);
        lv_obj_set_style_border_width(column_containers_[i], 1, 0);
        lv_obj_set_style_border_color(column_containers_[i], lv_color_make(0xC0, 0xC0, 0xC0), 0);
        lv_obj_set_style_pad_all(column_containers_[i], 2, 0);
        
        // Column header
        const char* titles_cn[] = {"喂养", "排泄", "睡眠"};
        const char* titles_en[] = {"Feeding", "Excreting", "Sleeping"};
        CreateColumnHeader(column_containers_[i], i, titles_cn[i], titles_en[i]);
        // Scrollable content area — flex column so entry items auto-stack
        // vertically and the container scrolls when content overflows.
        column_scrolls_[i] = lv_obj_create(column_containers_[i]);
        lv_obj_set_size(column_scrolls_[i], kColumnWidth - 12,
                        kColumnHeight - kColumnHeaderHeight - 8);
        lv_obj_set_pos(column_scrolls_[i], 4, kColumnHeaderHeight + 4);
        lv_obj_set_style_bg_color(column_scrolls_[i], lv_color_make(0xFF, 0xFF, 0xFF), 0);
        lv_obj_set_style_border_width(column_scrolls_[i], 0, 0);
        lv_obj_set_style_pad_all(column_scrolls_[i], 0, 0);
        lv_obj_set_style_pad_gap(column_scrolls_[i], 0, 0);
        lv_obj_set_flex_flow(column_scrolls_[i], LV_FLEX_FLOW_COLUMN);
    }

    // Highlight the initial active column.
    SetActiveColumn(active_column_);
}

void BabyLogPage::CreateColumnHeader(lv_obj_t* parent, int col_index, const char* title_cn, const char* title_en) {
    // Header background — grey for unselected, column color when active
    column_headers_[col_index] = lv_obj_create(parent);
    lv_obj_set_size(column_headers_[col_index], lv_pct(100), kColumnHeaderHeight);
    lv_obj_set_pos(column_headers_[col_index], 0, 0);
    lv_obj_set_style_bg_color(column_headers_[col_index], lv_color_make(0x80, 0x80, 0x80), 0);
    lv_obj_set_style_border_width(column_headers_[col_index], 0, 0);
    lv_obj_set_style_radius(column_headers_[col_index], 4, 0);
    
    // Title (Chinese by default; English when the language setting is "en").
    const bool en = (Application::GetInstance().GetLanguage() == "en");
    lv_obj_t* label_cn = lv_label_create(column_headers_[col_index]);
    lv_label_set_text(label_cn, en ? title_en : title_cn);
    lv_obj_set_style_text_font(label_cn, &SourceHanSansSC_Medium_slim, 0);
    lv_obj_set_style_text_color(label_cn, lv_color_make(0xFF, 0xFF, 0xFF), 0);
    lv_obj_center(label_cn);
}

void BabyLogPage::UpdateColumnHeaders() {
    static const char* titles_cn[] = {"喂养", "排泄", "睡眠"};
    static const char* titles_en[] = {"Feeding", "Excreting", "Sleeping"};
    const bool en = (Application::GetInstance().GetLanguage() == "en");
    for (int i = 0; i < kNumColumns; ++i) {
        if (column_headers_[i] == nullptr) {
            continue;
        }
        lv_obj_t* label = lv_obj_get_child(column_headers_[i], 0);
        if (label != nullptr) {
            lv_label_set_text(label, en ? titles_en[i] : titles_cn[i]);
        }
    }
}

void BabyLogPage::CreateEntryItem(lv_obj_t* parent, const BabyLogEntry& entry, int index) {
    (void)index;

    lv_obj_t* item = lv_obj_create(parent);
    lv_obj_set_size(item, lv_pct(100), kEntryHeight);
    lv_obj_set_style_bg_color(item, lv_color_make(0xF5, 0xF5, 0xF5), 0);
    lv_obj_set_style_border_width(item, 0, 0);
    lv_obj_set_style_radius(item, 3, 0);
    lv_obj_set_style_pad_all(item, 2, 0);
    lv_obj_set_style_pad_gap(item, 4, 0);
    lv_obj_set_flex_flow(item, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(item, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_START);

    // Time label (ASCII, small gray font)
    lv_obj_t* time_label = lv_label_create(item);
    lv_label_set_text_fmt(time_label, "[%s]", entry.time.c_str());
    lv_obj_set_style_text_font(time_label, &BUILTIN_TEXT_FONT, 0);
    lv_obj_set_style_text_color(time_label, lv_color_make(0x80, 0x80, 0x80), 0);

    // Content label (Chinese, 16px CJK font)
    lv_obj_t* content_label = lv_label_create(item);
    lv_label_set_text(content_label, entry.content.c_str());
    lv_obj_set_style_text_font(content_label, &SourceHanSansSC_Regular_slim, 0);
    lv_obj_set_style_text_color(content_label, lv_color_make(0x00, 0x00, 0x00), 0);
}

void BabyLogPage::OnShow() {
    ESP_LOGI(kTag, "BabyLog page shown");
    UpdateColumnHeaders();
    RenderPage();
}

void BabyLogPage::OnHide() {
    ESP_LOGI(kTag, "BabyLog page hidden");
}

uint32_t BabyLogPage::GetColumnColor(int col_index) {
    switch (col_index) {
        case 0: return feeding_color_;    // Green
        case 1: return excreting_color_;   // Orange
        case 2: return sleeping_color_;    // Blue
        default: return 0x808080;
    }
}

bool BabyLogPage::HandleEvent(const UiPageEvent& event) {
    switch (event.type) {
        case UiPageEventType::Custom:
            if (event.text != nullptr) {
                AddEntry(event.text);
                return true;
            }
            return false;
        case UiPageEventType::NavUp:
            ScrollActiveColumn(-kScrollStepPx);
            return true;
        case UiPageEventType::NavDown:
            ScrollActiveColumn(+kScrollStepPx);
            return true;
        case UiPageEventType::ConfirmClick:
            SetActiveColumn((active_column_ + 1) % kNumColumns);
            return true;
        case UiPageEventType::TimeTick:
            UpdateHeader();
            return true;
        default:
            return false;
    }
}

void BabyLogPage::OnThemeChanged(Theme* theme) {
    (void)theme;
    // Re-render with theme updates if needed
    RenderPage();
}

BabyLogEntryType BabyLogPage::AutoSort(const std::string& voice_text) {
    return RecognizeIntent(voice_text);
}

BabyLogEntryType BabyLogPage::RecognizeIntent(const std::string& text) {
    // Check feeding first (most common)
    if (IsFeeding(text)) {
        return BabyLogEntryType::Feeding;
    }
    
    // Check excreting
    if (IsExcreting(text)) {
        return BabyLogEntryType::Excreting;
    }
    
    // Check sleeping
    if (IsSleeping(text)) {
        return BabyLogEntryType::Sleeping;
    }
    
    // Default to feeding if unclear
    ESP_LOGW(kTag, "Could not categorize: %s, defaulting to Feeding", text.c_str());
    return BabyLogEntryType::Feeding;
}

bool BabyLogPage::IsFeeding(const std::string& text) {
    if (ContainsKeyword(text, kFeedingKeywordsCN, 
                        sizeof(kFeedingKeywordsCN) / sizeof(kFeedingKeywordsCN[0]))) {
        return true;
    }
    if (ContainsKeyword(text, kFeedingKeywordsEN,
                        sizeof(kFeedingKeywordsEN) / sizeof(kFeedingKeywordsEN[0]))) {
        return true;
    }
    return false;
}

bool BabyLogPage::IsExcreting(const std::string& text) {
    if (ContainsKeyword(text, kExcretingKeywordsCN,
                        sizeof(kExcretingKeywordsCN) / sizeof(kExcretingKeywordsCN[0]))) {
        return true;
    }
    if (ContainsKeyword(text, kExcretingKeywordsEN,
                        sizeof(kExcretingKeywordsEN) / sizeof(kExcretingKeywordsEN[0]))) {
        return true;
    }
    return false;
}

bool BabyLogPage::IsSleeping(const std::string& text) {
    if (ContainsKeyword(text, kSleepingKeywordsCN,
                        sizeof(kSleepingKeywordsCN) / sizeof(kSleepingKeywordsCN[0]))) {
        return true;
    }
    if (ContainsKeyword(text, kSleepingKeywordsEN,
                        sizeof(kSleepingKeywordsEN) / sizeof(kSleepingKeywordsEN[0]))) {
        return true;
    }
    return false;
}

std::string BabyLogPage::GetCurrentTimeStr() {
    auto now = std::chrono::system_clock::now();
    auto time_t_now = std::chrono::system_clock::to_time_t(now);
    struct tm timeinfo;
    localtime_r(&time_t_now, &timeinfo);
    
    char buf[6];
    strftime(buf, sizeof(buf), "%H:%M", &timeinfo);
    return std::string(buf);
}

void BabyLogPage::AddEntry(const std::string& voice_text) {
    BabyLogEntryType type = AutoSort(voice_text);
    std::string time_str = GetCurrentTimeStr();
    // Wall-clock epoch carries the full date so the screensaver can measure
    // the gap across midnight; the visible stamp stays HH:MM.
    const uint64_t epoch_ms = static_cast<uint64_t>(time(nullptr)) * 1000ULL;

    BabyLogEntry entry(type, voice_text, time_str, epoch_ms);
    
    // Add to appropriate vector
    switch (type) {
        case BabyLogEntryType::Feeding:
            feeding_entries_.push_back(entry);
            if (feeding_entries_.size() > kMaxEntriesPerColumn) {
                feeding_entries_.erase(feeding_entries_.begin());
            }
            break;
        case BabyLogEntryType::Excreting:
            excreting_entries_.push_back(entry);
            if (excreting_entries_.size() > kMaxEntriesPerColumn) {
                excreting_entries_.erase(excreting_entries_.begin());
            }
            break;
        case BabyLogEntryType::Sleeping:
            sleeping_entries_.push_back(entry);
            if (sleeping_entries_.size() > kMaxEntriesPerColumn) {
                sleeping_entries_.erase(sleeping_entries_.begin());
            }
            break;
    }
    
    ESP_LOGI(kTag, "Added entry to column %d: %s", static_cast<int>(type), voice_text.c_str());
    SaveEntriesToFlash();
    RenderPage();
}

const std::vector<BabyLogEntry>& BabyLogPage::GetEntries(BabyLogEntryType type) const {
    switch (type) {
        case BabyLogEntryType::Feeding:
            return feeding_entries_;
        case BabyLogEntryType::Excreting:
            return excreting_entries_;
        case BabyLogEntryType::Sleeping:
            return sleeping_entries_;
        default:
            static std::vector<BabyLogEntry> empty;
            return empty;
    }
}

void BabyLogPage::ClearAllEntries() {
    feeding_entries_.clear();
    excreting_entries_.clear();
    sleeping_entries_.clear();
    SaveEntriesToFlash();
    RenderPage();
}

// ---- NVS persistence ----
//
// Format per entry:  "type|epoch_ms|time|content"
// Entries joined with '\n'.  Stored in namespace "babylog_data" under
// keys "feed", "excr", "sleep".

namespace {

constexpr char kDataNs[]  = "babylog_data";
constexpr char kKeyFeed[] = "feed";
constexpr char kKeyExcr[] = "excr";
constexpr char kKeySleep[] = "sleep";

std::string SerializeEntries(const std::vector<BabyLogEntry>& entries) {
    std::string out;
    for (const auto& e : entries) {
        char typeCh = 'F';
        if (e.type == BabyLogEntryType::Excreting) typeCh = 'E';
        else if (e.type == BabyLogEntryType::Sleeping) typeCh = 'S';
        out += typeCh;
        out += '|';
        out += std::to_string(e.epoch_ms);
        out += '|';
        out += e.time;
        out += '|';
        // Replace newlines in content to avoid breaking the format
        std::string content = e.content;
        std::replace(content.begin(), content.end(), '\n', ' ');
        out += content;
        out += '\n';
    }
    return out;
}

std::vector<BabyLogEntry> DeserializeEntries(const std::string& blob) {
    std::vector<BabyLogEntry> result;
    size_t pos = 0;
    while (pos < blob.size()) {
        size_t eol = blob.find('\n', pos);
        if (eol == std::string::npos) eol = blob.size();
        std::string line = blob.substr(pos, eol - pos);
        pos = eol + 1;

        // Parse: type|timestamp|time|content
        size_t p1 = line.find('|');
        if (p1 == std::string::npos) continue;
        size_t p2 = line.find('|', p1 + 1);
        if (p2 == std::string::npos) continue;
        size_t p3 = line.find('|', p2 + 1);
        if (p3 == std::string::npos) continue;

        char typeCh = line[0];
        BabyLogEntryType type = BabyLogEntryType::Feeding;
        if (typeCh == 'E') type = BabyLogEntryType::Excreting;
        else if (typeCh == 'S') type = BabyLogEntryType::Sleeping;

        uint64_t ts = std::stoull(line.substr(p1 + 1, p2 - p1 - 1));
        std::string time_str = line.substr(p2 + 1, p3 - p2 - 1);
        std::string content = line.substr(p3 + 1);

        result.emplace_back(type, content, time_str, ts);
    }
    return result;
}

}  // namespace

void BabyLogPage::SaveEntriesToFlash() {
    Settings s(kDataNs, true);
    s.SetString(kKeyFeed,  SerializeEntries(feeding_entries_));
    s.SetString(kKeyExcr,  SerializeEntries(excreting_entries_));
    s.SetString(kKeySleep, SerializeEntries(sleeping_entries_));
    ESP_LOGI(kTag, "Entries saved to flash (feed=%zu excr=%zu sleep=%zu)",
             feeding_entries_.size(), excreting_entries_.size(), sleeping_entries_.size());
}

void BabyLogPage::LoadEntriesFromFlash() {
    Settings s(kDataNs, false);
    feeding_entries_   = DeserializeEntries(s.GetString(kKeyFeed, ""));
    excreting_entries_ = DeserializeEntries(s.GetString(kKeyExcr, ""));
    sleeping_entries_  = DeserializeEntries(s.GetString(kKeySleep, ""));
    ESP_LOGI(kTag, "Entries loaded from flash (feed=%zu excr=%zu sleep=%zu)",
             feeding_entries_.size(), excreting_entries_.size(), sleeping_entries_.size());
}

void BabyLogPage::RenderPage() {
    if (screen_ == nullptr) {
        return;
    }
    
    // Clear and rebuild scroll areas
    for (int i = 0; i < kNumColumns; ++i) {
        if (column_scrolls_[i] != nullptr) {
            lv_obj_clean(column_scrolls_[i]);
        }
    }
    
    // Populate each column (flex column layout handles vertical stacking)
    const auto& feeding = GetEntries(BabyLogEntryType::Feeding);
    const auto& excreting = GetEntries(BabyLogEntryType::Excreting);
    const auto& sleeping = GetEntries(BabyLogEntryType::Sleeping);

    for (size_t j = 0; j < feeding.size(); ++j) {
        CreateEntryItem(column_scrolls_[0], feeding[j], j);
    }
    for (size_t j = 0; j < excreting.size(); ++j) {
        CreateEntryItem(column_scrolls_[1], excreting[j], j);
    }
    for (size_t j = 0; j < sleeping.size(); ++j) {
        CreateEntryItem(column_scrolls_[2], sleeping[j], j);
    }
    
    UpdateHeader();
}

void BabyLogPage::UpdateHeader() {
    if (time_label_ == nullptr || battery_label_ == nullptr) {
        return;
    }

    // Date/time — use system clock (RTC I2C hangs in light sleep)
    char time_buf[32] = {0};
    tm timeinfo = {};
    auto now = std::chrono::system_clock::now();
    auto time_t_now = std::chrono::system_clock::to_time_t(now);
    localtime_r(&time_t_now, &timeinfo);
    const bool en = (Application::GetInstance().GetLanguage() == "en");
    if (en) {
        strftime(time_buf, sizeof(time_buf), "%b %d %Y %H:%M", &timeinfo);
    } else {
        strftime(time_buf, sizeof(time_buf), "%Y年%m月%d日 %H:%M", &timeinfo);
    }
    lv_label_set_text(time_label_, time_buf);

    // Battery — use global cache (avoid Board::GetInstance() from LVGL task)
    uint8_t pct = babylog_battery_percent();
    bool charging = babylog_charge_charging();
    bool full = babylog_charge_full();
    bool pwr = babylog_charge_power_present();

    const char* icon;
    if (full || pct >= 90) {
        icon = LV_SYMBOL_BATTERY_FULL;
    } else if (pct >= 60) {
        icon = LV_SYMBOL_BATTERY_3;
    } else if (pct >= 40) {
        icon = LV_SYMBOL_BATTERY_2;
    } else if (pct >= 20) {
        icon = LV_SYMBOL_BATTERY_1;
    } else {
        icon = LV_SYMBOL_BATTERY_EMPTY;
    }

    char bat_buf[24] = {0};
    if (pct <= 100) {
        snprintf(bat_buf, sizeof(bat_buf), "%s %d%%", icon, pct);
    } else {
        // Percent not yet available — fall back to status text
        if (full) {
            snprintf(bat_buf, sizeof(bat_buf), "%s Full", LV_SYMBOL_BATTERY_FULL);
        } else if (charging) {
            snprintf(bat_buf, sizeof(bat_buf), "%s Chg", LV_SYMBOL_BATTERY_3);
        } else if (pwr) {
            snprintf(bat_buf, sizeof(bat_buf), "%s PWR", LV_SYMBOL_BATTERY_FULL);
        } else {
            snprintf(bat_buf, sizeof(bat_buf), "%s BAT", LV_SYMBOL_BATTERY_EMPTY);
        }
    }
    lv_label_set_text(battery_label_, bat_buf);

    // WiFi status icon (left of battery)
    if (wifi_label_ != nullptr) {
        lv_label_set_text(wifi_label_,
                          Application::GetInstance().IsWifiConnected() ? LV_SYMBOL_WIFI : "");
    }
}

void BabyLogPage::SetActiveColumn(int idx) {
    if (idx < 0 || idx >= kNumColumns) {
        return;
    }
    active_column_ = idx;
    for (int i = 0; i < kNumColumns; ++i) {
        if (column_containers_[i] == nullptr) {
            continue;
        }
        const bool active = (i == idx);
        lv_obj_set_style_border_width(column_containers_[i], active ? 3 : 1, 0);
        uint32_t c = GetColumnColor(i);
        lv_obj_set_style_border_color(column_containers_[i],
                                      lv_color_make((c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF), 0);
        // Header: black when selected, light grey when unselected
        if (column_headers_[i] != nullptr) {
            if (active) {
                lv_obj_set_style_bg_color(column_headers_[i], lv_color_make(0x00, 0x00, 0x00), 0);
            } else {
                lv_obj_set_style_bg_color(column_headers_[i], lv_color_make(0x80, 0x80, 0x80), 0);
            }
            // Text always white
            lv_obj_t *label = lv_obj_get_child(column_headers_[i], 0);
            if (label) {
                lv_obj_set_style_text_color(label, lv_color_make(0xFF, 0xFF, 0xFF), 0);
            }
        }
    }
    ESP_LOGI(kTag, "Active column -> %d", idx);
}

void BabyLogPage::ScrollActiveColumn(int delta_y) {
    lv_obj_t* col = column_scrolls_[active_column_];
    if (col == nullptr) {
        return;
    }
    lv_obj_scroll_by(col, 0, delta_y, LV_ANIM_OFF);
    ESP_LOGI(kTag, "Scroll col=%d dy=%d", active_column_, delta_y);
}

#ifndef BABYLOG_PAGE_H_
#define BABYLOG_PAGE_H_

#include <string>
#include <vector>
#include <memory>
#include <chrono>

#include "ui_page.h"

/**
 * BabyLog Entry Types
 */
enum class BabyLogEntryType : uint8_t {
    Feeding = 0,   // Milk, water, food
    Excreting = 1, // Poop, pee
    Sleeping = 2,  // Sleep
};

/**
 * A single baby log entry
 */
struct BabyLogEntry {
    BabyLogEntryType type;
    std::string content;        // Original voice input
    std::string time;           // Formatted time HH:MM, shown next to the entry
    uint64_t epoch_ms;          // Wall-clock epoch in ms (date + time); 0 = unknown

    BabyLogEntry(BabyLogEntryType t, const std::string& c, const std::string& tm, uint64_t ts)
        : type(t), content(c), time(tm), epoch_ms(ts) {}
};

/**
 * BabyLogPage - 3-column baby monitoring notepad
 * 
 * Column 0: Feeding (milk/water/food)
 * Column 1: Excreting (poop/pee)
 * Column 2: Sleeping
 */
class BabyLogPage : public IUiPage {
public:
    BabyLogPage();
    ~BabyLogPage() override;

    // IUiPage interface
    UiPageId Id() const override { return UiPageId::BabyLog; }
    const char* Name() const override { return "BabyLog"; }
    void Build() override;
    lv_obj_t* Screen() const override { return screen_; }
    void OnShow() override;
    void OnHide() override;
    bool HandleEvent(const UiPageEvent& event) override;
    void OnThemeChanged(Theme* theme) override;

    // Add a new entry from voice input
    void AddEntry(const std::string& voice_text);
    
    // Get entries for a specific column
    const std::vector<BabyLogEntry>& GetEntries(BabyLogEntryType type) const;
    
    // Clear all entries
    void ClearAllEntries();
    
    // Persist entries to NVS flash and load them back on boot.
    void SaveEntriesToFlash();
    void LoadEntriesFromFlash();
    
    // Auto-sort voice text into appropriate category
    BabyLogEntryType AutoSort(const std::string& voice_text);

private:
    // Column configuration
    static constexpr int kNumColumns = 3;
    static constexpr int kMaxEntriesPerColumn = 10;
    
    // Intent recognition for auto-sorting (English and Chinese)
    BabyLogEntryType RecognizeIntent(const std::string& text);
    
    // Check if text contains keywords for each category
    bool IsFeeding(const std::string& text);
    bool IsExcreting(const std::string& text);
    bool IsSleeping(const std::string& text);
    
    // Get current time as string
    std::string GetCurrentTimeStr();
    
    // Render the page with 3 columns
    void RenderPage();
    
    // Create column header
    void CreateColumnHeader(lv_obj_t* parent, int col_index, const char* title_cn, const char* title_en);

    // Re-apply column-header text for the current language (called on show /
    // language change since headers are built once).
    void UpdateColumnHeaders();
    
    // Create entry item
    void CreateEntryItem(lv_obj_t* parent, const BabyLogEntry& entry, int index);

    // Update header bar (date/time + battery)
    void UpdateHeader();

    // LVGL objects
    lv_obj_t* screen_ = nullptr;
    lv_obj_t* time_label_ = nullptr;
    lv_obj_t* battery_label_ = nullptr;
    lv_obj_t* wifi_label_ = nullptr;
    lv_obj_t* column_containers_[kNumColumns] = {nullptr};
    lv_obj_t* column_headers_[kNumColumns] = {nullptr};
    lv_obj_t* column_scrolls_[kNumColumns] = {nullptr};

    // Currently focused column for button navigation (0=Feeding,1=Excreting,2=Sleeping)
    int active_column_ = 0;

    // Button-driven navigation helpers
    void SetActiveColumn(int idx);
    void ScrollActiveColumn(int delta_y);
    
    // Entry storage
    std::vector<BabyLogEntry> feeding_entries_;
    std::vector<BabyLogEntry> excreting_entries_;
    std::vector<BabyLogEntry> sleeping_entries_;
    
    // Theme colors
    uint32_t text_color_ = 0x000000;
    uint32_t bg_color_ = 0xFFFFFF;
    uint32_t header_bg_color_ = 0xE0E0E0;
    uint32_t feeding_color_ = 0x4CAF50;   // Green
    uint32_t excreting_color_ = 0xFF9800; // Orange
    uint32_t sleeping_color_ = 0x2196F3;  // Blue
    
    // Column colors for visual distinction
    uint32_t GetColumnColor(int col_index);
};

#endif  // BABYLOG_PAGE_H_

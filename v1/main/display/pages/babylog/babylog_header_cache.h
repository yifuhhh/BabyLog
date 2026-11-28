#ifndef BABYLOG_HEADER_CACHE_H_
#define BABYLOG_HEADER_CACHE_H_

#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

// Packed charge state for header display, updated by LED task, read by LVGL task.
// Bit 0: charging, Bit 1: full, Bit 2: power_present
// Bits 8-15: battery percent (0-100)
extern volatile uint32_t g_babylog_charge_state;

static inline void babylog_set_charge_state(bool charging, bool full, bool power_present) {
    uint32_t pct = (g_babylog_charge_state >> 8) & 0xFF;
    g_babylog_charge_state = (charging ? 1u : 0u) | (full ? 2u : 0u) | (power_present ? 4u : 0u) | (pct << 8);
}

static inline void babylog_set_battery_percent(uint8_t pct) {
    uint32_t flags = g_babylog_charge_state & 0xFF;
    g_babylog_charge_state = flags | ((uint32_t)pct << 8);
}

static inline uint8_t babylog_battery_percent(void) { return (g_babylog_charge_state >> 8) & 0xFF; }
static inline bool babylog_charge_charging(void) { return g_babylog_charge_state & 1u; }
static inline bool babylog_charge_full(void) { return g_babylog_charge_state & 2u; }
static inline bool babylog_charge_power_present(void) { return g_babylog_charge_state & 4u; }

#ifdef __cplusplus
}
#endif

#endif  // BABYLOG_HEADER_CACHE_H_
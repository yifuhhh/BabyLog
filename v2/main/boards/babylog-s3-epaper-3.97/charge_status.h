#pragma once

#include <atomic>
#include <cstdint>

// Charge state reported by the TG28 (AXP2101-compatible) PMIC. The board polls
// the PMIC and pushes updates through Update(); UI code reads Get().
class ChargeStatus {
public:
    enum class State : uint8_t {
        kNoPower = 0,
        kCharging = 1,
        kFull = 2,
        kNoBattery = 3,
    };

    struct Snapshot {
        State state;
        bool power_present;
        bool charging;   // UI charging indicator (includes no-battery)
        bool full;
        bool no_battery;
        uint8_t percent;
    };

    void Update(bool power_present, bool charging, bool full, bool no_battery,
                uint8_t percent);
    Snapshot Get() const;

private:
    static uint64_t Pack(State state, bool power_present, bool charging, bool full,
                         bool no_battery, uint8_t percent);
    static Snapshot Unpack(uint64_t v);

    std::atomic<uint64_t> snapshot_{0};
};

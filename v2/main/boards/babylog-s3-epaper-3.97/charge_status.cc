#include "charge_status.h"

void ChargeStatus::Update(bool power_present, bool charging, bool full, bool no_battery,
                          uint8_t percent) {
    State state = State::kNoPower;
    if (no_battery) {
        state = State::kNoBattery;
    } else if (full) {
        state = State::kFull;
    } else if (charging) {
        state = State::kCharging;
    } else if (power_present) {
        state = State::kCharging;
    }
    snapshot_.store(Pack(state, power_present, charging, full, no_battery, percent));
}

ChargeStatus::Snapshot ChargeStatus::Get() const {
    return Unpack(snapshot_.load());
}

uint64_t ChargeStatus::Pack(State state, bool power_present, bool charging, bool full,
                            bool no_battery, uint8_t percent) {
    return static_cast<uint64_t>(state) | (power_present ? 1ull << 8 : 0) |
           (charging ? 1ull << 9 : 0) | (full ? 1ull << 10 : 0) |
           (no_battery ? 1ull << 11 : 0) | (static_cast<uint64_t>(percent) << 16);
}

ChargeStatus::Snapshot ChargeStatus::Unpack(uint64_t v) {
    Snapshot s = {};
    s.state = static_cast<State>(v & 0xFF);
    s.power_present = (v >> 8) & 1;
    s.charging = (v >> 9) & 1;
    s.full = (v >> 10) & 1;
    s.no_battery = (v >> 11) & 1;
    s.percent = (v >> 16) & 0xFF;
    return s;
}

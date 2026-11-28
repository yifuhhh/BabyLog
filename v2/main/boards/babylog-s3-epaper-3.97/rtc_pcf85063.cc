#include "rtc_pcf85063.h"

#include <driver/gpio.h>
#include <esp_log.h>

namespace {
constexpr uint8_t kRegCtrl2 = 0x01;
constexpr uint8_t kRegSeconds = 0x04;
constexpr uint8_t kRegMinutes = 0x05;
constexpr uint8_t kRegHours = 0x06;
constexpr uint8_t kRegDays = 0x07;
constexpr uint8_t kRegWeekdays = 0x08;
constexpr uint8_t kRegMonths = 0x09;
constexpr uint8_t kRegYears = 0x0A;

constexpr uint8_t kSecondsOscillatorStop = 1 << 7;  // OS flag

constexpr char kTag[] = "RtcPcf85063";
}  // namespace

RtcPcf85063::RtcPcf85063(i2c_master_bus_handle_t i2c_bus, uint8_t addr)
    : I2cDevice(i2c_bus, addr) {}

bool RtcPcf85063::Init(gpio_num_t int_gpio) {
    if (int_gpio != GPIO_NUM_NC) {
        gpio_config_t cfg = {};
        cfg.pin_bit_mask = 1ULL << int_gpio;
        cfg.mode = GPIO_MODE_INPUT;
        cfg.pull_up_en = GPIO_PULLUP_ENABLE;
        cfg.pull_down_en = GPIO_PULLDOWN_DISABLE;
        cfg.intr_type = GPIO_INTR_DISABLE;
        if (gpio_config(&cfg) != ESP_OK) {
            ESP_LOGE(kTag, "Failed to config RTC INT GPIO");
            return false;
        }
    }

    // Clear the alarm flag (AF, bit 6 of CONTROL_2) so a stale alarm does not
    // hold INT low. Alarm interrupts stay disabled.
    uint8_t ctrl2 = ReadReg(kRegCtrl2);
    WriteReg(kRegCtrl2, ctrl2 & ~0xC0);
    return true;
}

bool RtcPcf85063::SetTime(const tm& local_tm) {
    WriteReg(kRegSeconds, ToBcd(local_tm.tm_sec) & 0x7F);  // also clears OS
    WriteReg(kRegMinutes, ToBcd(local_tm.tm_min) & 0x7F);
    WriteReg(kRegHours, ToBcd(local_tm.tm_hour) & 0x3F);
    WriteReg(kRegDays, ToBcd(local_tm.tm_mday) & 0x3F);
    WriteReg(kRegWeekdays, ToBcd(local_tm.tm_wday) & 0x07);
    WriteReg(kRegMonths, ToBcd(local_tm.tm_mon + 1) & 0x1F);
    WriteReg(kRegYears, ToBcd(local_tm.tm_year % 100));
    return true;
}

bool RtcPcf85063::GetTime(tm& out_local_tm) {
    uint8_t buf[7] = {};
    ReadRegs(kRegSeconds, buf, sizeof(buf));

    out_local_tm.tm_sec = FromBcd(buf[0] & 0x7F);
    out_local_tm.tm_min = FromBcd(buf[1] & 0x7F);
    out_local_tm.tm_hour = FromBcd(buf[2] & 0x3F);
    out_local_tm.tm_mday = FromBcd(buf[3] & 0x3F);
    out_local_tm.tm_wday = FromBcd(buf[4] & 0x07);
    out_local_tm.tm_mon = FromBcd(buf[5] & 0x1F) - 1;
    out_local_tm.tm_year = FromBcd(buf[6]) + 100;

    if (buf[0] & kSecondsOscillatorStop) {
        ESP_LOGW(kTag, "RTC oscillator stop flag set, time may be invalid");
        return false;
    }
    return true;
}

uint8_t RtcPcf85063::ToBcd(int value) {
    return static_cast<uint8_t>(((value / 10) << 4) | (value % 10));
}

int RtcPcf85063::FromBcd(uint8_t value) {
    return ((value >> 4) * 10) + (value & 0x0F);
}

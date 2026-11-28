#ifndef BABYLOG_RTC_PCF85063_H
#define BABYLOG_RTC_PCF85063_H

#include <driver/gpio.h>
#include <driver/i2c_master.h>

#include <ctime>

#include "boards/common/i2c_device.h"

// PCF85063 real-time clock (Waveshare ESP32-S3-ePaper-3.97, I2C addr 0x51).
// Only time keeping is used by BabyLog; alarm/timer features are not wired up.
class RtcPcf85063 : public I2cDevice {
public:
    RtcPcf85063(i2c_master_bus_handle_t i2c_bus, uint8_t addr);

    bool Init(gpio_num_t int_gpio);
    bool SetTime(const tm& local_tm);
    bool GetTime(tm& out_local_tm);

private:
    static uint8_t ToBcd(int value);
    static int FromBcd(uint8_t value);
};

#endif // BABYLOG_RTC_PCF85063_H

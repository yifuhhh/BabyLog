#ifndef __BOARD_POWER_BSP_H__
#define __BOARD_POWER_BSP_H__

#include <atomic>

class ChargeStatus;

class BoardPowerBsp {
private:
    const int epdPowerPin_;
    const int audioPowerPin_;
    const int audioAmpPin_;
    const int vbatPowerPin_;
    ChargeStatus* charge_status_ = nullptr;
    std::atomic<bool> button_led_{false};  // true = LED on (BOOT pressed)

    static void PowerLedTask(void *arg);

public:
    BoardPowerBsp(int epdPowerPin, int audioPowerPin, int audioAmpPin, int vbatPowerPin,
                  ChargeStatus* charge_status);
    ~BoardPowerBsp();
    void PowerEpdOn();
    void PowerEpdOff();
    void PowerAudioOn();
    void PowerAudioOff();
    void PowerAmpOn();
    void PowerAmpOff();
    void VbatPowerOn();
    void VbatPowerOff();
    void SetButtonLed(bool on);  // Called on BOOT press/release
};

#endif

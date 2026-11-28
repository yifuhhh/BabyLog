#include <stdio.h>
#include <driver/gpio.h>
#include <esp_log.h>
#include <esp_timer.h>
#include "rom/ets_sys.h"
#include <freertos/FreeRTOS.h>
#include "board_power_bsp.h"
#include "charge_status.h"
#include "display/pages/babylog/babylog_header_cache.h"

// Reads battery percentage from ADC (safe from core 0, not from LVGL task)
extern "C" uint8_t BabyLogReadBatteryPercent(void);

static constexpr char* kLedTag = (char*)"PowerLed";

// LED is active-LOW: GPIO3=0 → ON, GPIO3=1 → OFF
static constexpr int kSteadyDuty = 70;  // 70% brightness for steady ON states

// Helper: set LED fully on/off using the gpio_hold pattern that works on this board
static inline void led_set(bool on) {
    gpio_hold_dis((gpio_num_t)GPIO_NUM_3);
    gpio_set_level(GPIO_NUM_3, on ? 0 : 1);
    gpio_hold_en((gpio_num_t)GPIO_NUM_3);
}

// Helper: software PWM at given duty (0-100) for duration_ms, 100Hz (10ms cycle)
static inline void led_pwm(int duty_pct, int duration_ms) {
    int on_us  = duty_pct * 100;       // 0–10000 µs
    int off_us = (100 - duty_pct) * 100;
    int cycles = duration_ms / 10;     // 10ms per cycle
    for (int c = 0; c < cycles; c++) {
        if (on_us > 0) {
            gpio_hold_dis((gpio_num_t)GPIO_NUM_3);
            gpio_set_level(GPIO_NUM_3, 0);  // LED ON
            ets_delay_us(on_us);
        }
        if (off_us > 0) {
            gpio_set_level(GPIO_NUM_3, 1);  // LED OFF
            gpio_hold_en((gpio_num_t)GPIO_NUM_3);
            ets_delay_us(off_us);
        }
    }
}

void BoardPowerBsp::PowerLedTask(void *arg) {
    auto* self = static_cast<BoardPowerBsp*>(arg);

    // Configure GPIO3 (LED) as output with pullup
    gpio_config_t gpio_conf = {};
    gpio_conf.intr_type     = GPIO_INTR_DISABLE;
    gpio_conf.mode          = GPIO_MODE_OUTPUT;
    gpio_conf.pin_bit_mask  = (0x1ULL << GPIO_NUM_3);
    gpio_conf.pull_down_en  = GPIO_PULLDOWN_DISABLE;
    gpio_conf.pull_up_en    = GPIO_PULLUP_ENABLE;
    gpio_config(&gpio_conf);

    // LED OFF on startup
    led_set(false);

    // Breathing pattern: 22 steps (0→67→0% duty), each step 150ms
    // Max brightness = 2/3 (67%). Software PWM at ~100Hz: 15 cycles of 10ms per step.
    static const int kBreath[] = {
        2, 5, 10, 17, 25, 35, 44, 52, 59, 63,
        67, 63, 59, 52, 44, 35, 25, 17, 10, 5, 2, 0
    };
    const int kBreathLen = sizeof(kBreath) / sizeof(kBreath[0]);

    bool last_button = false;
    bool last_charging = false;
    int battery_read_counter = 0;

    for (;;) {
        ChargeStatus::Snapshot snap{};
        const bool has_status = self && self->charge_status_;
        // Update charge status before reading
        if (has_status) {
            self->charge_status_->Tick(esp_timer_get_time() / 1000);
            snap = self->charge_status_->Get();
        }

        bool button_led = self->button_led_.load(std::memory_order_relaxed);
        bool charging = has_status && snap.charging && !snap.full;

        // Update global charge state cache for header display
        babylog_set_charge_state(charging, has_status && snap.full, has_status && snap.power_present);

        // Read battery percent every ~20 loop iterations
        if (++battery_read_counter >= 20) {
            battery_read_counter = 0;
            uint8_t pct = BabyLogReadBatteryPercent();
            if (pct <= 100) {
                babylog_set_battery_percent(pct);
            }
        }

        if (charging != last_charging || button_led != last_button) {
            ESP_LOGI(kLedTag, "state: charging=%d button=%d full=%d has_status=%d snap_charging=%d snap_power=%d",
                     charging, button_led, snap.full, has_status, snap.charging, snap.power_present);
            last_charging = charging;
            last_button = button_led;
        }

        if (button_led) {
            // BOOT pressed → LED ON at 70%
            led_pwm(kSteadyDuty, 50);
        } else if (has_status && snap.full) {
            // Battery full → LED ON at 70%
            led_pwm(kSteadyDuty, 200);
        } else if (charging) {
            // Breathing via software PWM (max 67%)
            for (int i = 0; i < kBreathLen; i++) {
                // Abort breathing if button pressed
                if (self->button_led_.load(std::memory_order_relaxed)) break;

                int duty = kBreath[i];
                int on_us  = duty * 100;       // 0–10000 µs
                int off_us = (100 - duty) * 100;

                // 10 PWM cycles per step (10 × 10 ms = 100 ms total → 2.2s full cycle)
                // LED is active-LOW: GPIO3=0 → ON, GPIO3=1 → OFF
                for (int c = 0; c < 10; c++) {
                    if (on_us > 0) {
                        gpio_hold_dis((gpio_num_t)GPIO_NUM_3);
                        gpio_set_level(GPIO_NUM_3, 0);  // LED ON
                        ets_delay_us(on_us);
                    }
                    if (off_us > 0) {
                        gpio_set_level(GPIO_NUM_3, 1);  // LED OFF
                        gpio_hold_en((gpio_num_t)GPIO_NUM_3);
                        ets_delay_us(off_us);
                    }
                }
            }
            // Ensure LED OFF after breathing cycle
            led_set(false);
            vTaskDelay(pdMS_TO_TICKS(50));
        } else {
            // Idle → LED OFF
            led_set(false);
            vTaskDelay(pdMS_TO_TICKS(200));
        }
    }
}

BoardPowerBsp::BoardPowerBsp(int epdPowerPin, int audioPowerPin, int audioAmpPin, int vbatPowerPin,
                             ChargeStatus* charge_status)
    : epdPowerPin_(epdPowerPin),
      audioPowerPin_(audioPowerPin),
      audioAmpPin_(audioAmpPin),
      vbatPowerPin_(vbatPowerPin),
      charge_status_(charge_status) {
    gpio_config_t gpio_conf = {};
    gpio_conf.intr_type     = GPIO_INTR_DISABLE;
    gpio_conf.mode          = GPIO_MODE_OUTPUT;
    gpio_conf.pin_bit_mask  = (0x1ULL << epdPowerPin_) | (0x1ULL << audioPowerPin_) | (0x1ULL << audioAmpPin_) | (0x1ULL << vbatPowerPin_);
    gpio_conf.pull_down_en  = GPIO_PULLDOWN_DISABLE;
    gpio_conf.pull_up_en    = GPIO_PULLUP_ENABLE;
    ESP_ERROR_CHECK_WITHOUT_ABORT(gpio_config(&gpio_conf));
    xTaskCreatePinnedToCore(PowerLedTask, "PowerLedTask", 4 * 1024, this, 2, NULL, 0);
}

BoardPowerBsp::~BoardPowerBsp() {
}

void BoardPowerBsp::PowerEpdOn() {
    gpio_hold_dis((gpio_num_t) epdPowerPin_);
    gpio_set_level((gpio_num_t) epdPowerPin_, 1);
    gpio_hold_en((gpio_num_t)epdPowerPin_);
}

void BoardPowerBsp::PowerEpdOff() {
    gpio_hold_dis((gpio_num_t) epdPowerPin_);
    gpio_set_level((gpio_num_t) epdPowerPin_, 0);
    gpio_hold_en((gpio_num_t)epdPowerPin_);
}

void BoardPowerBsp::PowerAmpOn() {
    gpio_hold_dis((gpio_num_t)audioAmpPin_);
    gpio_set_level((gpio_num_t) audioAmpPin_, 1);
    gpio_hold_en((gpio_num_t)audioAmpPin_);
}

void BoardPowerBsp::PowerAmpOff() {
    gpio_hold_dis((gpio_num_t)audioAmpPin_);
    gpio_set_level((gpio_num_t) audioAmpPin_, 0);
    gpio_hold_en((gpio_num_t)audioAmpPin_);
}

void BoardPowerBsp::PowerAudioOn() {
    gpio_hold_dis((gpio_num_t)audioPowerPin_);
    gpio_set_level((gpio_num_t) audioPowerPin_, 1);
    gpio_hold_en((gpio_num_t)audioPowerPin_);
}

void BoardPowerBsp::PowerAudioOff() {
    gpio_hold_dis((gpio_num_t)audioPowerPin_);
    gpio_set_level((gpio_num_t) audioPowerPin_, 0);
    gpio_hold_en((gpio_num_t)audioPowerPin_);
}

void BoardPowerBsp::VbatPowerOn() {
    gpio_hold_dis((gpio_num_t)vbatPowerPin_);
    gpio_set_level((gpio_num_t) vbatPowerPin_, 1);
    gpio_hold_en((gpio_num_t)vbatPowerPin_);
}

void BoardPowerBsp::VbatPowerOff() {
    gpio_hold_dis((gpio_num_t)vbatPowerPin_);
    gpio_set_level((gpio_num_t) vbatPowerPin_, 0);
    gpio_hold_en((gpio_num_t)vbatPowerPin_);
}

void BoardPowerBsp::SetButtonLed(bool on) {
    button_led_.store(on, std::memory_order_relaxed);
}

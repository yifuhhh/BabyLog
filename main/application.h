#ifndef _APPLICATION_H_
#define _APPLICATION_H_

#include <atomic>
#include <functional>
#include <string_view>

#include "audio_service.h"
#include "device_state.h"

#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

class Application {
public:
    static Application& GetInstance() {
        static Application instance;
        return instance;
    }

    Application(const Application&) = delete;
    Application& operator=(const Application&) = delete;

    void Initialize();
    void Run();

    DeviceState GetDeviceState() const { return state_.load(std::memory_order_acquire); }
    bool SetDeviceState(DeviceState state);

    void Schedule(std::function<void()>&& callback);

    // Run `job` on the internal-stack dispatcher task. Required for work that
    // touches SPI flash/NVS (e.g. speech-model loading or saving entries):
    // PSRAM-stack tasks assert in spi_flash, and the button callback runs on
    // the small esp_timer task stack.
    bool Post(std::function<void()>&& job);
    void PlaySound(const std::string_view& sound);
    void PlaySound(const std::string_view& sound, int duration_ms);
    void MuteSound();
    void StopSound();
    bool CanEnterSleepMode() const;

    // Push-to-talk voice input. Long-press BOOT starts listening for an
    // offline baby-care command (esp-sr MultiNet7); on detection (or timeout)
    // listening stops automatically. The recognized command string is routed
    // to the active BabyLog page as a new entry. Releasing BOOT also stops.
    void StartListening();
    void StopListening();
    bool IsListening() const { return listening_.load(std::memory_order_acquire); }

    // Called (from the audio input task) when a command is recognized or a
    // listening session times out. An empty command means timeout.
    void OnCommandDetected(const std::string& command);

    AudioService& GetAudioService() { return audio_service_; }

    // Display/recognition language: "cn" or "en". Persisted in NVS; switching
    // notifies the recognizer to use the matching MultiNet model and refreshes
    // the active page so headers/entries re-render in the new language.
    std::string GetLanguage() const { return language_; }
    void SetLanguage(const std::string& lang);

    // First-boot setup wizard (Welcome page). `setup_done` is persisted in NVS.
    bool IsFirstBoot() const;
    void MarkSetupDone();

    // WiFi helpers backed by WifiManager.
    void InitWifi();
    void StartWifiConfigAp();
    void StopWifiConfigAp();
    bool IsWifiConnected() const;
    std::string GetApSsid() const;
    std::string GetApWebUrl() const;

    // Start SNTP time synchronization (NTP). Called automatically when WiFi
    // connects. Polls every 24 hours and updates the RTC on each sync.
    void StartSntp();

private:
    Application();
    ~Application();

    std::atomic<DeviceState> state_{kDeviceStateUnknown};
    std::atomic<bool> listening_{false};
    QueueHandle_t work_queue_ = nullptr;
    AudioService audio_service_;
    std::string language_ = "cn";
};

#endif  // _APPLICATION_H_

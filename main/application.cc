#include "application.h"

#include "board.h"
#include "display.h"
#include "settings.h"
#include "ssid_manager.h"
#include "wake_words/esp_command_recognizer.h"
#include "wifi_manager.h"

#include <esp_log.h>
#include <esp_pm.h>
#include <esp_sntp.h>
#include <atomic>

namespace {

constexpr char kTag[] = "Application";
constexpr char kLangNamespace[] = "babylog";
constexpr char kLangKey[] = "lang";
constexpr char kSetupKey[] = "setup_done";

std::atomic<bool> g_wifi_connected{false};
bool g_sntp_started = false;

void SntpSyncCallback(struct timeval* /*tv*/) {
    ESP_LOGI(kTag, "SNTP time sync received, updating RTC");
    Board::GetInstance().SyncRtcFromSystem();
}

}  // namespace

Application::Application() = default;

Application::~Application() = default;

void Application::Initialize() {
    auto& board = Board::GetInstance();
    SetDeviceState(kDeviceStateStarting);

    // Configure automatic light sleep: CPU drops to 10 MHz when idle and
    // enters light sleep if no task is ready. This dramatically reduces power
    // consumption when the e-paper is not being refreshed.
    esp_pm_config_t pm_config = {};
    pm_config.max_freq_mhz       = 240;
    pm_config.min_freq_mhz       = 10;
    pm_config.light_sleep_enable = true;
    esp_err_t pm_err = esp_pm_configure(&pm_config);
    if (pm_err != ESP_OK) {
        ESP_LOGW(kTag, "esp_pm_configure failed: %s", esp_err_to_name(pm_err));
    } else {
        ESP_LOGI(kTag, "Power management enabled (auto light sleep, 10-240 MHz)");
    }

    AudioCodec* codec = board.GetAudioCodec();
    if (codec == nullptr) {
        ESP_LOGE(kTag, "Audio codec is null");
        SetDeviceState(kDeviceStateFatalError);
        return;
    }

    audio_service_.Initialize(codec);
    audio_service_.Start();

    // Offline command recognizer (push-to-talk). The recognizer implements the
    // WakeWord interface so AudioService's existing feed path drives it.
    auto recognizer = std::make_unique<EspCommandRecognizer>();
    recognizer->OnWakeWordDetected([](const std::string& command) {
        Application::GetInstance().OnCommandDetected(command);
    });
    audio_service_.SetWakeWord(std::move(recognizer));

    // Load persisted display/recognition language and apply it to the
    // recognizer before the first push-to-talk session.
    {
        Settings s(kLangNamespace, false);
        std::string lang = s.GetString(kLangKey, "cn");
        if (lang != "cn" && lang != "en") {
            lang = "cn";
        }
        language_ = lang;
        audio_service_.SetWakeWordLanguage(language_);
        ESP_LOGI(kTag, "Language: %s", language_.c_str());
    }

    // Initialize WiFi (driver + event loop). The Welcome page starts the
    // config AP on first boot; on subsequent boots we connect as a station
    // if credentials were previously saved.
    InitWifi();

    Display* display = board.GetDisplay();
    if (display != nullptr) {
        display->UpdateStatusBar(true);
    }

    SetDeviceState(kDeviceStateIdle);
    board.EnterNormalFlow();
}

void Application::Run() {
    while (true) {
        vTaskDelay(portMAX_DELAY);
    }
}

bool Application::SetDeviceState(DeviceState state) {
    const DeviceState old_state = state_.exchange(state, std::memory_order_acq_rel);
    ESP_LOGI(kTag, "State %d -> %d", old_state, state);
    return true;
}

void Application::Schedule(std::function<void()>&& callback) {
    if (callback) {
        callback();
    }
}

void Application::PlaySound(const std::string_view& sound) {
    audio_service_.PlaySound(sound);
}

void Application::PlaySound(const std::string_view& sound, int duration_ms) {
    audio_service_.PlaySound(sound, duration_ms);
}

void Application::MuteSound() {
    audio_service_.MuteOutput();
}

void Application::StopSound() {
    audio_service_.ResetDecoder();
}

bool Application::CanEnterSleepMode() const {
    return true;
}

void Application::StartListening() {
    if (listening_.exchange(true, std::memory_order_acq_rel)) {
        return;
    }
    ESP_LOGI(kTag, "Start listening (push-to-talk)");
    audio_service_.EnableWakeWordDetection(true);
}

void Application::StopListening() {
    if (!listening_.exchange(false, std::memory_order_acq_rel)) {
        return;
    }
    ESP_LOGI(kTag, "Stop listening (push-to-talk)");
    audio_service_.EnableWakeWordDetection(false);
}

void Application::OnCommandDetected(const std::string& command) {
    if (command.empty()) {
        ESP_LOGI(kTag, "Command recognition timed out");
        StopListening();
        return;
    }

    ESP_LOGI(kTag, "Command detected: '%s'", command.c_str());
    Display* display = Board::GetInstance().GetDisplay();
    if (display != nullptr) {
        // Route the recognized phrase into the active BabyLog page; its
        // RecognizeIntent() maps keywords to feeding/excreting/sleeping.
        display->SetChatMessage("assistant", command.c_str());
        display->RequestUrgentRefresh();
    }

    // One-shot: stop listening after a command is recognized.
    StopListening();
}

void Application::SetLanguage(const std::string& lang) {
    std::string normalized = (lang == "en") ? "en" : "cn";
    if (normalized == language_) {
        return;
    }
    language_ = normalized;

    Settings s(kLangNamespace, true);
    s.SetString(kLangKey, language_);

    audio_service_.SetWakeWordLanguage(language_);
    ESP_LOGI(kTag, "Language set to %s", language_.c_str());
}

bool Application::IsFirstBoot() const {
    Settings s(kLangNamespace, false);
    return !s.GetBool(kSetupKey, false);
}

void Application::MarkSetupDone() {
    Settings s(kLangNamespace, true);
    s.SetBool(kSetupKey, true);
    ESP_LOGI(kTag, "First-boot setup marked complete");
}

void Application::InitWifi() {
    auto& wifi = WifiManager::GetInstance();
    WifiManagerConfig config;
    config.ssid_prefix = "BabyLog";
    config.language = (language_ == "en") ? "en-US" : "zh-CN";
    wifi.Initialize(config);
    wifi.SetEventCallback([this](WifiEvent e) {
        if (e == WifiEvent::Connected) {
            g_wifi_connected.store(true, std::memory_order_release);
            StartSntp();
        } else if (e == WifiEvent::Disconnected) {
            g_wifi_connected.store(false, std::memory_order_release);
        } else if (e == WifiEvent::ConfigModeExit) {
            // Config AP was stopped (user submitted WiFi credentials via web
            // portal and the done page triggered /exit).  Start station mode
            // to connect using the freshly saved credentials.
            const auto& ssids = SsidManager::GetInstance().GetSsidList();
            if (!ssids.empty()) {
                ESP_LOGI(kTag, "Config AP exited, starting station (SSID: %s)",
                         ssids[0].ssid.c_str());
                WifiManager::GetInstance().StartStation();
            }
        }
    });

    // On subsequent boots (setup already done), auto-connect as station if
    // credentials were saved during the Welcome page WiFi config.
    if (!IsFirstBoot()) {
        const auto& ssids = SsidManager::GetInstance().GetSsidList();
        if (!ssids.empty()) {
            ESP_LOGI(kTag, "Starting WiFi station (saved SSID: %s)", ssids[0].ssid.c_str());
            wifi.StartStation();
        }
    }
}

void Application::StartWifiConfigAp() {
    g_wifi_connected.store(false, std::memory_order_release);
    auto& wifi = WifiManager::GetInstance();
    if (!wifi.IsInitialized()) {
        ESP_LOGW(kTag, "WiFi not initialized, cannot start config AP");
        return;
    }
    wifi.StartConfigAp();
    ESP_LOGI(kTag, "WiFi config AP started: %s", wifi.GetApSsid().c_str());
}

void Application::StopWifiConfigAp() {
    WifiManager::GetInstance().StopConfigAp();
}

bool Application::IsWifiConnected() const {
    return g_wifi_connected.load(std::memory_order_acquire);
}

std::string Application::GetApSsid() const {
    return WifiManager::GetInstance().GetApSsid();
}

std::string Application::GetApWebUrl() const {
    return WifiManager::GetInstance().GetApWebUrl();
}

void Application::StartSntp() {
    if (g_sntp_started) {
        return;
    }
    g_sntp_started = true;

    esp_sntp_setoperatingmode(ESP_SNTP_OPMODE_POLL);
    esp_sntp_setservername(0, "pool.ntp.org");
    esp_sntp_setservername(1, "time.nist.gov");
    esp_sntp_set_sync_interval(24 * 60 * 60 * 1000);  // 24 hours
    sntp_set_time_sync_notification_cb(&SntpSyncCallback);
    esp_sntp_init();

    ESP_LOGI(kTag, "SNTP started (pool.ntp.org, 24h interval)");
}

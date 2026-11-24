#ifndef ESP_COMMAND_RECOGNIZER_H
#define ESP_COMMAND_RECOGNIZER_H

#include <atomic>
#include <functional>
#include <mutex>
#include <string>
#include <vector>

#include "wake_word.h"

#include <esp_afe_sr_iface.h>
#include <esp_afe_sr_models.h>
#include <esp_mn_iface.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

// Offline fixed-command speech recognition using esp-sr MultiNet7.
//
// Supports two co-resident command models — Chinese (mn7_cn, fed pinyin) and
// English (mn7_en, fed English words) — and switches between them at runtime
// via SetLanguage(). Implements the WakeWord interface so it can be driven by
// AudioService's existing wake-word feed path (push-to-talk: Application
// enables wake-word detection while BOOT is held; the recognizer reports the
// spoken baby-care command via OnWakeWordDetected, which routes it to the
// BabyLog page).
//
// A single-microphone AFE provides noise suppression, VAD, and AGC. Audio
// feeding and processed-audio detection run in separate tasks, as required by
// the ESP-SR pipeline; raw 16 kHz audio remains a fallback if AFE setup fails.
class EspCommandRecognizer : public WakeWord {
public:
    EspCommandRecognizer() = default;
    ~EspCommandRecognizer() override;

    bool Initialize(AudioCodec* codec, srmodel_list_t* models_list) override;
    void Feed(const std::vector<int16_t>& data) override;
    void OnWakeWordDetected(std::function<void(const std::string& wake_word)> callback) override;
    void Start() override;
    void Stop() override;
    size_t GetFeedSize() override;
    void EncodeWakeWordData() override {}
    bool GetWakeWordOpus(std::vector<uint8_t>& opus) override { (void)opus; return false; }
    const std::string& GetLastDetectedWakeWord() const override { return last_command_; }
    void SetLanguage(const std::string& lang) override;

private:
    // Baby-care command vocabulary. esp-sr Chinese MultiNet takes pinyin
    // (space-separated, toneless, lowercase) as the recognition unit; English
    // MultiNet takes space-separated lowercase English words. `phrase` is the
    // text routed to BabyLogPage, whose RecognizeIntent() maps keywords to
    // the feeding/excreting/sleeping columns.
    struct CommandDef {
        int id;
        const char* text;   // registered with MultiNet (pinyin or english)
        const char* phrase; // returned to BabyLog
    };
    static const CommandDef kCommandsCN[];
    static const CommandDef kCommandsEN[];
    static constexpr int kCommandTimeoutMs = 12000;

    // Per-language model slot.
    struct ModelSlot {
        const CommandDef* commands = nullptr;
        size_t command_count = 0;
        const esp_mn_iface_t* iface = nullptr;
        model_iface_data_t* data = nullptr;
        char name[32] = {0};
        bool ready = false;
    };

    bool InitSlot(ModelSlot& slot, srmodel_list_t* models,
                  const char* keyword, const CommandDef* cmds, size_t cmd_count);
    // Instantiate the given language's MultiNet model on first use. Only the
    // active language is kept resident: both models together exhaust the
    // internal RAM that the AFE and FreeRTOS task control blocks still need.
    bool EnsureLanguageReady(const std::string& lang);
    void RegisterCommands(const ModelSlot& slot);
    const ModelSlot& ActiveSlot() const;
    void DetectionTask();
    void ProcessAudio(const int16_t* data, size_t samples);

    AudioCodec* codec_ = nullptr;
    srmodel_list_t* models_ = nullptr;
    bool owns_models_ = false;

    ModelSlot cn_;
    ModelSlot en_;
    const esp_afe_sr_iface_t* afe_iface_ = nullptr;
    esp_afe_sr_data_t* afe_data_ = nullptr;
    TaskHandle_t detection_task_ = nullptr;
    StackType_t* detection_stack_ = nullptr;
    StaticTask_t* detection_tcb_ = nullptr;
    std::string active_lang_ = "cn";   // currently bound model
    std::string desired_lang_ = "cn";   // requested language; applied once models load

    std::atomic<bool> running_{false};
    std::mutex buffer_mutex_;
    std::vector<int16_t> buffer_;
    std::function<void(const std::string&)> callback_;
    std::string last_command_;
};

#endif  // ESP_COMMAND_RECOGNIZER_H
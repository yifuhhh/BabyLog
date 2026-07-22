#ifndef ESP_COMMAND_RECOGNIZER_H
#define ESP_COMMAND_RECOGNIZER_H

#include <atomic>
#include <functional>
#include <mutex>
#include <string>
#include <vector>

#include "wake_word.h"
#include <esp_mn_iface.h>

// Offline fixed-command speech recognition using esp-sr MultiNet7 (Chinese).
//
// Implements the WakeWord interface so it can be driven by AudioService's
// existing wake-word feed path (push-to-talk: Application enables wake-word
// detection while BOOT is held; the recognizer reports the spoken baby-care
// command via OnWakeWordDetected, which routes it to the BabyLog page).
//
// No AFE/audio-processor is required: raw 16 kHz microphone chunks are fed
// directly to MultiNet, mirroring the upstream EspWakeWord pattern.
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

private:
    // Baby-care command vocabulary. esp-sr Chinese MultiNet takes pinyin
    // (space-separated, toneless, lowercase) as the recognition unit, so
    // `pinyin` is what we register with the model. `phrase` is the Chinese
    // text routed to BabyLogPage, whose RecognizeIntent() maps keywords to
    // the feeding/excreting/sleeping columns.
    struct CommandDef {
        int id;
        const char* pinyin;  // registered with MultiNet
        const char* phrase;  // returned to BabyLog
    };
    static const CommandDef kCommands[];
    static constexpr int kCommandTimeoutMs = 12000;

    AudioCodec* codec_ = nullptr;
    srmodel_list_t* models_ = nullptr;
    bool owns_models_ = false;
    const esp_mn_iface_t* mn_iface_ = nullptr;
    model_iface_data_t* mn_data_ = nullptr;

    std::atomic<bool> running_{false};
    std::mutex buffer_mutex_;
    std::vector<int16_t> buffer_;
    std::function<void(const std::string&)> callback_;
    std::string last_command_;
};

#endif  // ESP_COMMAND_RECOGNIZER_H
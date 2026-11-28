#include "esp_command_recognizer.h"

#include <esp_log.h>
#include <esp_mn_iface.h>
#include <esp_mn_models.h>
#include <esp_mn_speech_commands.h>
#include <model_path.h>

extern "C" {
#include <flite_g2p.h>
}

#include <cstring>

#define TAG "CmdRecognizer"

// Chinese baby-care commands. `text` is toneless space-separated pinyin
// registered with Chinese MultiNet7; `phrase` is the Chinese text handed to
// BabyLogPage::RecognizeIntent (奶/水 -> feeding, 尿布/臭臭 -> excreting,
// 睡/醒 -> sleeping). Beyond the seven base phrases, many natural spoken
// variants are registered ("bao bao ..." prefixes, "le" past-tense endings,
// colloquial synonyms like chi nai / la ba ba / wu shui) because MultiNet7
// matches the exact registered phrase rather than performing arbitrary
// transcription, so broader coverage noticeably improves the hit rate.
// Each phrase gets a UNIQUE command id so the id->phrase lookup in Feed()
// returns the exact recognized phrase rather than the first variant of a
// shared id. BabyLogPage::RecognizeIntent routes by keyword, not by id, so
// the specific id value is irrelevant to category assignment.
const EspCommandRecognizer::CommandDef EspCommandRecognizer::kCommandsCN[] = {
    {1, "wei nai",              "喂奶"},
    {2, "he shui",              "喝水"},
    {3, "chi fu shi",           "吃辅食"},
    {4, "huan niao bu",         "换尿布"},
    {5, "la chou chou",         "拉臭臭"},
    {6, "shui jiao",            "睡觉"},
    {7, "shui xing le",         "睡醒了"},
    {8, "chi nai",              "喂奶"},
    {9, "he nai",               "喂奶"},
    {10, "he niu nai",          "喂奶"},
    {11, "chi mi fen",          "吃辅食"},
    {12, "chi zhou",            "吃辅食"},
    {13, "bao bao chi nai",     "喂奶"},
    {14, "bao bao he nai",      "喂奶"},
    {15, "bao bao he shui",     "喝水"},
    {16, "wei nai le",          "喂奶"},
    {17, "he shui le",          "喝水"},
    {18, "chi nai le",          "喂奶"},
    {19, "he nai le",           "喂奶"},
    {20, "huan niao bu le",     "换尿布"},
    {21, "niao bu shi le",      "换尿布"},
    {22, "la ba ba",            "拉臭臭"},
    {23, "la ba ba le",         "拉臭臭"},
    {24, "la da bian",          "拉臭臭"},
    {25, "niao niao",           "尿尿"},
    {26, "niao niao le",        "尿尿"},
    {27, "bao bao la chou chou", "拉臭臭"},
    {28, "shui jiao le",        "睡觉"},
    {29, "shui zhao le",        "睡觉"},
    {30, "bao bao shui zhao le", "睡觉"},
    {31, "xing le",             "睡醒了"},
    {32, "bao bao xing le",     "睡醒了"},
    {33, "qi chuang le",        "睡醒了"},
    {34, "wu shui",             "睡觉"},
    {35, "xiao shui",           "睡觉"},
    {36, "bao bao he nai le",   "喂奶"},
    {37, "bao bao he shui le",  "喝水"},
    {38, "bao bao huan niao bu", "换尿布"},
    {39, "bao bao la shi le",   "拉臭臭"},
    {40, "la shi",              "拉臭臭"},
    {41, "la shi le",           "拉臭臭"},
    {42, "bao bao la chou chou le", "拉臭臭"},
};

// English baby-care commands. `text` is space-separated lowercase English
// words registered with English MultiNet7 (converted to phonemes via
// flite_g2p); `phrase` is handed to BabyLogPage::RecognizeIntent, which
// matches the existing English keywords (milk/feed/water/food/diaper/poop/
// pee/wet/sleep/wake/...). Several natural alternatives are registered per
// category (sharing the same command id) so a partial or differently-worded
// utterance still triggers — MultiNet7 matches the exact registered phrase,
// so broader coverage noticeably improves the hit rate.
// Each phrase gets a UNIQUE command id so the id->phrase lookup in Feed()
// returns the exact recognized phrase rather than the first variant of a
// shared id. BabyLogPage::RecognizeIntent routes by keyword, not by id, so
// the specific id value is irrelevant to category assignment.
// `text` is the full phrase registered with MultiNet7 for broad recognition
// coverage; `phrase` is the canonical short label shown on the e-paper display
// (milk / water / food / diaper / poop / sleep / wake up).
const EspCommandRecognizer::CommandDef EspCommandRecognizer::kCommandsEN[] = {
    // Feeding (ids 1-9)
    {1, "feed milk",      "milk"},
    {2, "give milk",      "milk"},
    {3, "milk",           "milk"},
    {4, "drink milk",     "milk"},
    {5, "drink water",    "water"},
    {6, "water",          "water"},
    {7, "eat food",       "food"},
    {8, "food",           "food"},
    {9, "feed the baby",  "milk"},
    // Excreting (ids 10-13)
    {10, "change diaper", "diaper"},
    {11, "diaper",        "diaper"},
    {12, "poop",          "poop"},
    {13, "wet diaper",    "diaper"},
    // Sleeping (ids 14-18)
    {14, "go sleep",      "sleep"},
    {15, "go to sleep",   "sleep"},
    {16, "sleep",         "sleep"},
    {17, "time to sleep", "sleep"},
    {18, "wake up",       "wake up"},
};

EspCommandRecognizer::~EspCommandRecognizer() {
    auto destroy_slot = [](ModelSlot& s) {
        if (s.data != nullptr && s.iface != nullptr) {
            s.iface->destroy(s.data);
            s.data = nullptr;
        }
        s.ready = false;
    };
    destroy_slot(cn_);
    destroy_slot(en_);
    esp_mn_commands_free();
    if (owns_models_ && models_ != nullptr) {
        esp_srmodel_deinit(models_);
    }
}

// Bake the slot's command vocabulary into its model data.
//
// esp-sr's `esp_mn_commands_add()` runs the English grapheme->phoneme converter
// (flite_g2p) on EVERY command string when CONFIG_SR_MN_EN_MULTINET7_QUANT is
// defined — that corrupts Chinese pinyin (pinyin isn't English text). To keep
// both models usable we instead call `esp_mn_commands_phoneme_add()` and
// supply the recognition unit explicitly:
//   * Chinese mn7_cn  -> the unit is pinyin, so phonemes == pinyin string.
//   * English mn7_en  -> the unit is phonemes, so phonemes == flite_g2p(text).
// esp-sr keeps a single global speech-command staging list (esp_mn_root)
// bound to one model at a time, so we (re)alloc + repopulate + update on every
// activation.
void EspCommandRecognizer::RegisterCommands(const ModelSlot& slot) {
    if (!slot.ready || slot.iface == nullptr || slot.data == nullptr) {
        return;
    }
    const bool is_english = (slot.commands == kCommandsEN);
    esp_mn_commands_alloc(slot.iface, slot.data);
    for (size_t i = 0; i < slot.command_count; ++i) {
        const char* text = slot.commands[i].text;
        const char* phonemes = text;  // Chinese: pinyin is the recognition unit
        char* g2p_phonemes = nullptr;
        if (is_english) {
            g2p_phonemes = flite_g2p(text, 1);
            phonemes = g2p_phonemes;
        }
        esp_err_t ret = esp_mn_commands_phoneme_add(slot.commands[i].id, text, phonemes);
        if (g2p_phonemes != nullptr) {
            free(g2p_phonemes);
        }
        if (ret != ESP_OK) {
            ESP_LOGE(TAG, "Failed to add command '%s' (%s) (err=%d)",
                     slot.commands[i].phrase, slot.commands[i].text, ret);
        }
    }
    esp_mn_error_t* err = esp_mn_commands_update();
    if (err != nullptr) {
        ESP_LOGW(TAG, "Some MultiNet commands for %s could not be parsed", slot.name);
    }
}

bool EspCommandRecognizer::InitSlot(ModelSlot& slot, srmodel_list_t* models,
                                    const char* keyword, const CommandDef* cmds, size_t cmd_count) {
    slot.commands = cmds;
    slot.command_count = cmd_count;

    char* model_name = esp_srmodel_filter(models, ESP_MN_PREFIX, keyword);
    if (model_name == nullptr) {
        ESP_LOGW(TAG, "No MultiNet model for keyword '%s'", keyword);
        return false;
    }
    std::strncpy(slot.name, model_name, sizeof(slot.name) - 1);

    slot.iface = esp_mn_handle_from_name(model_name);
    if (slot.iface == nullptr) {
        ESP_LOGE(TAG, "No MultiNet interface for %s", model_name);
        return false;
    }

    slot.data = slot.iface->create(model_name, kCommandTimeoutMs);
    if (slot.data == nullptr) {
        ESP_LOGE(TAG, "Failed to create MultiNet model %s", model_name);
        slot.iface = nullptr;
        return false;
    }

    slot.ready = true;
    ESP_LOGI(TAG, "MultiNet slot '%s' ready: commands=%zu", model_name, cmd_count);
    return true;
}

const EspCommandRecognizer::ModelSlot& EspCommandRecognizer::ActiveSlot() const {
    return (active_lang_ == "en" && en_.ready) ? en_ : cn_;
}

bool EspCommandRecognizer::Initialize(AudioCodec* codec, srmodel_list_t* models_list) {
    codec_ = codec;

    if (models_list == nullptr) {
        models_ = esp_srmodel_init("model");
        owns_models_ = models_ != nullptr;
    } else {
        models_ = models_list;
        owns_models_ = false;
    }

    if (models_ == nullptr || models_->num <= 0) {
        ESP_LOGE(TAG, "Failed to initialize SR models");
        return false;
    }

    InitSlot(cn_, models_, ESP_MN_CHINESE, kCommandsCN,
             sizeof(kCommandsCN) / sizeof(kCommandsCN[0]));
    InitSlot(en_, models_, ESP_MN_ENGLISH, kCommandsEN,
             sizeof(kCommandsEN) / sizeof(kCommandsEN[0]));

    if (!cn_.ready && !en_.ready) {
        ESP_LOGE(TAG, "No MultiNet model available (enable CONFIG_SR_MN_CN_MULTINET7_QUANT)");
        return false;
    }

    // Activate the requested language (set before models were loaded) now that
    // the slots exist, falling back to Chinese if the English model is missing.
    if (desired_lang_ == "en" && en_.ready) {
        active_lang_ = "en";
    } else {
        active_lang_ = "cn";
    }
    RegisterCommands(ActiveSlot());

    const ModelSlot& s = ActiveSlot();
    int chunk = s.iface->get_samp_chunksize(s.data);
    int rate = s.iface->get_samp_rate(s.data);
    ESP_LOGI(TAG, "Recognizer ready: active=%s rate=%d chunk=%d",
             active_lang_.c_str(), rate, chunk);
    return true;
}

void EspCommandRecognizer::OnWakeWordDetected(std::function<void(const std::string&)> callback) {
    callback_ = std::move(callback);
}

void EspCommandRecognizer::SetLanguage(const std::string& lang) {
    std::string want = (lang == "en") ? "en" : "cn";
    desired_lang_ = want;
    if (want == "en" && !en_.ready) {
        ESP_LOGW(TAG, "English model not available yet, will apply after init");
        return;
    }
    if (want == active_lang_) {
        return;
    }
    active_lang_ = want;
    std::lock_guard<std::mutex> lock(buffer_mutex_);
    buffer_.clear();
    const ModelSlot& s = ActiveSlot();
    if (s.iface && s.data) {
        s.iface->clean(s.data);
    }
    RegisterCommands(s);
    ESP_LOGI(TAG, "Active language -> %s", active_lang_.c_str());
}

void EspCommandRecognizer::Start() {
    running_ = true;
}

void EspCommandRecognizer::Stop() {
    running_ = false;
    std::lock_guard<std::mutex> lock(buffer_mutex_);
    buffer_.clear();
    const ModelSlot& s = ActiveSlot();
    if (s.iface != nullptr && s.data != nullptr) {
        s.iface->clean(s.data);
    }
}

// Free the MultiNet workspaces, the global command list and the mmap'd
// model list. Called when the screensaver suspends Wi-Fi on battery: the
// freed internal RAM keeps the wake-time esp_wifi_start() safe (its coex
// timer allocation is what aborts when the models are resident). The next
// push-to-talk re-runs Initialize() (~1-2 s extra for the reload).
//
// Called with Feed()/GetFeedSize() excluded by buffer_mutex_, so the audio
// task can no longer touch the slots by the time they are destroyed.
void EspCommandRecognizer::ReleaseModels() {
    std::lock_guard<std::mutex> lock(buffer_mutex_);
    running_.store(false);
    auto destroy_slot = [](ModelSlot& s) {
        if (s.data != nullptr && s.iface != nullptr) {
            s.iface->destroy(s.data);
        }
        s.iface = nullptr;
        s.data = nullptr;
        s.ready = false;
    };
    destroy_slot(cn_);
    destroy_slot(en_);
    buffer_.clear();
    esp_mn_commands_free();  // frees the global esp_mn_root; null-safe
    if (owns_models_ && models_ != nullptr) {
        esp_srmodel_deinit(models_);  // unmaps the flash-mapped models
    }
    models_ = nullptr;
    owns_models_ = false;
    ESP_LOGI(TAG, "Speech models released");
}

void EspCommandRecognizer::Feed(const std::vector<int16_t>& data) {
    std::string detected;
    bool got_result = false;

    {
        // Slot selection and the running check must share the lock with
        // ReleaseModels(), which destroys the slots: reading the slot before
        // taking the lock would race the release (use-after-free).
        std::lock_guard<std::mutex> lock(buffer_mutex_);
        if (!running_) {
            return;
        }
        const ModelSlot& slot = ActiveSlot();
        if (slot.iface == nullptr || slot.data == nullptr) {
            return;
        }

        if (codec_ != nullptr && codec_->input_channels() > 1) {
            for (size_t i = 0; i < data.size(); i += codec_->input_channels()) {
                buffer_.push_back(data[i]);
            }
        } else {
            buffer_.insert(buffer_.end(), data.begin(), data.end());
        }

        int chunk = slot.iface->get_samp_chunksize(slot.data);
        while (static_cast<int>(buffer_.size()) >= chunk) {
            esp_mn_state_t state = slot.iface->detect(slot.data, buffer_.data());
            if (state == ESP_MN_STATE_DETECTED) {
                esp_mn_results_t* res = slot.iface->get_results(slot.data);
                if (res != nullptr && res->num > 0) {
                    // Map the recognized command id back to the phrase
                    // (esp_mn_commands_get_string would return the registered
                    // text, which BabyLogPage cannot keyword-match).
                    int cid = res->command_id[0];
                    for (size_t i = 0; i < slot.command_count; ++i) {
                        if (slot.commands[i].id == cid) {
                            detected = slot.commands[i].phrase;
                            break;
                        }
                    }
                    last_command_ = detected;
                    ESP_LOGI(TAG, "Command detected: '%s' (id=%d)", detected.c_str(), cid);
                }
                got_result = true;
                running_ = false;
                slot.iface->clean(slot.data);
                buffer_.clear();
                break;
            } else if (state == ESP_MN_STATE_TIMEOUT) {
                ESP_LOGI(TAG, "Command recognition timed out");
                got_result = true;
                running_ = false;
                slot.iface->clean(slot.data);
                buffer_.clear();
                break;
            }
            buffer_.erase(buffer_.begin(), buffer_.begin() + chunk);
        }
    }  // release buffer_mutex_ before invoking callback

    if (got_result && callback_) {
        callback_(detected);  // empty string on timeout
    }
}

size_t EspCommandRecognizer::GetFeedSize() {
    // Lock shared with ReleaseModels(): the slot must not be destroyed
    // between ActiveSlot() and the iface dereference below.
    std::lock_guard<std::mutex> lock(buffer_mutex_);
    const ModelSlot& slot = ActiveSlot();
    if (slot.iface == nullptr || slot.data == nullptr) {
        return 0;
    }
    return static_cast<size_t>(slot.iface->get_samp_chunksize(slot.data));
}
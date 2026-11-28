#include "esp_command_recognizer.h"

#include <esp_log.h>
#include <esp_heap_caps.h>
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
// 睡/醒 -> sleeping).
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
// category because MultiNet7 matches the exact registered phrase rather than
// performing arbitrary transcription.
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
    running_ = false;
    if (detection_task_ != nullptr) {
        vTaskDelete(detection_task_);
        detection_task_ = nullptr;
    }
    heap_caps_free(detection_stack_);
    heap_caps_free(detection_tcb_);
    detection_stack_ = nullptr;
    detection_tcb_ = nullptr;
    if (afe_iface_ != nullptr && afe_data_ != nullptr) {
        afe_iface_->destroy(afe_data_);
        afe_data_ = nullptr;
        afe_iface_ = nullptr;
    }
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
    if (active_lang_ == "en") {
        return en_.ready ? en_ : cn_;
    }
    if (cn_.ready) {
        return cn_;
    }
    return en_;  // not ready either; callers guard on iface/data == nullptr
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

    // Allocate the detection task's stack and control block up front, before
    // the model load consumes and fragments memory: the stack needs a
    // contiguous PSRAM block (the AFE splits the heap into many small
    // blocks), and the TCB needs internal RAM, which can bottom out below
    // sizeof(StaticTask_t) once models and AFE are resident. 4 KB stack is
    // enough - the peak measured usage is ~2.1 KB.
    constexpr uint32_t kDetectionStackSize = 4 * 1024;
#if CONFIG_SPIRAM && CONFIG_SPIRAM_ALLOW_STACK_EXTERNAL_MEMORY
    ESP_LOGI(TAG,
             "Heap before cmd_detect alloc: psram largest=%u free=%u, "
             "internal largest=%u free=%u, sizeof(tcb)=%u",
             static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM)),
             static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)),
             static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL)),
             static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL)),
             static_cast<unsigned>(sizeof(StaticTask_t)));
    detection_stack_ = static_cast<StackType_t*>(heap_caps_malloc(
        kDetectionStackSize, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    detection_tcb_ = static_cast<StaticTask_t*>(heap_caps_malloc(
        sizeof(StaticTask_t), MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
#endif

    // Only the requested language's model is kept resident; the other loads
    // lazily in SetLanguage(). Keeping both exhausts internal RAM (the AFE
    // and task control block allocations then fail).
    if (desired_lang_ == "en") {
        EnsureLanguageReady("en");
    } else {
        EnsureLanguageReady("cn");
    }
    if (!cn_.ready && !en_.ready) {
        ESP_LOGE(TAG, "No MultiNet model available (enable CONFIG_SR_MN_CN_MULTINET7_QUANT)");
        return false;
    }

    // Activate the requested language (set before models were loaded) now
    // that the slots exist, falling back to the other language if the
    // requested one is missing.
    active_lang_ = (desired_lang_ == "en" && en_.ready) ? "en"
                 : (cn_.ready ? "cn" : "en");
    RegisterCommands(ActiveSlot());

    // MultiNet expects clean 16 kHz mono speech. Without an audio front end,
    // microphone noise and changes in speaking distance noticeably reduce the
    // command hit rate. WakeNet and AEC are unnecessary for push-to-talk on
    // this single-microphone board.
    int input_channels = codec_ != nullptr ? codec_->input_channels() : 1;
    std::string input_format(input_channels, 'M');
    afe_config_t* afe_config = afe_config_init(
        input_format.c_str(), models_, AFE_TYPE_SR, AFE_MODE_HIGH_PERF);

    if (afe_config != nullptr) {
        afe_config->wakenet_init = false;
        afe_config->aec_init = false;
        afe_config->se_init = false;
        afe_config->ns_init = true;
        afe_config->vad_init = true;
        afe_config->vad_mode = VAD_MODE_0;
        afe_config->agc_init = true;
        afe_config->agc_mode = AFE_AGC_MODE_WEBRTC;
        afe_config->agc_compression_gain_db = 9;
        afe_config->agc_target_level_dbfs = 3;
        afe_config->memory_alloc_mode = AFE_MEMORY_ALLOC_MORE_PSRAM;
        afe_config->afe_perferred_core = 1;
        afe_config->afe_perferred_priority = 5;

        afe_iface_ = esp_afe_handle_from_config(afe_config);
        if (afe_iface_ != nullptr) {
            afe_data_ = afe_iface_->create_from_config(afe_config);
        }
        afe_config_free(afe_config);
    }
    if (afe_data_ == nullptr) {
        ESP_LOGW(TAG, "AFE initialization failed; falling back to raw audio");
        afe_iface_ = nullptr;
        heap_caps_free(detection_stack_);
        heap_caps_free(detection_tcb_);
        detection_stack_ = nullptr;
        detection_tcb_ = nullptr;
    } else {
        ESP_LOGI(TAG, "AFE ready: feed=%d fetch=%d channels=%d",
                 afe_iface_->get_feed_chunksize(afe_data_),
                 afe_iface_->get_fetch_chunksize(afe_data_),
                 afe_iface_->get_feed_channel_num(afe_data_));
        afe_iface_->print_pipeline(afe_data_);

        TaskFunction_t detection_task = [](void* arg) {
            static_cast<EspCommandRecognizer*>(arg)->DetectionTask();
            vTaskDelete(nullptr);
        };
#if CONFIG_SPIRAM && CONFIG_SPIRAM_ALLOW_STACK_EXTERNAL_MEMORY
        if (detection_stack_ != nullptr && detection_tcb_ != nullptr) {
            detection_task_ = xTaskCreateStaticPinnedToCore(
                detection_task, "cmd_detect", kDetectionStackSize, this, 5,
                detection_stack_, detection_tcb_, 1);
        }
#else
        xTaskCreatePinnedToCore(detection_task, "cmd_detect", kDetectionStackSize,
                                this, 5, &detection_task_, 1);
#endif
        if (detection_task_ == nullptr) {
            ESP_LOGE(TAG, "Failed to create AFE detection task "
                     "(stack=%p tcb=%p); using raw audio",
                     detection_stack_, detection_tcb_);
            heap_caps_free(detection_stack_);
            heap_caps_free(detection_tcb_);
            detection_stack_ = nullptr;
            detection_tcb_ = nullptr;
            // The prebuilt 1mic AFE's cleanup asserts when its internal task
            // state was never started, so do not destroy it here. Leak the
            // AFE objects instead; the raw-audio fallback still detects,
            // just without the noise-suppression pipeline.
            afe_data_ = nullptr;
            afe_iface_ = nullptr;
        }
    }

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

bool EspCommandRecognizer::EnsureLanguageReady(const std::string& lang) {
    if (lang == "en") {
        if (en_.ready) {
            return true;
        }
        return InitSlot(en_, models_, ESP_MN_ENGLISH, kCommandsEN,
                        sizeof(kCommandsEN) / sizeof(kCommandsEN[0]));
    }
    if (cn_.ready) {
        return true;
    }
    return InitSlot(cn_, models_, ESP_MN_CHINESE, kCommandsCN,
                    sizeof(kCommandsCN) / sizeof(kCommandsCN[0]));
}

void EspCommandRecognizer::SetLanguage(const std::string& lang) {
    std::string want = (lang == "en") ? "en" : "cn";
    desired_lang_ = want;
    if (want == active_lang_) {
        return;
    }
    // May lazily create the model; callers must run this on a task with an
    // internal stack large enough for model loading (see Application::Post).
    if (!EnsureLanguageReady(want)) {
        ESP_LOGW(TAG, "MultiNet model for '%s' is not available; staying on %s",
                 want.c_str(), active_lang_.c_str());
        return;
    }
    active_lang_ = want;
    std::lock_guard<std::mutex> lock(buffer_mutex_);
    buffer_.clear();
    if (afe_iface_ != nullptr && afe_data_ != nullptr) {
        afe_iface_->reset_buffer(afe_data_);
    }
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
    if (afe_iface_ != nullptr && afe_data_ != nullptr) {
        afe_iface_->reset_buffer(afe_data_);
    }
    const ModelSlot& s = ActiveSlot();
    if (s.iface != nullptr && s.data != nullptr) {
        s.iface->clean(s.data);
    }
}

void EspCommandRecognizer::Feed(const std::vector<int16_t>& data) {
    const ModelSlot& slot = ActiveSlot();
    if (!running_ || slot.iface == nullptr || slot.data == nullptr) {
        return;
    }

    if (afe_iface_ != nullptr && afe_data_ != nullptr) {
        int feed_ret = afe_iface_->feed(afe_data_, data.data());
        if (feed_ret < 0) {
            ESP_LOGW(TAG, "AFE rejected an input frame");
        }
        return;
    }

    if (codec_ != nullptr && codec_->input_channels() > 1) {
        std::vector<int16_t> mono_data;
        mono_data.reserve(data.size() / codec_->input_channels());
        for (size_t i = 0; i < data.size(); i += codec_->input_channels()) {
            mono_data.push_back(data[i]);
        }
        ProcessAudio(mono_data.data(), mono_data.size());
    } else {
        ProcessAudio(data.data(), data.size());
    }
}

void EspCommandRecognizer::DetectionTask() {
    while (afe_iface_ != nullptr && afe_data_ != nullptr) {
        if (!running_) {
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }

        afe_fetch_result_t* fetched = afe_iface_->fetch_with_delay(
            afe_data_, pdMS_TO_TICKS(100));
        if (fetched == nullptr || fetched->ret_value == ESP_FAIL ||
            fetched->data == nullptr || fetched->data_size <= 0) {
            continue;
        }
        ProcessAudio(fetched->data, fetched->data_size / sizeof(int16_t));
    }
}

void EspCommandRecognizer::ProcessAudio(const int16_t* processed_data, size_t processed_samples) {
    const ModelSlot& slot = ActiveSlot();
    if (processed_data == nullptr || processed_samples == 0 ||
        slot.iface == nullptr || slot.data == nullptr) {
        return;
    }

    std::string detected;
    bool got_result = false;

    {
        std::lock_guard<std::mutex> lock(buffer_mutex_);
        if (!running_) {
            return;
        }
        buffer_.insert(buffer_.end(), processed_data, processed_data + processed_samples);

        int chunk = slot.iface->get_samp_chunksize(slot.data);
        while (static_cast<int>(buffer_.size()) >= chunk) {
            esp_mn_state_t state = slot.iface->detect(slot.data, buffer_.data());
            if (state == ESP_MN_STATE_DETECTED) {
                esp_mn_results_t* res = slot.iface->get_results(slot.data);
                if (res != nullptr && res->num > 0) {
                    int cid = res->command_id[0];
                    for (size_t i = 0; i < slot.command_count; ++i) {
                        if (slot.commands[i].id == cid) {
                            detected = slot.commands[i].phrase;
                            break;
                        }
                    }
                    last_command_ = detected;
                    ESP_LOGI(TAG, "Command detected: '%s' (id=%d, confidence=%.3f)",
                             detected.c_str(), cid, res->prob[0]);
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
    }

    if (got_result && callback_) {
        callback_(detected);
    }
}

size_t EspCommandRecognizer::GetFeedSize() {
    if (afe_iface_ != nullptr && afe_data_ != nullptr) {
        return static_cast<size_t>(afe_iface_->get_feed_chunksize(afe_data_));
    }
    const ModelSlot& slot = ActiveSlot();
    if (slot.iface == nullptr || slot.data == nullptr) {
        return 0;
    }
    return static_cast<size_t>(slot.iface->get_samp_chunksize(slot.data));
}
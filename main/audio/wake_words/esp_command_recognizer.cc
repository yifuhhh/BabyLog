#include "esp_command_recognizer.h"

#include <esp_log.h>
#include <esp_mn_iface.h>
#include <esp_mn_models.h>
#include <esp_mn_speech_commands.h>
#include <model_path.h>

#include <cstring>

#define TAG "CmdRecognizer"

// Baby-care commands. `pinyin` is registered with Chinese MultiNet7 (which
// takes toneless space-separated pinyin); `phrase` is the Chinese text handed
// to BabyLogPage::RecognizeIntent (奶/水 -> feeding, 尿布/臭臭 -> excreting,
// 睡/醒 -> sleeping).
const EspCommandRecognizer::CommandDef EspCommandRecognizer::kCommands[] = {
    {1, "wei nai",      "喂奶"},
    {2, "he shui",      "喝水"},
    {3, "chi fu shi",   "吃辅食"},
    {4, "huan niao bu", "换尿布"},
    {5, "la chou chou", "拉臭臭"},
    {6, "shui jiao",    "睡觉"},
    {7, "shui xing le", "睡醒了"},
};

EspCommandRecognizer::~EspCommandRecognizer() {
    if (mn_data_ != nullptr && mn_iface_ != nullptr) {
        mn_iface_->destroy(mn_data_);
        mn_data_ = nullptr;
    }
    esp_mn_commands_free();
    if (owns_models_ && models_ != nullptr) {
        esp_srmodel_deinit(models_);
    }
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

    char* model_name = esp_srmodel_filter(models_, ESP_MN_PREFIX, nullptr);
    if (model_name == nullptr) {
        ESP_LOGE(TAG, "No MultiNet model found (enable CONFIG_SR_MN_CN_MULTINET7_QUANT)");
        return false;
    }

    mn_iface_ = esp_mn_handle_from_name(model_name);
    if (mn_iface_ == nullptr) {
        ESP_LOGE(TAG, "No MultiNet interface for %s", model_name);
        return false;
    }

    mn_data_ = mn_iface_->create(model_name, kCommandTimeoutMs);
    if (mn_data_ == nullptr) {
        ESP_LOGE(TAG, "Failed to create MultiNet model %s", model_name);
        return false;
    }

    esp_mn_commands_alloc(mn_iface_, mn_data_);
    for (const auto& cmd : kCommands) {
        esp_err_t ret = esp_mn_commands_add(cmd.id, cmd.pinyin);
        if (ret != ESP_OK) {
            ESP_LOGE(TAG, "Failed to add command '%s' (%s) (err=%d)", cmd.phrase, cmd.pinyin, ret);
        }
    }
    esp_mn_error_t* err = esp_mn_commands_update();
    if (err != nullptr) {
        ESP_LOGE(TAG, "Some MultiNet commands could not be parsed");
    }

    int chunk = mn_iface_->get_samp_chunksize(mn_data_);
    int rate = mn_iface_->get_samp_rate(mn_data_);
    ESP_LOGI(TAG, "MultiNet '%s' ready: rate=%d chunk=%d commands=%zu",
             model_name, rate, chunk, sizeof(kCommands) / sizeof(kCommands[0]));
    return true;
}

void EspCommandRecognizer::OnWakeWordDetected(std::function<void(const std::string&)> callback) {
    callback_ = std::move(callback);
}

void EspCommandRecognizer::Start() {
    running_ = true;
}

void EspCommandRecognizer::Stop() {
    running_ = false;
    std::lock_guard<std::mutex> lock(buffer_mutex_);
    buffer_.clear();
    if (mn_data_ != nullptr && mn_iface_ != nullptr) {
        mn_iface_->clean(mn_data_);
    }
}

void EspCommandRecognizer::Feed(const std::vector<int16_t>& data) {
    if (mn_data_ == nullptr) {
        return;
    }

    std::string detected;
    bool got_result = false;

    {
        std::lock_guard<std::mutex> lock(buffer_mutex_);
        if (!running_) {
            return;
        }

        if (codec_ != nullptr && codec_->input_channels() > 1) {
            for (size_t i = 0; i < data.size(); i += codec_->input_channels()) {
                buffer_.push_back(data[i]);
            }
        } else {
            buffer_.insert(buffer_.end(), data.begin(), data.end());
        }

        int chunk = mn_iface_->get_samp_chunksize(mn_data_);
        while (static_cast<int>(buffer_.size()) >= chunk) {
            esp_mn_state_t state = mn_iface_->detect(mn_data_, buffer_.data());
            if (state == ESP_MN_STATE_DETECTED) {
                esp_mn_results_t* res = mn_iface_->get_results(mn_data_);
                if (res != nullptr && res->num > 0) {
                    // Map the recognized command id back to the Chinese phrase
                    // (esp_mn_commands_get_string would return the pinyin we
                    // registered, which BabyLogPage cannot keyword-match).
                    int cid = res->command_id[0];
                    for (const auto& cmd : kCommands) {
                        if (cmd.id == cid) {
                            detected = cmd.phrase;
                            break;
                        }
                    }
                    last_command_ = detected;
                    ESP_LOGI(TAG, "Command detected: '%s' (id=%d)", detected.c_str(), cid);
                }
                got_result = true;
                running_ = false;
                mn_iface_->clean(mn_data_);
                buffer_.clear();
                break;
            } else if (state == ESP_MN_STATE_TIMEOUT) {
                ESP_LOGI(TAG, "Command recognition timed out");
                got_result = true;
                running_ = false;
                mn_iface_->clean(mn_data_);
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
    if (mn_data_ == nullptr || mn_iface_ == nullptr) {
        return 0;
    }
    return static_cast<size_t>(mn_iface_->get_samp_chunksize(mn_data_));
}
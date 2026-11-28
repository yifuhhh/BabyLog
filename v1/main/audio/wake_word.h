#ifndef WAKE_WORD_H
#define WAKE_WORD_H

#include <string>
#include <vector>
#include <functional>

#include <model_path.h>
#include "audio_codec.h"

class WakeWord {
public:
    virtual ~WakeWord() = default;
    
    virtual bool Initialize(AudioCodec* codec, srmodel_list_t* models_list) = 0;
    virtual void Feed(const std::vector<int16_t>& data) = 0;
    virtual void OnWakeWordDetected(std::function<void(const std::string& wake_word)> callback) = 0;
    virtual void Start() = 0;
    virtual void Stop() = 0;
    virtual size_t GetFeedSize() = 0;
    virtual void EncodeWakeWordData() = 0;
    virtual bool GetWakeWordOpus(std::vector<uint8_t>& opus) = 0;
    virtual const std::string& GetLastDetectedWakeWord() const = 0;
    // Select the active recognition language (e.g. "cn"/"en"). Default no-op
    // for recognizers that only support one language.
    virtual void SetLanguage(const std::string& lang) { (void)lang; }
    // Free all internally-allocated model state (workspaces, command lists,
    // mmap'd model data). After this the recognizer is uninitialized: a
    // later Initialize() reloads everything before Start()/Feed() work.
    // Default no-op for recognizers that own no models.
    virtual void ReleaseModels() {}
};

#endif

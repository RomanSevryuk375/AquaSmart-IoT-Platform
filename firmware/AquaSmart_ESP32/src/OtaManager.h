#ifndef OTA_MANAGER_H
#define OTA_MANAGER_H

#include <OtaStateMachine.h>
#include "ApiClient.h"
#include "AppState.h"
#include "RelayManager.h"

using OtaBannerCallback = void (*)(const char* line0, const char* line1);
using OtaSafeStateCallback = void (*)();

class OtaManager {
public:
    void begin(
        ApiClient* apiClient,
        OtaSafeStateCallback safeStateCallback,
        OtaBannerCallback bannerCallback);

    bool handlePostBootConfirmation(DeviceConfig& config, ErrorCode& errorOut);
    bool checkAndPerformUpdate(DeviceConfig& config, SystemState& systemState, ErrorCode& errorOut);

    bool isPostBootConfirmed() const { return _postBootConfirmed; }

private:
    ApiClient* _apiClient = nullptr;
    OtaSafeStateCallback _safeStateCallback = nullptr;
    OtaBannerCallback _bannerCallback = nullptr;
    OtaStateMachine _stateMachine;
    bool _postBootConfirmed = false;
    uint8_t _postBootRetryCount = 0;

    void showBanner(const char* line0, const char* line1) const;
    bool streamDownloadAndWrite(
        const char* downloadPath,
        char* outSha256Hex,
        size_t outSha256Size,
        char* outError,
        size_t outErrorSize);
};

#endif

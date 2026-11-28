#include <Arduino.h>
#include <Wire.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>

#include <ProtocolCodecs.h>
#include <TelemetryQueue.h>
#include <UiController.h>

#include "ApiClient.h"
#include "ConfigStore.h"
#include "DisplayManager.h"
#include "InputManager.h"
#include "LedIndicator.h"
#include "MqttClientEx.h"
#include "OtaManager.h"
#include "RelayManager.h"
#include "RtcClock.h"
#include "SensorManager.h"
#include "WiFiManagerEx.h"

namespace {
constexpr uint32_t CONFIG_RETRY_INTERVAL_MS = 15000;
constexpr uint32_t OTA_PERIODIC_CHECK_INTERVAL_MS = 1800000;  // 30 minutes
constexpr uint32_t OTA_POSTBOOT_RETRY_INTERVAL_MS = 10000;
constexpr uint32_t HTTP_FALLBACK_MAX_BACKOFF_MS = 30000;

SemaphoreHandle_t stateMutex = nullptr;

struct StateLock {
    explicit StateLock(SemaphoreHandle_t m) : mutex(m) {
        if (mutex != nullptr) {
            xSemaphoreTake(mutex, portMAX_DELAY);
        }
    }
    ~StateLock() {
        if (mutex != nullptr) {
            xSemaphoreGive(mutex);
        }
    }
    SemaphoreHandle_t mutex;
};

DeviceConfig deviceConfig{};
BackendRuntimeConfig runtimeConfig{};
BackendRuntimeConfig stagedRuntimeConfig{};
bool stagedRuntimeConfigReady = false;

// Dedicated Core 0 network buffers (kept off FreeRTOS task stack to prevent stack overflow).
BackendRuntimeConfig netFetchedConfig{};
TelemetryRecord netTelemetryBatch[MAX_HTTP_BATCH_SIZE]{};
PendingCommand netPendingCommands[8]{};

SystemState systemState = SystemState::BOOT;
ErrorRegistry errorRegistry;

RelayManager relayManager;
SensorManager sensorManager;
TelemetryQueue telemetryQueue;
WiFiManagerEx wifiManager;
RtcClock rtcClock;
ApiClient apiClient;
MqttClientEx mqttClient;
OtaManager otaManager;
DisplayManager displayManager;
InputManager inputManager;
LedIndicator ledIndicator;
UiController uiController;

bool apiHealthy = false;
bool mqttConnectedCached = false;
uint32_t mqttReconnectCountCached = 0;
int lastHttpStatus = 0;
bool runtimeConfigLoaded = false;
bool serverConfigSyncedOnce = false;
bool bootRelaySyncPublished = false;
bool netPulseActivity = false;

// Cross-core signals (UI Core 1 <-> Network Core 0)
bool reqSyncConfig = false;
bool reqFlushQueue = false;
bool reqOtaCheck = false;
bool reqDisconnectAndReboot = false;
bool reqDisconnectAndReset = false;

char cachedIsoUtc[25] = "1970-01-01T00:00:00Z";
bool cachedTimeValid = false;
int64_t pendingServerEpoch = 0;

bool otaBannerActive = false;
uint32_t otaBannerUntilMs = 0;
char otaBannerLine0[17] = {};
char otaBannerLine1[17] = {};

uint32_t lastConfigAttemptAtMs = 0;
uint32_t lastTelemetryAttemptAtMs = 0;
uint32_t lastCommandPollAtMs = 0;
uint32_t httpCommandBackoffMs = 3000;
uint32_t lastHttpPingAtMs = 0;
uint32_t lastOtaCheckAtMs = 0;
uint32_t lastPostBootAttemptAtMs = 0;

uint32_t sequenceNumber = 0;
uint32_t telemetrySentCount = 0;
char runtimeMacCanonical[18] = "00:00:00:00:00:00";
char runtimeMacCompact[13] = "000000000000";
}  // namespace

void setErrorLocked(ErrorCode errorCode, const char* message, bool critical = false) {
    bool alreadyActive = false;
    for (size_t i = 0; i < errorRegistry.count(); ++i) {
        const ErrorEntry* entry = errorRegistry.get(i);
        if (entry != nullptr && entry->code == errorCode &&
            std::strncmp(entry->detail, message != nullptr ? message : "", sizeof(entry->detail) - 1) == 0) {
            alreadyActive = true;
            break;
        }
    }
    errorRegistry.set(errorCode, message, critical);
    if (!alreadyActive) {
        Serial.printf("[ERR] %s %s\r\n", ErrorRegistry::codeLabel(errorCode), message);
    }
}

void setError(ErrorCode errorCode, const char* message, bool critical = false) {
    StateLock lock(stateMutex);
    setErrorLocked(errorCode, message, critical);
}

void clearError(ErrorCode errorCode) {
    StateLock lock(stateMutex);
    errorRegistry.clear(errorCode);
}

void changeState(SystemState nextState) {
    StateLock lock(stateMutex);
    if (systemState == nextState) {
        return;
    }
    Serial.printf("[STATE] %d -> %d\r\n", static_cast<int>(systemState), static_cast<int>(nextState));
    systemState = nextState;
}

void onOtaBanner(const char* line0, const char* line1) {
    StateLock lock(stateMutex);
    copyCString(otaBannerLine0, sizeof(otaBannerLine0), line0);
    copyCString(otaBannerLine1, sizeof(otaBannerLine1), line1);
    otaBannerActive = true;
    otaBannerUntilMs = millis() + 4000;
}

void onOtaSafeState() {
    StateLock lock(stateMutex);
    relayManager.setAllSafe();
}

void getCachedTime(char* outIso, size_t outSize, bool& outValid) {
    StateLock lock(stateMutex);
    copyCString(outIso, outSize, cachedIsoUtc);
    outValid = cachedTimeValid;
}

void publishPendingManualRelays() {
    if (!mqttClient.isConnected()) {
        return;
    }

    RelaySyncItem items[MAX_RELAY_COUNT];
    uint8_t channelsToClear[MAX_RELAY_COUNT];
    size_t count = 0;
    char nowIso[25] = {};
    bool timeValid = false;

    {
        StateLock lock(stateMutex);
        if (!relayManager.hasAnyPendingSync()) {
            return;
        }
        copyCString(nowIso, sizeof(nowIso), cachedIsoUtc);
        timeValid = cachedTimeValid;
        const RelayRuntimeConfig* channels = relayManager.channels();
        for (size_t i = 0; i < MAX_RELAY_COUNT; ++i) {
            if (channels[i].pendingSync && channels[i].configured && channels[i].relayId[0] != '\0') {
                copyCString(items[count].relayId, sizeof(items[count].relayId), channels[i].relayId);
                items[count].state = channels[i].currentState;
                items[count].isManual = channels[i].isManual;
                channelsToClear[count] = channels[i].channel;
                ++count;
            }
        }
    }

    if (count == 0) {
        return;
    }

    if (mqttClient.publishRelaysState("manual", timeValid ? nowIso : "1970-01-01T00:00:00Z", items, count)) {
        StateLock lock(stateMutex);
        for (size_t i = 0; i < count; ++i) {
            relayManager.markChannelSynced(channelsToClear[i]);
        }
        netPulseActivity = true;
        Serial.printf("[MQTT] Published %u manual relay override(s)\r\n", static_cast<unsigned>(count));
    }
}

void publishBootRelaysState() {
    if (bootRelaySyncPublished || !mqttClient.isConnected()) {
        return;
    }

    // Priority 1: offline manual overrides win before boot sync.
    publishPendingManualRelays();

    RelaySyncItem items[MAX_RELAY_COUNT];
    size_t count = 0;
    char nowIso[25] = {};
    bool timeValid = false;

    {
        StateLock lock(stateMutex);
        if (!runtimeConfigLoaded) {
            return;
        }
        copyCString(nowIso, sizeof(nowIso), cachedIsoUtc);
        timeValid = cachedTimeValid;
        const RelayRuntimeConfig* channels = relayManager.channels();
        for (size_t i = 0; i < MAX_RELAY_COUNT; ++i) {
            if (channels[i].configured &&
                channels[i].relayId[0] != '\0' &&
                !channels[i].pendingSync &&
                channels[i].lastChangeSource == RelayChangeSource::BOOT) {
                copyCString(items[count].relayId, sizeof(items[count].relayId), channels[i].relayId);
                items[count].state = channels[i].currentState;
                items[count].isManual = channels[i].isManual;
                ++count;
            }
        }
    }

    if (count > 0) {
        if (mqttClient.publishRelaysState("boot", timeValid ? nowIso : "1970-01-01T00:00:00Z", items, count)) {
            bootRelaySyncPublished = true;
            StateLock lock(stateMutex);
            netPulseActivity = true;
            Serial.printf("[MQTT] Published boot state for %u relay(s)\r\n", static_cast<unsigned>(count));
        }
    } else {
        bootRelaySyncPublished = true;
    }
}

TelemetryRecord buildTelemetryRecord(const SensorRuntimeConfig& sensor, const char* timestamp) {
    TelemetryRecord record{};
    copyCString(record.sensorId, sizeof(record.sensorId), sensor.sensorId);
    const char* key = sensor.localKey[0] != '\0' ? sensor.localKey : "sensor";
    copyCString(record.localSensorKey, sizeof(record.localSensorKey), key);
    record.value = sensor.lastValue;
    copyCString(record.recordedAt, sizeof(record.recordedAt), timestamp);
    record.critical = TelemetryQueue::isCriticalRole(sensor.role);

    TelemetryQueue::formatExternalMessageId(
        record.externalMessageId,
        sizeof(record.externalMessageId),
        runtimeMacCompact,
        deviceConfig.bootCounter,
        ++sequenceNumber,
        record.localSensorKey);

    return record;
}

void queueSensorTelemetryCore1() {
    if (!rtcClock.isTimeValid()) {
        return;
    }

    const String isoTs = rtcClock.getIsoTimestampUtc();
    ErrorCode queueError = ErrorCode::NONE;

    StateLock lock(stateMutex);
    for (size_t index = 0; index < runtimeConfig.sensorCount; ++index) {
        auto& sensor = runtimeConfig.sensors[index];
        if (!sensor.enabled || !sensor.hasValue || sensor.hasError || sensor.sensorId[0] == '\0') {
            continue;
        }
        if (sensor.lastQueuedAtMs == sensor.lastPollAtMs) {
            continue;
        }

        TelemetryRecord record = buildTelemetryRecord(sensor, isoTs.c_str());
        if (!telemetryQueue.enqueue(record, queueError)) {
            if (queueError != ErrorCode::NONE) {
                setErrorLocked(queueError, "Queue overflow");
            }
            continue;
        }
        if (queueError == ErrorCode::E009_QUEUE_OVERFLOW) {
            setErrorLocked(queueError, "Queue evicted");
            queueError = ErrorCode::NONE;
        }

        sensor.lastQueuedAtMs = sensor.lastPollAtMs;
    }
}

void sendQueuedTelemetryNet(bool forceFlush) {
    if (!wifiManager.isConnected()) {
        return;
    }

    bool timeValid = false;
    char ignoredIso[25] = {};
    getCachedTime(ignoredIso, sizeof(ignoredIso), timeValid);
    if (!timeValid) {
        return;
    }

    size_t batchSize = 0;
    const bool useMqtt = mqttClient.isConnected();

    {
        StateLock lock(stateMutex);
        if (telemetryQueue.count() == 0) {
            return;
        }
        const uint32_t sendInterval = runtimeConfigLoaded ? runtimeConfig.sendIntervalMs : deviceConfig.sendIntervalMs;
        if (!forceFlush && (millis() - lastTelemetryAttemptAtMs < sendInterval)) {
            return;
        }
        lastTelemetryAttemptAtMs = millis();

        const size_t configuredMax = (runtimeConfigLoaded && runtimeConfig.maxBatchSize > 0)
            ? runtimeConfig.maxBatchSize
            : deviceConfig.maxBatchSize;
        const size_t effectiveCap = useMqtt
            ? (configuredMax < deviceConfig.maxMqttBatchSize ? configuredMax : deviceConfig.maxMqttBatchSize)
            : configuredMax;
        const size_t maxBatchSize = TelemetryQueue::computeBatchLimit(effectiveCap, useMqtt);
        batchSize = telemetryQueue.peekBatch(netTelemetryBatch, maxBatchSize);
    }

    if (batchSize == 0) {
        return;
    }

    if (useMqtt) {
        if (mqttClient.publishTelemetry(netTelemetryBatch, batchSize)) {
            StateLock lock(stateMutex);
            telemetryQueue.removeProcessed(batchSize, 0);
            telemetrySentCount += static_cast<uint32_t>(batchSize);
            netPulseActivity = true;
            errorRegistry.clear(ErrorCode::E005_BACKEND_UNAVAILABLE);
            errorRegistry.clear(ErrorCode::E011_MQTT_DISCONNECTED);
        } else {
            setError(ErrorCode::E011_MQTT_DISCONNECTED, "MQTT pub fail");
        }
        return;
    }

    ApiTelemetryResponse telemetryResponse;
    ApiResult result = apiClient.sendTelemetry(netTelemetryBatch, batchSize, telemetryResponse);
    {
        StateLock lock(stateMutex);
        lastHttpStatus = result.statusCode;
        if (!result.success) {
            if (result.statusCode == 401 || result.statusCode == 403) {
                setErrorLocked(ErrorCode::E010_DEVICE_TOKEN_MISSING, "Token rejected", true);
            } else {
                setErrorLocked(ErrorCode::E005_BACKEND_UNAVAILABLE, "Telemetry failed");
            }
            apiHealthy = false;
            return;
        }

        telemetryQueue.removeProcessed(
            static_cast<size_t>(telemetryResponse.acceptedCount),
            static_cast<size_t>(telemetryResponse.skippedCount));
        telemetrySentCount += static_cast<uint32_t>(telemetryResponse.acceptedCount);
        apiHealthy = true;
        netPulseActivity = true;
        errorRegistry.clear(ErrorCode::E005_BACKEND_UNAVAILABLE);
        if (telemetryResponse.validationErrorCount > 0) {
            setErrorLocked(ErrorCode::E006_BACKEND_VALIDATION, "Validation err");
        } else {
            errorRegistry.clear(ErrorCode::E006_BACKEND_VALIDATION);
        }
    }
}

void processHttpFallbackPingNet() {
    if (!wifiManager.isConnected() || mqttClient.isConnected() || deviceConfig.controllerId[0] == '\0') {
        return;
    }

    const uint32_t intervalMs = static_cast<uint32_t>(
        deviceConfig.mqttHeartbeatIntervalSec > 0 ? deviceConfig.mqttHeartbeatIntervalSec : 60) * 1000UL;
    if (lastHttpPingAtMs != 0 && (millis() - lastHttpPingAtMs < intervalMs)) {
        return;
    }
    lastHttpPingAtMs = millis();

    int64_t serverEpoch = 0;
    const ApiResult res = apiClient.pingController(deviceConfig.controllerId, serverEpoch);
    StateLock lock(stateMutex);
    lastHttpStatus = res.statusCode;
    if (!res.success) {
        apiHealthy = false;
        setErrorLocked(ErrorCode::E005_BACKEND_UNAVAILABLE, "HTTP ping fail");
        return;
    }

    apiHealthy = true;
    netPulseActivity = true;
    errorRegistry.clear(ErrorCode::E005_BACKEND_UNAVAILABLE);
    if (!cachedTimeValid && serverEpoch > 0) {
        pendingServerEpoch = serverEpoch;
    }
}

void processHttpFallbackCommandsNet() {
    if (!wifiManager.isConnected() || mqttClient.isConnected() || deviceConfig.controllerId[0] == '\0') {
        return;
    }

    // Back off HTTP polling cleanly when server is unreachable or config is not loaded yet.
    const uint32_t intervalMs = apiHealthy ? deviceConfig.commandPollIntervalMs : httpCommandBackoffMs;
    if (lastCommandPollAtMs != 0 && (millis() - lastCommandPollAtMs < intervalMs)) {
        return;
    }
    lastCommandPollAtMs = millis();

    size_t commandCount = 0;
    ApiResult result = apiClient.fetchPendingCommands(netPendingCommands, 8, commandCount, deviceConfig.controllerId);
    {
        StateLock lock(stateMutex);
        lastHttpStatus = result.statusCode;
        if (!result.success) {
            setErrorLocked(ErrorCode::E005_BACKEND_UNAVAILABLE, "Command poll fail");
            apiHealthy = false;
            httpCommandBackoffMs = (httpCommandBackoffMs * 2 > HTTP_FALLBACK_MAX_BACKOFF_MS)
                ? HTTP_FALLBACK_MAX_BACKOFF_MS
                : (httpCommandBackoffMs * 2);
            return;
        }
        apiHealthy = true;
        httpCommandBackoffMs = deviceConfig.commandPollIntervalMs;
    }

    char nowIso[25] = {};
    bool timeValid = false;
    getCachedTime(nowIso, sizeof(nowIso), timeValid);
    int64_t nowEpoch = 0;
    if (timeValid) {
        ProtocolCodecs::parseIso8601UtcToEpoch(nowIso, nowEpoch);
    }

    for (size_t index = 0; index < commandCount; ++index) {
        int64_t expireEpoch = 0;
        if (netPendingCommands[index].expireAt.length() > 0) {
            ProtocolCodecs::parseIso8601UtcToEpoch(netPendingCommands[index].expireAt.c_str(), expireEpoch);
        }

        const bool desiredState = netPendingCommands[index].action == 1;
        char errBuf[64] = {};
        CommandApplyStatus status;
        {
            StateLock lock(stateMutex);
            status = relayManager.applyServerCommand(
                netPendingCommands[index].id.c_str(),
                netPendingCommands[index].relayId.c_str(),
                desiredState,
                expireEpoch,
                nowEpoch,
                errBuf,
                sizeof(errBuf));
        }

        if (status == CommandApplyStatus::APPLIED || status == CommandApplyStatus::DUPLICATE) {
            ApiResult completeResult = apiClient.completeCommand(netPendingCommands[index].id);
            if (!completeResult.success) {
                setError(ErrorCode::E005_BACKEND_UNAVAILABLE, "Command ack fail");
                continue;
            }
            StateLock lock(stateMutex);
            netPulseActivity = true;
        } else {
            apiClient.failCommand(netPendingCommands[index].id, errBuf[0] != '\0' ? String(errBuf) : String("Command failed"));
        }
    }
}

bool loadRuntimeConfigNet(bool force) {
    if (!wifiManager.isConnected()) {
        return false;
    }
    if (!force && lastConfigAttemptAtMs != 0 && (millis() - lastConfigAttemptAtMs < CONFIG_RETRY_INTERVAL_MS)) {
        return false;
    }
    lastConfigAttemptAtMs = millis();

    netFetchedConfig = BackendRuntimeConfig{};
    String rawJson;
    ApiResult result = apiClient.fetchRuntimeConfig(netFetchedConfig, &rawJson);
    if (!result.success) {
        StateLock lock(stateMutex);
        lastHttpStatus = result.statusCode;
        if (result.statusCode == 401 || result.statusCode == 403) {
            setErrorLocked(ErrorCode::E010_DEVICE_TOKEN_MISSING, "Token rejected", true);
        } else {
            setErrorLocked(ErrorCode::E005_BACKEND_UNAVAILABLE, "Config fetch fail");
        }
        apiHealthy = false;
        return false;
    }

    ConfigStore::saveRuntimeConfigCache(rawJson.c_str(), netFetchedConfig.configVersion);
    {
        StateLock lock(stateMutex);
        lastHttpStatus = result.statusCode;
        stagedRuntimeConfig = netFetchedConfig;
        stagedRuntimeConfigReady = true;
        serverConfigSyncedOnce = true;
        apiHealthy = true;
        httpCommandBackoffMs = deviceConfig.commandPollIntervalMs;
        netPulseActivity = true;
        errorRegistry.clear(ErrorCode::E005_BACKEND_UNAVAILABLE);
        errorRegistry.clear(ErrorCode::E010_DEVICE_TOKEN_MISSING);
    }

    Serial.printf("[CFG] Synced config v%llu (sensors=%u relays=%u)\r\n",
                  static_cast<unsigned long long>(netFetchedConfig.configVersion),
                  static_cast<unsigned>(netFetchedConfig.sensorCount),
                  static_cast<unsigned>(netFetchedConfig.relayCount));
    return true;
}

void processMqttIncomingNet() {
    if (!mqttClient.isConnected()) {
        return;
    }

    char nowIso[25] = {};
    bool timeValid = false;
    getCachedTime(nowIso, sizeof(nowIso), timeValid);
    int64_t nowEpoch = 0;
    if (timeValid) {
        ProtocolCodecs::parseIso8601UtcToEpoch(nowIso, nowEpoch);
    }

    MqttRelayCommand cmd{};
    while (mqttClient.popIncomingCommand(cmd)) {
        char errBuf[64] = {};
        CommandApplyStatus status;
        {
            StateLock lock(stateMutex);
            status = relayManager.applyServerCommand(
                cmd.commandId,
                cmd.relayId,
                cmd.targetState,
                cmd.expireAtEpochSec,
                nowEpoch,
                errBuf,
                sizeof(errBuf));
        }

        const bool completed = (status == CommandApplyStatus::APPLIED || status == CommandApplyStatus::DUPLICATE);
        mqttClient.publishCommandAck(
            cmd.commandId,
            completed,
            completed ? nullptr : (errBuf[0] != '\0' ? errBuf : "Command failed"),
            timeValid ? nowIso : "1970-01-01T00:00:00Z");

        {
            StateLock lock(stateMutex);
            netPulseActivity = true;
        }
        Serial.printf("[MQTT] Command %s relay=%s target=%d -> %s\r\n",
                      cmd.commandId,
                      cmd.relayId,
                      cmd.targetState ? 1 : 0,
                      completed ? "completed" : "failed");
    }

    ConfigNotifyMessage notify{};
    if (mqttClient.popConfigNotify(notify)) {
        uint64_t localVersion = 0;
        {
            StateLock lock(stateMutex);
            localVersion = runtimeConfig.configVersion;
        }
        Serial.printf("[MQTT] config/notify version=%llu (local=%llu, reason=%s)\r\n",
                      static_cast<unsigned long long>(notify.version),
                      static_cast<unsigned long long>(localVersion),
                      notify.reason);
        if (ProtocolCodecs::shouldTriggerConfigSync(notify.version, localVersion)) {
            loadRuntimeConfigNet(true);
        }
    }
}

void runOtaCheckNet() {
    if (!wifiManager.isConnected()) {
        return;
    }

    lastOtaCheckAtMs = millis();
    SystemState localState;
    {
        StateLock lock(stateMutex);
        localState = systemState;
    }

    ErrorCode otaErr = ErrorCode::NONE;
    const bool ok = otaManager.checkAndPerformUpdate(deviceConfig, localState, otaErr);
    {
        StateLock lock(stateMutex);
        systemState = localState;
        if (ok) {
            errorRegistry.clear(ErrorCode::E012_OTA_FAILED);
        } else if (otaErr != ErrorCode::NONE) {
            setErrorLocked(otaErr, otaErr == ErrorCode::E010_DEVICE_TOKEN_MISSING ? "OTA token err" : "OTA check fail");
        }
    }
}

void networkTask(void*) {
    for (;;) {
        bool doSyncConfig = false;
        bool doFlushQueue = false;
        bool doOtaCheck = false;
        bool doReboot = false;
        bool doReset = false;
        SystemState currentState;

        {
            StateLock lock(stateMutex);
            currentState = systemState;
            doSyncConfig = reqSyncConfig;
            doFlushQueue = reqFlushQueue;
            doOtaCheck = reqOtaCheck;
            doReboot = reqDisconnectAndReboot;
            doReset = reqDisconnectAndReset;
            reqSyncConfig = false;
            reqFlushQueue = false;
            reqOtaCheck = false;
        }

        if (doReboot) {
            mqttClient.disconnect();
            delay(150);
            ESP.restart();
        }
        if (doReset) {
            mqttClient.disconnect();
            ConfigStore::reset();
            delay(300);
            ESP.restart();
        }

        if (currentState == SystemState::CONNECT_WIFI || !wifiManager.isConnected()) {
            ErrorCode wifiErr = ErrorCode::NONE;
            SystemState nextState = currentState;
            wifiManager.update(nextState, wifiErr);
            if (nextState != currentState) {
                changeState(nextState);
                currentState = nextState;
            }
            if (wifiErr != ErrorCode::NONE) {
                setError(wifiErr, "WiFi timeout");
            }
        }

        if (currentState == SystemState::CONNECT_WIFI && wifiManager.isConnected()) {
            clearError(ErrorCode::E002_WIFI_FAILED);
            changeState(SystemState::SYNC_TIME);
            currentState = SystemState::SYNC_TIME;
        }

        if (wifiManager.isConnected() && currentState == SystemState::SYNC_TIME) {
            changeState(SystemState::CONNECT_MQTT);
            currentState = SystemState::CONNECT_MQTT;
        }

        if (doSyncConfig || (wifiManager.isConnected() && !serverConfigSyncedOnce)) {
            loadRuntimeConfigNet(doSyncConfig);
        }

        if (wifiManager.isConnected() && !otaManager.isPostBootConfirmed() &&
            (lastPostBootAttemptAtMs == 0 || millis() - lastPostBootAttemptAtMs >= OTA_POSTBOOT_RETRY_INTERVAL_MS)) {
            lastPostBootAttemptAtMs = millis();
            ErrorCode otaErr = ErrorCode::NONE;
            otaManager.handlePostBootConfirmation(deviceConfig, otaErr);
            if (otaErr != ErrorCode::NONE) {
                setError(otaErr, "OTA rollback");
            }
        }

        const String ipStr = wifiManager.isConnected() ? wifiManager.localIp().toString() : String("0.0.0.0");
        const int rssi = wifiManager.isConnected() ? WiFi.RSSI() : 0;
        char nowIso[25] = {};
        bool timeValid = false;
        getCachedTime(nowIso, sizeof(nowIso), timeValid);

        if (currentState != SystemState::SAFE_MODE && currentState != SystemState::OTA_UPDATING) {
            ErrorCode mqttErr = ErrorCode::NONE;
            mqttClient.update(
                wifiManager.isConnected(),
                ipStr.c_str(),
                rssi,
                timeValid ? nowIso : "1970-01-01T00:00:00Z",
                mqttErr);
            if (mqttErr != ErrorCode::NONE) {
                setError(mqttErr, "MQTT disconn");
            }
        }

        if (mqttClient.consumeJustConnected()) {
            clearError(ErrorCode::E011_MQTT_DISCONNECTED);
            publishPendingManualRelays();
            publishBootRelaysState();
            mqttClient.completeSessionStartup(
                ipStr.c_str(),
                rssi,
                millis() / 1000UL,
                timeValid ? nowIso : "1970-01-01T00:00:00Z");
            if (!otaManager.isPostBootConfirmed()) {
                ErrorCode otaErr = ErrorCode::NONE;
                otaManager.handlePostBootConfirmation(deviceConfig, otaErr);
                if (otaErr != ErrorCode::NONE) {
                    setError(otaErr, "OTA rollback");
                }
            }
        }

        processMqttIncomingNet();

        const bool mqttNow = mqttClient.isConnected();
        {
            StateLock lock(stateMutex);
            mqttConnectedCached = mqttNow;
            mqttReconnectCountCached = mqttClient.reconnectCount();
        }

        if (wifiManager.isConnected() && mqttNow) {
            changeState(SystemState::ONLINE);
            publishPendingManualRelays();
            if (!bootRelaySyncPublished) {
                publishBootRelaysState();
            }
            sendQueuedTelemetryNet(doFlushQueue);
            if (doOtaCheck || (otaManager.isPostBootConfirmed() &&
                (millis() - lastOtaCheckAtMs >= OTA_PERIODIC_CHECK_INTERVAL_MS))) {
                runOtaCheckNet();
            }
        } else if (wifiManager.isConnected() && currentState != SystemState::SAFE_MODE) {
            changeState(SystemState::DEGRADED_OFFLINE);
            processHttpFallbackPingNet();
            sendQueuedTelemetryNet(doFlushQueue);
            processHttpFallbackCommandsNet();
            if (doOtaCheck) {
                runOtaCheckNet();
            }
        } else if (currentState != SystemState::SAFE_MODE && currentState != SystemState::CONNECT_WIFI) {
            changeState(SystemState::DEGRADED_OFFLINE);
        }

        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

void initializeRuntimeIdentity() {
    String rawMac = wifiManager.macAddress();
    if (!ProtocolCodecs::normalizeMacCanonical(rawMac.c_str(), runtimeMacCanonical, sizeof(runtimeMacCanonical))) {
        copyCString(runtimeMacCanonical, sizeof(runtimeMacCanonical), "00:00:00:00:00:00");
    }
    if (!ProtocolCodecs::normalizeMacCompact(runtimeMacCanonical, runtimeMacCompact, sizeof(runtimeMacCompact))) {
        copyCString(runtimeMacCompact, sizeof(runtimeMacCompact), "000000000000");
    }
    apiClient.setMacAddress(String(runtimeMacCanonical));
}

void executeUiActionCore1(const UiAction& action, bool& pulseActivity) {
    StateLock lock(stateMutex);
    switch (action.type) {
        case UiActionType::NONE:
            break;
        case UiActionType::TOGGLE_RELAY_STATE:
            // pendingSync stays true until Core 0 confirms MQTT relays/state publish.
            if (relayManager.manualToggle(action.relayChannel, false)) {
                pulseActivity = true;
            }
            break;
        case UiActionType::TOGGLE_RELAY_MODE:
            if (relayManager.manualToggleMode(action.relayChannel, false)) {
                pulseActivity = true;
            }
            break;
        case UiActionType::SYNC_CONFIG:
            reqSyncConfig = true;
            pulseActivity = true;
            break;
        case UiActionType::FLUSH_QUEUE:
            reqFlushQueue = true;
            pulseActivity = true;
            break;
        case UiActionType::CLEAR_NON_CRITICAL_ERRORS:
            errorRegistry.clearNonCritical();
            break;
        case UiActionType::OTA_CHECK:
            reqOtaCheck = true;
            pulseActivity = true;
            break;
        case UiActionType::SAFE_STATE_ALL:
            relayManager.setAllSafe();
            pulseActivity = true;
            break;
        case UiActionType::REBOOT:
            Serial.println("[SYS] Manual reboot requested.");
            reqDisconnectAndReboot = true;
            break;
        case UiActionType::FACTORY_RESET:
            Serial.println("[RESET] Factory reset triggered via System -> Factory Reset!");
            systemState = SystemState::FACTORY_RESET;
            reqDisconnectAndReset = true;
            break;
    }
}

void setup() {
    Serial.begin(115200);
    delay(200);
    Serial.printf("[BOOT] AquaSmart firmware v%s\r\n", FIRMWARE_VERSION);

    stateMutex = xSemaphoreCreateMutex();
    changeState(SystemState::LOAD_CONFIG);

    WiFi.mode(WIFI_STA);
    WiFi.disconnect();
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
    ConfigStore::begin();
    ConfigStore::load(deviceConfig);
    ConfigStore::save(deviceConfig);
    runtimeConfigLoaded = ConfigStore::loadRuntimeConfigCache(runtimeConfig);

    changeState(SystemState::INIT_HARDWARE);

    // Apply safeState to all 8 relay channels BEFORE starting Wi-Fi/MQTT.
    relayManager.begin(deviceConfig);
    telemetryQueue.begin(deviceConfig.maxQueueSize);
    displayManager.begin();
    inputManager.begin();
    ledIndicator.begin();
    uiController.begin();
    wifiManager.begin(deviceConfig);
    initializeRuntimeIdentity();
    apiClient.begin(deviceConfig);
    mqttClient.begin(deviceConfig, runtimeMacCanonical);
    otaManager.begin(&apiClient, &onOtaSafeState, &onOtaBanner);

    if (!sensorManager.begin(deviceConfig)) {
        setError(ErrorCode::E007_SENSOR_READ_FAILED, "No sensors init");
    }

    if (runtimeConfigLoaded) {
        sensorManager.applyRuntimeConfig(runtimeConfig, deviceConfig);
        relayManager.applyRuntimeConfig(runtimeConfig, deviceConfig, false);
        Serial.printf("[CFG] Loaded NVS cache v%llu (sensors=%u relays=%u)\r\n",
                      static_cast<unsigned long long>(runtimeConfig.configVersion),
                      static_cast<unsigned>(runtimeConfig.sensorCount),
                      static_cast<unsigned>(runtimeConfig.relayCount));
    }

    if (!rtcClock.begin()) {
        setError(ErrorCode::E003_RTC_UNAVAILABLE, "RTC unavailable");
    }

    if (strlen(deviceConfig.deviceToken) == 0) {
        setError(ErrorCode::E010_DEVICE_TOKEN_MISSING, "Token missing", true);
        changeState(SystemState::SAFE_MODE);
    } else if (!ConfigStore::isValid(deviceConfig)) {
        setError(ErrorCode::E001_CONFIG_INVALID, "Config invalid", true);
        changeState(SystemState::SAFE_MODE);
    } else {
        changeState(SystemState::CONNECT_WIFI);
    }

    // Isolate all blocking TCP/HTTP/MQTT/OTA work on Core 0 so Core 1 UI/Relays stay < 10ms responsive.
    xTaskCreatePinnedToCore(&networkTask, "aqua-net", 12288, nullptr, 1, nullptr, 0);
}

void loop() {
    bool pulseActivity = false;

    // 1. Apply any newly fetched BackendRuntimeConfig from Core 0 on Core 1 (I2C/Sensor owner).
    {
        StateLock lock(stateMutex);
        if (stagedRuntimeConfigReady) {
            runtimeConfig = stagedRuntimeConfig;
            stagedRuntimeConfigReady = false;
            runtimeConfigLoaded = true;
            sensorManager.applyRuntimeConfig(runtimeConfig, deviceConfig);
            relayManager.applyRuntimeConfig(runtimeConfig, deviceConfig, false);
        }
        if (pendingServerEpoch > 0) {
            const int64_t ep = pendingServerEpoch;
            pendingServerEpoch = 0;
            if (rtcClock.syncFromServerEpoch(ep)) {
                errorRegistry.clear(ErrorCode::E003_RTC_UNAVAILABLE);
                errorRegistry.clear(ErrorCode::E004_TIME_INVALID);
            }
        }
        if (netPulseActivity) {
            pulseActivity = true;
            netPulseActivity = false;
        }
    }

    // 2. Non-blocking local input + 2-level LCD menu + immediate manual relay switching.
    size_t sensorCount = 0;
    size_t errCount = 0;
    {
        StateLock lock(stateMutex);
        sensorCount = runtimeConfig.isLoaded ? runtimeConfig.sensorCount : 0;
        errCount = errorRegistry.count();
    }

    const InputEvent inputEvent = inputManager.update();
    const UiAction action = uiController.handleInput(inputEvent, sensorCount, errCount);
    if (inputEvent.type != InputEventType::NONE) {
        Serial.printf("[UI] ev=%d long=%d -> lvl=%d root=%u relay=%u act=%d\r\n",
                      static_cast<int>(inputEvent.type),
                      inputEvent.longPress ? 1 : 0,
                      static_cast<int>(uiController.level()),
                      static_cast<unsigned>(uiController.rootIndex()),
                      static_cast<unsigned>(uiController.selectedRelayIndex()),
                      static_cast<int>(action.type));
    }
    executeUiActionCore1(action, pulseActivity);

    // 3. RTC (NTP + DS1307 I2C) & Sensors (I2C/OneWire/GPIO) strictly on Core 1.
    const bool wifiUp = wifiManager.isConnected();
    {
        ErrorCode rtcErr = ErrorCode::NONE;
        if (rtcClock.update(rtcErr, wifiUp)) {
            clearError(ErrorCode::E003_RTC_UNAVAILABLE);
            clearError(ErrorCode::E004_TIME_INVALID);
        } else if (rtcErr != ErrorCode::NONE) {
            setError(rtcErr, "Time sync fail");
        }
    }

    {
        StateLock lock(stateMutex);
        cachedTimeValid = rtcClock.isTimeValid();
        if (cachedTimeValid) {
            copyCString(cachedIsoUtc, sizeof(cachedIsoUtc), rtcClock.getIsoTimestampUtc().c_str());
        }
    }

    if (runtimeConfigLoaded) {
        ErrorCode sensorErr = ErrorCode::NONE;
        if (!sensorManager.update(sensorErr) && sensorErr != ErrorCode::NONE) {
            setError(sensorErr, "Sensor read fail");
        } else {
            clearError(ErrorCode::E007_SENSOR_READ_FAILED);
        }
        queueSensorTelemetryCore1();
    }

    // 4. Format LCD1602 lines under mutex, then write over I2C outside mutex.
    bool showOtaBanner = false;
    char banner0[17] = {};
    char banner1[17] = {};
    LcdLines formattedLines{};
    LcdViewContext viewCtx{};
    SystemState snapState = SystemState::BOOT;
    bool snapMqtt = false;
    bool hasErrors = false;

    {
        StateLock lock(stateMutex);
        if (otaBannerActive && (systemState == SystemState::OTA_UPDATING || millis() < otaBannerUntilMs)) {
            showOtaBanner = true;
            copyCString(banner0, sizeof(banner0), otaBannerLine0);
            copyCString(banner1, sizeof(banner1), otaBannerLine1);
        } else {
            otaBannerActive = false;
        }

        snapState = systemState;
        snapMqtt = mqttConnectedCached;
        hasErrors = errorRegistry.count() > 0;

        if (!showOtaBanner) {
            viewCtx.systemState = systemState;
            viewCtx.wifiConnected = wifiUp;
            viewCtx.mqttConnected = mqttConnectedCached;
            viewCtx.httpHealthy = apiHealthy;
            viewCtx.lastHttpStatus = lastHttpStatus;
            viewCtx.wifiRssi = wifiUp ? WiFi.RSSI() : 0;
            viewCtx.mqttReconnectCount = mqttReconnectCountCached;
            copyCString(viewCtx.wifiSsid, sizeof(viewCtx.wifiSsid), deviceConfig.wifiSsid);
            copyCString(viewCtx.ipAddress, sizeof(viewCtx.ipAddress),
                        wifiUp ? wifiManager.localIp().toString().c_str() : "0.0.0.0");
            copyCString(viewCtx.mqttHost, sizeof(viewCtx.mqttHost), deviceConfig.mqttHost);
            rtcClock.getShortTime(viewCtx.shortTime, sizeof(viewCtx.shortTime));
            rtcClock.getFullDateTime(viewCtx.fullDateTime, sizeof(viewCtx.fullDateTime));
            viewCtx.timeFromNtp = rtcClock.isSyncedFromNtp();
            viewCtx.timeValid = rtcClock.isTimeValid();
            viewCtx.queueCount = telemetryQueue.count();
            viewCtx.queueCapacity = telemetryQueue.capacity();
            viewCtx.telemetrySentCount = telemetrySentCount;
            viewCtx.snapshot = sensorManager.getSnapshot();
            viewCtx.snapshot.rtcAvailable = rtcClock.isRtcAvailable();
            viewCtx.runtimeConfig = &runtimeConfig;
            viewCtx.relays = relayManager.channels();
            viewCtx.errors = &errorRegistry;

            LcdViewFormatter::format(uiController, viewCtx, formattedLines);
        }
    }

    if (showOtaBanner) {
        displayManager.showBanner(banner0, banner1);
    } else {
        displayManager.renderLines(formattedLines);
    }

    ledIndicator.update(snapState, wifiUp, snapMqtt, pulseActivity, hasErrors);
    delay(2);
}

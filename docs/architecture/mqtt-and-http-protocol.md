# Протокол связи: MQTT + HTTP Fallback + OTA

Контроллер `ESP32` использует **гибридный транспорт**: основным каналом телеметрии и команд реле в реальном времени является **MQTT v5** через `EMQX 5.8`, а при недоступности брокера прошивка автоматически переключается на резервный **HTTP REST** через `ApiGateway (:5055)`.

---

## 1. Авторизация устройств и ACL в EMQX

`EMQX` не хранит локальных пользователей — проверка каждого подключения и права на топик делегируется в `DeviceService` по HTTP-вебхукам ([ops/emqx/emqx.conf](../../ops/emqx/emqx.conf)):

| Этап | Куда обращается EMQX | Заголовок | Что проверяется |
| :--- | :--- | :--- | :--- |
| **AuthN** | `POST http://device-api:8080/internal/mqtt/auth` | `x-internal-api-key` (`MQTT_WEBHOOK_SECRET`) | Для сервисного воркера (`device-service-worker`) — `MQTT_WORKER_PASSWORD`; для ESP32 — `username` = MAC-адрес (`AA:BB:CC:DD:EE:FF`), `password` = `deviceToken`, `clientid` |
| **ACL (AuthZ)** | `POST http://device-api:8080/internal/mqtt/acl` | `x-internal-api-key` (`MQTT_WEBHOOK_SECRET`) | `no_match = deny`, `deny_action = disconnect`. Контроллер может публиковать/подписываться **только** в топики своего компактного MAC |

> В прошивке `clientId` формируется как `aqua-esp32-{COMPACT_MAC}` (например, `aqua-esp32-240AC4000110`), где `{COMPACT_MAC}` — 12 символов hex в верхнем регистре без двоеточий.

---

## 2. Топики MQTT

Базовый префикс всех топиков устройств: `aquasmart/devices/{COMPACT_MAC}/` ([ProtocolCodecs.cpp](../../firmware/AquaSmart_ESP32/lib/AquaCore/src/ProtocolCodecs.cpp), [MqttGatewayBackgroundService.cs](../../src/Services/DeviceService/Device.Infrastrucrute/Mqtt/MqttGatewayBackgroundService.cs)).

`DeviceService` подписывается через Shared Subscription `$share/device-service/aquasmart/devices/+/{topic}` (QoS 1), что позволяет горизонтально масштабировать воркеры без дублирования обработки.

| Топик | Направление | QoS | Retain | Назначение и ключевые поля |
| :--- | :--- | :---: | :---: | :--- |
| `.../telemetry` | `ESP32 → Бэкенд` | 1 (подписка бэкенда) / 0 (`PubSubClient`) | `false` | Пакет до 20 записей в буфере `4096` байт (`macAddress`, `items[]` с `sensorId`, `value`, `externalMessageId`, `recordedAt`) |
| `.../commands` | `Бэкенд → ESP32` | 1 | `false` | Команда управления реле (`commandId`, `relayId`, `action`, `expireAt`) |
| `.../commands/ack` | `ESP32 → Бэкенд` | 1 / 0 (`PubSubClient`) | `false` | Подтверждение исполнения или ошибки команды (`commandId`, `success`, `errorMessage`, `executedAt`) |
| `.../relays/state` | `ESP32 → Бэкенд` | 1 / 0 (`PubSubClient`) | `false` | Синхронизация состояния реле при старте (`boot`) или локальном переключении (`manual`), приоритет ручных изменений |
| `.../status` | `ESP32 → Бэкенд` | 1 (`LWT`) / 0 | `true` | Heartbeat (`online`, `firmwareVersion`, `ip`, `rssi`, `uptimeSec`) и **LWT** (`offline`) при обрыве связи |
| `.../config/notify` | `Бэкенд → ESP32` | 1 | `false` | Уведомление об изменении конфигурации контроллера (`version`, `reason`) → триггерит HTTP sync |

---

## 3. HTTP маршруты для устройств и Fallback-режим

На `ApiGateway` ([appsettings.json](../../src/Gateway/ApiGateway/appsettings.json)) маршруты контроллеров выделены с приоритетом `Order: 1` и `AuthorizationPolicy: Anonymous` (JWT пользователя не требуется), а аутентификация выполняется на уровне целевого сервиса по `X-Device-Token` + `X-Mac-Address`:

| Метод и путь (через `:5055`) | Целевой сервис | Назначение |
| :--- | :--- | :--- |
| `GET /api/device/v1/controllers/me/config` | `DeviceService` | Получение `ControllerConfig` (список датчиков, реле, `configVersion`, интервалы) |
| `POST /api/device/v1/controllers/{id}/ping` | `DeviceService` | Fallback heartbeat и получение `serverEpoch` при недоступном MQTT |
| `GET /api/device/v1/commands/pending/{controllerId}` | `DeviceService` | Резервный опрос ожидающих команд реле с экспоненциальным backoff (`3с → 30с`) при сбоях |
| `POST /api/device/v1/commands/{id}/complete` | `DeviceService` | Подтверждение выполнения команды по HTTP |
| `POST /api/device/v1/commands/{id}/fail` | `DeviceService` | Передача ошибки выполнения команды по HTTP |
| `POST /api/telemetry/v1/data` | `TelemetryService` | Резервная пакетная отправка телеметрии по HTTP (до 50 записей в пакете) |

---

## 4. Поток OTA-обновления прошивки

```mermaid
sequenceDiagram
    participant ESP as ESP32 (Core 0 OtaManager)
    participant GW as ApiGateway (:5055)
    participant FW as FirmwareService (Go)
    participant Dev as DeviceService (gRPC :50051)
    participant S3 as MinIO (S3)

    ESP->>GW: GET /api/firmware/v1/ota/check?controller_id=...
    GW->>FW: Proxy (Order: 1, Anonymous)
    FW->>Dev: ValidateTokenByControllerId(controller_id, X-Device-Token)
    Dev-->>FW: is_valid = true
    FW-->>GW: has_update, campaign_id, version, download_url, file_hash
    GW-->>ESP: JSON OTAResponse

    ESP->>GW: GET /api/firmware/v1/ota/download/{campaignId}?controller_id=...
    GW->>FW: Proxy stream
    FW->>S3: GetObject(binary)
    S3-->>FW: .bin stream
    FW-->>GW: Proxy .bin stream
    GW-->>ESP: Stream .bin (SHA-256 + Update)

    ESP->>ESP: safeState на реле → Flash → Reboot
    ESP->>GW: POST /api/firmware/v1/ota/status (1=Downloading, 2=Flashing, 3=Success, 4=Failed)
    Note over ESP: При сбое после перезагрузки ESP32 откатывается на прошлую партицию и шлёт отчёт об ошибке
```

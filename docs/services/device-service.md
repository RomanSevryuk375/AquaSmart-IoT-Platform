# DeviceService

## Назначение
Управление аппаратными контроллерами (`ESP32`), их датчиками, каналами реле и очередью команд. Также выступает **MQTT-шлюзом** бэкенда для `EMQX` и внутренним gRPC-провайдером аутентификации устройств и метаданных.

## Стек и инфраструктура
- **Стек:** C# (.NET 8), Minimal API, MediatR (CQRS), FluentValidation, EF Core + Npgsql, Quartz.NET, MassTransit (RabbitMQ), **MQTTnet** (MQTT v5 клиент), **gRPC** (`device_integration.proto`), Redis.
- **Проект:** `src/Services/DeviceService/` (`Device.Domain`, `Device.Application`, `Device.Infrastrucrute`, `DeviceService`, тесты).
- **БД и брокер:** PostgreSQL (`device_db`), Redis (`redis:6379`), EMQX (`mqtt-broker:1883`).

## Порты и маршруты
- **HTTP:** `http://device-api:8080` (через `ApiGateway`: `/api/device/...`; проверка здоровья `GET /health`).
- **gRPC:** `device-api:50051` (`DeviceIntegrationGrpc`: `GetMetadata`, `ValidateToken`, `ValidateTokenByControllerId`, `ValidateHardwareAssignment`).

## Основные эндпоинты
- **Контроллеры (`Endpoints/Controllers/`):** CRUD контроллеров (`Add`, `GetAll`, `GetById`, `Update`, `Delete`), а также device-facing `GET /controllers/me/config` (с `X-Mac-Address` + `X-Device-Token`) и `POST /controllers/{id}/ping`.
- **Датчики и Реле (`Endpoints/Sensors/`, `Endpoints/Relays/`):** CRUD датчиков и реле, ручное управление `ToggleRelayStateEndpoint` и переключение режима `ToggleRelayModeEndpoint` (`MAN` / `AUTO`).
- **Команды HTTP Fallback (`Endpoints/RelayCommands/`):** `GetPendingCommandsEndpoint`, `MarkCommandAsCompletedEndpoint`, `MarkCommandAsFailedEndpoint`.
- **Вебхуки EMQX (`Endpoints/Internal/`):** `MqttAuthEndpoint` (`/internal/mqtt/auth`) и `MqttAclEndpoint` (`/internal/mqtt/acl`), защищённые `X-Internal-Api-Key`.

## Фоновые задачи и события
- **MQTT воркер:** `MqttGatewayBackgroundService` — shared subscription `$share/device-service/aquasmart/devices/+/{telemetry,commands/ack,relays/state,status}` (QoS 1), публикация `commands` и `config/notify`.
- **Quartz jobs:** `CheckOfflineControllersJob`, `RetryRelayCommandsJob`, `DeleteCompletedCommandsJob`.
- **MassTransit Consumers:** `RelayChangeStateConsumer`, `SensorNoDataConsumer`.

## Зависимости и статус
- **Зависит от:** PostgreSQL (`device_db`), Redis, RabbitMQ, EMQX (`mqtt-broker:1883`).
- **Потребители gRPC:** `ControlService`, `TelemetryService`, `FirmwareService`.
- **Статус:** работает в `docker-compose.yml`.

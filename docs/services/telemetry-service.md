# TelemetryService

## Назначение
Приём телеметрии от устройств (через RabbitMQ из MQTT-шлюза или напрямую по HTTP fallback), дедупликация по `ExternalMessageId`, хранение сырых и агрегированных временных рядов, мониторинг «замолчавших» датчиков и real-time рассылка клиентам через SignalR.

## Стек и инфраструктура
- **Стек:** C# (.NET 8), Minimal API, **SignalR**, MediatR (CQRS), FluentValidation, EF Core + Npgsql, Quartz.NET, MassTransit (RabbitMQ), Redis, gRPC-клиент (`device-api:50051`).
- **Проект:** `src/Services/TelemetryService/` (`Domain`, `Application`, `Infrastructure`, `TelemetryService`, тесты).
- **БД и кэш:** PostgreSQL (`telemetry_db`), Redis (`redis:6379`).

## Порты и маршруты
- **Внутри Compose:** `http://telemetry-api:8080` (через `ApiGateway`: `/api/telemetry/...` и `/hubs/...`).
- **Healthcheck:** `GET /health`.

## Основные эндпоинты
- **Ингест (`Order: 1` на Gateway, без JWT):** `POST /api/telemetry/v1/data` (`ReceiveBatchTelemetryEndpoint`) — пакетный приём телеметрии с проверкой `X-Device-Token`.
- **Чтение рядов (JWT):** `GET /api/telemetry/v1/data/raw` (`GetRawDataEndpoint`), `GET /api/telemetry/v1/data/aggregate` (`GetAggregatedDataEndpoint`).
- **Real-time:** `TelemetryHub` / `TelemetryHubEndpoint` (`/hubs/raw-telemetry` согласно `SignalRRoutes.RawTelemetry`, с cookie affinity на Gateway).

## Фоновые задачи и события
- **Quartz jobs:**
  - `CompressRawDataToMinutesJob`, `CompressRawDataToHoursJob`, `CompressRawDataToDaysJob` — многоуровневая агрегация сырых данных;
  - `CheckSensorStateJob` — обнаружение отсутствия свежих данных от датчиков и публикация алертов;
  - `CleanUpOldDataJob` — очистка устаревших записей по политике хранения.
- **MassTransit Consumers:** `TelemetryBatchReceivedFromDeviceConsumer` (основной поток из `DeviceService` / MQTT), а также синхронизация проекций `Ecosystem*` и `Sensor*`.

## Зависимости и статус
- **Зависит от:** PostgreSQL (`telemetry_db`), Redis, RabbitMQ, gRPC `DeviceService` (`device-api:50051`).
- **Статус:** работает в `docker-compose.yml`.

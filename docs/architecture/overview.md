# Обзор архитектуры AquaSmart (AquaAPI)

AquaAPI — распределённая IoT-платформа для мониторинга и автоматизации аквариумов, террариумов и гроубоксов. Бэкенд построен на микросервисной архитектуре (`.NET 8` + `Go`) с асинхронным взаимодействием через `RabbitMQ` / `EMQX` и синхронными вызовами по `HTTP/REST` и `gRPC`.

---

## Топология системы

```mermaid
flowchart TD
    Clients["Клиенты (Mobile / Web / Swagger)"] -->|"HTTP / SignalR"| GW["ApiGateway (YARP :5055)"]
    TG["Telegram API"] -->|"Webhook"| TGBot["TelegramBotService"]
    TGBot -->|"HTTP"| GW

    ESP["ESP32 / Wokwi"] -->|"MQTT :1883"| EMQX["EMQX Broker 5.8"]
    ESP -->|"HTTP Fallback / OTA"| GW

    EMQX -->|"Auth / ACL Hooks"| Device["DeviceService"]
    EMQX <-->|"Shared Sub / Publish"| Device

    GW --> Identity["IdentityService"]
    GW --> Device
    GW --> Control["ControlService"]
    GW --> Telemetry["TelemetryService"]
    GW --> Notification["NotificationService"]
    GW --> Firmware["FirmwareService (Go :5238)"]

    Control -->|"gRPC :50051"| Device
    Telemetry -->|"gRPC :50051"| Device
    Firmware -->|"gRPC :50051"| Device

    Identity --> PG[("PostgreSQL 16 (6 БД)")]
    Device --> PG
    Control --> PG
    Telemetry --> PG
    Notification --> PG
    Firmware --> PG

    Identity --> Redis[("Redis 7.2")]
    Device --> Redis
    Control --> Redis
    Telemetry --> Redis
    Notification --> Redis

    Identity <-->|"MassTransit Outbox"| RMQ["RabbitMQ"]
    Device <-->|"MassTransit Outbox"| RMQ
    Control <-->|"MassTransit Outbox"| RMQ
    Telemetry <-->|"MassTransit Outbox"| RMQ
    Notification <-->|"MassTransit Outbox"| RMQ

    Firmware -->|"Binaries S3"| MinIO[("MinIO")]
    GW -->|"Logs"| ES[("Elasticsearch / Kibana")]
```

---

## Сервисы, БД и порты (`docker-compose.yml`)

| Компонент | Стек | Порты хоста | База / Хранилище | Роль |
| :--- | :--- | :---: | :--- | :--- |
| **ApiGateway** | `.NET 8`, YARP | `5055:8080` | — | Единая точка входа, JWT-проверка, маршрутизация, Swagger |
| **IdentityService** | `.NET 8`, EF Core, Quartz | — (через Gateway) | `identity_db`, Redis | Пользователи, JWT/Refresh, привязка Telegram |
| **DeviceService** | `.NET 8`, EF Core, MQTTnet, gRPC | — (`:50051` внутренний) | `device_db`, Redis | Контроллеры, датчики, реле, команды, MQTT-воркер и вебхуки EMQX |
| **ControlService** | `.NET 8`, EF Core, Quartz | — (через Gateway) | `control_db`, Redis | Экосистемы, правила автоматизации, расписания, отпуск |
| **TelemetryService** | `.NET 8`, EF Core, Quartz, SignalR | — (через Gateway) | `telemetry_db`, Redis | Ингест, хранение/сжатие рядов, проверка простоев, `TelemetryHub` |
| **NotificationService** | `.NET 8`, EF Core, Quartz | — (через Gateway) | `notification_db`, Redis | Уведомления, напоминания, журнал обслуживания, Email/Telegram |
| **FirmwareService** | `Go`, `sqlx`, `pgx`, S3 | `5238:8080` + Gateway | `firmware_db`, MinIO | Профили железа, релизы прошивок, OTA-кампании |
| **TelegramBotService** | `.NET 8`, FSM | Вне Compose | — | Интерактивный Telegram-бот (вебхук + FSM-сценарии) |
| **BillingService** | `.NET 8`, DDD, EF Core | В разработке | `billing_db` | Тарифы, подписки, счета и платежи (готов Domain + Infra) |

### Инфраструктурные контейнеры

| Сервис | Контейнер | Порты хоста | Назначение |
| :--- | :--- | :---: | :--- |
| **PostgreSQL 16** | `aqua-postgres` | `5432` | БД сервисов (`postgres-init` создаёт `telemetry_db`, `device_db`, `control_db`, `identity_db`, `notification_db`, `firmware_db`) |
| **EMQX 5.8** | `aqua-emqx` | `1883`, `8883`, `18083` | MQTT v5 брокер и Dashboard |
| **RabbitMQ** | `aqua-rabbitmq` | `5672`, `15672` | Шина интеграционных событий (MassTransit) |
| **Redis 7.2** | `aqua-redis` | `6379` | Кэширование (FusionCache), кэш токенов устройств |
| **MinIO** | `aqua-minio` | `9000`, `9001` | S3-хранилище бинарников OTA (`aquasmart-firmware-bucket`) |
| **Elasticsearch / Kibana** | `aqua-elasticsearch` / `aqua-kibana` | `9200` / `5601` | Логи Serilog (`Kibana` под профилем `observability`) |

---

## Общие инженерные паттерны (`src/BuildingBlocks/`)

Все `.NET`-микросервисы используют общую библиотеку `BuildingBlocks`:

- **DDD (`BuildingBlocks.Domain`):** агрегаты `AggregateRoot`, инварианты на базе списков ошибок (`DomainGuard`), Value Objects, доменные события `IDomainEvent`.
- **Result Pattern:** бизнес-ошибки возвращаются через `Result<T>` и маппятся в HTTP-коды на Presentation-слое (`ToIResult()`) без использования исключений для управления потоком.
- **CQRS + MediatR (`BuildingBlocks.Application`):** команды и запросы проходят через общие pipeline behaviors (`LoggingBehavior`, `ValidationBehavior`, `TransactionBehavior`, `CacheBehavior`) и сервисные проверки изоляции ресурсов (например, `ControllerSecurityBehavior` в `DeviceService`).
- **Transactional Outbox (`BuildingBlocks.Infrastructure`):** перехватчик EF Core сохраняет доменные события в таблицу Outbox в той же транзакции, после чего фоновая задача публикует интеграционные события (`BuildingBlocks.IntegrationEvents`) в RabbitMQ через MassTransit.
- **Minimal API (`BuildingBlocks.Presentation`):** эндпоинты оформлены как отдельные классы `IEndpoint`.
- **Межсервисные контракты:**
  - Асинхронные события и команды — `src/Contracts/` и `BuildingBlocks.IntegrationEvents` (через RabbitMQ).
  - Синхронная проверка токенов устройств и метаданных — gRPC (`device_integration.proto`, `device-api:50051`).

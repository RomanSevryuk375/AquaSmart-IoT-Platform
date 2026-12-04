# Документация AquaSmart (AquaAPI)

Оглавление актуальной проектной документации. Быстрый старт локального стенда (Docker + Wokwi / физический ESP32) вынесен в [корневой README](../README.md) ([English](../README.en.md)).

---

## Архитектура (`architecture/`)

| Документ | Содержание |
| :--- | :--- |
| [overview.md](architecture/overview.md) | Общая топология платформы, порты, базы данных, паттерны `BuildingBlocks` |
| [mqtt-and-http-protocol.md](architecture/mqtt-and-http-protocol.md) | Гибридный транспорт `ESP32 ↔ EMQX / ApiGateway`, ACL/Auth вебхуки, OTA |
| [hardware-and-firmware.md](architecture/hardware-and-firmware.md) | Архитектура прошивки `ESP32` (`Core 0` / `Core 1`), `AquaCore`, `PinMap.h`, UI |
| [ADR-0001: EMQX MQTT + HTTP fallback](architecture/adr/0001-emqx-mqtt-hybrid-protocol.md) | Архитектурное решение о гибридном протоколе связи с контроллерами |
| [ADR-0002: Dual-Core FreeRTOS в ESP32](architecture/adr/0002-esp32-dual-core-architecture.md) | Архитектурное решение об изоляции сетевого стека от UI и I2C |

## Паспорта микросервисов (`services/`)

| Сервис | Язык / Стек | Статус | Документ |
| :--- | :--- | :--- | :--- |
| **ApiGateway** | `.NET 8`, YARP | Работает в Compose (`:5055`) | [api-gateway.md](services/api-gateway.md) |
| **IdentityService** | `.NET 8`, EF Core, Quartz | Работает в Compose | [identity-service.md](services/identity-service.md) |
| **DeviceService** | `.NET 8`, EF Core, MQTTnet, gRPC | Работает в Compose | [device-service.md](services/device-service.md) |
| **ControlService** | `.NET 8`, EF Core, Quartz | Работает в Compose | [control-service.md](services/control-service.md) |
| **TelemetryService** | `.NET 8`, EF Core, Quartz, SignalR | Работает в Compose | [telemetry-service.md](services/telemetry-service.md) |
| **NotificationService** | `.NET 8`, EF Core, Quartz | Работает в Compose | [notification-service.md](services/notification-service.md) |
| **FirmwareService** | `Go`, sqlx, S3/MinIO, gRPC | Работает в Compose (`:5238`) | [firmware-service.md](services/firmware-service.md) |
| **TelegramBotService** | `.NET 8`, Webhook, FSM | Реализован, вне Compose | [telegram-bot-service.md](services/telegram-bot-service.md) |
| **BillingService** | `.NET 8`, DDD, EF Core | В разработке (Domain + Infra) | [billing-service.md](services/billing-service.md) |

---

## Где искать правила разработки и черновики

- **Единый источник правил кодстайла и тестирования для AI и разработчиков:** [`.agents/rules/`](../.agents/rules/) (`domain`, `application`, `infrastructure`, `presentation`).
- **Локальные черновики, диаграммы, ТЗ и заметки (не коммитятся в Git):** `docs/_local/`.

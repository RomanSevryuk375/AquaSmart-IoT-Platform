# ControlService

## Назначение
Бизнес-логика автоматизации: управление экосистемами (аквариумы/террариумы), правилами срабатывания по показаниям датчиков, хронологическими расписаниями и режимами отпуска (`VacationMode`).

## Стек и инфраструктура
- **Стек:** C# (.NET 8), Minimal API, MediatR (CQRS), FluentValidation, EF Core + Npgsql, Quartz.NET, MassTransit (RabbitMQ), Redis, gRPC-клиент (`device-api:50051`).
- **Проект:** `src/Services/ControlService/` (`Domain`, `Application`, `Infrastructure`, `ControlService`, тесты).
- **БД и кэш:** PostgreSQL (`control_db`), Redis (`redis:6379`).

## Порты и маршруты
- **Внутри Compose:** `http://control-api:8080` (через `ApiGateway`: `/api/control/...`, JWT обязателен).
- **Healthcheck:** `GET /health`.

## Основные эндпоинты
- **Экосистемы (`Endpoints/Ecosystems/`):** `Create`, `GetAll`, `GetById`, `Update`, `Delete`.
- **Правила и условия (`Endpoints/AutomationRules/`, `Endpoints/RuleConditions/`):** `CreateRule`, `GetAllRules`, `GetRuleById`, `UpdateRule`, `DeleteRule`, `AddCondition`, `UpdateCondition`, `DeleteCondition`.
- **Расписания (`Endpoints/Schedules/`):** `Create`, `GetAll`, `GetById`, `Update`, `Delete`, `SetIsActiveSchedule`.
- **Режим отпуска (`Endpoints/VacationModes/`):** `Create`, `GetAll`, `GetById`, `Update`, `Delete`, `ToggleVacationMode`.

## Фоновые задачи и события
- **Quartz job:** `ScheduleProcessJob` — периодическая обработка активных расписаний и отправка команд управления реле.
- **MassTransit Consumers:**
  - `TelemetryReceivedEventConsumer` — оценка правил автоматизации по входящей телеметрии;
  - `SensorNoDataEventConsumer` — реакция на простой датчика;
  - синхронизация локальных проекций по событиям `Sensor*` (`Created`, `Updated`, `Renamed`, `Deleted`, `StateChanged`) и `Relay*` (`Created`, `Updated`, `Deleted`, `ModeChanged`, `StateChanged`).

## Зависимости и статус
- **Зависит от:** PostgreSQL (`control_db`), Redis, RabbitMQ, gRPC `DeviceService` (`device-api:50051`).
- **Статус:** работает в `docker-compose.yml`.

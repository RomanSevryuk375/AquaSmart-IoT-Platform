# NotificationService

## Назначение
Управление уведомлениями, пользовательскими напоминаниями и журналом обслуживания экосистем, а также асинхронная доставка алертов и сообщений по **Email (SMTP)** и **Telegram**.

## Стек и инфраструктура
- **Стек:** C# (.NET 8), Minimal API, MediatR (CQRS), FluentValidation, EF Core + Npgsql, Quartz.NET, MassTransit (RabbitMQ), Redis.
- **Проект:** `src/Services/NotificationService/` (`Domain`, `Application`, `Infrastructure`, `NotificationService`, тесты).
- **БД и кэш:** PostgreSQL (`notification_db`), Redis (`redis:6379`).

## Порты и маршруты
- **Внутри Compose:** `http://notification-api:8080` (через `ApiGateway`: `/api/notification/...`, JWT обязателен).
- **Healthcheck:** `GET /health`.

## Основные эндпоинты
- **Уведомления (`Endpoints/Notifications/`):** `GetAllNotificationsEndpoint`, `GetNotificationByIdEndpoint`, `MarkNotificationAsReadEndpoint`.
- **Напоминания (`Endpoints/Reminders/`):** `AddReminderEndpoint`, `GetAllRemindersEndpoint`, `GetReminderByIdEndpoint`, `UpdateReminderEndpoint`, `CompleteReminderEndpoint`, `DeleteReminderEndpoint`.
- **Журнал обслуживания (`Endpoints/MaintenanceLogs/`):** `AddLogEndpoint`, `GetAllLogsEndpoint`, `GetLogByIdEndpoint`.

## Фоновые задачи и события
- **Quartz jobs:**
  - `ReminderCheckerJob` — проверка сроков напоминаний;
  - `UnpublishedNoticeProcessorJob` — обработка и отправка отложенных/недоставленных уведомлений.
- **MassTransit Consumers:**
  - **Алерты:** `ControllerNotOnlineEventConsumer`, `CriticalTelemetryThresholdAlertEventConsumer`, `SensorNoDataAlertEventConsumer`;
  - **Каналы доставки:** `SendEmailCommandConsumer`, `SendTelegramCommandConsumer`;
  - **Синхронизация проекций:** `UserCreated`, `UserUpdated`, `TelegramAccountLinked`, `SubscriptionDowngraded`, `EcosystemCreated`, `EcosystemUpdated`, `EcosystemDeleted`.

## Зависимости и статус
- **Зависит от:** PostgreSQL (`notification_db`), Redis, RabbitMQ, внешний SMTP / Telegram Bot API.
- **Статус:** работает в `docker-compose.yml`.

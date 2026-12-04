# IdentityService

## Назначение
Сервис идентификации и доступа пользователей: регистрация, вход, ротация refresh-токенов, управление профилем/паролем и привязка аккаунтов Telegram.

## Стек и инфраструктура
- **Стек:** C# (.NET 8), Minimal API, MediatR (CQRS), FluentValidation, EF Core + Npgsql, Quartz.NET, MassTransit (RabbitMQ), FusionCache / Redis.
- **Проект:** `src/Services/IdentityService/` (`Domain`, `Application`, `Infrastructure`, `IdentityService`, тесты `Domain/Application/Architecture/Infrastructure/E2E`).
- **БД и кэш:** PostgreSQL (`identity_db`), Redis (`redis:6379`).

## Порты и маршруты
- **Внутри Compose:** `http://identity-api:8080` (через `ApiGateway`: `/api/identity/...`).
- **Healthcheck:** `GET /health`.

## Основные эндпоинты
- **Auth (`Endpoints/Auth/`):**
  - `RegisterEndpoint` — регистрация пользователя (`UserCreatedEvent`),
  - `LoginEndpoint` — выдача JWT access token и refresh token,
  - `RefreshEndpoint` — ротация refresh token,
  - `LogoutEndpoint` — отзыв refresh token,
  - `GenerateTelegramLinkTokenEndpoint`, `VerifyTelegramEndpoint`, `TelegramLoginEndpoint` — привязка и вход через Telegram.
- **Profile (`Endpoints/Profile/`):**
  - `GetMyProfileEndpoint`, `UpdateMyProfileEndpoint`, `ChangePasswordEndpoint`.

## Фоновые задачи и события
- **Quartz jobs:**
  - `IncorrectTokenCheckerJob` — проверка/очистка просроченных или некорректных токенов;
  - `SubscriptionExpiredCheckerJob` — отслеживание истекших подписок.
- **RabbitMQ / Outbox:** публикует пользовательские и Telegram integration-события (`UserCreated`, `UserUpdated`, `TelegramAccountLinked` и др.), которые потребляет `NotificationService`.

## Зависимости и статус
- **Зависит от:** PostgreSQL (`identity_db`), Redis, RabbitMQ.
- **Статус:** работает в `docker-compose.yml`.

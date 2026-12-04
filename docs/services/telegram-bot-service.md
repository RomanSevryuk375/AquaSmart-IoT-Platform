# TelegramBotService

## Назначение
Интерактивный Telegram-бот для пользователей AquaSmart: прием webhook-апдейтов от Telegram Bot API, работа со сценариями диалога (FSM) для добавления напоминаний и записей обслуживания, быстрые действия с уведомлениями через inline-кнопки.

## Стек и инфраструктура
- **Стек:** C# (.NET 8), Minimal API, FSM (`TelegramBot.Domain/Fsm`), обработчики команд/коллбэков/FSM, HTTP-клиенты к микросервисам AquaAPI.
- **Проект:** `src/Services/TelegramBotService/` (`TelegramBot.Domain`, `TelegramBotService,Application`, `TelegramBotService.Infrastructure`, `TelegramBotService`, тесты `TelegramBot.Application.UnitTests`).

## Порты и маршруты
- **Основной вход:** `POST /webhook` (`TelegramWebhookEndpoint`) — приём входящих обновлений от Telegram с проверкой заголовка `X-Telegram-Bot-Api-Secret-Token`.

## Реализованные обработчики (`TelegramBotService,Application/Handlers/`)
- **Команды (`Commands/`):** `StartCommandHandler`, `ShowRemindersHandler`.
- **Callback-кнопки (`Callbacks/`):** `MarkNotificationReadCallbackHandler`, `CompleteReminderCallbackHandler`, `CancelFlowCallbackHandler`.
- **FSM-диалоги (`Fsm/`):** `AddReminderFsmHandler`, `AddLogFsmHandler`.

## Зависимости и статус
- **Зависит от:** `ApiGateway` / внутренних HTTP-клиентов (`NotificationService`, `IdentityService`), Telegram Bot API (`TelegramBotOptions`).
- **Статус:** кодовая база реализована и покрыта unit-тестами, но контейнер **пока не добавлен в корневой `docker-compose.yml`**.

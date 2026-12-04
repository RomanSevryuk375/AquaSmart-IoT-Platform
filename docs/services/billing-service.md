# BillingService

## Назначение
Планируемый микросервис биллинга и управления подписками пользователей: тарифные планы, жизненный цикл подписок, счета (`Invoice`), методы оплаты и транзакции.

## Стек и инфраструктура
- **Стек:** C# (.NET 8), DDD (`BuildingBlocks.Domain`), EF Core + Npgsql + PostgreSQL (`billing_db`), Transactional Outbox / Idempotent Consumer.
- **Проект:** `src/Services/BillingService/` (`Billing.Domain`, `Billing.Application`, `Billing.Infrastructure`, `BillingService`, `Billing.TestShared`, тесты `Domain.UnitTests`, `Application.UnitTests`, `ArchitectureTests`, `Infrastructure.IntegrationTests`, `API.E2ETests`).

## Текущая степень готовности
Сервис находится **в активной разработке** (ещё не подключён в `docker-compose.yml` и `ApiGateway`):

- **Готово:**
  - **Domain (`Billing.Domain`):** сущности `BillingCustomer`, `Plan`, `Subscription`, `Invoice`, `InvoiceItem`, `Payment`, `PaymentMethod`, перечисления, Value Objects и доменные события;
  - **Infrastructure (`Billing.Infrastructure`):** конфигурации EF Core, конвертеры, миграции, `IdempotentConsumerEvent`;
  - **Тесты:** `Billing.Domain.UnitTests`, `Billing.ArchitectureTests`, `Billing.Infrastructure.IntegrationTests`.
- **В процессе:**
  - CQRS-хендлеры в `Billing.Application` и HTTP-эндпоинты в `BillingService`;
  - интеграция маршрутов в `ApiGateway` и контейнера в `docker-compose.yml`.

# ApiGateway

## Назначение
Единая точка входа в кластер микросервисов AquaAPI. Выполняет обратное проксирование (YARP), централизованную валидацию JWT Bearer, проксирование SignalR и агрегацию Swagger-документации сервисов.

## Стек и инфраструктура
- **Стек:** C# (.NET 8), ASP.NET Core, **YARP** (Yet Another Reverse Proxy), Serilog (`Console` + `Elasticsearch`).
- **Проект:** [src/Gateway/ApiGateway](../../src/Gateway/ApiGateway) (тесты: `src/Gateway/ApiGateway.Tests`).
- **Конфигурация маршрутов:** [appsettings.json](../../src/Gateway/ApiGateway/appsettings.json).

## Порты и маршруты
- **Порт в Compose:** `5055:8080` (`http://localhost:5055`).
- **Кластеры:** `identity-cluster`, `device-cluster`, `control-cluster`, `telemetry-cluster`, `notification-cluster`, `firmware-cluster` (активный healthcheck `/health` каждые 10 с).

### Политики маршрутизации (`Routes`)
- **Device-facing маршруты (`Order: 1`, `AuthorizationPolicy: Anonymous` — без JWT, проверка `X-Device-Token` идёт внутри целевого сервиса):**
  - `GET /api/device/v1/controllers/me/config` → `device-cluster`
  - `POST /api/device/v1/controllers/{id}/ping` → `device-cluster`
  - `GET /api/device/v1/commands/pending/{**remainder}` → `device-cluster`
  - `POST /api/device/v1/commands/{id}/complete` → `device-cluster`
  - `POST /api/device/v1/commands/{id}/fail` → `device-cluster`
  - `POST /api/telemetry/v1/data` → `telemetry-cluster`
  - `/api/firmware/v1/ota/{**remainder}` → `firmware-cluster`
- **Пользовательские маршруты (`Order: 10`, `AuthorizationPolicy: Default` — требуется JWT):**
  - `/api/telemetry/{**remainder}`
  - `/api/device/{**remainder}`
  - `/api/control/{**remainder}`
  - `/api/notification/{**remainder}`
  - `/api/firmware/{**remainder}`
- **Auth и Real-Time:**
  - `/api/identity/{**remainder}` → `identity-cluster` (auth-поток без route-policy; профиль/пароль защищены на уровне эндпоинтов)
  - `/hubs/{**remainder}` → `telemetry-cluster` (SignalR, cookie `SessionAffinity`)
- **Swagger прокси:** `/swagger-docs/{identity|device|control|telemetry|notification|firmware}/swagger/{**remainder}`.

## Зависимости и статус
- **Зависит от:** всех backend-контейнеров в `aqua-network` и `elasticsearch:9200` для логов.
- **Статус:** работает в `docker-compose.yml`.

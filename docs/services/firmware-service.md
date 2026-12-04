# FirmwareService

## Назначение
Сервис управления версиями прошивок ESP32 и **OTA-распространением (Over-The-Air)**: хранение аппаратных профилей, релизов прошивок в S3/MinIO, управление rollout-кампаниями и потоковая раздача бинарников контроллерам.

## Стек и инфраструктура
- **Стек:** **Go** (`net/http` `ServeMux`), `sqlx` + `pgx/v5`, `aws-sdk-go-v2` (`s3` path-style), gRPC-клиент (`DeviceIntegrationGrpc`), `swaggo/http-swagger`, миграции `migrate/migrate`.
- **Проект:** [src/Services/FirmwareService](../../src/Services/FirmwareService) (`cmd/api/main.go`, `internal/domain`, `internal/application`, `internal/infrastructure`, `internal/presentation`, `migrations/`).
- **Хранилища:** PostgreSQL (`firmware_db`), MinIO S3 (`aquasmart-firmware-bucket`).

## Порты и маршруты
- **Порт в Compose:** `5238:8080` (`http://localhost:5238`), также доступен через `ApiGateway` (`/api/firmware/...`).
- **Healthcheck / Swagger:** `GET /health`, `GET /swagger/`.

## Основные эндпоинты
- **Device OTA API (защищено `DeviceAuthMiddleware` через `X-Device-Token` + gRPC `ValidateTokenByControllerId`):**
  - `GET /api/firmware/v1/ota/check` — проверка доступности новой версии и получение метаданных (`has_update`, `campaign_id`, `version`, `download_url`, `file_hash`);
  - `GET /api/firmware/v1/ota/download/{campaignId}` — потоковое скачивание `.bin` прошивки (проксирование из MinIO);
  - `POST /api/firmware/v1/ota/status` — приём отчётов статуса цели OTA (`1=Downloading`, `2=Flashing`, `3=Success`, `4=Failed`).
- **Admin API:**
  - **Hardware Profiles:** `POST /api/firmware/v1/hardware-profiles`, `PUT /api/firmware/v1/hardware-profiles/{id}/name`, `POST /api/firmware/v1/hardware-profiles/{id}/deprecate`;
  - **Firmware Releases:** `POST /api/firmware/v1/firmwares` (загрузка в S3), `POST /api/firmware/v1/firmwares/{id}/publish`, `POST /api/firmware/v1/firmwares/{id}/revoke`;
  - **Rollout Campaigns:** `POST /api/firmware/v1/campaigns`, `POST /api/firmware/v1/campaigns/{id}/targets`, `POST /api/firmware/v1/campaigns/{id}/start`, `POST /api/firmware/v1/campaigns/{id}/pause`, `POST /api/firmware/v1/campaigns/{id}/cancel`, `DELETE /api/firmware/v1/campaigns/{id}`.

## Зависимости и статус
- **Зависит от:** PostgreSQL (`firmware_db` + контейнер `firmware-migrations`), MinIO, gRPC `DeviceService` (`device-api:50051`).
- **Статус:** работает в `docker-compose.yml`.

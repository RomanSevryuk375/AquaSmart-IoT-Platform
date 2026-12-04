**Русский** | [English](README.en.md)

# AquaSmart (AquaAPI)

Распределённая IoT-платформа для мониторинга и автоматизации аквариумов, террариумов и гроубоксов на базе микросервисной архитектуры (`.NET 8`, `Go`, `EMQX`, `RabbitMQ`, `PostgreSQL`, `Redis`, `MinIO`) и прошивки для `ESP32` (`C++` / `FreeRTOS` / `PlatformIO`).

## Навигация по документации

| Раздел | Описание |
| :--- | :--- |
| [Оглавление документации](docs/README.md) | Общая карта разделов репозитория |
| [Архитектура системы](docs/architecture/overview.md) | Топология сервисов, инфраструктура, порты и паттерны |
| [Протокол MQTT + HTTP fallback + OTA](docs/architecture/mqtt-and-http-protocol.md) | Топики EMQX, авторизация устройств, резервные маршруты и OTA |
| [Аппаратная часть и прошивка ESP32](docs/architecture/hardware-and-firmware.md) | Dual-Core FreeRTOS, `AquaCore`, `PinMap.h`, датчики, реле и меню |
| [Паспорта микросервисов](docs/services/) | Отдельная карточка по каждому из 9 сервисов |

---

# Локальный запуск стенда (Wokwi и физический ESP32)

> Пошаговая инструкция по локальному развёртыванию бэкенда **AquaAPI** (`Docker Compose` + `EMQX`) и подключению контроллера **AquaSmart ESP32** в симуляторе **Wokwi for VS Code** либо на реальной плате **ESP32**.

---

## 1. Требования

- **Docker Desktop** (включённый Docker Compose v2).
- **VS Code** с расширениями:
  - **PlatformIO IDE** (`platformio.platformio-ide`) — сборка и прошивка ESP32;
  - **Wokwi Simulator** (`wokwi.wokwi-vscode`) — для запуска виртуального стенда.
- **PowerShell** (Windows) для запуска скрипта автоматического сидинга [scripts/seed-local-dev.ps1](scripts/seed-local-dev.ps1).
- Для физической платы ESP32: кабель USB-данных и установленный драйвер USB-UART (`CP210x` / `CH340`), а также общая Wi-Fi сеть `2.4 ГГц` с ПК.

---

## 2. Подготовка и запуск бэкенда (Docker Compose)

1. Клонируйте репозиторий и перейдите в корень проекта:
   ```powershell
   git clone https://github.com/RomanSevryuk375/AquaAPI.git
   cd AquaAPI
   ```

2. Создайте файл `.env` из шаблона (если его ещё нет) и заполните секреты (`JWT_SECRET_KEY` и `DeviceSettings__TokenHmacSecret` — минимум 32 символа):
   ```powershell
   Copy-Item .env.example .env
   ```

3. Запустите весь стек микросервисов и инфраструктуры:
   ```powershell
   docker compose up -d
   ```
   При первом запуске (или после изменений в сервисах) используйте `docker compose up --build -d`.

4. Убедитесь, что ключевые контейнеры поднялись и здоровы:
   ```powershell
   docker compose ps
   ```
   Основные локальные точки входа:
   - **API Gateway (HTTP):** `http://localhost:5055`
   - **EMQX MQTT Broker:** `localhost:1883` (веб-панель: `http://localhost:18083`)
   - **Firmware Service (прямой порт в dev):** `http://localhost:5238`
   - **RabbitMQ Management:** `http://localhost:15672`
   - **MinIO Console:** `http://localhost:9001`

> **Если PowerShell блокирует запуск `.ps1` скриптов**, разрешите локальные скрипты один раз:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```
> Либо запускайте скрипты через `powershell -ExecutionPolicy Bypass -File .\scripts\seed-local-dev.ps1 ...`.

---

## 3. Вариант А: Запуск стенда в Wokwi (VS Code)

В Wokwi для VS Code используется встроенный Private IoT Gateway — доступ из виртуального ESP32 к локальному `docker compose` на вашем ПК идёт через специальный хост **`host.wokwi.internal`**.

### Шаг 1. Засидить БД и сгенерировать конфиг прошивки

Выполните из корня репозитория:

```powershell
.\scripts\seed-local-dev.ps1 -LanHost "host.wokwi.internal" -BuildFirmware
```

Скрипт идемпотентен (безопасно запускать повторно) и автоматически:
- создаст/авторизует демо-пользователя `dev@aquasmart.local` / `DevPassword123!`;
- зарегистрирует контроллер с MAC-адресом Wokwi (`24:0A:C4:00:01:10`), экосистему `Main Aquarium`, 6 датчиков (`Water Temp`, `Surface Temp`, `Air Temp`, `Air Humidity`, `Soil Moisture`, `Water Level`), 4 реле (`CH1 Filter`, `CH2 Heater`, `CH3 Light`, `CH4 Pump`), правила автоматизации и профиль в `FirmwareService`;
- создаст локальный (gitignored) файл `firmware/AquaSmart_ESP32/src/LocalDevSecrets.h` с адресами `http://host.wokwi.internal:5055` и `host.wokwi.internal:1883`, `ControllerId` и `DeviceToken`;
- соберёт прошивку `.pio/build/esp32dev/firmware.bin`.

### Шаг 2. Запустить симуляцию Wokwi

1. Откройте в VS Code папку [firmware/AquaSmart_ESP32](firmware/AquaSmart_ESP32) (или файл [diagram.json](firmware/AquaSmart_ESP32/diagram.json) в корневом окне VS Code).
2. Нажмите `F1` → **Wokwi: Start Simulator** (или кнопку ▶ на вкладке `diagram.json`).

### Шаг 3. Проверка работы стенда

- **Serial Monitor** должен показать последовательность:
  - `[BOOT] AquaSmart firmware v1.0.0`
  - `[SENS] Init: aht=1 ds18=2 soil=1`
  - `[WiFi] Connected`
  - `[CFG] Synced config v... (sensors=6 relays=4)`
  - `[MQTT] Connected` → публикация `relays/state` и телеметрии.
- **Экран LCD1602:** `MQTT OK <время>` и показания датчиков (`Tw:25.4C RH:55%`).
- **Управление с панели стенда:**
  - Клик по центру энкодера `KY-040` (**SELECT**) — вход в меню (`1. Sensors`, `2. Relays`, `3. Network`, `4. Queue & Time`, `5. Errors`, `6. System`).
  - Поворот `KY-040` — навигация по пунктам и каналам (`1 щелчок = 1 пункт`).
  - В разделе `2. Relays`: короткий **SELECT** переключает `ON/OFF` (переводя канал в `[MAN]`), длинное удержание **SELECT** (`≥ 1.2 с`) переключает режим `[MAN]/[AUTO]`.
  - Синяя кнопка **BACK** (`GPIO 39`) — возврат на уровень вверх.
  - Кликом по виртуальным датчикам (`ds_water`, `ds_surface`, `aht1`, `soil1`, `sw_level`) можно менять температуру, влажность и уровень воды в реальном времени.

---

## 4. Вариант Б: Запуск стенда на физическом ESP32 (локальный LAN)

Физическая плата ESP32 подключается к вашему ПК напрямую по его локальному IP-адресу в Wi-Fi сети (`192.168.x.x`).

### Шаг 1. Проверить сеть и открыть порты в Windows Firewall

1. Убедитесь, что ПК и ESP32 находятся в одной локальной сети (ESP32 поддерживает только **Wi-Fi 2.4 ГГц**).
2. Разрешите входящие TCP-подключения на порты `5055` (API Gateway) и `1883` (EMQX) в **PowerShell от имени администратора**:
   ```powershell
   New-NetFirewallRule -DisplayName "AquaAPI Gateway 5055" -Direction Inbound -Protocol TCP -LocalPort 5055 -Action Allow -Profile Private
   New-NetFirewallRule -DisplayName "AquaAPI EMQX 1883" -Direction Inbound -Protocol TCP -LocalPort 1883 -Action Allow -Profile Private
   ```
3. Проверьте локальный IPv4-адрес Wi-Fi/Ethernet адаптера ПК (не VPN):
   ```powershell
   Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -like '192.168.*' } | Format-Table InterfaceAlias, IPAddress
   ```

### Шаг 2. Узнать MAC-адрес платы ESP32

Подключите ESP32 по USB и откройте Serial Monitor (`115200` бод) либо прочитайте MAC через `esptool`:

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" device monitor -d firmware\AquaSmart_ESP32 -b 115200
```

В первой строке `[MQTT] Configured ... clientId=aqua-esp32-XXXXXXXXXXXX` (или через `esptool.py read_mac`) будет MAC-адрес вида `30:AE:A4:07:0B:44`.

### Шаг 3. Собрать и прошить ESP32 под ваш Wi-Fi и LAN IP

Выполните сидинг с реальным MAC платы и параметрами вашей Wi-Fi сети (скрипт автоматически подставит ваш `192.168.x.x`, либо укажите его явно через `-LanHost`):

```powershell
.\scripts\seed-local-dev.ps1 `
  -MacAddress "30:AE:A4:07:0B:44" `
  -WifiSsid "ИМЯ_ВАШЕЙ_WIFI_2.4GHZ" `
  -WifiPass "ПАРОЛЬ_WIFI" `
  -LanHost "192.168.100.52" `
  -BuildFirmware
```

Залейте прошивку в плату и откройте монитор порта:

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -d firmware\AquaSmart_ESP32 -t upload
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" device monitor -d firmware\AquaSmart_ESP32 -b 115200
```

*(Либо используйте кнопки **PlatformIO: Upload** и **PlatformIO: Monitor** в VS Code.)*

### Аппаратные требования при сборке на реальной плате

Полная распиновка указана в [firmware/AquaSmart_ESP32/src/PinMap.h](firmware/AquaSmart_ESP32/src/PinMap.h):
- **I2C (`GPIO 21` SDA, `GPIO 22` SCL):** подтяжки `4.7 кОм` к `3.3V` (LCD1602 `0x27`, DS1307 `0x68`, AHT20 `0x38`, Soil I2C `0x36`).
- **OneWire (`GPIO 4`):** подтяжка `4.7 кОм` к `3.3V` (датчики DS18B20).
- **Входы только на чтение (`GPIO 34, 35, 36, 39`):** на ESP32 у них **нет** внутренних pull-up резисторов — для `DT (35)`, `SW (36)` и `BACK (39)` обязательны внешние подтяжки `10 кОм` к `3.3V`.
- **Реле `CH1..CH8` (`GPIO 16, 17, 18, 19, 25, 26, 27, 32`):** логика Active-LOW, при старте прошивки все каналы переводятся в безопасное состояние `safeState` до старта Wi-Fi/MQTT.

> **Сброс сохранённых настроек NVS на физической плате:** если ранее в NVS платы уже были записаны старые Wi-Fi/URL/токен, выполните сброс через меню `6. System → Factory Reset` (удержание кнопки **BACK** 5 секунд) либо очистите флеш командой `pio run -d firmware\AquaSmart_ESP32 -t erase` перед прошивкой.

---

## 5. Проверка и автоматические тесты

- **Unit-тесты ядра прошивки (`AquaCore`, 27 тестов, без локального `g++` — через Docker):**
  ```powershell
  .\scripts\test-esp32-native.ps1
  ```
- **Сквозная проверка MQTT / HTTP / OTA (`E2E-1..E2E-9`) против запущенного `docker compose`:**
  ```powershell
  python scripts/e2e_mqtt_acceptance.py
  ```
- **Учётные данные демо-пользователя после сидинга:** `dev@aquasmart.local` / `DevPassword123!` (состояние и `deviceToken` сохраняются в gitignored файле `scripts/.dev-seed.json`).

---

## 6. Частые проблемы

| Симптом | Причина и решение |
| :--- | :--- |
| В Wokwi `errno: 104 "Connection reset by peer"` при обращении к `192.168.x.x` | Облачная сеть Wokwi блокирует приватные LAN IP. Запускайте сидинг с `-LanHost "host.wokwi.internal"` и пересоберите прошивку. |
| `E005` / `E011` и нет ответа от `:5055` или `:1883` | Проверьте `docker compose ps` — контейнеры `api-gateway` и `aqua-emqx` должны быть `Up / Healthy`. Для физической ESP32 также проверьте правила Windows Firewall на портах `5055` и `1883` и отключите конфликтный VPN, если нужно. |
| После пересоздания БД старый токен возвращает `401` | Запустите `.\scripts\seed-local-dev.ps1 -RecreateController -LanHost "<хост>" -BuildFirmware` — скрипт перевыпустит контроллер/токен и сбросит кэш Redis. |
| На физической ESP32 прошивка продолжает стучаться по старому IP/Wi-Fi | В NVS сохранены прежние параметры. Выполните `Factory Reset` на плате или `pio run -d firmware\AquaSmart_ESP32 -t erase`, затем прошейте заново. |

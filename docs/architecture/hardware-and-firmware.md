# Аппаратная часть и прошивка ESP32 (`AquaSmart_ESP32`)

Прошивка располагается в [firmware/AquaSmart_ESP32](../../firmware/AquaSmart_ESP32) и собирается через **PlatformIO** (`esp32dev`, `Arduino Core for ESP32`).

---

## 1. Структура кода

- [lib/AquaCore/](../../firmware/AquaSmart_ESP32/lib/AquaCore) — чистое ядро логики на C++17 без зависимостей от железа ESP32:
  - `ProtocolCodecs` — сериализация/парсинг MQTT и HTTP JSON-контрактов, нормализация MAC;
  - `TelemetryQueue` — кольцевая очередь до **200** записей фиксированной структуры `TelemetryRecord` (без динамического `Arduino String`), с приоритетным вытеснением некритичных записей при переполнении;
  - `RelayManager` — логика 8 каналов (`[MAN]`/`[AUTO]`, `safeState`, Active-LOW, дедупликация команд сервера);
  - `UiController` и `LcdViewFormatter` — двухуровневая навигация меню и рендер 16×2 строк;
  - `OtaStateMachine` — конечный автомат OTA и post-boot подтверждения;
  - покрыта **27 Unity-тестами** (запуск через `.\scripts\test-esp32-native.ps1`).
- [src/](../../firmware/AquaSmart_ESP32/src) — аппаратные адаптеры для ESP32 (`main.cpp`, `WiFiManagerEx`, `ApiClient`, `MqttClientEx`, `OtaManager`, `ConfigStore`, `SensorManager`, `DisplayManager`, `InputManager`, `RtcClock`, `LedIndicator`).
- [chips/](../../firmware/AquaSmart_ESP32/chips) — кастомные WASM-чипы для стенда Wokwi (`aht20.chip.wasm`, `soil-i2c.chip.wasm`).

---

## 2. Двухъядерная архитектура FreeRTOS (`Core 0` / `Core 1`)

Чтобы таймауты Wi-Fi / HTTP / MQTT / OTA никогда не блокировали опрос датчиков, кнопки, энкодер и реле:

| Ядро | Контекст | Ответственность | Ключевые механизмы |
| :--- | :--- | :--- | :--- |
| **Core 0** | Задача `aqua-net` (`12288` байт стек) | `WiFiManagerEx`, `ApiClient`, `MqttClientEx`, `OtaManager` | Крупные буферы (`netTelemetryBatch`, `netFetchedConfig`, `netPendingCommands`) вынесены в статическую память; HTTP fallback backoff `3с → 30с`; потокобезопасные коллбэки OTA |
| **Core 1** | Arduino `loop()` (`delay(2)`) | `InputManager`, `UiController`, `DisplayManager`, `RelayManager`, `RtcClock`, `SensorManager`, `LedIndicator` | Владеет I2C (`Wire`) и GPIO; отклик UI и ручного переключения реле **< 5 мс**; запись на LCD1602 выполняется вне `stateMutex` (`renderLines()`) |

Межъядерный обмен данными синхронизируется через `stateMutex` (`StateLock`), при этом мьютекс никогда не удерживается на время блокирующих сетевых операций или I2C-транзакций.

---

## 3. Конечный автомат (`SystemState`)

```mermaid
stateDiagram-v2
    [*] --> BOOT
    BOOT --> LOAD_CONFIG
    LOAD_CONFIG --> INIT_HARDWARE : safeState на 8 реле
    INIT_HARDWARE --> SAFE_MODE : нет токена / невалидный NVS
    INIT_HARDWARE --> CONNECT_WIFI : конфиг валиден
    CONNECT_WIFI --> SYNC_TIME : Wi-Fi подключён
    SYNC_TIME --> CONNECT_MQTT
    CONNECT_MQTT --> ONLINE : MQTT подключён
    CONNECT_MQTT --> DEGRADED_OFFLINE : нет MQTT / Wi-Fi
    ONLINE --> DEGRADED_OFFLINE : потеря связи
    DEGRADED_OFFLINE --> ONLINE : связь восстановлена
    ONLINE --> OTA_UPDATING : старт OTA
    DEGRADED_OFFLINE --> OTA_UPDATING : старт OTA по HTTP
    OTA_UPDATING --> [*] : Reboot / Rollback
    ONLINE --> FACTORY_RESET : Hold BACK 5s
    DEGRADED_OFFLINE --> FACTORY_RESET : Hold BACK 5s
    SAFE_MODE --> FACTORY_RESET : Hold BACK 5s
    FACTORY_RESET --> [*] : Очистка NVS и Reboot
```

---

## 4. Аппаратная распиновка (`PinMap.h`) и датчики

Источник истины по пинам — [PinMap.h](../../firmware/AquaSmart_ESP32/src/PinMap.h) и схема стенда [diagram.json](../../firmware/AquaSmart_ESP32/diagram.json):

| Назначение | GPIO | Особенности |
| :--- | :---: | :--- |
| **I2C SDA / SCL** | `21` / `22` | LCD1602 (`0x27`), DS1307 RTC (`0x68`), AHT20 (`0x38`), Soil I2C (`0x36`), подтяжка `4.7 кОм` к `3.3V` |
| **OneWire (DS18B20)** | `4` | До 2 датчиков температуры (`Water`, `Surface`); `resolveDsAddress` проверяет 8-байтный ROM на шине, 7-байтный serial (в прямом и обратном порядке) и фоллбэк по индексу шины |
| **Датчик уровня воды** | `34` | Только вход (GPI), дискретный уровень + программный debounce |
| **Реле CH1..CH8** | `16, 17, 18, 19, 25, 26, 27, 32` | Выходы **Active-LOW**; CH1..CH4 в сиде — `Filter`, `Heater`, `Light`, `Pump` |
| **Энкодер CLK / DT / SW** | `33` / `35` / `36` | `35` и `36` — input-only без внутренних pull-up (обязательна внешняя подтяжка `10 кОм`) |
| **Кнопка BACK** | `39` | Input-only без внутреннего pull-up (внешняя подтяжка `10 кОм`) |
| **Статусные LED** | `13, 14, 23, 12, 2` | `Online (13)`, `WiFi (14)`, `Degraded (23)`, `Error (12)`, `Activity (2)` |

### Обработка ввода и LCD-меню
- Вращение `KY-040` читается через **IRAM-безопасное прерывание** `onEncoderEdgeIsr()` напрямую по регистрам `GPIO_IN_REG` / `GPIO_IN1_REG` с квадратурной таблицей в `DRAM_ATTR` (1 щелчок = 1 пункт меню, безопасно при записи во flash/NVS).
- Двухуровневый UI: `Dashboard` ↔ `Root Menu` (`1. Sensors`, `2. Relays`, `3. Network`, `4. Queue & Time`, `5. Errors`, `6. System`) ↔ `Submenu`.
- Нажатие **BACK** всегда поднимает строго на 1 уровень вверх; `Factory Reset` срабатывает только при удержании **BACK** `≥ 5 с` на экране `System -> Factory Reset`.
- Конфигурация хранится в `NVS` (`ConfigStore`) с кэшем `BackendRuntimeConfig` для автономного старта без сети и флагами OTA для post-boot подтверждения / отката. Локальные dev-параметры подхватываются из gitignored `LocalDevSecrets.h`.

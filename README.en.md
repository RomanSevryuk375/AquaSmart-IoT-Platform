[Русский](README.md) | **English**

# AquaSmart (AquaAPI)

A distributed IoT platform for monitoring and automating aquariums, terrariums, and growboxes built on a microservices architecture (`.NET 8`, `Go`, `EMQX`, `RabbitMQ`, `PostgreSQL`, `Redis`, `MinIO`) paired with `ESP32` firmware (`C++` / `FreeRTOS` / `PlatformIO`).

## Documentation Navigation

| Section | Description |
| :--- | :--- |
| [Documentation Index](docs/README.md) | Repository documentation map |
| [System Architecture](docs/architecture/overview.md) | Service topology, infrastructure, ports, and patterns |
| [MQTT + HTTP Fallback + OTA Protocol](docs/architecture/mqtt-and-http-protocol.md) | EMQX topics, device auth, HTTP fallback routes, and OTA |
| [Hardware & ESP32 Firmware](docs/architecture/hardware-and-firmware.md) | Dual-Core FreeRTOS, `AquaCore`, `PinMap.h`, sensors, relays, and UI |
| [Microservice Passports](docs/services/) | Individual card for each of the 9 services |

---

# Local Bench Setup (Wokwi & Physical ESP32)

> Step-by-step guide for running the **AquaAPI** backend locally (`Docker Compose` + `EMQX`) and connecting an **AquaSmart ESP32** controller either in the **Wokwi for VS Code** simulator or on a real **ESP32** board.

---

## 1. Prerequisites

- **Docker Desktop** (with Docker Compose v2 enabled).
- **VS Code** with extensions:
  - **PlatformIO IDE** (`platformio.platformio-ide`) — building and flashing ESP32;
  - **Wokwi Simulator** (`wokwi.wokwi-vscode`) — running the virtual hardware bench.
- **PowerShell** (Windows) to run the automated local seeder [scripts/seed-local-dev.ps1](scripts/seed-local-dev.ps1).
- For a physical ESP32 board: USB data cable, USB-UART driver (`CP210x` / `CH340`), and a `2.4 GHz` Wi-Fi network shared with your PC.

---

## 2. Prepare & Start the Backend (Docker Compose)

1. Clone the repository and open the root directory:
   ```powershell
   git clone https://github.com/RomanSevryuk375/AquaAPI.git
   cd AquaAPI
   ```

2. Create `.env` from the template (if not created yet) and fill in the secrets (`JWT_SECRET_KEY` and `DeviceSettings__TokenHmacSecret` must be at least 32 characters):
   ```powershell
   Copy-Item .env.example .env
   ```

3. Start all microservices and infrastructure containers:
   ```powershell
   docker compose up -d
   ```
   On the first run (or after modifying service code), use `docker compose up --build -d`.

4. Verify that all core containers are up and healthy:
   ```powershell
   docker compose ps
   ```
   Main local endpoints:
   - **API Gateway (HTTP):** `http://localhost:5055`
   - **EMQX MQTT Broker:** `localhost:1883` (Dashboard: `http://localhost:18083`)
   - **Firmware Service (direct dev port):** `http://localhost:5238`
   - **RabbitMQ Management:** `http://localhost:15672`
   - **MinIO Console:** `http://localhost:9001`

> **If PowerShell blocks `.ps1` execution**, allow local scripts once:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```
> Or invoke scripts with `powershell -ExecutionPolicy Bypass -File .\scripts\seed-local-dev.ps1 ...`.

---

## 3. Option A: Running the Bench in Wokwi (VS Code)

Wokwi for VS Code includes the built-in Private IoT Gateway — traffic from the simulated ESP32 reaches your local `docker compose` stack via the special hostname **`host.wokwi.internal`**.

### Step 1. Seed the Database & Generate Firmware Config

Run from the repository root:

```powershell
.\scripts\seed-local-dev.ps1 -LanHost "host.wokwi.internal" -BuildFirmware
```

The script is idempotent (safe to re-run) and automatically:
- registers or logs in the demo user `dev@aquasmart.local` / `DevPassword123!`;
- registers a controller with Wokwi's default MAC (`24:0A:C4:00:01:10`), the `Main Aquarium` ecosystem, 6 sensors (`Water Temp`, `Surface Temp`, `Air Temp`, `Air Humidity`, `Soil Moisture`, `Water Level`), 4 relays (`CH1 Filter`, `CH2 Heater`, `CH3 Light`, `CH4 Pump`), automation rules, and a `FirmwareService` hardware profile;
- creates the local (gitignored) file `firmware/AquaSmart_ESP32/src/LocalDevSecrets.h` pointing to `http://host.wokwi.internal:5055` and `host.wokwi.internal:1883` with `ControllerId` and `DeviceToken`;
- compiles `.pio/build/esp32dev/firmware.bin`.

### Step 2. Start the Wokwi Simulation

1. Open [firmware/AquaSmart_ESP32](firmware/AquaSmart_ESP32) in VS Code (or open [diagram.json](firmware/AquaSmart_ESP32/diagram.json) from the root workspace).
2. Press `F1` → **Wokwi: Start Simulator** (or click ▶ on the `diagram.json` tab).

### Step 3. Verify Bench Behavior

- **Serial Monitor** should output:
  - `[BOOT] AquaSmart firmware v1.0.0`
  - `[SENS] Init: aht=1 ds18=2 soil=1`
  - `[WiFi] Connected`
  - `[CFG] Synced config v... (sensors=6 relays=4)`
  - `[MQTT] Connected` → followed by `relays/state` and telemetry publishes.
- **LCD1602 display:** `MQTT OK <time>` and live readings (`Tw:25.4C RH:55%`).
- **On-device controls:**
  - Click the `KY-040` encoder knob (**SELECT**) to enter the menu (`1. Sensors`, `2. Relays`, `3. Network`, `4. Queue & Time`, `5. Errors`, `6. System`).
  - Rotate `KY-040` to step through items and channels (`1 detent = 1 item`).
  - Inside `2. Relays`: short **SELECT** toggles `ON/OFF` (switching to `[MAN]`), long press **SELECT** (`≥ 1.2 s`) toggles `[MAN]/[AUTO]`.
  - Blue **BACK** button (`GPIO 39`) moves one menu level up.
  - Click virtual sensors (`ds_water`, `ds_surface`, `aht1`, `soil1`, `sw_level`) to adjust temperature, humidity, moisture, and water level in real time.

---

## 4. Option B: Running on a Physical ESP32 (Local LAN)

A physical ESP32 board connects directly to your PC over its Wi-Fi LAN IP (`192.168.x.x`).

### Step 1. Check Network & Open Windows Firewall Ports

1. Ensure your PC and ESP32 are on the same local network (ESP32 supports **2.4 GHz Wi-Fi** only).
2. Allow inbound TCP traffic on ports `5055` (API Gateway) and `1883` (EMQX) in an **Administrator PowerShell**:
   ```powershell
   New-NetFirewallRule -DisplayName "AquaAPI Gateway 5055" -Direction Inbound -Protocol TCP -LocalPort 5055 -Action Allow -Profile Private
   New-NetFirewallRule -DisplayName "AquaAPI EMQX 1883" -Direction Inbound -Protocol TCP -LocalPort 1883 -Action Allow -Profile Private
   ```
3. Find your PC's Wi-Fi/Ethernet IPv4 address (not a VPN adapter):
   ```powershell
   Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -like '192.168.*' } | Format-Table InterfaceAlias, IPAddress
   ```

### Step 2. Read the ESP32 Board MAC Address

Connect the ESP32 via USB and open the Serial Monitor (`115200` baud) or read the MAC with `esptool`:

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" device monitor -d firmware\AquaSmart_ESP32 -b 115200
```

Look for `[MQTT] Configured ... clientId=aqua-esp32-XXXXXXXXXXXX` (or run `esptool.py read_mac`) to get the MAC address (e.g. `30:AE:A4:07:0B:44`).

### Step 3. Build & Flash ESP32 for Your Wi-Fi & LAN IP

Run the seeder with your board's MAC and Wi-Fi credentials (your `192.168.x.x` IP is auto-detected, or pass it explicitly via `-LanHost`):

```powershell
.\scripts\seed-local-dev.ps1 `
  -MacAddress "30:AE:A4:07:0B:44" `
  -WifiSsid "YOUR_2.4GHZ_WIFI_SSID" `
  -WifiPass "YOUR_WIFI_PASSWORD" `
  -LanHost "192.168.100.52" `
  -BuildFirmware
```

Flash the firmware and attach the serial monitor:

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -d firmware\AquaSmart_ESP32 -t upload
& "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" device monitor -d firmware\AquaSmart_ESP32 -b 115200
```

*(Alternatively, use **PlatformIO: Upload** and **PlatformIO: Monitor** in VS Code.)*

### Hardware Wiring Requirements

The full pinout is defined in [firmware/AquaSmart_ESP32/src/PinMap.h](firmware/AquaSmart_ESP32/src/PinMap.h):
- **I2C (`GPIO 21` SDA, `GPIO 22` SCL):** `4.7 kOhm` pull-ups to `3.3V` (LCD1602 `0x27`, DS1307 `0x68`, AHT20 `0x38`, Soil I2C `0x36`).
- **OneWire (`GPIO 4`):** `4.7 kOhm` pull-up to `3.3V` (DS18B20 temperature probes).
- **Input-only GPIOs (`GPIO 34, 35, 36, 39`):** these pins have **no** internal pull-up resistors on ESP32 — `DT (35)`, `SW (36)`, and `BACK (39)` require external `10 kOhm` pull-ups to `3.3V`.
- **Relays `CH1..CH8` (`GPIO 16, 17, 18, 19, 25, 26, 27, 32`):** Active-LOW logic; all channels are forced to `safeState` during boot before Wi-Fi/MQTT start.

> **Clearing stale NVS credentials on a physical board:** if the board still holds old Wi-Fi/URL/token values in flash, reset via `6. System → Factory Reset` (hold **BACK** for 5 seconds) or run `pio run -d firmware\AquaSmart_ESP32 -t erase` before flashing.

---

## 5. Verification & Automated Tests

- **Firmware core unit tests (`AquaCore`, 27 Unity tests — runs offline in Docker without local `g++`):**
  ```powershell
  .\scripts\test-esp32-native.ps1
  ```
- **End-to-end MQTT / HTTP / OTA acceptance suite (`E2E-1..E2E-9`) against live `docker compose`:**
  ```powershell
  python scripts/e2e_mqtt_acceptance.py
  ```
- **Seeded demo account credentials:** `dev@aquasmart.local` / `DevPassword123!` (seeded IDs and `deviceToken` are cached in gitignored `scripts/.dev-seed.json`).

---

## 6. Troubleshooting

| Symptom | Cause & Fix |
| :--- | :--- |
| `errno: 104 "Connection reset by peer"` in Wokwi targeting `192.168.x.x` | Wokwi's cloud Wi-Fi blocks private LAN IPs. Re-run seeding with `-LanHost "host.wokwi.internal"` and rebuild the firmware. |
| `E005` / `E011` and unreachable `:5055` or `:1883` | Run `docker compose ps` — verify `api-gateway` and `aqua-emqx` are `Up / Healthy`. For a physical ESP32, check Windows Firewall rules for ports `5055` and `1883` and pause conflicting VPNs. |
| HTTP `401` after recreating databases | Run `.\scripts\seed-local-dev.ps1 -RecreateController -LanHost "<host>" -BuildFirmware` to re-issue the controller token and clear Redis cache. |
| Physical ESP32 keeps connecting to an old IP/Wi-Fi | Previous values are cached in NVS. Trigger `Factory Reset` on the device or run `pio run -d firmware\AquaSmart_ESP32 -t erase`, then re-upload. |

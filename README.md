**Languages / Jazyky:** [English](README.md) | [Čeština](README.cz.md) &nbsp;•&nbsp; **Parameters & Sensors Guide:** [English (`PARAMETERS_GUIDE.md`)](PARAMETERS_GUIDE.md) | [Čeština (`PARAMETERS_GUIDE.cz.md`)](PARAMETERS_GUIDE.cz.md)

---

# Nordline Air-to-Water Heat Pump (N8A) - Modbus & Home Assistant Integration

Bidirectional monitoring, telemetry, and full configuration control integration for the **Nordline N8A Air-to-Water Heat Pump** (OEM model **PHNIX Hero H8A**, equipped with the **PC8002 PCB Controller** and **Slave 1 LCD Wall Unit**).

This project offers two implementation paths:
1. **Native Home Assistant Custom Integration (HACS) [Recommended]**: Direct local serial port connection (`/dev/ttyUSB*`), zero Node-RED or MQTT dependencies, UI Config Flow, 42 telemetry sensors, 21 primary controls, 88 configuration registers, built-in 10-second silence watchdog.
2. **Node-RED & MQTT Alternative**: Streamlined production flow ([`flows.json`](flows.json)) with all debugging and scratch file-logging removed, communicating via MQTT Discovery.

---

> [!WARNING]
> ### ⚠️ IMPORTANT WARNING: Heat Pump Lifespan & EEPROM Write Endurance
> **Recommended safe daily limit: maximum ~10 writes per day per parameter!**
> 
> The main microcontroller on the **PC8002 PCB** stores all configuration parameter changes (target heating, cooling, and hot water setpoints, operating modes, timers, and service registers) directly into non-volatile **EEPROM** memory. EEPROM chips have a physically finite endurance cycle (typically 100,000 to 1,000,000 write operations per cell before irreversible hardware failure occurs).
> 
> - **Hardware Protection**: Keeping parameter changes under **~10 writes/day per parameter** guarantees decades of safe operational lifespan.
> - **Warning for Automations**: **Never create high-frequency automation loops** in Home Assistant (e.g., dynamically updating target temperatures every minute based on spot electricity prices, minor room thermostat fluctuations, or outdoor temperature drift).
> - **Best Practices**: Use hysteresis, batch parameter adjustments, and alter setpoints only during major schedule shifts (e.g., eco/comfort transitions 2–4 times a day).

---

## Table of Contents
1. [Adaptive Room Temperature Control (Discrete Integral I, 6h Rolling Average)](#adaptive-room-temperature-control-discrete-integral-i-6h-rolling-average)
2. [System Architecture](#system-architecture)
3. [Hardware Requirements](#hardware-requirements)
4. [Hardware Compatibility & OEM Rebadges](#hardware-compatibility--oem-rebadges)
5. [Wiring & Custom Power Switch](#wiring--custom-power-switch)
6. [Method A: Native HACS Integration (Recommended)](#method-a-native-hacs-integration-recommended)
7. [Method B: Node-RED & MQTT Alternative](#method-b-node-red--mqtt-alternative)
8. [Serial Port Settings](#serial-port-settings)
9. [Home Assistant Integration & UI](#home-assistant-integration--ui)
10. [Safety & Fail-Safe Mechanisms](#safety--fail-safe-mechanisms)
11. [Hardcoded PC8002 Firmware Logic & Control Quirks](#hardcoded-pc8002-firmware-logic--control-quirks)
12. [Reference Documentation](#reference-documentation)

---

## Adaptive Room Temperature Control (Discrete Integral I, 6h Rolling Average)

Both **Method A (HACS)** and **Method B (Node-RED & MQTT)** include a built-in, zero-script **Adaptive Room Temperature Controller (Discrete-Time Integral `I` Controller)** designed specifically around the PC8002 EEPROM endurance limit (at most **2 writes/day**, and **0 writes** whenever the rounded setpoint does not change).

### How It Works
1. **6-Hour Time-Weighted Rolling Average**: The controller continuously tracks your chosen Home Assistant indoor temperature sensor (bootstrapping the last 6 hours from Home Assistant Recorder / REST history on startup) and computes a time-weighted 6-hour average (`[Room] Temp - Indoor 6h Average`). Transient `unavailable` / `unknown` sensor dropouts are ignored automatically.
2. **Twice-Daily Discrete Integral (`I`) Stepping**: Twice per day—at `[Room] Schedule - Adjust Time 1` (`01:00`) and `[Room] Schedule - Adjust Time 2` (`13:00`)—the controller compares `Room Target Setpoint` against the 6-hour indoor average and accumulates a step proportional to the room error directly onto the **currently set `Heating Setpoint`** (Register `1192`, `0.5 °C` resolution):

$$T_{\text{heating,new}} = \text{clamp}\!\Big(\text{round}_{0.5}\big(T_{\text{heating,current}} + I \cdot (T_{\text{room,target}} - \overline{T}_{\text{room,6h}})\big),\ R_{08},\ R_{09}\Big)$$

3. **Why Discrete Integral (`I`) & Zero Steady-State Droop**: Because each evaluation accumulates onto `T_heating_current` rather than a fixed baseline, the controller behaves as a discrete-time **Integral (`I`)** loop. Since the PC8002 has no built-in equitherm weather curve to raise low-temperature heating water in winter (see `R17..R22` below), this automatically adapts across autumn (`+10 °C`) and deep winter (`-10 °C`) with zero steady-state offset. Once `T_room_6h == Room Target Setpoint`, the rounded step is `0.0 °C` and **0 EEPROM writes** occur.
4. **Built-In Safety Guards**: An evaluation is safely skipped (and reported in `[Room] Status - Room Control Status`) if the physical LCD wall unit is active, `Operating Mode` is not `Heating` or `Hot Water + Heating`, both `Power State` and `Timer 1 (ON) Enable` are `OFF`, `Flag 128` initial sync has not completed, or no valid 6-hour indoor temperature reading exists.

### What You Need to Set Up
All room-control settings are stored locally in Home Assistant / MQTT retained state (**zero EEPROM writes** when tuning them):

1. **Select Indoor Sensor**: Pick your Home Assistant room thermometer in **`[Room] Sensor - Indoor Temp Entity`** *(in HACS, you can also configure this via **Settings → Devices & services → Nordline Heat Pump → Configure**)*.
2. **Set Target Room Temperature**: Set **`Room Target Setpoint`** to your desired indoor temperature (default `21.5 °C`).
3. **Tune Control Gain (`I / Step`)** *(optional, default `1.0`)*: Set **`[Room] Control - Integral Gain (I / Step)`** (`°C` of heating-water step per `1.0 °C` of room error). `1.0` is a safe starting point; use `0.5–0.8` for high-mass underfloor heating (to avoid slow thermal overshoot) or `1.2–2.0` for faster radiator systems.
4. **Adjust Daily Schedule Times** *(optional, defaults `01:00` and `13:00`)*: Customize **`[Room] Schedule - Adjust Time 1`** and **`[Room] Schedule - Adjust Time 2`** if desired.
5. **Check Water Limits & LCD Control**: Verify `[Temp] Limit - R08 Min Heating Setpoint` (`Reg 1198`) and `[Temp] Limit - R09 Max Heating Setpoint` (`Reg 1199`) cover your required heating-water range, and ensure the physical LCD wall unit is switched OFF so the Modbus emulator can write `Reg 1192`.
6. **Enable Control**: Switch **`Room Temp Control Enable`** to **`ON`**. You can verify the calculated next setpoint anytime via the `preview_heating_setpoint` attribute on `[Room] Temp - Indoor 6h Average`.

### Built-In Entities (HACS & Node-RED)

| Entity Name | Type | Default | Description |
|:---|:---|:---|:---|
| `Room Temp Control Enable` | `switch` | `OFF` | Master ON/OFF toggle for automatic twice-daily `Heating Setpoint` adjustment |
| `Room Target Setpoint` | `number` | `21.5 °C` | Desired room temperature (`15.0–28.0 °C`, step `0.1 °C`) |
| `[Room] Sensor - Indoor Temp Entity` | `select` | `None` | Dropdown of Home Assistant temperature sensors (also configurable via **Configure** on the HACS integration card) |
| `[Room] Control - Integral Gain (I / Step)` | `number` | `1.0` | Discrete integral step gain `I` (`°C` water shift per `1.0 °C` room error; `0.1–10.0`) |
| `[Room] Schedule - Adjust Time 1` | `time` | `01:00` | First daily evaluation timestamp |
| `[Room] Schedule - Adjust Time 2` | `time` | `13:00` | Second daily evaluation timestamp |
| `[Room] Temp - Indoor 6h Average` | `sensor` | — | Live 6-hour time-weighted average (`°C`) + `preview_heating_setpoint` attribute |
| `[Room] Status - Room Control Status` | `sensor` | — | Diagnostic summary of last adjustment or safety skip reason |

> [!NOTE]
> **Node-RED Indoor Sensor Auto-Discovery**: In **Method B (`flows.json`)**, `[Room] Sensor - Indoor Temp Entity` automatically discovers all Home Assistant temperature sensors when running inside the **Home Assistant Node-RED Add-on** (`SUPERVISOR_TOKEN`), when `node-red-contrib-home-assistant-websocket` is connected anywhere in Node-RED, or when `HA_URL` + `HA_TOKEN` environment variables are provided to standalone Docker Node-RED (with direct MQTT push to `nodered/heatpump/nodered_heatpump_001/room/current_temp/set` also supported as a pure-MQTT fallback).

---

## System Architecture

```text
+-----------------------+                    +---------------------------+
| Physical LCD Wall Unit|                    | USB-to-RS485 Dongle       |
| (Slave ID 1)          |<---+          +--->| (e.g. /dev/ttyUSB-TC)     |
+-----------------------+    |          |    +---------------------------+
                             |  RS-485  |                  |
+-----------------------+    |  2-Wire  |                  |
| Heat Pump Master Board|----+-- Bus ---+                  v
| (PC8002 PCB)          |                    +---------------------------+
+-----------------------+                    |  Home Assistant           |
                                             |  - HACS Integration (Direct)|
                                             |  OR Node-RED -> MQTT      |
                                             +---------------------------+

```

1. **Master Controller (PC8002 PCB)** cyclically broadcasts status frames (`00, 16, 07` and `00, 16, 08`) and polls the LCD display (`01, 03, 0B, B9, 00, 15`) every second.
2. **Direct Serial Access**: The host connects to the bus via an isolated USB-to-RS485 transceiver.
3. **Passive Sniffing**: While the physical LCD is active, Home Assistant or Node-RED passively reads live telemetry frames.
4. **Coexistence & Watchdog (10s)**: When the physical LCD is disconnected or turned off via the rocker power switch for >10 seconds, the LCD Emulator seamlessly answers Master polls and synchronizes settings adjustments from Home Assistant.

---

## Hardware Requirements

To replicate this setup, you need:
1. **Nordline N8A Heat Pump** (or compatible unit using PC8002 PCB controller — see [Hardware Compatibility & OEM Rebadges](#hardware-compatibility--oem-rebadges)).
2. **USB-to-RS485 Adapter**:
   - An isolated FTDI, CH340, or CP2102-based USB-to-RS485 transceiver is recommended to protect your host from ground loops and electrical noise.
3. **Shielded Twisted Pair Cable**:
   - 2-wire or 3-wire cable connecting `A (Data+)`, `B (Data-)`, and `G (GND)` on the RS-485 bus.
4. **Custom Rocker Power Switch (Optional but Recommended)**:
   - A sub-miniature toggle or rocker switch installed on the wall LCD unit's housing to break the `V (VCC)` power line.
   - Allows switching between the physical wall display and software emulation on demand.
5. **Home Assistant Host**:
   - Home Assistant OS / Supervised on Raspberry Pi, Intel NUC, Home Assistant Yellow/Green, or Linux VM.

---

## Hardware Compatibility & OEM Rebadges

The **NORDline N8A** is based on the **PHNIX Hero Series**, specifically the OEM model designation **H8A** (also listed in some catalogs simply as **H8**), manufactured by **Guangdong PHNIX Eco-Energy Solution Ltd.**

### Other Commercial Rebadges of the H8A
Because PHNIX acts as an ODM/OEM supplier globally, the identical platform was distributed under various brand names:
- **ECON / Clima Control** (Southern Europe): Sold directly as the **ECON Hero H8A**.
- **EvoHeat** (Australia/Oceania): Sold under the **Evo Flex** inverter series.
- **Automatic Heating** (International): Marketed under the **AHGR410AW** monobloc inverter series.

---

## Wiring & Custom Power Switch

### 1. Terminal Block Connections
Inside the LCD wall controller, you will find a 6-position terminal block:

| Terminal Pin | Function | Wiring Connection |
|:------------:|:---------|:-------------------|
| **G** | Ground (GND) | Shared ground with RS-485 adapter / heat pump |
| **B** | RS-485 Data - | Connected to RS-485 **B / D-** line |
| **A** | RS-485 Data + | Connected to RS-485 **A / D+** line |
| **T** | TX (Internal) | Unconnected |
| **R** | RX (Internal) | Unconnected |
| **V** | Power (+12V/+24V) | Connected through the **Custom Power Switch** |

![Cable Connection](assets/cable_connection.JPEG)

### 2. Custom Power Switch Installation
Because RS-485 is a single-master shared bus, having two devices respond to Slave 1 queries simultaneously causes electrical collisions and framing errors.

To cleanly switch between physical control and automation, a red rocker power switch was wired in-line with terminal **V**:

![Custom Power Switch](assets/custom_power_switch.JPEG)

- **Switch ON**: The physical LCD powers on and responds to Master queries. Software emulation is automatically disabled, operating in passive sniffing mode.
- **Switch OFF**: The physical LCD is depowered. After 10 seconds of silence, the 10-second watchdog expires, and software emulation automatically takes over answering Master queries and processing Home Assistant commands.

---

## Method A: Native HACS Integration (Recommended)

The native custom component (`custom_components/nordline_heatpump`) connects directly to the USB serial adapter without requiring Node-RED or an MQTT broker.

### Features:
- **All 109 Registers & 42 Telemetry Sensors**: Automatically creates entities for all parameters.
- **Built-in Indoor Room Temperature P-Control**: Twice-daily automatic `Heating Setpoint` adjustment driven by the 3-hour time-weighted rolling average of any Home Assistant indoor temperature sensor (zero YAML or external helpers required).
- **Built-in 10-Second Watchdog**: Auto-detects physical LCD silence and seamlessly takes over.
- **Live COP, Thermal & Electrical Power Estimation**: Real-time `[System] Efficiency - Estimated COP`, `[System] Power - Estimated Thermal Output` (`W`), and `[System] Power - Estimated Electrical Input` (`W`) with configurable `[COP] Config - Water Flow Rate` (`0` EEPROM writes).
- **Daily EEPROM Writes Tracking**: Real-time diagnostic sensor monitoring non-volatile memory write operations.

### Installation via HACS (Recommended):
1. In Home Assistant, open **HACS** -> **Integrations**.
2. Click the three dots (⋮) in the top right corner and select **Custom repositories**.
3. Fill in the repository details:
   - **Repository**: `https://github.com/lukaskadlec/Nordline-HeatPump-N8A-Modbus`
   - **Type / Category**: `Integration`
4. Click **Add**.
5. Find **Nordline Heat Pump N8A Modbus** in HACS and click **Download**.
6. Restart Home Assistant.
7. Go to **Settings** -> **Devices & Services** -> **Add Integration**.
8. Search for **Nordline Heat Pump N8A Modbus**.
9. Select your serial port (e.g. `/dev/ttyUSB-TC` or `/dev/serial/by-id/...`) and baud rate (`9600`), then click **Submit**.
10. The heat pump device will appear immediately with all sensors, controls, and configuration switches!

### Manual Installation (Alternative):
1. Copy the `custom_components/nordline_heatpump` directory into your Home Assistant `/config/custom_components/` folder:
   ```bash
   cp -r custom_components/nordline_heatpump /config/custom_components/
   ```
2. Restart Home Assistant and follow steps 7–10 above.

### Docker Configuration (Home Assistant Container):
If you are running Home Assistant Container (Docker / Docker Compose), configure your `docker-compose.yml` to grant access to the USB serial adapter and enable hardware auto-discovery:

```yaml
services:
  homeassistant:
    image: ghcr.io/home-assistant/home-assistant:stable
    # ...
    volumes:
      # ...
      - /dev:/dev             # Exposes device nodes for hot-plugging
      - /run/udev:/run/udev:ro # Enables Home Assistant hardware auto-discovery
    device_cgroup_rules:
      - 'c 188:* rmw'         # USB-to-serial (/dev/ttyUSB*)
      - 'c 166:* rmw'         # CDC-ACM devices (/dev/ttyACM*)
    group_add:
      - "20"                  # Debian/Ubuntu dialout group
```

> [!TIP]
> This configuration allows Home Assistant to detect and communicate with `/dev/ttyUSB*` devices dynamically without running the container in insecure `privileged` mode, retaining device permissions even across hot-plugging or host reboots.

---

## Method B: Node-RED & MQTT Alternative

For setups already running Node-RED, a streamlined production flow (`flows.json`) is provided with all debugging and scratch file-logging removed.

### Prerequisites:
1. **Home Assistant**: with native **MQTT Integration** enabled.
2. **Mosquitto Broker**: installed and running.
3. **Node-RED**: with palette packages `node-red-contrib-buffer-parser` and `node-red-node-serialport`.

### Setup:
1. In Node-RED, open the top-right hamburger menu -> **Import**.
2. Select and import [`flows.json`](flows.json).
3. Configure the `mqtt` broker node with your server IP and credentials.
4. Verify the serial port path in `/dev/ttyUSB-TC`.
5. Click **Deploy**. Telemetry and MQTT Discovery payloads will be transmitted automatically.

![Node-RED Flow Screenshot](assets/Node_Red_screen.png)

---

## Serial Port Settings

The RS-485 bus operates with the following physical serial parameters (configured in the HACS setup dialog or the Node-RED `serial-port` node):

| Parameter | Value | Description |
|:---|:---|:---|
| **Serial Port** | `/dev/ttyUSB-TC` *(or `/dev/serial/by-id/...`)* | Linux device node or persistent symlink |
| **Baud Rate** | `9600` | Heat pump Modbus RTU communication rate |
| **Data Bits** | `8` | Standard Modbus RTU framing |
| **Parity** | `None` | No parity |
| **Stop Bits** | `1` | 1 stop bit |
| **Flow Control** | DTR: auto, RTS: auto, CTS: auto, DSR: auto | No hardware handshaking |
| **Split Input / Timeout** | After a silence of **`40 ms`** | Guarantees complete Modbus frame delivery |
| **Delivery Mode** | `binary buffers` | Raw binary Buffer objects |
| **Response Timeout** | `1000 ms` | 1-second timeout |

![Serial Port Settings](assets/serial_port_setting.png)

---

## Home Assistant Integration & UI

Once deployed, the `Create HA mqtt device` node publishes MQTT Discovery messages under `homeassistant/#`. The heat pump appears as a single unified device named **Heat Pump**:

![Home Assistant UI Screenshot](assets/HA_screen.png)

### Logical Sorting & Taxonomy:
Entities are structured so they sort logically on Home Assistant device cards:
- **Controls (21 Primary Controls)**: Clean friendly names for quick interaction:
  - `Power State` (`switch.hp_power_state`)
  - `Operating Mode` (`select.hp_operating_mode`)
  - `Heating Setpoint`, `Hot Water Setpoint`, `Cooling Setpoint`
  - `Fast Mute (8h)`, `Mute Timer Enable / Start / End`
  - `Electric Heater`, `Daily Timer 1 & 2 Schedules`
  - `Pump Running Mode / Interval / Duration`
  - `Room Temp Control Enable`, `Room Target Setpoint` *(local Adaptive Room Control)*
- **Configuration (88 Advanced Registers + `[Room]` & `[COP]` Settings)**: Grouped with category prefixes:
  - `[System]`, `[Protect]`, `[Fan]`, `[Defrost]`, `[EEV]`, `[Disinf]`, `[Pump]`, `[Temp]`, `[Room]`, `[COP]`
- **Sensors & Diagnostics (42 Live Telemetry Sensors + Diagnostics)**:
  - `[Temp]`: Water (Inlet, Outlet, Boiler), Refrigerant (Suction, Discharge, Evaporator, Superheats), System (Ambient, Inverter, Module Protection)
  - `[Room]`: `Temp - Indoor 6h Average`, `Status - Room Control Status`
  - `[Pressure]`: Suction LP Transducer, Discharge HP Transducer
  - `[Electrical]`: AC Voltage, Current, DC Bus Voltage, Compressor Phase Current
  - `[Fan]`: Fan Speed, Fan Speed Set
  - `[EEV]`: Electronic Expansion Valve Steps
  - `[System]`: Freq Set, Freq Actual, Power ON/OFF, Status, Estimated COP, Estimated Thermal Output, Estimated Electrical Input
  - `[Output]`: Digital Relays (1) .. (13)
  - `[Alarm]`: S01 .. S07 Safety Switches & Active Numerical Alarm Code

---

## Safety & Fail-Safe Mechanisms

1. **Dual-Guard 10-Second LCD Silence Watchdog**:
   - **Immediate Disable**: Any incoming `01, 03, 42 Display Reply` packet from the physical LCD instantly disables emulation (`flow.set("lcd_emulator_enabled", false)`).
   - **10s Silence Trigger**: Node-RED's LCD emulator only answers Master periodic polls when no physical LCD reply has been detected for at least 10 seconds.
   - **Reconnection Protection**: If the physical switch is toggled ON, the first packet immediately halts Node-RED's emulator to prevent electrical collisions.
2. **Flag 128 (0x8000) Startup Full-Sync Guard**:
   - When Node-RED starts up or assumes emulation, it queues Flag 128 to request all 270 configuration registers from the Master board.
   - Bidirectional writes from Home Assistant are **blocked** until all registers are populated in memory, preventing accidental overwrite of parameters with zeroed defaults.
3. **Checksum & Framing Validation**:
   - Every received frame is verified with Modbus CRC-16 before decoding or routing.
4. **Configuration Register Write Limits & EEPROM Protection**:
   > [!WARNING]
   > **Recommended daily ceiling: maximum ~10 writes per day per parameter**
   > 
   > The PC8002 PCB microcontroller writes all settings changes directly to internal non-volatile **EEPROM**. Because EEPROM cells endure a limited number of write cycles (typically 100,000 to 1,000,000 writes per memory cell):
   > 
   > - **Lifespan Protection**: Restricting daily adjustments to approximately 10 writes per parameter ensures decades of reliable hardware service.
   > - **Automation Caution**: Do not bind heat pump setpoints directly to real-time spot electricity price feeds or aggressive PID controllers that push changes every few seconds or minutes.
   > - **Recommended Usage**: Utilize built-in schedules, apply temperature hysteresis, and group setting updates into daily mode transitions (e.g., night setback vs daytime comfort 2–4 times a day).
5. **5-Second Pending Write Lock & Cache Protection Window**:
   - Protects pending parameter writes against write-cache race conditions during asynchronous Modbus handshakes.
   - When a user or HA automation changes a setting (e.g. Operating Mode, setpoint, or power state), a 5-second dirty lock window is established.
   - Any stale incoming Master cyclic broadcast frames (`00 16 07 ...`) or Master FC 16 block writes that arrive before the Master completes processing the new Slave 1 response are prevented from overwriting the staged cache.
   - The lock clears immediately upon receiving the Master's Register 3011 Clear ACK or safely expires after 5.0 seconds, preventing transient UI flip-back.

---

## Hardcoded PC8002 Firmware Logic & Control Quirks

Reverse-engineered from high-resolution (~2.4 s) Modbus RTU telemetry on the **PC8002 PCB controller**, the behaviors below are **hardcoded in the heat pump's internal MCU firmware**. They override or modify user-configured PID and defrost parameters (`H06..H10`, `E01..E20`, `D01..D11`) regardless of whether the unit is controlled by the physical LCD or Home Assistant.

### 1. Compressor Inverter Overrides & Short-Cycle Guards (`H06..H10`)
- **3-Minute Minimum ON / OFF Short-Cycle Protection**: Per `IAW2-0620_1.pdf` (p. 41), the compressor cannot shut down for constant-temperature setpoint satisfaction until it has run at least **`3 minutes`** (mode changes, protection trips, and manual `Power State = OFF` bypass this), and cannot restart until **`3 minutes`** after shutting OFF under **all** conditions.
- **Startup Lubrication Surge (`~50–51 Hz`)**: Every compressor start ramps immediately to `50–51 Hz` for ~60–90 seconds to establish oil circulation before releasing control to the water-temperature frequency PID (`H06/H07/H08`) and minimum limit `H09` (`30 Hz`).
- **Periodic 2-Hour Oil-Return Boost (`to H10`)**: After **120 minutes** of continuous low-frequency operation (e.g., steady `30 Hz`), the firmware overrides the frequency PID and steps the compressor up to `H10` (e.g., `30 → 40 → 50 Hz`) for ~3 minutes to sweep refrigerant oil from the evaporator and suction line back into the compressor sump.
  - *Tuning impact*: This sudden `+20 Hz` step temporarily pulls suction pressure `T08` down by `~0.8–1.3 bar` while the EEV catches up. If sliding defrost thresholds `D05`/`D06` are set too close to normal `30 Hz` suction pressure, **every 2-hour oil-return boost will trigger a false defrost**.

### 2. EEV Fixed-Position Staging & Sub-Zero Offset (`E05`, `E09`, `E10`)
- **Pre-Start Purge & Shutdown Park**:
  - ~69 seconds before compressor start, the EEV opens to **`480 steps`** to equalize pressures, stepping down to its initial start opening at compressor ignition.
  - On normal shutdown, the EEV opens to **`480 steps` for 2 minutes**, then closes fully to **`0 steps`**.
- **Hardcoded `+50 steps` Sub-Zero Offset & 3-Minute Hold**:
  - For the first **~185 seconds (~3 minutes)** after compressor start or defrost exit, automatic superheat PID is locked out and the EEV holds a fixed opening: **`E05`** when ambient `T07 >= 0.0 °C`, or **`E05 + 50 steps`** when `T07 < 0.0 °C`.
  - *Post-defrost quirk*: Radiant heat from the warm coil often keeps `T07 >= 0.0 °C` at the exact moment defrost ends, so the EEV initially drops from `E10` (`480`) to `E05`. Roughly **30–45 seconds later**, once the restarted fan pulls sub-zero outdoor air over `T07 < 0.0 °C`, the firmware injects **`+50 steps` mid-hold** (`E05 → E05 + 50`) and holds that wider opening before releasing PID control.
- **Active Runtime Minimum Clamp (`E09`)**: Although labeled *Min Initial Steps* in manufacturer documentation, **`E09` (default `100`) is enforced continuously as the hard runtime lower bound** across all automatic PID and protection modes. Raising `E09` (e.g., to `130` when steady-state heating never requires `< 135 steps`) physically prevents transient overrides from starving the evaporator.

### 3. Hardcoded Discharge Protection Overrides (`±8 steps / 30 s`, Bypasses PID)
The PC8002 firmware contains two closed-loop compressor protection ramps that **completely suspend the superheat PID (`E15/E16/E17`)**:

- **Low Discharge Superheat / Wet-Compression Override (`-8 steps` every `30.0 s`)**:
  - **Trigger**: If liquid floodback (`T14 <= 0 °C`, commonly caused by an oversized `E05 + 50` initial hold) cools the compressor shell such that **discharge superheat `T15` (`T03 - T_sat(T09)`) stays `< 10.0 °C`** continuously for ~3–4 minutes.
  - **Action**: Firmware ignores suction superheat `T14` and closes the EEV by **`-8 steps` every `30.0 s`** all the way down to `E09`—continuing to step down **even if suction superheat `T14` climbs to `15–20 °C`** and suction pressure plunges below `3.0 bar`.
  - **Release**: Normal 15 s superheat PID only resumes once discharge superheat `T15` warms back to **`>= 15.0 °C`** (e.g., `T03 >= 46 °C` at `18.5 bar`), re-engaging with a clamped initial jump of **`+32..+35 steps`**.
  - *Tuning trap*: Softening `E15`/`E16`/`E17` without lowering an oversized `E05` makes cold starts *worse*, because slower pull-down after the 3-minute hold allows `T15` to drop below `10 °C` and trip this `-8 steps / 30 s` ramp.

- **High Discharge Temperature Override (`+8 steps` every `30.0 s`)**:
  - **Trigger**: Whenever **discharge gas temperature `T03` reaches `>= 90.0 °C`** (well below the `A05 = 110 °C` fault cutoff, typically near the end of high-temperature DHW cycles at `50 Hz`).
  - **Action**: Firmware overrides the superheat PID and opens the EEV by **`+8 steps` every `30.0 s`** to quench exhaust gas temperature (and steps compressor target frequency down toward `30 Hz` if `T03` approaches `~95 °C`).
  - **Release**: Once `T03` peaks, the EEV holds its elevated opening until **`T03` cools below `80.0 °C`** (`10 °C` hysteresis), then snaps back onto superheat PID with an initial step clamped at **`-31 steps`**. *(If that quench floods the evaporator enough to cool `T15 < 10 °C`, it can subsequently trigger the `-8 steps / 30 s` override in the opposite direction.)*

### 4. Superheat PID Architecture (`15.0 s` Tick, Zone Switching & `0.1 bar` Quantization)
- **Discrete `15.0 s` Execution Period**: Automatic EEV superheat control executes once every **`14.9–15.0 seconds`**.
- **Cold-Ambient Target Shift (`E02 + E03 + E04`)**: Below `~0 °C` ambient, firmware adds compensation registers `E03` and `E04` to `E02` (e.g., `E02 = 4.0 °C` with `E03 = 0.5 °C` regulates around an effective target of `~4.5–4.7 °C`).
- **Two-Zone Gain Schedule**:
  - **Fine Band (`~2.5 °C <= T14 <= 7.5 °C`)**: Proportional and derivative kicks are suppressed to keep steady-state operation calm. Regulation is driven by the integral term, where **`E16` acts as an integral time divisor** (`Δu_I ≈ error / E16` steps per `15 s` tick — smaller `E16` = faster integral; `E16 = 4` yields `±1 step / 15 s` at `4 °C` error).
  - **Outer Band (`T14 < 2.5 °C` or `T14 > 7.5 °C`)**: Crossing `2.5 °C` or `7.5 °C` switches on a positional outer-zone step of `≈ ±(1.35 * E15 + 0.13 * E17)` steps (clamped to `~±33 steps` on first PID tick) plus full proportional slope (`~E15` steps/°C). If `E15` and `E17` are set too high during high-pressure DHW operation (`dp > 30 bar`, ~28 s evaporator dead time), crossing `2.5 °C` causes a `±18..25 step` limit-cycle oscillation with a ~3-minute period.
- **Pressure-Sensor Quantization Chatter (`0.1 bar` → `0.5 °C` Superheat Step)**:
  - Suction superheat `T14` is computed from suction gas NTC `T05` minus R410A saturation temperature derived from the **`0.1 bar`-quantized suction pressure transducer `T08`** (not coil NTC `T06`).
  - Because R410A `dT_sat / dP ≈ 5.0 °C/bar` at `4.5–6.5 bar`, a **single `0.1 bar` ADC bit flip** on `T08` jumps `T14` instantaneously by **`±0.5 °C`** even when `T05` is completely flat. If `T14` lingers near the `7.5 °C` or `2.5 °C` zone boundary with aggressive `E15`/`E17`, `0.1 bar` pressure noise will toggle the outer-zone step back and forth every `15 s`.

### 5. Defrost State Machine & Hidden Interaction Traps (`D01..D11`)
- **Sliding LP Trigger (`D05..D08`) & Confirmation Filter**: With `D09 = 1`, the low-pressure defrost threshold interpolates linearly from `(D08, D06)` to `(D07, D05)` and clamps flat beyond `D08..D07`. Short 5–20 s suction pressure dips are filtered out; `T08` must remain below threshold continuously across the internal confirmation timer (~60–90 s) **after** cumulative compressor runtime since startup or last defrost exceeds **`D03`** (or falls back to fixed timed defrost `D03`/`D04` if sensor `T08` fails with `PP2`).
- **AND-Gated Defrost Termination (`D01` AND `D02`)**: Normal exit requires **both** evaporator coil temperature `T06 >= D01` **and** discharge pressure `T09 >= D02` simultaneously (otherwise running at `D11 = 70 Hz` until `D04` max duration expires). On low-temperature space-heating water (`25–32 °C`), factory `D02 = 25.0 bar` forces the `70 Hz` defrost to heat the outdoor coil to `+25..+36 °C` long after all ice has melted at `D01` (`13 °C`).
- **Hardcoded Reversal Staging (`55 s` + `5 s`), Post-Defrost Hold & Abnormal Rules (`IAW2-0620_1.pdf` p. 38)**:
  - Entering and exiting defrost always stages through `30 Hz` for `55 s`, stops the fan and toggles the `O03` 4-way valve, waits `5 s`, and ramps to `D11` (`70 Hz`) or heating—holding start frequency for **`3 minutes`** after defrost before resuming inlet-water evaluation.
  - Toggling `Power State = OFF` mid-defrost does **not** abort defrost (the unit finishes defrosting first); `S02 Low Pressure` trips are **masked/shielded** during defrost; in Hot Water mode, the unit defrosts using the DHW tank side.

### 6. Water-Inlet Hysteresis, Electric Heater Staging & `R17..R22` Behavior (`R01..R22`)
- **Return-Water (`Water - Inlet` `T01`) Control Band**: Space heating (`Heating Setpoint` `R02`) and cooling (`Cooling Setpoint` `R03`) regulate strictly on **return water temperature `T01` (`Water - Inlet`)**, NOT supply water `T02` (`Water - Outlet`):
  - Heating starts when `T01 < R02 - R04` (`Power-on Return Diff`) and stops when `T01 >= R02 + R05` (`Standby Temp Diff`); cooling starts when `T01 > R03 + R04` and stops when `T01 <= R03 - R05`; DHW regulates on tank `T04` (`< R01 - R04` to `>= R01 + R05`).
- **Auxiliary Electric Heater Staging (`R12..R16`, `H14`)**: Per `IAW2-0620_1.pdf` (pp. 12, 35–36), `R12 = 0` disables electric heat (and locks out `Electric Heater` `H14`, `1 = Waterline` internal heater, `2 = Water tank` external heater; also disabled in Cooling). When water/tank drops below `Setpoint - R13` (`5.0 °C`), electric heat is unavailable at `Ambient T07 >= R14` (`2.0 °C`), delayed by **`R15` (`30 min`)** when `R16 <= T07 < R14`, and starts **immediately (`0 min`)** when `T07 < R16` (`-5.0 °C`).
- **`R17..R22` Manual ODR Description vs. Verified Nordline N8A Envelope Rollback**:
  - In the OEM SpacePak PC8002 manual (`IAW2-0620_1.pdf`, p. 36), `R17..R22` are labeled as Outdoor Reset (ODR) / Ambient Compensation endpoints (`R17 = 0.0 °C` Heat ODR start, `R18 = -15.0 °C` Heat ODR complete, `R19 = 45.0 °C` max hot-water / target return temp; `R20 = 55.0 °C`, `R21 = 55.0 °C`, `R22 = 45.0 °C` High-AT compensation).
  - **Empirically verified on Nordline N8A firmware (`35005-310738`, `H11 = 17`)**: **`R17..R22` never boosts low-temperature `Heating Setpoint` (`R02 < R19`) upward in cold weather** (at `-9.9 °C` outdoor `Ambient` `T07` with `R02 = 26.5 °C`, `R17 = 0 °C`, `R18 = -15 °C`, `R19 = 45 °C`, return cutoff remained strictly `R02 + R05 = 29.5 °C`).
  - Instead, `R17..R22` acts as a **Compressor Envelope Protection Rollback (Maximum Target Ceiling)** to prevent high-compression-ratio discharge overheating (`A05 = 110 °C` / `P182`) or `E11 High Pressure` trips at extreme outdoor temperatures:
    - **Cold-Ambient Rollback (`R17`, `R18`, `R19`)**: As `Ambient` `T07` falls from **`R17` (`0.0 °C`)** toward **`R18` (`-15.0 °C`)**, any target setpoint (`R01` DHW or `R02` Heating) **above `R19`** is linearly capped **downward** toward **`R19` (`45.0 °C`)** (leaving `25–35 °C` floor heating untouched while rolling `R01 = 50–55 °C` DHW down in sub-zero weather).
    - **Hot-Ambient Rollback (`R20`, `R21`, `R22`)**: Symmetrically caps targets `> R22` downward toward **`45.0 °C`** if `Ambient` `T07` reaches **`55.0 °C`**.

### 7. Quiet Mode Cancellation, External Dry Contacts & `3+` Strike Fault Escalation (`IAW2-0620_1.pdf`)
- **Fan Staging & Quiet Mode Cancellation (`F10..F13`, `Fast Mute (8h)`)**: Outdoor fan starts `10 s` before compressor start and stops `30 s` after compressor shutdown. Manually toggling `Fast Mute (8h)` while `Mute Timer Enable` (`F10`) is active cancels Timer Mute; if `E11 High Pressure` or `E12 Low Pressure` trips during Quiet Mode, `Fast Mute (8h)` exits automatically and **`Mute Timer Enable` (`F10`) is permanently exited until mains power is cycled**.
- **Wired External Control (`H02`) & Dry-Contact Warning (`S04`, `S05`)**: Setting `H02 Master/Slave Unit = 1 (Slave)` hands control from touchpad/Modbus over to wired inputs `S04` (Remote ON/OFF) and `S05` (Heat/Cool). **CAUTION**: `S04` and `S05` accept **voltage-free dry relay contacts only**—applying any external voltage immediately destroys the PC8002 main board.
- **`No Alarm` Warnings vs. `3+ Strikes` Alarm Lockout (`Reg 2085` / `RO11`)**: `E11` (HP), `E04` (Heater Overheat), `E032` (Flow), `P182` (Exhaust Overtemp `T03 > A05`, auto-restarts at `< A05 - 25 °C`), and `E19` (Primary Antifreeze) auto-recover as `No Alarm` on the 1st/2nd trip and escalate to a latched manual-reset `Alarm` (`E171` for antifreeze) on **`>= 3` trips within 30 minutes**. Non-critical sensor faults (`P02`, `P17`, `P153`, `PP1`, `PP2`) and inverter warnings (`F14`, `F20`, `F22`, `F23`) display `-.-` / log without triggering the `RO11` alarm relay.

---

## Reference Documentation

- **[`PARAMETERS_GUIDE.md`](PARAMETERS_GUIDE.md) / [Česká verze (`PARAMETERS_GUIDE.cz.md`)](PARAMETERS_GUIDE.cz.md)**: Plain-language homeowner & installer guide explaining **every Home Assistant control, live sensor (with healthy ranges), configuration register, safety switch, and alarm code** — what it means and how to set or read it safely.
- [`heatpump_configuration_registers.txt`](heatpump_configuration_registers.txt) / [Česká verze (`heatpump_configuration_registers.cz.txt`)](heatpump_configuration_registers.cz.txt): Complete 270-register engineering map, parameter ranges, scalings, control logic, and fault escalation matrix (`v1.3.0`).
- [`heatpump_rs485_protocol_spec.txt`](heatpump_rs485_protocol_spec.txt) / [Česká verze (`heatpump_rs485_protocol_spec.cz.txt`)](heatpump_rs485_protocol_spec.cz.txt): In-depth Modbus protocol reverse-engineering specification, frame timings, and state machines.
- Manufacturer & OEM `PC8002` Manuals in [`doc/`](doc/): [`Nordline_N8A_Manual.pdf`](doc/Nordline_N8A_Manual.pdf), [`IAW2-0620_1.pdf`](doc/IAW2-0620_1.pdf), [`econset.pdf`](doc/econset.pdf), [`AutomaticHeating.pdf`](doc/AutomaticHeating.pdf), and [`EvoHwat_h8a.pdf`](doc/EvoHwat_h8a.pdf).
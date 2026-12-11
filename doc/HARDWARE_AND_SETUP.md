**Languages / Jazyky:** [English](HARDWARE_AND_SETUP.md) | [Čeština](HARDWARE_AND_SETUP.cz.md) &nbsp;•&nbsp; [← Back to README](../README.md)

---

# Hardware, Wiring, Architecture & Safety Guide

Detailed hardware requirements, RS-485 wiring, OEM compatibility, serial parameters, Home Assistant entity layout, and bus safety mechanisms for the **Nordline N8A (PHNIX Hero H8A / PC8002 PCB)** Home Assistant integration.

## Table of Contents
1. [System Architecture](#system-architecture)
2. [Hardware Requirements](#hardware-requirements)
3. [Hardware Compatibility & OEM Rebadges](#hardware-compatibility--oem-rebadges)
4. [Wiring & Custom Power Switch](#wiring--custom-power-switch)
5. [Serial Port Settings](#serial-port-settings)
6. [Home Assistant Entity Layout & Taxonomy](#home-assistant-entity-layout--taxonomy)
7. [Safety & Fail-Safe Mechanisms](#safety--fail-safe-mechanisms)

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
                                             |  Native HACS Integration  |
                                             +---------------------------+
```

1. **Master Controller (PC8002 PCB)** cyclically broadcasts status frames (`00, 16, 07` and `00, 16, 08`) and polls the LCD display (`01, 03, 0B, B9, 00, 15`) every second.
2. **Direct Serial Access**: The host connects to the bus via an isolated USB-to-RS485 transceiver.
3. **Passive Sniffing**: While the physical LCD is active, Home Assistant passively reads live telemetry frames.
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
   - Home Assistant OS / Supervised / Container on Raspberry Pi, Intel NUC, Home Assistant Yellow/Green, or Linux VM.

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

![Cable Connection](../assets/cable_connection.JPEG)

### 2. Custom Power Switch Installation
Because RS-485 is a single-master shared bus, having two devices respond to Slave 1 queries simultaneously causes electrical collisions and framing errors.

To cleanly switch between physical control and automation, a red rocker power switch was wired in-line with terminal **V**:

![Custom Power Switch](../assets/custom_power_switch.JPEG)

- **Switch ON**: The physical LCD powers on and responds to Master queries. Software emulation is automatically disabled, operating in passive sniffing mode.
- **Switch OFF**: The physical LCD is depowered. After 10 seconds of silence, the 10-second watchdog expires, and software emulation automatically takes over answering Master queries and processing Home Assistant commands.

---

## Serial Port Settings

The RS-485 bus operates with the following physical serial parameters (configured in the Home Assistant integration setup dialog):

| Parameter | Value | Description |
|:---|:---|:---|
| **Serial Port** | `/dev/ttyUSB-TC` *(or `/dev/serial/by-id/...`)* | Linux device node or persistent symlink |
| **Baud Rate** | `9600` | Heat pump Modbus RTU communication rate |
| **Data Bits** | `8` | Standard Modbus RTU framing |
| **Parity** | `None` | No parity |
| **Stop Bits** | `1` | 1 stop bit |
| **Flow Control** | `None` | No hardware handshaking |
| **Frame Silence** | **`40 ms`** | Inter-frame gap delimiting complete Modbus RTU packets |

---

## Home Assistant Entity Layout & Taxonomy

Once configured, the integration automatically creates all entities under a single unified **Nordline Heat Pump** device:

![Home Assistant UI Screenshot](../assets/HA_screen.png)

Entities are structured so they sort logically on Home Assistant device cards:
- **Controls (21 Primary Controls)**: Clean friendly names for quick interaction:
  - `Power State`, `Operating Mode`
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
  - `[System]`: Freq Set, Freq Actual, Power ON/OFF, Status, Estimated COP, Estimated Thermal Output, Estimated Electrical Input, Daily EEPROM Writes, LCD Bus Control Status
  - `[Output]`: Digital Relays (1) .. (13)
  - `[Alarm]`: S01 .. S07 Safety Switches & Active Numerical Alarm Code

For a full explanation of every control, sensor, register, and alarm code, see [`PARAMETERS_GUIDE.md`](../PARAMETERS_GUIDE.md).

---

## Safety & Fail-Safe Mechanisms

1. **Dual-Guard 10-Second LCD Silence Watchdog**:
   - **Immediate Disable**: Any incoming `01, 03, 42 Display Reply` packet from the physical LCD instantly disables software emulation (`lcd_emulator_enabled = False`).
   - **10s Silence Trigger**: The integration's LCD emulator only answers Master periodic polls when no physical LCD reply has been detected for at least 10 seconds.
   - **Reconnection Protection**: If the physical switch is toggled ON, the first packet immediately halts software emulation to prevent electrical collisions.
2. **Flag 128 (0x8000) Startup Full-Sync Guard**:
   - When the integration starts up or assumes emulation, it queues Flag 128 to request all 270 configuration registers from the Master board.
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

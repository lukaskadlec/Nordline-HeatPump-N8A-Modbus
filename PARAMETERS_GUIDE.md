# Nordline Heat Pump N8A — Complete Parameters & Sensors Guide

*Plain-language guide for homeowners and installers explaining every Home Assistant control, sensor, configuration register, safety switch, and alarm code — what it means, how to read healthy values, and how to set it safely.*

> **Czech version:** [PARAMETERS_GUIDE.cz.md](PARAMETERS_GUIDE.cz.md) | **Main README:** [README.md](README.md) | **Raw Modbus Register Spec:** [heatpump_configuration_registers.txt](heatpump_configuration_registers.txt)

---

## Reference Documentation Used

This guide synthesizes the official manuals in [`doc/`](doc/) together with empirically verified Nordline N8A (`PC8002` controller) firmware behavior:
- [`doc/Nordline_N8A_Manual.pdf`](doc/Nordline_N8A_Manual.pdf) — Official Nordline N8A User & Service Manual (`PC8002` / `35005-310738`)
- [`doc/IAW2-0620_1.pdf`](doc/IAW2-0620_1.pdf) — SpacePak SIM / PHNIX OEM `PC8002` Air-to-Water Heat Pump Manual (detailed control logic, defrost, pump, quiet mode, ODR, and alarm classification)
- [`doc/econset.pdf`](doc/econset.pdf) — PHNIX/Nordline `PC8002` Parameter, Live Status & Troubleshooting Manual (pump modes, Legionella, Master/Slave dry contacts, inverter DC/AC diagnostic voltages)
- [`doc/AutomaticHeating.pdf`](doc/AutomaticHeating.pdf) — AHGR410AW `PC8002` Electronic Control & Inverter Fault Manual
- [`doc/EvoHwat_h8a.pdf`](doc/EvoHwat_h8a.pdf) — Hero H8A `PC8002` State Query, Wiring & Error Reference

---

## Quick Start: Safety Legend & 4 Things Every Owner Should Know

Every parameter in this guide is labeled with a traffic-light safety level:

| Badge | Level | Who Should Change It? |
| :--- | :--- | :--- |
| 🟢 **Everyday** | Safe daily user controls | Any homeowner — normal comfort, schedules, quiet mode, room control. |
| 🟡 **Installer** | Comfort, economy & plumbing tuning | Knowledgeable homeowner or heating technician — change carefully and note the original value first. |
| 🔴 **Factory / Service** | Refrigeration circuit, inverter & hardware | **Do not change** unless servicing hardware or instructed by a refrigeration technician. Wrong values can damage the compressor or control board! |

### 4 Key Rules to Understand Before Changing Settings

1. **Heating & Cooling regulate *return* water, not supply water:**
   When you set `Heating Setpoint` (`R02`) to `30.0 °C`, the heat pump watches **`[Temp] Water - Inlet` (`T01`)** (the cooler water returning *from* your house), **not** `[Temp] Water - Outlet` (`T02`). With default hysteresis (`R04 = 3.0 °C`, `R05 = 3.0 °C`), the compressor starts when inlet water drops below `27.0 °C` and stops when inlet water reaches `33.0 °C` (meaning outlet/supply water will be roughly `36–39 °C`).
2. **Every heat pump setting change wears EEPROM memory:**
   Writing a heat pump register (`Reg 1001..1270`) saves to the `PC8002` board's flash/EEPROM (~100,000 lifetime writes). Normal human tweaks (a few times a day) will last decades, **but never write automations that change heat pump registers every minute**. Watch `[System] Daily EEPROM Writes` to stay around `≤ 10–20/day`. *(All local `[Room]` settings are stored in Home Assistant only — **0 EEPROM writes**!)*
3. **3-Minute Compressor Protection Guard:**
   Even if you turn a setpoint up or down, the compressor **cannot restart until at least 3 minutes after stopping**, and once started for normal temperature control it runs for **at least 3 minutes** before stopping for setpoint satisfaction. Waiting a few minutes after changing a setting is completely normal!
4. **Wall LCD Passwords (if adjusting on the physical display):**
   `022` (or `22`) = User parameters, live status & 35-entry fault history; `066` (or `66`) = Full installer/factory parameters; `855` = Parameter upload/download between display and main PCB.

---

## Table of Contents

1. [Everyday Controls (`Controls` Card)](#1-everyday-controls-controls-card)
2. [Adaptive Room Temperature Control (`[Room]` — Local, 0 EEPROM Writes)](#2-adaptive-room-temperature-control-room--local-0-eeprom-writes)
3. [How to Read Live Sensors (`Sensors` & `Diagnostic` Cards)](#3-how-to-read-live-sensors-sensors--diagnostic-cards)
   - [3.1 Water & Outdoor Temperatures (`[Temp]`)](#31-water--outdoor-temperatures-temp)
   - [3.2 Refrigeration Cycle & Electronics Temperatures (`[Temp]`)](#32-refrigeration-cycle--electronics-temperatures-temp)
   - [3.3 Refrigerant Pressures (`[Pressure]`)](#33-refrigerant-pressures-pressure)
   - [3.4 Electrical & Power Monitoring (`[Electrical]`)](#34-electrical--power-monitoring-electrical)
   - [3.5 Compressor, Fan, EEV & Integration Status (`[System]`, `[Fan]`, `[EEV]`)](#35-compressor-fan-eev--integration-status-system-fan-eev)
   - [3.6 Active Equipment Relays (`[Output]`)](#36-active-equipment-relays-output)
   - [3.7 Safety Switches & Active Fault Code (`[Alarm]`)](#37-safety-switches--active-fault-code-alarm)
4. [Advanced Configuration Registers (`Configuration` Card)](#4-advanced-configuration-registers-configuration-card)
   - [4.1 `[Temp]` — Hysteresis, Limits, Backup Heater & Outdoor Compensation (`R04..R22`)](#41-temp--hysteresis-limits-backup-heater--outdoor-compensation-r04r22)
   - [4.2 `[Pump]` — Circulation Pump Lead Time & Manual Air Bleed (`P04..P05`)](#42-pump--circulation-pump-lead-time--manual-air-bleed-p04p05)
   - [4.3 `[Disinf]` — Hot Water Tank Anti-Legionella Disinfection (`G01..G04`)](#43-disinf--hot-water-tank-anti-legionella-disinfection-g01g04)
   - [4.4 `[Fan]` — Outdoor Fan Curve, Quiet Speed & Motor Hardware (`F01..F09`, `F13..F15`)](#44-fan--outdoor-fan-curve-quiet-speed--motor-hardware-f01f09-f13f15)
   - [4.5 `[Defrost]` — Winter Defrosting & Economic Sliding Curve (`D01..D11`)](#45-defrost--winter-defrosting--economic-sliding-curve-d01d11)
   - [4.6 `[Protect]` — Antifreeze, Low-Ambient Stop & Safety Limits (`A01..A06`)](#46-protect--antifreeze-low-ambient-stop--safety-limits-a01a06)
   - [4.7 `[System]` — Power Memory, External Contacts, Valves & Inverter (`H01..H15`)](#47-system--power-memory-external-contacts-valves--inverter-h01h15)
   - [4.8 `[EEV]` — Electronic Expansion Valve Superheat & PID (`E01..E20`)](#48-eev--electronic-expansion-valve-superheat--pid-e01e20)
5. [Troubleshooting: Reading Fault & Alarm Codes (`[Alarm] Detail - Code`)](#5-troubleshooting-reading-fault--alarm-codes-alarm-detail---code)

---

## 1. Everyday Controls (`Controls` Card)

These are the main controls on the Home Assistant device page for daily operation.

| Safety | Home Assistant Entity Name | Manual ID / Reg | Range / Options (Default) | What It Means & How to Set It |
| :---: | :--- | :--- | :--- | :--- |
| 🟢 | **`Power State`** | — / `Reg 1011` | `Off` / `On` | Master ON/OFF switch of the heat pump. Turning it `Off` stops heating/cooling (if a defrost cycle is running, the unit finishes defrosting first, and winter antifreeze protection stays active if power remains on at the breaker). |
| 🟢 | **`Operating Mode`** | — / `Reg 1012` | `Hot Water`, `Heating`, `Cooling`, `Hot Water + Heating`, `Hot Water + Cooling` | Selects what the heat pump does:<br>• **`Hot Water`**: Heats only the domestic hot water (DHW) tank.<br>• **`Heating`**: Heats only the house (radiators / underfloor).<br>• **`Cooling`**: Chills the house water loop.<br>• **`Hot Water + Heating`** *(typical winter mode)*: Heats both; DHW tank takes priority via the 3-way valve when needed.<br>• **`Hot Water + Cooling`** *(typical summer mode)*: Heats DHW and cools the house. |
| 🟢 | **`Heating Setpoint`** | `R02` / `Reg 1192` | `R08..R09` (`20.0..50.0 °C`, step `0.5 °C`, factory `40.0 °C`) | Target **return water** temperature (`[Temp] Water - Inlet` `T01`) for space heating. Typical settings: **`24–32 °C`** for underfloor heating, **`35–48 °C`** for radiators. Lower = much lower electricity bills (better COP). If `Room Temp Control Enable` is ON, Home Assistant adjusts this automatically twice a day. |
| 🟢 | **`Hot Water Setpoint`** | `R01` / `Reg 1191` | `R06..R07` (`40.0..65.0 °C`, step `0.5 °C`, factory `55.0 °C`) | Target domestic hot water tank temperature (`[Temp] Water - Boiler` `T04`). Typical comfortable & economical setting: **`46–52 °C`**. Setting above `55 °C` significantly reduces efficiency and may require the electric backup heater in freezing weather. |
| 🟢 | **`Cooling Setpoint`** | `R03` / `Reg 1193` | `R10..R11` (`12.0..20.0 °C`, step `0.5 °C`, factory `12.0 °C`) | Target **return water** temperature (`T01`) in Cooling mode. **Condensation tip:** For fan-coil units with drip trays, `12–14 °C` is typical; for underfloor/ceiling cooling *without* condensation control, stay around **`18–20 °C`** so floors do not sweat! |
| 🟢 | **`Timer 1 (ON) Enable`** | `T01` / `Reg 1255` | `Off` / `On` (def. `Off`) | Enables the heat pump's built-in daily scheduled **power-ON** time (`Timer 1 (ON) Time`). *(Note: Disabled if `H02 = Slave` external thermostat control is used.)* |
| 🟢 | **`Timer 1 (ON) Time`** | `T02 + T05` / `Reg 1256 + 1259` | `00:00..23:59` (combines `Timer 1 (ON) Hour` + `Timer 1 (ON) Minute`) | Time of day when the heat pump automatically turns **ON** if `Timer 1 (ON) Enable` is enabled. Useful for cheap night/off-peak electricity tariffs. |
| 🟢 | **`Timer 2 (OFF) Enable`** | `T03` / `Reg 1257` | `Off` / `On` (def. `Off`) | Enables the heat pump's built-in daily scheduled **power-OFF** time (`Timer 2 (OFF) Time`). |
| 🟢 | **`Timer 2 (OFF) Time`** | `T04 + T06` / `Reg 1258 + 1260` | `00:00..23:59` (combines `Timer 2 (OFF) Hour` + `Timer 2 (OFF) Minute`) | Time of day when the heat pump automatically turns **OFF** if `Timer 2 (OFF) Enable` is enabled. |
| 🟢 | **`Fast Mute (8h)`** | — / `Reg 1074` | `Off` / `On` (def. `Off`) | **One-tap Quiet Mode for 8 hours.** Immediately limits the outdoor fan speed to `[Fan] Mute - F13 Mute Mode Fan Speed` (e.g., `450–600 rpm`) to reduce noise, then exits automatically after 8 hours. Turning this ON cancels any active `Mute Timer Enable` schedule. |
| 🟢 | **`Mute Timer Enable`** | `F10` / `Reg 1068` | `Off` / `On` (def. `Off`) | Enables a repeating **daily night quiet schedule** between `Mute Timer Start Time` and `Mute Timer End Time` (e.g., `22:00` to `06:00`). Start and end times must be different. *(Warning per manual: if a High/Low Pressure fault `E11`/`E12` happens during scheduled Quiet Mode, the controller disables `Mute Timer` until mains power is cycled.)* |
| 🟢 | **`Mute Timer Start Time`** | `F11` + `Reg 1261` / `Reg 1069 + 1261` | `00:00..23:59` (combines `Mute Timer Start Hour` + `Mute Timer Start Min`) | Time of day when daily Quiet Mode begins (inclusive). |
| 🟢 | **`Mute Timer End Time`** | `F12` + `Reg 1262` / `Reg 1070 + 1262` | `00:00..23:59` (combines `Mute Timer End Hour` + `Mute Timer End Min`) | Time of day when daily Quiet Mode ends (exclusive) and normal fan modulation resumes. |
| 🟢 | **`Electric Heater`** | `H14` / `Reg 1031` | `Off` / `On` (def. `Off`) | Manual **"Fast Heating" boost** for the auxiliary electric backup heater (`O09`). Only works when `[Temp] Heater - R12 Electric Heating Mode` is set to `Waterline` or `Water tank` (ignored when `R12 = Not used` or in Cooling mode). Uses direct electricity (COP = 1), so use only for rapid warm-up or emergencies. |
| 🟡 | **`Pump Running Mode`** | `P01` / `Reg 1167` | `Always On` (`0`), `With Compressor` (`1`, def.), `Interval` (`2`) | Controls when the main circulation water pump (`O02`) runs while `Power State = On`:<br>• **`Always On` (`Ordinary`)**: Pump runs continuously 24/7 whenever the unit is ON. Best if you have an external mixing manifold or want instant water-temp reading, but uses more standby pump electricity.<br>• **`With Compressor` (`Special`)**: Pump runs with the compressor (+ `P04` lead time before start & 2 min overrun after stop). Saves pump power, but stagnant water near the unit may cool slowly between cycles.<br>• **`Interval`** *(recommended for many hydronic systems)*: Runs with compressor **and** wakes up periodically during standby (runs for `Pump Running Duration` every `Pump Running Interval`) so the unit can accurately sense true house water temperature and prevent outdoor pipe freezing. |
| 🟡 | **`Pump Running Interval`** | `P02` / `Reg 1168` | `0..120 min` (def. `30 min`) | Only used when `Pump Running Mode = Interval`. How long the circulation pump stays **OFF** between standby circulation pulses (e.g., `30 min`). |
| 🟡 | **`Pump Running Duration`** | `P03` / `Reg 1169` | `0..30 min` (def. `3 min`) | Only used when `Pump Running Mode = Interval`. How long the circulation pump runs **ON** during each standby pulse to refresh water past inlet sensor `T01` (typically `3–5 min`). |
| 🟢 | **`Room Temp Control Enable`** | *Local (HA)* | `Off` / `On` (def. `Off`) | Enables automatic twice-daily **Adaptive Room Temperature Control** (see Section 2). Stored locally in Home Assistant (**0 EEPROM writes**). Only adjusts `Heating Setpoint` when `Power State = On` and `Operating Mode` is `Heating` or `Hot Water + Heating` (does nothing in Cooling or Hot Water only). |
| 🟢 | **`Room Target Setpoint`** | *Local (HA)* | `15.0..28.0 °C` (step `0.1 °C`, def. `21.5 °C`) | Your desired **indoor living-room temperature** when `Room Temp Control Enable` is ON. Just enter what feels comfortable (e.g., `21.5 °C`) — the integration slowly nudges `Heating Setpoint` up or down until your house holds this temperature. |
| 🟢 | **`Aux Heater Hot Water Only`** | *Local (HA)* | `Off` / `On` (def. `Off`) | **Workaround for broken stock Disinfection (`G01..G04`):** On PC8002 firmware, built-in disinfection can trigger `[Output] (9) Aux Electric Heater` (`O09`) even when `R12 = Not used` without reliably switching/holding DHW-only mode (e.g., while in `Heating`). Enabling this toggle automatically switches `Operating Mode` (`Reg 1012`) to **`Hot Water`** whenever `O09` turns ON (keeping the 3-way valve directed to the DHW tank) and restores the previous mode once `O09` turns OFF. **Requires `[Temp] Heater - R12 Electric Heating Mode` (`Reg 1202`) = `0` (`Not used`)** — if `R12` is `Waterline` or `Water tank`, the guard stays inactive (and restores any active override). The previous mode is atomically persisted to HA `.storage` **before** switching and kept until the heat pump confirms restore, so sudden restarts never leave the unit stuck in `Hot Water`. Includes rapid-cycling EEPROM protection. |

---

## 2. Adaptive Room Temperature Control (`[Room]` — Local, 0 EEPROM Writes)

Because the Nordline N8A has no built-in indoor room thermostat (it only watches water temperature), this integration includes a gentle, EEPROM-safe **Discrete Integral (`I`)** room controller. At two scheduled times per day, it compares your `Room Target Setpoint` against the **6-hour rolling average** of your chosen indoor sensor and gently shifts `Heating Setpoint` (`Reg 1192`) by at most `±3.0 °C` per adjustment (rounded to `0.5 °C` steps, skipped if change `< 0.25 °C` to save EEPROM writes).

| Safety | Home Assistant Entity Name | Type / Default | What It Means & How to Set It |
| :---: | :--- | :--- | :--- |
| 🟢 | **`[Room] Sensor - Indoor Temp Entity`** | Select (def. `None`) | Pick any existing Home Assistant indoor temperature sensor (e.g. living room Zigbee/BLE thermometer). Avoid sensors in direct sunlight, near fireplaces, or next to open windows. |
| 🟢 | **`[Room] Control - Integral Gain (I / Step)`** | Number `0.1..10.0` (def. `1.0`) | Controls how strongly `Heating Setpoint` reacts to a `1 °C` room temperature error at each scheduled check (`ΔWater = (Target − 6h Avg) × Gain`):<br>• **`1.0` (recommended start)** for underfloor heating (slow, heavy slab — avoids overshooting).<br>• **`1.5 – 2.5`** for faster-responding radiator homes.<br>• If room temperature swings too warm then too cold, **lower** this value. If it takes days to reach target, **raise** it slightly. |
| 🟢 | **`[Room] Schedule - Adjust Time 1`** | Time (def. `01:00`) | First daily evaluation time (default `01:00`). Uses the previous 6 hours of indoor readings. |
| 🟢 | **`[Room] Schedule - Adjust Time 2`** | Time (def. `13:00`) | Second daily evaluation time (default `13:00`). Spacing the two times ~12 hours apart gives your house plenty of time to respond to each adjustment. |
| 🟢 | **`[Room] Temp - Indoor 6h Average`** | Sensor (`°C`) | Read-only 6-hour time-weighted rolling average of your selected indoor sensor. Check its attributes to see `preview_heating_setpoint` (what the next scheduled step would write) and `window_coverage_minutes`. |
| 🟢 | **`[Room] Status - Room Control Status`** | Diagnostic Sensor | Human-readable result of the last scheduled check (e.g., `Adjusted: 29.0 -> 29.5°C`, `Skipped (deadband)`, `Skipped (mode is Hot Water)`, or `Idle (disabled)`). |

---

## 3. How to Read Live Sensors (`Sensors` & `Diagnostic` Cards)

All sensors below are **read-only** live telemetry broadcast by the heat pump every ~1 second. Knowing what **healthy values** look like helps you verify your heat pump is running efficiently and catch problems (like a clogged strainer or low refrigerant) early.

### 3.1 Water & Outdoor Temperatures (`[Temp]`)

| Home Assistant Entity Name | Manual ID / Reg | What It Measures | What Normal / Healthy Readings Look Like |
| :--- | :--- | :--- | :--- |
| **`[Temp] Water - Inlet`** | `T01` / `Reg 2045` | Temperature of water **returning from the house** into the heat pump (NTC 5 kΩ). **This is the sensor that controls Heating (`R02`) and Cooling (`R03`) start/stop!** | During heating, stays near `Heating Setpoint` (cycling between `R02 − R04` and `R02 + R05`). |
| **`[Temp] Water - Outlet`** | `T02` / `Reg 2046` | Temperature of water **leaving the heat pump** toward the house (NTC 5 kΩ). Also guards against freezing (`A01`). | During steady heating, **`Outlet − Inlet` (`ΔT`) should be ~`3–6 °C`** (cooling: `Outlet` is `3–5 °C` *colder* than `Inlet`).<br>• **`ΔT > 8–10 °C`:** Water flow is too low — check/clean the Y-strainer filter, bleed air, or raise pump speed!<br>• **`ΔT < 2 °C`** (while compressor is running hard): Bypass valve may be too wide open or flow is excessive. |
| **`[Temp] Water - Boiler`** | `T04` / `Reg 2048` | Temperature inside the Domestic Hot Water (DHW) storage tank (NTC 10 kΩ). Controls `Hot Water Setpoint` (`R01`). | Cycles between `R01 − R04` and `R01 + R05`. *(If you do not have a DHW tank sensor wired, this may read an unused/fault value.)* |
| **`[Temp] System - Ambient`** | `T07` / `Reg 2051` | Outdoor air temperature measured at the back of the outdoor unit (NTC 5 kΩ). Used for antifreeze, defrost curve (`D07/D08`), low-ambient stop (`A04`), and electric heater staging (`R14/R16`). | Should match outdoor weather within ~`±1–2 °C`. If it reads several degrees too cold while running, check for cold exhaust air recirculating behind the unit. |

### 3.2 Refrigeration Cycle & Electronics Temperatures (`[Temp]`)

| Home Assistant Entity Name | Manual ID / Reg | What It Measures | What Normal / Healthy Readings Look Like |
| :--- | :--- | :--- | :--- |
| **`[Temp] Refrig - Discharge`** | `T03` / `Reg 2047` | Hot refrigerant gas temperature right after the compressor (NTC 50 kΩ). | Typically **`55–85 °C`** during heating/DHW (higher when making hot water in freezing weather). Above `90 °C` the EEV opens extra steps to cool it; above `A05` (`110 °C`) the unit trips `P182`. |
| **`[Temp] Refrig - Suction`** | `T05` / `Reg 2049` | Cool refrigerant gas temperature returning into the compressor (NTC 5 kΩ). Used to calculate suction superheat (`T14`). | Typically **`3–8 °C` colder than outdoor ambient** in heating (e.g., `-5 °C` to `+8 °C` depending on weather). |
| **`[Temp] Refrig - Evaporator`** | `T06` / `Reg 2050` | Temperature of the outdoor finned coil (NTC 5 kΩ). Used to decide when defrosting is finished (`D01`). | Usually **`4–10 °C` below outdoor ambient** during heating. Frost builds up when this drops below `0 °C`; during defrost it climbs quickly to `D01` (`13–15 °C`) to melt ice. |
| **`[Temp] Refrig - Superheat Suction`** | `T14` / `Reg 2058` | Calculated difference between `Suction Temp` (`T05`) and refrigerant boiling point at `Suction Pressure` (`T08`). Tells you if all liquid refrigerant boiled cleanly into gas before entering the compressor. | **Steady heating/cooling: ~`3.0–7.0 °C`** (tracks target `E02` / `E11`).<br>• Near `0 °C` or negative for long periods = risk of liquid flooding compressor.<br>• Persistently `> 12–15 °C` with EEV wide open = possible low refrigerant charge or clogged coil. |
| **`[Temp] Refrig - Superheat Discharge`** | `T15` / `Reg 2059` | Calculated safety margin of hot gas above condensation temperature (`T03` minus condensing temp at `T09`). | Healthy: **`≥ 15–35 °C`**. If it drops `< 10 °C`, firmware automatically closes the EEV (`-8 steps/30s`) to prevent liquid slugging. |
| **`[Temp] System - Inverter`** | `T21` / `Reg 2065` | Internal temperature of the inverter drive power electronics (IPM/IGBT). | Typically **`30–65 °C`** under load. Values approaching `75–85 °C` indicate poor airflow over the inverter heatsink or heavy overload (`F13`/`F20`/`F26`). |
| **`[Temp] System - Module Protection`** | `T16` / `Reg 2060` | Inverter module thermal protection limit / heatsink protection value reported by the drive board. | Reference threshold (typically around `80–90 °C`); compare against `[Temp] System - Inverter` (`T21`) to see thermal headroom. |

### 3.3 Refrigerant Pressures (`[Pressure]`)

| Home Assistant Entity Name | Manual ID / Reg | What It Measures | What Normal / Healthy Readings Look Like |
| :--- | :--- | :--- | :--- |
| **`[Pressure] Refrig - Suction Pressure`** | `T08` / `Reg 2052` | Low-side refrigerant pressure entering the compressor (`0–20 bar`, R410A). Controls fan speed in heating (`F03/F04`), defrost (`D05/D06`), and antifreeze (`A02`). | **Standby (off):** Equalizes with Discharge Pressure (typically `7–14 bar` depending on outdoor temp).<br>**Running in heating (R410A):** Roughly **`3.5–9.0 bar`** (lower in freezing weather, higher in mild weather). Below `~2.5 bar` can trigger defrost or low-pressure protection (`E12`). |
| **`[Pressure] Refrig - Discharge Pressure`** | `T09` / `Reg 2053` | High-side refrigerant pressure leaving the compressor (`0–50 bar`, R410A). Controls fan speed in cooling (`F07/F08`) and defrost exit (`D02`). | **Running in heating (R410A):** Typically **`16–34 bar`** (corresponds to water temperature: `~20 bar` at `33 °C` water, `~30 bar` at `50 °C` DHW). Approaching `~40–42 bar` trips the High Pressure switch (`S01` / `E11`). |

### 3.4 Electrical & Power Monitoring (`[Electrical]`)

| Home Assistant Entity Name | Manual ID / Reg | What It Measures | What Normal / Healthy Readings Look Like |
| :--- | :--- | :--- | :--- |
| **`[Electrical] AC - Input Voltage`** | `T17` / `Reg 2061` | Mains AC supply voltage reaching the inverter board (`V`). | Normal European mains: **`220–240 V`** (manual tolerance ~`207–253 V`). Severe dips/spikes trigger `F07`/`F08`. |
| **`[Electrical] AC - Input Current`** | `T18` / `Reg 2062` | Total AC current drawn by the inverter (`A`). | Roughly **`0 A`** in standby; **`3–14 A`** during running depending on model size and compressor Hz. Approximate electrical power is `Voltage × Current` (with `H13` PFC enabled, power factor is close to `~0.95–0.99`). |
| **`[Electrical] Comp - Compressor Current`** | `T19` / `Reg 2063` | Output U/V/W phase current fed to the compressor motor (`A`). | Tracks compressor frequency and pressure load (typically **`3–15 A`** under load). Spikes trigger `E051`/`F21`. |
| **`[Electrical] DC - Bus Voltage`** | `T20` / `Reg 2064` | Internal high-voltage DC rail inside the inverter (`V`). | Per manual (`econset.pdf` p. 29): healthy **`300–500 V DC`** (typically `~310–330 V` idle, `~360–400 V` with PFC active under load). Outside range triggers `F05`/`F06`. |

### 3.5 Compressor, Fan, EEV & Integration Status (`[System]`, `[Fan]`, `[EEV]`)

| Home Assistant Entity Name | Manual ID / Reg | What It Measures | How to Read It |
| :--- | :--- | :--- | :--- |
| **`[System] Status - Power ON/OFF`** | — / `Reg 2011` | Live ON/OFF operational state broadcast by the main board (`0` = Off, `1` = On). | Matches `Power State` once the board acknowledges a change. |
| **`[System] Status - Status`** | — / `Reg 2034` *(raw word)* | Raw internal operating/switch status word from Broadcast Part A. | Diagnostic integer value from the controller; for human-readable equipment states, use the `[Output]` and `[Alarm]` sensors below. |
| **`[System] Status - Freq Set`** | `T10` / `Reg 2054` | Compressor inverter frequency (`Hz`). *(Note: Between the main PCB and manual `T10/T11`, `Reg 2054` and `Reg 2055` carry the target vs actual compressor Hz — compare both together.)* | `0 Hz` = compressor stopped. Running range is `H09..H10` (typically **`30–80 Hz`**; `D11 = 70 Hz` during defrost). Smooth, steady lower Hz (`30–50 Hz`) gives the highest seasonal efficiency! |
| **`[System] Status - Freq Actual`** | `T11` / `Reg 2055` | Live compressor inverter frequency (`Hz`). | Tracks `Freq Set` closely during steady operation (ramps gradually on startup/shutdown). |
| **`[Fan] Motor - Speed`** | `T12` / `Reg 2056` | Live measured rotation speed of the outdoor DC fan (`rpm`). | `0 rpm` in standby and during defrost. In normal heating/cooling: **`300–850 rpm`** (capped at `F13` during Quiet Mode). |
| **`[Fan] Motor - Speed Set`** | `T22` / `Reg 2067` | Fan speed requested by the controller (`rpm`). | Should closely match `[Fan] Motor - Speed`. If `Speed Set > 300 rpm` while `Speed = 0 rpm`, the fan motor may be jammed with ice or faulty (`F031`). |
| **`[EEV] Valve - Steps`** | `O14` / `Reg 2020` | Current opening of the Electronic Expansion Valve (`0..500 steps`). | `0` = fully closed (after 2-min shutdown purge); `480` = wide open (during defrost `E10` or shutdown purge). Normal running: typically **`120–380 steps`**, smoothly adjusting every 15 seconds above floor `E09`. |
| **`[System] Daily EEPROM Writes`** | *Diagnostic (HA)* | Counts how many heat pump register writes Home Assistant sent today (resets at midnight). | Keep **`≤ 10–20/day`** for multi-decade EEPROM life. If this climbs rapidly, check your HA automations! |
| **`[System] LCD Bus Control Status`** | *Diagnostic (HA)* | Shows who currently acts as Slave 1 on the RS-485 bus. | • **`Physical LCD Wall Unit Active`**: Passive sniffing mode (original wall screen is connected and answering).<br>• **`Emulated (HA Responder)`**: No wall screen detected for 10s, so Home Assistant automatically took over full read/write control. |
| **`[System] Status - Aux Heater Mode Guard`** | *Diagnostic (HA)* | Live state of the `Aux Heater Hot Water Only` guard (`O09` monitor & crash-recovery restore; requires `R12 = Not used`). | Shows whether monitoring is idle/inactive/active/restoring or recovering after a restart. Attributes expose `r12_mode`, `r12_not_used`, `saved_previous_mode`, `override_active`, `restore_pending`, `aux_heater_on`, and `cooldown_active`. |
| **`[System] Efficiency - Estimated COP`** | *Calculated (HA)* | Live estimated Coefficient of Performance (`Thermal Output / Electrical Input`). | Reports `0.0` when idle or defrosting. Configurable via **`[COP] Config - Water Flow Rate`** (heating/cooling, default **`11.7 L/min`**), **`[COP] Config - Hot Water Flow Rate`** (DHW when `O13` 3-way valve is active, default **`18.33 L/min`**; `1.0..50.0 L/min`, step `0.01`), and **`[COP] Config - Water Delta-T Calibration`** (`-5.0..+5.0 °C`, step `0.05`, default **`0.0 °C`** — added to `T02 − T01` in heating/DHW and subtracted from `T01 − T02` in cooling to zero out static NTC probe offset; `0` EEPROM writes). Electrical loads use calibrated defaults (`19 W` pump, `75 W` basepan strip, `45 W` crankcase strip, `3000 W` aux heater, `11 W` PCB). |
| **`[System] Power - Estimated Thermal Output`** | *Calculated (HA)* | Estimated heat delivered to water (`Flow (L/min) × 69.77 × ΔT`, `W`). | `0 W` during idle or defrost. Read live `m³/h` from your circulation pump display (`m³/h × 16.67 = L/min`) during Space Heating and DHW and set `[COP] Config - Water Flow Rate` and `[COP] Config - Hot Water Flow Rate`. If `T02` reads slightly higher than `T01` during idle circulation (e.g., `+0.2 °C`), enter `-0.2 °C` in `[COP] Config - Water Delta-T Calibration`. |
| **`[System] Power - Estimated Electrical Input`** | *Calculated (HA)* | Estimated total electrical draw (`W`): inverter (`[Electrical] AC - Input Voltage × AC - Input Current × 0.98 + 150 W` when running) + DC fan + PCB (`11 W`) + water pump (`O02`, `19 W`) + basepan heat strip (`O06`, `75 W`) + crankcase heat strip (`O07`, `45 W`) + aux heater (`O09`, `3000 W`). | Uses live `[Electrical] AC - Input Voltage` (`T17`) directly. Check entity attributes for the live per-component Watt breakdown (`inverter_w`, `fan_w`, `water_pump_w`, `basepan_heat_strip_w`, `crankcase_heat_strip_w`, `aux_heater_w`, `pcb_standby_w`). |

### 3.6 Active Equipment Relays (`[Output]`)

Binary sensors (`On` / `Off`) showing which physical 230 V relays (`RO01..RO13`, `Reg 2019`) the heat pump board has switched ON right now:

| Home Assistant Entity Name | Manual ID / Terminal | What It Means When `On` |
| :--- | :--- | :--- |
| **`[Output] (1) Compressor`** | `O01` / `RO01` | Compressor inverter is commanded to run. |
| **`[Output] (2) Water Pump`** | `O02` / `RO02` | Primary heating/cooling water circulation pump is running. |
| **`[Output] (3) 4-way Valve`** | `O03` / `RO03` | Refrigerant reversing valve is energized (switches between Heating and Cooling/Defrost according to polarity `H04`). |
| **`[Output] (4) Fan Motor`** | `O04` / `RO04` | Outdoor fan relay is enabled. |
| **`[Output] (6) Antifreeze Heat Strip`** | `O06` / `RO06` | Basepan / drain-tray antifreeze heating cable is ON (prevents defrost meltwater from freezing solid in the bottom pan). |
| **`[Output] (7) Crankcase Heat Strip`** | `O07` / `RO07` | Compressor crankcase oil preheater belt is ON in cold weather (keeps refrigerant out of compressor oil before startup). |
| **`[Output] (8) Spray Valve`** | `O08` / `RO08` | Vapor-injection / condenser cooling spray valve is open (in Cooling when outdoor temp `>= A06`). |
| **`[Output] (9) Aux Electric Heater`** | `O09` / `RO09` | Auxiliary electric backup heater (3 kW / waterline or tank heater) is actively drawing grid power! |
| **`[Output] (11) Alarm Output`** | `O11` / `RO11` | **Fault present (`Problem`)!** General alarm relay is triggered — check `[Alarm] Detail - Code` and Section 5. |
| **`[Output] (12) Hot Water Pump`** | `O12` / `RO12` | Secondary DHW tank circulation pump is running (if installed). |
| **`[Output] (13) 3-way Valve`** | `O13` / `RO13` | 3-way diverting valve is energized (switches water flow between Space Heating and DHW Boiler according to polarity `H05`). |

### 3.7 Safety Switches & Active Fault Code (`[Alarm]`)

Diagnostic binary sensors monitoring the physical safety switches (`S01..S07`, `Reg 2034`) and active fault code (`Reg 2085`):

| Home Assistant Entity Name | Manual ID / Terminal | Normal State | What It Means If Active (`Problem` / `On`) |
| :--- | :--- | :--- | :--- |
| **`[Alarm] S01 High Pressure`** | `S01` / `AI/DI 23` | `OK` (`Off`) | High-pressure cutout switch opened (`E11`). Check water circulation, dirty filter, air in pipes, or closed zone valves! |
| **`[Alarm] S02 Low Pressure`** | `S02` / `AI/DI 24` | `OK` (`Off`) | Low-pressure cutout switch opened (`E12`). Possible iced-up outdoor coil, blocked fan, or refrigerant leak. *(Masked during defrost.)* |
| **`[Alarm] S03 Water Flow`** | `S03` / `AI/DI 25` | `OK` (`Off`) | Water flow switch sees insufficient flow (`E032`). Check pump, system pressure (`~1.5 bar`), bleed air, and clean the Y-strainer! |
| **`[Alarm] S04 Emergency Switch`** | `S04` / `AI/DI 26` | `OK` (`Off`) | External emergency stop / Remote ON-OFF dry contact is open (unit halted). Used by external room thermostats or HDO/grid ripple-control relays. |
| **`[Alarm] S05 Mode Switch`** | `S05` / `AI/DI 27` | `Off` (Heating) | External wired Heat/Cool mode dry contact state (only active when `H02 = Slave`): `Off` = Heating, `On` = Cooling. |
| **`[Alarm] S07 Heater Overload`** | `S07` / `AI/DI 29` | `OK` (`Off`) | Thermal overload safety thermostat on the electric backup heater tripped (`E04`). Often caused by low water flow or air pocket in the heater tube. |
| **`[Alarm] Detail - Code`** | — / `Reg 2085` | `0` (No fault) | Numeric fault/protection code reported by the controller. See [Section 5](#5-troubleshooting-reading-fault--alarm-codes-alarm-detail---code) for the complete lookup table! |

---

## 4. Advanced Configuration Registers (`Configuration` Card)

All 88 advanced configuration parameters appear under the **Configuration** card in Home Assistant, grouped alphabetically by `[Group]`.

### 4.1 `[Temp]` — Hysteresis, Limits, Backup Heater & Outdoor Compensation (`R04..R22`)

*(Note: Primary setpoints `R01`, `R02`, `R03` are on the main Controls card — see [Section 1](#1-everyday-controls-controls-card).)*

| Safety | Home Assistant Entity Name | ID / Reg | Range (Factory / N8A) | What It Means & How to Set It |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Temp] Diff - R04 Power-on Return Diff`** | `R04` / `1194` | `0.5..10.0 °C` (def. `2.0–5.0`, N8A `3.0 °C`) | **Start hysteresis (deadband below target).** In Heating/DHW, the compressor starts when `T01` (or `T04`) drops below `Setpoint − R04`. In Cooling, starts when `T01 > Setpoint + R04`.<br>• **Too small (`< 1.5 °C`):** Frequent short on/off cycles (wears compressor).<br>• **Recommended:** **`2.0–3.0 °C`** for smooth, long cycles with steady comfort. |
| 🟡 | **`[Temp] Diff - R05 Standby Temp Diff`** | `R05` / `1195` | `0.0..10.0 °C` (def. `2.0–5.0`, N8A `3.0 °C`) | **Stop hysteresis (overshoot past target).** In Heating/DHW, the compressor stops when `T01` (or `T04`) rises to `Setpoint + R05`. In Cooling, stops when `T01 <= Setpoint − R05`.<br>• **Recommended:** **`2.0–3.0 °C`**. *(Total swing width is `R04 + R05`, e.g., `3 + 3 = 6 °C`.)* |
| 🟡 | **`[Temp] Limit - R06 Min Hot Water Setpoint`** | `R06` / `1196` | `40.0..R07` (def. `40.0 °C`) | Lower guardrail for `Hot Water Setpoint` (`R01`). Prevents accidentally setting DHW too cold. |
| 🟡 | **`[Temp] Limit - R07 Max Hot Water Setpoint`** | `R07` / `1197` | `R06..65.0 °C` (def. `65.0 °C`) | Upper guardrail for `Hot Water Setpoint` (`R01`). You can lower this (e.g., `55 °C`) to prevent scalding or inefficient over-heating. |
| 🟡 | **`[Temp] Limit - R08 Min Heating Setpoint`** | `R08` / `1198` | `20.0..30.0 °C` (def. `30.0`, N8A `20.0 °C`) | Lower guardrail for `Heating Setpoint` (`R02`). For low-energy homes with underfloor heating, keep at **`20.0 °C`** so mild spring/autumn heating works cleanly. |
| 🟡 | **`[Temp] Limit - R09 Max Heating Setpoint`** | `R09` / `1199` | `30.0..60.0 °C` (def. `50.0 °C`) | Upper guardrail for `Heating Setpoint` (`R02`). **Floor-heating safety tip:** Lower to **`38–42 °C`** if you have wooden/laminate underfloor heating to protect floors from accidental high setpoints! |
| 🟡 | **`[Temp] Limit - R10 Min Cooling Setpoint`** | `R10` / `1200` | `8.0..20.0 °C` (def. `12.0 °C`) | Lower guardrail for `Cooling Setpoint` (`R03`). For radiant floor cooling, raising this to **`18.0 °C`** protects against condensation. |
| 🟡 | **`[Temp] Limit - R11 Max Cooling Setpoint`** | `R11` / `1201` | `20.0..30.0 °C` (def. `20.0 °C`) | Upper guardrail for `Cooling Setpoint` (`R03`). |
| 🟡 | **`[Temp] Heater - R12 Electric Heating Mode`** | `R12` / `1202` | `Not used` (`0`, def.), `Waterline` (`1`), `Water tank` (`2`) | Tells the heat pump where your optional electric backup heater (`O09`) is physically installed:<br>• **`Not used`**: Disables both automatic heater staging and manual `Electric Heater` (`H14`).<br>• **`Waterline`**: Inline heater in the space-heating pipe.<br>• **`Water tank`**: Immersion heater inside the DHW boiler tank. |
| 🟡 | **`[Temp] Heater - R13 Electric-heater Start Diff`** | `R13` / `1203` | `0.5..10.0 °C` (def. `5.0 °C`) | Electric heater only engages automatically if water/tank temperature is at least **`R13` colder than the setpoint** (`T < Setpoint − R13`). Larger value = heater turns on less often (saves money). |
| 🟡 | **`[Temp] Heater - R14 Electric-heater Start AT`** | `R14` / `1204` | `-10.0..30.0 °C` (def. `2.0 °C`, CZ `5.0 °C`) | **Outdoor temperature cutoff for automatic electric backup.** Above `R14`, the backup heater is locked out (compressor works alone). Below `R14`, the heater may assist after delay `R15`. Lower this (e.g., `-2.0 °C` or `-5.0 °C`) if your heat pump handles chilly days easily without expensive resistive heat. |
| 🟡 | **`[Temp] Heater - R15 Delay of Electric-heater`** | `R15` / `1205` | `0..60 min` (def. `30`, N8A `45 min`) | When outdoor temp is between `R16` and `R14`, how many minutes the compressor tries heating alone before turning ON the electric backup heater. Higher (`45–60 min`) gives the heat pump more time and saves electricity. |
| 🟡 | **`[Temp] Heater - R16 Electric-heater Instant Start AT`** | `R16` / `1206` | `-30.0..20.0 °C` (def. `-5.0 °C`, CZ `2.0 °C`) | **Deep-freeze instant backup threshold.** When outdoor temp drops below `R16` (e.g., `-5 °C` or `-10 °C`), the electric heater can start immediately (`0 min` delay) whenever `T < Setpoint − R13`. |
| 🟡 | **`[Temp] Curve - R17 Compensation-ON Low AT`** | `R17` / `1207` | `R18..0.0 °C` (def. `0.0 °C`) | **Outdoor Compensation / Envelope Rollback (Cold End — Start Temp).** See the important note right below this table! |
| 🟡 | **`[Temp] Curve - R18 Compensation-OFF Low AT`** | `R18` / `1208` | `-30.0..R17` (def. `-15.0 °C`) | Cold outdoor temperature at which the Low-AT compensation ramp finishes. |
| 🟡 | **`[Temp] Curve - R19 Low-AT Max-Compensation Target`** | `R19` / `1209` | `20.0..60.0 °C` (def. `45.0 °C`) | Maximum water temperature ceiling reached at outdoor temp `R18`. |
| 🟡 | **`[Temp] Curve - R20 Compensation-ON High AT`** | `R20` / `1210` | `10.0..R21` (def. `55.0 °C`) | **Outdoor Compensation (Hot End — Start Temp).** Ambient temp where high-ambient rollback starts (at `55.0 °C` it is effectively inactive in normal European climates). |
| 🟡 | **`[Temp] Curve - R21 Compensation-OFF High AT`** | `R21` / `1211` | `R20..60.0 °C` (def. `55.0 °C`) | Ambient temp where the High-AT compensation ramp finishes. |
| 🟡 | **`[Temp] Curve - R22 High-AT Max-Compensation Target`** | `R22` / `1212` | `20.0..60.0 °C` (def. `45.0 °C`) | Target water ceiling reached at outdoor temp `R21`. |

> **Important Note on `R17..R22` (Nordline N8A vs. Generic Manuals):**
> Some OEM manuals (`IAW2-0620_1.pdf`) describe `R17..R22` as an "Outdoor Reset (ODR)" curve. However, on **Nordline N8A firmware (`PC8002`, `H11 = 17`)**, `R17..R22` has been verified to act as a **Compressor Protection Ceiling (Rollback)**, *not* a classic weather-curve booster:
> - It **does NOT boost** a low floor-heating setpoint (e.g., `R02 = 26.5 °C < 45.0 °C`) upward when it freezes outside.
> - Instead, when outdoor temperature drops from `R17` (`0 °C`) down to `R18` (`-15 °C`), any target *above* `R19` (`45 °C`, such as `Hot Water Setpoint = 55 °C` or high-temp radiators `50 °C`) is gradually **capped down toward `45 °C`** so the compressor does not trip on high discharge temperature (`P182`) or high pressure (`E11`).
> - For automatic room-driven heating adjustment on the N8A, use **Adaptive Room Temperature Control** (Section 2) and keep `R17..R22` at factory defaults!

---

### 4.2 `[Pump]` — Circulation Pump Lead Time & Manual Air Bleed (`P04..P05`)

*(Note: `P01` Pump Running Mode, `P02` Interval, and `P03` Duration are on the main Controls card — see [Section 1](#1-everyday-controls-controls-card).)*

| Safety | Home Assistant Entity Name | ID / Reg | Range (Factory / N8A) | What It Means & How to Set It |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Pump] Timing - P04 Pump Advanced Start Time`** | `P04` / `1170` | `0..30 min` (def. `1`, N8A `3 min`) | How many minutes the water pump (`O02`) starts **before** the compressor (`O01`) is allowed to start. The controller checks the water flow switch (`S03`) for 10 continuous seconds starting at `P04 − 10s`. Keep at **`1–3 min`** so water flow stabilizes and avoids nuisance `E032` flow alarms. *(After compressor stops, the pump always runs 2 extra minutes automatically.)* |
| 🟢 | **`[Pump] Manual - P05 Pump Manual-control`** | `P05` / `1171` | `Off` / `On` (def. `Off`) | **Manual water pump override.** Turns the circulation pump ON even while the heat pump `Power State` is `Off`. Super useful when **bleeding air** out of pipes/radiators or testing the flow switch! Remember to switch it back `Off` when done. |

---

### 4.3 `[Disinf]` — Hot Water Tank Anti-Legionella Disinfection (`G01..G04`)

Periodically superheats your domestic hot water tank (`T04`) to kill *Legionella* bacteria. *(Note: To reach `65–70 °C`, the unit typically needs an electric backup heater, as R410A compressors alone usually top out around `~55–60 °C`.)*

> **PC8002 Disinfection Quirk & Workaround:** On stock PC8002 firmware, the built-in disinfection function does not work reliably on its own — it can activate `[Output] (9) Aux Electric Heater` (`O09`) even when `R12 = Not used` without properly switching/holding DHW-only (`Hot Water`) mode while in `Heating` or `Hot Water + Heating`. Set **`R12 Electric Heating Mode` = `Not used`** and enable **`Aux Heater Hot Water Only`** (Section 1) so Home Assistant automatically switches `Operating Mode` to `Hot Water` while `O09` is active and safely restores your previous mode afterward.

| Safety | Home Assistant Entity Name | ID / Reg | Range (Factory / N8A) | What It Means & How to Set It |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Disinf] Target - G01 Disinfection Setpoint`** | `G01` / `1160` | `60.0..70.0 °C` (def. `70.0`, N8A `65.0 °C`) | Target DHW tank temperature during the thermal sterilization cycle. **`60–65 °C`** is typically sufficient to sanitize the tank while saving energy compared to `70 °C`. |
| 🟡 | **`[Disinf] Schedule - G02 Time of Duration`** | `G02` / `1161` | `0..60 min` (def. `0`, N8A `5 min`) | How many minutes the tank is held at `G01`. **Set to `0 min` to completely disable** automatic disinfection cycles. Typical active setting: **`5–15 min`**. |
| 🟡 | **`[Disinf] Schedule - G03 Start Time`** | `G03` / `1162` | `0..23 h` (def. `0`, N8A `1 h`) | Hour of the day (`0–23`) when the disinfection cycle starts (e.g., `1` = `01:00` at night so nobody is surprised by scalding hot water and off-peak tariffs apply). |
| 🟡 | **`[Disinf] Schedule - G04 Work Cycle`** | `G04` / `1163` | `1..30 Days` (def. `7`, N8A `30 Days`) | How often the disinfection cycle repeats (e.g., every `7` days weekly, or `14–30` days if your tank turnover is high). |

---

### 4.4 `[Fan]` — Outdoor Fan Curve, Quiet Speed & Motor Hardware (`F01..F09`, `F13..F15`)

*(Note: `F10` Mute Timer Enable, `F11/F12` Mute Timer Start/End, and `Fast Mute (8h)` are on the main Controls card — see [Section 1](#1-everyday-controls-controls-card). In normal operation, the outdoor fan starts 10 s before the compressor and stops 30 s after the compressor.)*

| Safety | Home Assistant Entity Name | ID / Reg | Range (Factory / N8A) | What It Means & How to Set It |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Fan] Heating - F01 Max Speed in Heating`** | `F01` / `1059` | `0..2000 rpm` (def. `1050`, N8A `800 rpm`) | Maximum outdoor fan speed in Heating/DHW mode (reached when suction pressure drops to `F03`). Slightly lowering this reduces peak wind noise, but too low causes heavy icing and poor efficiency! |
| 🟡 | **`[Fan] Heating - F02 Min Speed in Heating`** | `F02` / `1060` | `0..2000 rpm` (def. `300 rpm`) | Minimum outdoor fan speed in Heating/DHW mode (used in mild weather when suction pressure is high `>= F04`). Keep at `300 rpm`. |
| 🔴 | **`[Fan] Heating - F03 Suction LP for Heating`** | `F03` / `1061` | `0.0..20.0 bar` (def. `3.0–4.0 bar`) | Suction pressure (`T08`) at which the fan reaches **maximum speed (`F01`)** during Heating. Leave at factory value. |
| 🔴 | **`[Fan] Heating - F04 Suction HP for Heating`** | `F04` / `1062` | `0.0..20.0 bar` (def. `11.0 bar`) | Suction pressure (`T08`) at or above which the fan drops to **minimum speed (`F02`)** during Heating. Between `F03` and `F04`, fan speed scales smoothly. |
| 🟡 | **`[Fan] Cooling - F05 Max Speed in Cooling`** | `F05` / `1063` | `0..2000 rpm` (def. `1050`, N8A `550 rpm`) | Maximum outdoor fan speed in Cooling mode (reached when discharge pressure rises to `F07`). |
| 🟡 | **`[Fan] Cooling - F06 Min Speed in Cooling`** | `F06` / `1064` | `0..2000 rpm` (def. `300 rpm`) | Minimum outdoor fan speed in Cooling mode (used when discharge pressure is `<= F08`). |
| 🔴 | **`[Fan] Cooling - F07 Discharge HP for Cooling`** | `F07` / `1065` | `0.0..50.0 bar` (def. `33.0`, N8A `28.0 bar`) | Discharge pressure (`T09`) at which the fan reaches **maximum speed (`F05`)** during Cooling. Leave at factory value. |
| 🔴 | **`[Fan] Cooling - F08 Discharge LP for Cooling`** | `F08` / `1066` | `0.0..50.0 bar` (def. `15.0`, N8A `20.0 bar`) | Discharge pressure (`T09`) at or below which the fan slows to **minimum speed (`F06`)** during Cooling. |
| 🔴 | **`[Fan] Manual - F09 Manual Fan Speed`** | `F09` / `1067` | `0..2000 rpm` (def. `0 rpm`) | **Diagnostic override.** **`0` = Automatic (normal).** Any value `> 0` locks the fan to that fixed RPM and disables pressure modulation. Always return to `0` after testing! |
| 🟢 | **`[Fan] Mute - F13 Mute Mode Fan Speed`** | `F13` / `1071` | `300..1300 rpm` (def. `600`, N8A `450 rpm`) | **Quiet-mode speed cap.** Maximum fan speed allowed whenever `Fast Mute (8h)` or `Mute Timer Enable` is active. Lower (`400–500 rpm`) = quieter night operation, at a modest trade-off in heating capacity during deep freezes. |
| 🔴 | **`[Fan] Motor - F14 DC/EC Fan Rated Speed`** | `F14` / `1072` | `0..1300 rpm` (def. `600 rpm`) | Factory rated nominal speed of the installed DC/EC fan motor. **Do not change.** |
| 🔴 | **`[Fan] Motor - F15 Fan Motor Type`** | `F15` / `1073` | `AC` (`0`), `DC` (`1`, N8A def.), `2xDC` (`2`) | Matches the physical fan hardware inside your outdoor cabinet (`DC` = single DC inverter fan on Nordline N8A; `2xDC` = large dual-fan cabinets). **Do not change** or the fan will fail (`F031`/`F032`). |

---

### 4.5 `[Defrost]` — Winter Defrosting & Economic Sliding Curve (`D01..D11`)

In cold, humid winter air (`-5 °C` to `+5 °C`), frost naturally forms on the outdoor coil. The heat pump periodically reverses for a few minutes to melt the ice off cleanly.

| Safety | Home Assistant Entity Name | ID / Reg | Range (Factory / N8A) | What It Means & How to Set It |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Defrost] Exit - D01 Exit Defrost Temp`** | `D01` / `1101` | `1.0..40.0 °C` (def. `13.0`, N8A `15.0 °C`) | Defrost stops early (before `D04` expires) once **both** evaporator coil temperature (`T06`) reaches `>= D01` **and** discharge pressure (`T09`) reaches `>= D02`. If ice still remains at the bottom of the coil after defrosting, increasing `D01` slightly (`15–18 °C`) helps melt it completely. |
| 🟡 | **`[Defrost] Exit - D02 Exit Defrost Pressure`** | `D02` / `1102` | `1.0..25.0 bar` (def. `25.0 bar`) | Second defrost exit criterion: high-side pressure (`T09 >= D02`; `25.0 bar ≈ 41 °C` R410A condensing temp). Leave at `25.0 bar`. |
| 🟡 | **`[Defrost] Cycle - D03 Defrost Cycle`** | `D03` / `1103` | `1..90 min` (def. `45`, N8A `30 min`) | **Minimum heating runtime between two defrost cycles** once frosting pressure (`D05/D06`) is detected (and fallback interval if suction pressure sensor `PP2` fails). Typical: **`30–45 min`**. Too short wastes heat defrosting clean coils; too long lets heavy ice choke airflow. |
| 🟡 | **`[Defrost] Cycle - D04 Max Defrost Time`** | `D04` / `1104` | `1..20 min` (def. `8`, N8A `10 min`) | **Hard maximum duration** of a single defrost cycle. Even if `D01/D02` are not yet reached, defrost always ends after `D04` minutes and returns to heating. Typical: **`8–10 min`**. |
| 🟡 | **`[Defrost] Sliding - D05 Sliding High Point LP`** | `D05` / `1105` | `1.0..20.0 bar` (def. `5.3`, N8A `5.9 bar`) | Upper suction-pressure threshold of the smart defrost curve (at warm outdoor point `D07`). Higher value = starts frosting countdown earlier in damp ~`+2 °C` weather. *(5.3 bar ≈ `-12 °C` evaporating temp.)* |
| 🟡 | **`[Defrost] Sliding - D06 Sliding Low Point LP`** | `D06` / `1106` | `1.0..20.0 bar` (def. `2.8 bar`) | Lower suction-pressure threshold of the smart defrost curve (at frigid outdoor point `D08`). Keeps the unit from over-defrosting in dry `-15 °C` air! *(2.8 bar ≈ `-28 °C` evaporating temp.)* |
| 🟡 | **`[Defrost] Sliding - D07 Sliding High Point of AT`** | `D07` / `1107` | `-10.0..10.0 °C` (def. `2.0`, N8A `4.0 °C`) | High outdoor ambient anchor temperature paired with `D05`. |
| 🟡 | **`[Defrost] Sliding - D08 Sliding Low Point of AT`** | `D08` / `1108` | `-30.0..10.0 °C` (def. `-15.0 °C`) | Low outdoor ambient anchor temperature paired with `D06`. Between `D08` and `D07`, the controller smoothly interpolates the exact frosting trigger pressure. |
| 🟡 | **`[Defrost] Sliding - D09 Sliding Defrost`** | `D09` / `1109` | `Off` / `On` (def. `On`) | Enables the smart ambient-dependent ("economic") defrost curve (`D05..D08`). **Keep `On`!** When `Off`, defrost only checks fixed pressure `D05`. |
| 🟡 | **`[Defrost] Heater - D10 Electric Heater Defrost`** | `D10` / `1110` | `Off` / `On` (def. `Off`) | If `On` (and `R12` is enabled), forces the auxiliary electric backup heater (`O09`) ON during defrost so your water loop cools down less while defrosting. If `Off`, the heater keeps whatever state it had before defrost. |
| 🔴 | **`[Defrost] Comp - D11 Defrost Frequency`** | `D11` / `1111` | `0..90 Hz` (def. `70 Hz`) | Compressor speed during defrosting. Higher melts ice faster; leave at factory **`70 Hz`**. |

---

### 4.6 `[Protect]` — Antifreeze, Low-Ambient Stop & Safety Limits (`A01..A06`)

Protects the water heat exchanger from bursting in winter and prevents compressor overheating.

| Safety | Home Assistant Entity Name | ID / Reg | Range (Factory / N8A) | What It Means & How to Set It |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Protect] Antifreeze - A01 Antifreeze Temp`** | `A01` / `1040` | `-10.0..10.0 °C` (def. `5.0 °C`) | **Water freeze-protection trip point** on outlet sensor `T02`.<br>• In Cooling: trips `E19` if `T02 <= A01` (or `T08 <= A02`) for 10 s.<br>• In Heating/DHW: trips `E19` if `T02 <= T01 − 2 °C` AND `T02 <= A01`.<br>Compressor stops while the water pump keeps running. **Keep at `4.0–5.0 °C` for plain water!** Only lower below `0 °C` if the entire hydronic loop contains properly rated glycol antifreeze. |
| 🔴 | **`[Protect] Antifreeze - A02 Antifreeze Low Pressure`** | `A02` / `1041` | `0.0..10.0 bar` (def. `2.0 bar` / SIM `0.0`) | Refrigerant suction-pressure (`T08`) freeze-protection threshold in Cooling (checked 5 min after compressor start). Leave at factory value. |
| 🟡 | **`[Protect] Antifreeze - A03 Antifreeze Temp Difference`** | `A03` / `1042` | `0.0..10.0 °C` (def. `2.0 °C`) | Recovery hysteresis for `A01`. After an `E19` antifreeze stop, normal operation automatically resumes once `T02 >= A01 + A03` (e.g., `5.0 + 2.0 = 7.0 °C`). *(3 trips within 30 min lock out as `E171`.)* |
| 🟡 | **`[Protect] Limits - A04 Shutdown Ambient Temp`** | `A04` / `1043` | `-30.0..10.0 °C` (def. `-20.0 °C`) | **Extreme-cold compressor lockout.** If outdoor temperature (`T07`) drops below `A04`, the compressor shuts down safely (`TP` Low AT protection) and auto-restarts once `T07 > A04 + 2.0 °C`. The auxiliary electric heater and winter circulation pump remain allowed to keep your house warm! |
| 🔴 | **`[Protect] Limits - A05 Safe Discharge Temp`** | `A05` / `1044` | `80.0..130.0 °C` (def. `110.0 °C`) | Maximum allowed compressor discharge gas temperature (`T03`, monitored 5 min after start). Exceeding this stops the compressor (`P182`) until `T03` cools below `A05 − 25 °C` (`85 °C`). **Do not raise above factory `110 °C`!** |
| 🔴 | **`[Protect] Valve - A06 Spray Valve Open Temp`** | `A06` / `1045` | `10.0..50.0 °C` (def. `35.0 °C`) | In Cooling mode only, opens optional condenser spray valve (`O08`) when outdoor temp `T07 >= A06` and closes at `A06 − 2 °C`. Never used in Heating or Defrost. |

---

### 4.7 `[System]` — Power Memory, External Contacts, Valves & Inverter (`H01..H15`)

*(Note: `H14` Electric Heater manual switch is on the main Controls card — see [Section 1](#1-everyday-controls-controls-card).)*

| Safety | Home Assistant Entity Name | ID / Reg | Range / Options (Factory / N8A) | What It Means & How to Set It |
| :---: | :--- | :--- | :--- | :--- |
| 🟢 | **`[System] General - H01 Auto Start`** | `H01` / `1018` | `Off` (`No`) / `On` (`Yes`, def.) | **Power-outage memory.**<br>• **`On` (recommended):** After a mains power cut, the heat pump automatically restores whatever ON/OFF state it had before.<br>• **`Off`:** Always stays OFF after a power cut until turned on manually. |
| 🔴 | **`[System] Network - H02 Master/Slave Unit`** | `H02` / `1019` | `Master` (`0`, def.), `Slave` (`1`) | Selects how ON/OFF & Operating Mode are controlled:<br>• **`Master` (normal for Home Assistant / wall LCD):** Controlled by Home Assistant and the touchscreen.<br>• **`Slave` (external wired thermostat):** Water temperatures come from the display/HA, while ON/OFF and Heat/Cool switching are driven by wired contacts `S04`/`S05`.<br>⚠️ **CRITICAL HARDWARE WARNING (`IAW2-0620_1.pdf` p. 31):** External terminals `S04`/`S05` are strictly **voltage-free dry contacts only** — applying 24 V or 230 V destroys the `PC8002` board! |
| 🟡 | **`[System] Unit - H03 Temperature Unit`** | `H03` / `1020` | `°C` (`0`, def.), `°F` (`1`) | Temperature unit shown on the physical wall LCD (`°C` vs `°F`). **Keep `°C`** for this Home Assistant integration! |
| 🔴 | **`[System] Valve - H04 4-way Valve Polarity`** | `H04` / `1021` | `On-heating` (`0`, def.), `Off-heating` (`1`) | Electrical logic of the refrigerant 4-way reversing valve (`O03`). **Must match factory piping (`On-heating` on N8A).** Reversing this makes the unit cool when asked to heat! |
| 🔴 | **`[System] Valve - H05 3-way Valve Polarity`** | `H05` / `1022` | `On-heat water` (`0`), `Off-heat water` (`1`, N8A def.) | Electrical logic of the external 3-way diverting valve (`O13`) between Space Heating and DHW Boiler. Only change during initial plumbing commissioning if Heating and DHW ports are wired inverted. |
| 🔴 | **`[System] Inverter - H06 Frequency Control P Value`** | `H06` / `1023` | `1..100` (def. `5`) | Proportional (`P`) gain of the compressor inverter speed PID loop (dimensionless). Controls how aggressively Hz responds to inlet water error. **Leave at factory `5`.** |
| 🔴 | **`[System] Inverter - H07 Frequency Control I Value`** | `H07` / `1024` | `1..100` (def. `1`) | Integral (`I`) gain of the compressor inverter speed PID loop (dimensionless). **Leave at factory `1`.** |
| 🔴 | **`[System] Inverter - H08 Frequency Control D Value`** | `H08` / `1025` | `0..100` (def. `5`) | Derivative (`D`) gain of the compressor inverter speed PID loop (dimensionless). **Leave at factory `5`.** |
| 🔴 | **`[System] Inverter - H09 Min Compressor Frequency`** | `H09` / `1026` | `20..60 Hz` (def. `30 Hz`) | Lowest allowed running speed of the inverter compressor. **Do not lower below factory `30 Hz`** — running too slowly starves compressor bearings of oil! |
| 🟡 | **`[System] Inverter - H10 Max Compressor Frequency`** | `H10` / `1027` | `30..120 Hz` (def. `90`, N8A `80 Hz`) | Highest allowed running speed of the inverter compressor. **Never exceed the factory rating (`80–90 Hz`)!** Some experienced installers gently cap this (e.g., `65–75 Hz`) to reduce peak noise/electrical draw, knowing peak cold-weather output will be lower. |
| 🔴 | **`[System] Model - H11 Model Selection`** | `H11` / `1028` | `0..50` (N8A def. `17`) | Factory hardware/compressor lookup ID for the `PC8002` board (`17` on Nordline N8A). **NEVER change this** — wrong model ID causes immediate inverter mismatches or compressor damage! |
| 🔴 | **`[System] Inverter - H12 Manual Drive Frequency`** | `H12` / `1029` | `0..90 Hz` (def. `0 Hz`) | **Service test override.** **`0` = Automatic inverter PID (normal).** Any value `> 0` forces the compressor to run at that fixed frequency. Always keep at `0` for normal operation! |
| 🔴 | **`[System] Inverter - H13 PFC Function Enable`** | `H13` / `1030` | `Off` / `On` (def. `On`) | Enables active Power Factor Correction on the inverter input stage. **Keep `On`** for clean grid current and stable DC bus voltage. |
| 🔴 | **`[System] Network - H15 Unit Address`** | `H15` / `1032` | `1..247` (def. `1`) | RS-485 Modbus address of the unit (factory `1`). **Keep `1`** — changing this breaks communication with Home Assistant and the wall LCD! |

---

### 4.8 `[EEV]` — Electronic Expansion Valve Superheat & PID (`E01..E20`)

> 🔴 **Factory / Refrigeration Service Zone:** The Electronic Expansion Valve meters liquid refrigerant into the evaporator 4 times per minute to maintain exact suction superheat (`~4–6 °C`). Wrong settings can flood the compressor with liquid refrigerant (instant mechanical destruction) or starve it (overheating `P182`). **Normal homeowners should leave all `E01..E20` parameters at their factory values!**

| Safety | Home Assistant Entity Name | ID / Reg | Range (Factory / N8A) | Technical Meaning (Reference) |
| :---: | :--- | :--- | :--- | :--- |
| 🔴 | **`[EEV] Mode - E01 Adjustment Mode`** | `E01` / `1127` | `Manual` (`0`), `Auto` (`1`, def.) | **Must stay `Auto`!** `Manual` freezes the EEV at fixed position `E18` (only for evacuation/service). |
| 🔴 | **`[EEV] Heat - E02 Superheat in Heating`** | `E02` / `1128` | `-10.0..10.0 °C` (def. `5.0`, N8A `4.0 °C`) | Base target suction superheat (`T14`) during Heating/DHW. |
| 🔴 | **`[EEV] Heat - E03 Superheat Comp 1 Heat`** | `E03` / `1129` | `-10.0..10.0 °C` (def. `1.0`, N8A `0.5 °C`) | Additional superheat target offset stage 1 added at lower outdoor temperatures (`< 0 °C`). |
| 🔴 | **`[EEV] Heat - E04 Superheat Comp 2 Heat`** | `E04` / `1130` | `-10.0..10.0 °C` (def. `0.5 °C`) | Additional superheat target offset stage 2 added in very cold ambient temperatures. |
| 🔴 | **`[EEV] Heat - E05 Initial Steps in Heat`** | `E05` / `1131` | `0..480 steps` (def. `350 steps`) | Initial EEV opening held for the first 3 minutes after compressor start in Heating (`+50 steps` automatically added when outdoor temp `T07 < 0 °C`). |
| 🔴 | **`[EEV] Initial - E06 Initial Steps Comp 1`** | `E06` / `1132` | `0..200 steps` (def. `0 steps`) | Initial startup step compensation stage 1 (ambient/frequency offset). |
| 🔴 | **`[EEV] Initial - E07 Initial Steps Comp 2`** | `E07` / `1133` | `0..200 steps` (def. `0 steps`) | Initial startup step compensation stage 2. |
| 🔴 | **`[EEV] Initial - E08 Initial Steps Comp 3`** | `E08` / `1134` | `0..200 steps` (def. `0 steps`) | Initial startup step compensation stage 3. |
| 🔴 | **`[EEV] Initial - E09 Min Initial Steps`** | `E09` / `1135` | `0..200 steps` (def. `100 steps`) | Hard **minimum EEV opening floor** enforced continuously during operation so the valve never closes too far and starves the evaporator. |
| 🔴 | **`[EEV] Defrost - E10 Defrost Steps`** | `E10` / `1136` | `0..480 steps` (def. `480 steps`) | EEV opening position during defrosting (wide open at `480` for maximum hot-gas flow to melt ice quickly). |
| 🔴 | **`[EEV] Cool - E11 Superheat in Cooling`** | `E11` / `1137` | `-10.0..10.0 °C` (def. `6.0`, N8A `4.0 °C`) | Base target suction superheat (`T14`) during Cooling mode. |
| 🔴 | **`[EEV] Cool - E12 Initial Steps in Cool`** | `E12` / `1138` | `0..480 steps` (def. `350`, N8A `480 steps`) | Initial EEV opening held for the first 3 minutes after compressor start in Cooling mode. |
| 🔴 | **`[EEV] Timing - E13 Exhaust Assist Open Time`** | `E13` / `1139` | `0..100 min` (def. `60 min`) | Delay/assist timing window for discharge-temperature (`T03`) high-temp EEV override control. |
| 🔴 | **`[EEV] Timing - E14 Suction Superheat Open Time`** | `E14` / `1140` | `0..100 min` (def. `24 min`) | Delay/timing parameter for suction superheat EEV regulation control. |
| 🔴 | **`[EEV] PID - E15 Control P Value`** | `E15` / `1141` | `0..100` (def. `5`) | Proportional (`P`) gain of the EEV superheat PID loop. |
| 🔴 | **`[EEV] PID - E16 Control I Value`** | `E16` / `1142` | `0..100` (def. `32`, N8A `3`) | Integral (`I`) parameter of the EEV superheat PID loop (acts as integral divisor in firmware — smaller values integrate faster). |
| 🔴 | **`[EEV] PID - E17 Control D Value`** | `E17` / `1143` | `0..100` (def. `0`) | Derivative (`D`) gain of the EEV superheat PID loop. |
| 🔴 | **`[EEV] Manual - E18 Manual Steps`** | `E18` / `1144` | `0..550 steps` (def. `0 steps`) | Fixed valve position used **only** when `E01 = Manual`. Ignored while `E01 = Auto`. |
| 🔴 | **`[EEV] Cool - E19 Superheat Comp 1 (Cool)`** | `E19` / `1145` | `-10.0..10.0 °C` (def. `2.0 °C`) | Cooling-mode superheat target compensation stage 1. |
| 🔴 | **`[EEV] Cool - E20 Superheat Comp 2 (Cool)`** | `E20` / `1146` | `-10.0..10.0 °C` (def. `4.0 °C`) | Cooling-mode superheat target compensation stage 2. |

---

## 5. Troubleshooting: Reading Fault & Alarm Codes (`[Alarm] Detail - Code`)

When something goes wrong, the `PC8002` controller logs up to **35 timestamped faults** (viewable on the wall display with code `022`), activates `[Output] (11) Alarm Output` for hard alarms, and reports the fault code.

> **How Auto-Reset vs. 3-Strike Lockout Works (`IAW2-0620_1.pdf` pp. 42–43):**
> - **Auto-Reset / Warning (`No Alarm`):** Temporary protections (like 1st/2nd `E032`, `E11`, `E04`, `P182`, or `E19`) pause the compressor and automatically recover once conditions return to normal.
> - **3-Strike Lockout (`3+ Alarm`):** If the same protection trips **3 or more times within 30 minutes**, the controller latches a **Hard Alarm** (turns ON `O11` and stops restarting automatically) to protect your hardware until you fix the cause and reset power!

### 5.1 Most Common Homeowner & Safety Protection Codes (`E-Codes` & `TP`)

| Code | Plain-English Meaning | Behavior | First Things a Homeowner Should Check |
| :--- | :--- | :--- | :--- |
| **`E032`** | **Low / No Water Flow** (`S03` Flow Switch open) | Auto-resets on 1st/2nd trip; **3+ = Hard Alarm** | **#1 most common fault!** Check hydronic system pressure (`~1.2–1.8 bar`), make sure isolation/radiator valves are open, bleed air from pipes, clean the Y-strainer filter, and verify `[Output] (2) Water Pump` is running. |
| **`E11`** | **High Refrigerant Pressure** (`S01` HP Switch open) | Auto-resets on 1st/2nd trip; **3+ = Hard Alarm** | Usually caused by **poor heat removal on the water side** (closed zone valves, clogged filter, slow/stuck water pump, or `Hot Water Setpoint` set too high). Also check `[Temp] Water - Outlet` vs `Inlet` `ΔT`! |
| **`E12`** | **Low Refrigerant Pressure** (`S02` LP Switch open) | **Hard Alarm** (3+ locks out) | Check if outdoor fan is spinning freely and coil isn't buried in snow/ice or leaves. If coil is clean and fan runs normally, call an HVAC technician to check for a refrigerant leak. |
| **`E19` / `E29`** | **Primary / Secondary Winter Antifreeze Protection** | `E19` = Auto-reset; `E29` = Hard Alarm | Water temperature fell to `<= A01` (`5 °C`). Pump automatically runs to circulate warm indoor water and prevent bursting. Check that indoor heating/backup heater works and outdoor pipes are insulated. |
| **`E171`** | **Antifreeze Lockout (3+ Trips)** | **Hard Alarm** (manual reset) | Antifreeze tripped 3+ times in 30 min — check water flow, clogged pipes, or faulty `T02` sensor. |
| **`E06`** *(or `E065`)* | **Excessive Water Temp Difference / Outlet Overheat** | Protection | `Outlet − Inlet` (`ΔT`) is too big or outlet water too hot. Clean water strainer, bleed air, and check circulation pump speed! |
| **`E04`** | **Electric Backup Heater Overheat** (`S07` open) | Auto-resets on 1st/2nd; **3+ = Hard Alarm** | Thermal cutout on the electric heater tripped (often air trapped in heater tube or poor water flow). Bleed air; some heaters have a small physical reset button on the thermal cutout. |
| **`TP`** | **Too Cold Outdoors** (`T07 < A04`, `-20 °C`) | Auto-resumes at `A04 + 2 °C` | Normal protective pause in extreme arctic cold; auxiliary electric heater can still run. |
| **`E08`** | **Display ↔ Main Board Communication Lost** | **Hard Alarm** | Check the 2-wire RS-485 communication cable between wall controller and outdoor unit (loose terminal or interference). |
| **`E051`** | **Compressor Overcurrent Shutdown** | **Hard Alarm** | Compressor drew too much current — check mains voltage (`T17`) and call service if recurring. |
| **`E081` / `F031` / `F032`** | **DC Fan Comm / Motor 1 or Motor 2 Failure** | **Hard Alarm** | Check if the outdoor fan blade is blocked by ice, twigs, or debris! Power-cycle once clear; if persistent, check fan cable/motor. |

### 5.2 Temperature & Pressure Sensor Fault Codes (`P-Codes` & `PP-Codes`)

When a sensor breaks or disconnects (or shorts out; healthy 5 kΩ NTC measures between `100 Ω` and `500 kΩ`), its reading shows `-.-` on the wall LCD:

| Code | Affected Sensor | Alarm Class | Impact / First Check |
| :--- | :--- | :--- | :--- |
| **`P01`** | Inlet Water (`T01`) | **Alarm** | Stops unit; check `AI/DI 01` wiring/sensor. |
| **`P02`** | Outlet Water (`T02`) | Warning (`No Alarm`) | Shows `-.-`; check `AI/DI 02` wiring/sensor. |
| **`P03`** | DHW Boiler Tank (`T04`) | **Alarm** | Affects DHW mode; check `AI/DI 08` tank probe wiring. |
| **`P04`** | Outdoor Ambient (`T07`) | **Alarm** | Check `AI/DI 07` probe on back of outdoor unit. |
| **`P17`** | Suction Gas (`T05`) | Warning (`No Alarm`) | Check `AI/DI 05` probe on compressor suction pipe. |
| **`P153`** | Evaporator Coil (`T06`) | Warning (`No Alarm`) | Check `AI/DI 06` probe on outdoor coil. |
| **`P181`** | Discharge Gas (`T03`) | **Alarm** | Check `AI/DI 03` (50 kΩ) probe on compressor discharge pipe. |
| **`P182`** | **Discharge Overtemperature** (`T03 > A05`) | Auto-reset → **3+ Alarm** | Compressor exhaust exceeded `110 °C`! Auto-restarts below `85 °C`. If recurring, check water flow, high DHW setpoint, or low refrigerant charge. |
| **`PP1`** | Discharge Pressure (`T09`) | Warning (`No Alarm`) | Check `AI/DI 22` pressure transducer connector. |
| **`PP2`** | Suction Pressure (`T08`) | Warning (`No Alarm`) | Check `AI/DI 21` pressure transducer; unit falls back to timed defrost (`D03`/`D04`). |

### 5.3 Inverter Drive & Power Supply Fault Codes (`F-Codes`)

Most `F-codes` originate inside the outdoor inverter drive board (Slave 4):

| Code | Plain-English Meaning | First Homeowner / Technician Checks |
| :--- | :--- | :--- |
| **`F07` / `F08` / `F15`** | **AC Mains Voltage Too Low / Too High / Missing Phase** | Check your house breaker panel, mains voltage (`[Electrical] AC - Input Voltage`, normal `220–240 V`), and grid stability. |
| **`F05` / `F06`** | **DC Bus Overvoltage / Undervoltage** | Check `[Electrical] DC - Bus Voltage` (normal `300–500 V DC`) and AC supply (`220–240 V AC`). Often caused by grid brownouts/surges. |
| **`F13` / `F20` / `F26`** | **Inverter IPM / IGBT Overheating** (`F20` = warning, `F13`/`F26` = stop) | Check `[Temp] System - Inverter` (`T21`), make sure the outdoor fan is running and the outdoor coil/airflow is clean and unobstructed! |
| **`F00` / `F21` / `F22`** | **IPM / Compressor / AC Input Overcurrent** (`F22` = warning) | Power-cycle once; if recurring, have a technician inspect compressor windings, power supply, and inverter board. |
| **`F01` / `F03` / `F14`** | **Compressor Startup Failure / PFC Fault / Weak Magnetism** | Check mains supply stability and try a full breaker power-off for 5 minutes; if recurring, service needed for inverter board / EEV / compressor. |
| **`F09` / `F16` / `F17` / `F25`** | **Inverter Internal Voltage/Current/Temp Sensor or 15 V Rail Fault** | Internal inverter hardware measurement or `15 V` supply (`13.5–16.5 V`) fault — requires service technician. |
| **`F10` / `F11` / `F12`** | **Internal Inverter / DSP / Main-Board Comm Fault** | Power-cycle unit for 5 minutes; check communication wire harness between `PC8002` main board and inverter board. |
| **`F23` / `F24`** | **Inverter EEPROM Warning (`F23`) / Corrupted EEPROM Lockout (`F24`)** | Power-cycle once; persistent `F24` requires inverter board service/replacement. |

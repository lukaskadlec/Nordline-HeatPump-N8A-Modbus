**Languages / Jazyky:** [English](ROOM_CONTROL.md) | [Čeština](ROOM_CONTROL.cz.md) &nbsp;•&nbsp; [← Back to README](../README.md)

---

# Adaptive Room Temperature Control (Discrete Integral `I`, 6h Rolling Average)

The integration includes a built-in, zero-script **Adaptive Room Temperature Controller (Discrete-Time Integral `I` Controller)** designed specifically around the PC8002 EEPROM endurance limit (at most **2 writes/day**, and **0 writes** whenever the rounded setpoint does not change).

## How It Works

1. **6-Hour Time-Weighted Rolling Average**: The controller continuously tracks your chosen Home Assistant indoor temperature sensor (bootstrapping the last 6 hours from Home Assistant Recorder / REST history on startup) and computes a time-weighted 6-hour average (`[Room] Temp - Indoor 6h Average`). Transient `unavailable` / `unknown` sensor dropouts are ignored automatically.
2. **Twice-Daily Discrete Integral (`I`) Stepping**: Twice per day—at `[Room] Schedule - Adjust Time 1` (`01:00`) and `[Room] Schedule - Adjust Time 2` (`13:00`)—the controller compares `Room Target Setpoint` against the 6-hour indoor average and accumulates a step proportional to the room error directly onto the **currently set `Heating Setpoint`** (Register `1192`, `0.5 °C` resolution):

$$T_{\text{heating,new}} = \text{clamp}\!\Big(\text{round}_{0.5}\big(T_{\text{heating,current}} + I \cdot (T_{\text{room,target}} - \overline{T}_{\text{room,6h}})\big),\ R_{08},\ R_{09}\Big)$$

3. **Why Discrete Integral (`I`) & Zero Steady-State Droop**: Because each evaluation accumulates onto `T_heating_current` rather than a fixed baseline, the controller behaves as a discrete-time **Integral (`I`)** loop. Since the PC8002 has no built-in equitherm weather curve to raise low-temperature heating water in winter (see `R17..R22` in [PC8002 Firmware Quirks](FIRMWARE_QUIRKS.md#6-water-inlet-hysteresis-electric-heater-staging--r17r22-behavior-r01r22)), this automatically adapts across autumn (`+10 °C`) and deep winter (`-10 °C`) with zero steady-state offset. Once `T_room_6h == Room Target Setpoint`, the rounded step is `0.0 °C` and **0 EEPROM writes** occur.
4. **Built-In Safety Guards**: An evaluation is safely skipped (and reported in `[Room] Status - Room Control Status`) if the physical LCD wall unit is active, `Operating Mode` is not `Heating` or `Hot Water + Heating`, both `Power State` and `Timer 1 (ON) Enable` are `OFF`, `Flag 128` initial sync has not completed, or no valid 6-hour indoor temperature reading exists.

## What You Need to Set Up

All room-control settings are stored locally in Home Assistant (**zero EEPROM writes** when tuning them):

1. **Select Indoor Sensor**: Pick your Home Assistant room thermometer in **`[Room] Sensor - Indoor Temp Entity`** *(or via **Settings → Devices & services → Nordline Heat Pump → Configure**)*.
2. **Set Target Room Temperature**: Set **`Room Target Setpoint`** to your desired indoor temperature (default `21.5 °C`).
3. **Tune Control Gain (`I / Step`)** *(optional, default `1.0`)*: Set **`[Room] Control - Integral Gain (I / Step)`** (`°C` of heating-water step per `1.0 °C` of room error). `1.0` is a safe starting point; use `0.5–0.8` for high-mass underfloor heating (to avoid slow thermal overshoot) or `1.2–2.0` for faster radiator systems.
4. **Adjust Daily Schedule Times** *(optional, defaults `01:00` and `13:00`)*: Customize **`[Room] Schedule - Adjust Time 1`** and **`[Room] Schedule - Adjust Time 2`** if desired.
5. **Check Water Limits & LCD Control**: Verify `[Temp] Limit - R08 Min Heating Setpoint` (`Reg 1198`) and `[Temp] Limit - R09 Max Heating Setpoint` (`Reg 1199`) cover your required heating-water range, and ensure the physical LCD wall unit is switched OFF so the Modbus emulator can write `Reg 1192`.
6. **Enable Control**: Switch **`Room Temp Control Enable`** to **`ON`**. You can verify the calculated next setpoint anytime via the `preview_heating_setpoint` attribute on `[Room] Temp - Indoor 6h Average`.

## Built-In Entities

| Entity Name | Type | Default | Description |
|:---|:---|:---|:---|
| `Room Temp Control Enable` | `switch` | `OFF` | Master ON/OFF toggle for automatic twice-daily `Heating Setpoint` adjustment |
| `Room Target Setpoint` | `number` | `21.5 °C` | Desired room temperature (`15.0–28.0 °C`, step `0.1 °C`) |
| `[Room] Sensor - Indoor Temp Entity` | `select` | `None` | Dropdown of Home Assistant temperature sensors (also configurable via **Configure** on the integration card) |
| `[Room] Control - Integral Gain (I / Step)` | `number` | `1.0` | Discrete integral step gain `I` (`°C` water shift per `1.0 °C` room error; `0.1–10.0`) |
| `[Room] Schedule - Adjust Time 1` | `time` | `01:00` | First daily evaluation timestamp |
| `[Room] Schedule - Adjust Time 2` | `time` | `13:00` | Second daily evaluation timestamp |
| `[Room] Temp - Indoor 6h Average` | `sensor` | — | Live 6-hour time-weighted average (`°C`) + `preview_heating_setpoint` attribute |
| `[Room] Status - Room Control Status` | `sensor` | — | Diagnostic summary of last adjustment or safety skip reason |

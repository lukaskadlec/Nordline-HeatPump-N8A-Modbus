**Languages / Jazyky:** [English](FIRMWARE_QUIRKS.md) | [Čeština](FIRMWARE_QUIRKS.cz.md) &nbsp;•&nbsp; [← Back to README](../README.md)

---

# Hardcoded PC8002 Firmware Logic & Control Quirks

Reverse-engineered from high-resolution (~2.4 s) Modbus RTU telemetry on the **PC8002 PCB controller**, the behaviors below are **hardcoded in the heat pump's internal MCU firmware**. They override or modify user-configured PID and defrost parameters (`H06..H10`, `E01..E20`, `D01..D11`) regardless of whether the unit is controlled by the physical LCD or Home Assistant.

## 1. Compressor Inverter Overrides & Short-Cycle Guards (`H06..H10`)
- **3-Minute Minimum ON / OFF Short-Cycle Protection**: Per [`IAW2-0620_1.pdf`](IAW2-0620_1.pdf) (p. 41), the compressor cannot shut down for constant-temperature setpoint satisfaction until it has run at least **`3 minutes`** (mode changes, protection trips, and manual `Power State = OFF` bypass this), and cannot restart until **`3 minutes`** after shutting OFF under **all** conditions.
- **Startup Lubrication Surge (`~50–51 Hz`)**: Every compressor start ramps immediately to `50–51 Hz` for ~60–90 seconds to establish oil circulation before releasing control to the water-temperature frequency PID (`H06/H07/H08`) and minimum limit `H09` (`30 Hz`).
- **Periodic 2-Hour Oil-Return Boost (`to H10`)**: After **120 minutes** of continuous low-frequency operation (e.g., steady `30 Hz`), the firmware overrides the frequency PID and steps the compressor up to `H10` (e.g., `30 → 40 → 50 Hz`) for ~3 minutes to sweep refrigerant oil from the evaporator and suction line back into the compressor sump.
  - *Tuning impact*: This sudden `+20 Hz` step temporarily pulls suction pressure `T08` down by `~0.8–1.3 bar` while the EEV catches up. If sliding defrost thresholds `D05`/`D06` are set too close to normal `30 Hz` suction pressure, **every 2-hour oil-return boost will trigger a false defrost**.

## 2. EEV Fixed-Position Staging & Sub-Zero Offset (`E05`, `E09`, `E10`)
- **Pre-Start Purge & Shutdown Park**:
  - ~69 seconds before compressor start, the EEV opens to **`480 steps`** to equalize pressures, stepping down to its initial start opening at compressor ignition.
  - On normal shutdown, the EEV opens to **`480 steps` for 2 minutes**, then closes fully to **`0 steps`**.
- **Hardcoded `+50 steps` Sub-Zero Offset & 3-Minute Hold**:
  - For the first **~185 seconds (~3 minutes)** after compressor start or defrost exit, automatic superheat PID is locked out and the EEV holds a fixed opening: **`E05`** when ambient `T07 >= 0.0 °C`, or **`E05 + 50 steps`** when `T07 < 0.0 °C`.
  - *Post-defrost quirk*: Radiant heat from the warm coil often keeps `T07 >= 0.0 °C` at the exact moment defrost ends, so the EEV initially drops from `E10` (`480`) to `E05`. Roughly **30–45 seconds later**, once the restarted fan pulls sub-zero outdoor air over `T07 < 0.0 °C`, the firmware injects **`+50 steps` mid-hold** (`E05 → E05 + 50`) and holds that wider opening before releasing PID control.
- **Active Runtime Minimum Clamp (`E09`)**: Although labeled *Min Initial Steps* in manufacturer documentation, **`E09` (default `100`) is enforced continuously as the hard runtime lower bound** across all automatic PID and protection modes. Raising `E09` (e.g., to `130` when steady-state heating never requires `< 135 steps`) physically prevents transient overrides from starving the evaporator.

## 3. Hardcoded Discharge Protection Overrides (`±8 steps / 30 s`, Bypasses PID)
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

## 4. Superheat PID Architecture (`15.0 s` Tick, Zone Switching & `0.1 bar` Quantization)
- **Discrete `15.0 s` Execution Period**: Automatic EEV superheat control executes once every **`14.9–15.0 seconds`**.
- **Cold-Ambient Target Shift (`E02 + E03 + E04`)**: Below `~0 °C` ambient, firmware adds compensation registers `E03` and `E04` to `E02` (e.g., `E02 = 4.0 °C` with `E03 = 0.5 °C` regulates around an effective target of `~4.5–4.7 °C`).
- **Two-Zone Gain Schedule**:
  - **Fine Band (`~2.5 °C <= T14 <= 7.5 °C`)**: Proportional and derivative kicks are suppressed to keep steady-state operation calm. Regulation is driven by the integral term, where **`E16` acts as an integral time divisor** (`Δu_I ≈ error / E16` steps per `15 s` tick — smaller `E16` = faster integral; `E16 = 4` yields `±1 step / 15 s` at `4 °C` error).
  - **Outer Band (`T14 < 2.5 °C` or `T14 > 7.5 °C`)**: Crossing `2.5 °C` or `7.5 °C` switches on a positional outer-zone step of `≈ ±(1.35 * E15 + 0.13 * E17)` steps (clamped to `~±33 steps` on first PID tick) plus full proportional slope (`~E15` steps/°C). If `E15` and `E17` are set too high during high-pressure DHW operation (`dp > 30 bar`, ~28 s evaporator dead time), crossing `2.5 °C` causes a `±18..25 step` limit-cycle oscillation with a ~3-minute period.
- **Pressure-Sensor Quantization Chatter (`0.1 bar` → `0.5 °C` Superheat Step)**:
  - Suction superheat `T14` is computed from suction gas NTC `T05` minus R410A saturation temperature derived from the **`0.1 bar`-quantized suction pressure transducer `T08`** (not coil NTC `T06`).
  - Because R410A `dT_sat / dP ≈ 5.0 °C/bar` at `4.5–6.5 bar`, a **single `0.1 bar` ADC bit flip** on `T08` jumps `T14` instantaneously by **`±0.5 °C`** even when `T05` is completely flat. If `T14` lingers near the `7.5 °C` or `2.5 °C` zone boundary with aggressive `E15`/`E17`, `0.1 bar` pressure noise will toggle the outer-zone step back and forth every `15 s`.

## 5. Defrost State Machine & Hidden Interaction Traps (`D01..D11`)
- **Sliding LP Trigger (`D05..D08`) & Confirmation Filter**: With `D09 = 1`, the low-pressure defrost threshold interpolates linearly from `(D08, D06)` to `(D07, D05)` and clamps flat beyond `D08..D07`. Short 5–20 s suction pressure dips are filtered out; `T08` must remain below threshold continuously across the internal confirmation timer (~60–90 s) **after** cumulative compressor runtime since startup or last defrost exceeds **`D03`** (or falls back to fixed timed defrost `D03`/`D04` if sensor `T08` fails with `PP2`).
- **AND-Gated Defrost Termination (`D01` AND `D02`)**: Normal exit requires **both** evaporator coil temperature `T06 >= D01` **and** discharge pressure `T09 >= D02` simultaneously (otherwise running at `D11 = 70 Hz` until `D04` max duration expires). On low-temperature space-heating water (`25–32 °C`), factory `D02 = 25.0 bar` forces the `70 Hz` defrost to heat the outdoor coil to `+25..+36 °C` long after all ice has melted at `D01` (`13 °C`).
- **Hardcoded Reversal Staging (`55 s` + `5 s`), Post-Defrost Hold & Abnormal Rules ([`IAW2-0620_1.pdf`](IAW2-0620_1.pdf) p. 38)**:
  - Entering and exiting defrost always stages through `30 Hz` for `55 s`, stops the fan and toggles the `O03` 4-way valve, waits `5 s`, and ramps to `D11` (`70 Hz`) or heating—holding start frequency for **`3 minutes`** after defrost before resuming inlet-water evaluation.
  - Toggling `Power State = OFF` mid-defrost does **not** abort defrost (the unit finishes defrosting first); `S02 Low Pressure` trips are **masked/shielded** during defrost; in Hot Water mode, the unit defrosts using the DHW tank side.

## 6. Water-Inlet Hysteresis, Electric Heater Staging & `R17..R22` Behavior (`R01..R22`)
- **Return-Water (`Water - Inlet` `T01`) Control Band**: Space heating (`Heating Setpoint` `R02`) and cooling (`Cooling Setpoint` `R03`) regulate strictly on **return water temperature `T01` (`Water - Inlet`)**, NOT supply water `T02` (`Water - Outlet`):
  - Heating starts when `T01 < R02 - R04` (`Power-on Return Diff`) and stops when `T01 >= R02 + R05` (`Standby Temp Diff`); cooling starts when `T01 > R03 + R04` and stops when `T01 <= R03 - R05`; DHW regulates on tank `T04` (`< R01 - R04` to `>= R01 + R05`).
- **Auxiliary Electric Heater Staging (`R12..R16`, `H14`)**: Per [`IAW2-0620_1.pdf`](IAW2-0620_1.pdf) (pp. 12, 35–36), `R12 = 0` disables electric heat (and locks out `Electric Heater` `H14`, `1 = Waterline` internal heater, `2 = Water tank` external heater; also disabled in Cooling). When water/tank drops below `Setpoint - R13` (`5.0 °C`), electric heat is unavailable at `Ambient T07 >= R14` (`2.0 °C`), delayed by **`R15` (`30 min`)** when `R16 <= T07 < R14`, and starts **immediately (`0 min`)** when `T07 < R16` (`-5.0 °C`).
- **`R17..R22` Manual ODR Description vs. Verified Nordline N8A Envelope Rollback**:
  - In the OEM SpacePak PC8002 manual ([`IAW2-0620_1.pdf`](IAW2-0620_1.pdf), p. 36), `R17..R22` are labeled as Outdoor Reset (ODR) / Ambient Compensation endpoints (`R17 = 0.0 °C` Heat ODR start, `R18 = -15.0 °C` Heat ODR complete, `R19 = 45.0 °C` max hot-water / target return temp; `R20 = 55.0 °C`, `R21 = 55.0 °C`, `R22 = 45.0 °C` High-AT compensation).
  - **Empirically verified on Nordline N8A firmware (`35005-310738`, `H11 = 17`)**: **`R17..R22` never boosts low-temperature `Heating Setpoint` (`R02 < R19`) upward in cold weather** (at `-9.9 °C` outdoor `Ambient` `T07` with `R02 = 26.5 °C`, `R17 = 0 °C`, `R18 = -15 °C`, `R19 = 45 °C`, return cutoff remained strictly `R02 + R05 = 29.5 °C`).
  - Instead, `R17..R22` acts as a **Compressor Envelope Protection Rollback (Maximum Target Ceiling)** to prevent high-compression-ratio discharge overheating (`A05 = 110 °C` / `P182`) or `E11 High Pressure` trips at extreme outdoor temperatures:
    - **Cold-Ambient Rollback (`R17`, `R18`, `R19`)**: As `Ambient` `T07` falls from **`R17` (`0.0 °C`)** toward **`R18` (`-15.0 °C`)**, any target setpoint (`R01` DHW or `R02` Heating) **above `R19`** is linearly capped **downward** toward **`R19` (`45.0 °C`)** (leaving `25–35 °C` floor heating untouched while rolling `R01 = 50–55 °C` DHW down in sub-zero weather).
    - **Hot-Ambient Rollback (`R20`, `R21`, `R22`)**: Symmetrically caps targets `> R22` downward toward **`45.0 °C`** if `Ambient` `T07` reaches **`55.0 °C`**.

## 7. Quiet Mode Cancellation, External Dry Contacts & `3+` Strike Fault Escalation ([`IAW2-0620_1.pdf`](IAW2-0620_1.pdf))
- **Fan Staging & Quiet Mode Cancellation (`F10..F13`, `Fast Mute (8h)`)**: Outdoor fan starts `10 s` before compressor start and stops `30 s` after compressor shutdown. Manually toggling `Fast Mute (8h)` while `Mute Timer Enable` (`F10`) is active cancels Timer Mute; if `E11 High Pressure` or `E12 Low Pressure` trips during Quiet Mode, `Fast Mute (8h)` exits automatically and **`Mute Timer Enable` (`F10`) is permanently exited until mains power is cycled**.
- **Wired External Control (`H02`) & Dry-Contact Warning (`S04`, `S05`)**: Setting `H02 Master/Slave Unit = 1 (Slave)` hands control from touchpad/Modbus over to wired inputs `S04` (Remote ON/OFF) and `S05` (Heat/Cool). **CAUTION**: `S04` and `S05` accept **voltage-free dry relay contacts only**—applying any external voltage immediately destroys the PC8002 main board.
- **`No Alarm` Warnings vs. `3+ Strikes` Alarm Lockout (`Reg 2085` / `RO11`)**: `E11` (HP), `E04` (Heater Overheat), `E032` (Flow), `P182` (Exhaust Overtemp `T03 > A05`, auto-restarts at `< A05 - 25 °C`), and `E19` (Primary Antifreeze) auto-recover as `No Alarm` on the 1st/2nd trip and escalate to a latched manual-reset `Alarm` (`E171` for antifreeze) on **`>= 3` trips within 30 minutes**. Non-critical sensor faults (`P02`, `P17`, `P153`, `PP1`, `PP2`) and inverter warnings (`F14`, `F20`, `F22`, `F23`) display `-.-` / log without triggering the `RO11` alarm relay.

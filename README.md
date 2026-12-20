**Languages / Jazyky:** [English](README.md) | [Čeština](README.cz.md) &nbsp;•&nbsp; **Parameters Guide:** [English](PARAMETERS_GUIDE.md) | [Čeština](PARAMETERS_GUIDE.cz.md)

---

# Nordline N8A Heat Pump — Home Assistant Modbus Integration

Native Home Assistant custom integration (HACS) for bidirectional monitoring and full control of the **Nordline N8A** air-to-water heat pump (**PHNIX Hero H8A / PC8002 PCB**, also sold as **ECON Hero H8A**, **EvoHeat Evo Flex**, and **Automatic Heating AHGR410AW**) over a local USB-to-RS485 adapter.

## Key Features

- **Direct Local RS-485 Control**: Connects straight to `/dev/ttyUSB*` (`9600 8N1`) via UI Config Flow with no external broker or add-on required.
- **Complete Entity Coverage**: 21 primary controls, 88 service/configuration registers, and 42 live telemetry, relay, and alarm sensors.
- **Built-In Adaptive Room Temperature Control**: Twice-daily discrete integral (`I`) adjustment of `Heating Setpoint` using a 6-hour rolling indoor temperature average (`≤ 2` EEPROM writes/day, zero YAML needed) — see [Room Control Guide](doc/ROOM_CONTROL.md).
- **Live COP & Power Estimation**: Real-time estimated COP, thermal output (`W`), and electrical input (`W`) with separate configurable space-heating and hot-water flow rates (`0` EEPROM writes).
- **Crash-Safe Aux Heater Hot Water Guard**: Optional local toggle (`Aux Heater Hot Water Only`) working around the stock PC8002 disinfection (`G01..G04`) bug — requires `R12 = 0 (Not used)`, switches `Operating Mode` to `Hot Water` while `[Output] (9) Aux Electric Heater` (`O09`) is ON, and safely restores the previous mode once OFF (see [Aux Heater Hot Water Guard](#aux-heater-hot-water-guard-disinfection-workaround)).
- **Safe Wall-LCD Coexistence**: Built-in 10-second physical LCD silence watchdog, `Flag 128` full startup sync, 5-second pending write lock, and `Daily EEPROM Writes` diagnostic tracking.

> [!WARNING]
> **EEPROM Endurance Limit (~10 writes/day per parameter):** The PC8002 PCB writes every setpoint and configuration change directly to finite-life EEPROM. Never build high-frequency automations that continuously tweak setpoints — use schedules, hysteresis, or the built-in Adaptive Room Controller.

![Home Assistant UI](assets/HA_screen.png)

---

## Installation

### Prerequisites
Connect an isolated USB-to-RS485 adapter (`A`, `B`, `G`) to the LCD wall unit terminal block (optional rocker switch on `V` lets you toggle between physical LCD and HA control). See the [Hardware & Wiring Guide](doc/HARDWARE_AND_SETUP.md) for wiring photos and serial details.

### Via HACS (Recommended)
1. In Home Assistant, go to **HACS → Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/lukaskadlec/Nordline-HeatPump-N8A-Modbus` as **Integration**.
3. Search for **Nordline Heat Pump N8A Modbus**, click **Download**, and restart Home Assistant.
4. Go to **Settings → Devices & Services → Add Integration** and search for **Nordline Heat Pump N8A Modbus**.
5. Select your serial port (e.g., `/dev/ttyUSB-TC` or `/dev/serial/by-id/...`) and baud rate (`9600`), then click **Submit**.

### Manual Installation
Copy `custom_components/nordline_heatpump` to `/config/custom_components/`, restart Home Assistant, then follow steps 4–5 above.

### Docker (Home Assistant Container)
Grant access to USB-to-serial devices without `privileged` mode in `docker-compose.yml`:

```yaml
services:
  homeassistant:
    volumes:
      - /dev:/dev
      - /run/udev:/run/udev:ro
    device_cgroup_rules:
      - 'c 188:* rmw'   # /dev/ttyUSB*
      - 'c 166:* rmw'   # /dev/ttyACM*
    group_add:
      - "20"            # dialout
```

---

## Aux Heater Hot Water Guard (Disinfection Workaround)

The built-in Anti-Legionella disinfection function (`G01..G04`) on stock **PC8002** firmware does not work reliably on its own: when a disinfection cycle runs (for example, while the heat pump is in `Heating` or `Hot Water + Heating` mode), the controller activates the auxiliary electric heater relay **`[Output] (9) Aux Electric Heater` (`O09`)** even when the electric heater is disabled, without reliably switching to or holding DHW-only (`Hot Water`) mode so the 3-way valve directs heat into the boiler tank.

To work around this firmware bug, enable the local **`Aux Heater Hot Water Only`** toggle:

1. **Mandatory prerequisite — disable normal electric heating (`R12 = Not used`):** Set **`[Temp] Heater - R12 Electric Heating Mode`** (`Reg 1202`) to **`Not used` (`0`)**. The guard is **strictly gated on `R12 = Not used`** so normal backup electric heating never causes unwanted mode switches. If `R12` is set to `Waterline` or `Water tank`, the guard remains inactive (and immediately restores any active override).
2. **Automatic `Hot Water` switching:** Whenever live telemetry reports `O09 = On` (and `Operating Mode` is not already `Hot Water`), the integration switches **`Operating Mode`** (`Reg 1012`) to **`Hot Water`**, keeping the 3-way valve directed to the DHW tank until `O09` turns `Off`, then automatically restores the previous mode.
3. **Crash-safe & EEPROM-safe:** The previous mode is persisted atomically to Home Assistant `.storage` **before** writing `Hot Water` and is cleared only after the PC8002 acknowledges the restore write over Modbus — so sudden restarts or power outages never leave the heat pump stuck in `Hot Water` mode. Includes rapid-cycling EEPROM protection and live diagnostics in **`[System] Status - Aux Heater Mode Guard`**.

---

## Documentation

| Guide | English | Čeština | Contents |
| :--- | :--- | :--- | :--- |
| **Hardware, Wiring & Safety** | [HARDWARE_AND_SETUP.md](doc/HARDWARE_AND_SETUP.md) | [HARDWARE_AND_SETUP.cz.md](doc/HARDWARE_AND_SETUP.cz.md) | Architecture, hardware list, OEM rebadges, wiring & rocker switch photos, serial params, entity layout, watchdog & safety guards |
| **Adaptive Room Control** | [ROOM_CONTROL.md](doc/ROOM_CONTROL.md) | [ROOM_CONTROL.cz.md](doc/ROOM_CONTROL.cz.md) | 6h rolling average discrete `I` controller formula, setup steps, built-in entities |
| **Parameters & Sensors Guide** | [PARAMETERS_GUIDE.md](PARAMETERS_GUIDE.md) | [PARAMETERS_GUIDE.cz.md](PARAMETERS_GUIDE.cz.md) | Plain-language guide to every control, live sensor (healthy ranges), register, relay, and alarm code |
| **PC8002 Firmware Quirks** | [FIRMWARE_QUIRKS.md](doc/FIRMWARE_QUIRKS.md) | [FIRMWARE_QUIRKS.cz.md](doc/FIRMWARE_QUIRKS.cz.md) | Reverse-engineered inverter overrides, EEV staging/PID/overrides, defrost traps, `R17..R22` rollback, 3+ strike lockouts |
| **Register Map (270 Regs)** | [heatpump_configuration_registers.txt](heatpump_configuration_registers.txt) | [heatpump_configuration_registers.cz.txt](heatpump_configuration_registers.cz.txt) | Full engineering register table, scalings, ranges, and fault escalation matrix |
| **RS-485 Protocol Spec** | [heatpump_rs485_protocol_spec.txt](heatpump_rs485_protocol_spec.txt) | [heatpump_rs485_protocol_spec.cz.txt](heatpump_rs485_protocol_spec.cz.txt) | Modbus RTU frame structure, CRC, Flag 128 handshake, state machines, raw hex traces |
| **OEM PDF Manuals** | [`doc/`](doc/) | [`doc/`](doc/) | [`Nordline_N8A_Manual.pdf`](doc/Nordline_N8A_Manual.pdf), [`IAW2-0620_1.pdf`](doc/IAW2-0620_1.pdf), [`econset.pdf`](doc/econset.pdf), [`AutomaticHeating.pdf`](doc/AutomaticHeating.pdf), [`EvoHwat_h8a.pdf`](doc/EvoHwat_h8a.pdf) |

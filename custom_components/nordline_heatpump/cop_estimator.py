"""Local Estimated COP & Power Calculator (0 EEPROM writes)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Callable

from .const import (
    CONF_COP_DELTA_T_OFFSET,
    CONF_COP_DHW_FLOW_RATE,
    CONF_COP_FLOW_RATE,
    DEFAULT_COP_AUX_HEATER_POWER,
    DEFAULT_COP_CRANKCASE_POWER,
    DEFAULT_COP_DELTA_T_OFFSET,
    DEFAULT_COP_DHW_FLOW_RATE,
    DEFAULT_COP_FAN_RATED_POWER,
    DEFAULT_COP_FAN_RATED_RPM,
    DEFAULT_COP_FLOW_RATE,
    DEFAULT_COP_HEAT_STRIP_POWER,
    DEFAULT_COP_INVERTER_OFFSET,
    DEFAULT_COP_INVERTER_PF,
    DEFAULT_COP_PCB_POWER,
    DEFAULT_COP_PUMP_POWER,
    WATER_CP_W_PER_LPM_K,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .hub import NordlineHeatPumpHub

_LOGGER = logging.getLogger(__name__)


def compute_cop_metrics(
    telemetry: dict[str, Any],
    operating_mode: str | None,
    flow_rate_lpm: float = DEFAULT_COP_FLOW_RATE,
    dhw_flow_rate_lpm: float = DEFAULT_COP_DHW_FLOW_RATE,
    pump_power_w: float = DEFAULT_COP_PUMP_POWER,
    heat_strip_power_w: float = DEFAULT_COP_HEAT_STRIP_POWER,
    aux_heater_power_w: float = DEFAULT_COP_AUX_HEATER_POWER,
    delta_t_offset_c: float = DEFAULT_COP_DELTA_T_OFFSET,
) -> dict[str, Any]:
    """Compute estimated electrical input (W), thermal output (W), and COP."""
    t_in = telemetry.get("Teplota vstup")
    t_out = telemetry.get("Teplota vystup")
    ac_v = telemetry.get("AC vstupni napeti")
    ac_i = telemetry.get("AC vstupni proud")
    freq_actual = telemetry.get("Frekvence skutecna")
    if freq_actual is None:
        freq_actual = telemetry.get("Frekvence nastavena")
    fan_rpm = telemetry.get("Ventilator rychlost")

    pump_on = bool(telemetry.get("Water Pump (O02)"))
    valve_4w_on = bool(telemetry.get("4-way Valve (O03)"))
    valve_3w_on = bool(telemetry.get("3-way Valve (O13)"))
    strip_basepan_on = bool(telemetry.get("Antifreeze Heating Strip (O06)"))
    strip_crank_on = bool(telemetry.get("Crank Antifreeze Heating Strip (O07)"))
    aux_heater_on = bool(telemetry.get("Auxiliary Electric Heater (O09)"))

    # Electrical input power breakdown (W)
    comp_running = freq_actual is not None and float(freq_actual) > 0
    p_inv = 0.0
    if comp_running or (ac_v is not None and ac_i is not None and ac_v > 0 and ac_i > 0):
        vi = (
            (float(ac_v) * float(ac_i))
            if (ac_v is not None and ac_i is not None and ac_v > 0 and ac_i > 0)
            else 0.0
        )
        p_inv = vi * DEFAULT_COP_INVERTER_PF + DEFAULT_COP_INVERTER_OFFSET

    p_fan = 0.0
    if fan_rpm is not None and fan_rpm > 0:
        ratio = min(float(fan_rpm) / DEFAULT_COP_FAN_RATED_RPM, 1.2)
        p_fan = DEFAULT_COP_FAN_RATED_POWER * (ratio ** 3)

    p_pump = float(pump_power_w) if pump_on else 0.0
    p_basepan = float(heat_strip_power_w) if strip_basepan_on else 0.0
    p_crank = DEFAULT_COP_CRANKCASE_POWER if strip_crank_on else 0.0
    p_aux = float(aux_heater_power_w) if aux_heater_on else 0.0
    p_pcb = DEFAULT_COP_PCB_POWER

    p_elec = round(p_inv + p_fan + p_pump + p_basepan + p_crank + p_aux + p_pcb, 1)

    # Determine thermal output & COP
    is_cooling_mode = (
        operating_mode in ("Cooling", "Hot Water + Cooling") and not valve_3w_on
    )
    active_flow_rate_lpm = float(dhw_flow_rate_lpm) if valve_3w_on else float(flow_rate_lpm)

    delta_t: float | None = None
    q_thermal = 0.0
    cop = 0.0
    status = "Waiting for telemetry"

    if t_in is None or t_out is None:
        status = "Waiting for water sensors"
    elif not comp_running and not aux_heater_on:
        status = "Idle"
    elif not pump_on:
        status = "Pump Off"
    elif not is_cooling_mode and valve_4w_on:
        status = "Defrost"
        delta_t = round((float(t_out) - float(t_in)) + float(delta_t_offset_c), 2)
    else:
        if is_cooling_mode:
            raw_dt = (float(t_in) - float(t_out)) - float(delta_t_offset_c)
        else:
            raw_dt = (float(t_out) - float(t_in)) + float(delta_t_offset_c)

        delta_t = round(raw_dt, 2)
        if raw_dt <= 0:
            status = "Stabilizing"
        else:
            q_thermal = round(active_flow_rate_lpm * WATER_CP_W_PER_LPM_K * raw_dt, 1)
            if p_elec > 0:
                cop = round(min(q_thermal / p_elec, 15.0), 2)
            status = "Cooling (EER)" if is_cooling_mode else ("DHW" if valve_3w_on else "Heating")

    return {
        "cop": cop,
        "thermal_power_w": q_thermal,
        "electrical_power_w": p_elec,
        "delta_t_c": delta_t,
        "delta_t_offset_c": round(float(delta_t_offset_c), 2),
        "flow_rate_lpm": active_flow_rate_lpm,
        "status": status,
        "breakdown": {
            "inverter_w": round(p_inv, 1),
            "fan_w": round(p_fan, 1),
            "water_pump_w": round(p_pump, 1),
            "basepan_heat_strip_w": round(p_basepan, 1),
            "crankcase_heat_strip_w": round(p_crank, 1),
            "aux_heater_w": round(p_aux, 1),
            "pcb_standby_w": round(p_pcb, 1),
        },
    }


class NordlineCopEstimator:
    """Stores configurable water flow rate (0 EEPROM writes) and computes live COP/power."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        hub: NordlineHeatPumpHub,
    ) -> None:
        """Initialize the local COP estimator."""
        self.hass = hass
        self.entry = entry
        self.hub = hub
        self._callbacks: set[Callable[[], None]] = set()

        opts = dict(entry.options)
        self.flow_rate_lpm: float = float(opts.get(CONF_COP_FLOW_RATE, DEFAULT_COP_FLOW_RATE))
        self.dhw_flow_rate_lpm: float = float(
            opts.get(CONF_COP_DHW_FLOW_RATE, DEFAULT_COP_DHW_FLOW_RATE)
        )
        self.pump_power_w: float = DEFAULT_COP_PUMP_POWER
        self.heat_strip_power_w: float = DEFAULT_COP_HEAT_STRIP_POWER
        self.aux_heater_power_w: float = DEFAULT_COP_AUX_HEATER_POWER
        self.delta_t_offset_c: float = float(
            opts.get(CONF_COP_DELTA_T_OFFSET, DEFAULT_COP_DELTA_T_OFFSET)
        )

    def register_callback(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Register callback notified when water flow rate changes."""
        self._callbacks.add(callback)

        def _remove() -> None:
            self._callbacks.discard(callback)

        return _remove

    def _notify(self) -> None:
        for cb in list(self._callbacks):
            try:
                cb()
            except Exception as err:
                _LOGGER.error("Error in COP estimator callback: %s", err)

    async def async_set_flow_rate(self, value: float, persist: bool = True) -> None:
        """Update local space heating/cooling water flow rate (L/min)."""
        self.flow_rate_lpm = round(max(1.0, min(50.0, float(value))), 2)
        if persist:
            new_options = dict(self.entry.options)
            if new_options.get(CONF_COP_FLOW_RATE) != self.flow_rate_lpm:
                new_options[CONF_COP_FLOW_RATE] = self.flow_rate_lpm
                self.hass.config_entries.async_update_entry(self.entry, options=new_options)
        self._notify()

    async def async_set_dhw_flow_rate(self, value: float, persist: bool = True) -> None:
        """Update local hot water (DHW) flow rate (L/min)."""
        self.dhw_flow_rate_lpm = round(max(1.0, min(50.0, float(value))), 2)
        if persist:
            new_options = dict(self.entry.options)
            if new_options.get(CONF_COP_DHW_FLOW_RATE) != self.dhw_flow_rate_lpm:
                new_options[CONF_COP_DHW_FLOW_RATE] = self.dhw_flow_rate_lpm
                self.hass.config_entries.async_update_entry(self.entry, options=new_options)
        self._notify()

    async def async_set_delta_t_offset(self, value: float, persist: bool = True) -> None:
        """Update local water inlet/outlet delta-T calibration offset (°C)."""
        self.delta_t_offset_c = round(max(-5.0, min(5.0, float(value))), 2)
        if persist:
            new_options = dict(self.entry.options)
            if new_options.get(CONF_COP_DELTA_T_OFFSET) != self.delta_t_offset_c:
                new_options[CONF_COP_DELTA_T_OFFSET] = self.delta_t_offset_c
                self.hass.config_entries.async_update_entry(self.entry, options=new_options)
        self._notify()

    async def async_apply_options(self, options: dict[str, Any]) -> None:
        """Reload flow rates and delta-T calibration from updated entry options."""
        if CONF_COP_FLOW_RATE in options:
            self.flow_rate_lpm = float(options[CONF_COP_FLOW_RATE])
        if CONF_COP_DHW_FLOW_RATE in options:
            self.dhw_flow_rate_lpm = float(options[CONF_COP_DHW_FLOW_RATE])
        if CONF_COP_DELTA_T_OFFSET in options:
            self.delta_t_offset_c = round(max(-5.0, min(5.0, float(options[CONF_COP_DELTA_T_OFFSET]))), 2)
        self._notify()

    def calculate(self) -> dict[str, Any]:
        """Compute live COP and power metrics from hub telemetry."""
        op_mode = self.hub.config_data.get("operating_mode")
        return compute_cop_metrics(
            telemetry=self.hub.telemetry_data,
            operating_mode=str(op_mode) if op_mode is not None else None,
            flow_rate_lpm=self.flow_rate_lpm,
            dhw_flow_rate_lpm=self.dhw_flow_rate_lpm,
            pump_power_w=self.pump_power_w,
            heat_strip_power_w=self.heat_strip_power_w,
            aux_heater_power_w=self.aux_heater_power_w,
            delta_t_offset_c=self.delta_t_offset_c,
        )

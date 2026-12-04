"""Sensor platform for Nordline Heat Pump N8A Modbus integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, TELEMETRY_SENSORS_META
from .cop_estimator import NordlineCopEstimator
from .entity import NordlineHeatPumpEntity
from .hub import NordlineHeatPumpHub
from .room_controller import NordlineRoomController

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up all telemetry, room P-control, and diagnostic sensors."""
    hub: NordlineHeatPumpHub = hass.data[DOMAIN][entry.entry_id]

    entities: list[SensorEntity] = []

    for key, meta in TELEMETRY_SENSORS_META.items():
        if meta.get("component") == "binary_sensor":
            continue
        entities.append(NordlineHeatPumpTelemetrySensor(hub, key, meta))

    # Add diagnostic sensors for bus watchdog and daily EEPROM write counter
    entities.append(NordlineDailyWritesSensor(hub))
    entities.append(NordlineLcdStatusSensor(hub))

    if hub.room_controller is not None:
        try:
            ent_reg = er.async_get(hass)
            old_avg_eid = ent_reg.async_get_entity_id(
                "sensor", DOMAIN, "nordline_heatpump_room_indoor_3h_avg"
            )
            if old_avg_eid:
                ent_reg.async_remove(old_avg_eid)
        except Exception:
            pass

        entities.append(NordlineRoomAverageSensor(hub, hub.room_controller))
        entities.append(NordlineRoomStatusSensor(hub, hub.room_controller))

    if hub.cop_estimator is not None:
        entities.extend(
            [
                NordlineEstimatedCopSensor(hub, hub.cop_estimator),
                NordlineEstimatedThermalPowerSensor(hub, hub.cop_estimator),
                NordlineEstimatedElectricalPowerSensor(hub, hub.cop_estimator),
            ]
        )

    async_add_entities(entities)


class NordlineHeatPumpTelemetrySensor(NordlineHeatPumpEntity, SensorEntity):
    """Sensor representing a live telemetry metric."""

    def __init__(self, hub: NordlineHeatPumpHub, sensor_key: str, meta: dict[str, Any]) -> None:
        """Initialize telemetry sensor."""
        safe_id = "sensor_" + sensor_key.lower().replace(" ", "_").replace("/", "_")
        super().__init__(hub, safe_id, meta["name"])
        self._sensor_key = sensor_key
        self._meta = meta

        # Assign Device Class
        dev_class = meta.get("devClass")
        if dev_class == "temperature":
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif dev_class == "pressure":
            self._attr_device_class = SensorDeviceClass.PRESSURE
            self._attr_native_unit_of_measurement = UnitOfPressure.BAR
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif dev_class == "voltage":
            self._attr_device_class = SensorDeviceClass.VOLTAGE
            self._attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif dev_class == "current":
            self._attr_device_class = SensorDeviceClass.CURRENT
            self._attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif dev_class == "frequency":
            self._attr_device_class = SensorDeviceClass.FREQUENCY
            self._attr_native_unit_of_measurement = UnitOfFrequency.HERTZ
            self._attr_state_class = SensorStateClass.MEASUREMENT
        else:
            unit = meta.get("unit")
            if unit:
                self._attr_native_unit_of_measurement = unit
                if unit in ("rpm", "steps") or meta.get("stateClass") == "measurement":
                    self._attr_state_class = SensorStateClass.MEASUREMENT

        if meta.get("icon"):
            self._attr_icon = meta["icon"]

        if meta.get("entityCategory") == "diagnostic":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> Any:
        """Return the current sensor value."""
        return self._hub.telemetry_data.get(self._sensor_key)


class NordlineDailyWritesSensor(NordlineHeatPumpEntity, SensorEntity):
    """Diagnostic sensor tracking daily EEPROM configuration writes."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:counter"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, hub: NordlineHeatPumpHub) -> None:
        """Initialize daily writes counter sensor."""
        super().__init__(hub, "daily_eeprom_writes", "[System] Daily EEPROM Writes")

    @property
    def native_value(self) -> int:
        """Return daily write count."""
        return self._hub.daily_write_count

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return write counter attributes."""
        return {
            "date": self._hub.daily_write_date,
        }


class NordlineLcdStatusSensor(NordlineHeatPumpEntity, SensorEntity):
    """Diagnostic sensor indicating LCD emulation and bus watchdog status."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:monitor"

    def __init__(self, hub: NordlineHeatPumpHub) -> None:
        """Initialize LCD status sensor."""
        super().__init__(hub, "lcd_bus_status", "[System] LCD Bus Control Status")

    @property
    def native_value(self) -> str:
        """Return active bus controller description."""
        if self._hub.lcd_emulator_enabled:
            return "Emulated (Node-RED/HA Responder)"
        return "Physical LCD Wall Unit Active"


class NordlineRoomAverageSensor(NordlineHeatPumpEntity, SensorEntity):
    """Sensor exposing the live 6-hour time-weighted rolling indoor temperature average."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:thermometer-lines"

    def __init__(self, hub: NordlineHeatPumpHub, controller: NordlineRoomController) -> None:
        """Initialize 6h rolling average sensor."""
        super().__init__(hub, "room_indoor_6h_avg", "[Room] Temp - Indoor 6h Average")
        self._controller = controller

    @property
    def available(self) -> bool:
        """Available regardless of serial port state."""
        return True

    @property
    def native_value(self) -> float | None:
        """Return 6-hour rolling time-weighted average indoor temperature."""
        return self._controller.indoor_6h_avg

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose live P-calculation preview and window coverage diagnostics."""
        return {
            "source_entity": self._controller.indoor_sensor,
            "current_indoor_temp": self._controller.current_indoor_temp,
            "window_coverage_minutes": round(self._controller.valid_window_seconds / 60.0, 1),
            "preview_heating_setpoint": self._controller.preview_target_heating_setpoint(),
            "last_adjustment_time": self._controller.last_adjustment_time,
        }

    async def async_added_to_hass(self) -> None:
        """Subscribe to room controller updates."""
        await super().async_added_to_hass()
        self.async_on_remove(self._controller.register_callback(self.async_write_ha_state))


class NordlineEstimatedCopSensor(NordlineHeatPumpEntity, SensorEntity):
    """Live estimated COP sensor derived from water delta-T, flow rate, and total electrical input."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:chart-line"

    def __init__(self, hub: NordlineHeatPumpHub, estimator: NordlineCopEstimator) -> None:
        """Initialize estimated COP sensor."""
        super().__init__(hub, "estimated_cop", "[System] Efficiency - Estimated COP")
        self._estimator = estimator

    @property
    def native_value(self) -> float | None:
        """Return live estimated COP."""
        if not self._hub.telemetry_data:
            return None
        return float(self._estimator.calculate()["cop"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose detailed thermal/electrical breakdown for diagnostics."""
        res = self._estimator.calculate()
        return {
            "status": res["status"],
            "delta_t_c": res["delta_t_c"],
            "thermal_power_w": res["thermal_power_w"],
            "electrical_power_w": res["electrical_power_w"],
            "flow_rate_lpm": self._estimator.flow_rate_lpm,
            **res["breakdown"],
        }

    async def async_added_to_hass(self) -> None:
        """Subscribe to both hub telemetry and flow rate changes."""
        await super().async_added_to_hass()
        self.async_on_remove(self._estimator.register_callback(self.async_write_ha_state))


class NordlineEstimatedThermalPowerSensor(NordlineHeatPumpEntity, SensorEntity):
    """Live estimated thermal heating/cooling output power (W)."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:fire"

    def __init__(self, hub: NordlineHeatPumpHub, estimator: NordlineCopEstimator) -> None:
        """Initialize estimated thermal power sensor."""
        super().__init__(
            hub,
            "estimated_thermal_power",
            "[System] Power - Estimated Thermal Output",
        )
        self._estimator = estimator

    @property
    def native_value(self) -> float | None:
        """Return live estimated thermal output in Watts."""
        if not self._hub.telemetry_data:
            return None
        return float(self._estimator.calculate()["thermal_power_w"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose delta-T and flow rate."""
        res = self._estimator.calculate()
        return {
            "status": res["status"],
            "delta_t_c": res["delta_t_c"],
            "flow_rate_lpm": self._estimator.flow_rate_lpm,
        }

    async def async_added_to_hass(self) -> None:
        """Subscribe to both hub telemetry and flow rate changes."""
        await super().async_added_to_hass()
        self.async_on_remove(self._estimator.register_callback(self.async_write_ha_state))


class NordlineEstimatedElectricalPowerSensor(NordlineHeatPumpEntity, SensorEntity):
    """Live estimated total electrical input power (W), including pump, fan, heat strips, and aux heater."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:flash"

    def __init__(self, hub: NordlineHeatPumpHub, estimator: NordlineCopEstimator) -> None:
        """Initialize estimated electrical input power sensor."""
        super().__init__(
            hub,
            "estimated_electrical_power",
            "[System] Power - Estimated Electrical Input",
        )
        self._estimator = estimator

    @property
    def native_value(self) -> float | None:
        """Return live estimated total electrical input in Watts."""
        if not self._hub.telemetry_data:
            return None
        return float(self._estimator.calculate()["electrical_power_w"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose individual electrical load breakdown (W)."""
        res = self._estimator.calculate()
        return dict(res["breakdown"])


class NordlineRoomStatusSensor(NordlineHeatPumpEntity, SensorEntity):
    """Diagnostic sensor showing the last twice-daily Adaptive Room Control evaluation result."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:home-clock-outline"

    def __init__(self, hub: NordlineHeatPumpHub, controller: NordlineRoomController) -> None:
        """Initialize room temperature control status sensor."""
        super().__init__(hub, "room_p_control_status", "[Room] Status - Room Control Status")
        self._controller = controller

    @property
    def available(self) -> bool:
        """Available regardless of serial port state."""
        return True

    @property
    def native_value(self) -> str:
        """Return status summary."""
        return self._controller.last_status

    async def async_added_to_hass(self) -> None:
        """Subscribe to room controller updates."""
        await super().async_added_to_hass()
        self.async_on_remove(self._controller.register_callback(self.async_write_ha_state))


class NordlineEstimatedCopSensor(NordlineHeatPumpEntity, SensorEntity):
    """Live estimated COP sensor derived from water delta-T, flow rate, and total electrical input."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:chart-line"

    def __init__(self, hub: NordlineHeatPumpHub, estimator: NordlineCopEstimator) -> None:
        """Initialize estimated COP sensor."""
        super().__init__(hub, "estimated_cop", "[System] Efficiency - Estimated COP")
        self._estimator = estimator

    @property
    def native_value(self) -> float | None:
        """Return live estimated COP."""
        if not self._hub.telemetry_data:
            return None
        return float(self._estimator.calculate()["cop"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose detailed thermal/electrical breakdown for diagnostics."""
        res = self._estimator.calculate()
        return {
            "status": res["status"],
            "delta_t_c": res["delta_t_c"],
            "thermal_power_w": res["thermal_power_w"],
            "electrical_power_w": res["electrical_power_w"],
            "flow_rate_lpm": self._estimator.flow_rate_lpm,
            **res["breakdown"],
        }

    async def async_added_to_hass(self) -> None:
        """Subscribe to both hub telemetry and flow rate changes."""
        await super().async_added_to_hass()
        self.async_on_remove(self._estimator.register_callback(self.async_write_ha_state))


class NordlineEstimatedThermalPowerSensor(NordlineHeatPumpEntity, SensorEntity):
    """Live estimated thermal heating/cooling output power (W)."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:fire"

    def __init__(self, hub: NordlineHeatPumpHub, estimator: NordlineCopEstimator) -> None:
        """Initialize estimated thermal power sensor."""
        super().__init__(
            hub,
            "estimated_thermal_power",
            "[System] Power - Estimated Thermal Output",
        )
        self._estimator = estimator

    @property
    def native_value(self) -> float | None:
        """Return live estimated thermal output in Watts."""
        if not self._hub.telemetry_data:
            return None
        return float(self._estimator.calculate()["thermal_power_w"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose delta-T and flow rate."""
        res = self._estimator.calculate()
        return {
            "status": res["status"],
            "delta_t_c": res["delta_t_c"],
            "flow_rate_lpm": self._estimator.flow_rate_lpm,
        }

    async def async_added_to_hass(self) -> None:
        """Subscribe to both hub telemetry and flow rate changes."""
        await super().async_added_to_hass()
        self.async_on_remove(self._estimator.register_callback(self.async_write_ha_state))


class NordlineEstimatedElectricalPowerSensor(NordlineHeatPumpEntity, SensorEntity):
    """Live estimated total electrical input power (W), including pump, fan, heat strips, and aux heater."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:flash"

    def __init__(self, hub: NordlineHeatPumpHub, estimator: NordlineCopEstimator) -> None:
        """Initialize estimated electrical input power sensor."""
        super().__init__(
            hub,
            "estimated_electrical_power",
            "[System] Power - Estimated Electrical Input",
        )
        self._estimator = estimator

    @property
    def native_value(self) -> float | None:
        """Return live estimated total electrical input in Watts."""
        if not self._hub.telemetry_data:
            return None
        return float(self._estimator.calculate()["electrical_power_w"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose individual electrical load breakdown (W)."""
        res = self._estimator.calculate()
        return dict(res["breakdown"])

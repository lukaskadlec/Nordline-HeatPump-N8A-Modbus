"""Number platform for Nordline Heat Pump N8A Modbus integration."""

from __future__ import annotations

import logging
import time
from typing import Any

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    CONF_COP_DELTA_T_OFFSET,
    CONF_COP_DHW_FLOW_RATE,
    CONF_COP_FLOW_RATE,
    CONF_ROOM_KP,
    CONF_ROOM_TARGET_TEMP,
    CONFIG_REGISTERS,
    DOMAIN,
    TIME_REGISTER_NUMBERS,
)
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
    """Set up all configuration numbers and room P-control parameters."""
    hub: NordlineHeatPumpHub = hass.data[DOMAIN][entry.entry_id]

    entities: list[NumberEntity] = []

    for item in CONFIG_REGISTERS:
        if item.get("component") != "number":
            continue
        if item.get("reg") in TIME_REGISTER_NUMBERS:
            continue
        entities.append(NordlineHeatPumpNumber(hub, item))

    if hub.room_controller is not None:
        # Remove obsolete Base Heating Setpoint entity if previously registered
        try:
            ent_reg = er.async_get(hass)
            old_eid = ent_reg.async_get_entity_id(
                "number", DOMAIN, "nordline_heatpump_room_base_heating_setpoint"
            )
            if old_eid:
                ent_reg.async_remove(old_eid)
        except Exception:
            pass

        rc = hub.room_controller
        entities.extend(
            [
                NordlineRoomNumber(
                    hub=hub,
                    controller=rc,
                    entry=entry,
                    unique_suffix="room_target_setpoint",
                    name="Room Target Setpoint",
                    option_key=CONF_ROOM_TARGET_TEMP,
                    min_val=15.0,
                    max_val=28.0,
                    step=0.1,
                    is_temp=True,
                    icon="mdi:thermometer-check",
                    getter=lambda c: c.room_target_temp,
                    setter=lambda c, v, p: c.async_set_room_target_temp(v, persist=p),
                ),
                NordlineRoomNumber(
                    hub=hub,
                    controller=rc,
                    entry=entry,
                    unique_suffix="room_control_p_value",
                    name="[Room] Control - Integral Gain (I / Step)",
                    option_key=CONF_ROOM_KP,
                    min_val=0.1,
                    max_val=10.0,
                    step=0.1,
                    is_temp=False,
                    icon="mdi:tune-variant",
                    getter=lambda c: c.kp,
                    setter=lambda c, v, p: c.async_set_kp(v, persist=p),
                ),
            ]
        )

    # Clean up any previously registered unused COP config entities
    try:
        ent_reg = er.async_get(hass)
        for old_suffix in (
            "cop_water_pump_power",
            "cop_heat_strip_power",
            "cop_aux_heater_power",
        ):
            old_eid = ent_reg.async_get_entity_id(
                "number", DOMAIN, f"nordline_heatpump_{old_suffix}"
            )
            if old_eid:
                ent_reg.async_remove(old_eid)
    except Exception:
        pass

    if hub.cop_estimator is not None:
        est = hub.cop_estimator
        entities.extend(
            [
                NordlineCopFlowNumber(
                    hub=hub,
                    estimator=est,
                    entry=entry,
                    unique_suffix="cop_water_flow_rate",
                    name="[COP] Config - Water Flow Rate",
                    option_key=CONF_COP_FLOW_RATE,
                    icon="mdi:water-sync",
                    getter=lambda e: e.flow_rate_lpm,
                    setter=lambda e, v, p: e.async_set_flow_rate(v, persist=p),
                ),
                NordlineCopFlowNumber(
                    hub=hub,
                    estimator=est,
                    entry=entry,
                    unique_suffix="cop_dhw_water_flow_rate",
                    name="[COP] Config - Hot Water Flow Rate",
                    option_key=CONF_COP_DHW_FLOW_RATE,
                    icon="mdi:water-boiler",
                    getter=lambda e: e.dhw_flow_rate_lpm,
                    setter=lambda e, v, p: e.async_set_dhw_flow_rate(v, persist=p),
                ),
                NordlineCopDeltaTOffsetNumber(
                    hub=hub,
                    estimator=est,
                    entry=entry,
                ),
            ]
        )

    async_add_entities(entities)


class NordlineHeatPumpNumber(NordlineHeatPumpEntity, NumberEntity):
    """Number entity representing a numerical parameter or temperature setpoint."""

    def __init__(self, hub: NordlineHeatPumpHub, meta: dict[str, Any]) -> None:
        """Initialize number entity."""
        safe_id = f"number_reg_{meta['reg']}_{meta['key']}"
        super().__init__(hub, safe_id, meta["name"])
        self._meta = meta
        self._reg = meta["reg"]
        self._key = meta["key"]

        self._attr_native_min_value = float(meta.get("min", 0.0))
        self._attr_native_max_value = float(meta.get("max", 100.0))
        self._attr_native_step = float(
            meta.get("step", 0.1 if meta.get("scale") == 0.1 else 1.0)
        )

        self._attr_device_class = None
        self._attr_native_unit_of_measurement = None
        if meta.get("devClass") == "temperature":
            self._attr_device_class = NumberDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
        elif meta.get("unit"):
            self._attr_native_unit_of_measurement = meta["unit"]

        if meta.get("mode") == "box":
            self._attr_mode = NumberMode.BOX
        else:
            self._attr_mode = NumberMode.AUTO

        self._pending_write: float | None = None
        self._last_write_time: float = 0.0

        if meta.get("icon"):
            self._attr_icon = meta["icon"]

        if meta["name"].startswith("["):
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def native_value(self) -> float | None:
        """Return the current numerical value."""
        if self._pending_write is not None:
            if time.time() - self._last_write_time < 5.0:
                return self._pending_write
            self._pending_write = None

        hub_pending = self._hub.get_pending_write(self._reg)
        if hub_pending is not None:
            try:
                return float(hub_pending)
            except (ValueError, TypeError):
                pass

        val = self._hub.config_data.get(self._key)
        if val is None:
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        """Write new parameter value to heat pump."""
        self._pending_write = float(value)
        self._last_write_time = time.time()
        self._hub.write_parameter(self._reg, value)
        self.async_write_ha_state()


class NordlineRoomNumber(NordlineHeatPumpEntity, NumberEntity, RestoreEntity):
    """Local number entity for Indoor Room Temperature P-Control (zero EEPROM wear)."""

    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        hub: NordlineHeatPumpHub,
        controller: NordlineRoomController,
        entry: ConfigEntry,
        unique_suffix: str,
        name: str,
        option_key: str,
        min_val: float,
        max_val: float,
        step: float,
        is_temp: bool,
        icon: str,
        getter: Any,
        setter: Any,
    ) -> None:
        """Initialize local room control number entity."""
        super().__init__(hub, unique_suffix, name)
        self._controller = controller
        self._entry = entry
        self._option_key = option_key
        self._getter = getter
        self._setter = setter

        self._attr_native_min_value = min_val
        self._attr_native_max_value = max_val
        self._attr_native_step = step
        self._attr_icon = icon

        if is_temp:
            self._attr_device_class = NumberDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

        if name.startswith("["):
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def available(self) -> bool:
        """Room controller numbers remain available regardless of serial bus state."""
        return True

    @property
    def native_value(self) -> float:
        """Return current value from room controller."""
        return float(self._getter(self._controller))

    async def async_added_to_hass(self) -> None:
        """Restore previous value if not explicitly set in entry options."""
        await super().async_added_to_hass()
        self.async_on_remove(self._controller.register_callback(self.async_write_ha_state))
        if self._option_key not in self._entry.options:
            last_state = await self.async_get_last_state()
            if (
                last_state is not None
                and last_state.state not in (None, "", STATE_UNKNOWN, STATE_UNAVAILABLE)
            ):
                try:
                    restored = float(last_state.state)
                    if self._attr_native_min_value <= restored <= self._attr_native_max_value:
                        await self._setter(self._controller, restored, False)
                except (ValueError, TypeError):
                    pass

    async def async_set_native_value(self, value: float) -> None:
        """Update local room P-controller parameter."""
        await self._setter(self._controller, float(value), True)


class NordlineCopFlowNumber(NordlineHeatPumpEntity, NumberEntity, RestoreEntity):
    """Local configurable water flow rate (L/min) for Estimated COP (zero EEPROM wear)."""

    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 1.0
    _attr_native_max_value = 50.0
    _attr_native_step = 0.01
    _attr_native_unit_of_measurement = "L/min"

    def __init__(
        self,
        hub: NordlineHeatPumpHub,
        estimator: NordlineCopEstimator,
        entry: ConfigEntry,
        unique_suffix: str,
        name: str,
        option_key: str,
        icon: str,
        getter: Any,
        setter: Any,
    ) -> None:
        """Initialize local water flow rate number entity."""
        super().__init__(hub, unique_suffix, name)
        self._estimator = estimator
        self._entry = entry
        self._option_key = option_key
        self._getter = getter
        self._setter = setter
        self._attr_icon = icon

    @property
    def available(self) -> bool:
        """Flow rate setting remains configurable regardless of serial bus state."""
        return True

    @property
    def native_value(self) -> float:
        """Return current configured water flow rate (L/min)."""
        return float(self._getter(self._estimator))

    async def async_added_to_hass(self) -> None:
        """Restore previous value if not explicitly set in entry options."""
        await super().async_added_to_hass()
        self.async_on_remove(self._estimator.register_callback(self.async_write_ha_state))
        if self._option_key not in self._entry.options:
            last_state = await self.async_get_last_state()
            if (
                last_state is not None
                and last_state.state not in (None, "", STATE_UNKNOWN, STATE_UNAVAILABLE)
            ):
                try:
                    restored = float(last_state.state)
                    if self._attr_native_min_value <= restored <= self._attr_native_max_value:
                        await self._setter(self._estimator, restored, False)
                except (ValueError, TypeError):
                    pass

    async def async_set_native_value(self, value: float) -> None:
        """Update local water flow rate."""
        await self._setter(self._estimator, float(value), True)


class NordlineCopDeltaTOffsetNumber(NordlineHeatPumpEntity, NumberEntity, RestoreEntity):
    """Local water inlet/outlet delta-T calibration offset (°C) for Estimated COP (zero EEPROM wear)."""

    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = getattr(NumberDeviceClass, "TEMPERATURE_DELTA", None)
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = -5.0
    _attr_native_max_value = 5.0
    _attr_native_step = 0.05
    _attr_icon = "mdi:thermometer-plus"

    def __init__(
        self,
        hub: NordlineHeatPumpHub,
        estimator: NordlineCopEstimator,
        entry: ConfigEntry,
    ) -> None:
        """Initialize local water delta-T calibration offset entity."""
        super().__init__(
            hub,
            "cop_delta_t_offset",
            "[COP] Config - Water Delta-T Calibration",
        )
        self._estimator = estimator
        self._entry = entry

    @property
    def available(self) -> bool:
        """Calibration offset remains configurable regardless of serial bus state."""
        return True

    @property
    def native_value(self) -> float:
        """Return current configured delta-T calibration offset (°C)."""
        return float(self._estimator.delta_t_offset_c)

    async def async_added_to_hass(self) -> None:
        """Restore previous calibration offset if not explicitly set in entry options."""
        await super().async_added_to_hass()
        self.async_on_remove(self._estimator.register_callback(self.async_write_ha_state))
        if CONF_COP_DELTA_T_OFFSET not in self._entry.options:
            last_state = await self.async_get_last_state()
            if (
                last_state is not None
                and last_state.state not in (None, "", STATE_UNKNOWN, STATE_UNAVAILABLE)
            ):
                try:
                    restored = float(last_state.state)
                    if self._attr_native_min_value <= restored <= self._attr_native_max_value:
                        await self._estimator.async_set_delta_t_offset(restored, persist=False)
                except (ValueError, TypeError):
                    pass

    async def async_set_native_value(self, value: float) -> None:
        """Update local water delta-T calibration offset."""
        await self._estimator.async_set_delta_t_offset(float(value), persist=True)

"""Switch platform for Nordline Heat Pump N8A Modbus integration."""

from __future__ import annotations

import logging
import time
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .aux_heater_mode_guard import NordlineAuxHeaterModeGuard
from .const import (
    CONF_AUX_HEATER_DHW_GUARD_ENABLE,
    CONF_ROOM_CONTROL_ENABLE,
    CONFIG_REGISTERS,
    DOMAIN,
)
from .entity import NordlineHeatPumpEntity
from .hub import NordlineHeatPumpHub
from .room_controller import NordlineRoomController

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up all configuration and room P-control switches."""
    hub: NordlineHeatPumpHub = hass.data[DOMAIN][entry.entry_id]

    entities: list[SwitchEntity] = []

    for item in CONFIG_REGISTERS:
        if item.get("component") != "switch":
            continue
        entities.append(NordlineHeatPumpSwitch(hub, item))

    if hub.room_controller is not None:
        entities.append(NordlineRoomControlSwitch(hub, hub.room_controller, entry))

    if hub.aux_heater_mode_guard is not None:
        entities.append(
            NordlineAuxHeaterModeGuardSwitch(hub, hub.aux_heater_mode_guard, entry)
        )

    async_add_entities(entities)


class NordlineHeatPumpSwitch(NordlineHeatPumpEntity, SwitchEntity):
    """Switch representing a writable boolean configuration register."""

    def __init__(self, hub: NordlineHeatPumpHub, meta: dict[str, Any]) -> None:
        """Initialize switch entity."""
        safe_id = f"switch_reg_{meta['reg']}_{meta['key']}"
        super().__init__(hub, safe_id, meta["name"])
        self._meta = meta
        self._reg = meta["reg"]
        self._key = meta["key"]

        self._pending_write: bool | None = None
        self._last_write_time: float = 0.0

        if meta.get("icon"):
            self._attr_icon = meta["icon"]

        # If name has brackets like [System], put in configuration category
        if meta["name"].startswith("["):
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool | None:
        """Return True if switch is ON."""
        # Prevent incoming frames from overwriting pending user selection during 5s write lock
        if self._pending_write is not None:
            if time.time() - self._last_write_time < 5.0:
                return self._pending_write
            self._pending_write = None

        hub_pending = self._hub.get_pending_write(self._reg)
        if hub_pending is not None:
            return bool(hub_pending)

        val = self._hub.config_data.get(self._key)
        if val is None:
            return None
        return bool(val)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch ON."""
        self._pending_write = True
        self._last_write_time = time.time()
        self._hub.write_parameter(self._reg, 1)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch OFF."""
        self._pending_write = False
        self._last_write_time = time.time()
        self._hub.write_parameter(self._reg, 0)
        self.async_write_ha_state()


class NordlineRoomControlSwitch(NordlineHeatPumpEntity, SwitchEntity, RestoreEntity):
    """Master switch enabling twice-daily Indoor Temperature P-Control."""

    _attr_icon = "mdi:home-thermometer-outline"

    def __init__(
        self,
        hub: NordlineHeatPumpHub,
        controller: NordlineRoomController,
        entry: ConfigEntry,
    ) -> None:
        """Initialize room P-control master switch."""
        super().__init__(hub, "room_temp_control_enable", "Room Temp Control Enable")
        self._controller = controller
        self._entry = entry

    @property
    def available(self) -> bool:
        """Room controller settings remain configurable regardless of serial bus state."""
        return True

    @property
    def is_on(self) -> bool:
        """Return True if automatic room P-control is enabled."""
        return self._controller.enabled

    async def async_added_to_hass(self) -> None:
        """Restore previous state if not already stored in entry options."""
        await super().async_added_to_hass()
        self.async_on_remove(self._controller.register_callback(self.async_write_ha_state))
        if CONF_ROOM_CONTROL_ENABLE not in self._entry.options:
            last_state = await self.async_get_last_state()
            if last_state is not None and last_state.state in (STATE_ON, "off"):
                await self._controller.async_set_enabled(
                    last_state.state == STATE_ON, persist=False
                )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable room temperature P-control."""
        await self._controller.async_set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable room temperature P-control."""
        await self._controller.async_set_enabled(False)


class NordlineAuxHeaterModeGuardSwitch(NordlineHeatPumpEntity, SwitchEntity, RestoreEntity):
    """Local switch enabling automatic Hot Water mode while Aux Electric Heater (O09) is ON."""

    _attr_icon = "mdi:water-boiler"

    def __init__(
        self,
        hub: NordlineHeatPumpHub,
        guard: NordlineAuxHeaterModeGuard,
        entry: ConfigEntry,
    ) -> None:
        """Initialize auxiliary electric heater Hot Water mode guard switch."""
        super().__init__(hub, "aux_heater_hot_water_mode", "Aux Heater Hot Water Only")
        self._guard = guard
        self._entry = entry

    @property
    def available(self) -> bool:
        """Guard setting remains configurable regardless of serial bus state."""
        return True

    @property
    def is_on(self) -> bool:
        """Return True if the Aux Heater Hot Water mode guard is enabled."""
        return self._guard.enabled

    async def async_added_to_hass(self) -> None:
        """Restore previous toggle state if not already stored in entry options."""
        await super().async_added_to_hass()
        self.async_on_remove(self._guard.register_callback(self.async_write_ha_state))
        if CONF_AUX_HEATER_DHW_GUARD_ENABLE not in self._entry.options:
            last_state = await self.async_get_last_state()
            if last_state is not None and last_state.state in (STATE_ON, "off"):
                await self._guard.async_set_enabled(
                    last_state.state == STATE_ON, persist=False
                )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable automatic Hot Water mode when O09 is active."""
        await self._guard.async_set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable automatic Hot Water mode (and restore previous mode if active)."""
        await self._guard.async_set_enabled(False)

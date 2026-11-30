"""Select platform for Nordline Heat Pump N8A Modbus integration."""

from __future__ import annotations

import logging
import time
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import CONF_INDOOR_SENSOR, CONFIG_REGISTERS, DOMAIN, INDOOR_SENSOR_NONE
from .entity import NordlineHeatPumpEntity
from .hub import NordlineHeatPumpHub
from .room_controller import NordlineRoomController

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up all configuration and room sensor select entities."""
    hub: NordlineHeatPumpHub = hass.data[DOMAIN][entry.entry_id]

    entities: list[SelectEntity] = []

    for item in CONFIG_REGISTERS:
        if item.get("component") != "select":
            continue
        entities.append(NordlineHeatPumpSelect(hub, item))

    if hub.room_controller is not None:
        entities.append(NordlineRoomSensorSelect(hub, hub.room_controller, entry))

    async_add_entities(entities)


class NordlineHeatPumpSelect(NordlineHeatPumpEntity, SelectEntity):
    """Select entity representing an enumerated configuration register."""

    def __init__(self, hub: NordlineHeatPumpHub, meta: dict[str, Any]) -> None:
        """Initialize select entity."""
        safe_id = f"select_reg_{meta['reg']}_{meta['key']}"
        super().__init__(hub, safe_id, meta["name"])
        self._meta = meta
        self._reg = meta["reg"]
        self._key = meta["key"]
        self._attr_options = meta.get("options", [])

        self._pending_write: str | None = None
        self._last_write_time: float = 0.0

        if meta.get("icon"):
            self._attr_icon = meta["icon"]

        # If name has bracket prefix like [System], put into CONFIG category
        if meta["name"].startswith("["):
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def current_option(self) -> str | None:
        """Return the currently selected option."""
        # Prevent incoming broadcast frames / master updates from overwriting a pending user selection
        # for 5 seconds to give the PC8002 master time to poll and accept it.
        if self._pending_write is not None:
            if time.time() - self._last_write_time < 5.0:
                return self._pending_write
            self._pending_write = None

        hub_pending = self._hub.get_pending_write(self._reg)
        if hub_pending is not None:
            return str(hub_pending)

        val = self._hub.config_data.get(self._key)
        if val is None:
            return None
        return str(val)

    async def async_select_option(self, option: str) -> None:
        """Change the selected option."""
        self._pending_write = option
        self._last_write_time = time.time()
        self._hub.write_parameter(self._reg, option)
        self.async_write_ha_state()


class NordlineRoomSensorSelect(NordlineHeatPumpEntity, SelectEntity, RestoreEntity):
    """Select entity dynamically listing all Home Assistant indoor temperature sensors."""

    _attr_icon = "mdi:thermometer-bluetooth"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        hub: NordlineHeatPumpHub,
        controller: NordlineRoomController,
        entry: ConfigEntry,
    ) -> None:
        """Initialize indoor temperature sensor selector."""
        super().__init__(
            hub,
            "room_indoor_temp_entity",
            "[Room] Sensor - Indoor Temp Entity",
        )
        self._controller = controller
        self._entry = entry

    @property
    def available(self) -> bool:
        """Selector remains available regardless of serial port connection."""
        return True

    @property
    def options(self) -> list[str]:
        """Return dynamically discovered temperature sensor entity IDs."""
        return self._controller.get_available_temperature_sensors()

    @property
    def current_option(self) -> str:
        """Return currently selected indoor temperature sensor entity ID."""
        cur = self._controller.indoor_sensor
        return cur if cur else INDOOR_SENSOR_NONE

    async def async_added_to_hass(self) -> None:
        """Restore previously selected indoor sensor if not set in options."""
        await super().async_added_to_hass()
        self.async_on_remove(self._controller.register_callback(self.async_write_ha_state))
        if CONF_INDOOR_SENSOR not in self._entry.options:
            last_state = await self.async_get_last_state()
            if (
                last_state is not None
                and last_state.state not in (None, "", STATE_UNKNOWN, STATE_UNAVAILABLE)
            ):
                await self._controller.async_set_indoor_sensor(
                    last_state.state, persist=False
                )

    async def async_select_option(self, option: str) -> None:
        """Select a Home Assistant indoor temperature sensor."""
        await self._controller.async_set_indoor_sensor(option)

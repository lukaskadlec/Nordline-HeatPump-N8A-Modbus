"""The Nordline Heat Pump N8A Modbus integration."""

from __future__ import annotations

import logging
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_BAUDRATE, CONF_SERIAL_PORT, DEFAULT_BAUDRATE, DOMAIN
from .cop_estimator import NordlineCopEstimator
from .hub import NordlineHeatPumpHub
from .room_controller import NordlineRoomController

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.TIME,
]


async def _async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply updated options to active controllers without serial reconnect."""
    hub: NordlineHeatPumpHub | None = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if hub is not None:
        if hub.room_controller is not None:
            await hub.room_controller.async_apply_options(dict(entry.options))
        if hub.cop_estimator is not None:
            await hub.cop_estimator.async_apply_options(dict(entry.options))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Nordline Heat Pump from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    serial_port = entry.data[CONF_SERIAL_PORT]
    baudrate = entry.data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE)

    hub = NordlineHeatPumpHub(hass, serial_port=serial_port, baudrate=baudrate)
    room_controller = NordlineRoomController(hass, entry, hub)
    cop_estimator = NordlineCopEstimator(hass, entry, hub)
    hub.room_controller = room_controller
    hub.cop_estimator = cop_estimator
    hass.data[DOMAIN][entry.entry_id] = hub

    # Start serial communication
    await hub.async_start()

    # Forward setup to all platforms (entities restore saved states if options empty)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Start indoor 6h rolling average tracker & twice-daily P-control scheduler
    await room_controller.async_start()

    entry.async_on_unload(entry.add_update_listener(_async_update_options))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        hub: NordlineHeatPumpHub = hass.data[DOMAIN].pop(entry.entry_id)
        if hub.room_controller is not None:
            await hub.room_controller.async_stop()
        await hub.async_stop()

    return unload_ok

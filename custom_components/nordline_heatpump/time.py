"""Time platform for Nordline Heat Pump N8A Modbus integration."""

from __future__ import annotations

from datetime import time
import logging
from typing import Any

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    CONF_ROOM_ADJUST_TIME_1,
    CONF_ROOM_ADJUST_TIME_2,
    DEFAULT_ROOM_ADJUST_TIME_1,
    DEFAULT_ROOM_ADJUST_TIME_2,
    DOMAIN,
    TIME_SETTINGS,
)
from .entity import NordlineHeatPumpEntity
from .hub import NordlineHeatPumpHub
from .room_controller import NordlineRoomController, parse_hhmm

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up all configuration and room P-control schedule time entities."""
    hub: NordlineHeatPumpHub = hass.data[DOMAIN][entry.entry_id]

    entities: list[TimeEntity] = [NordlineHeatPumpTime(hub, item) for item in TIME_SETTINGS]

    if hub.room_controller is not None:
        rc = hub.room_controller
        entities.extend(
            [
                NordlineRoomScheduleTime(
                    hub=hub,
                    controller=rc,
                    entry=entry,
                    slot=1,
                    unique_suffix="room_adjust_time_1",
                    name="[Room] Schedule - Adjust Time 1",
                    option_key=CONF_ROOM_ADJUST_TIME_1,
                    default_hhmm=DEFAULT_ROOM_ADJUST_TIME_1,
                    icon="mdi:clock-time-six-outline",
                ),
                NordlineRoomScheduleTime(
                    hub=hub,
                    controller=rc,
                    entry=entry,
                    slot=2,
                    unique_suffix="room_adjust_time_2",
                    name="[Room] Schedule - Adjust Time 2",
                    option_key=CONF_ROOM_ADJUST_TIME_2,
                    default_hhmm=DEFAULT_ROOM_ADJUST_TIME_2,
                    icon="mdi:clock-time-six",
                ),
            ]
        )

    async_add_entities(entities)


class NordlineHeatPumpTime(NordlineHeatPumpEntity, TimeEntity):
    """Time entity representing a compacted hour:minute heat pump timer setting."""

    def __init__(self, hub: NordlineHeatPumpHub, meta: dict[str, Any]) -> None:
        """Initialize time entity."""
        safe_id = f"time_{meta['key']}"
        super().__init__(hub, safe_id, meta["name"])
        self._meta = meta
        self._key = meta["key"]
        self._reg_hour = meta["reg_hour"]
        self._reg_minute = meta["reg_minute"]
        self._hour_key = meta["hour_key"]
        self._minute_key = meta["minute_key"]

        self._pending_write: time | None = None
        self._last_write_time: float = 0.0

        if meta.get("icon"):
            self._attr_icon = meta["icon"]

        if meta["name"].startswith("["):
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def native_value(self) -> time | None:
        """Return the current time value."""
        import time as _sys_time

        if self._pending_write is not None:
            if _sys_time.time() - self._last_write_time < 5.0:
                return self._pending_write
            self._pending_write = None

        hour = self._hub.config_raw.get(self._reg_hour)
        if hour is None:
            hour = self._hub.config_data.get(self._hour_key)

        minute = self._hub.config_raw.get(self._reg_minute)
        if minute is None:
            minute = self._hub.config_data.get(self._minute_key)

        if hour is None or minute is None:
            return None

        try:
            h = int(hour)
            m = int(minute)
            if 0 <= h <= 23 and 0 <= m <= 59:
                return time(hour=h, minute=m)
        except (ValueError, TypeError):
            pass
        return None

    async def async_set_value(self, value: time) -> None:
        """Write new time value to heat pump."""
        import time as _sys_time

        self._pending_write = value
        self._last_write_time = _sys_time.time()
        self._hub.write_time_parameter(
            self._reg_hour,
            self._reg_minute,
            value.hour,
            value.minute,
        )
        self.async_write_ha_state()


class NordlineRoomScheduleTime(NordlineHeatPumpEntity, TimeEntity, RestoreEntity):
    """Local schedule time entity for twice-daily Indoor Temperature P-Control."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        hub: NordlineHeatPumpHub,
        controller: NordlineRoomController,
        entry: ConfigEntry,
        slot: int,
        unique_suffix: str,
        name: str,
        option_key: str,
        default_hhmm: str,
        icon: str,
    ) -> None:
        """Initialize schedule time entity."""
        super().__init__(hub, unique_suffix, name)
        self._controller = controller
        self._entry = entry
        self._slot = slot
        self._option_key = option_key
        self._default_hhmm = default_hhmm
        self._attr_icon = icon

    @property
    def available(self) -> bool:
        """Schedule time entity remains available regardless of serial port state."""
        return True

    @property
    def native_value(self) -> time:
        """Return scheduled evaluation time."""
        return (
            self._controller.adjust_time_1
            if self._slot == 1
            else self._controller.adjust_time_2
        )

    async def async_added_to_hass(self) -> None:
        """Restore previous schedule time if not set in options."""
        await super().async_added_to_hass()
        self.async_on_remove(self._controller.register_callback(self.async_write_ha_state))
        if self._option_key not in self._entry.options:
            last_state = await self.async_get_last_state()
            if (
                last_state is not None
                and last_state.state not in (None, "", STATE_UNKNOWN, STATE_UNAVAILABLE)
            ):
                restored = parse_hhmm(last_state.state, self._default_hhmm)
                await self._controller.async_set_adjust_time(
                    self._slot, restored, persist=False
                )

    async def async_set_value(self, value: time) -> None:
        """Update evaluation time."""
        await self._controller.async_set_adjust_time(self._slot, value, persist=True)

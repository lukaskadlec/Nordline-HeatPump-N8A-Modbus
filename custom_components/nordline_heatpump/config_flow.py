"""Config and Options flow for Nordline Heat Pump N8A Modbus integration."""

from __future__ import annotations

import logging
from typing import Any
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector
import serial.tools.list_ports

from .const import (
    CONF_BAUDRATE,
    CONF_INDOOR_SENSOR,
    CONF_ROOM_ADJUST_TIME_1,
    CONF_ROOM_ADJUST_TIME_2,
    CONF_ROOM_CONTROL_ENABLE,
    CONF_ROOM_KP,
    CONF_ROOM_TARGET_TEMP,
    CONF_SERIAL_PORT,
    DEFAULT_BAUDRATE,
    DEFAULT_INDOOR_SENSOR,
    DEFAULT_ROOM_ADJUST_TIME_1,
    DEFAULT_ROOM_ADJUST_TIME_2,
    DEFAULT_ROOM_CONTROL_ENABLE,
    DEFAULT_ROOM_KP,
    DEFAULT_ROOM_TARGET_TEMP,
    DEFAULT_SERIAL_PORT,
    DOMAIN,
    INDOOR_SENSOR_NONE,
)
from .room_controller import format_hhmm, parse_hhmm

_LOGGER = logging.getLogger(__name__)


def get_available_serial_ports() -> list[str]:
    """List available serial ports on host."""
    ports = [port.device for port in serial.tools.list_ports.comports()]
    if DEFAULT_SERIAL_PORT not in ports:
        ports.append(DEFAULT_SERIAL_PORT)
    return ports


class NordlineHeatPumpConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Nordline Heat Pump N8A Modbus."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> NordlineHeatPumpOptionsFlow:
        """Create the options flow for Indoor Temperature P-Control."""
        return NordlineHeatPumpOptionsFlow(config_entry)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            serial_port = user_input[CONF_SERIAL_PORT]

            await self.async_set_unique_id(serial_port)
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=f"Nordline Heat Pump ({serial_port})",
                data=user_input,
            )

        available_ports = await self.hass.async_add_executor_job(get_available_serial_ports)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SERIAL_PORT,
                    default=available_ports[0] if available_ports else DEFAULT_SERIAL_PORT,
                ): (vol.In(available_ports) if len(available_ports) > 1 else str),
                vol.Required(CONF_BAUDRATE, default=DEFAULT_BAUDRATE): vol.In(
                    [9600, 19200, 38400, 115200]
                ),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )


class NordlineHeatPumpOptionsFlow(config_entries.OptionsFlow):
    """Configure Indoor Room Temperature P-Control options."""

    def __init__(self, config_entry: config_entries.ConfigEntry | None = None) -> None:
        """Initialize options flow compatibly across HA versions."""
        self._fallback_entry = config_entry

    @property
    def _entry(self) -> config_entries.ConfigEntry:
        """Return active config entry."""
        return getattr(self, "config_entry", None) or self._fallback_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Manage Indoor Temperature P-Control settings."""
        if user_input is not None:
            raw_sensor = user_input.get(CONF_INDOOR_SENSOR)
            cleaned_sensor = str(raw_sensor).strip() if raw_sensor else INDOOR_SENSOR_NONE
            t1 = format_hhmm(parse_hhmm(user_input.get(CONF_ROOM_ADJUST_TIME_1), DEFAULT_ROOM_ADJUST_TIME_1))
            t2 = format_hhmm(parse_hhmm(user_input.get(CONF_ROOM_ADJUST_TIME_2), DEFAULT_ROOM_ADJUST_TIME_2))

            new_options = dict(self._entry.options) if self._entry is not None else {}
            new_options.update(
                {
                    CONF_ROOM_CONTROL_ENABLE: bool(
                        user_input.get(CONF_ROOM_CONTROL_ENABLE, DEFAULT_ROOM_CONTROL_ENABLE)
                    ),
                    CONF_INDOOR_SENSOR: cleaned_sensor,
                    CONF_ROOM_TARGET_TEMP: round(
                        float(user_input.get(CONF_ROOM_TARGET_TEMP, DEFAULT_ROOM_TARGET_TEMP)), 1
                    ),
                    CONF_ROOM_KP: round(float(user_input.get(CONF_ROOM_KP, DEFAULT_ROOM_KP)), 2),
                    CONF_ROOM_ADJUST_TIME_1: t1,
                    CONF_ROOM_ADJUST_TIME_2: t2,
                }
            )
            return self.async_create_entry(title="", data=new_options)

        opts = dict(self._entry.options) if self._entry is not None else {}
        hub = self.hass.data.get(DOMAIN, {}).get(self._entry.entry_id) if self._entry else None
        rc = getattr(hub, "room_controller", None)

        cur_enable = (
            rc.enabled
            if rc is not None
            else bool(opts.get(CONF_ROOM_CONTROL_ENABLE, DEFAULT_ROOM_CONTROL_ENABLE))
        )
        cur_sensor = (
            rc.indoor_sensor
            if rc is not None
            else str(opts.get(CONF_INDOOR_SENSOR, DEFAULT_INDOOR_SENSOR))
        )
        cur_target = (
            rc.room_target_temp
            if rc is not None
            else float(opts.get(CONF_ROOM_TARGET_TEMP, DEFAULT_ROOM_TARGET_TEMP))
        )
        cur_kp = (
            rc.kp if rc is not None else float(opts.get(CONF_ROOM_KP, DEFAULT_ROOM_KP))
        )
        cur_t1 = (
            f"{format_hhmm(rc.adjust_time_1)}:00"
            if rc is not None
            else f"{opts.get(CONF_ROOM_ADJUST_TIME_1, DEFAULT_ROOM_ADJUST_TIME_1)}:00"[:8]
        )
        cur_t2 = (
            f"{format_hhmm(rc.adjust_time_2)}:00"
            if rc is not None
            else f"{opts.get(CONF_ROOM_ADJUST_TIME_2, DEFAULT_ROOM_ADJUST_TIME_2)}:00"[:8]
        )

        sensor_desc = (
            {"suggested_value": cur_sensor}
            if cur_sensor and cur_sensor != INDOOR_SENSOR_NONE
            else {}
        )

        schema = vol.Schema(
            {
                vol.Required(CONF_ROOM_CONTROL_ENABLE, default=cur_enable): selector.BooleanSelector(),
                vol.Optional(CONF_INDOOR_SENSOR, description=sensor_desc): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain="sensor",
                        device_class="temperature",
                    )
                ),
                vol.Required(CONF_ROOM_TARGET_TEMP, default=cur_target): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=15.0,
                        max=28.0,
                        step=0.1,
                        unit_of_measurement="°C",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_ROOM_KP, default=cur_kp): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.1,
                        max=10.0,
                        step=0.1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_ROOM_ADJUST_TIME_1, default=cur_t1): selector.TimeSelector(),
                vol.Required(CONF_ROOM_ADJUST_TIME_2, default=cur_t2): selector.TimeSelector(),
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)

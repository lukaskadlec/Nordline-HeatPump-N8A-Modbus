"""Adaptive Indoor Room Temperature Controller (Discrete Integral I, twice-daily 6h rolling average)."""

from __future__ import annotations

from datetime import datetime, time as dt_time, timedelta, timezone
import logging
import math
import time as sys_time
from typing import Any, Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    EVENT_HOMEASSISTANT_STARTED,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)

from .const import (
    CONF_INDOOR_SENSOR,
    CONF_ROOM_ADJUST_TIME_1,
    CONF_ROOM_ADJUST_TIME_2,
    CONF_ROOM_CONTROL_ENABLE,
    CONF_ROOM_KP,
    CONF_ROOM_TARGET_TEMP,
    DEFAULT_INDOOR_SENSOR,
    DEFAULT_ROOM_ADJUST_TIME_1,
    DEFAULT_ROOM_ADJUST_TIME_2,
    DEFAULT_ROOM_CONTROL_ENABLE,
    DEFAULT_ROOM_KP,
    DEFAULT_ROOM_TARGET_TEMP,
    DOMAIN,
    HEATING_SETPOINT_REG,
    INDOOR_SENSOR_NONE,
    ROOM_AVG_WINDOW_SECONDS,
)
from .hub import NordlineHeatPumpHub

_LOGGER = logging.getLogger(__name__)


def parse_hhmm(val: Any, default_str: str = "01:00") -> dt_time:
    """Parse HH:MM or HH:MM:SS string or time object into datetime.time."""
    if isinstance(val, dt_time):
        return dt_time(hour=val.hour, minute=val.minute)
    if isinstance(val, str) and ":" in val:
        parts = val.strip().split(":")
        try:
            h = int(parts[0])
            m = int(parts[1])
            if 0 <= h <= 23 and 0 <= m <= 59:
                return dt_time(hour=h, minute=m)
        except (ValueError, TypeError):
            pass
    d_parts = default_str.split(":")
    return dt_time(hour=int(d_parts[0]), minute=int(d_parts[1]))


def format_hhmm(val: dt_time) -> str:
    """Format datetime.time as HH:MM."""
    return f"{val.hour:02d}:{val.minute:02d}"


def parse_float_state(state_str: Any) -> float | None:
    """Safely parse a sensor state string into a finite float, or None if unavailable."""
    if state_str is None or state_str in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return None
    try:
        val = float(state_str)
        if math.isfinite(val):
            return val
    except (ValueError, TypeError):
        pass
    return None


def compute_time_weighted_average(
    samples: list[tuple[float, float | None]],
    now_ts: float,
    window_seconds: float = ROOM_AVG_WINDOW_SECONDS,
) -> tuple[float | None, float]:
    """Compute time-weighted average over [now_ts - window_seconds, now_ts].

    Each sample is (unix_timestamp, numeric_value_or_None).
    Intervals where value is None (unavailable/unknown) are excluded from both
    weighted sum and valid duration.
    Returns (average_or_None, valid_coverage_seconds).
    """
    if not samples:
        return None, 0.0

    cutoff = now_ts - window_seconds
    weighted_sum = 0.0
    valid_duration = 0.0

    n = len(samples)
    for i in range(n):
        t_start, val = samples[i]
        t_end = samples[i + 1][0] if (i + 1) < n else now_ts

        seg_start = max(t_start, cutoff)
        seg_end = min(t_end, now_ts)
        if seg_end <= seg_start:
            continue

        if val is not None:
            dt = seg_end - seg_start
            weighted_sum += val * dt
            valid_duration += dt

    if valid_duration <= 0.0:
        last_t, last_val = samples[-1]
        if last_val is not None and last_t >= cutoff:
            return round(last_val, 2), 0.0
        return None, 0.0

    return round(weighted_sum / valid_duration, 2), valid_duration


def prune_samples_with_anchor(
    samples: list[tuple[float, float | None]],
    now_ts: float,
    window_seconds: float = ROOM_AVG_WINDOW_SECONDS,
) -> list[tuple[float, float | None]]:
    """Prune old samples while preserving the latest sample <= cutoff as left-edge anchor."""
    if len(samples) <= 1:
        return samples

    cutoff = now_ts - window_seconds
    anchor_idx = 0
    for idx, (ts, _) in enumerate(samples):
        if ts <= cutoff:
            anchor_idx = idx
        else:
            break

    if anchor_idx > 0:
        return samples[anchor_idx:]
    return samples


def calculate_p_heating_setpoint(
    current_heating_temp: float,
    room_target_temp: float,
    room_avg_temp: float,
    kp: float,
    min_limit: float = 20.0,
    max_limit: float = 50.0,
) -> float:
    """Calculate new Heating Setpoint via discrete integral step: T_current + I * room_error."""
    lo = max(20.0, float(min_limit))
    hi = min(50.0, float(max_limit))
    if lo > hi:
        lo, hi = 20.0, 50.0

    error = float(room_target_temp) - float(room_avg_temp)
    raw_target = float(current_heating_temp) + float(kp) * error
    rounded = round(raw_target * 2.0) / 2.0
    clamped = min(hi, max(lo, rounded))
    # Re-round to 0.5 step in case R08/R09 had 0.1 granularity
    return round(clamped * 2.0) / 2.0


class NordlineRoomController:
    """Manages 6h rolling indoor temperature average and twice-daily discrete I-control of Reg 1192."""

    def __init__(
        self,
        hass: HomeAssistant | None,
        entry: ConfigEntry | None,
        hub: NordlineHeatPumpHub,
    ) -> None:
        """Initialize the room temperature P-controller."""
        self.hass = hass
        self.entry = entry
        self.hub = hub

        opts = dict(entry.options) if entry is not None else {}

        self.enabled: bool = bool(opts.get(CONF_ROOM_CONTROL_ENABLE, DEFAULT_ROOM_CONTROL_ENABLE))
        sensor_opt = opts.get(CONF_INDOOR_SENSOR, DEFAULT_INDOOR_SENSOR)
        self.indoor_sensor: str = (
            str(sensor_opt).strip() if sensor_opt else INDOOR_SENSOR_NONE
        )
        self.room_target_temp: float = float(
            opts.get(CONF_ROOM_TARGET_TEMP, DEFAULT_ROOM_TARGET_TEMP)
        )
        self.kp: float = float(opts.get(CONF_ROOM_KP, DEFAULT_ROOM_KP))
        self.adjust_time_1: dt_time = parse_hhmm(
            opts.get(CONF_ROOM_ADJUST_TIME_1), DEFAULT_ROOM_ADJUST_TIME_1
        )
        self.adjust_time_2: dt_time = parse_hhmm(
            opts.get(CONF_ROOM_ADJUST_TIME_2), DEFAULT_ROOM_ADJUST_TIME_2
        )

        # Rolling 6-hour sample buffer: list of (unix_ts, temp_float_or_None)
        self._samples: list[tuple[float, float | None]] = []
        self.current_indoor_temp: float | None = None
        self.indoor_6h_avg: float | None = None
        self.valid_window_seconds: float = 0.0

        # Diagnostic tracking
        self.last_adjustment_time: str | None = None
        self.last_status: str = "Disabled" if not self.enabled else "Waiting for indoor sensor"

        # Listeners & callbacks
        self._callbacks: set[Callable[[], None]] = set()
        self._unsub_state_listener: Callable[[], None] | None = None
        self._unsub_schedule_1: Callable[[], None] | None = None
        self._unsub_schedule_2: Callable[[], None] | None = None
        self._unsub_periodic: Callable[[], None] | None = None
        self._unsub_started: Callable[[], None] | None = None
        self._updating_options: bool = False

    def register_callback(self, cb: Callable[[], None]) -> Callable[[], None]:
        """Register an entity state update callback."""
        self._callbacks.add(cb)

        def _remove() -> None:
            self._callbacks.discard(cb)

        return _remove

    def _notify(self) -> None:
        """Notify all room controller entities."""
        for cb in list(self._callbacks):
            try:
                cb()
            except Exception as err:
                _LOGGER.error("Error in room controller callback: %s", err)

    async def async_start(self) -> None:
        """Start tracking indoor sensor state and twice-daily schedules."""
        if self.hass is None:
            return

        await self._async_setup_sensor_tracking()
        self._setup_schedule_listeners()

        # Recalculate rolling time-weighted average every 60 seconds
        self._unsub_periodic = async_track_time_interval(
            self.hass,
            self._async_periodic_refresh,
            timedelta(seconds=60),
        )

        # Refresh available sensors & state once Home Assistant finishes full startup
        if not self.hass.is_running:
            self._unsub_started = self.hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STARTED,
                self._async_on_ha_started,
            )

        self._refresh_status_summary()
        self._notify()

    async def async_stop(self) -> None:
        """Clean up all event listeners."""
        for unsub in (
            self._unsub_state_listener,
            self._unsub_schedule_1,
            self._unsub_schedule_2,
            self._unsub_periodic,
            self._unsub_started,
        ):
            if unsub is not None:
                unsub()
        self._unsub_state_listener = None
        self._unsub_schedule_1 = None
        self._unsub_schedule_2 = None
        self._unsub_periodic = None
        self._unsub_started = None

    async def _async_on_ha_started(self, _event: Event) -> None:
        """Re-bootstrap indoor sensor once all integrations have loaded."""
        self._unsub_started = None
        await self._async_setup_sensor_tracking()
        self._notify()

    def get_available_temperature_sensors(self) -> list[str]:
        """Return sorted list of Home Assistant temperature sensor entity_ids (excluding own hub)."""
        options: list[str] = [INDOOR_SENSOR_NONE]
        if self.hass is None:
            if self.indoor_sensor and self.indoor_sensor != INDOOR_SENSOR_NONE:
                options.append(self.indoor_sensor)
            return options

        own_entities: set[str] = set()
        try:
            ent_reg = er.async_get(self.hass)
            for entry in ent_reg.entities.values():
                if entry.platform == DOMAIN:
                    own_entities.add(entry.entity_id)
        except Exception:
            pass

        discovered: list[str] = []
        for state in self.hass.states.async_all("sensor"):
            eid = state.entity_id
            if eid in own_entities or "nordline_heat_pump" in eid:
                continue
            attrs = state.attributes or {}
            dev_class = attrs.get(ATTR_DEVICE_CLASS)
            unit = attrs.get(ATTR_UNIT_OF_MEASUREMENT)
            if dev_class == "temperature" or unit in (
                UnitOfTemperature.CELSIUS,
                UnitOfTemperature.FAHRENHEIT,
                "°C",
                "°F",
            ):
                discovered.append(eid)

        discovered.sort()
        options.extend(discovered)

        # Always keep currently selected entity in options so HA never invalidates it during boot
        if (
            self.indoor_sensor
            and self.indoor_sensor != INDOOR_SENSOR_NONE
            and self.indoor_sensor not in options
        ):
            options.append(self.indoor_sensor)

        return options

    def get_heating_limits(self) -> tuple[float, float]:
        """Read R08/R09 min/max heating setpoint limits from hub if available."""
        r08 = self.hub.config_data.get("min_heating_setpoint")
        r09 = self.hub.config_data.get("max_heating_setpoint")
        lo = float(r08) if r08 is not None else 20.0
        hi = float(r09) if r09 is not None else 50.0
        return max(20.0, lo), min(50.0, hi)

    def get_current_heating_setpoint(self) -> float | None:
        """Return currently set Heating Setpoint (Reg 1192) from pending write or synced config."""
        cur_pending = self.hub.get_pending_write(HEATING_SETPOINT_REG)
        val = (
            cur_pending
            if cur_pending is not None
            else self.hub.config_data.get("heating_target_temp")
        )
        if val is None:
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    def preview_target_heating_setpoint(self) -> float | None:
        """Return the Heating Setpoint that P-control would compute right now."""
        cur_setpoint = self.get_current_heating_setpoint()
        if self.indoor_6h_avg is None or cur_setpoint is None:
            return None
        lo, hi = self.get_heating_limits()
        return calculate_p_heating_setpoint(
            current_heating_temp=cur_setpoint,
            room_target_temp=self.room_target_temp,
            room_avg_temp=self.indoor_6h_avg,
            kp=self.kp,
            min_limit=lo,
            max_limit=hi,
        )

    def _persist_options(self) -> None:
        """Persist current room controller settings into ConfigEntry.options."""
        if self.hass is None or self.entry is None or self._updating_options:
            return
        new_opts = dict(self.entry.options)
        new_opts.pop("room_base_heating_temp", None)
        new_opts.update(
            {
                CONF_ROOM_CONTROL_ENABLE: self.enabled,
                CONF_INDOOR_SENSOR: self.indoor_sensor,
                CONF_ROOM_TARGET_TEMP: self.room_target_temp,
                CONF_ROOM_KP: self.kp,
                CONF_ROOM_ADJUST_TIME_1: format_hhmm(self.adjust_time_1),
                CONF_ROOM_ADJUST_TIME_2: format_hhmm(self.adjust_time_2),
            }
        )
        if new_opts == dict(self.entry.options):
            return
        self._updating_options = True
        try:
            self.hass.config_entries.async_update_entry(self.entry, options=new_opts)
        finally:
            self._updating_options = False

    async def async_apply_options(self, options: dict[str, Any]) -> None:
        """Apply updated options from OptionsFlow without reloading the serial port."""
        if self._updating_options:
            return

        prev_sensor = self.indoor_sensor
        prev_t1 = self.adjust_time_1
        prev_t2 = self.adjust_time_2

        if CONF_ROOM_CONTROL_ENABLE in options:
            self.enabled = bool(options[CONF_ROOM_CONTROL_ENABLE])
        if CONF_INDOOR_SENSOR in options:
            raw_s = options[CONF_INDOOR_SENSOR]
            self.indoor_sensor = str(raw_s).strip() if raw_s else INDOOR_SENSOR_NONE
        if CONF_ROOM_TARGET_TEMP in options:
            self.room_target_temp = round(float(options[CONF_ROOM_TARGET_TEMP]), 1)
        if CONF_ROOM_KP in options:
            self.kp = round(float(options[CONF_ROOM_KP]), 2)
        if CONF_ROOM_ADJUST_TIME_1 in options:
            self.adjust_time_1 = parse_hhmm(options[CONF_ROOM_ADJUST_TIME_1], DEFAULT_ROOM_ADJUST_TIME_1)
        if CONF_ROOM_ADJUST_TIME_2 in options:
            self.adjust_time_2 = parse_hhmm(options[CONF_ROOM_ADJUST_TIME_2], DEFAULT_ROOM_ADJUST_TIME_2)

        if self.indoor_sensor != prev_sensor:
            await self._async_setup_sensor_tracking()

        if self.adjust_time_1 != prev_t1 or self.adjust_time_2 != prev_t2:
            self._setup_schedule_listeners()

        self._refresh_status_summary()
        self._notify()

    async def async_set_enabled(self, enabled: bool, persist: bool = True) -> None:
        """Enable or disable automatic room temperature P-control."""
        self.enabled = bool(enabled)
        self._refresh_status_summary()
        if persist:
            self._persist_options()
        self._notify()

    async def async_set_indoor_sensor(self, entity_id: str, persist: bool = True) -> None:
        """Select a new Home Assistant indoor temperature sensor entity."""
        cleaned = str(entity_id).strip() if entity_id else INDOOR_SENSOR_NONE
        if cleaned == self.indoor_sensor and self._unsub_state_listener is not None:
            return
        self.indoor_sensor = cleaned
        await self._async_setup_sensor_tracking()
        self._refresh_status_summary()
        if persist:
            self._persist_options()
        self._notify()

    async def async_set_room_target_temp(self, value: float, persist: bool = True) -> None:
        """Update target indoor room temperature."""
        self.room_target_temp = round(float(value), 1)
        if persist:
            self._persist_options()
        self._notify()

    async def async_set_kp(self, value: float, persist: bool = True) -> None:
        """Update proportional gain P value."""
        self.kp = round(float(value), 2)
        if persist:
            self._persist_options()
        self._notify()

    async def async_set_adjust_time(self, slot: int, value: dt_time, persist: bool = True) -> None:
        """Update daily evaluation time 1 or 2."""
        clean_time = dt_time(hour=value.hour, minute=value.minute)
        if slot == 1:
            self.adjust_time_1 = clean_time
        else:
            self.adjust_time_2 = clean_time
        self._setup_schedule_listeners()
        if persist:
            self._persist_options()
        self._notify()

    def _refresh_status_summary(self) -> None:
        """Update human-readable status when idle (without overwriting recent action msg)."""
        if not self.enabled:
            self.last_status = "Disabled"
            return
        if not self.indoor_sensor or self.indoor_sensor == INDOOR_SENSOR_NONE:
            self.last_status = "No indoor sensor selected"
            return
        if self.last_adjustment_time is None:
            if self.indoor_6h_avg is not None:
                self.last_status = (
                    f"Ready (6h avg {self.indoor_6h_avg:.1f} °C, "
                    f"next at {format_hhmm(self.adjust_time_1)}/{format_hhmm(self.adjust_time_2)})"
                )
            else:
                self.last_status = f"Waiting for valid reading from {self.indoor_sensor}"

    async def _async_setup_sensor_tracking(self) -> None:
        """Subscribe to state changes of selected indoor sensor and bootstrap 6h history."""
        if self._unsub_state_listener is not None:
            self._unsub_state_listener()
            self._unsub_state_listener = None

        self._samples.clear()
        self.current_indoor_temp = None
        self.indoor_6h_avg = None
        self.valid_window_seconds = 0.0

        if (
            self.hass is None
            or not self.indoor_sensor
            or self.indoor_sensor == INDOOR_SENSOR_NONE
        ):
            return

        now_ts = sys_time.time()

        # 1. Bootstrap 6h rolling history from Home Assistant recorder if available
        bootstrapped = await self._async_bootstrap_from_recorder(self.indoor_sensor, now_ts)

        # 2. Seed or append current live state from hass.states
        cur_state: State | None = self.hass.states.get(self.indoor_sensor)
        if cur_state is not None:
            val = parse_float_state(cur_state.state)
            self.current_indoor_temp = val
            if not bootstrapped:
                changed_ts = (
                    cur_state.last_changed.timestamp()
                    if cur_state.last_changed is not None
                    else now_ts
                )
                self._samples.append((min(changed_ts, now_ts), val))
            else:
                if not self._samples or self._samples[-1][1] != val:
                    self._samples.append((now_ts, val))

        self._recompute_average(now_ts)

        # 3. Track live state changes going forward
        self._unsub_state_listener = async_track_state_change_event(
            self.hass,
            [self.indoor_sensor],
            self._async_on_sensor_state_change,
        )

    async def _async_bootstrap_from_recorder(self, entity_id: str, now_ts: float) -> bool:
        """Load the last 6 hours of sensor states from HA recorder if available."""
        if self.hass is None or "recorder" not in self.hass.config.components:
            return False

        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.history import state_changes_during_period

            end_dt = datetime.fromtimestamp(now_ts, tz=timezone.utc)
            start_dt = end_dt - timedelta(seconds=ROOM_AVG_WINDOW_SECONDS)

            def _fetch() -> dict[str, list[State]]:
                return state_changes_during_period(
                    self.hass,
                    start_dt,
                    end_dt,
                    entity_id,
                    no_attributes=True,
                    include_start_time_state=True,
                )

            history_map = await get_instance(self.hass).async_add_executor_job(_fetch)
            states = history_map.get(entity_id, [])
            if not states:
                return False

            loaded: list[tuple[float, float | None]] = []
            for st in states:
                ts = st.last_updated.timestamp() if st.last_updated else now_ts
                val = parse_float_state(st.state)
                loaded.append((ts, val))

            loaded.sort(key=lambda item: item[0])
            self._samples = prune_samples_with_anchor(loaded, now_ts, ROOM_AVG_WINDOW_SECONDS)
            _LOGGER.debug(
                "Bootstrapped %d historical samples (6h window) for %s",
                len(self._samples),
                entity_id,
            )
            return len(self._samples) > 0
        except Exception as err:
            _LOGGER.debug("Recorder 6h bootstrap skipped for %s: %s", entity_id, err)
            return False

    @callback
    def _async_on_sensor_state_change(self, event: Event) -> None:
        """Record a new indoor temperature state sample."""
        new_state: State | None = event.data.get("new_state")
        now_ts = sys_time.time()
        val = parse_float_state(new_state.state if new_state is not None else None)
        self.current_indoor_temp = val
        self.record_sample(val, now_ts)
        self._refresh_status_summary()
        self._notify()

    def record_sample(self, value: float | None, timestamp: float | None = None) -> None:
        """Record a timestamped temperature sample (or None on unavailable) and update 6h average."""
        now_ts = sys_time.time() if timestamp is None else float(timestamp)
        self._samples.append((now_ts, value))
        self._recompute_average(now_ts)

    def _recompute_average(self, now_ts: float | None = None) -> None:
        """Prune >6h samples (retaining anchor) and recompute time-weighted 6h average."""
        ts = sys_time.time() if now_ts is None else float(now_ts)
        self._samples = prune_samples_with_anchor(self._samples, ts, ROOM_AVG_WINDOW_SECONDS)
        self.indoor_6h_avg, self.valid_window_seconds = compute_time_weighted_average(
            self._samples, ts, ROOM_AVG_WINDOW_SECONDS
        )

    @callback
    def _async_periodic_refresh(self, _now: datetime) -> None:
        """Refresh time-weighted 6h rolling average every minute."""
        if not self.indoor_sensor or self.indoor_sensor == INDOOR_SENSOR_NONE:
            return
        if not self._samples and self.hass is not None:
            st = self.hass.states.get(self.indoor_sensor)
            if st is not None:
                val = parse_float_state(st.state)
                self.current_indoor_temp = val
                self._samples.append((sys_time.time(), val))

        prev_avg = self.indoor_6h_avg
        self._recompute_average()
        if self.indoor_6h_avg != prev_avg:
            self._refresh_status_summary()
            self._notify()

    def _setup_schedule_listeners(self) -> None:
        """Register twice-daily local time triggers."""
        if self._unsub_schedule_1 is not None:
            self._unsub_schedule_1()
            self._unsub_schedule_1 = None
        if self._unsub_schedule_2 is not None:
            self._unsub_schedule_2()
            self._unsub_schedule_2 = None

        if self.hass is None:
            return

        self._unsub_schedule_1 = async_track_time_change(
            self.hass,
            self._async_scheduled_trigger,
            hour=self.adjust_time_1.hour,
            minute=self.adjust_time_1.minute,
            second=0,
        )

        if (self.adjust_time_2.hour, self.adjust_time_2.minute) != (
            self.adjust_time_1.hour,
            self.adjust_time_1.minute,
        ):
            self._unsub_schedule_2 = async_track_time_change(
                self.hass,
                self._async_scheduled_trigger,
                hour=self.adjust_time_2.hour,
                minute=self.adjust_time_2.minute,
                second=0,
            )

    @callback
    def _async_scheduled_trigger(self, now: datetime) -> None:
        """Handle scheduled twice-daily P-control evaluation."""
        self.evaluate_and_apply(now_ts=sys_time.time(), label=now.strftime("%H:%M"))

    def evaluate_and_apply(self, now_ts: float | None = None, label: str | None = None) -> bool:
        """Evaluate 6h indoor average and step Reg 1192 from its current setpoint. Returns True if written."""
        ts = sys_time.time() if now_ts is None else float(now_ts)
        time_label = label or datetime.now().strftime("%H:%M")

        if not self.enabled:
            self.last_status = "Disabled"
            return False

        if not self.indoor_sensor or self.indoor_sensor == INDOOR_SENSOR_NONE:
            self.last_status = f"Skipped ({time_label}): No indoor sensor selected"
            self._notify()
            return False

        self._recompute_average(ts)
        if self.indoor_6h_avg is None:
            self.last_status = f"Skipped ({time_label}): No valid 6h indoor data"
            _LOGGER.warning(
                "Indoor P-control skipped at %s: no valid 6h average for %s.",
                time_label,
                self.indoor_sensor,
            )
            self._notify()
            return False

        if not self.hub.config_initialized:
            self.last_status = f"Skipped ({time_label}): Waiting for Flag 128 sync"
            _LOGGER.warning("Indoor P-control skipped at %s: hub config not initialized yet.", time_label)
            self._notify()
            return False

        if not self.hub.lcd_emulator_enabled:
            self.last_status = f"Skipped ({time_label}): Physical LCD active"
            _LOGGER.info("Indoor P-control skipped at %s: physical LCD wall unit is active.", time_label)
            self._notify()
            return False

        op_mode = self.hub.config_data.get("operating_mode")
        if op_mode is not None and op_mode not in ("Heating", "Hot Water + Heating"):
            self.last_status = f"Skipped ({time_label}): Mode is {op_mode}"
            _LOGGER.info("Indoor P-control skipped at %s: operating mode is %s.", time_label, op_mode)
            self._notify()
            return False

        power_state = self.hub.config_data.get("power_state")
        timer_1_enable = self.hub.config_data.get("timer_1_enable")
        if power_state is False and not timer_1_enable:
            self.last_status = f"Skipped ({time_label}): Heat pump is OFF"
            _LOGGER.info("Indoor P-control skipped at %s: heat pump power and Timer 1 are OFF.", time_label)
            self._notify()
            return False

        cur_setpoint = self.get_current_heating_setpoint()
        if cur_setpoint is None:
            self.last_status = f"Skipped ({time_label}): Current Heating Setpoint unknown"
            self._notify()
            return False

        lo, hi = self.get_heating_limits()
        new_setpoint = calculate_p_heating_setpoint(
            current_heating_temp=cur_setpoint,
            room_target_temp=self.room_target_temp,
            room_avg_temp=self.indoor_6h_avg,
            kp=self.kp,
            min_limit=lo,
            max_limit=hi,
        )

        self.last_adjustment_time = datetime.now().isoformat(timespec="seconds")

        if abs(new_setpoint - cur_setpoint) < 0.49:
            self.last_status = (
                f"Unchanged at {cur_setpoint:.1f} °C ({time_label}, "
                f"6h avg {self.indoor_6h_avg:.2f} °C)"
            )
            _LOGGER.info(
                "Indoor P-control (%s): 6h avg=%.2f °C, target=%.1f °C -> setpoint unchanged at %.1f °C (0 EEPROM writes).",
                time_label,
                self.indoor_6h_avg,
                self.room_target_temp,
                cur_setpoint,
            )
            self._notify()
            return False

        ok = self.hub.write_parameter(HEATING_SETPOINT_REG, new_setpoint)
        if ok:
            self.last_status = (
                f"Adjusted {cur_setpoint:.1f} -> {new_setpoint:.1f} °C ({time_label}, "
                f"6h avg {self.indoor_6h_avg:.2f} °C)"
            )
            _LOGGER.info(
                "Indoor I-control (%s): 6h avg=%.2f °C (target %.1f °C, I=%.2f) -> Heating Setpoint %.1f -> %.1f °C.",
                time_label,
                self.indoor_6h_avg,
                self.room_target_temp,
                self.kp,
                cur_setpoint,
                new_setpoint,
            )
            self._notify()
            return True

        self.last_status = f"Write failed ({time_label})"
        self._notify()
        return False

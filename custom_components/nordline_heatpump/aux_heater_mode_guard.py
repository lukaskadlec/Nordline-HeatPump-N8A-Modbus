"""Crash-safe Auxiliary Electric Heater (O09) -> Hot Water Operating Mode Guard.

Monitors the live Auxiliary Electric Heater relay telemetry (`O09`) when
`[Temp] Heater - R12 Electric Heating Mode` (`Reg 1202`) is set to `0` (`"Not used"`):
- When `R12 == 0 ("Not used")`, `O09` turns ON, and Operating Mode (Reg 1012) is not
  already `"Hot Water"`, atomically persists the previous mode to Home Assistant
  `.storage` FIRST, then switches Operating Mode to `"Hot Water"`.
- When `O09` turns OFF (or when this guard is disabled, or `R12` changes away from
  `"Not used"` while an override is active), restores the saved previous Operating Mode
  and only clears persisted storage AFTER the PC8002 Master acknowledges the Block 1
  write (or reports a non-`"Hot Water"` mode).
- Survives sudden restarts / power outages: on startup, any persisted saved mode is
  reloaded before serial starts and automatically restored as soon as Flag 128 sync,
  LCD bus authority, and live `O09` telemetry are ready, preventing the heat pump from
  ever being left stuck in `"Hot Water"` mode.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
import time as sys_time
from typing import Any, Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import (
    AUX_HEATER_TELEMETRY_KEY,
    BLOCK_1_SYNC_FLAG,
    CONF_AUX_HEATER_DHW_GUARD_ENABLE,
    DEFAULT_AUX_HEATER_DHW_GUARD_ENABLE,
    DOMAIN,
    ELECTRIC_HEATING_MODE_KEY,
    ELECTRIC_HEATING_MODE_NOT_USED,
    ELECTRIC_HEATING_MODE_REG,
    HOT_WATER_MODE,
    OPERATING_MODE_KEY,
    OPERATING_MODE_REG,
    VALID_OPERATING_MODES,
)
from .hub import NordlineHeatPumpHub

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
WATCHDOG_INTERVAL_SECONDS = 15
WRITE_ACK_TIMEOUT_SECONDS = 15.0

# EEPROM wear protection against firmware feedback loops (e.g., R12=Waterline toggling O09)
# Cooldown ONLY pauses entering new "Hot Water" overrides; restoring previous mode is NEVER blocked.
RAPID_CYCLE_WINDOW_SECONDS = 300.0
MAX_RAPID_ACTIVATIONS = 3

RESTORABLE_MODES: frozenset[str] = frozenset(
    m for m in VALID_OPERATING_MODES if m != HOT_WATER_MODE
)


def is_aux_heater_on(telemetry: dict[str, Any]) -> bool | None:
    """Return True/False for live Auxiliary Electric Heater (O09), or None if unseen."""
    raw = telemetry.get(AUX_HEATER_TELEMETRY_KEY)
    if raw is None:
        return None
    return bool(raw)


class NordlineAuxHeaterModeGuard:
    """Switches Operating Mode to Hot Water while O09 is ON and safely restores previous mode."""

    def __init__(
        self,
        hass: HomeAssistant | None,
        entry: ConfigEntry | None,
        hub: NordlineHeatPumpHub,
        store: Any | None = None,
        monotonic_fn: Callable[[], float] | None = None,
    ) -> None:
        """Initialize the Auxiliary Electric Heater mode guard."""
        self.hass = hass
        self.entry = entry
        self.hub = hub
        self._monotonic: Callable[[], float] = (
            monotonic_fn if monotonic_fn is not None else sys_time.monotonic
        )

        opts = dict(entry.options) if entry is not None else {}
        self.enabled: bool = bool(
            opts.get(CONF_AUX_HEATER_DHW_GUARD_ENABLE, DEFAULT_AUX_HEATER_DHW_GUARD_ENABLE)
        )

        # Atomic crash-safe persistent store (.storage/nordline_heatpump.aux_heater_mode_guard.*)
        if store is not None:
            self._store = store
        elif hass is not None:
            entry_suffix = f".{entry.entry_id}" if entry is not None else ""
            self._store = Store(
                hass,
                STORAGE_VERSION,
                f"{DOMAIN}.aux_heater_mode_guard{entry_suffix}",
            )
        else:
            self._store = None

        self._store_loaded: bool = self._store is None

        # Persisted override state (survives crashes / sudden power loss)
        self.saved_previous_mode: str | None = None
        self.activated_at: str | None = None

        # In-flight Modbus write confirmation tracking
        self._restore_pending: bool = False
        self._restore_ack_before: int = 0
        self._restore_sync_before: int = 0
        self._restore_sent_ts: float = 0.0

        self._override_write_pending: bool = False
        self._override_ack_before: int = 0
        self._override_sent_ts: float = 0.0

        # EEPROM rapid-cycle circuit breaker (tracks timestamps of entries into Hot Water)
        self._recent_activation_times: list[float] = []
        self._cooldown_logged: bool = False

        # Diagnostic state
        self.last_action_time: str | None = None
        self.last_status: str = "Disabled" if not self.enabled else "Idle (Monitoring O09)"

        # Lifecycle & concurrency control
        self._callbacks: set[Callable[[], None]] = set()
        self._unsub_hub: Callable[[], None] | None = None
        self._unsub_watchdog: Callable[[], None] | None = None
        self._eval_lock = asyncio.Lock()
        self._eval_task: asyncio.Task | None = None
        self._eval_rerun_requested: bool = False
        self._started: bool = False
        self._updating_options: bool = False

    def register_callback(self, cb: Callable[[], None]) -> Callable[[], None]:
        """Register an entity state update callback."""
        self._callbacks.add(cb)

        def _remove() -> None:
            self._callbacks.discard(cb)

        return _remove

    def _notify(self) -> None:
        """Notify all subscribed entities."""
        for cb in list(self._callbacks):
            try:
                cb()
            except Exception as err:
                _LOGGER.error("Error in aux heater mode guard callback: %s", err)

    def _set_status(self, status: str) -> None:
        """Update status string and notify entities only if it changed."""
        if self.last_status != status:
            self.last_status = status
            self._notify()

    @property
    def override_active(self) -> bool:
        """Return True if an active override (or pending crash recovery restore) is tracked."""
        return self.saved_previous_mode is not None

    @property
    def restore_pending(self) -> bool:
        """Return True while waiting for Master Block 1 ACK of a restore write."""
        return self._restore_pending

    @property
    def aux_heater_on(self) -> bool | None:
        """Return live state of Auxiliary Electric Heater (O09), or None if not yet received."""
        return is_aux_heater_on(self.hub.telemetry_data)

    @property
    def r12_mode(self) -> str | None:
        """Return current R12 Electric Heating Mode (Reg 1202), or None if not yet synced."""
        pending = self.hub.get_pending_write(ELECTRIC_HEATING_MODE_REG)
        if pending is not None:
            return str(pending)
        val = self.hub.config_data.get(ELECTRIC_HEATING_MODE_KEY)
        if val is not None:
            return str(val)
        raw = self.hub.config_raw.get(ELECTRIC_HEATING_MODE_REG)
        if raw is not None:
            return ELECTRIC_HEATING_MODE_NOT_USED if raw == 0 else str(raw)
        return None

    @property
    def r12_is_not_used(self) -> bool | None:
        """Return True if R12 (Reg 1202) is 0 ('Not used'), False if another mode, None if unknown."""
        pending = self.hub.get_pending_write(ELECTRIC_HEATING_MODE_REG)
        if pending is not None:
            return pending == 0 or str(pending) == ELECTRIC_HEATING_MODE_NOT_USED
        raw = self.hub.config_raw.get(ELECTRIC_HEATING_MODE_REG)
        if raw is not None:
            return raw == 0
        val = self.hub.config_data.get(ELECTRIC_HEATING_MODE_KEY)
        if val is not None:
            return str(val) == ELECTRIC_HEATING_MODE_NOT_USED
        return None

    def _prune_rapid_activations(self, now_ts: float | None = None) -> None:
        """Remove activation timestamps older than the rapid-cycle window."""
        now = self._monotonic() if now_ts is None else now_ts
        cutoff = now - RAPID_CYCLE_WINDOW_SECONDS
        self._recent_activation_times = [
            ts for ts in self._recent_activation_times if ts > cutoff
        ]
        if len(self._recent_activation_times) < MAX_RAPID_ACTIVATIONS:
            self._cooldown_logged = False

    @property
    def cooldown_active(self) -> bool:
        """Return True if rapid-cycling EEPROM protection is currently throttling new overrides."""
        self._prune_rapid_activations()
        return len(self._recent_activation_times) >= MAX_RAPID_ACTIVATIONS

    async def async_load(self) -> None:
        """Load persisted override state from disk BEFORE serial communication starts."""
        if self._store is None:
            self._store_loaded = True
            return

        try:
            data = await self._store.async_load()
            if isinstance(data, dict):
                saved = data.get("saved_previous_mode")
                if isinstance(saved, str) and saved in RESTORABLE_MODES:
                    self.saved_previous_mode = saved
                    raw_act = data.get("activated_at")
                    self.activated_at = str(raw_act) if raw_act else None
                    _LOGGER.warning(
                        "Recovered persisted Aux Heater Mode Guard state after restart: "
                        "saved_previous_mode='%s' (activated_at=%s). Will restore once heat pump syncs.",
                        self.saved_previous_mode,
                        self.activated_at,
                    )
                    self.last_status = (
                        f"Recovered after restart (pending restore: {self.saved_previous_mode})"
                    )
                elif saved is not None:
                    _LOGGER.warning(
                        "Ignoring invalid persisted saved_previous_mode '%s'; clearing store.",
                        saved,
                    )
                    await self._async_save_persisted_state(None, None)
        except Exception as err:
            _LOGGER.error("Failed to load persisted Aux Heater Mode Guard state: %s", err)
        finally:
            self._store_loaded = True
            self._notify()

    async def _async_save_persisted_state(
        self,
        saved_previous_mode: str | None,
        activated_at: str | None,
    ) -> bool:
        """Atomically persist override state to Home Assistant .storage.

        Returns True on success, False if saving failed.
        """
        if self._store is None:
            return True

        payload = {
            "saved_previous_mode": saved_previous_mode,
            "override_active": saved_previous_mode is not None,
            "activated_at": activated_at,
        }
        try:
            await self._store.async_save(payload)
            return True
        except Exception as err:
            _LOGGER.error(
                "Failed to persist Aux Heater Mode Guard state (%s): %s",
                payload,
                err,
            )
            return False

    def _persist_options(self) -> None:
        """Persist enable switch state into ConfigEntry.options."""
        if self.hass is None or self.entry is None or self._updating_options:
            return
        new_opts = dict(self.entry.options)
        new_opts[CONF_AUX_HEATER_DHW_GUARD_ENABLE] = self.enabled
        if new_opts == dict(self.entry.options):
            return
        self._updating_options = True
        try:
            self.hass.config_entries.async_update_entry(self.entry, options=new_opts)
        finally:
            self._updating_options = False

    async def async_apply_options(self, options: dict[str, Any]) -> None:
        """Apply updated options without serial reconnect."""
        if self._updating_options:
            return
        if CONF_AUX_HEATER_DHW_GUARD_ENABLE in options:
            new_enabled = bool(options[CONF_AUX_HEATER_DHW_GUARD_ENABLE])
            if new_enabled != self.enabled:
                self.enabled = new_enabled
                if self.enabled:
                    self._recent_activation_times.clear()
                    self._cooldown_logged = False
                self._notify()
                await self.async_check_and_update()

    async def async_set_enabled(self, enabled: bool, persist: bool = True) -> None:
        """Enable or disable the Auxiliary Electric Heater Hot Water mode guard."""
        self.enabled = bool(enabled)
        if self.enabled:
            # Manual re-enable resets rapid-cycle protection
            self._recent_activation_times.clear()
            self._cooldown_logged = False
        if persist:
            self._persist_options()
        self._notify()
        if self._store_loaded:
            await self.async_check_and_update()

    async def async_start(self) -> None:
        """Subscribe to hub telemetry/sync updates and start the recovery watchdog."""
        if not self._store_loaded:
            await self.async_load()

        self._started = True

        if self._unsub_hub is None:
            self._unsub_hub = self.hub.register_callback(self._on_hub_update)

        if self.hass is not None and self._unsub_watchdog is None:
            self._unsub_watchdog = async_track_time_interval(
                self.hass,
                self._async_watchdog_tick,
                timedelta(seconds=WATCHDOG_INTERVAL_SECONDS),
            )

        await self.async_check_and_update()

    async def async_stop(self) -> None:
        """Detach listeners without deleting crash-recovery storage."""
        self._started = False
        if self._unsub_hub is not None:
            self._unsub_hub()
            self._unsub_hub = None
        if self._unsub_watchdog is not None:
            self._unsub_watchdog()
            self._unsub_watchdog = None
        if self._eval_task is not None and not self._eval_task.done():
            self._eval_task.cancel()
            try:
                await self._eval_task
            except asyncio.CancelledError:
                pass
            self._eval_task = None

    def _on_hub_update(self) -> None:
        """React to hub telemetry, config block sync, ACK, or LCD watchdog transitions."""
        self._schedule_evaluate()

    @callback
    def _async_watchdog_tick(self, _now: datetime) -> None:
        """Periodically retry pending restores/overrides or clear expired cooldowns."""
        if (
            self.saved_previous_mode is not None
            or self._restore_pending
            or self._override_write_pending
            or bool(self._recent_activation_times)
        ):
            self._schedule_evaluate()

    def _schedule_evaluate(self) -> None:
        """Schedule serialized evaluation on the event loop without stacking tasks."""
        if not self._started:
            return
        if self._eval_task is not None and not self._eval_task.done():
            self._eval_rerun_requested = True
            return
        if self.hass is not None and hasattr(self.hass, "async_create_task"):
            self._eval_task = self.hass.async_create_task(self._async_run_eval_loop())
        else:
            try:
                loop = asyncio.get_running_loop()
                self._eval_task = loop.create_task(self._async_run_eval_loop())
            except RuntimeError:
                pass

    async def _async_run_eval_loop(self) -> None:
        """Drain coalesced evaluation triggers sequentially."""
        while True:
            self._eval_rerun_requested = False
            await self.async_check_and_update()
            if not self._eval_rerun_requested or not self._started:
                break

    async def async_check_and_update(self, now_ts: float | None = None) -> str:
        """Check live O09 electric heater state and manage Operating Mode transitions.

        Returns a short action code describing what happened:
        - "not_ready": store/hub/telemetry not ready yet
        - "waiting_ack": waiting for Master Block 1 ACK
        - "switched_to_hot_water": persisted previous mode and wrote Hot Water
        - "restore_requested": wrote saved previous mode (waiting for Master ACK)
        - "restore_confirmed": Master ACKed restore and cleared persisted storage
        - "cleared_already_restored": mode was already != Hot Water; cleared storage (0 writes)
        - "cooldown": rapid-cycle protection throttled entering Hot Water
        - "noop": no state change required
        """
        async with self._eval_lock:
            return await self._async_evaluate_locked(now_ts=now_ts)

    async def _async_evaluate_locked(self, now_ts: float | None = None) -> str:
        """Serialized core state machine."""
        if not self._store_loaded:
            return "not_ready"

        now = self._monotonic() if now_ts is None else float(now_ts)
        self._prune_rapid_activations(now)

        # ------------------------------------------------------------------
        # 1. Track confirmation / retry of an in-flight RESTORE write
        # ------------------------------------------------------------------
        if self._restore_pending:
            ack_count = self.hub.block_ack_counts.get(BLOCK_1_SYNC_FLAG, 0)
            sync_count = self.hub.master_block_sync_counts.get(1, 0)
            current_mode = self.hub.config_data.get(OPERATING_MODE_KEY)

            ack_confirmed = (
                ack_count > self._restore_ack_before
                and not self.hub.is_pending_write(OPERATING_MODE_REG)
                and current_mode != HOT_WATER_MODE
            )
            master_sync_confirmed = (
                sync_count > self._restore_sync_before
                and not self.hub.is_pending_write(OPERATING_MODE_REG)
                and current_mode != HOT_WATER_MODE
            )

            if ack_confirmed or master_sync_confirmed:
                restored_mode = self.saved_previous_mode
                self._restore_pending = False
                self.saved_previous_mode = None
                self.activated_at = None
                await self._async_save_persisted_state(None, None)
                self.last_action_time = datetime.now().isoformat(timespec="seconds")
                r12_ok = self.r12_is_not_used is True
                if not self.enabled:
                    self._set_status(f"Disabled (restored {restored_mode})")
                elif self.r12_is_not_used is False:
                    self._set_status(
                        f"Inactive: R12 is {self.r12_mode} (restored {restored_mode})"
                    )
                else:
                    self._set_status(f"Restored {restored_mode}")
                _LOGGER.info(
                    "Confirmed restore of Operating Mode -> '%s'; cleared crash-recovery store.",
                    restored_mode,
                )
                self._notify()
                # Check if O09 turned back ON while we were restoring (only when R12 == 0)
                if self.enabled and r12_ok and self.aux_heater_on is True:
                    # Fall through to handle new ON state
                    pass
                else:
                    return "restore_confirmed"

            elif (now - self._restore_sent_ts) < WRITE_ACK_TIMEOUT_SECONDS:
                return "waiting_ack"

            else:
                # Timeout waiting for ACK!
                if not (
                    self.hub.is_connected
                    and self.hub.config_initialized
                    and self.hub.lcd_emulator_enabled
                ):
                    # Bus disconnected or physical LCD active; wait until control returns
                    self._set_status(
                        f"Waiting for bus to restore {self.saved_previous_mode}"
                    )
                    return "waiting_ack"

                if self.hub.is_block_sync_pending(BLOCK_1_SYNC_FLAG):
                    # Flag 0x0002 is still queued for the Master; don't double-write
                    return "waiting_ack"

                # Flag disappeared without confirmation — explicitly retry restore write
                # (Never trust our own unacknowledged optimistic config_data value!)
                target_mode = self.saved_previous_mode
                if target_mode is not None:
                    _LOGGER.warning(
                        "Timed out waiting for Block 1 ACK while restoring '%s'; retrying write.",
                        target_mode,
                    )
                    return self._issue_restore_write(target_mode, now)

                self._restore_pending = False

        # ------------------------------------------------------------------
        # 2. Track confirmation / timeout of an in-flight HOT WATER write
        # ------------------------------------------------------------------
        if self._override_write_pending:
            ack_count = self.hub.block_ack_counts.get(BLOCK_1_SYNC_FLAG, 0)
            if (
                ack_count > self._override_ack_before
                and not self.hub.is_pending_write(OPERATING_MODE_REG)
            ):
                self._override_write_pending = False
            elif (now - self._override_sent_ts) < WRITE_ACK_TIMEOUT_SECONDS:
                return "waiting_ack"
            else:
                self._override_write_pending = False

        # ------------------------------------------------------------------
        # 3. Verify hub & bus readiness
        # ------------------------------------------------------------------
        if not self.hub.config_initialized:
            if self.saved_previous_mode is not None:
                self._set_status(
                    f"Waiting for Flag 128 sync (pending restore: {self.saved_previous_mode})"
                )
            elif self.enabled:
                self._set_status("Waiting for Flag 128 sync")
            else:
                self._set_status("Disabled")
            return "not_ready"

        if not self.hub.is_connected:
            if self.saved_previous_mode is not None:
                self._set_status(
                    f"Disconnected (pending restore: {self.saved_previous_mode})"
                )
            elif self.enabled:
                self._set_status("Waiting for serial connection")
            else:
                self._set_status("Disabled")
            return "not_ready"

        if not self.hub.lcd_emulator_enabled:
            if self.saved_previous_mode is not None:
                self._set_status(
                    f"Physical LCD active (pending restore: {self.saved_previous_mode})"
                )
            elif self.enabled:
                self._set_status("Waiting: Physical LCD active")
            else:
                self._set_status("Disabled")
            return "not_ready"

        heater_on = self.aux_heater_on
        current_mode = self.hub.config_data.get(OPERATING_MODE_KEY)
        r12_not_used = self.r12_is_not_used

        if current_mode not in VALID_OPERATING_MODES:
            return "not_ready"

        # Guard is only active when both enabled AND R12 (Reg 1202) == 0 ("Not used")
        guard_active = self.enabled and (r12_not_used is True)

        # If we have no saved override and feature is disabled, nothing to do
        if not self.enabled and self.saved_previous_mode is None:
            self._set_status("Disabled")
            return "noop"

        # If R12 is explicitly NOT "Not used" (e.g. Waterline or Water tank) and no restore is owed
        if r12_not_used is False and self.saved_previous_mode is None:
            self._set_status(f"Inactive (R12 is {self.r12_mode}; requires Not used)")
            return "noop"

        # If R12 has not been synced yet (e.g. Block 3 missing)
        if r12_not_used is None:
            if self.saved_previous_mode is not None and (not self.enabled or heater_on is False):
                # Still restore a persisted crash-recovery override even if Block 3 hasn't arrived
                pass
            else:
                self._set_status("Waiting for R12 config")
                return "not_ready"

        # Wait for at least one O09 telemetry frame before acting
        # (Exception: if guard is inactive via switch OFF or R12 != 0 while override is active, restore immediately!)
        if heater_on is None and guard_active:
            if self.saved_previous_mode is not None:
                self._set_status(
                    f"Waiting for O09 telemetry (saved: {self.saved_previous_mode})"
                )
            else:
                self._set_status("Waiting for O09 telemetry")
            return "not_ready"

        # ------------------------------------------------------------------
        # 4. Decision logic
        # ------------------------------------------------------------------

        # CASE A: Saved override exists AND (guard disabled OR R12 != Not used OR electric heater is OFF) -> RESTORE!
        should_restore = (
            not self.enabled
            or r12_not_used is False
            or heater_on is False
        )
        if self.saved_previous_mode is not None and should_restore:
            if current_mode != HOT_WATER_MODE:
                # Heat pump is already out of Hot Water mode (e.g., manual change on physical LCD,
                # or crash occurred before Hot Water write landed / after restore landed).
                prev = self.saved_previous_mode
                self.saved_previous_mode = None
                self.activated_at = None
                await self._async_save_persisted_state(None, None)
                if not self.enabled:
                    self._set_status("Disabled")
                elif r12_not_used is False:
                    self._set_status(f"Inactive (R12 is {self.r12_mode}; requires Not used)")
                else:
                    self._set_status(f"Cleared saved '{prev}' (mode already {current_mode})")
                _LOGGER.info(
                    "Aux Heater Mode Guard cleared saved mode '%s' with 0 EEPROM writes "
                    "(heat pump is already in '%s').",
                    prev,
                    current_mode,
                )
                self._notify()
                return "cleared_already_restored"

            # Wait if another Block 1 write is currently mid-flight so our ACK is unambiguous
            if (
                self.hub.is_pending_write(OPERATING_MODE_REG)
                or self.hub.is_block_sync_pending(BLOCK_1_SYNC_FLAG)
            ):
                return "waiting_ack"

            return self._issue_restore_write(self.saved_previous_mode, now)

        # CASE B: Guard active (enabled + R12 == Not used) AND electric heater (O09) is ON -> Ensure HOT WATER mode!
        if guard_active and heater_on is True:
            if self.saved_previous_mode is not None:
                if current_mode == HOT_WATER_MODE:
                    self._set_status(
                        f"Active: Hot Water (saved: {self.saved_previous_mode})"
                    )
                    return "noop"

                # Mode is not Hot Water even though saved_previous_mode exists
                # (e.g., crash right between disk save and Modbus write, or manual mode change).
                if (
                    self.hub.is_pending_write(OPERATING_MODE_REG)
                    or self.hub.is_block_sync_pending(BLOCK_1_SYNC_FLAG)
                ):
                    return "waiting_ack"

                if len(self._recent_activation_times) >= MAX_RAPID_ACTIVATIONS:
                    if not self._cooldown_logged:
                        _LOGGER.warning(
                            "Aux Heater Mode Guard paused re-entering Hot Water due to rapid "
                            "cycling (%d activations in %.0fs). Will still restore when O09 turns off.",
                            len(self._recent_activation_times),
                            RAPID_CYCLE_WINDOW_SECONDS,
                        )
                        self._cooldown_logged = True
                    self._set_status("Cooldown (rapid cycling protection)")
                    return "cooldown"

                # If user switched baseline mode while O09 is ON, persist updated previous mode first
                if current_mode != self.saved_previous_mode:
                    new_act = datetime.now().isoformat(timespec="seconds")
                    saved_ok = await self._async_save_persisted_state(current_mode, new_act)
                    if not saved_ok:
                        self._set_status("Storage write failed (override aborted)")
                        return "noop"
                    self.saved_previous_mode = current_mode
                    self.activated_at = new_act

                return self._issue_hot_water_write(self.saved_previous_mode, now)

            # No saved override yet
            if current_mode == HOT_WATER_MODE:
                # Already in Hot Water natively -> never overwrite or record Hot Water as previous!
                self._set_status("Aux heater ON (already in Hot Water)")
                return "noop"

            if (
                self.hub.is_pending_write(OPERATING_MODE_REG)
                or self.hub.is_block_sync_pending(BLOCK_1_SYNC_FLAG)
            ):
                return "waiting_ack"

            if len(self._recent_activation_times) >= MAX_RAPID_ACTIVATIONS:
                if not self._cooldown_logged:
                    _LOGGER.warning(
                        "Aux Heater Mode Guard paused entering Hot Water due to rapid cycling "
                        "(%d activations in %.0fs) to protect PC8002 EEPROM.",
                        len(self._recent_activation_times),
                        RAPID_CYCLE_WINDOW_SECONDS,
                    )
                    self._cooldown_logged = True
                self._set_status("Cooldown (rapid cycling protection)")
                return "cooldown"

            # CRASH-SAFE ORDERING: Persist previous mode to disk FIRST, THEN write Hot Water!
            activated_at = datetime.now().isoformat(timespec="seconds")
            saved_ok = await self._async_save_persisted_state(current_mode, activated_at)
            if not saved_ok:
                _LOGGER.error(
                    "Aborting switch to Hot Water because previous mode '%s' could not be persisted.",
                    current_mode,
                )
                self._set_status("Storage write failed (override aborted)")
                return "noop"

            self.saved_previous_mode = current_mode
            self.activated_at = activated_at

            result = self._issue_hot_water_write(current_mode, now)
            if result != "switched_to_hot_water":
                # Roll back persisted state if write_parameter rejected the write immediately
                self.saved_previous_mode = None
                self.activated_at = None
                await self._async_save_persisted_state(None, None)
                self._notify()
            return result

        # CASE C: Guard active (enabled + R12 == Not used), O09 is OFF, no saved override -> Idle monitoring
        if self.last_status.startswith(
            ("Waiting", "Disabled", "Inactive", "Aux heater ON", "Cooldown")
        ):
            self._set_status("Idle (Monitoring O09)")
        return "noop"

    def _issue_hot_water_write(self, previous_mode: str, now_ts: float) -> str:
        """Stage Operating Mode -> Hot Water write to Block 1."""
        ack_before = self.hub.block_ack_counts.get(BLOCK_1_SYNC_FLAG, 0)
        ok = self.hub.write_parameter(OPERATING_MODE_REG, HOT_WATER_MODE)
        if not ok:
            self._set_status("Switch to Hot Water failed")
            return "noop"

        self._recent_activation_times.append(now_ts)
        self._override_write_pending = True
        self._override_ack_before = ack_before
        self._override_sent_ts = now_ts
        self.last_action_time = datetime.now().isoformat(timespec="seconds")
        self._set_status(f"Active: Hot Water (saved: {previous_mode})")
        _LOGGER.info(
            "Aux heater (O09) is ON: persisted previous Operating Mode '%s' and switched to '%s'.",
            previous_mode,
            HOT_WATER_MODE,
        )
        self._notify()
        return "switched_to_hot_water"

    def _issue_restore_write(self, target_mode: str, now_ts: float) -> str:
        """Stage Operating Mode -> target_mode restore write (keeps persisted state until ACK)."""
        ack_before = self.hub.block_ack_counts.get(BLOCK_1_SYNC_FLAG, 0)
        sync_before = self.hub.master_block_sync_counts.get(1, 0)
        ok = self.hub.write_parameter(OPERATING_MODE_REG, target_mode)
        if not ok:
            self._set_status(f"Restore write failed (will retry: {target_mode})")
            return "noop"

        self._restore_pending = True
        self._restore_ack_before = ack_before
        self._restore_sync_before = sync_before
        self._restore_sent_ts = now_ts
        self._set_status(f"Restoring {target_mode}...")
        _LOGGER.info(
            "Aux heater (O09) is OFF or guard inactive (enabled=%s, R12=%s): restoring Operating Mode -> '%s'.",
            self.enabled,
            self.r12_mode,
            target_mode,
        )
        self._notify()
        return "restore_requested"

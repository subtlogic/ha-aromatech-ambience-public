"""Restart-safe Boost control and restore storage."""

import asyncio
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
import re

from homeassistant.components import persistent_notification
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from . import protocol


RESTORE_ATTEMPTS = 3
RESTORE_RETRY_SECONDS = 20

_SCHEDULE_REQUIRED = "Boost needs a whole-hour timed schedule; set one in the AromaTech app."
_SCHEDULE_UNREAD = "Boost could not read the full schedule from the device; try again."
_SCHEDULE_COUNT = (
    "Boost works only with exactly one schedule; this device has {count}. "
    "Keep a single whole-hour timed schedule in the AromaTech app."
)
_SCHEDULE_MINUTES = "Boost needs whole-hour start and end times; set them in the AromaTech app."
_SCHEDULE_EQUAL = (
    "Boost needs a timed schedule with different start and end hours; "
    "set one in the AromaTech app."
)
_SCHEDULE_FIELDS = ("intensity", "start_hour", "end_hour")

# datetime.fromisoformat accepts arbitrary date separators and normalizes offsets.
_ISO_TIME_WITH_OFFSET = re.compile(r"T[0-9:.,]+(?:Z|[+-](?:[01][0-9]|2[0-3])(?::?[0-5][0-9])?)\Z")


@dataclass(frozen=True)
class RestorePoint:
    """Power and schedule values to restore after a boost."""

    power: bool
    intensity: int
    start_hour: int
    end_hour: int

    def to_dict(self) -> dict:
        """Return the restore point as a storage record."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data) -> "RestorePoint":
        """Read a restore point from a validated storage record."""
        if not isinstance(data, dict) or data.keys() != {
            "power", "intensity", "start_hour", "end_hour"
        }:
            raise ValueError("Invalid Boost restore record")
        if type(data["power"]) is not bool:
            raise ValueError("Invalid Boost restore power")
        intensity = data["intensity"]
        if type(intensity) is not int or not 1 <= intensity <= 5:
            raise ValueError("Invalid Boost restore intensity")
        start_hour, end_hour = data["start_hour"], data["end_hour"]
        if (
            type(start_hour) is not int
            or type(end_hour) is not int
            or not 0 <= start_hour <= 23
            or not 0 <= end_hour <= 23
            or start_hour == end_hour
        ):
            raise ValueError("Invalid Boost restore window")
        return cls(**data)


def validate(data) -> dict | None:
    """Return a detached Boost record from a version 1 storage envelope."""
    if data is None:
        return None
    if (
        not isinstance(data, dict)
        or data.keys() != {"version", "boost"}
        or type(data["version"]) is not int
        or data["version"] != 1
    ):
        raise ValueError("Invalid or unsupported Boost storage envelope")

    record = data["boost"]
    if record is None:
        return None
    if not isinstance(record, dict) or record.keys() != {"phase", "ends_at", "restore"}:
        raise ValueError("Invalid Boost storage record")
    phase, ends_at = record["phase"], record["ends_at"]
    if not isinstance(phase, str) or phase not in ("active", "restoring"):
        raise ValueError("Invalid Boost phase")
    if (
        not isinstance(ends_at, str)
        or not _ISO_TIME_WITH_OFFSET.search(ends_at)
        or datetime.fromisoformat(ends_at).utcoffset() is None
    ):
        raise ValueError("Boost end must be an ISO-8601 timestamp with an offset")
    restore = RestorePoint.from_dict(record["restore"])
    return {"phase": phase, "ends_at": ends_at, "restore": restore.to_dict()}


def boost_window(
    start_hour: int, end_hour: int, now_local: datetime, ends_local: datetime
) -> tuple[int, int]:
    """Widen a same-day whole-hour window to cover the boost."""
    if start_hour >= end_hour:
        return start_hour, end_hour

    if ends_local.date() > now_local.date():
        boost_end_hour = 23
    else:
        partial_hour = bool(ends_local.minute or ends_local.second or ends_local.microsecond)
        boost_end_hour = min(ends_local.hour + int(partial_hour), 23)
    return min(start_hour, now_local.hour), max(end_hour, boost_end_hour)


class BoostController:
    """Apply Boost and retain enough state to restore it after a restart."""

    def __init__(self, hass, coordinator, store, entry_id, *, time_zone, now=dt_util.utcnow):
        self._hass = hass
        self._coordinator = coordinator
        self._store = store
        self._time_zone = time_zone
        self._now = now
        self._notification_id = f"aromatech_ambience_boost_{entry_id}"
        self._lock = asyncio.Lock()
        self._closed = False
        self._closing = asyncio.Event()
        self._unsubscribe = None
        self._cancel_end = None
        self._restore_task = None
        self._restoring = False
        self._last_data = None
        self._phase = None
        self._saved_phase = None
        self._unreadable = False
        self.ends_at: datetime | None = None
        self.restore: RestorePoint | None = None
        self.error: str | None = None

    @property
    def active(self) -> bool:
        return self._phase == "active"

    @property
    def restore_pending(self) -> bool:
        return self._phase == "restoring"

    async def initialize(self) -> None:
        """Load the restore record before polling the device."""
        async with self._lock:
            try:
                record = validate(await self._store.async_load())
                if record is None:
                    return
                ends_at = datetime.fromisoformat(record["ends_at"]).astimezone(timezone.utc)
                restore = RestorePoint.from_dict(record["restore"])
            except Exception as err:
                self._unreadable = True
                self.error = f"Boost storage cannot be read: {type(err).__name__}"
                self._coordinator.async_update_listeners()
                return
            self._saved_phase = self._phase = record["phase"]
            self.ends_at = ends_at
            self.restore = restore
            if self.active and self.ends_at <= self._now():
                self._phase = "restoring"
            self._coordinator.async_update_listeners()

    @callback
    def start_listening(self) -> None:
        """Check the first poll and listen for fresh device data."""
        if self._closed or self._unsubscribe is not None:
            return
        if self.active:
            if self.ends_at <= self._now():
                self._phase = "restoring"
                self._coordinator.async_update_listeners()
            else:
                self._schedule_end()
        self._unsubscribe = self._coordinator.async_add_listener(self._on_data_update)
        self._on_data_update()

    async def async_start(self, minutes: int, intensity: int) -> None:
        """Persist the original device values, then apply the boost."""
        async with self._lock:
            if self._closed or self.active:
                return
            if self._unreadable:
                raise HomeAssistantError(self.error)
            current, refusal = self._check_point(await self._refresh())
            if self._closed:
                return
            if current is None:
                raise HomeAssistantError(refusal)

            now = self._now().astimezone(timezone.utc)
            local_now = now.astimezone(self._time_zone)
            if current.start_hour < current.end_hour and local_now.hour >= 23:
                raise HomeAssistantError(
                    "Boost cannot start after 23:00: the schedule window cannot extend past 23:00."
                )
            ends_at = now + timedelta(minutes=minutes)
            restore = self.restore or current
            start_hour, end_hour = boost_window(
                current.start_hour, current.end_hour, local_now, ends_at.astimezone(self._time_zone)
            )
            target = replace(current, intensity=intensity, start_hour=start_hour, end_hour=end_hour)
            try:
                await self._save("active", ends_at, restore)
            except Exception as err:
                self._report_save_error(err)
                raise HomeAssistantError(self.error) from err

            self._phase = "active"
            self.ends_at = ends_at
            self.restore = restore
            self.error = None
            self._coordinator.async_update_listeners()
            try:
                changes = _schedule_changes(current, target)
                if changes and not self._closed:
                    await self._coordinator.async_set_schedule(**changes)
                if not current.power and not self._closed:
                    # A schedule write whose window covers now can start Scenting
                    # by itself; a power command sent then turned it back off.
                    latest = self._coordinator.data
                    if latest is None or latest.power is not True:
                        await self._coordinator.async_set_power(True)
                    if not self._closed:
                        confirmed = await self._refresh()
                        if confirmed is None or confirmed.power is not True:
                            raise HomeAssistantError("Device did not confirm scenting on")
            except asyncio.CancelledError:
                await self._restore_device(interrupted_start=True)
                raise
            except Exception as err:
                await self._restore_device(interrupted_start=True)
                raise HomeAssistantError(f"Boost could not be applied: {err}") from err
            if self._closed:
                await self._restore_device(interrupted_start=True)
            else:
                self._schedule_end()

    async def async_stop(self) -> None:
        """End an active boost or retry a pending restore."""
        async with self._lock:
            await self._restore_device()

    async def async_close(self) -> None:
        """Stop future callbacks and wait for controller work to finish."""
        self._closed = True
        self._closing.set()
        self._cancel_timer()
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        task = self._restore_task
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        async with self._lock:
            pass

    def attributes(self) -> dict:
        """Return Boost switch attributes."""
        return {
            "ends_at": self.ends_at.isoformat() if self.ends_at is not None else None,
            "restore_pending": self.restore_pending,
            "restore": self.restore.to_dict() if self.restore is not None else None,
            "error": self.error,
        }

    def diagnostics(self) -> dict:
        """Include the stored Boost phase in diagnostics."""
        return {**self.attributes(), "phase": self._phase}

    async def _refresh(self) -> protocol.State | None:
        try:
            await self._coordinator.async_refresh()
        except Exception:
            return None
        return self._coordinator.data if self._coordinator.last_update_success else None

    @staticmethod
    def _check_point(state: protocol.State | None) -> tuple[RestorePoint | None, str | None]:
        """Return the restore point, or why Boost cannot use this schedule."""
        if (state is None or state.schedule_status != "complete"
                or state.schedules is None or state.power is None):
            return None, _SCHEDULE_UNREAD
        slots = state.schedules
        if len(slots) != 1:
            return None, _SCHEDULE_COUNT.format(count=len(slots)) if slots else _SCHEDULE_REQUIRED
        slot = slots[0]
        if slot.start_minute or slot.end_minute:
            return None, _SCHEDULE_MINUTES
        if slot.start_hour == slot.end_hour:
            return None, _SCHEDULE_EQUAL
        try:
            protocol.validate_schedule_write(slots)
            return RestorePoint.from_dict({
                "power": state.power,
                **{key: getattr(state, key) for key in _SCHEDULE_FIELDS},
            }), None
        except (TypeError, ValueError):
            return None, _SCHEDULE_REQUIRED

    @classmethod
    def _read_point(cls, state: protocol.State | None) -> RestorePoint | None:
        return cls._check_point(state)[0]

    async def _save(
        self,
        phase: str | None,
        ends_at: datetime | None = None,
        restore: RestorePoint | None = None,
    ) -> None:
        record = None if phase is None else {
            "phase": phase,
            "ends_at": ends_at.isoformat(),
            "restore": restore.to_dict(),
        }
        await self._store.async_save({"version": 1, "boost": record})
        self._saved_phase = phase

    def _report_save_error(self, error: Exception) -> None:
        self.error = f"Boost storage cannot be saved: {type(error).__name__}"
        self._coordinator.async_update_listeners()

    @callback
    def _schedule_end(self) -> None:
        if self._closed or self._cancel_end is not None:
            return
        ends_at = self.ends_at

        @callback
        def end(_now) -> None:
            if self.active and self.ends_at == ends_at:
                self._queue_restore(ends_at)

        self._cancel_end = async_track_point_in_utc_time(self._hass, end, ends_at)

    def _cancel_timer(self) -> None:
        if self._cancel_end is not None:
            self._cancel_end()
            self._cancel_end = None

    @callback
    def _on_data_update(self) -> None:
        state = self._coordinator.data
        fresh = state is not None and state is not self._last_data
        self._last_data = state
        # Refreshes and setter updates inside a restore belong to that cycle.
        if (fresh and self.restore_pending and self._coordinator.last_update_success
                and not self._restoring):
            self._queue_restore()

    @callback
    def _queue_restore(self, expected_end: datetime | None = None) -> None:
        if self._closed or (self._restore_task is not None and not self._restore_task.done()):
            return
        self._restore_task = self._hass.async_create_task(self._run_restore(expected_end))

    async def _run_restore(self, expected_end: datetime | None) -> None:
        async with self._lock:
            if self.restore_pending or (self.active and self.ends_at == expected_end):
                await self._restore_device()

    async def _restore_device(self, *, interrupted_start: bool = False) -> None:
        """Restore both settings under the controller lock and check readback."""
        restore = self.restore
        if restore is None or (self._closed and not interrupted_start):
            return
        # A foreground operation can take the lock before a queued poll retry.
        # Its restore cycle supersedes the queued retry.
        task = self._restore_task
        if task is not None and task is not asyncio.current_task() and not task.done():
            task.cancel()
        self._restoring = True
        try:
            await self._restore_and_confirm(restore)
        finally:
            self._restoring = False

    async def _restore_and_confirm(self, restore: RestorePoint) -> None:
        self._phase = "restoring"
        self._cancel_timer()
        self._coordinator.async_update_listeners()
        save_failed = False
        if self._saved_phase != "restoring":
            try:
                await self._save("restoring", self.ends_at, restore)
            except Exception as err:
                save_failed = True
                self._report_save_error(err)

        for attempt in range(RESTORE_ATTEMPTS):
            if self._closed:
                return
            if await self._restore_once(restore):
                if self._closed:
                    return
                try:
                    await self._save(None)
                except Exception as err:
                    self._report_save_error(err)
                    return
                self._phase = self.ends_at = self.restore = None
                if not save_failed:
                    self.error = None
                persistent_notification.async_dismiss(self._hass, self._notification_id)
                self._coordinator.async_update_listeners()
                return
            if attempt < RESTORE_ATTEMPTS - 1 and not self._closed:
                try:
                    await asyncio.wait_for(self._closing.wait(), RESTORE_RETRY_SECONDS)
                except TimeoutError:
                    pass
        if not self._closed:
            self._notify_restore_pending(restore)

    async def _restore_once(self, restore: RestorePoint) -> bool:
        state = await self._refresh()
        if self._closed or state is None:
            return False
        current = self._read_point(state)
        if current is not None:
            changes = _schedule_changes(current, restore)
            overnight_window = current.start_hour > current.end_hour or restore.start_hour > restore.end_hour
            if overnight_window:
                # Overnight hours cannot be rewritten; the level still can.
                changes.pop("start_hour", None)
                changes.pop("end_hour", None)
            if changes and not self._closed:
                try:
                    await self._coordinator.async_set_schedule(**changes)
                except Exception:
                    # Power can still be restored when the schedule cannot.
                    pass

        latest = self._coordinator.data or state
        if latest.power != restore.power and not self._closed:
            try:
                await self._coordinator.async_set_power(restore.power)
            except Exception:
                pass
        if self._closed:
            return False
        return self._read_point(await self._refresh()) == restore

    def _notify_restore_pending(self, restore: RestorePoint) -> None:
        current = self._coordinator.data
        persistent_notification.async_create(
            self._hass,
            f"It should be: {_describe(restore)}. It is: {_describe(current)}. "
            "Home Assistant will keep trying after each successful connection; "
            "you can also set it by hand on the device page.",
            title="Ambience did not go back after the boost",
            notification_id=self._notification_id,
        )


def _schedule_changes(current: RestorePoint, target: RestorePoint) -> dict:
    return {key: getattr(target, key) for key in _SCHEDULE_FIELDS
            if getattr(current, key) != getattr(target, key)}


def _describe(state: RestorePoint | protocol.State | None) -> str:
    power = getattr(state, "power", None)
    scenting = "unknown" if power is None else "on" if power else "off"
    intensity = getattr(state, "intensity", None)
    start = getattr(state, "start_hour", None)
    end = getattr(state, "end_hour", None)
    slots = getattr(state, "schedules", None)
    if slots is not None and len(slots) > 1:
        schedule = "multiple slots"
    elif start is not None and end is not None:
        start_minute = getattr(state, "start_minute", 0)
        end_minute = getattr(state, "end_minute", 0)
        schedule = f"{start:02d}:{start_minute or 0:02d}–{end:02d}:{end_minute or 0:02d}"
    else:
        schedule = "unknown"
    return f"scenting {scenting}, intensity {intensity if intensity is not None else 'unknown'}, schedule {schedule}"

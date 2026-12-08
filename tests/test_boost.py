"""Boost restore storage and local schedule windows."""

import asyncio
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, call, patch


ROOT = Path(__file__).parents[1] / "custom_components/aromatech_ambience"


def module(name, **attrs):
    result = types.ModuleType(name)
    result.__dict__.update(attrs)
    return result


spec = importlib.util.spec_from_file_location("aromatech_ambience.boost", ROOT / "boost.py")
boost = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {
    "aromatech_ambience": module("aromatech_ambience", __path__=[str(ROOT)]),
    "homeassistant.components": module("homeassistant.components", persistent_notification=None),
    "homeassistant.core": module("homeassistant.core", callback=lambda fn: fn),
    "homeassistant.exceptions": module("homeassistant.exceptions", HomeAssistantError=type("HomeAssistantError", (Exception,), {})),
    "homeassistant.helpers": module("homeassistant.helpers", __path__=[]),
    "homeassistant.helpers.event": module("homeassistant.helpers.event", async_track_point_in_utc_time=None),
    "homeassistant.util": module("homeassistant.util", dt=types.SimpleNamespace(utcnow=lambda: datetime.now(timezone.utc))),
    spec.name: boost,
}):
    from aromatech_ambience import protocol

    spec.loader.exec_module(boost)


class TestBoost(unittest.TestCase):
    def test_window_widens_plain_window_to_cover_boost(self):
        for hour, minute, expected in ((6, 40, (6, 20)), (20, 10, (8, 21)), (12, 0, (8, 20))):
            with self.subTest(hour=hour, minute=minute):
                now = datetime(2026, 12, 3, hour, minute)
                end = now + timedelta(minutes=30)
                self.assertEqual(boost.boost_window(8, 20, now, end), expected)

    def test_window_caps_at_23_and_next_day(self):
        for hour, minute, duration, expected in (
            (22, 50, 30, (8, 23)),
            (22, 0, 30, (8, 23)),
            (21, 0, 60, (8, 22)),
            (22, 50, 90, (8, 23)),
        ):
            with self.subTest(hour=hour, minute=minute, duration=duration):
                now = datetime(2026, 12, 3, hour, minute)
                end = now + timedelta(minutes=duration)
                self.assertEqual(boost.boost_window(8, 20, now, end), expected)

    def test_window_rounds_up_seconds_and_microseconds(self):
        now = datetime(2026, 12, 3, 20, 0)
        for end in (datetime(2026, 12, 3, 21, 0, 1), datetime(2026, 12, 3, 21, 0, 0, 1)):
            with self.subTest(end=end):
                self.assertEqual(boost.boost_window(8, 20, now, end), (8, 22))

    def test_window_leaves_overnight_windows(self):
        now = datetime(2026, 12, 3, 12, 0)
        end = now + timedelta(minutes=30)
        self.assertEqual(boost.boost_window(20, 6, now, end), (20, 6))
        self.assertEqual(boost.boost_window(6, 6, now, end), (6, 6))

    def test_restore_point_round_trip_and_rejects(self):
        for point in (
            boost.RestorePoint(True, 2, 8, 20),
            boost.RestorePoint(False, 1, 0, 23),
            boost.RestorePoint(True, 5, 23, 0),
        ):
            self.assertEqual(boost.RestorePoint.from_dict(point.to_dict()), point)
        valid = {"power": True, "intensity": 2, "start_hour": 8, "end_hour": 20}
        for field, value in (
            ("power", 1), ("power", "true"),
            ("intensity", 0), ("intensity", 6), ("intensity", True), ("intensity", 2.0),
            ("start_hour", -1), ("start_hour", 24), ("start_hour", False), ("start_hour", "8"),
            ("end_hour", -1), ("end_hour", 24), ("end_hour", True), ("end_hour", 20.0),
            ("end_hour", 8), ("extra", 1),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                boost.RestorePoint.from_dict({**valid, field: value})
        for data in (None, [], {key: value for key, value in valid.items() if key != "power"}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                boost.RestorePoint.from_dict(data)

    def test_validate_store_data(self):
        self.assertIsNone(boost.validate(None))
        self.assertIsNone(boost.validate({"version": 1, "boost": None}))
        for phase, ends_at in (
            ("active", "2026-12-03T18:30:00+00:00"),
            ("restoring", "2026-12-03T13:30:00-05:00"),
            ("active", "2026-12-03T18:30:00Z"),
            ("active", "20261203T183000.125+0530"),
        ):
            with self.subTest(phase=phase, ends_at=ends_at):
                record = {
                    "phase": phase,
                    "ends_at": ends_at,
                    "restore": {"power": True, "intensity": 2, "start_hour": 8, "end_hour": 20},
                }
                validated = boost.validate({"version": 1, "boost": record})
                self.assertEqual(validated, record)
                self.assertIsNot(validated, record)
                self.assertIsNot(validated["restore"], record["restore"])

    def test_validate_rejects_invalid_envelope_and_record(self):
        record = {
            "phase": "active",
            "ends_at": "2026-12-03T18:30:00+00:00",
            "restore": {"power": True, "intensity": 2, "start_hour": 8, "end_hour": 20},
        }
        bad_records = (
            [], {"phase": "active", "ends_at": record["ends_at"]},
            {**record, "extra": 1}, {**record, "phase": "done"}, {**record, "phase": 1},
            {**record, "ends_at": "2026-12-03T18:30:00"},
            {**record, "ends_at": "2026-02-30T18:30:00+00:00"},
            {**record, "ends_at": "2026-12-03x18:30:00+00:00"},
            {**record, "ends_at": "2026-12-03T18:30:00+00:60"},
            {**record, "ends_at": "invalid"}, {**record, "ends_at": 1},
            {**record, "restore": {**record["restore"], "extra": 1}},
        )
        bad_envelopes = (
            [], {"version": 2, "boost": None}, {"version": True, "boost": None},
            {"version": 1.0, "boost": None}, {"version": 1}, {"boost": None},
            {"version": 1, "boost": None, "extra": 1},
        )
        for data in (*bad_envelopes, *({"version": 1, "boost": value} for value in bad_records)):
            with self.subTest(data=data), self.assertRaises(ValueError):
                boost.validate(data)


SCHEDULE_REQUIRED = "Boost needs a whole-hour timed schedule; set one in the AromaTech app."
SCHEDULE_UNREAD = "Boost could not read the full schedule from the device; try again."
SCHEDULE_COUNT = ("Boost works only with exactly one schedule; this device has {count}. "
                  "Keep a single whole-hour timed schedule in the AromaTech app.")
SCHEDULE_MINUTES = "Boost needs whole-hour start and end times; set them in the AromaTech app."
SCHEDULE_EQUAL = ("Boost needs a timed schedule with different start and end hours; "
                  "set one in the AromaTech app.")
TOO_LATE = "Boost cannot start after 23:00: the schedule window cannot extend past 23:00."
NOTIFICATION_ID = "aromatech_ambience_boost_test-entry"
BEFORE = boost.RestorePoint(False, 2, 8, 20)


class FakeStore:
    def __init__(self):
        self.saved = None
        self.saves = []
        self.load_error = None
        self.before_save = None

    async def async_load(self):
        if self.load_error:
            raise self.load_error
        return deepcopy(self.saved)

    async def async_save(self, snapshot):
        self.saves.append(deepcopy(snapshot))
        if self.before_save:
            await self.before_save(snapshot)
        self.saved = deepcopy(snapshot)


class FakeCoordinator:
    def __init__(self):
        self.options = {}
        self.writes = Mock()
        self.listeners = []
        self.last_update_success = True
        self.refreshes = 0
        self.before_refresh = None
        self.before_schedule = None
        self.before_power = None
        self.data = protocol.State(power=False, intensity=2, start_hour=8, end_hour=20)
        self.report()

    def report(self, **changes):
        slot = replace(
            protocol.Schedule(255, 8, 0, 20, 0, 2),
            intensity=changes.pop("intensity", self.data.intensity),
            start_hour=changes.pop("start_hour", self.data.start_hour),
            end_hour=changes.pop("end_hour", self.data.end_hour),
        )
        self.data = replace(self.data, schedules=[slot], schedule_status="complete",
                            intensity=slot.intensity, start_hour=slot.start_hour,
                            end_hour=slot.end_hour, **changes)
        self.async_update_listeners()

    async def async_refresh(self):
        self.refreshes += 1
        if self.before_refresh:
            self.last_update_success = await self.before_refresh()
        else:
            self.last_update_success = True
        if self.last_update_success:
            self.data = replace(self.data)
        self.async_update_listeners()

    async def async_set_schedule(self, **fields):
        self.writes.schedule(**fields)
        if self.before_schedule:
            await self.before_schedule()
        self.report(**fields)

    async def async_set_power(self, on):
        self.writes.power(on)
        if self.before_power and not await self.before_power():
            return
        self.report(power=on)

    def async_add_listener(self, listener):
        self.listeners.append(listener)
        return lambda: self.listeners.remove(listener)

    def async_update_listeners(self):
        for listener in self.listeners[:]:
            listener()


class BoostControllerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.coordinator = FakeCoordinator()
        self.store = FakeStore()
        self.now = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
        self.tasks = []
        self.hass = types.SimpleNamespace(async_create_task=self.create_task)
        self.cancel_timer = Mock()
        self.notification = types.SimpleNamespace(async_create=Mock(), async_dismiss=Mock())
        self.timer = Mock(return_value=self.cancel_timer)
        for key, value in (
            ("RESTORE_RETRY_SECONDS", 0),
            ("async_track_point_in_utc_time", self.timer),
            ("persistent_notification", self.notification),
        ):
            patcher = patch.object(boost, key, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def create_task(self, coroutine, *args, **kwargs):
        task = asyncio.create_task(coroutine)
        self.tasks.append(task)
        return task

    async def make_controller(self, *, listen=True):
        controller = boost.BoostController(
            self.hass, self.coordinator, self.store, "test-entry",
            time_zone=timezone.utc, now=lambda: self.now,
        )
        self.addAsyncCleanup(controller.async_close)
        await controller.initialize()
        if listen:
            controller.start_listening()
        return controller

    def store_record(self, *, phase="active", minutes=-5):
        self.store.saved = {
            "version": 1,
            "boost": {
                "phase": phase,
                "ends_at": (self.now + timedelta(minutes=minutes)).isoformat(),
                "restore": BEFORE.to_dict(),
            },
        }
        return self.store.saved

    def boosted_report(self):
        self.coordinator.report(power=True, intensity=5, end_hour=21)

    def assert_cleared(self, controller):
        self.assertFalse(controller.active)
        self.assertFalse(controller.restore_pending)
        self.assertIsNone(controller.ends_at)
        self.assertIsNone(controller.restore)
        self.assertEqual(self.store.saved, {"version": 1, "boost": None})

    async def test_start_saves_restore_point_before_writing(self):
        controller = await self.make_controller()

        async def before_schedule():
            self.assertEqual(self.store.saved["boost"]["phase"], "active")
            self.assertEqual(self.store.saved["boost"]["restore"], BEFORE.to_dict())

        self.coordinator.before_schedule = before_schedule
        await controller.async_start(30, 5)
        self.assertEqual(self.coordinator.writes.mock_calls, [call.schedule(intensity=5), call.power(True)])
        self.assertTrue(controller.active)
        self.assertEqual(controller.ends_at, self.now + timedelta(minutes=30))
        self.assertEqual(controller.attributes(), {
            "ends_at": controller.ends_at.isoformat(), "restore_pending": False,
            "restore": BEFORE.to_dict(), "error": None,
        })
        self.assertEqual(controller.diagnostics(), {**controller.attributes(), "phase": "active"})
        await controller.async_start(60, 4)
        self.assertEqual(len(self.store.saves), 1)
        self.assertEqual(len(self.coordinator.writes.mock_calls), 2)

    async def test_start_widens_window_in_one_write(self):
        self.now = self.now.replace(hour=20, minute=10)
        self.coordinator.report(power=True)
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        self.assertEqual(self.coordinator.writes.mock_calls, [call.schedule(intensity=5, end_hour=21)])

    async def test_start_skips_unchanged_writes(self):
        self.coordinator.report(power=True, intensity=5)
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        self.assertEqual(self.coordinator.writes.mock_calls, [])
        self.assertTrue(controller.active)

    async def test_start_refuses_unwritable_schedule_and_after_23(self):
        controller = await self.make_controller()
        original = self.coordinator.data
        slot = original.schedules[0]
        for state, hour, message in (
            (replace(original, schedule_status="partial"), 12, SCHEDULE_UNREAD),
            (replace(original, schedules=[replace(slot, start_minute=30)]), 12, SCHEDULE_MINUTES),
            (replace(original, schedules=[replace(slot, end_hour=8)]), 12, SCHEDULE_EQUAL),
            (replace(original, schedules=[slot, replace(slot, start_hour=21, end_hour=22)]),
             12, SCHEDULE_COUNT.format(count=2)),
            (replace(original, schedules=[]), 12, SCHEDULE_REQUIRED),
            (replace(original, power=None), 12, SCHEDULE_UNREAD),
            (original, 23, TOO_LATE),
        ):
            with self.subTest(state=state, hour=hour):
                self.coordinator.data = state
                self.now = self.now.replace(hour=hour, minute=5)
                with self.assertRaises(Exception) as raised:
                    await controller.async_start(30, 5)
                self.assertEqual(str(raised.exception), message)

        async def failed_refresh():
            await asyncio.sleep(0)
            return False

        self.coordinator.before_refresh = failed_refresh
        with self.assertRaises(Exception) as raised:
            await controller.async_start(30, 5)
        self.assertEqual(str(raised.exception), SCHEDULE_UNREAD)
        self.assertEqual(self.coordinator.writes.mock_calls, [])
        self.assertEqual(self.store.saves, [])

    async def test_start_failure_restores_and_raises(self):
        controller = await self.make_controller()

        async def fail_power():
            await asyncio.sleep(0)
            raise OSError("power failed")

        self.coordinator.before_power = fail_power
        with self.assertRaisesRegex(Exception, "^Boost could not be applied: power failed$"):
            await controller.async_start(30, 5)
        self.assertEqual(self.coordinator.writes.mock_calls,
                         [call.schedule(intensity=5), call.power(True), call.schedule(intensity=2)])
        self.assertFalse(self.coordinator.data.power)
        self.assert_cleared(controller)

    async def test_cancelled_start_restores_without_waiting_for_timer(self):
        controller = await self.make_controller()
        powering_on = asyncio.Event()

        async def hold_power():
            powering_on.set()
            await asyncio.Event().wait()

        self.coordinator.before_power = hold_power
        start = asyncio.create_task(controller.async_start(240, 5))
        await powering_on.wait()
        self.assertEqual(self.coordinator.data.intensity, 5)
        start.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await start
        self.assertEqual(self.coordinator.writes.mock_calls,
                         [call.schedule(intensity=5), call.power(True), call.schedule(intensity=2)])
        self.assertFalse(self.coordinator.data.power)
        self.assert_cleared(controller)
        self.timer.assert_not_called()

    async def test_cancelled_start_during_close_persists_pending_restore(self):
        controller = await self.make_controller()
        powering_on = asyncio.Event()

        async def hold_power():
            powering_on.set()
            await asyncio.Event().wait()

        self.coordinator.before_power = hold_power
        start = asyncio.create_task(controller.async_start(240, 5))
        await powering_on.wait()
        close = asyncio.create_task(controller.async_close())
        await asyncio.sleep(0)
        start.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await start
        await close
        self.assertEqual(self.coordinator.writes.mock_calls, [call.schedule(intensity=5), call.power(True)])
        self.assertTrue(controller.restore_pending)
        self.assertEqual(self.store.saved["boost"]["phase"], "restoring")
        self.assertEqual(self.store.saved["boost"]["restore"], BEFORE.to_dict())
        self.timer.assert_not_called()

    async def test_natural_end_restores_and_clears(self):
        self.now = self.now.replace(hour=20, minute=10)
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        self.coordinator.writes.reset_mock()
        due = controller.ends_at
        self.timer.assert_called_once_with(self.hass, self.timer.call_args.args[1], due)
        self.now = due
        self.timer.call_args.args[1](due)
        self.assertEqual(len(self.tasks), 1)
        await self.tasks[0]
        self.assertEqual(self.coordinator.writes.mock_calls,
                         [call.schedule(intensity=2, end_hour=20), call.power(False)])
        self.assert_cleared(controller)
        self.notification.async_dismiss.assert_called_once_with(self.hass, NOTIFICATION_ID)

    async def test_stop_ends_early(self):
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        self.coordinator.writes.reset_mock()
        await controller.async_stop()
        self.cancel_timer.assert_called_once_with()
        self.assertEqual(self.coordinator.writes.mock_calls, [call.schedule(intensity=2), call.power(False)])
        self.assert_cleared(controller)

    async def test_unconfirmed_restore_notifies_and_retries_on_next_poll(self):
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        self.coordinator.writes.reset_mock()
        old_refreshes = self.coordinator.refreshes

        async def offline():
            await asyncio.sleep(0)
            return False

        self.coordinator.before_refresh = offline
        await controller.async_stop()
        self.assertEqual(self.coordinator.refreshes - old_refreshes, 3)
        self.assertEqual(self.coordinator.writes.mock_calls, [])
        self.assertEqual(self.store.saved["boost"]["phase"], "restoring")
        self.assertTrue(controller.restore_pending)
        self.notification.async_create.assert_called_once_with(
            self.hass,
            "It should be: scenting off, intensity 2, schedule 08:00–20:00. "
            "It is: scenting on, intensity 5, schedule 08:00–20:00. "
            "Home Assistant will keep trying after each successful connection; "
            "you can also set it by hand on the device page.",
            title="Ambience did not go back after the boost",
            notification_id=NOTIFICATION_ID,
        )
        self.coordinator.before_refresh = None
        await self.coordinator.async_refresh()
        self.assertEqual(len(self.tasks), 1)
        await self.tasks[0]
        self.assertEqual(self.coordinator.writes.mock_calls, [call.schedule(intensity=2), call.power(False)])
        self.notification.async_dismiss.assert_called_once_with(self.hass, NOTIFICATION_ID)
        self.assert_cleared(controller)

    async def test_new_boost_during_pending_restore_keeps_original_values(self):
        self.store_record(phase="restoring")
        self.boosted_report()
        self.coordinator.last_update_success = False
        controller = await self.make_controller()
        await controller.async_start(30, 4)
        self.assertTrue(controller.active)
        self.assertEqual(self.store.saved["boost"]["restore"], BEFORE.to_dict())
        self.assertEqual(self.coordinator.writes.mock_calls, [call.schedule(intensity=4)])

    async def test_refused_start_retries_pending_restore_on_first_good_poll(self):
        self.now = self.now.replace(hour=23, minute=5)
        self.store_record(phase="restoring")
        self.boosted_report()
        self.coordinator.last_update_success = False
        controller = await self.make_controller()
        with self.assertRaises(Exception) as raised:
            await controller.async_start(30, 5)
        self.assertEqual(str(raised.exception), TOO_LATE)
        self.assertEqual(len(self.tasks), 1)
        await self.tasks[0]
        self.assertEqual(self.coordinator.writes.mock_calls,
                         [call.schedule(intensity=2, end_hour=20), call.power(False)])
        self.assert_cleared(controller)

    async def test_new_boost_arms_timer_after_cancelled_stop(self):
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        saving = asyncio.Event()

        async def hold_restoring_save(snapshot):
            self.assertEqual(snapshot["boost"]["phase"], "restoring")
            saving.set()
            await asyncio.Event().wait()

        self.store.before_save = hold_restoring_save
        stop = asyncio.create_task(controller.async_stop())
        await saving.wait()
        stop.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await stop
        self.assertTrue(controller.restore_pending)

        self.store.before_save = None
        await controller.async_start(60, 4)
        self.assertTrue(controller.active)
        self.assertEqual(controller.restore, BEFORE)
        self.assertEqual(self.timer.call_count, 2)
        self.assertEqual(self.timer.call_args.args[2], self.now + timedelta(minutes=60))
        self.cancel_timer.assert_called_once_with()

    async def test_restart_with_future_end_schedules_timer(self):
        self.store_record(minutes=15)
        self.boosted_report()
        controller = await self.make_controller()
        self.assertTrue(controller.active)
        self.assertEqual(controller.ends_at, self.now + timedelta(minutes=15))
        self.timer.assert_called_once_with(self.hass, self.timer.call_args.args[1], controller.ends_at)
        self.coordinator.async_update_listeners()
        self.assertEqual(self.tasks, [])
        self.assertEqual(self.coordinator.writes.mock_calls, [])

        self.now = controller.ends_at
        self.timer.call_args.args[1](self.now)
        await self.tasks[0]
        self.assertEqual(self.coordinator.writes.mock_calls,
                         [call.schedule(intensity=2, end_hour=20), call.power(False)])
        self.assert_cleared(controller)

    async def test_restart_after_end_restores_after_first_good_poll(self):
        saved = self.store_record()
        self.boosted_report()
        self.coordinator.last_update_success = False
        controller = await self.make_controller()
        self.assertFalse(controller.active)
        self.assertTrue(controller.restore_pending)
        self.assertEqual(self.store.saved, saved)
        self.timer.assert_not_called()
        self.assertEqual(self.tasks, [])
        self.assertEqual(self.coordinator.writes.mock_calls, [])
        await self.coordinator.async_refresh()
        self.assertEqual(len(self.tasks), 1)
        await self.tasks[0]
        self.assertEqual(self.coordinator.writes.mock_calls,
                         [call.schedule(intensity=2, end_hour=20), call.power(False)])
        self.assert_cleared(controller)

    async def test_invalid_store_is_kept_and_disables_boost(self):
        out_of_range = self.store_record()
        out_of_range["boost"]["ends_at"] = "0001-01-01T00:00:00+01:00"
        for saved, load_error, name in (
            ({"version": 2, "boost": None}, None, "ValueError"),
            (None, OSError("unreadable"), "OSError"),
            (out_of_range, None, "OverflowError"),
        ):
            with self.subTest(name=name):
                self.store.saved = saved
                self.store.load_error = load_error
                controller = await self.make_controller(listen=False)
                self.assertEqual(controller.error, f"Boost storage cannot be read: {name}")
                with self.assertRaises(Exception) as raised:
                    await controller.async_start(30, 5)
                self.assertEqual(str(raised.exception), controller.error)
                self.assertEqual(self.store.saved, saved)
                self.assertEqual(self.store.saves, [])
                self.assertEqual(self.coordinator.writes.mock_calls, [])

    async def test_missing_store_is_idle(self):
        controller = await self.make_controller()
        self.assertFalse(controller.active)
        self.assertFalse(controller.restore_pending)
        self.assertIsNone(controller.error)
        await controller.async_start(30, 5)
        self.assertTrue(controller.active)

    async def test_settings_change_does_not_alter_running_boost(self):
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        ends_at, restore = controller.ends_at, controller.restore
        self.coordinator.options.update(boost_minutes=90, boost_intensity=3)
        self.coordinator.async_update_listeners()
        self.assertEqual(controller.ends_at, ends_at)
        self.assertEqual(controller.restore, restore)
        self.assertEqual(self.coordinator.data.intensity, 5)

    async def test_power_not_confirmed_is_a_start_failure(self):
        controller = await self.make_controller()

        async def ignore_power():
            await asyncio.sleep(0)
            return False

        self.coordinator.before_power = ignore_power
        with self.assertRaisesRegex(Exception, "^Boost could not be applied: "):
            await controller.async_start(30, 5)
        self.assertEqual(self.coordinator.writes.mock_calls,
                         [call.schedule(intensity=5), call.power(True), call.schedule(intensity=2)])
        self.assertFalse(self.coordinator.data.power)
        self.assert_cleared(controller)

    async def test_schedule_write_that_starts_scenting_skips_power_command(self):
        # Seen live: with the widened window covering now, the schedule write
        # started Scenting and a following power command turned it back off.
        controller = await self.make_controller()

        async def starts_scenting():
            self.coordinator.data = replace(self.coordinator.data, power=True)

        self.coordinator.before_schedule = starts_scenting
        await controller.async_start(30, 5)
        self.assertTrue(controller.active)
        self.assertTrue(self.coordinator.data.power)
        self.assertEqual(self.coordinator.writes.mock_calls, [call.schedule(intensity=5)])

        await controller.async_stop()
        self.assertEqual(self.coordinator.writes.mock_calls,
                         [call.schedule(intensity=5), call.schedule(intensity=2), call.power(False)])
        self.assertFalse(self.coordinator.data.power)
        self.assert_cleared(controller)

    async def test_save_failure_before_writes_refuses_start(self):
        controller = await self.make_controller()

        async def fail_save(snapshot):
            self.assertEqual(snapshot["boost"]["phase"], "active")
            await asyncio.sleep(0)
            raise OSError("disk full")

        self.store.before_save = fail_save
        with self.assertRaises(Exception):
            await controller.async_start(30, 5)
        self.assertIsNotNone(controller.error)
        self.assertFalse(controller.active)
        self.assertEqual(self.coordinator.writes.mock_calls, [])

    async def test_save_failure_when_restoring_still_restores(self):
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        self.coordinator.writes.reset_mock()

        async def fail_restoring(snapshot):
            await asyncio.sleep(0)
            if snapshot["boost"] is not None:
                raise OSError("phase write failed")

        self.store.before_save = fail_restoring
        await controller.async_stop()
        self.assertEqual(self.coordinator.writes.mock_calls, [call.schedule(intensity=2), call.power(False)])
        self.assert_cleared(controller)
        self.assertIn("storage", controller.error.lower())

        self.store.before_save = None
        await controller.async_start(30, 5)

        async def fail_clear(snapshot):
            await asyncio.sleep(0)
            if snapshot["boost"] is None:
                raise OSError("clear failed")

        self.store.before_save = fail_clear
        await controller.async_stop()
        self.assertFalse(controller.active)
        self.assertTrue(controller.restore_pending)
        self.assertEqual(self.store.saved["boost"]["phase"], "restoring")
        self.assertIn("storage", controller.error.lower())

    async def test_power_restored_when_schedule_restore_fails(self):
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        self.coordinator.writes.reset_mock()

        async def fail_schedule():
            await asyncio.sleep(0)
            raise OSError("schedule failed")

        self.coordinator.before_schedule = fail_schedule
        await controller.async_stop()
        self.assertEqual(self.coordinator.writes.mock_calls, [
            call.schedule(intensity=2), call.power(False), call.schedule(intensity=2), call.schedule(intensity=2),
        ])
        self.assertFalse(self.coordinator.data.power)
        self.assertEqual(self.coordinator.data.intensity, 5)
        self.assertTrue(controller.restore_pending)
        self.assertIn("set it by hand", self.notification.async_create.call_args.args[1])

    async def test_overnight_hours_stay_pending_but_level_is_restored(self):
        self.coordinator.report(start_hour=20, end_hour=6)
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        self.coordinator.report(start_hour=21, end_hour=5)  # changed by hand during the boost
        self.coordinator.writes.reset_mock()
        await controller.async_stop()
        self.assertNotIn("start_hour", str(self.coordinator.writes.mock_calls))
        self.assertIn(call.schedule(intensity=2), self.coordinator.writes.mock_calls)
        self.assertEqual(self.coordinator.data.intensity, 2)
        self.assertFalse(self.coordinator.data.power)
        self.assertTrue(controller.restore_pending)
        self.assertIn("set it by hand", self.notification.async_create.call_args.args[1])

    async def test_start_listening_checks_current_state(self):
        self.store_record()
        self.boosted_report()
        controller = await self.make_controller(listen=False)
        self.assertTrue(self.coordinator.last_update_success)
        self.assertEqual(self.tasks, [])
        controller.start_listening()
        self.assertEqual(len(self.tasks), 1)
        await self.tasks[0]
        self.assertEqual(self.coordinator.writes.mock_calls,
                         [call.schedule(intensity=2, end_hour=20), call.power(False)])
        self.assert_cleared(controller)

    async def test_one_restore_task_for_many_notifications(self):
        self.store_record(phase="restoring")
        self.boosted_report()
        self.coordinator.last_update_success = False
        await self.make_controller()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def offline():
            entered.set()
            await release.wait()
            return False

        self.coordinator.before_refresh = offline
        self.coordinator.last_update_success = True
        self.coordinator.async_update_listeners()
        self.assertEqual(self.tasks, [])
        self.coordinator.report()
        await entered.wait()
        for _ in range(5):
            self.coordinator.report()
        self.assertEqual(len(self.tasks), 1)
        release.set()
        await self.tasks[0]
        self.coordinator.last_update_success = True
        self.coordinator.async_update_listeners()
        self.assertEqual(len(self.tasks), 1)

    async def test_close_waits_and_blocks_writes(self):
        controller = await self.make_controller()
        await controller.async_start(30, 5)
        self.coordinator.writes.reset_mock()
        entered = asyncio.Event()

        async def offline():
            await asyncio.sleep(0)
            entered.set()
            return False

        self.coordinator.before_refresh = offline
        with patch.object(boost, "RESTORE_RETRY_SECONDS", 3600):
            self.now = controller.ends_at
            self.timer.call_args.args[1](self.now)
            await entered.wait()
            await controller.async_close()
        self.assertTrue(self.tasks[0].cancelled())
        self.assertEqual(self.coordinator.writes.mock_calls, [])
        self.assertEqual(self.coordinator.listeners, [])
        self.cancel_timer.assert_called_once_with()
        self.coordinator.last_update_success = True
        self.coordinator.report()
        self.timer.call_args.args[1](self.now)
        self.assertEqual(len(self.tasks), 1)
        self.assertEqual(self.coordinator.writes.mock_calls, [])

        self.coordinator = FakeCoordinator()
        self.store = FakeStore()
        self.timer.reset_mock()
        controller = await self.make_controller()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def hold_schedule():
            entered.set()
            await release.wait()

        self.coordinator.before_schedule = hold_schedule
        start = asyncio.create_task(controller.async_start(30, 5))
        await entered.wait()
        close = asyncio.create_task(controller.async_close())
        try:
            await asyncio.sleep(0)
            self.assertFalse(close.done())
        finally:
            release.set()
            await asyncio.gather(start, close)
        self.assertEqual(self.coordinator.writes.mock_calls, [call.schedule(intensity=5)])
        self.assertEqual(self.coordinator.listeners, [])
        self.assertEqual(self.store.saved["boost"]["phase"], "restoring")
        self.timer.assert_not_called()

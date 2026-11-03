"""Legacy backups stay readable but cannot authorize unverified writes."""
from copy import deepcopy
from dataclasses import replace
import unittest
from test_coordinator import fake_coordinator, coordinator_module, FIRST, SECOND
from aromatech_ambience.schedule_mode import encode

class MemoryStore:
    def __init__(self, data=None):
        self.data = deepcopy(data)
        self.saves = []
    async def async_load(self):
        return deepcopy(self.data)
    async def async_save(self, data):
        self.saves.append(deepcopy(data))
        self.data = deepcopy(data)

def configured(*, slots=None, experimental=True, backup=None):
    c = fake_coordinator([True], slots=slots, experimental=experimental)
    c.schedule_mode = coordinator_module.ScheduleMode(MemoryStore({"version": 1, "backup": backup}))
    return c

class ScheduleModeTests(unittest.IsolatedAsyncioTestCase):
    def backup(self, restoring=None):
        return {"previous": encode([FIRST, SECOND]),
                "active": encode([replace(FIRST, end_hour=8), replace(SECOND, days_mask=127)]),
                "restoring": restoring}

    async def test_on_and_off_refuse_with_legacy_option_and_every_journal_state(self):
        for experimental in (False, True):
            for backup in (None, self.backup(), self.backup(encode([FIRST, SECOND]))):
                for enabled in (False, True):
                    with self.subTest(experimental=experimental, backup=backup, enabled=enabled):
                        c = configured(slots=[replace(FIRST, end_hour=8)], experimental=experimental, backup=backup)
                        await c.schedule_mode.initialize()
                        with self.assertRaisesRegex(Exception, "unavailable pending hardware"):
                            await c.async_set_always_on(enabled)
                        self.assertEqual(c.commands, [])
                        self.assertEqual(c.direct_polls, 0)
                        self.assertEqual(c.schedule_mode.store.saves, [])
                        self.assertEqual(c.schedule_mode.backup, backup)

    async def test_three_old_intensity_exceptions_are_closed(self):
        for slots in ([replace(FIRST, start_minute=37)], [replace(FIRST, end_hour=8)],
                      [replace(FIRST, end_hour=8), replace(SECOND, days_mask=127)]):
            c = configured(slots=slots, backup=self.backup())
            await c.schedule_mode.initialize()
            with self.assertRaises(Exception):
                await c.async_set_schedule(intensity=3)
            self.assertEqual(c.commands, [])
            self.assertEqual(c.data.schedules, slots)
            self.assertEqual(c.schedule_mode.backup, self.backup())

    async def test_vendor_app_recovery_keeps_backup_without_locking_normal_controls(self):
        c = configured(slots=[FIRST], backup=self.backup())
        await c.schedule_mode.initialize()
        self.assertFalse(c.timed_schedule_controls_locked)
        self.assertFalse(c.always_on_attributes["restore_pending"])
        self.assertFalse(c.always_on_attributes["recovery_required"])
        self.assertTrue(c.always_on_attributes["saved_backup_retained"])
        await c.async_set_schedule(intensity=3)
        self.assertEqual(c.data.intensity, 3)
        self.assertEqual(c.schedule_mode.backup, self.backup())
        self.assertEqual(c.schedule_mode.store.saves, [])
        restarted = configured(slots=c.data.schedules, backup=c.schedule_mode.backup)
        await restarted.schedule_mode.initialize()
        self.assertEqual(restarted.schedule_mode.backup, self.backup())

    async def test_attributes_preserve_backup_without_claiming_restoration(self):
        c = configured(slots=[replace(FIRST, end_hour=8)], backup=self.backup())
        await c.schedule_mode.initialize()
        attrs = c.always_on_attributes
        self.assertTrue(c.always_on)
        self.assertFalse(attrs["experimental_enabled"])
        self.assertFalse(attrs["writes_supported"])
        self.assertFalse(attrs["restore_available"])
        self.assertEqual(attrs["saved_start"], "08:00")
        self.assertEqual(len(attrs["saved_schedule"]), 2)

    async def test_corrupt_backup_is_preserved(self):
        c = configured()
        c.schedule_mode.store.data = {"version": 50, "backup": None}
        await c.schedule_mode.initialize()
        self.assertIsNotNone(c.schedule_mode.error)
        with self.assertRaisesRegex(Exception, "unavailable pending hardware"):
            await c.async_set_always_on(False)
        self.assertEqual(c.schedule_mode.store.saves, [])
        self.assertEqual(c.commands, [])

    async def test_direct_time_edit_cannot_recreate_all_day(self):
        c = configured()
        with self.assertRaises(Exception):
            await c.async_set_schedule(end_hour=8)
        self.assertEqual(c.commands, [])
        self.assertIsNone(c.schedule_mode.backup)

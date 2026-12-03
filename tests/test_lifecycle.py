"""Config-entry lifecycle wiring with isolated Home Assistant module stubs."""

import asyncio
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sys
import types
from zoneinfo import ZoneInfo
import unittest
from unittest.mock import AsyncMock, Mock, patch, call


ROOT = Path(__file__).parents[1] / "custom_components/aromatech_ambience"
DOMAIN = "aromatech_ambience"


def module(name, **attrs):
    result = types.ModuleType(name)
    result.__dict__.update(attrs)
    return result


class TestLifecycle(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.events = []
        self.zone = ZoneInfo("America/Toronto")
        self.get_time_zone = Mock(return_value=self.zone)
        self.now = datetime(2026, 12, 3, 17, tzinfo=timezone.utc)
        self.boost_unsubscribe = Mock()
        self.coordinator = types.SimpleNamespace(
            async_initialize_storage=AsyncMock(side_effect=lambda entry_id: self.events.append("storage")),
            async_initialize_schedule_mode=AsyncMock(side_effect=lambda entry_id: self.events.append("schedule_mode")),
            async_refresh=AsyncMock(side_effect=lambda: self.events.append("refresh")),
            async_close=AsyncMock(),
            async_start_timers=Mock(side_effect=lambda: self.events.append("timers")),
            async_add_listener=Mock(side_effect=self.add_boost_listener),
            async_update_listeners=Mock(),
            async_set_schedule=AsyncMock(), async_set_power=AsyncMock(),
            data=None, last_update_success=False, options={},
            async_apply_inventory_options=AsyncMock(side_effect=self.apply_options),
        )
        self.coordinator_factory = Mock(return_value=self.coordinator)
        self.setup_services = Mock()
        self.schema = object()
        self.config_entry_schema = Mock(return_value=self.schema)
        self.store = types.SimpleNamespace(async_remove=AsyncMock())
        self.store_factory = Mock(return_value=self.store)
        self.inventory_store = types.SimpleNamespace(async_remove=AsyncMock())
        self.boost_store = types.SimpleNamespace(
            async_load=AsyncMock(side_effect=self.load_boost),
            async_save=AsyncMock(), async_remove=AsyncMock(),
        )
        self.inventory_factory = Mock(side_effect=self.make_inventory_store)
        self.dismiss = Mock()
        self.track_boost_end = Mock()
        self.boost_cancel_end = self.track_boost_end.return_value
        package = "ambience_lifecycle_test"
        stubs = {
            "homeassistant": module("homeassistant"),
            "homeassistant.components": module("homeassistant.components", persistent_notification=types.SimpleNamespace(async_dismiss=self.dismiss)),
            "homeassistant.components.diagnostics": module(
                "homeassistant.components.diagnostics",
                async_redact_data=lambda data, keys: {key: "**REDACTED**" if key in keys else value
                                                     for key, value in data.items()}),
            package + ".inventory_store": module(package + ".inventory_store", InventoryStore=self.inventory_factory),
            "homeassistant.config_entries": module("homeassistant.config_entries", ConfigEntry=object),
            "homeassistant.const": module("homeassistant.const", CONF_ADDRESS="address",
                Platform=types.SimpleNamespace(BUTTON="button", LIGHT="light", NUMBER="number", SENSOR="sensor",
                                               SWITCH="switch", TIME="time")),
            "homeassistant.exceptions": module(
                "homeassistant.exceptions",
                ConfigEntryError=type("ConfigEntryError", (Exception,), {}),
                HomeAssistantError=type("HomeAssistantError", (Exception,), {})),
            "homeassistant.util": module(
                "homeassistant.util",
                dt=types.SimpleNamespace(get_time_zone=self.get_time_zone, utcnow=lambda: self.now)),
            "homeassistant.core": module("homeassistant.core", HomeAssistant=object, callback=lambda fn: fn),
            "homeassistant.helpers": module("homeassistant.helpers"),
            "homeassistant.helpers.config_validation": module(
                "homeassistant.helpers.config_validation",
                config_entry_only_config_schema=self.config_entry_schema),
            "homeassistant.helpers.event": module(
                "homeassistant.helpers.event", async_track_point_in_utc_time=self.track_boost_end),
            "homeassistant.helpers.storage": module("homeassistant.helpers.storage", Store=self.store_factory),
            package + ".coordinator": module(package + ".coordinator",
                                               AmbienceCoordinator=self.coordinator_factory),
            package + ".services": module(package + ".services", async_setup_services=self.setup_services),
        }
        spec = importlib.util.spec_from_file_location(
            package, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
        self.integration = importlib.util.module_from_spec(spec)
        stubs[package] = self.integration
        # Keep lazy imports isolated through the test, then restore the original
        # global modules even if an assertion or async handler raises.
        self.module_patch = patch.dict(sys.modules, stubs)
        self.module_patch.start()
        self.addCleanup(self.module_patch.stop)
        spec.loader.exec_module(self.integration)
        self.boost_module = importlib.import_module(f"{package}.boost")

        self.hass = types.SimpleNamespace(
            data={}, config=types.SimpleNamespace(time_zone="America/Toronto"),
            config_entries=types.SimpleNamespace(
                async_forward_entry_setups=AsyncMock(side_effect=self.forward),
                async_unload_platforms=AsyncMock(return_value=True), async_reload=AsyncMock()))
        self.unsubscribe = object()
        self.entry = types.SimpleNamespace(
            entry_id="entry-1", data={"address": "test-address"}, options={},
            add_update_listener=Mock(return_value=self.unsubscribe), async_on_unload=Mock())

    def make_inventory_store(self, hass, entry_id, *, suffix="inventory"):
        if suffix == "boost":
            self.events.append("boost_store")
            return self.boost_store
        return self.inventory_store

    async def load_boost(self):
        await asyncio.sleep(0)
        self.events.append("boost_load")

    def use_active_boost_store(self):
        self.boost_store.async_load.side_effect = None
        self.boost_store.async_load.return_value = {
            "version": 1,
            "boost": {
                "phase": "active",
                "ends_at": "2026-12-03T17:30:00+00:00",
                "restore": {"power": False, "intensity": 2, "start_hour": 8, "end_hour": 20},
            },
        }

    def add_boost_listener(self, listener):
        self.events.append("boost_listen")
        return self.boost_unsubscribe

    async def apply_options(self, options):
        self.coordinator.options = dict(options)

    async def close_boost(self):
        await asyncio.sleep(0)
        self.events.append("boost_closed")

    def track_coordinator_close(self):
        self.coordinator.async_close.side_effect = lambda: self.events.append("coordinator_closed")

    async def forward(self, entry, platforms):
        self.assertIs(self.hass.data[DOMAIN][entry.entry_id], self.coordinator)
        self.events.append("forward")

    async def test_declares_config_entry_only_schema(self):
        self.config_entry_schema.assert_called_once_with(DOMAIN)
        self.assertIs(self.integration.CONFIG_SCHEMA, self.schema)

    async def test_domain_setup_registers_services_without_devices(self):
        self.assertTrue(await self.integration.async_setup(self.hass, {}))
        self.setup_services.assert_called_once_with(self.hass)
        self.coordinator_factory.assert_not_called()

    async def test_setup_restores_before_refresh_and_forwards_after_publish(self):
        self.entry.options = {"scan_interval": 45, "experimental_schedule_writes": True}
        self.hass.data = {DOMAIN: {"another-entry": object()}}
        other = self.hass.data[DOMAIN]["another-entry"]
        self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))
        self.coordinator_factory.assert_called_once_with(
            self.hass, "test-address", 45, time_zone=self.zone,
            options=dict(self.entry.options))
        self.get_time_zone.assert_called_once_with("America/Toronto")
        self.assertIs(self.coordinator_factory.call_args.kwargs["time_zone"], self.zone)
        self.assertEqual(self.events, [
            "storage", "schedule_mode", "boost_store", "boost_load",
            "refresh", "forward", "timers", "boost_listen",
        ])
        self.coordinator.async_initialize_storage.assert_awaited_once_with("entry-1")
        self.assertIs(self.hass.data[DOMAIN]["another-entry"], other)
        self.hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
            self.entry, self.integration.PLATFORMS)
        self.entry.add_update_listener.assert_called_once_with(self.integration._async_reload)
        self.entry.async_on_unload.assert_called_once_with(self.unsubscribe)

    async def test_setup_defaults_keep_experimental_writes_disabled(self):
        self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))
        self.coordinator_factory.assert_called_once_with(
            self.hass, "test-address", 300, time_zone=self.zone,
            options={})

    async def test_invalid_timezone_fails_before_storage_or_ble(self):
        self.get_time_zone.return_value = None
        with self.assertRaisesRegex(self.integration.ConfigEntryError, "timezone"):
            await self.integration.async_setup_entry(self.hass, self.entry)
        self.coordinator_factory.assert_not_called()
        self.assertEqual(self.events, [])

    async def test_initial_ble_unavailability_does_not_skip_entity_setup(self):
        self.coordinator.last_update_success = False
        self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))
        self.hass.config_entries.async_forward_entry_setups.assert_awaited_once()
        self.assertIs(self.hass.data[DOMAIN]["entry-1"], self.coordinator)

    async def test_setup_creates_and_starts_boost(self):
        with patch.object(
            self.integration, "BoostController", wraps=self.boost_module.BoostController,
            create=True,
        ) as boost_factory:
            self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))

        self.inventory_factory.assert_called_once_with(self.hass, "entry-1", suffix="boost")
        boost_factory.assert_called_once_with(
            self.hass, self.coordinator, self.boost_store, "entry-1", time_zone=self.zone)
        self.assertIsInstance(self.coordinator.boost, self.boost_module.BoostController)
        self.boost_store.async_load.assert_awaited_once_with()
        self.coordinator.async_add_listener.assert_called_once()
        self.assertLess(self.events.index("schedule_mode"), self.events.index("boost_store"))
        self.assertLess(self.events.index("boost_load"), self.events.index("refresh"))
        self.assertLess(self.events.index("forward"), self.events.index("boost_listen"))

    async def test_corrupt_boost_store_does_not_block_setup(self):
        self.boost_store.async_load.return_value = {"version": 2, "boost": None}
        self.boost_store.async_load.side_effect = None
        self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))

        boost = self.coordinator.boost
        self.assertIsInstance(boost, self.boost_module.BoostController)
        self.assertEqual(boost.error, "Boost storage cannot be read: ValueError")
        self.assertFalse(boost.active)
        self.hass.config_entries.async_forward_entry_setups.assert_awaited_once()
        self.assertIs(self.hass.data[DOMAIN]["entry-1"], self.coordinator)
        with self.assertRaisesRegex(self.boost_module.HomeAssistantError, boost.error):
            await boost.async_start(30, 5)
        self.boost_store.async_load.assert_awaited_once_with()
        self.boost_store.async_save.assert_not_awaited()
        self.boost_store.async_remove.assert_not_awaited()
        self.coordinator.async_refresh.assert_awaited_once()
        self.coordinator.async_set_schedule.assert_not_awaited()
        self.coordinator.async_set_power.assert_not_awaited()

    async def test_boost_settings_constants_define_defaults_for_existing_entries(self):
        const = importlib.import_module(f"{self.integration.__name__}.const")
        self.assertEqual((const.CONF_BOOST_MINUTES, const.CONF_BOOST_INTENSITY),
                         ("boost_minutes", "boost_intensity"))
        self.assertEqual((const.DEFAULT_BOOST_MINUTES, const.DEFAULT_BOOST_INTENSITY), (30, 5))
        self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))
        self.assertEqual(self.coordinator.options, {})

    async def test_boost_settings_apply_live_with_the_original_end_and_restore(self):
        self.use_active_boost_store()
        self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))
        boost = self.coordinator.boost
        active_boost = boost.diagnostics()

        self.entry.options = {"boost_minutes": 45, "boost_intensity": 3}
        (update_listener,), _ = self.entry.add_update_listener.call_args
        await update_listener(self.hass, self.entry)

        self.coordinator.async_apply_inventory_options.assert_awaited_once_with(self.entry.options)
        self.assertEqual(self.coordinator.options, self.entry.options)
        self.hass.config_entries.async_reload.assert_not_awaited()
        self.coordinator.async_refresh.assert_awaited_once()
        self.assertTrue(boost.active)
        self.assertEqual(boost.diagnostics(), active_boost)
        self.track_boost_end.assert_called_once()
        self.boost_cancel_end.assert_not_called()
        self.boost_store.async_save.assert_not_awaited()
        self.coordinator.async_set_schedule.assert_not_awaited()
        self.coordinator.async_set_power.assert_not_awaited()
        self.assertTrue(await self.integration.async_unload_entry(self.hass, self.entry))
        self.boost_cancel_end.assert_called_once_with()

    async def test_diagnostics_include_boost_state_and_storage_error(self):
        package = self.integration.__name__
        diagnostics = importlib.import_module(f"{package}.diagnostics")
        estimation = importlib.import_module(f"{package}.estimation")
        self.coordinator.inventory_manager = None
        self.coordinator.estimates = estimation.UsageEstimator(self.zone, 605)
        self.coordinator.bluetooth_health = "unknown"
        self.coordinator.bluetooth_confirmation_age = None
        self.coordinator.trace = []
        self.boost_store.async_load.side_effect = ValueError("corrupt storage")
        self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))

        result = await diagnostics.async_get_config_entry_diagnostics(self.hass, self.entry)

        self.assertEqual(result["entry"]["data"], {"address": "**REDACTED**"})
        self.assertEqual(result["boost"], {
            "phase": None, "ends_at": None, "restore_pending": False, "restore": None,
            "error": "Boost storage cannot be read: ValueError",
        })

    async def test_options_listener_reloads_matching_entry(self):
        self.hass.data = {DOMAIN: {"entry-1": self.coordinator}}
        self.entry.options = {"scan_interval": 60}
        await self.integration._async_reload(self.hass, self.entry)
        self.hass.config_entries.async_reload.assert_awaited_once_with("entry-1")

    async def test_threshold_options_apply_live_without_reload(self):
        self.hass.data = {DOMAIN: {"entry-1": self.coordinator}}
        self.entry.options = {"low_oil_g": 9, "refill_notifications": True}
        await self.integration._async_reload(self.hass, self.entry)
        self.coordinator.async_apply_inventory_options.assert_awaited_once_with(self.entry.options)
        self.hass.config_entries.async_reload.assert_not_awaited()

    async def test_app_compatibility_option_applies_without_reload_or_refresh(self):
        self.hass.data = {DOMAIN: {"entry-1": self.coordinator}}
        self.entry.options = {"app_light_compatibility": True}
        await self.integration._async_reload(self.hass, self.entry)
        self.coordinator.async_apply_inventory_options.assert_awaited_once_with(self.entry.options)
        self.hass.config_entries.async_reload.assert_not_awaited()
        self.coordinator.async_refresh.assert_not_awaited()

    async def test_legacy_experimental_option_does_not_trigger_reload(self):
        self.hass.data = {DOMAIN: {"entry-1": self.coordinator}}
        self.entry.options = {"experimental_schedule_writes": True}
        await self.integration._async_reload(self.hass, self.entry)
        self.hass.config_entries.async_reload.assert_not_awaited()
        self.coordinator.async_apply_inventory_options.assert_awaited_once_with(self.entry.options)

    async def test_unloaded_options_listener_is_noop(self):
        await self.integration._async_reload(self.hass, self.entry)
        self.hass.config_entries.async_reload.assert_not_awaited()
        self.coordinator.async_apply_inventory_options.assert_not_awaited()

    async def test_failed_platform_unload_keeps_coordinator_open(self):
        self.coordinator.boost = types.SimpleNamespace(async_close=AsyncMock())
        self.hass.data = {DOMAIN: {"entry-1": self.coordinator}}
        self.hass.config_entries.async_unload_platforms.return_value = False
        self.assertFalse(await self.integration.async_unload_entry(self.hass, self.entry))
        self.assertIs(self.hass.data[DOMAIN]["entry-1"], self.coordinator)
        self.coordinator.boost.async_close.assert_not_awaited()
        self.coordinator.async_close.assert_not_awaited()

    async def test_successful_unload_closes_only_target_entry(self):
        self.coordinator.boost = types.SimpleNamespace(async_close=AsyncMock())
        other = object()
        self.hass.data = {DOMAIN: {"entry-1": self.coordinator, "another-entry": other}}
        self.assertTrue(await self.integration.async_unload_entry(self.hass, self.entry))
        self.hass.config_entries.async_unload_platforms.assert_awaited_once_with(
            self.entry, self.integration.PLATFORMS)
        self.coordinator.async_close.assert_awaited_once_with()
        self.assertNotIn("entry-1", self.hass.data[DOMAIN])
        self.assertIs(self.hass.data[DOMAIN]["another-entry"], other)

    async def test_unload_closes_boost_before_coordinator(self):
        boost = types.SimpleNamespace(async_close=AsyncMock(side_effect=self.close_boost))
        self.coordinator.boost = boost
        self.hass.data[DOMAIN] = {"entry-1": self.coordinator}
        self.track_coordinator_close()

        self.assertTrue(await self.integration.async_unload_entry(self.hass, self.entry))

        boost.async_close.assert_awaited_once_with()
        self.coordinator.async_close.assert_awaited_once_with()
        self.assertEqual(self.events[-2:], ["boost_closed", "coordinator_closed"])

    async def test_cancelled_unload_waits_for_in_progress_boost_store_write(self):
        self.use_active_boost_store()
        self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))
        self.track_coordinator_close()
        write_started = asyncio.Event()
        finish_write = asyncio.Event()
        boost_closing = asyncio.Event()
        self.boost_unsubscribe.side_effect = boost_closing.set

        async def save_boost(_data):
            write_started.set()
            await finish_write.wait()
            self.events.append("boost_store_write_completed")

        self.boost_store.async_save.side_effect = save_boost
        stop = asyncio.create_task(self.coordinator.boost.async_stop())
        unload = None
        try:
            await asyncio.wait_for(write_started.wait(), 1)
            unload = asyncio.create_task(self.integration.async_unload_entry(self.hass, self.entry))
            await asyncio.wait_for(boost_closing.wait(), 1)
            unload.cancel()
            await asyncio.sleep(0)

            self.coordinator.async_close.assert_not_awaited()
            self.assertFalse(unload.done())
        finally:
            finish_write.set()
            await stop
            if unload is not None:
                with self.assertRaises(asyncio.CancelledError):
                    await unload

        self.coordinator.async_close.assert_awaited_once_with()
        self.assertEqual(self.events[-2:], ["boost_store_write_completed", "coordinator_closed"])

    async def test_setup_failure_waits_for_boost_close_and_removes_published_coordinator(self):
        other = object()
        self.hass.data[DOMAIN] = {"another-entry": other}
        boost = types.SimpleNamespace(
            initialize=AsyncMock(),
            start_listening=Mock(),
            async_close=AsyncMock(side_effect=self.close_boost),
        )
        self.track_coordinator_close()
        self.entry.add_update_listener.side_effect = RuntimeError("listener registration failed")
        with patch.object(self.integration, "BoostController", return_value=boost, create=True):
            with self.assertRaisesRegex(RuntimeError, "listener registration failed"):
                await self.integration.async_setup_entry(self.hass, self.entry)

        boost.start_listening.assert_called_once_with()
        boost.async_close.assert_awaited_once_with()
        self.coordinator.async_close.assert_awaited_once_with()
        self.assertEqual(self.events[-2:], ["boost_closed", "coordinator_closed"])
        self.assertEqual(self.hass.data[DOMAIN], {"another-entry": other})

    async def test_cancelled_first_refresh_closes_initialized_boost(self):
        boost = types.SimpleNamespace(
            initialize=AsyncMock(),
            start_listening=Mock(),
            async_close=AsyncMock(side_effect=self.close_boost),
        )
        self.track_coordinator_close()
        self.coordinator.async_refresh.side_effect = asyncio.CancelledError
        with patch.object(self.integration, "BoostController", return_value=boost, create=True):
            with self.assertRaises(asyncio.CancelledError):
                await self.integration.async_setup_entry(self.hass, self.entry)

        boost.initialize.assert_awaited_once_with()
        boost.start_listening.assert_not_called()
        boost.async_close.assert_awaited_once_with()
        self.coordinator.async_close.assert_awaited_once_with()
        self.assertEqual(self.events[-2:], ["boost_closed", "coordinator_closed"])
        self.assertNotIn("entry-1", self.hass.data.get(DOMAIN, {}))

    async def test_removal_deletes_versioned_per_entry_store(self):
        await self.integration.async_remove_entry(self.hass, self.entry)
        self.store_factory.assert_called_once_with(self.hass, 1, "aromatech_ambience.entry-1")
        self.store.async_remove.assert_awaited_once_with()
        self.inventory_factory.assert_has_calls([call(self.hass, "entry-1"), call(self.hass, "entry-1", suffix="schedule_mode")])
        self.assertEqual(self.inventory_store.async_remove.await_count, 2)
        self.assertEqual(self.dismiss.call_args_list.count(
            call(self.hass, "aromatech_ambience_refill_entry-1")), 1)

    async def test_remove_entry_removes_boost_store_and_notification(self):
        await self.integration.async_remove_entry(self.hass, self.entry)
        self.inventory_factory.assert_any_call(self.hass, "entry-1", suffix="boost")
        self.boost_store.async_remove.assert_awaited_once_with()
        self.assertEqual(self.dismiss.call_args_list.count(
            call(self.hass, "aromatech_ambience_boost_entry-1")), 1)


if __name__ == "__main__":
    unittest.main()

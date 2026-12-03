"""Options forms with real voluptuous and isolated HA-shaped flow/selector stubs.

These checks do not claim live Home Assistant frontend validation.
"""
import importlib.util
import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

try:
    import voluptuous as vol
except ImportError:
    vol = None

ROOT = Path(__file__).parents[1] / "custom_components/aromatech_ambience"


class FormError(Exception):
    pass


def load_flow():
    def module(name, **attrs):
        result = types.ModuleType(name)
        result.__dict__.update(attrs)
        return result

    class Flow:
        def __init_subclass__(cls, **kwargs):
            pass

        def async_show_form(self, **kwargs):
            return {"type": "form", **kwargs}

        def async_show_menu(self, **kwargs):
            return {"type": "menu", **kwargs}

        def async_create_entry(self, **kwargs):
            return {"type": "create_entry", **kwargs}

        def async_abort(self, **kwargs):
            return {"type": "abort", **kwargs}

    class SelectSelector:
        def __init__(self, config):
            self.config = config

        def __call__(self, value):
            if self.config.get("custom_value") and isinstance(value, str):
                return value
            return vol.In([option["value"] for option in self.config["options"]])(value)

    class NumberSelector:
        def __init__(self, config):
            self.config = config

        def __call__(self, value):
            if isinstance(value, bool):
                raise vol.Invalid("Not a number")
            return vol.All(vol.Coerce(float), vol.Range(min=self.config["min"], max=self.config["max"]))(value)

    async def translations(hass, language, category, integrations):
        strings = json.loads((ROOT / "strings.json").read_text())
        result = {}
        def flatten(value, key):
            if isinstance(value, dict):
                for name, item in value.items():
                    flatten(item, f"{key}.{name}")
            else:
                result[key] = value
        flatten(strings[category], f"component.aromatech_ambience.{category}")
        return result

    selectors = module("homeassistant.helpers.selector", SelectSelector=SelectSelector,
                       SelectSelectorConfig=dict, SelectSelectorMode=types.SimpleNamespace(DROPDOWN="dropdown"),
                       NumberSelector=NumberSelector, NumberSelectorConfig=dict,
                       NumberSelectorMode=types.SimpleNamespace(BOX="box", SLIDER="slider"))
    name = "ambience_forms_under_test"
    stubs = {
        "homeassistant": module("homeassistant"),
        "homeassistant.components": module("homeassistant.components", bluetooth=types.SimpleNamespace()),
        "homeassistant.config_entries": module("homeassistant.config_entries", ConfigEntry=object,
                                                ConfigFlow=Flow, ConfigFlowResult=dict, OptionsFlow=Flow),
        "homeassistant.const": module("homeassistant.const", CONF_ADDRESS="address"),
        "homeassistant.core": module("homeassistant.core", callback=lambda fn: fn),
        "homeassistant.exceptions": module("homeassistant.exceptions", HomeAssistantError=FormError),
        "homeassistant.helpers": module("homeassistant.helpers", selector=selectors),
        "homeassistant.helpers.translation": module("homeassistant.helpers.translation", async_get_translations=translations),
        name: module(name, __path__=[str(ROOT)]),
    }
    spec = importlib.util.spec_from_file_location(name + ".config_flow", ROOT / "config_flow.py")
    loaded = importlib.util.module_from_spec(spec)
    stubs[spec.name] = loaded
    with patch.dict(sys.modules, stubs):
        spec.loader.exec_module(loaded)
    return loaded


@unittest.skipUnless(vol is not None, "voluptuous unavailable; run dependency-equipped form lane")
class DiscoveryFlowTest(unittest.IsolatedAsyncioTestCase):
    async def result(self, current, advertisements):
        module = load_flow()
        flow = module.AmbienceConfigFlow()
        flow.hass = object()
        flow._async_current_ids = lambda: current
        module.bluetooth.async_discovered_service_info = lambda hass: [
            types.SimpleNamespace(address=address, name=name)
            for address, name in advertisements
        ]
        return await flow.async_step_user()

    async def test_first_setup_without_advertisements(self):
        result = await self.result(set(), [])
        self.assertEqual(result, {"type": "abort", "reason": "no_devices_found"})

    async def test_existing_entry_without_recent_advertisements(self):
        result = await self.result({"existing"}, [])
        self.assertEqual(result, {"type": "abort", "reason": "no_new_devices_found"})

    async def test_only_configured_diffuser_is_excluded(self):
        result = await self.result({"existing"}, [("existing", "Ambience")])
        self.assertEqual(result["reason"], "no_new_devices_found")

    async def test_second_diffuser_remains_selectable(self):
        result = await self.result({"existing"}, [
            ("existing", "Ambience"), ("new", "Ambience Two"), ("other", "Other device")])
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["data_schema"]({"address": "new"}), {"address": "new"})
        for address in ("existing", "other"):
            with self.assertRaises(vol.Invalid):
                result["data_schema"]({"address": address})

    async def test_first_diffuser_remains_selectable(self):
        result = await self.result(set(), [("new", "Ambience")])
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["data_schema"]({"address": "new"}), {"address": "new"})


@unittest.skipUnless(vol is not None, "voluptuous unavailable; run dependency-equipped form lane")
class OptionsFlowTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.module = load_flow()
        self.flow = self.module.AmbienceOptionsFlow()
        self.flow.config_entry = types.SimpleNamespace(entry_id="entry", options={"kept_option": 42})
        self.inventory = types.SimpleNamespace(
            scents={"scent-11111111": {"name": "Same"}, "scent-22222222": {"name": "Same"}},
            bottles={"bottle-11111111": {"name": "Same", "fills": [{"scent_id": "scent-11111111"}]},
                     "bottle-22222222": {"name": "Same", "fills": [{"scent_id": "scent-22222222"}]}},
            active_bottle_id="bottle-11111111")
        self.coordinator = types.SimpleNamespace(inventory=self.inventory,
                                                async_inventory_action=AsyncMock(), async_acknowledge_refill=AsyncMock())
        self.flow.hass = types.SimpleNamespace(data={"aromatech_ambience": {"entry": self.coordinator}})

    async def test_menu_exposes_every_management_route(self):
        result = await self.flow.async_step_init()
        self.assertEqual(result["menu_options"], ["start_bottle", "record_weight", "manage", "settings"])
        starts = await self.flow.async_step_start_bottle()
        manage = await self.flow.async_step_manage()
        self.assertEqual(starts["menu_options"], ["start_refill", "start_new", "start_resume"])
        self.assertEqual(manage["menu_options"],
                         ["edit_scent", "edit_bottle", "archive_bottle", "delete_scent", "delete_bottle"])
        for step in ["record_weight", "settings", *starts["menu_options"], *manage["menu_options"]]:
            form = await getattr(self.flow, "async_step_" + step)()
            self.assertEqual(form["type"], "form")
            self.assertEqual(form["step_id"], step)

    async def test_duplicate_names_have_distinct_id_suffixes(self):
        form = await self.flow.async_step_edit_bottle()
        selected = next(value for key, value in form["data_schema"].schema.items() if key.schema == "bottle_id")
        self.assertEqual(selected.config["options"], [
            {"value": "bottle-11111111", "label": "Same (11111111)"},
            {"value": "bottle-22222222", "label": "Same (22222222)"}])

    async def test_mutation_returns_menu_preserves_options_and_only_sends_named_fields(self):
        result = await self.flow.async_step_edit_bottle({"bottle_id": "bottle-11111111", "name": "New"})
        self.coordinator.async_inventory_action.assert_awaited_once_with("edit_bottle", bottle_id="bottle-11111111", name="New")
        self.assertEqual(result["type"], "menu")
        self.assertEqual(self.flow.config_entry.options, {"kept_option": 42})

    async def test_every_operation_routes_to_shared_mutation_boundary(self):
        examples = {
            "edit_scent": {"scent_id": "scent-11111111", "brand": "Brand"},
            "edit_bottle": {"bottle_id": "bottle-11111111", "name": "New"},
            "delete_scent": {"scent_id": "scent-11111111", "confirm": True},
            "archive_bottle": {"bottle_id": "bottle-22222222", "archived": False},
            "delete_bottle": {"bottle_id": "bottle-22222222", "confirm": True},
        }
        for action, fields in examples.items():
            with self.subTest(action=action):
                self.coordinator.async_inventory_action.reset_mock()
                result = await getattr(self.flow, "async_step_" + action)(fields)
                self.assertEqual(result["type"], "menu")
                self.coordinator.async_inventory_action.assert_awaited_once_with(action, **fields)
        for step, submitted, sent in (
                ("start_new", {"scent": "scent-11111111"}, {"mode": "new", "scent_id": "scent-11111111", "oil_g": 60.0}),
                ("start_refill", {"scent": "scent-22222222"}, {"mode": "refill", "scent_id": "scent-22222222", "oil_g": 60.0}),
                ("start_resume", {"bottle_id": "bottle-22222222"}, {"mode": "resume", "bottle_id": "bottle-22222222"})):
            with self.subTest(step=step):
                self.coordinator.async_inventory_action.reset_mock()
                result = await getattr(self.flow, "async_step_" + step)(submitted)
                self.assertEqual(result["type"], "menu")
                self.coordinator.async_inventory_action.assert_awaited_once_with("start_bottle", **sent)

    async def test_new_bottle_presets_default_custom_and_unknown_tare(self):
        base = {"name": "Bottle", "scent": "scent-11111111"}
        sent = {"name": "Bottle", "scent_id": "scent-11111111", "mode": "new"}
        for size, expected in [(None, 60), ("30", 30), ("120", 120)]:
            self.coordinator.async_inventory_action.reset_mock()
            fields = {**base, **({"bottle_size": size} if size else {})}
            result = await self.flow.async_step_start_new(fields)
            self.assertEqual(result["type"], "menu")
            self.coordinator.async_inventory_action.assert_awaited_once_with("start_bottle", **sent, oil_g=expected)
        for extra in ({"bottle_size": "custom", "oil_g": 42.5},
                      {"oil_g": 42.5}, {"bottle_size": "30", "gross_g": 82, "empty_g": 40}):
            self.coordinator.async_inventory_action.reset_mock()
            result = await self.flow.async_step_start_new({**base, **extra})
            self.assertEqual(result["type"], "menu")
            self.coordinator.async_inventory_action.assert_awaited_once_with(
                "start_bottle", **sent, **{k: v for k, v in extra.items() if k != "bottle_size"})
        self.coordinator.async_inventory_action.reset_mock()
        for extra in ({"bottle_size": "custom"}, {"bottle_size": "invalid"}):
            result = await self.flow.async_step_start_new({**base, **extra})
            self.assertEqual(result["errors"], {"base": "invalid_input"})
        self.coordinator.async_inventory_action.assert_not_awaited()

    async def test_name_only_scent_does_not_inject_rate_into_edits(self):
        await self.flow.async_step_edit_scent({"scent_id": "scent-11111111", "name": "Rename"})
        self.coordinator.async_inventory_action.assert_awaited_once_with("edit_scent", scent_id="scent-11111111", name="Rename")

    async def test_delete_requires_explicit_confirmation(self):
        result = await self.flow.async_step_delete_bottle({"bottle_id": "bottle-11111111"})
        self.assertEqual(result["errors"], {"confirm": "confirmation_required"})
        self.coordinator.async_inventory_action.assert_not_awaited()

    async def test_settings_merge_existing_options_and_reject_equal_thresholds(self):
        result = await self.flow.async_step_settings({"low_oil_g": 0, "depleted_oil_g": 0})
        self.assertEqual(result["errors"], {"low_oil_g": "threshold_order"})
        result = await self.flow.async_step_settings({"refill_notifications": True})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"]["kept_option"], 42)
        self.assertTrue(result["data"]["refill_notifications"])
        self.assertNotIn("experimental_schedule_writes", result["data"])
        self.assertEqual(result["data"]["refill_days"], 7)
        self.assertFalse(result["data"]["app_light_compatibility"])

    async def test_settings_shows_boost_defaults(self):
        self.flow.config_entry.options = {}
        fields = {
            "boost_minutes": (30, {"min": 5, "max": 240, "step": 5, "mode": "box", "unit_of_measurement": "min"}),
            "boost_intensity": (5, {"min": 1, "max": 5, "step": 1, "mode": "slider"}),
        }
        result = await self.flow.async_step_settings()
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "settings")
        self.assertEqual(result["errors"], {})
        schema = {marker.schema: (marker, field_selector)
                  for marker, field_selector in result["data_schema"].schema.items()}
        for key, (default, config) in fields.items():
            with self.subTest(field=key):
                self.assertIn(key, schema)
                marker, field_selector = schema[key]
                self.assertIsInstance(marker, vol.Required)
                self.assertEqual(marker.default(), default)
                self.assertIsInstance(field_selector, self.module.selector.NumberSelector)
                self.assertEqual(field_selector.config, config)

        strings = (ROOT / "strings.json").read_bytes()
        self.assertEqual(strings, (ROOT / "translations" / "en.json").read_bytes())
        settings = json.loads(strings)["options"]["step"]["settings"]
        self.assertEqual(settings["data"]["boost_minutes"], "Boost length (minutes)")
        self.assertEqual(settings["data"]["boost_intensity"], "Boost level (1–5)")
        self.assertTrue(settings["description"].endswith(". Boost settings apply to the next boost."))

    async def test_settings_saves_boost_values_as_int(self):
        options = {"kept_option": 42, "refill_notifications": True, "boost_minutes": 60, "boost_intensity": 4}
        self.flow.config_entry.options = options.copy()
        form = await self.flow.async_step_settings()
        defaults = form["data_schema"]({})
        self.assertEqual(defaults.get("boost_minutes"), 60)
        self.assertEqual(defaults.get("boost_intensity"), 4)

        for minutes, intensity in ((45.0, 3.0), (5.0, 1.0), (240.0, 5.0)):
            with self.subTest(minutes=minutes, intensity=intensity):
                result = await self.flow.async_step_settings({"boost_minutes": minutes, "boost_intensity": intensity})
                self.assertEqual(result["type"], "create_entry")
                self.assertEqual(result["data"]["boost_minutes"], int(minutes))
                self.assertEqual(result["data"]["boost_intensity"], int(intensity))
                self.assertIs(type(result["data"]["boost_minutes"]), int)
                self.assertIs(type(result["data"]["boost_intensity"]), int)
                self.assertEqual(result["data"]["kept_option"], 42)
                self.assertIs(result["data"]["refill_notifications"], True)
                self.assertEqual(self.flow.config_entry.options, options)

    async def test_settings_rejects_bad_boost_values(self):
        options = self.flow.config_entry.options.copy()
        invalid_quantities = (float("nan"), float("inf"), True)
        invalid_values = {
            "boost_minutes": (4, 241, 47, 30.5, *invalid_quantities),
            "boost_intensity": (0, 6, 3.5, *invalid_quantities),
        }
        with patch.object(self.flow, "async_create_entry", wraps=self.flow.async_create_entry) as create_entry:
            for field, values in invalid_values.items():
                for value in values:
                    with self.subTest(field=field, value=value):
                        result = await self.flow.async_step_settings({field: value})
                        self.assertEqual(result["type"], "form")
                        self.assertEqual(result["step_id"], "settings")
                        self.assertEqual(result["errors"], {field: f"{field}_invalid"})
                        self.assertEqual(self.flow.config_entry.options, options)
            self.flow.config_entry.options = {**options, "boost_minutes": 47, "boost_intensity": True}
            result = await self.flow.async_step_settings({})
            self.assertEqual(result["type"], "form")
            self.assertEqual(result["errors"], {
                "boost_minutes": "boost_minutes_invalid",
                "boost_intensity": "boost_intensity_invalid",
            })
            create_entry.assert_not_called()

        errors = json.loads((ROOT / "strings.json").read_bytes())["options"]["error"]
        self.assertEqual(errors["boost_minutes_invalid"], "Enter 5 to 240 minutes in steps of 5.")
        self.assertEqual(errors["boost_intensity_invalid"], "Enter a whole level from 1 to 5.")

    async def test_app_light_compatibility_is_explicit_and_persisted(self):
        result = await self.flow.async_step_settings({"app_light_compatibility": True})
        self.assertTrue(result["data"]["app_light_compatibility"])
        self.flow.config_entry.options = result["data"]
        result = await self.flow.async_step_settings({})
        self.assertTrue(result["data"]["app_light_compatibility"])
        result = await self.flow.async_step_settings({"app_light_compatibility": False})
        self.assertFalse(result["data"]["app_light_compatibility"])

    async def test_validation_and_persistence_errors_stay_on_form(self):
        for error in (ValueError("Referenced scent cannot be deleted"), FormError("Could not persist inventory")):
            self.coordinator.async_inventory_action.side_effect = error
            result = await self.flow.async_step_edit_scent({"scent_id": "scent-11111111", "name": "New"})
            self.assertEqual(result["type"], "form")
            self.assertEqual(result["errors"], {"base": "operation_failed"})
            self.assertEqual(result["description_placeholders"]["error"], str(error))

    async def test_stale_selection_and_bad_quantities_do_not_mutate(self):
        invalid = [{"bottle_id": "deleted", "gross_g": 100},
                   *({"bottle_id": "bottle-11111111", "gross_g": value} for value in (float("nan"), float("inf"), -1, True))]
        for fields in invalid:
            result = await self.flow.async_step_record_weight(fields)
            self.assertEqual(result["errors"], {"base": "invalid_input"})
        result = await self.flow.async_step_start_new({"name": "Bottle", "scent": "scent-11111111", "empty_g": 50, "gross_g": 100, "oil_g": 50})
        self.assertEqual(result["errors"], {"gross_g": "one_weight"})
        self.coordinator.async_inventory_action.assert_not_awaited()

    async def test_unloaded_entry_is_friendly_abort(self):
        self.flow.hass.data = {}
        result = await self.flow.async_step_record_weight()
        self.assertEqual(result, {"type": "abort", "reason": "not_loaded"})

    async def test_every_form_field_is_accepted_by_inventory_contract(self):
        spec = importlib.util.spec_from_file_location("inventory_form_contract", ROOT / "inventory.py")
        inventory_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(inventory_module)
        actions = inventory_module.Inventory._FIELDS
        mapping = {step: actions["start_bottle"] for step in ("start_refill", "start_new", "start_resume")}
        mapping["record_weight"] = actions["record_weight"] | actions["correct_weight"]
        mapping.update({step: actions[step] for step in
                        ("edit_scent", "edit_bottle", "archive_bottle", "delete_scent", "delete_bottle")})
        for step, accepted in mapping.items():
            schema = self.flow._inventory_schema(step, self.inventory)
            offered = {key.schema if isinstance(key, vol.Marker) else key for key in schema.schema}
            if "scent" in offered:
                offered = (offered - {"scent"}) | {"scent_id", "scent_name"}
            self.assertLessEqual(offered - {"bottle_size", "correction"}, accepted, step)

    async def test_archived_bottle_not_offered_for_resume(self):
        self.inventory.bottles["bottle-22222222"]["archived"] = True
        result = await self.flow.async_step_start_resume({"bottle_id": "bottle-22222222"})
        self.assertEqual(result["errors"], {"base": "invalid_input"})
        self.coordinator.async_inventory_action.assert_not_awaited()


@unittest.skipUnless(vol is not None, "voluptuous unavailable; run dependency-equipped form lane")
class OptionsFlowLedgerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.module = load_flow()
        spec = importlib.util.spec_from_file_location("flow_ledger", ROOT / "inventory.py")
        ledger = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ledger)
        self.inventory = ledger.Inventory()
        self.now = datetime(2026, 12, 2, tzinfo=timezone.utc)
        self.scent_id = self.action("add_scent", name="Hotel", grams_per_spray=1, spray_seconds=10)
        self.active_id = self.action("add_bottle", name="Installed", scent_id=self.scent_id, empty_g=20, oil_g=100)
        self.stored_id = self.action("add_bottle", name="Stored", scent_id=self.scent_id, empty_g=20, oil_g=60)
        self.action("install_bottle", bottle_id=self.active_id)
        self.fill_id = self.inventory.bottles[self.active_id]["fills"][-1]["id"]
        async def mutate(action, **fields):
            return self.action(action, **fields)
        self.coordinator = types.SimpleNamespace(
            inventory=self.inventory, async_inventory_action=AsyncMock(side_effect=mutate))
        self.flow = self.module.AmbienceOptionsFlow()
        self.flow.config_entry = types.SimpleNamespace(entry_id="entry", options={})
        self.flow.hass = types.SimpleNamespace(
            data={"aromatech_ambience": {"entry": self.coordinator}},
            config=types.SimpleNamespace(language="en"))

    def action(self, action, **fields):
        self.now += timedelta(seconds=1)
        return self.inventory.execute(action, self.now, **fields)

    def seed_usage(self):
        self.action("record_weight", gross_g=120)
        self.inventory.apply_usage(10, 100, 0)

    def latest_measurement_id(self, fill_id):
        return next(fill for fill in self.inventory.bottles[self.active_id]["fills"]
                    if fill["id"] == fill_id)["measurements"][-1]["id"]

    def result_text(self, key):
        return json.loads((ROOT / "strings.json").read_text())["options"]["create_entry"][key]

    async def test_menu_has_four_entries_and_manage_submenu(self):
        self.assertEqual((await self.flow.async_step_init())["menu_options"],
                         ["start_bottle", "record_weight", "manage", "settings"])
        self.assertEqual((await self.flow.async_step_manage())["menu_options"],
                         ["edit_scent", "edit_bottle", "archive_bottle", "delete_scent", "delete_bottle"])

    async def test_start_bottle_offers_only_what_applies(self):
        self.assertEqual((await self.flow.async_step_start_bottle())["menu_options"],
                         ["start_refill", "start_new", "start_resume"])
        self.action("archive_bottle", bottle_id=self.stored_id, archived=True)
        self.assertEqual((await self.flow.async_step_start_bottle())["menu_options"],
                         ["start_refill", "start_new"])
        self.action("store_bottle")
        self.assertEqual((await self.flow.async_step_start_bottle())["menu_options"],
                         ["start_new", "start_resume"])
        self.coordinator.inventory = type(self.inventory)()
        form = await self.flow.async_step_start_bottle()
        self.assertEqual((form["type"], form["step_id"]), ("form", "start_new"))

    async def test_refill_form_sends_one_action(self):
        form = await self.flow.async_step_start_refill()
        scent = next(key for key in form["data_schema"].schema if key.schema == "scent")
        self.assertEqual(scent.default(), self.scent_id)
        result = await self.flow.async_step_start_refill({"scent": self.scent_id, "bottle_size": "60"})
        self.coordinator.async_inventory_action.assert_awaited_once_with(
            "start_bottle", mode="refill", scent_id=self.scent_id, oil_g=60.0)
        self.assertEqual(result["type"], "menu")
        self.assertEqual(len(self.inventory.bottles[self.active_id]["fills"]), 2)

    async def test_new_bottle_with_typed_scent(self):
        await self.flow.async_step_start_new({"scent": "Santal", "bottle_size": "60"})
        self.coordinator.async_inventory_action.assert_awaited_once_with(
            "start_bottle", mode="new", scent_name="Santal", oil_g=60.0)
        self.assertNotEqual(self.inventory.active_bottle_id, self.active_id)

    async def test_typed_existing_scent_reuses_its_rate(self):
        await self.flow.async_step_start_new({"scent": "  HOTEL ", "bottle_size": "60"})
        fill = self.inventory.bottles[self.inventory.active_bottle_id]["fills"][-1]
        self.assertEqual(len(self.inventory.scents), 1)
        self.assertEqual(fill["scent_id"], self.scent_id)
        self.assertEqual(fill["rate_g_per_second"], .1)

    async def test_blank_new_bottle_name_uses_default(self):
        for name in ("", "   "):
            with self.subTest(name=name):
                self.coordinator.async_inventory_action.reset_mock()
                result = await self.flow.async_step_start_new({"scent": "Santal", "name": name})
                self.assertEqual(result["type"], "menu")
                self.coordinator.async_inventory_action.assert_awaited_once_with(
                    "start_bottle", mode="new", scent_name="Santal", oil_g=60.0)
                self.assertTrue(self.inventory.bottles[self.inventory.active_bottle_id]["name"].startswith("Santal bottle "))

    async def test_resume_form(self):
        form = await self.flow.async_step_start_resume()
        with self.assertRaises(vol.Invalid):
            form["data_schema"]({"bottle_id": self.active_id})
        await self.flow.async_step_start_resume({"bottle_id": self.stored_id})
        self.coordinator.async_inventory_action.assert_awaited_once_with(
            "start_bottle", mode="resume", bottle_id=self.stored_id)
        self.assertEqual(self.inventory.active_bottle_id, self.stored_id)

    async def test_plain_weighing_shows_result_with_suggestion_and_accept(self):
        self.seed_usage()
        form = await self.flow.async_step_record_weight()
        bottle = next(key for key in form["data_schema"].schema if key.schema == "bottle_id")
        self.assertEqual(bottle.default(), self.active_id)
        result = await self.flow.async_step_record_weight({"bottle_id": self.active_id, "gross_g": 100})
        self.assertEqual(result["step_id"], "weigh_result")
        self.assertEqual(result["data_schema"]({}), {"use_new_rate": False})
        p = result["description_placeholders"]
        self.assertEqual((p["before_g"], p["after_g"], p["refill"]), ("90.0", "80.0", ""))
        self.assertIn("+100%", p["suggestion"])
        done = await self.flow.async_step_weigh_result({"use_new_rate": True})
        self.coordinator.async_inventory_action.assert_awaited_with(
            "accept_rate", bottle_id=self.active_id, fill_id=self.fill_id,
            measurement_id=self.latest_measurement_id(self.fill_id))
        self.assertEqual(done["type"], "menu")
        self.assertEqual(self.inventory.scents[self.scent_id]["rate_g_per_second"], .2)

    async def test_declining_or_closing_keeps_the_rate(self):
        self.seed_usage()
        await self.flow.async_step_record_weight({"bottle_id": self.active_id, "gross_g": 100})
        fill = self.inventory.bottles[self.active_id]["fills"][-1]
        self.assertEqual(fill["measurements"][-1]["net_g"], 80)
        self.assertEqual(fill["rate_g_per_second"], .1)
        saved = self.inventory.to_dict()
        done = await self.flow.async_step_weigh_result({"use_new_rate": False})
        self.assertEqual(done["type"], "menu")
        self.assertEqual(self.inventory.to_dict(), saved)
        self.coordinator.async_inventory_action.assert_awaited_once_with(
            "record_weight", bottle_id=self.active_id, gross_g=100.0)

    async def test_weigh_and_refill_sends_both_weights_and_suggests_for_old_fill(self):
        self.seed_usage()
        result = await self.flow.async_step_record_weight(
            {"bottle_id": self.active_id, "gross_g": 100, "refill_gross_g": 150})
        self.coordinator.async_inventory_action.assert_awaited_once_with(
            "record_weight", bottle_id=self.active_id, gross_g=100.0, refill_gross_g=150.0)
        self.assertIn("use_new_rate", [key.schema for key in result["data_schema"].schema])
        self.assertEqual(result["description_placeholders"]["after_g"], "80.0")
        self.assertIn("130.0", result["description_placeholders"]["refill"])
        self.assertEqual(self.inventory.bottles[self.active_id]["fills"][-1]["initial_g"], 130)
        await self.flow.async_step_weigh_result({"use_new_rate": True})
        self.coordinator.async_inventory_action.assert_awaited_with(
            "accept_rate", bottle_id=self.active_id, fill_id=self.fill_id,
            measurement_id=self.latest_measurement_id(self.fill_id))
        self.assertEqual(self.inventory.bottles[self.active_id]["fills"][-1]["rate_g_per_second"], .2)

    async def test_unbounded_restart_before_weighing_is_shown_as_rough(self):
        self.seed_usage()
        self.inventory.mark_restart()
        result = await self.flow.async_step_record_weight({"bottle_id": self.active_id, "gross_g": 100})
        self.assertIn(self.result_text("rough_untracked_time"), result["description_placeholders"]["suggestion"])

    async def test_weigh_form_errors_stay_on_form_and_save_nothing(self):
        before = self.inventory.to_dict()
        for data, error in (({"gross_g": 100, "refill_gross_g": 90}, "refill_not_greater"),
                            ({"gross_g": 100, "refill_gross_g": 100}, "refill_not_greater"),
                            ({"gross_g": 100, "refill_gross_g": 150, "correction": True}, "correction_no_refill")):
            result = await self.flow.async_step_record_weight({"bottle_id": self.active_id, **data})
            self.assertEqual(result["step_id"], "record_weight")
            self.assertEqual(result["errors"], {"refill_gross_g": error})
        result = await self.flow.async_step_record_weight({"bottle_id": self.active_id})
        self.assertEqual(result["errors"], {"gross_g": "weight_required"})
        self.coordinator.async_inventory_action.assert_not_awaited()
        self.assertEqual(self.inventory.to_dict(), before)

    async def test_weigh_form_weight_now_starts_empty(self):
        # A Required number field is pre-filled with 0 by the HA frontend.
        result = await self.flow.async_step_record_weight()
        key = next(k for k in result["data_schema"].schema if k == "gross_g")
        self.assertIsInstance(key, vol.Optional)
        self.assertIs(key.default, vol.UNDEFINED)

    async def test_correction_tick_uses_correct_weight_with_default_reason(self):
        for reason in (None, "", "   "):
            with self.subTest(reason=reason):
                self.coordinator.async_inventory_action.reset_mock()
                result = await self.flow.async_step_record_weight({
                    "bottle_id": self.active_id, "gross_g": 100, "correction": True,
                    **({"reason": reason} if reason is not None else {})})
                self.coordinator.async_inventory_action.assert_awaited_once_with(
                    "correct_weight", bottle_id=self.active_id, gross_g=100.0, reason="Corrected entry")
                self.assertEqual(result["step_id"], "weigh_result")
                self.assertEqual(list(result["data_schema"].schema), [])

    async def test_correction_keeps_explicit_reason_and_normal_weigh_ignores_it(self):
        await self.flow.async_step_record_weight(
            {"bottle_id": self.active_id, "gross_g": 100, "correction": True, "reason": "Scale typo"})
        self.coordinator.async_inventory_action.assert_awaited_once_with(
            "correct_weight", bottle_id=self.active_id, gross_g=100.0, reason="Scale typo")
        self.coordinator.async_inventory_action.reset_mock()
        await self.flow.async_step_record_weight(
            {"bottle_id": self.active_id, "gross_g": 99, "reason": "Unused"})
        self.coordinator.async_inventory_action.assert_awaited_once_with(
            "record_weight", bottle_id=self.active_id, gross_g=99.0)

    async def test_result_without_current_rate_and_rough_note(self):
        stored = self.inventory.to_dict()
        for key in ("rate_g_per_second", "rate_source", "grams_per_spray", "spray_seconds"):
            stored["scents"][self.scent_id][key] = None
        for bottle in stored["bottles"].values():
            bottle["fills"][-1].update(rate_g_per_second=None, rate_source=None)
        self.inventory.restore(stored)
        self.inventory.apply_usage(10, 100, 0)
        result = await self.flow.async_step_record_weight({"bottle_id": self.active_id, "gross_g": 110})
        suggestion = result["description_placeholders"]["suggestion"]
        self.assertIn("500", suggestion)
        self.assertNotIn("%", suggestion)
        self.assertIn(self.result_text("rough_nominal_baseline"), suggestion)

    async def test_small_loss_is_shown_as_rough(self):
        self.seed_usage()
        result = await self.flow.async_step_record_weight({"bottle_id": self.active_id, "gross_g": 119})
        self.assertIn(self.result_text("rough_small_loss"), result["description_placeholders"]["suggestion"])

    async def test_gross_weight_with_unknown_tare_stays_on_form(self):
        before = self.inventory.to_dict()
        result = await self.flow.async_step_start_new({"scent": "A", "bottle_size": "custom", "gross_g": 80})
        self.assertEqual(result["step_id"], "start_new")
        self.assertIn("empty bottle weight", result["description_placeholders"]["error"])
        self.assertEqual(self.inventory.to_dict(), before)

    async def test_stale_result_acceptance_stays_on_result_without_changing_rate(self):
        self.seed_usage()
        shown = await self.flow.async_step_record_weight({"bottle_id": self.active_id, "gross_g": 100})
        measurement = self.latest_measurement_id(self.fill_id)
        self.inventory.apply_usage(10, 100, 0)
        self.action("record_weight", gross_g=95)
        before = self.inventory.to_dict()
        result = await self.flow.async_step_weigh_result({"use_new_rate": True})
        self.assertEqual(result["step_id"], "weigh_result")
        self.assertEqual(result["errors"], {"base": "operation_failed"})
        self.assertIn("newer weighing", result["description_placeholders"]["error"])
        self.assertEqual(result["description_placeholders"]["suggestion"], shown["description_placeholders"]["suggestion"])
        self.coordinator.async_inventory_action.assert_awaited_with(
            "accept_rate", bottle_id=self.active_id, fill_id=self.fill_id, measurement_id=measurement)
        self.assertEqual(self.inventory.to_dict(), before)

    async def test_no_suggestion_result_has_no_acceptance_field(self):
        result = await self.flow.async_step_record_weight({"gross_g": 120})
        self.assertEqual(result["step_id"], "weigh_result")
        self.assertEqual(result["description_placeholders"]["suggestion"], "")
        self.assertEqual(list(result["data_schema"].schema), [])
        done = await self.flow.async_step_weigh_result({})
        self.assertEqual(done["type"], "menu")
        self.assertEqual(self.coordinator.async_inventory_action.await_count, 1)

    async def test_new_service_fields_have_names_and_descriptions(self):
        strings = json.loads((ROOT / "strings.json").read_text())
        fields = strings["services"]["manage_inventory"]["fields"]
        for key in ("mode", "scent_name", "fill_id", "measurement_id", "refill_gross_g"):
            with self.subTest(key=key):
                self.assertTrue(fields[key]["name"])
                self.assertTrue(fields[key]["description"])


if __name__ == "__main__":
    unittest.main()

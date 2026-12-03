"""Config flow for the AromaTech Ambience.

Discovery matches on the local name, because the Ambience carries no
manufacturer data in its advertisement - only in the scan response, which
ESPHome Bluetooth proxies do not forward. Matching on manufacturer id would
therefore never fire through a proxy, which is how this device reaches Home
Assistant here.
"""
from __future__ import annotations

from typing import Any
import math

import voluptuous as vol
from homeassistant.components import bluetooth
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector
from homeassistant.helpers.translation import async_get_translations

from .const import (
    CONF_APP_LIGHT_COMPATIBILITY,
    CONF_BOOST_INTENSITY,
    CONF_BOOST_MINUTES,
    CONF_SCAN_INTERVAL,
    DEFAULT_BOOST_INTENSITY,
    DEFAULT_BOOST_MINUTES,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    SCAN_INTERVAL_SECONDS,
)

NAME_PREFIX = "Ambience"


def _is_ambience(name: str | None) -> bool:
    return bool(name) and name.startswith(NAME_PREFIX)


class AmbienceConfigFlow(ConfigFlow, domain=DOMAIN):
    """Adopt an Ambience, by discovery or by picking it from a list."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> AmbienceOptionsFlow:
        return AmbienceOptionsFlow()

    def __init__(self) -> None:
        self._discovered: bluetooth.BluetoothServiceInfoBleak | None = None

    async def async_step_bluetooth(
        self, discovery_info: bluetooth.BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        if not _is_ambience(discovery_info.name):
            return self.async_abort(reason="not_supported")
        self._discovered = discovery_info
        self.context["title_placeholders"] = {"name": discovery_info.name}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._discovered is not None
        if user_input is not None:
            return self.async_create_entry(
                title=self._discovered.name or "Ambience",
                data={CONF_ADDRESS: self._discovered.address},
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={
                "name": self._discovered.name or "",
                "address": self._discovered.address,
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="Ambience", data={CONF_ADDRESS: address})

        current = self._async_current_ids()
        devices = {
            info.address: f"{info.name} ({info.address})"
            for info in bluetooth.async_discovered_service_info(self.hass)
            if info.address not in current and _is_ambience(info.name)
        }
        if not devices:
            return self.async_abort(
                reason="no_new_devices_found" if current else "no_devices_found"
            )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(devices)}),
        )


class AmbienceOptionsFlow(OptionsFlow):
    """Manage settings and inventory without reloading for inventory mutations."""

    MENU = ["start_bottle", "record_weight", "manage", "settings"]
    MANAGE_MENU = ["edit_scent", "edit_bottle", "archive_bottle", "delete_scent", "delete_bottle"]
    _weigh_result: dict[str, Any] | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=self.MENU)

    async def async_step_settings(self, user_input=None):
        schema = self._settings_schema()
        errors = {}
        if user_input is not None:
            options = self.config_entry.options
            boost_fields = (
                (CONF_BOOST_MINUTES, DEFAULT_BOOST_MINUTES, 5, 240, 5),
                (CONF_BOOST_INTENSITY, DEFAULT_BOOST_INTENSITY, 1, 5, 1),
            )
            # Check before the selectors can coerce values or reject them generically.
            for key, default, minimum, maximum, step in boost_fields:
                try:
                    value = _quantity(user_input.get(key, options.get(key, default)))
                except vol.Invalid:
                    errors[key] = f"{key}_invalid"
                    continue
                if not minimum <= value <= maximum or value % step:
                    errors[key] = f"{key}_invalid"
            if not errors:
                try:
                    validated = schema(user_input)
                    for key in ("refill_days", "low_oil_g", "depleted_oil_g"):
                        validated[key] = _quantity(validated[key])
                    if validated["low_oil_g"] <= validated["depleted_oil_g"]:
                        errors["low_oil_g"] = "threshold_order"
                    else:
                        validated[CONF_BOOST_MINUTES] = int(validated[CONF_BOOST_MINUTES])
                        validated[CONF_BOOST_INTENSITY] = int(validated[CONF_BOOST_INTENSITY])
                        return self.async_create_entry(data={**options, **validated})
                except vol.Invalid:
                    errors["base"] = "invalid_input"
        return self.async_show_form(step_id="settings", data_schema=schema, errors=errors)

    def _settings_schema(self):
        options = self.config_entry.options
        return vol.Schema({
            vol.Required(CONF_APP_LIGHT_COMPATIBILITY,
                         default=options.get(CONF_APP_LIGHT_COMPATIBILITY, False)): bool,
            vol.Required(CONF_SCAN_INTERVAL, default=options.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL_SECONDS)):
                vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)),
            vol.Required("refill_notifications", default=options.get("refill_notifications", False)): bool,
            vol.Required("refill_days", default=options.get("refill_days", 7)): _number(),
            vol.Required("low_oil_g", default=options.get("low_oil_g", 5)): _number(),
            vol.Required("depleted_oil_g", default=options.get("depleted_oil_g", 0)): _number(),
            vol.Required(CONF_BOOST_MINUTES, default=options.get(CONF_BOOST_MINUTES, DEFAULT_BOOST_MINUTES)):
                selector.NumberSelector(selector.NumberSelectorConfig(
                    min=5, max=240, step=5, mode=selector.NumberSelectorMode.BOX, unit_of_measurement="min",
                )),
            vol.Required(CONF_BOOST_INTENSITY, default=options.get(CONF_BOOST_INTENSITY, DEFAULT_BOOST_INTENSITY)):
                selector.NumberSelector(selector.NumberSelectorConfig(
                    min=1, max=5, step=1, mode=selector.NumberSelectorMode.SLIDER,
                )),
        })

    def _coordinator(self):
        return self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)

    async def async_step_manage(self, user_input=None):
        return self.async_show_menu(step_id="manage", menu_options=self.MANAGE_MENU)

    async def async_step_start_bottle(self, user_input=None):
        coordinator = self._coordinator()
        if coordinator is None or coordinator.inventory is None:
            return self.async_abort(reason="not_loaded")
        inventory = coordinator.inventory
        modes = ["start_refill"] if inventory.active_bottle_id else []
        modes.append("start_new")
        if any(key != inventory.active_bottle_id and not bottle.get("archived", False)
               for key, bottle in inventory.bottles.items()):
            modes.append("start_resume")
        if modes == ["start_new"]:
            return await self.async_step_start_new()
        return self.async_show_menu(step_id="start_bottle", menu_options=modes)

    def _inventory_schema(self, action, inventory):
        fields = {}
        if action in ("edit_scent", "delete_scent"):
            fields[vol.Required("scent_id")] = _choices(inventory.scents)
        if action in ("start_new", "start_refill"):
            scent = vol.Required("scent")
            if action == "start_refill" and inventory.active_bottle_id:
                fill = inventory.bottles[inventory.active_bottle_id]["fills"][-1]
                scent = vol.Required("scent", default=fill["scent_id"])
            fields[scent] = _choices(inventory.scents, custom_value=True)
        if action in ("start_resume", "record_weight", "edit_bottle", "archive_bottle", "delete_bottle"):
            bottles = inventory.bottles
            if action == "start_resume":
                bottles = {key: value for key, value in bottles.items()
                           if key != inventory.active_bottle_id and not value.get("archived", False)}
            bottle = vol.Required("bottle_id")
            if action == "record_weight" and inventory.active_bottle_id:
                bottle = vol.Required("bottle_id", default=inventory.active_bottle_id)
            fields[bottle] = _choices(bottles)
        if action in ("start_new", "edit_scent", "edit_bottle"):
            fields[vol.Optional("name")] = str
        if action == "edit_scent":
            for key in ("brand", "notes"):
                fields[vol.Optional(key)] = str
            for key in ("grams_per_spray", "spray_seconds"):
                fields[vol.Optional(key)] = _number()
        if action in ("start_new", "edit_bottle"):
            fields[vol.Optional("empty_g")] = _number()
        if action == "edit_bottle":
            fields[vol.Optional("notes")] = str
        if action in ("start_new", "start_refill"):
            fields[vol.Optional("bottle_size", default="60")] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=[
                    {"value": "30", "label": "30 — approximate starting amount"},
                    {"value": "60", "label": "60 — approximate starting amount"},
                    {"value": "120", "label": "120 — approximate starting amount"},
                    {"value": "custom", "label": "Custom oil amount or measured gross weight"},
                ], mode=selector.SelectSelectorMode.DROPDOWN))
            fields[vol.Optional("oil_g")] = _number()
            fields[vol.Optional("gross_g")] = _number()
        if action == "record_weight":
            # Optional so the frontend leaves it empty; a Required number shows 0.
            fields[vol.Optional("gross_g")] = _number()
            fields[vol.Optional("refill_gross_g")] = _number()
            fields[vol.Optional("correction", default=False)] = bool
            fields[vol.Optional("reason")] = str
        if action == "archive_bottle":
            fields[vol.Required("archived", default=True)] = bool
        if action in ("delete_scent", "delete_bottle"):
            fields[vol.Required("confirm", default=False)] = bool
        return vol.Schema(fields)

    async def _inventory_step(self, action, user_input):
        coordinator = self._coordinator()
        if coordinator is None or coordinator.inventory is None:
            return self.async_abort(reason="not_loaded")
        schema = self._inventory_schema(action, coordinator.inventory)
        errors = {}
        placeholders = {"error": ""}
        if user_input is not None:
            try:
                fields = schema(user_input)
                size = fields.pop("bottle_size", None)
                if size is not None and "oil_g" not in fields and "gross_g" not in fields:
                    if size == "custom":
                        raise vol.Invalid("Enter a custom oil amount or measured gross weight")
                    fields["oil_g"] = float(size)
                for key in ("oil_g", "gross_g", "refill_gross_g", "empty_g", "grams_per_spray", "spray_seconds"):
                    if key in fields:
                        fields[key] = _quantity(fields[key])
                if action.startswith("delete_") and fields.get("confirm") is not True:
                    errors["confirm"] = "confirmation_required"
                elif action == "record_weight" and "gross_g" not in fields:
                    errors["gross_g"] = "weight_required"
                elif "oil_g" in fields and "gross_g" in fields:
                    errors["gross_g"] = "one_weight"
                elif action == "record_weight" and "refill_gross_g" in fields:
                    if fields.get("correction"):
                        errors["refill_gross_g"] = "correction_no_refill"
                    elif fields["refill_gross_g"] <= fields["gross_g"]:
                        errors["refill_gross_g"] = "refill_not_greater"
                if not errors:
                    if action == "record_weight":
                        return await self._save_weighing(coordinator, fields)
                    if action in ("start_new", "start_refill", "start_resume"):
                        if action == "start_new" and "name" in fields and not fields["name"].strip():
                            fields.pop("name")
                        fields["mode"] = action.removeprefix("start_")
                        if "scent" in fields:
                            scent = fields.pop("scent")
                            fields["scent_id" if scent in coordinator.inventory.scents else "scent_name"] = scent
                        await coordinator.async_inventory_action("start_bottle", **fields)
                    else:
                        await coordinator.async_inventory_action(action, **fields)
                    return await self.async_step_init()
            except vol.Invalid:
                errors["base"] = "invalid_input"
            except (ValueError, HomeAssistantError) as err:
                errors["base"] = "operation_failed"
                placeholders["error"] = str(err)
        return self.async_show_form(step_id=action, data_schema=schema, errors=errors,
                                    description_placeholders=placeholders)

    async def _save_weighing(self, coordinator, fields):
        bottle_id = fields["bottle_id"]
        fill = coordinator.inventory.bottles[bottle_id]["fills"][-1]
        fill_id, before, unbounded = fill["id"], fill["remaining_g"], fill["unbounded_unknown"]
        correction = fields.pop("correction", False)
        reason = fields.pop("reason", "")
        if correction:
            fields["reason"] = reason.strip() or "Corrected entry"
        await coordinator.async_inventory_action("correct_weight" if correction else "record_weight", **fields)
        # The manager publishes a new ledger after saving; read it again here.
        inventory = coordinator.inventory
        fills = inventory.bottles[bottle_id]["fills"]
        weighed = next(item for item in fills if item["id"] == fill_id)
        suggestion = inventory.rate_suggestion(bottle_id, fill_id, unbounded_gap=unbounded)
        translations = await async_get_translations(self.hass, self.hass.config.language, "options", {DOMAIN})
        prefix = f"component.{DOMAIN}.options.create_entry."
        suggestion_text = ""
        if suggestion is not None:
            values = {"suggested": f"{suggestion['suggested_rate_g_per_second'] * 5000:g}"}
            key = "suggestion_without_current"
            if suggestion["current_rate_g_per_second"] is not None:
                key = "suggestion"
                values.update(current=f"{suggestion['current_rate_g_per_second'] * 5000:g}",
                              change=f"{suggestion['change_percent']:+.0f}%")
            parts = [translations[prefix + key].format(**values)]
            parts.extend(translations[prefix + "rough_" + flag] for flag in suggestion["rough"])
            suggestion_text = "\n".join(parts)
        refill = (translations[prefix + "refill"].format(amount=f"{fills[-1]['initial_g']:.1f}")
                  if "refill_gross_g" in fields else "")
        self._weigh_result = {
            "bottle_id": bottle_id, "fill_id": fill_id,
            "measurement_id": suggestion["measurement_id"] if suggestion is not None else None,
            "placeholders": {"before_g": f"{before:.1f}", "after_g": f"{weighed['remaining_g']:.1f}",
                             "refill": refill, "suggestion": suggestion_text, "error": ""},
        }
        return await self.async_step_weigh_result()

    async def async_step_weigh_result(self, user_input=None):
        result = self._weigh_result
        if result is None:
            return await self.async_step_init()
        coordinator = self._coordinator()
        if coordinator is None or coordinator.inventory is None:
            return self.async_abort(reason="not_loaded")
        schema = vol.Schema({vol.Optional("use_new_rate", default=False): bool}
                            if result["measurement_id"] is not None else {})
        errors = {}
        placeholders = dict(result["placeholders"])
        if user_input is not None:
            try:
                fields = schema(user_input)
                if fields.get("use_new_rate"):
                    await coordinator.async_inventory_action(
                        "accept_rate", bottle_id=result["bottle_id"], fill_id=result["fill_id"],
                        measurement_id=result["measurement_id"])
                self._weigh_result = None
                return await self.async_step_init()
            except vol.Invalid:
                errors["base"] = "invalid_input"
            except (ValueError, HomeAssistantError) as err:
                errors["base"] = "operation_failed"
                placeholders["error"] = str(err)
        return self.async_show_form(step_id="weigh_result", data_schema=schema, errors=errors,
                                    description_placeholders=placeholders)

    async def async_step_start_new(self, user_input=None):
        return await self._inventory_step("start_new", user_input)

    async def async_step_start_refill(self, user_input=None):
        return await self._inventory_step("start_refill", user_input)

    async def async_step_start_resume(self, user_input=None):
        return await self._inventory_step("start_resume", user_input)

    async def async_step_edit_scent(self, user_input=None):
        return await self._inventory_step("edit_scent", user_input)

    async def async_step_delete_scent(self, user_input=None):
        return await self._inventory_step("delete_scent", user_input)

    async def async_step_edit_bottle(self, user_input=None):
        return await self._inventory_step("edit_bottle", user_input)

    async def async_step_record_weight(self, user_input=None):
        return await self._inventory_step("record_weight", user_input)

    async def async_step_archive_bottle(self, user_input=None):
        return await self._inventory_step("archive_bottle", user_input)

    async def async_step_delete_bottle(self, user_input=None):
        return await self._inventory_step("delete_bottle", user_input)


def _quantity(value):
    if isinstance(value, bool):
        raise vol.Invalid("Enter a finite nonnegative quantity")
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError) as err:
        raise vol.Invalid("Enter a finite nonnegative quantity") from err
    if not math.isfinite(number) or not 0 <= number <= 10000:
        raise vol.Invalid("Enter a finite quantity from 0 to 10000")
    return number


def _choices(records, *, custom_value=False):
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=[{"value": identifier, "label": f"{record['name']} ({identifier[-8:]})"}
                 for identifier, record in records.items()],
        mode=selector.SelectSelectorMode.DROPDOWN, custom_value=custom_value,
    ))


def _number():
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=0, max=10000, step="any", mode=selector.NumberSelectorMode.BOX,
    ))

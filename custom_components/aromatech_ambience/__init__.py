"""AromaTech Ambience — local BLE control.

The existing community integration for AromaTech diffusers
(`ttrushin/ha-aromatech-scent-diffuser`) does not work with this model: it
writes to characteristic `fff6`, which the Ambience does not implement. This is
a separate integration for the `EE01` protocol family rather than a fork,
because the two protocols share no service, characteristic or framing.
"""
from __future__ import annotations

import asyncio
import logging

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .boost import BoostController
from .const import CONF_SCAN_INTERVAL, DOMAIN, SCAN_INTERVAL_SECONDS
from .coordinator import AmbienceCoordinator
from .inventory_store import InventoryStore
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.BUTTON,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    # HA has already loaded and cached its configured timezone during startup.
    zone = dt_util.get_time_zone(hass.config.time_zone)
    if zone is None:
        raise ConfigEntryError("The configured Home Assistant timezone is invalid")
    coordinator = AmbienceCoordinator(
        hass,
        entry.data[CONF_ADDRESS],
        entry.options.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL_SECONDS),
        time_zone=zone,
        options=dict(entry.options),
    )
    await coordinator.async_initialize_storage(entry.entry_id)
    await coordinator.async_initialize_schedule_mode(entry.entry_id)
    boost = coordinator.boost = BoostController(
        hass, coordinator, InventoryStore(hass, entry.entry_id, suffix="boost"),
        entry.entry_id, time_zone=zone,
    )
    try:
        await boost.initialize()
        # Deliberately NOT async_config_entry_first_refresh. That raises
        # ConfigEntryNotReady when the first connect fails, which takes the whole
        # integration down - and this device is documented as advertising
        # intermittently, so a miss at boot is expected rather than exceptional.
        # On a cold start the ESPHome proxies are coming up at the same moment, so
        # the first attempt is the one most likely to miss.
        #
        # async_refresh does not raise on a failed connection. Setup succeeds,
        # and CoordinatorEntity reports the entities unavailable until the first
        # successful poll fills them in. Recovery costs one scan interval.
        await coordinator.async_refresh()

        hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        coordinator.async_start_timers()
        boost.start_listening()
        entry.async_on_unload(entry.add_update_listener(_async_reload))
    except (Exception, asyncio.CancelledError):
        try:
            await _async_close_coordinator(coordinator)
        except Exception:
            _LOGGER.exception("Failed to close AromaTech Ambience after setup failed")
        finally:
            entries = hass.data.get(DOMAIN, {})
            if entries.get(entry.entry_id) is coordinator:
                entries.pop(entry.entry_id)
        raise
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply settings live unless the scan interval changes."""
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if coordinator is None:
        return
    previous = coordinator.options
    defaults = {CONF_SCAN_INTERVAL: SCAN_INTERVAL_SECONDS}
    if any(previous.get(key, default) != entry.options.get(key, default)
           for key, default in defaults.items()):
        await hass.config_entries.async_reload(entry.entry_id)
    else:
        await coordinator.async_apply_inventory_options(dict(entry.options))


async def _async_close_coordinator(coordinator: AmbienceCoordinator) -> None:
    async def close() -> None:
        try:
            await coordinator.boost.async_close()
        finally:
            await coordinator.async_close()

    close_task = asyncio.create_task(close())
    try:
        await asyncio.shield(close_task)
    except asyncio.CancelledError as cancellation:
        # Wait for pending Boost work even if the caller cancels teardown again.
        while not close_task.done():
            try:
                await asyncio.wait({close_task})
            except asyncio.CancelledError:
                continue
        if not close_task.cancelled():
            raise cancellation from close_task.exception()
        raise


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await _async_close_coordinator(coordinator)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    from homeassistant.helpers.storage import Store

    await Store(hass, 1, f"aromatech_ambience.{entry.entry_id}").async_remove()
    await InventoryStore(hass, entry.entry_id).async_remove()
    await InventoryStore(hass, entry.entry_id, suffix="schedule_mode").async_remove()
    await InventoryStore(hass, entry.entry_id, suffix="boost").async_remove()
    persistent_notification.async_dismiss(hass, f"aromatech_ambience_refill_{entry.entry_id}")
    persistent_notification.async_dismiss(hass, f"aromatech_ambience_boost_{entry.entry_id}")

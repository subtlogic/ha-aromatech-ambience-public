"""Refill alert acknowledgement and cleanup of the superseded one-shot button."""
from homeassistant.components.button import ButtonEntity

from .const import DOMAIN
from .entity import AmbienceEntity


async def async_setup_entry(hass, entry, async_add_entities):
    from homeassistant.helpers import entity_registry as er

    coordinator = hass.data[DOMAIN][entry.entry_id]
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("button", DOMAIN, f"{coordinator.address}_set_always_on")
    old = registry.async_get(entity_id) if entity_id else None
    if old is not None and old.config_entry_id == entry.entry_id:
        registry.async_remove(entity_id)
    async_add_entities([AmbienceAcknowledgeRefillButton(coordinator)])


class AmbienceAcknowledgeRefillButton(AmbienceEntity, ButtonEntity):
    """Acknowledge the inventory alert independently of Bluetooth availability."""

    _attr_translation_key = "acknowledge_refill"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "acknowledge_refill")

    @property
    def available(self) -> bool:
        return True

    async def async_press(self) -> None:
        await self.coordinator.async_acknowledge_refill()

"""KingSmith treadmill switch entities (start/stop belt)."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import KingSmithDataUpdateCoordinator


SWITCH_TYPES: tuple[SwitchEntityDescription, ...] = (
    SwitchEntityDescription(
        key="belt",
        name="Belt",
        icon="mdi:treadmill",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up KingSmith switch entities from a config entry."""
    coordinator: KingSmithDataUpdateCoordinator = hass.data["kingsmith"][entry.entry_id]["coordinator"]
    async_add_entities(
        KingSmithBeltSwitch(coordinator, description)
        for description in SWITCH_TYPES
    )


class KingSmithBeltSwitch(CoordinatorEntity, SwitchEntity):
    """Switch entity to start/stop the treadmill belt."""

    entity_description: SwitchEntityDescription

    def __init__(
        self,
        coordinator: KingSmithDataUpdateCoordinator,
        description: SwitchEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.address}_{description.key}"

    @property
    def is_on(self) -> bool:
        """Return True if the belt is running."""
        status = self.coordinator.data
        return status.is_walking if status else False

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start the treadmill belt."""
        ctrl = self.coordinator.controller
        if ctrl:
            await ctrl.request_control()
            await ctrl.start()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the treadmill belt."""
        ctrl = self.coordinator.controller
        if ctrl:
            await ctrl.stop()
            await asyncio.sleep(0.5)
            await self.coordinator.async_request_refresh()

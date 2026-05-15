"""KingSmith treadmill number entities (speed control)."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.components.number import NumberEntity, NumberEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfSpeed
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import KingSmithDataUpdateCoordinator


NUMBER_TYPES: tuple[NumberEntityDescription, ...] = (
    NumberEntityDescription(
        key="speed",
        name="Speed",
        native_min_value=0.0,
        native_max_value=12.0,
        native_step=0.1,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        icon="mdi:speedometer",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up KingSmith number entities from a config entry."""
    coordinator: KingSmithDataUpdateCoordinator = hass.data["kingsmith"][entry.entry_id]["coordinator"]
    async_add_entities(
        KingSmithSpeedNumber(coordinator, description)
        for description in NUMBER_TYPES
    )


class KingSmithSpeedNumber(CoordinatorEntity, NumberEntity):
    """Number entity to control treadmill speed."""

    entity_description: NumberEntityDescription

    def __init__(
        self,
        coordinator: KingSmithDataUpdateCoordinator,
        description: NumberEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.address}_{description.key}"

    @property
    def native_value(self) -> float:
        """Return the current speed."""
        status = self.coordinator.data
        return round(status.speed_kmh, 1) if status else 0.0

    async def async_set_native_value(self, value: float) -> None:
        """Set the treadmill speed."""
        ctrl = self.coordinator.controller
        if ctrl:
            await ctrl.request_control()
            await ctrl.set_speed(float(value))
            await asyncio.sleep(0.5)
            await self.coordinator.async_request_refresh()

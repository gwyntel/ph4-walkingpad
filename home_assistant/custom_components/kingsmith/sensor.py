"""KingSmith treadmill sensor entities."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfSpeed, UnitOfLength, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import KingSmithDataUpdateCoordinator


@dataclass
class KingSmithSensorEntityDescription(SensorEntityDescription):
    """Extended sensor description for KingSmith treadmills."""


SENSOR_TYPES: tuple[KingSmithSensorEntityDescription, ...] = (
    KingSmithSensorEntityDescription(
        key="speed",
        name="Speed",
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        icon="mdi:speedometer",
    ),
    KingSmithSensorEntityDescription(
        key="distance",
        name="Distance",
        native_unit_of_measurement=UnitOfLength.METERS,
        icon="mdi:map-marker-distance",
    ),
    KingSmithSensorEntityDescription(
        key="inclination",
        name="Inclination",
        native_unit_of_measurement="%",
        icon="mdi:angle-acute",
    ),
    KingSmithSensorEntityDescription(
        key="elapsed_time",
        name="Elapsed Time",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        icon="mdi:timer-outline",
    ),
    KingSmithSensorEntityDescription(
        key="is_walking",
        name="Walking",
        icon="mdi:walk",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up KingSmith sensor entities from a config entry."""
    coordinator: KingSmithDataUpdateCoordinator = hass.data["kingsmith"][entry.entry_id]["coordinator"]
    async_add_entities(
        KingSmithSensorEntity(coordinator, description)
        for description in SENSOR_TYPES
    )


class KingSmithSensorEntity(CoordinatorEntity, SensorEntity):
    """Sensor entity for KingSmith treadmill data."""

    entity_description: KingSmithSensorEntityDescription

    def __init__(
        self,
        coordinator: KingSmithDataUpdateCoordinator,
        description: KingSmithSensorEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.address}_{description.key}"

    @property
    def native_value(self) -> Optional[float | int | bool]:
        """Return the sensor value."""
        status = self.coordinator.data
        if not status:
            return None

        key = self.entity_description.key
        if key == "speed":
            return status.speed_kmh
        elif key == "distance":
            return status.total_distance_m
        elif key == "inclination":
            return status.inclination_pct
        elif key == "elapsed_time":
            return status.elapsed_time_s
        elif key == "is_walking":
            return status.is_walking
        return None

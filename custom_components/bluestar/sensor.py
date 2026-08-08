"""Sensor platform for Blue Star air conditioners."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
    EntityCategory,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import BlueStarDeviceCoordinator, BlueStarHub
from .entity import BlueStarEntity
from .protocol import parse_int


@dataclass(frozen=True, kw_only=True)
class BlueStarSensorDescription(SensorEntityDescription):
    """Describes a Blue Star sensor and how to read it from device state."""

    value: Callable[[dict[str, Any]], float | int | None]


SENSORS: tuple[BlueStarSensorDescription, ...] = (
    BlueStarSensorDescription(
        key="rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=lambda state: parse_int(state.get("rssi"), 0),
    ),
    BlueStarSensorDescription(
        key="pm25",
        device_class=SensorDeviceClass.PM25,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value=lambda state: parse_int(state.get("pm2.5"), 0),
    ),
    BlueStarSensorDescription(
        key="compressor_runtime",
        translation_key="compressor_runtime",
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda state: parse_int(state.get("c_runhour"), 0),
    ),
    BlueStarSensorDescription(
        key="indoor_runtime",
        translation_key="indoor_runtime",
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda state: parse_int(state.get("i_runhour"), 0),
    ),
    BlueStarSensorDescription(
        key="bluscore",
        translation_key="bluscore",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=lambda state: parse_int(state.get("bluscore"), 0),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the sensors for each air conditioner."""
    hub: BlueStarHub = entry.runtime_data
    async_add_entities(
        BlueStarSensor(coordinator, description)
        for coordinator in hub.coordinators.values()
        for description in SENSORS
    )


class BlueStarSensor(BlueStarEntity, SensorEntity):
    """A single readable value from an air conditioner."""

    entity_description: BlueStarSensorDescription

    def __init__(
        self, coordinator: BlueStarDeviceCoordinator, description: BlueStarSensorDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{self.device.thing_id}-{description.key}"

    @property
    def native_value(self) -> float | int | None:
        return self.entity_description.value(self.device.state)

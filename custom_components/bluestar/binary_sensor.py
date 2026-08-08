"""Binary sensor platform for Blue Star air conditioners."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import BlueStarDeviceCoordinator, BlueStarHub
from .entity import BlueStarEntity
from .protocol import parse_int


@dataclass(frozen=True, kw_only=True)
class BlueStarBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a Blue Star binary sensor and how to read it from device state."""

    is_on: Callable[[dict[str, Any]], bool]


BINARY_SENSORS: tuple[BlueStarBinarySensorDescription, ...] = (
    BlueStarBinarySensorDescription(
        key="filter_alarm",
        translation_key="filter_alarm",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on=lambda state: parse_int(state.get("flt_alarm_i"), 0) != 0,
    ),
    BlueStarBinarySensorDescription(
        key="error",
        translation_key="error",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on=lambda state: parse_int(state.get("err"), 0) != 0,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the binary sensors for each air conditioner."""
    hub: BlueStarHub = entry.runtime_data
    async_add_entities(
        BlueStarBinarySensor(coordinator, description)
        for coordinator in hub.coordinators.values()
        for description in BINARY_SENSORS
    )


class BlueStarBinarySensor(BlueStarEntity, BinarySensorEntity):
    """A single problem indicator from an air conditioner."""

    entity_description: BlueStarBinarySensorDescription

    def __init__(
        self,
        coordinator: BlueStarDeviceCoordinator,
        description: BlueStarBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{self.device.thing_id}-{description.key}"

    @property
    def is_on(self) -> bool:
        return self.entity_description.is_on(self.device.state)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key != "error":
            return None
        return {"error_code": parse_int(self.device.state.get("err"), 0)}

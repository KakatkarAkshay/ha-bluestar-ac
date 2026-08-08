"""Switch platform for Blue Star air conditioners."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import BlueStarDeviceCoordinator, BlueStarHub
from .entity import BlueStarEntity
from .protocol import parse_int


@dataclass(frozen=True, kw_only=True)
class BlueStarSwitchDescription(SwitchEntityDescription):
    """Describes a Blue Star switch and the state field behind it."""

    field: str


SWITCHES: tuple[BlueStarSwitchDescription, ...] = (
    BlueStarSwitchDescription(
        key="display",
        translation_key="display",
        field="display",
        entity_category=EntityCategory.CONFIG,
    ),
    BlueStarSwitchDescription(
        key="mute",
        translation_key="mute",
        field="m_buz",
        entity_category=EntityCategory.CONFIG,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the switches for each air conditioner."""
    hub: BlueStarHub = entry.runtime_data
    async_add_entities(
        BlueStarSwitch(coordinator, description)
        for coordinator in hub.coordinators.values()
        for description in SWITCHES
    )


class BlueStarSwitch(BlueStarEntity, SwitchEntity):
    """A toggleable feature on an air conditioner."""

    entity_description: BlueStarSwitchDescription
    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(
        self, coordinator: BlueStarDeviceCoordinator, description: BlueStarSwitchDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{self.device.thing_id}-{description.key}"

    @property
    def is_on(self) -> bool:
        return parse_int(self.device.state.get(self.entity_description.field), 0) == 1

    async def _async_set(self, enabled: bool) -> None:
        await self.coordinator.async_send(
            {self.entity_description.field: 1 if enabled else 0}
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)

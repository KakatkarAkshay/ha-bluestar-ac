"""Shared entity base for Blue Star air conditioners."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import BlueStarDeviceCoordinator


class BlueStarEntity(CoordinatorEntity[BlueStarDeviceCoordinator]):
    """Base entity bound to a single air conditioner."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BlueStarDeviceCoordinator) -> None:
        super().__init__(coordinator)
        self.device = coordinator.device
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self.device.thing_id)},
            name=self.device.name,
            manufacturer=MANUFACTURER,
            model=MODEL,
            serial_number=self.device.thing_id,
            sw_version=self.device.firmware,
        )

    @property
    def available(self) -> bool:
        return self.device.ip is not None

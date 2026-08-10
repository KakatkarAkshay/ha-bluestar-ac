"""Climate platform for Blue Star air conditioners."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ATTR_TEMPERATURE,
    FAN_AUTO,
    FAN_HIGH,
    FAN_LOW,
    FAN_MEDIUM,
    SWING_OFF,
    SWING_ON,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.components.climate.const import (
    SWING_HORIZONTAL_OFF,
    SWING_HORIZONTAL_ON,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    AUTO_FAN_SPEED,
    FAN_QUIET,
    FAN_TURBO,
    MAX_TEMP,
    MIN_TEMP,
    MODE_AUTO,
    MODE_COOL,
    MODE_DRY,
    MODE_FAN,
    MODE_HEAT,
    SWING_OFF_VALUE,
    SWING_ON_VALUE,
    TEMP_STEP,
)
from .coordinator import BlueStarDeviceCoordinator, BlueStarHub
from .entity import BlueStarEntity
from .protocol import (
    build_mode_payload,
    is_swinging,
    parse_int,
    to_celsius,
    to_device_temperature,
    to_target_celsius,
)

HVAC_MODE_TO_DEVICE: dict[HVACMode, int] = {
    HVACMode.FAN_ONLY: MODE_FAN,
    HVACMode.HEAT: MODE_HEAT,
    HVACMode.COOL: MODE_COOL,
    HVACMode.DRY: MODE_DRY,
    HVACMode.AUTO: MODE_AUTO,
}
DEVICE_TO_HVAC_MODE = {value: key for key, value in HVAC_MODE_TO_DEVICE.items()}

HVAC_ACTIONS: dict[int, HVACAction] = {
    MODE_FAN: HVACAction.FAN,
    MODE_HEAT: HVACAction.HEATING,
    MODE_COOL: HVACAction.COOLING,
    MODE_DRY: HVACAction.DRYING,
    MODE_AUTO: HVACAction.IDLE,
}

FAN_MODE_TO_SPEED: dict[str, int] = {
    FAN_AUTO: AUTO_FAN_SPEED,
    FAN_QUIET: 2,
    FAN_LOW: 3,
    FAN_MEDIUM: 4,
    FAN_HIGH: 5,
    FAN_TURBO: 6,
}
SPEED_TO_FAN_MODE = {value: key for key, value in FAN_MODE_TO_SPEED.items()}

VERTICAL_SWING_TO_VALUE: dict[str, int] = {
    SWING_OFF: SWING_OFF_VALUE,
    SWING_ON: SWING_ON_VALUE,
    "fixed_upper": 1,
    "fixed_upper_middle": 2,
    "fixed_middle": 3,
    "fixed_lower_middle": 4,
    "fixed_lower": 5,
}
VALUE_TO_VERTICAL_SWING = {value: mode for mode, value in VERTICAL_SWING_TO_VALUE.items()}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up one climate entity per selected air conditioner."""
    hub: BlueStarHub = entry.runtime_data
    async_add_entities(
        BlueStarClimate(coordinator) for coordinator in hub.coordinators.values()
    )


class BlueStarClimate(BlueStarEntity, ClimateEntity):
    """A Blue Star air conditioner exposed as a climate entity."""

    _attr_name = None
    _attr_translation_key = "air_conditioner"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = TEMP_STEP
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_hvac_modes = [
        HVACMode.OFF,
        HVACMode.COOL,
        HVACMode.HEAT,
        HVACMode.AUTO,
        HVACMode.DRY,
        HVACMode.FAN_ONLY,
    ]
    _attr_fan_modes = list(FAN_MODE_TO_SPEED)
    _attr_swing_modes = list(VERTICAL_SWING_TO_VALUE)
    _attr_swing_horizontal_modes = [SWING_HORIZONTAL_OFF, SWING_HORIZONTAL_ON]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.SWING_MODE
        | ClimateEntityFeature.SWING_HORIZONTAL_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: BlueStarDeviceCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.device.thing_id}-climate"

    @property
    def _state(self) -> dict[str, Any]:
        return self.device.state

    @property
    def _temperature_unit_flag(self) -> int:
        return parse_int(self._state.get("displayunit"), 0)

    @property
    def _device_mode(self) -> int:
        return parse_int(self._state.get("mode"), MODE_COOL)

    @property
    def current_temperature(self) -> float:
        return to_celsius(self._state.get("ctemp"), self._temperature_unit_flag)

    @property
    def target_temperature(self) -> float:
        return to_target_celsius(self._state.get("stemp"), self._temperature_unit_flag)

    @property
    def hvac_mode(self) -> HVACMode:
        if parse_int(self._state.get("pow"), 0) != 1:
            return HVACMode.OFF
        return DEVICE_TO_HVAC_MODE.get(self._device_mode, HVACMode.COOL)

    @property
    def hvac_action(self) -> HVACAction:
        if parse_int(self._state.get("pow"), 0) != 1:
            return HVACAction.OFF
        return HVAC_ACTIONS.get(self._device_mode, HVACAction.IDLE)

    @property
    def supported_features(self) -> ClimateEntityFeature:
        features = self._attr_supported_features
        if self.hvac_mode in (HVACMode.COOL, HVACMode.FAN_ONLY):
            features |= ClimateEntityFeature.FAN_MODE
        return features

    @property
    def fan_mode(self) -> str:
        return SPEED_TO_FAN_MODE.get(parse_int(self._state.get("fspd"), AUTO_FAN_SPEED), FAN_AUTO)

    @property
    def swing_mode(self) -> str:
        value = parse_int(self._state.get("vswing"), SWING_OFF_VALUE)
        return VALUE_TO_VERTICAL_SWING.get(value, SWING_OFF)

    @property
    def swing_horizontal_mode(self) -> str:
        return SWING_HORIZONTAL_ON if is_swinging(self._state, "hswing") else SWING_HORIZONTAL_OFF

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"thing_id": self.device.thing_id, "ip_address": self.device.ip}

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode is HVACMode.OFF:
            await self.coordinator.async_send({"pow": 0})
            return

        await self.coordinator.async_send(
            build_mode_payload(HVAC_MODE_TO_DEVICE[hvac_mode], self._state)
        )

    async def async_turn_on(self) -> None:
        await self.coordinator.async_send({"pow": 1})

    async def async_turn_off(self) -> None:
        await self.coordinator.async_send({"pow": 0})

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return

        await self.coordinator.async_send(
            {
                "stemp": to_device_temperature(float(temperature), self._temperature_unit_flag),
                "pow": 1,
            }
        )

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        await self.coordinator.async_send({"fspd": FAN_MODE_TO_SPEED[fan_mode], "pow": 1})

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        await self.coordinator.async_send(
            {"vswing": VERTICAL_SWING_TO_VALUE[swing_mode], "pow": 1}
        )

    async def async_set_swing_horizontal_mode(self, swing_horizontal_mode: str) -> None:
        value = SWING_ON_VALUE if swing_horizontal_mode == SWING_HORIZONTAL_ON else SWING_OFF_VALUE
        await self.coordinator.async_send({"hswing": value, "pow": 1})

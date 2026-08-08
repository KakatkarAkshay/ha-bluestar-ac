"""Config flow for the Blue Star AC integration."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import BlueStarAuthError, BlueStarCloud, BlueStarError, BlueStarThing
from .const import (
    CONF_AUTH_ID,
    CONF_DEVICES,
    CONF_PASSWORD,
    CONF_SELECTED_THING_IDS,
    DOMAIN,
    SEND_MODE_APP,
)

CREDENTIALS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_AUTH_ID): TextSelector(),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


async def _async_discover(
    hass: Any, auth_id: str, password: str
) -> list[BlueStarThing]:
    cloud = BlueStarCloud(async_get_clientsession(hass), auth_id, password)
    session_id = await cloud.async_login()
    return await cloud.async_get_things(session_id)


class BlueStarConfigFlow(ConfigFlow, domain=DOMAIN):
    """Sign in to Blue Star once, then control the selected ACs locally."""

    VERSION = 1

    def __init__(self) -> None:
        self._auth_id: str = ""
        self._password: str = ""
        self._things: list[BlueStarThing] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: Any) -> BlueStarOptionsFlow:
        return BlueStarOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            self._auth_id = user_input[CONF_AUTH_ID].strip()
            self._password = user_input[CONF_PASSWORD]

            await self.async_set_unique_id(self._auth_id.lower())
            self._abort_if_unique_id_configured()

            try:
                self._things = await _async_discover(self.hass, self._auth_id, self._password)
            except BlueStarAuthError:
                errors["base"] = "invalid_auth"
            except BlueStarError:
                errors["base"] = "cannot_connect"
            else:
                if not self._things:
                    errors["base"] = "no_devices"
                else:
                    return await self.async_step_devices()

        return self.async_show_form(
            step_id="user", data_schema=CREDENTIALS_SCHEMA, errors=errors
        )

    async def async_step_devices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            selected = set(user_input[CONF_SELECTED_THING_IDS])
            devices = [
                {
                    "thing_id": thing.thing_id,
                    "uat": thing.uat,
                    "name": thing.name,
                    "ip": None,
                    "send_mode": SEND_MODE_APP,
                }
                for thing in self._things
                if thing.thing_id in selected
            ]

            return self.async_create_entry(
                title=self._auth_id,
                data={
                    CONF_AUTH_ID: self._auth_id,
                    CONF_PASSWORD: self._password,
                    CONF_DEVICES: devices,
                },
            )

        options = [
            SelectOptionDict(value=thing.thing_id, label=thing.name) for thing in self._things
        ]
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SELECTED_THING_IDS,
                    default=[thing.thing_id for thing in self._things],
                ): SelectSelector(
                    SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)
                )
            }
        )

        return self.async_show_form(step_id="devices", data_schema=schema)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        self._auth_id = entry_data[CONF_AUTH_ID]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            try:
                await _async_discover(self.hass, self._auth_id, password)
            except BlueStarAuthError:
                errors["base"] = "invalid_auth"
            except BlueStarError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry, data={**entry.data, CONF_PASSWORD: password}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
            description_placeholders={"auth_id": self._auth_id},
        )


class BlueStarOptionsFlow(OptionsFlow):
    """Let the user pin a fixed IP address for each air conditioner."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        devices: list[dict[str, Any]] = list(self.config_entry.data.get(CONF_DEVICES) or [])
        labels = _unique_labels(devices)

        if user_input is not None:
            updated = [
                {**device, "ip": (user_input.get(labels[device["thing_id"]]) or "").strip() or None}
                for device in devices
            ]
            self.hass.config_entries.async_update_entry(
                self.config_entry, data={**self.config_entry.data, CONF_DEVICES: updated}
            )
            self.hass.async_create_task(
                self.hass.config_entries.async_reload(self.config_entry.entry_id)
            )
            return self.async_create_entry(data={})

        schema = vol.Schema(
            {
                vol.Optional(
                    labels[device["thing_id"]],
                    description={"suggested_value": device.get("ip") or ""},
                ): TextSelector()
                for device in devices
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)


def _unique_labels(devices: list[dict[str, Any]]) -> dict[str, str]:
    """Map each thing id to a human readable, collision-free form field label."""
    names = [device["name"] for device in devices]
    return {
        device["thing_id"]: (
            device["name"]
            if names.count(device["name"]) == 1
            else f"{device['name']} ({device['thing_id']})"
        )
        for device in devices
    }

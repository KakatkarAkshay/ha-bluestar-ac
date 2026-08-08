"""Diagnostics support for the Blue Star AC integration."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import BlueStarConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: BlueStarConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry, with credentials redacted."""
    hub = entry.runtime_data

    return {
        "devices": [
            {
                "thing_id": device.thing_id,
                "name": device.name,
                "ip": device.ip,
                "send_mode": device.send_mode,
                "last_seen_at": device.last_seen_at,
                "state": device.state,
            }
            for device in hub.devices
        ]
    }

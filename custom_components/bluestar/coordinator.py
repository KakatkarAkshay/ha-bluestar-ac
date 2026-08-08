"""Local runtime for Blue Star air conditioners."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    AUTO_FAN_SPEED,
    CONF_DEVICES,
    DOMAIN,
    MODE_COOL,
    SEND_MODE_APP,
    SWING_OFF_VALUE,
)
from .protocol import (
    apply_optimistic_delta,
    build_desired_envelope,
    local_key,
    mac_from_thing_id,
    parse_int,
)
from .udp import UdpRegistry

_LOGGER = logging.getLogger(__name__)

_ARP_TABLE = Path("/proc/net/arp")


def _initial_state() -> dict[str, Any]:
    return {
        "pow": 0,
        "mode": MODE_COOL,
        "stemp": "24.0",
        "ctemp": "24.0",
        "fspd": AUTO_FAN_SPEED,
        "hswing": SWING_OFF_VALUE,
        "vswing": SWING_OFF_VALUE,
        "display": 1,
        "displayunit": 0,
        "turbo": 0,
        "ai": 0,
        "esave": 0,
        "eco": 0,
        "health": 0,
        "m_buz": 0,
        "ifeel": 0,
        "climate": 0,
        "s_clean": 0,
        "df_clean": 0,
    }


@dataclass(slots=True)
class BlueStarDevice:
    """Configuration and last known state of a single air conditioner."""

    thing_id: str
    uat: str
    name: str
    ip: str | None = None
    send_mode: str = SEND_MODE_APP
    state: dict[str, Any] = field(default_factory=_initial_state)
    last_seen_at: float | None = None
    firmware: str | None = None

    @property
    def key(self) -> bytes:
        return local_key(self.uat)

    @classmethod
    def from_entry(cls, stored: dict[str, Any]) -> BlueStarDevice:
        return cls(
            thing_id=stored["thing_id"],
            uat=stored["uat"],
            name=stored["name"],
            ip=stored.get("ip") or None,
            send_mode=stored.get("send_mode", SEND_MODE_APP),
        )

    def as_entry_data(self) -> dict[str, Any]:
        return {
            "thing_id": self.thing_id,
            "uat": self.uat,
            "name": self.name,
            "ip": self.ip,
            "send_mode": self.send_mode,
        }


def _lookup_arp_table(mac_address: str) -> str | None:
    try:
        content = _ARP_TABLE.read_text(encoding="utf-8")
    except OSError:
        return None

    for line in content.splitlines()[1:]:
        fields = line.split()
        if len(fields) >= 4 and fields[3].lower() == mac_address:
            return fields[0]
    return None


class BlueStarDeviceCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Push-only coordinator fed by local UDP state broadcasts."""

    def __init__(self, hass: HomeAssistant, hub: BlueStarHub, device: BlueStarDevice) -> None:
        super().__init__(hass, _LOGGER, name=f"{DOMAIN} {device.name}", update_interval=None)
        self.hub = hub
        self.device = device
        self.data = dict(device.state)

    @callback
    def publish_state(self) -> None:
        self.async_set_updated_data(dict(self.device.state))

    async def async_send(self, delta: dict[str, Any]) -> None:
        await self.hub.async_send(self.device, delta)
        self.publish_state()


class BlueStarHub:
    """Owns the shared UDP socket and routes packets to each air conditioner."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.coordinators: dict[str, BlueStarDeviceCoordinator] = {}
        self._udp = UdpRegistry()

    @property
    def devices(self) -> list[BlueStarDevice]:
        return [coordinator.device for coordinator in self.coordinators.values()]

    async def async_setup(self) -> None:
        for stored in self.entry.data.get(CONF_DEVICES) or []:
            device = BlueStarDevice.from_entry(stored)
            self.coordinators[device.thing_id] = BlueStarDeviceCoordinator(self.hass, self, device)

        if not self.coordinators:
            raise ConfigEntryNotReady("No Blue Star air conditioners are configured")

        for device in self.devices:
            if not device.ip:
                device.ip = await self._async_resolve_ip(device)
            await self._udp.async_register(device.thing_id, device.key, self._handle_local_state)

    async def async_shutdown(self) -> None:
        self._udp.close()
        self.coordinators.clear()

    async def _async_resolve_ip(self, device: BlueStarDevice) -> str | None:
        mac_address = mac_from_thing_id(device.thing_id)
        if not mac_address:
            return None

        ip_address = await self.hass.async_add_executor_job(_lookup_arp_table, mac_address)
        if ip_address:
            _LOGGER.debug("%s: resolved IP %s from the ARP table", device.name, ip_address)
        return ip_address

    @callback
    def _handle_local_state(self, thing_id: str, packet: dict[str, Any], source_ip: str) -> None:
        coordinator = self.coordinators.get(thing_id)
        if coordinator is None:
            return

        device = coordinator.device
        incoming_ts = parse_int(packet.get("ts"), 0)
        current_ts = parse_int(device.state.get("ts"), 0)
        if incoming_ts and incoming_ts < current_ts:
            return

        if not device.ip:
            device.ip = source_ip
            self._persist_ip(device)
            _LOGGER.debug("%s: learned device IP %s from a UDP broadcast", device.name, source_ip)

        device.state.update(packet)
        device.last_seen_at = time.monotonic()
        self._update_firmware(device)
        coordinator.publish_state()

    @callback
    def _update_firmware(self, device: BlueStarDevice) -> None:
        firmware = device.state.get("fv")
        if not firmware or device.firmware == firmware:
            return

        device.firmware = str(firmware)
        registry = dr.async_get(self.hass)
        entry = registry.async_get_device(identifiers={(DOMAIN, device.thing_id)})
        if entry:
            registry.async_update_device(entry.id, sw_version=device.firmware)

    @callback
    def _persist_ip(self, device: BlueStarDevice) -> None:
        if not device.ip:
            return

        stored = self.entry.data.get(CONF_DEVICES) or []
        updated = [
            device.as_entry_data() if entry["thing_id"] == device.thing_id else entry
            for entry in stored
        ]
        if updated != stored:
            self.hass.config_entries.async_update_entry(
                self.entry, data={**self.entry.data, CONF_DEVICES: updated}
            )

    async def async_send(self, device: BlueStarDevice, delta: dict[str, Any]) -> None:
        """Send a desired-state delta over local UDP and apply it optimistically."""
        if not device.ip:
            device.ip = await self._async_resolve_ip(device)
            if device.ip:
                self._persist_ip(device)

        if not device.ip:
            raise HomeAssistantError(
                f"{device.name}: device IP is unknown. Set it in the integration options, "
                "or wait for the AC to broadcast on the network."
            )

        payload = json.dumps(build_desired_envelope(device.uat, delta))
        try:
            await self._udp.async_send(device.ip, device.key, device.send_mode, payload)
        except (OSError, RuntimeError) as err:
            raise HomeAssistantError(f"{device.name}: failed to send command: {err}") from err

        device.state = apply_optimistic_delta(device.state, delta)

"""Local UDP transport for Blue Star air conditioners."""

from __future__ import annotations

import asyncio
import json
import logging
import socket
from collections.abc import Callable
from typing import Any

from .const import SEND_MODE_STANDARD, UDP_PORT
from .protocol import (
    decrypt_local_packet,
    encrypt_app_mode,
    encrypt_standard_mode,
    extract_json_text,
)

_LOGGER = logging.getLogger(__name__)

SEND_REPEATS = 5
SEND_REPEAT_DELAY = 0.1

StateCallback = Callable[[str, dict[str, Any], str], None]


class _UdpProtocol(asyncio.DatagramProtocol):
    def __init__(self, registry: UdpRegistry) -> None:
        self._registry = registry

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self._registry.handle_packet(data, addr[0])

    def error_received(self, exc: Exception) -> None:
        _LOGGER.debug("UDP socket error: %s", exc)


class UdpRegistry:
    """Owns the shared UDP socket and routes packets to registered devices."""

    def __init__(self) -> None:
        self._transport: asyncio.DatagramTransport | None = None
        self._devices: dict[str, tuple[bytes, StateCallback]] = {}
        self._lock = asyncio.Lock()

    async def async_register(self, thing_id: str, key: bytes, callback: StateCallback) -> None:
        self._devices[thing_id] = (key, callback)
        await self._async_ensure_socket()

    def unregister(self, thing_id: str) -> None:
        self._devices.pop(thing_id, None)

    def close(self) -> None:
        if self._transport is not None:
            self._transport.close()
            self._transport = None
        self._devices.clear()

    @property
    def listening(self) -> bool:
        return self._transport is not None

    async def _async_ensure_socket(self) -> None:
        async with self._lock:
            if self._transport is not None:
                return

            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.setblocking(False)

            try:
                sock.bind(("0.0.0.0", UDP_PORT))
            except OSError as err:
                sock.close()
                _LOGGER.warning(
                    "Could not bind UDP port %s; falling back to cloud state only: %s",
                    UDP_PORT,
                    err,
                )
                return

            loop = asyncio.get_running_loop()
            transport, _ = await loop.create_datagram_endpoint(lambda: _UdpProtocol(self), sock=sock)
            self._transport = transport
            _LOGGER.debug("Listening for Blue Star AC UDP on port %s", UDP_PORT)

    def handle_packet(self, data: bytes, source_ip: str) -> None:
        text = data.decode("ascii", errors="ignore").strip()
        if not text.startswith("(") or not text.endswith(")") or "|" not in text:
            return

        thing_id, _, encoded = text[1:-1].partition("|")
        device = self._devices.get(thing_id)
        if device is None:
            return

        key, callback = device
        try:
            packet = json.loads(extract_json_text(decrypt_local_packet(encoded, key)))
        except Exception as err:  # noqa: BLE001 - malformed packets are expected on a shared port
            _LOGGER.debug("Failed to decode local UDP packet for %s: %s", thing_id, err)
            return

        if isinstance(packet, dict):
            callback(thing_id, packet, source_ip)

    async def async_send(self, ip_address: str, key: bytes, send_mode: str, payload: str) -> None:
        await self._async_ensure_socket()
        if self._transport is None:
            raise RuntimeError("UDP socket is unavailable")

        encoded = (
            encrypt_standard_mode(payload, key)
            if send_mode == SEND_MODE_STANDARD
            else encrypt_app_mode(payload, key)
        )
        packet = encoded.encode("ascii")

        for attempt in range(SEND_REPEATS):
            if self._transport is None:
                return
            self._transport.sendto(packet, (ip_address, UDP_PORT))
            if attempt < SEND_REPEATS - 1:
                await asyncio.sleep(SEND_REPEAT_DELAY)

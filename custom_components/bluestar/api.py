"""Blue Star cloud client, used only to sign in and list the account's air conditioners."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

import aiohttp

from .const import CLOUD_LOGIN_URL, CLOUD_REQUEST_TIMEOUT, CLOUD_THINGS_URL
from .protocol import auth_type


class BlueStarError(Exception):
    """Base error for the Blue Star cloud API."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class BlueStarAuthError(BlueStarError):
    """Raised when the cloud rejects the supplied credentials."""


@dataclass(slots=True)
class BlueStarThing:
    """A single air conditioner as described by the cloud."""

    thing_id: str
    uat: str
    name: str


def _headers(session_id: str = "") -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-APP-VER": "vbluestar-hacs-0.1.0",
        "X-OS-NAME": "Home Assistant",
        "X-OS-VER": "1.0",
        "User-Agent": "bluestar-hacs",
    }
    if session_id:
        headers["X-APP-SESSION"] = session_id
    return headers


class BlueStarCloud:
    """Thin async wrapper around the two cloud endpoints the setup flow needs."""

    def __init__(self, session: aiohttp.ClientSession, auth_id: str, password: str) -> None:
        self._session = session
        self._auth_id = auth_id.strip()
        self._password = password

    async def _request(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        try:
            async with self._session.request(
                method,
                url,
                timeout=aiohttp.ClientTimeout(total=CLOUD_REQUEST_TIMEOUT),
                **kwargs,
            ) as response:
                text = await response.text()
                try:
                    payload = await response.json(content_type=None) if text else {}
                except ValueError as err:
                    raise BlueStarError("Blue Star returned a non-JSON response") from err

                if response.status >= 400:
                    detail = payload.get("code") or payload.get("message")
                    suffix = f": {detail}" if detail else ""
                    raise BlueStarError(
                        f"Blue Star request failed with {response.status}{suffix}",
                        response.status,
                    )

                return payload if isinstance(payload, dict) else {}
        except asyncio.TimeoutError as err:
            raise BlueStarError("Blue Star request timed out") from err
        except aiohttp.ClientError as err:
            raise BlueStarError(f"Blue Star request failed: {err}") from err

    async def async_login(self) -> str:
        try:
            login_auth_type = auth_type(self._auth_id)
        except ValueError as err:
            raise BlueStarAuthError(str(err)) from err

        try:
            payload = await self._request(
                "POST",
                CLOUD_LOGIN_URL,
                headers=_headers(),
                json={
                    "auth_id": self._auth_id,
                    "auth_type": login_auth_type,
                    "password": self._password,
                },
            )
        except BlueStarError as err:
            if err.status in (400, 401, 403):
                raise BlueStarAuthError(str(err), err.status) from err
            raise

        session_id = str(payload.get("session") or "")
        if not session_id:
            raise BlueStarAuthError("Login response did not include a session")

        return session_id

    async def async_get_things(self, session_id: str) -> list[BlueStarThing]:
        payload = await self._request("GET", CLOUD_THINGS_URL, headers=_headers(session_id))
        raw_things = payload.get("things")
        if not isinstance(raw_things, list):
            return []

        things: list[BlueStarThing] = []
        for raw in raw_things:
            if not isinstance(raw, dict):
                continue
            thing_id = str(raw.get("thing_id") or "")
            user_config = raw.get("user_config")
            user_config = user_config if isinstance(user_config, dict) else {}
            uat = str(user_config.get("uat") or "")
            if not thing_id or not uat:
                continue
            things.append(
                BlueStarThing(
                    thing_id=thing_id,
                    uat=uat,
                    name=str(user_config.get("name") or thing_id).strip() or thing_id,
                )
            )

        return things

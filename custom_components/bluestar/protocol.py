"""Blue Star wire protocol: crypto, payload shaping and value conversion."""

from __future__ import annotations

import base64
import os
import re
import time
from typing import Any

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

from .const import (
    AUTO_FAN_SPEED,
    MAX_TEMP,
    MIN_TEMP,
    MODE_COOL,
    MODE_DRY,
    MODE_HEAT,
    SOURCE_VALUE,
    SWING_OFF_VALUE,
    SWING_ON_VALUE,
)

_EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_PHONE_PATTERN = re.compile(r"^\d{10}$")


def parse_int(value: Any, fallback: int = 0) -> int:
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return fallback


def parse_float(value: Any, fallback: float = 0.0) -> float:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return fallback


def round_to_half(value: float) -> float:
    return round(value * 2) / 2


def clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def celsius_to_fahrenheit(value: float) -> float:
    return value * 9 / 5 + 32


def fahrenheit_to_celsius(value: float) -> float:
    return (value - 32) * 5 / 9


def to_celsius(device_value: Any, temperature_unit: int) -> float:
    """Convert a reported device temperature to Celsius.

    Blue Star packets occasionally report Celsius values while the unit flag
    still says Fahrenheit, so only convert readings that look Fahrenheit.
    """
    numeric = parse_float(device_value, 24.0)
    if temperature_unit == 1 and numeric >= 32:
        return round_to_half(fahrenheit_to_celsius(numeric))
    return round_to_half(numeric)


def to_target_celsius(device_value: Any, temperature_unit: int) -> float:
    return clamp(to_celsius(device_value, temperature_unit), MIN_TEMP, MAX_TEMP)


def to_device_temperature(celsius: float, temperature_unit: int) -> str:
    if temperature_unit == 1:
        return f"{round(celsius_to_fahrenheit(celsius))}.0"
    return f"{round_to_half(celsius):.1f}"


def is_swinging(state: dict[str, Any], axis: str) -> bool:
    """Return whether one louvre axis is sweeping rather than held in place.

    Blue Star reports 0 while an axis sweeps, 1 to 5 for a fixed louvre angle and
    6 for stopped, so only 0 counts as swinging.
    """
    return parse_int(state.get(axis), SWING_OFF_VALUE) == SWING_ON_VALUE


def local_key(uat: str) -> bytes:
    return uat[:16].encode("ascii")


def auth_type(auth_id: str) -> int:
    trimmed = auth_id.strip()
    if _PHONE_PATTERN.match(trimmed):
        return 1
    if _EMAIL_PATTERN.match(trimmed):
        return 0
    raise ValueError("auth_id must be a 10-digit phone number or a valid email address")


def decrypt_local_packet(encoded: str, key: bytes) -> str:
    raw = base64.b64decode(encoded)
    if len(raw) <= 16:
        raise ValueError("UDP payload too short")

    decryptor = Cipher(algorithms.AES(key), modes.CBC(raw[:16])).decryptor()
    plaintext = decryptor.update(raw[16:]) + decryptor.finalize()
    return plaintext.decode("ascii", errors="ignore").rstrip("\0").strip()


def _encrypt_cbc(plaintext: bytes, key: bytes, iv: bytes) -> bytes:
    padder = PKCS7(algorithms.AES.block_size).padder()
    padded = padder.update(plaintext) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return encryptor.update(padded) + encryptor.finalize()


def encrypt_app_mode(text: str, key: bytes) -> str:
    iv = os.urandom(16)
    return base64.b64encode(_encrypt_cbc(iv + text.encode("ascii"), key, iv)).decode("ascii")


def encrypt_standard_mode(text: str, key: bytes) -> str:
    iv = os.urandom(16)
    return base64.b64encode(iv + _encrypt_cbc(text.encode("ascii"), key, iv)).decode("ascii")


def extract_json_text(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("No JSON object found in packet")
    return text[start : end + 1]


def _mode_default_temperature(mode: int, state: dict[str, Any]) -> str:
    if state.get("stemp"):
        return str(state["stemp"])
    if mode == MODE_HEAT:
        return "25.0"
    if mode == MODE_DRY:
        return "24.0"
    return "24.0"


def _mode_default_fan_speed(state: dict[str, Any]) -> int:
    return parse_int(state.get("fspd"), 3)


def build_mode_payload(
    mode: int,
    state: dict[str, Any],
    stemp: str | None = None,
    fspd: int | None = None,
) -> dict[str, Any]:
    return {
        "mode": {
            "value": mode,
            "stemp": stemp if stemp is not None else _mode_default_temperature(mode, state),
            "fspd": fspd if fspd is not None else _mode_default_fan_speed(state),
        },
        "pow": 1,
    }


def apply_optimistic_delta(state: dict[str, Any], delta: dict[str, Any]) -> dict[str, Any]:
    next_state = dict(state)

    for key, value in delta.items():
        if key == "mode" and isinstance(value, dict):
            next_state["mode"] = parse_int(value.get("value"), next_state.get("mode", MODE_COOL))
            next_state["stemp"] = str(value.get("stemp", next_state.get("stemp")))
            next_state["fspd"] = parse_int(value.get("fspd"), next_state.get("fspd", AUTO_FAN_SPEED))
            continue

        if key in ("ai", "eco") and isinstance(value, dict):
            next_state[key] = parse_int(value.get("value"), next_state.get(key, 0))
            if "mode" in value:
                next_state["mode"] = parse_int(value["mode"], next_state.get("mode", MODE_COOL))
            if "stemp" in value:
                next_state["stemp"] = str(value["stemp"])
            if "fspd" in value:
                next_state["fspd"] = parse_int(value["fspd"], next_state.get("fspd", AUTO_FAN_SPEED))
            continue

        next_state[key] = value

    return next_state


def build_desired_envelope(uat: str, delta: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": 1,
        "uat": uat,
        "state": {"desired": {**delta, "src": SOURCE_VALUE, "ts": int(time.time() * 1000)}},
    }


def mac_from_thing_id(thing_id: str) -> str | None:
    compact = re.sub(r"[^0-9a-f]", "", thing_id.lower())
    if len(compact) != 12:
        return None
    return ":".join(compact[index : index + 2] for index in range(0, 12, 2))

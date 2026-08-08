"""Constants for the Blue Star AC integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "bluestar"
MANUFACTURER: Final = "Blue Star"
MODEL: Final = "Smart AC"

CONF_AUTH_ID: Final = "auth_id"
CONF_PASSWORD: Final = "password"
CONF_DEVICES: Final = "devices"
CONF_SELECTED_THING_IDS: Final = "selected_thing_ids"

SEND_MODE_APP: Final = "app"
SEND_MODE_STANDARD: Final = "standard"

UDP_PORT: Final = 44542
SOURCE_VALUE: Final = "anlan"

CLOUD_BASE_URL: Final = "https://n3on22cp53.execute-api.ap-south-1.amazonaws.com/prod"
CLOUD_LOGIN_URL: Final = f"{CLOUD_BASE_URL}/auth/login"
CLOUD_THINGS_URL: Final = f"{CLOUD_BASE_URL}/things"
CLOUD_REQUEST_TIMEOUT: Final = 15

MODE_FAN: Final = 0
MODE_HEAT: Final = 1
MODE_COOL: Final = 2
MODE_DRY: Final = 3
MODE_AUTO: Final = 4

AUTO_FAN_SPEED: Final = 7
SWING_ON_VALUE: Final = 0
SWING_OFF_VALUE: Final = 6

MIN_TEMP: Final = 16
MAX_TEMP: Final = 30
TEMP_STEP: Final = 0.5

FAN_QUIET: Final = "quiet"
FAN_TURBO: Final = "turbo"

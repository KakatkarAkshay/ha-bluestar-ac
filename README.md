# Blue Star AC for Home Assistant

Control Blue Star smart air conditioners from Home Assistant over your local network.

Your Blue Star account is used once during setup to find the air conditioners on it.
Everything after that happens locally — no cloud connection while it runs.

## Installation

### HACS

1. Add `https://github.com/abyssal-labs/ha-bluestar-ac` as a custom repository of type
   **Integration**.
2. Install **Blue Star AC** and restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration** and search for *Blue Star AC*.

### Manual

Copy `custom_components/bluestar` into your `config/custom_components` directory and
restart.

## Setup

Enter the email address or 10-digit phone number and password you use in the Blue Star app,
then pick the air conditioners to add. Each one becomes a `climate` entity.

Home Assistant needs to be on the same network as your air conditioners.

## What you get

| Feature | Options |
| --- | --- |
| Power | on, off |
| Mode | cool, heat, auto, dry, fan only |
| Temperature | 16–30 °C, in half degrees |
| Fan speed | auto, quiet, low, medium, high, turbo |
| Vertical swing | sweep, stop, or one of five fixed angles |
| Horizontal swing | sweep or stop |
| Display | on, off |
| Mute | on, off |

Alongside the climate entity you get a filter warning, an error indicator, and compressor
and indoor unit runtime. Wi-Fi signal, PM2.5 and BluScore are there too, disabled by
default.

The current room temperature is reported too, and changes made on the remote or in the
Blue Star app show up within a few seconds.

Toggles such as display, turbo, Eco, AI Pro+, I Feel, cleaning cycles, timers and locks are
not exposed.

## Addresses

Each air conditioner is found automatically. If one cannot be reached, set its IP address
under the integration's **Configure** option.

Automatic discovery does not work under Docker Desktop on macOS or Windows, so addresses
have to be set manually there. Home Assistant OS and Linux are unaffected.

## Credits

Protocol work from
[homebridge-bluestar-ac](https://github.com/abyssal-labs/homebridge-bluestar-ac).

## Licence

MIT

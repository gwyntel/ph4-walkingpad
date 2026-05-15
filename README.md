# ph4-walkingpad — KingSmith Treadmill BLE Controller

**Fork of [ph4r05/ph4-walkingpad](https://github.com/ph4r05/ph4-walkingpad)** with FTMS protocol support for newer KingSmith treadmills (MC11, X21, etc.).

## What's New

### FTMS Protocol Support (`ph4_walkingpad/ftms.py`)

The original library only supported the legacy **WiLink** custom BLE protocol used by older WalkingPad models (A1, R1 Pro). Newer KingSmith treadmills like the **MC11** use the standard Bluetooth SIG **FTMS (Fitness Machine Service)** protocol.

This fork adds full FTMS support:

- **WilinkProtocol** — FTMS Control Point command builder
  - `request_control()`, `start_or_resume()`, `stop()`, `pause()`
  - `set_speed(kmh)`, `set_inclination(pct)`, `set_resistance(level)`
- **SupplementProtocol** — KingSmith proprietary extensions over separate BLE characteristic
  - Child lock, auto-stop timeout, max speed limit, unit setting
- **FtmsController** — Full BLE connection lifecycle + command dispatch
- **FtmsScanner** — Auto-detects FTMS vs WiLink devices during BLE scan
- **TreadmillStatus** — Parses FTMS Treadmill Data notifications (speed, distance, inclination)

### Unified CLI (`ksfit-ctl`)

```bash
# Scan for treadmills (auto-detects protocol)
ksfit-ctl scan

# Connect by address (auto-detects FTMS vs WiLink)
ksfit-ctl -a XX:XX:XX:XX:XX:XX

# Direct commands
ksfit-ctl -a XX:XX:XX:XX:XX:XX start
ksfit-ctl -a XX:XX:XX:XX:XX:XX speed 5.0
ksfit-ctl -a XX:XX:XX:XX:XX:XX stop
ksfit-ctl -a XX:XX:XX:XX:XX:XX child-lock on
ksfit-ctl -a XX:XX:XX:XX:XX:XX auto-stop 5
ksfit-ctl -a XX:XX:XX:XX:XX:XX max-speed 12.0

# Force protocol
ksfit-ctl --protocol ftms -a XX:XX:XX:XX:XX:XX speed 8.0
ksfit-ctl --protocol wilink -a XX:XX:XX:XX:XX:XX speed 3
```

### Home Assistant Integration

Copy `home_assistant/custom_components/kingsmith/` to your HA `custom_components/` directory or install via HACS.

**Entities:**
| Type | Entity | Description |
|------|--------|-------------|
| Sensor | Speed | Current belt speed (km/h) |
| Sensor | Distance | Total distance (m) |
| Sensor | Inclination | Current inclination (%) |
| Sensor | Elapsed Time | Session duration (s) |
| Sensor | Walking | Belt running state |
| Switch | Belt | Start/stop the belt |
| Number | Speed | Set target speed (0–12 km/h, 0.1 step) |

## BLE Protocol Details

See [`docs/ble-protocol-spec.md`](docs/ble-protocol-spec.md) for the complete protocol specification extracted from the KS Fit Android app.

### FTMS UUIDs (MC11 / X21 / newer)

| UUID | Role |
|------|------|
| `00001826-...-00805f9b34fb` | FTMS Service |
| `00002ad9-...-00805f9b34fb` | Control Point (write) |
| `00002ad2-...-00805f9b34fb` | Control Response (notify) |
| `00002acc-...-00805f9b34fb` | Treadmill Data (notify) |
| `0000fdf0-...-00805f9b34fb` | Supplement Service |
| `0000fff1-...-00805f9b34fb` | Supplement Write |
| `0000fff2-...-00805f9b34fb` | Supplement Notify |

### FTMS Command Reference

| Command | Bytes | Notes |
|---------|-------|-------|
| Request Control | `00` | Must be sent first |
| Start/Resume | `07` | |
| Stop | `08 01` | |
| Pause | `08 02` | |
| Set Speed | `02 LO HI` | UINT16 LE, 0.01 km/h units |
| Set Inclination | `03 LO HI` | INT16 LE, 0.1% units |
| Set Resistance | `04 VAL` | |
| Reset | `01` | |

### Supplement Command Format (KingSmith-specific)

```
[E4, 02, byte_count, ...property_type_value_triples..., checksum]
```

Each property entry: `[type, value_lo, value_hi]` (3 bytes)

## Backwards Compatibility

**Zero breaking changes.** The original `ph4-walkingpad-ctl` command and all legacy WiLink code (`pad.py`, `main.py`, etc.) are completely untouched. The new FTMS module is entirely additive.

## Installation

```bash
pip install -e .
# or
pip install ph4-walkingpad
```

### Python API (FTMS)

```python
import asyncio
from ph4_walkingpad.ftms import FtmsController

async def main():
    async with FtmsController(address="XX:XX:XX:XX:XX:XX") as ctrl:
        await ctrl.request_control()
        await ctrl.start()
        await asyncio.sleep(5)
        await ctrl.set_speed(5.0)  # 5 km/h
        await asyncio.sleep(30)
        await ctrl.stop()

asyncio.run(main())
```

### Python API (Legacy WiLink — unchanged)

```python
from ph4_walkingpad.pad import Controller

# Same API as upstream ph4-walkingpad
```

## Supported Devices

| Model | Protocol | Status |
|-------|----------|--------|
| WalkingPad A1 | WiLink (legacy) | ✅ Supported (upstream) |
| WalkingPad R1 Pro | WiLink (legacy) | ✅ Supported (upstream) |
| WalkingPad MC11 | FTMS | ✅ Supported (this fork) |
| WalkingPad X21 | FTMS | ✅ Expected compatible |
| WalkingPad C2 | FTMS/WiLink | ⚠️ Needs testing |
| WalkingPad R2 | FTMS | ⚠️ Needs testing |

## Credits

- Original library: [ph4r05/ph4-walkingpad](https://github.com/ph4r05/ph4-walkingpad) by Dusan Klinec
- Protocol extraction: Reverse engineered from KS Fit Android app via [jadx-mcp-server](https://github.com/zinja-coder/jadx-mcp-server) + blutter
- FTMS spec: Bluetooth SIG Fitness Machine Service

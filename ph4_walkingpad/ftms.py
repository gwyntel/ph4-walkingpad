#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KingSmith FTMS (Fitness Machine Service) BLE protocol controller.

Supports newer KingSmith treadmills (MC11, X21, etc.) that use the standard
Bluetooth SIG FTMS protocol instead of the legacy WiLink custom protocol.

Protocol extracted from KS Fit Android app reverse engineering.
"""

import asyncio
import logging
import struct
import time
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Callable, Optional

from bleak import BleakClient

logger = logging.getLogger(__name__)


# =============================================================================
# UUIDs — FTMS + KingSmith supplement service
# =============================================================================

FTMS_SERVICE_UUID = "00001826-0000-1000-8000-00805f9b34fb"
FTMS_CONTROL_POINT_UUID = "00002ad9-0000-1000-8000-00805f9b34fb"  # indicate + write (uses indication for responses)
FTMS_CONTROL_RESPONSE_UUID = "00002ad2-0000-1000-8000-00805f9b34fb"  # notify (may not exist on all devices)
FITNESS_MACHINE_FEATURE_UUID = "00002acc-0000-1000-8000-00805f9b34fb"  # read (capability flags, NOT data!)
TREADMILL_DATA_UUID = "00002acd-0000-1000-8000-00805f9b34fb"  # notify (actual treadmill data stream)
TRAINING_STATUS_UUID = "00002ad3-0000-1000-8000-00805f9b34fb"  # notify + read
FITNESS_MACHINE_STATUS_UUID = "00002ada-0000-1000-8000-00805f9b34fb"  # notify + read (NOT 2ad4!)
SUPPORTED_SPEED_RANGE_UUID = "00002ad4-0000-1000-8000-00805f9b34fb"  # read (speed range, NOT status!)
SUPPORTED_INCLINATION_RANGE_UUID = "00002ad5-0000-1000-8000-00805f9b34fb"  # read
FIRMWARE_VERSION_UUID = "00002a28-0000-1000-8000-00805f9b34fb"  # read
MANUFACTURER_NAME_UUID = "00002a29-0000-1000-8000-00805f9b34fb"  # read

# KingSmith supplement service — proprietary extensions for child lock,
# auto-stop, max speed limit, etc. Not part of the FTMS spec.
# NOTE: On MC11, 0xfff1 is NOTIFY and 0xfff2 is WRITE (reversed from spec assumption!)
SUPPLEMENT_SERVICE_UUID = "0000fff0-0000-1000-8000-00805f9b34fb"
SUPPLEMENT_NOTIFY_UUID = "0000fff1-0000-1000-8000-00805f9b34fb"  # notify
SUPPLEMENT_WRITE_UUID = "0000fff2-0000-1000-8000-00805f9b34fb"  # write-without-response

# Alternative custom supplement UUIDs found on some MC11 units
SUPPLEMENT_NOTIFY_UUID_ALT = "24e2521c-f63b-48ed-85be-c5330b00fdf7"  # notify
SUPPLEMENT_WRITE_UUID_ALT = "24e2521c-f63b-48ed-85be-c5330d00fdf7"  # write + write-without-response

# Vendor-specific service (0xffc0) found on MC11
VENDOR_SERVICE_UUID = "0000ffc0-0000-1000-8000-00805f9b34fb"
VENDOR_NOTIFY_UUID = "0000ffc1-0000-1000-8000-00805f9b34fb"  # notify
VENDOR_WRITE_UUID = "0000ffc2-0000-1000-8000-00805f9b34fb"  # write-without-response

# Standard services used during scanning
GENERIC_ACCESS_UUID = "00001800-0000-1000-8000-00805f9b34fb"
DEVICE_INFO_UUID = "0000180a-0000-1000-8000-00805f9b34fb"


# =============================================================================
# FTMS Opcodes (Bluetooth SIG)
# =============================================================================

class FTMSOpcode:
    """FTMS Control Point opcodes per Bluetooth SIG spec."""
    REQUEST_CONTROL = 0x00
    RESET = 0x01
    SET_SPEED = 0x02
    SET_INCLINATION = 0x03
    SET_RESISTANCE = 0x04
    SET_POWER = 0x05
    SET_HEART_RATE = 0x06
    START_OR_RESUME = 0x07
    STOP_OR_PAUSE = 0x08
    SET_TARGETED_SPEED = 0x0A
    SET_TARGETED_INCLINATION = 0x0B
    SET_TARGETED_RESISTANCE = 0x0C
    SET_TARGETED_POWER = 0x0D
    SET_TARGETED_HEART_RATE = 0x0E
    SET_TARGETED_TIME = 0x0F
    SET_TARGETED_DISTANCE = 0x10
    SET_TARGETED_ENERGY = 0x11
    SET_TARGETED_STEPS = 0x12
    SET_TARGETED_STRIDES = 0x13
    SET_TARGETED_DISTANCE_AND_TIME = 0x14
    SET_TARGETED_ENERGY_AND_TIME = 0x15
    SET_TARGETED_STEPS_AND_TIME = 0x16
    SET_TARGETED_STRIDES_AND_TIME = 0x17
    RESPONSE_CODE = 0x80


class FTMSResponseCode:
    SUCCESS = 0x01
    NOT_SUPPORTED = 0x02
    INVALID_PARAMETER = 0x03
    OPERATION_FAILED = 0x04
    CONTROL_NOT_PERMITTED = 0x05


class FTMSPauseParameter:
    STOP = 0x01
    PAUSE = 0x02


# =============================================================================
# KingSmith supplement protocol
# =============================================================================

class FTMSPropertyType(IntEnum):
    """Property types for KingSmith supplement protocol."""
    UNKNOWN = 0
    UNIT = 1
    AUTO_STOP = 2
    REAL_TIME_PACE = 3
    MOTOR_VERSION = 4
    ERR_CODE = 5
    CHILD_LOCK = 6
    MAX_LIMIT_SPEED = 7
    OTHER_SWITCH = 8
    READ_ONLY = 9
    MODE_STATUS = 10
    MAX_SPEED = 11
    ZONE_TIME = 12
    LIGHT_COLOR = 13


# Property byte offsets in supplement data frames
PROPERTY_OFFSETS = {
    FTMSPropertyType.UNKNOWN: 0,
    FTMSPropertyType.UNIT: 2,
    FTMSPropertyType.AUTO_STOP: 4,
    FTMSPropertyType.REAL_TIME_PACE: 6,
    FTMSPropertyType.MOTOR_VERSION: 8,
    FTMSPropertyType.ERR_CODE: 10,
    FTMSPropertyType.CHILD_LOCK: 12,
    FTMSPropertyType.MAX_LIMIT_SPEED: 14,
    FTMSPropertyType.OTHER_SWITCH: 16,
    FTMSPropertyType.READ_ONLY: 18,
    FTMSPropertyType.MODE_STATUS: 20,
    FTMSPropertyType.MAX_SPEED: 22,
    FTMSPropertyType.ZONE_TIME: 24,
    FTMSPropertyType.LIGHT_COLOR: 26,
}


# =============================================================================
# Protocol builders — WilinkProtocol (FTMS command construction)
# =============================================================================

class WilinkProtocol:
    """
    Build FTMS Control Point command byte arrays.

    Extracted from KS Fit app reverse engineering (WilinkProtocol class
    in ks_blue/src/wilink/wilink_protocol.dart).

    All commands are written to the FTMS Control Point characteristic
    (UUID 00002ad9). The treadmill responds on the Control Response
    characteristic (UUID 00002ad2).
    """

    @staticmethod
    def request_control() -> bytes:
        """Request control of the fitness machine (must be sent first)."""
        return bytes([FTMSOpcode.REQUEST_CONTROL])

    @staticmethod
    def start_or_resume() -> bytes:
        """Start or resume the treadmill belt."""
        return bytes([FTMSOpcode.START_OR_RESUME])

    @staticmethod
    def stop() -> bytes:
        """Stop the treadmill belt."""
        return bytes([FTMSOpcode.STOP_OR_PAUSE, FTMSPauseParameter.STOP])

    @staticmethod
    def pause() -> bytes:
        """Pause the treadmill belt."""
        return bytes([FTMSOpcode.STOP_OR_PAUSE, FTMSPauseParameter.PAUSE])

    @staticmethod
    def set_speed(speed_kmh: float) -> bytes:
        """
        Set treadmill speed.

        Args:
            speed_kmh: Speed in km/h (e.g. 5.0 for 5 km/h).

        Returns:
            FTMS Set Speed command bytes.
            Speed is encoded as UINT16 little-endian in 0.01 km/h units
            per the Bluetooth SIG FTMS spec.
        """
        raw = int(speed_kmh * 100)  # Convert to 0.01 km/h units
        return bytes([FTMSOpcode.SET_SPEED, raw & 0xFF, (raw >> 8) & 0xFF])

    @staticmethod
    def set_inclination(inclination_pct: float) -> bytes:
        """
        Set treadmill inclination.

        Args:
            inclination_pct: Inclination in percent (e.g. 5.0 for 5%).

        Returns:
            FTMS Set Inclination command bytes.
            Inclination is encoded as UINT16 little-endian in 0.1% units.
        """
        raw = int(inclination_pct * 10)  # Convert to 0.1% units
        return bytes([FTMSOpcode.SET_INCLINATION, raw & 0xFF, (raw >> 8) & 0xFF])

    @staticmethod
    def set_resistance(level: int) -> bytes:
        """
        Set resistance level.

        Args:
            level: Resistance level (0-255).

        Returns:
            FTMS Set Resistance command bytes.
        """
        return bytes([FTMSOpcode.SET_RESISTANCE, level & 0xFF])

    @staticmethod
    def set_target_speed(speed_kmh: float) -> bytes:
        """Set target speed (for auto/program mode)."""
        raw = int(speed_kmh * 100)
        return bytes([FTMSOpcode.SET_TARGETED_SPEED, raw & 0xFF, (raw >> 8) & 0xFF])

    @staticmethod
    def reset() -> bytes:
        """Reset the fitness machine."""
        return bytes([FTMSOpcode.RESET])


# =============================================================================
# Supplement protocol builder
# =============================================================================

class SupplementProtocol:
    """
    KingSmith proprietary supplement protocol.

    Sends device-specific commands (child lock, auto-stop, max speed, etc.)
    over the supplement BLE characteristic (0000fff1 or custom UUID).

    Command format:
        [0xE4, 0x02, byte_count, ...property_entries..., checksum]

    Each property entry is 3 bytes: [property_type, value_lo, value_hi]

    Extracted from ks_blue/src/wilink/ftms_supplement.dart
    """

    SUPPLEMENT_CMD_MARKER = 0xE4
    SUPPLEMENT_SUBCMD_PROPERTY = 0x02

    @staticmethod
    def set_property_list(
        property_types: list[int],
        property_values: list[int],
    ) -> bytes:
        """
        Build a supplement property list command.

        Args:
            property_types: List of FTMSPropertyType values.
            property_values: List of integer values (same length as property_types).

        Returns:
            Command bytes ready to write to supplement characteristic.
        """
        if len(property_types) != len(property_values):
            logger.warning(
                "Property type/value length mismatch: %d vs %d",
                len(property_types),
                len(property_values),
            )
            return bytes()

        entries = []
        for ptype, pval in zip(property_types, property_values):
            entries.extend([ptype, pval & 0xFF, (pval >> 8) & 0xFF])

        byte_count = len(entries) & 0xFF
        cmd = [SupplementProtocol.SUPPLEMENT_CMD_MARKER,
               SupplementProtocol.SUPPLEMENT_SUBCMD_PROPERTY,
               byte_count] + entries

        # Checksum: sum of all bytes (before checksum) & 0xFF
        checksum = sum(cmd) & 0xFF
        cmd.append(checksum)
        return bytes(cmd)

    @staticmethod
    def wrap_supplement_cmd(data: list[int]) -> bytes:
        """Append checksum to raw supplement command data."""
        checksum = sum(data) & 0xFF
        return bytes(data + [checksum])

    @staticmethod
    def set_child_lock(enabled: bool) -> bytes:
        """Build child lock supplement command."""
        value = 2 if enabled else 0
        return SupplementProtocol.set_property_list(
            [FTMSPropertyType.CHILD_LOCK], [value]
        )

    @staticmethod
    def set_auto_stop(timeout_minutes: int) -> bytes:
        """Build auto-stop timeout supplement command."""
        return SupplementProtocol.set_property_list(
            [FTMSPropertyType.AUTO_STOP], [timeout_minutes]
        )

    @staticmethod
    def set_max_speed_limit(speed_kmh: float) -> bytes:
        """Build max speed limit supplement command."""
        raw = int(speed_kmh * 10)  # 0.1 km/h units
        return SupplementProtocol.set_property_list(
            [FTMSPropertyType.MAX_LIMIT_SPEED], [raw]
        )

    @staticmethod
    def set_unit_metric(is_metric: bool = True) -> bytes:
        """Build unit setting supplement command (metric vs imperial)."""
        value = 0 if is_metric else 2
        return SupplementProtocol.set_property_list(
            [FTMSPropertyType.UNIT], [value]
        )


# =============================================================================
# Data classes for status parsing
# =============================================================================

@dataclass
class TreadmillStatus:
    """Parsed treadmill data from FTMS Treadmill Data characteristic."""
    raw: Optional[bytes] = field(default=None, repr=False)
    speed_kmh: float = 0.0
    total_distance_m: int = 0
    inclination_pct: float = 0.0
    elapsed_time_s: float = 0.0
    is_walking: bool = False
    rtime: float = 0.0

    # Flags for which fields are present
    flag_speed: bool = False
    flag_distance: bool = False
    flag_inclination: bool = False
    flag_elapsed_time: bool = False

    @staticmethod
    def from_ftms_data(data: bytes) -> "TreadmillStatus":
        """
        Parse FTMS Treadmill Data characteristic value.

        Format per Bluetooth SIG FTMS spec:
        - Flags (2 bytes, LE): bitfield indicating which fields are present
        - Speed (2 bytes, LE): UINT16 in 0.01 km/h units (if flag bit 0)
        - Distance (3 bytes, LE): UINT24 in meters (if flag bit 1)
        - Inclination (2 bytes, LE): INT16 in 0.1% units (if flag bit 2)
        - etc.

        Additional custom fields appended by KingSmith are parsed heuristically.
        """
        status = TreadmillStatus()
        status.raw = data
        status.rtime = time.time()

        if len(data) < 2:
            return status

        offset = 0
        flags = struct.unpack_from("<H", data, offset)[0]
        offset += 2

        # Bit 0: Instantaneous Speed present
        if flags & 0x0001 and offset + 2 <= len(data):
            speed_raw = struct.unpack_from("<H", data, offset)[0]
            status.speed_kmh = speed_raw / 100.0
            status.flag_speed = True
            offset += 2

        # Bit 1: Total Distance present
        if flags & 0x0002 and offset + 3 <= len(data):
            dist_raw = data[offset] | (data[offset + 1] << 8) | (data[offset + 2] << 16)
            status.total_distance_m = dist_raw
            status.flag_distance = True
            offset += 3

        # Bit 2: Inclination present
        if flags & 0x0004 and offset + 4 <= len(data):
            incl_raw = struct.unpack_from("<h", data, offset)[0]
            status.inclination_pct = incl_raw / 10.0
            status.flag_inclination = True
            offset += 4  # inclination + ramp angle

        # Bit 6: Elapsed Time present (not in all implementations)
        if flags & 0x0040 and offset + 2 <= len(data):
            elapsed_raw = struct.unpack_from("<H", data, offset)[0]
            status.elapsed_time_s = elapsed_raw / 10.0  # 0.1s units
            status.flag_elapsed_time = True
            offset += 2

        # Determine walking state
        status.is_walking = status.speed_kmh > 0.0

        return status

    def __str__(self):
        return (
            f"TreadmillStatus(speed={self.speed_kmh:.1f} km/h, "
            f"dist={self.total_distance_m}m, "
            f"incl={self.inclination_pct:.1f}%, "
            f"walking={self.is_walking})"
        )


@dataclass
class TrainingStatus:
    """Training status from FTMS Training Status characteristic."""
    status_code: int = 0
    status_str: str = ""

    STATUS_NAMES = {
        0x00: "Other",
        0x01: "Idle",
        0x02: "Walking",
        0x03: "Running",
        0x04: "Cycling",
        0x05: "Rowing",
        0x06: "Cross Training",
        0x07: "Start",
        0x08: "Stop",
        0x09: "Paused",
    }

    @staticmethod
    def from_data(data: bytes) -> "TrainingStatus":
        ts = TrainingStatus()
        if len(data) >= 1:
            ts.status_code = data[0]
            ts.status_str = TrainingStatus.STATUS_NAMES.get(ts.status_code, f"Unknown({ts.status_code})")
        return ts


@dataclass
class FitnessMachineStatus:
    """Status from FTMS Fitness Machine Status characteristic."""
    status_word: int = 0
    is_started: bool = False
    is_stopped: bool = False
    is_paused: bool = False

    @staticmethod
    def from_data(data: bytes) -> "FitnessMachineStatus":
        fms = FitnessMachineStatus()
        if len(data) >= 1:
            fms.status_word = data[0]
            fms.is_started = bool(fms.status_word & 0x01)
            fms.is_stopped = bool(fms.status_word & 0x02)
            fms.is_paused = bool(fms.status_word & 0x04)
        return fms


# =============================================================================
# FTMS Controller — main BLE connection & command dispatch
# =============================================================================

class FtmsController:
    """
    BLE controller for KingSmith FTMS treadmills (MC11, X21, etc.).

    Handles:
    - BLE connection and service discovery
    - FTMS Control Point command dispatch (start, stop, speed, inclination)
    - Treadmill Data notification parsing
    - Supplement protocol for KingSmith-specific features
      (child lock, auto-stop, max speed limit)

    Usage:
        async with FtmsController(address="XX:XX:XX:XX:XX:XX") as ctrl:
            await ctrl.request_control()
            await ctrl.set_speed(5.0)
            await asyncio.sleep(30)
            await ctrl.stop()
    """

    # Device name prefixes that indicate KingSmith FTMS devices
    KINGSMITH_PREFIXES = ("walkingpad", "mc11", "kingsmith", "x21", "r2", "r1")

    def __init__(self, address: Optional[str] = None):
        self.address = address
        self.client: Optional[BleakClient] = None

        # Discovered characteristics
        self._control_point_char = None
        self._control_response_char = None
        self._treadmill_data_char = None
        self._training_status_char = None
        self._fitness_machine_status_char = None
        self._feature_char = None
        self._supplement_write_char = None
        self._supplement_notify_char = None
        self._vendor_write_char = None
        self._vendor_notify_char = None

        # Device info
        self.firmware_version: Optional[str] = None
        self.manufacturer_name: Optional[str] = None

        # State
        self.last_status: Optional[TreadmillStatus] = None
        self.last_training_status: Optional[TrainingStatus] = None
        self._is_controlling = False

        # Callbacks
        self.handler_status: Optional[Callable] = None
        self.handler_training_status: Optional[Callable] = None
        self.handler_ftms_response: Optional[Callable] = None

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.disconnect()

    # -------------------------------------------------------------------------
    # Connection
    # -------------------------------------------------------------------------

    async def connect(self, address: Optional[str] = None):
        """Connect to the treadmill and discover services."""
        address = address or self.address
        if not address:
            raise ValueError("No BLE address provided")

        logger.info("Connecting to FTMS treadmill at %s", address)
        self.client = BleakClient(address)
        await self.client.connect(timeout=10.0)

        if not self.client.is_connected:
            raise ConnectionError(f"Failed to connect to {address}")

        logger.info("Connected, discovering services...")
        await self._discover_services()

    async def disconnect(self):
        """Disconnect from the treadmill."""
        if self.client and self.client.is_connected:
            logger.info("Disconnecting from FTMS treadmill")
            await self.client.disconnect()
        self.client = None

    async def _discover_services(self):
        """Discover BLE services and bind characteristics."""
        self._feature_char = None
        for service in self.client.services:
            logger.debug("[Service] %s: %s", service.uuid, service.description)
            for char in service.characteristics:
                props = ",".join(char.properties)
                logger.debug("  [Char] %s props=[%s]", char.uuid, props)

                # FTMS service characteristics
                if char.uuid.startswith("00002ad9"):
                    self._control_point_char = char
                    logger.info("Found FTMS Control Point (indicate+write): %s", char.uuid)
                elif char.uuid.startswith("00002ad2"):
                    self._control_response_char = char
                    logger.info("Found FTMS Control Response (notify): %s", char.uuid)
                elif char.uuid.startswith("00002acc"):
                    # 0x2acc is Fitness Machine Feature (read-only) on MC11, NOT data!
                    self._feature_char = char
                    logger.info("Found Fitness Machine Feature (read): %s", char.uuid)
                elif char.uuid.startswith("00002acd"):
                    # 0x2acd is the actual Treadmill Data (notify) on MC11
                    self._treadmill_data_char = char
                    logger.info("Found Treadmill Data (notify): %s", char.uuid)
                elif char.uuid.startswith("00002ad3"):
                    self._training_status_char = char
                    logger.info("Found Training Status (notify+read): %s", char.uuid)
                elif char.uuid.startswith("00002ada"):
                    # 0x2ada is Fitness Machine Status on MC11 (NOT 2ad4 which is speed range)
                    self._fitness_machine_status_char = char
                    logger.info("Found Fitness Machine Status (notify+read): %s", char.uuid)

                # Supplement service characteristics
                # On MC11: 0xfff1=NOTIFY, 0xfff2=WRITE (opposite of typical convention!)
                elif char.uuid.startswith("0000fff1"):
                    self._supplement_notify_char = char
                    logger.info("Found Supplement Notify: %s", char.uuid)
                elif char.uuid.startswith("0000fff2"):
                    self._supplement_write_char = char
                    logger.info("Found Supplement Write: %s", char.uuid)
                elif char.uuid == SUPPLEMENT_NOTIFY_UUID_ALT:
                    self._supplement_notify_char = char
                    logger.info("Found Supplement Notify (alt): %s", char.uuid)
                elif char.uuid == SUPPLEMENT_WRITE_UUID_ALT:
                    self._supplement_write_char = char
                    logger.info("Found Supplement Write (alt): %s", char.uuid)

                # Vendor-specific service
                elif char.uuid.startswith("0000ffc1"):
                    self._vendor_notify_char = char
                    logger.info("Found Vendor Notify: %s", char.uuid)
                elif char.uuid.startswith("0000ffc2"):
                    self._vendor_write_char = char
                    logger.info("Found Vendor Write: %s", char.uuid)

                # Device info
                elif char.uuid.startswith("00002a28"):
                    try:
                        val = await self.client.read_gatt_char(char.uuid)
                        self.firmware_version = val.decode("utf-8", errors="replace").rstrip("\x00")
                        logger.info("Firmware: %s", self.firmware_version)
                    except Exception:
                        pass
                elif char.uuid.startswith("00002a29"):
                    try:
                        val = await self.client.read_gatt_char(char.uuid)
                        self.manufacturer_name = val.decode("utf-8", errors="replace").rstrip("\x00")
                        logger.info("Manufacturer: %s", self.manufacturer_name)
                    except Exception:
                        pass

        # Read the Fitness Machine Feature to determine capabilities
        if self._feature_char:
            try:
                feat_data = await self.client.read_gatt_char(self._feature_char.uuid)
                logger.info("Fitness Machine Feature raw: %s", feat_data.hex())
                # Bits indicate which features are supported (speed, incline, resistance, etc.)
            except Exception as e:
                logger.debug("Could not read Fitness Machine Feature: %s", e)

        # Subscribe to notifications
        await self._subscribe_notifications()

    async def _subscribe_notifications(self):
        """Subscribe to all relevant notification/indication characteristics.

        Note: FTMS Control Point (0x2ad9) uses indication, not notification.
        Bleak's start_notify() handles both indications and notifications
        transparently on macOS CoreBluetooth.
        """
        # Treadmill Data — the main data stream (0x2acd on MC11)
        if self._treadmill_data_char:
            try:
                await self.client.start_notify(
                    self._treadmill_data_char.uuid, self._on_treadmill_data
                )
                logger.info("Subscribed to Treadmill Data notifications")
            except Exception as e:
                logger.warning("Failed to subscribe to Treadmill Data: %s", e)

        # FTMS Control Point uses indication (0x2ad9 has indicate property)
        # On Bleak, start_notify works for both notify and indicate on macOS
        if self._control_point_char and "indicate" in self._control_point_char.properties:
            try:
                await self.client.start_notify(
                    self._control_point_char.uuid, self._on_ftms_response
                )
                logger.info("Subscribed to FTMS Control Point indications")
            except Exception as e:
                logger.warning("Failed to subscribe to Control Point indications: %s", e)
        elif self._control_response_char:
            try:
                await self.client.start_notify(
                    self._control_response_char.uuid, self._on_ftms_response
                )
                logger.info("Subscribed to FTMS Control Response notifications")
            except Exception as e:
                logger.warning("Failed to subscribe to Control Response: %s", e)

        if self._training_status_char:
            try:
                await self.client.start_notify(
                    self._training_status_char.uuid, self._on_training_status
                )
                logger.info("Subscribed to Training Status notifications")
            except Exception as e:
                logger.warning("Failed to subscribe to Training Status: %s", e)

        if self._supplement_notify_char:
            try:
                await self.client.start_notify(
                    self._supplement_notify_char.uuid, self._on_supplement_data
                )
                logger.info("Subscribed to Supplement Data notifications")
            except Exception as e:
                logger.warning("Failed to subscribe to Supplement Data: %s", e)

        if self._vendor_notify_char:
            try:
                await self.client.start_notify(
                    self._vendor_notify_char.uuid, self._on_vendor_data
                )
                logger.info("Subscribed to Vendor Data notifications")
            except Exception as e:
                logger.warning("Failed to subscribe to Vendor Data: %s", e)

    # -------------------------------------------------------------------------
    # Notification handlers
    # -------------------------------------------------------------------------

    def _on_treadmill_data(self, sender, data: bytearray):
        """Handle Treadmill Data notification."""
        try:
            status = TreadmillStatus.from_ftms_data(bytes(data))
            self.last_status = status
            logger.debug("Treadmill data: %s", status)
            if self.handler_status:
                self.handler_status(sender, status)
        except Exception as e:
            logger.error("Error parsing treadmill data: %s", e)

    def _on_ftms_response(self, sender, data: bytearray):
        """Handle FTMS Control Point response."""
        if len(data) < 3:
            logger.warning("Short FTMS response: %s", data.hex())
            return

        req_opcode = data[1]
        result_code = data[2]
        result_names = {
            0x01: "Success",
            0x02: "Not Supported",
            0x03: "Invalid Parameter",
            0x04: "Operation Failed",
            0x05: "Control Not Permitted",
        }
        result_str = result_names.get(result_code, f"Unknown({result_code})")
        logger.info("FTMS Response: opcode=0x%02X result=%s", req_opcode, result_str)

        if self.handler_ftms_response:
            self.handler_ftms_response(sender, data, req_opcode, result_code)

    def _on_training_status(self, sender, data: bytearray):
        """Handle Training Status notification."""
        try:
            ts = TrainingStatus.from_data(bytes(data))
            self.last_training_status = ts
            logger.info("Training status: %s", ts.status_str)
            if self.handler_training_status:
                self.handler_training_status(sender, ts)
        except Exception as e:
            logger.error("Error parsing training status: %s", e)

    def _on_supplement_data(self, sender, data: bytearray):
        """Handle supplement service notification."""
        logger.debug("Supplement data: %s", data.hex())
        # Future: parse supplement property responses here

    def _on_vendor_data(self, sender, data: bytearray):
        """Handle vendor-specific service notification (0xffc0/0xffc1)."""
        logger.debug("Vendor data: %s", data.hex())

    # -------------------------------------------------------------------------
    # FTMS Control Point commands
    # -------------------------------------------------------------------------

    async def _write_control_point(self, cmd: bytes):
        """Write a command to the FTMS Control Point characteristic."""
        if not self._control_point_char:
            raise RuntimeError("FTMS Control Point characteristic not discovered")
        if not self.client or not self.client.is_connected:
            raise RuntimeError("Not connected to treadmill")

        logger.info("Writing FTMS command: %s", cmd.hex())
        await self.client.write_gatt_char(
            self._control_point_char.uuid,
            cmd,
            response=False,
        )

    async def request_control(self):
        """Request control of the treadmill (must be called first)."""
        cmd = WilinkProtocol.request_control()
        await self._write_control_point(cmd)
        self._is_controlling = True
        # Brief pause to let the treadmill process the control request
        await asyncio.sleep(0.1)

    async def start(self):
        """Start (resume) the treadmill belt."""
        if not self._is_controlling:
            await self.request_control()
        cmd = WilinkProtocol.start_or_resume()
        await self._write_control_point(cmd)

    async def stop(self):
        """Stop the treadmill belt."""
        cmd = WilinkProtocol.stop()
        await self._write_control_point(cmd)

    async def pause(self):
        """Pause the treadmill belt."""
        cmd = WilinkProtocol.pause()
        await self._write_control_point(cmd)

    async def set_speed(self, speed_kmh: float):
        """
        Set treadmill speed.

        Args:
            speed_kmh: Speed in km/h (0.0 to device max, typically 12.0 for MC11).
        """
        cmd = WilinkProtocol.set_speed(speed_kmh)
        await self._write_control_point(cmd)

    async def set_inclination(self, inclination_pct: float):
        """Set treadmill inclination (for devices with incline support)."""
        cmd = WilinkProtocol.set_inclination(inclination_pct)
        await self._write_control_point(cmd)

    async def set_resistance(self, level: int):
        """Set resistance level (for devices with resistance support)."""
        cmd = WilinkProtocol.set_resistance(level)
        await self._write_control_point(cmd)

    async def reset(self):
        """Reset the fitness machine."""
        cmd = WilinkProtocol.reset()
        await self._write_control_point(cmd)
        self._is_controlling = False

    # -------------------------------------------------------------------------
    # Supplement protocol commands (KingSmith-specific)
    # -------------------------------------------------------------------------

    async def _write_supplement(self, cmd: bytes):
        """Write a command to the supplement characteristic."""
        if not self._supplement_write_char:
            logger.warning("Supplement write characteristic not available")
            return
        if not self.client or not self.client.is_connected:
            raise RuntimeError("Not connected to treadmill")

        logger.info("Writing supplement command: %s", cmd.hex())
        await self.client.write_gatt_char(
            self._supplement_write_char.uuid,
            cmd,
            response=False,
        )

    async def set_child_lock(self, enabled: bool):
        """Enable or disable child lock via supplement protocol."""
        cmd = SupplementProtocol.set_child_lock(enabled)
        await self._write_supplement(cmd)

    async def set_auto_stop(self, timeout_minutes: int):
        """Set auto-stop timeout via supplement protocol."""
        cmd = SupplementProtocol.set_auto_stop(timeout_minutes)
        await self._write_supplement(cmd)

    async def set_max_speed_limit(self, speed_kmh: float):
        """Set max speed limit via supplement protocol."""
        cmd = SupplementProtocol.set_max_speed_limit(speed_kmh)
        await self._write_supplement(cmd)

    async def set_unit_metric(self, is_metric: bool = True):
        """Set distance unit (metric/imperial) via supplement protocol."""
        cmd = SupplementProtocol.set_unit_metric(is_metric)
        await self._write_supplement(cmd)


# =============================================================================
# Device scanner — extends the legacy Scanner with FTMS detection
# =============================================================================

class FtmsScanner:
    """
    BLE scanner for KingSmith FTMS treadmills.

    Scans for devices advertising the FTMS service UUID (0x1826)
    or with KingSmith device name prefixes.
    """

    FTMS_SCAN_UUIDS = [
        FTMS_SERVICE_UUID,
        GENERIC_ACCESS_UUID,
        DEVICE_INFO_UUID,
        SUPPLEMENT_SERVICE_UUID,
    ]

    ALL_SCAN_UUIDS = FTMS_SCAN_UUIDS + [
        # Legacy WiLink service UUIDs for dual-protocol scanning
        "00001800-0000-1000-8000-00805f9b34fb",
        "0000180a-0000-1000-8000-00805f9b34fb",
        "00010203-0405-0607-0809-0a0b0c0d1912",
    ]

    @staticmethod
    async def scan(
        timeout: float = 5.0,
        ftms_only: bool = False,
    ) -> list[dict]:
        """
        Scan for KingSmith treadmill BLE devices.

        Args:
            timeout: Scan duration in seconds.
            ftms_only: If True, only return FTMS devices.

        Returns:
            List of dicts with keys: address, name, rssi, is_ftms, service_uuids
        """
        import platform
        kwargs = {}
        if platform.system().lower() == "darwin":
            kwargs["service_uuids"] = FtmsScanner.ALL_SCAN_UUIDS

        scanner = __import__("bleak").BleakScanner(**kwargs)
        dev_map = await scanner.discover(timeout=timeout, return_adv=True, **kwargs)

        results = []
        for dev_addr, (dev, adv) in dev_map.items():
            is_ftms = FTMS_SERVICE_UUID in (adv.service_uuids or [])
            is_kingsmith = (
                dev.name
                and any(
                    prefix in dev.name.lower()
                    for prefix in FtmsController.KINGSMITH_PREFIXES
                )
            )

            if ftms_only and not is_ftms and not is_kingsmith:
                continue

            if is_ftms or is_kingsmith:
                results.append({
                    "address": str(dev.address),
                    "name": dev.name,
                    "rssi": adv.rssi,
                    "is_ftms": is_ftms,
                    "service_uuids": list(adv.service_uuids or []),
                })

        return results

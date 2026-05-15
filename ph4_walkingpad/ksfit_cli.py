#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KingSmith treadmill unified CLI controller.

Auto-detects protocol (FTMS vs legacy WiLink) based on BLE service
advertisements. Works with MC11, X21, A1, R1 Pro, and other KingSmith
treadmills.

Usage:
    # Scan for treadmills
    ksfit-ctl scan

    # Connect and control (auto-detects protocol)
    ksfit-ctl --address XX:XX:XX:XX:XX:XX speed 5.0
    ksfit-ctl --address XX:XX:XX:XX:XX:XX start
    ksfit-ctl --address XX:XX:XX:XX:XX:XX stop
    ksfit-ctl --address XX:XX:XX:XX:XX:XX pause

    # Set speed directly
    ksfit-ctl --address XX:XX:XX:XX:XX:XX speed 8.5

    # Supplement protocol (KingSmith-specific)
    ksfit-ctl --address XX:XX:XX:XX:XX:XX child-lock on
    ksfit-ctl --address XX:XX:XX:XX:XX:XX auto-stop 5
    ksfit-ctl --address XX:XX:XX:XX:XX:XX max-speed 12.0

    # Interactive REPL mode (default)
    ksfit-ctl --address XX:XX:XX:XX:XX:XX
"""

import argparse
import asyncio
import logging
import sys
from typing import Optional

import coloredlogs

from ph4_walkingpad.ftms import (
    FTMS_SERVICE_UUID,
    FtmsController,
    FtmsScanner,
    SupplementProtocol,
    TreadmillStatus,
    WilinkProtocol,
)
from ph4_walkingpad.pad import Controller as LegacyController
from ph4_walkingpad.pad import Scanner as LegacyScanner
from ph4_walkingpad.pad import WalkingPadCurStatus

logger = logging.getLogger(__name__)


def detect_protocol(device_info: dict) -> str:
    """
    Detect which protocol a device uses based on advertised services.

    Args:
        device_info: Dict from FtmsScanner.scan() with 'service_uuids' key.

    Returns:
        'ftms' or 'wilink'
    """
    service_uuids = device_info.get("service_uuids", [])
    # Short form matching
    for uuid in service_uuids:
        if "1826" in uuid.lower() or "fda0" in uuid.lower() or "fdf0" in uuid.lower():
            return "ftms"

    # Default to WiLink for older devices
    return "wilink"


async def cmd_scan(args):
    """Scan for KingSmith treadmill devices."""
    print("Scanning for KingSmith treadmills...\n")
    results = await FtmsScanner.scan(timeout=args.scan_timeout)

    if not results:
        print("No devices found.")
        # Also try legacy scan
        print("\nTrying legacy WalkingPad scan...")
        scanner = LegacyScanner()
        await scanner.scan(timeout=args.scan_timeout)
        if scanner.walking_belt_candidates:
            for dev in scanner.walking_belt_candidates:
                print(f"  {dev.address}  {dev.name}  (legacy WiLink)")
        else:
            print("No legacy devices found either.")
        return

    for i, dev in enumerate(results):
        protocol = detect_protocol(dev)
        print(
            f"  [{i}] {dev['address']}  {dev['name'] or 'Unknown'}  "
            f"RSSI={dev['rssi']}  protocol={protocol}  "
            f"ftms={dev['is_ftms']}"
        )


async def cmd_ftms_interactive(ctrl: FtmsController):
    """Interactive REPL for FTMS treadmill control."""
    print("\nKS Fit FTMS Controller — type 'help' for commands\n")

    await ctrl.request_control()

    while True:
        try:
            line = await asyncio.get_event_loop().run_in_executor(
                None, lambda: input("ksfit> ").strip()
            )
        except (EOFError, KeyboardInterrupt):
            break

        if not line:
            continue

        parts = line.split()
        cmd = parts[0].lower()

        try:
            if cmd in ("help", "h", "?"):
                print(
                    "Commands: start, stop, pause, speed <km/h>, "
                    "inclination <%>, child-lock <on|off>, "
                    "auto-stop <min>, max-speed <km/h>, status, reset, quit"
                )
            elif cmd == "start":
                await ctrl.start()
                print("Started")
            elif cmd == "stop":
                await ctrl.stop()
                print("Stopped")
            elif cmd == "pause":
                await ctrl.pause()
                print("Paused")
            elif cmd == "speed":
                speed = float(parts[1])
                await ctrl.set_speed(speed)
                print(f"Speed set to {speed} km/h")
            elif cmd == "inclination":
                incl = float(parts[1])
                await ctrl.set_inclination(incl)
                print(f"Inclination set to {incl}%")
            elif cmd == "child-lock":
                enabled = parts[1].lower() in ("on", "true", "1", "yes")
                await ctrl.set_child_lock(enabled)
                print(f"Child lock {'enabled' if enabled else 'disabled'}")
            elif cmd == "auto-stop":
                timeout = int(parts[1])
                await ctrl.set_auto_stop(timeout)
                print(f"Auto-stop set to {timeout} minutes")
            elif cmd == "max-speed":
                maxspd = float(parts[1])
                await ctrl.set_max_speed_limit(maxspd)
                print(f"Max speed limit set to {maxspd} km/h")
            elif cmd == "status":
                if ctrl.last_status:
                    print(ctrl.last_status)
                else:
                    print("No status received yet")
            elif cmd == "reset":
                await ctrl.reset()
                print("Machine reset")
            elif cmd in ("quit", "exit", "q"):
                break
            else:
                print(f"Unknown command: {cmd}")
        except IndexError:
            print(f"Missing argument for {cmd}")
        except Exception as e:
            print(f"Error: {e}")


async def run_ftms(args):
    """Connect and control an FTMS treadmill."""
    address = args.address
    if not address:
        # Auto-scan
        results = await FtmsScanner.scan(timeout=args.scan_timeout, ftms_only=True)
        if not results:
            print("No FTMS treadmills found. Use 'ksfit-ctl scan' to discover devices.")
            return
        address = results[0]["address"]
        print(f"Auto-selected: {address} ({results[0].get('name', 'Unknown')})")

    ctrl = FtmsController(address=address)

    # Set up status handler
    def on_status(sender, status: TreadmillStatus):
        print(f"  [Status] {status}")

    ctrl.handler_status = on_status

    async with ctrl:
        print(f"Connected to {address}")
        if ctrl.firmware_version:
            print(f"Firmware: {ctrl.firmware_version}")
        if ctrl.manufacturer_name:
            print(f"Manufacturer: {ctrl.manufacturer_name}")

        if args.command:
            # Single command mode
            await ctrl.request_control()
            cmd = args.command[0]
            if cmd == "start":
                await ctrl.start()
            elif cmd == "stop":
                await ctrl.stop()
            elif cmd == "pause":
                await ctrl.pause()
            elif cmd == "speed" and len(args.command) > 1:
                await ctrl.set_speed(float(args.command[1]))
            elif cmd == "inclination" and len(args.command) > 1:
                await ctrl.set_inclination(float(args.command[1]))
            elif cmd == "child-lock" and len(args.command) > 1:
                await ctrl.set_child_lock(args.command[1].lower() in ("on", "true", "1"))
            elif cmd == "auto-stop" and len(args.command) > 1:
                await ctrl.set_auto_stop(int(args.command[1]))
            elif cmd == "max-speed" and len(args.command) > 1:
                await ctrl.set_max_speed_limit(float(args.command[1]))
            elif cmd == "reset":
                await ctrl.reset()
            else:
                print(f"Unknown or incomplete command: {' '.join(args.command)}")
        else:
            # Interactive mode
            await cmd_ftms_interactive(ctrl)


async def run_legacy(args):
    """Connect and control a legacy WiLink treadmill (original ph4 controller)."""
    from ph4_walkingpad.main import WalkingPadControl

    wp = WalkingPadControl()
    wp.args = argparse.Namespace(
        no_bt=False,
        cmd=bool(args.command),
        ignore_bad_packets=False,
        address=args.address,
        scan=False,
        scan_timeout=args.scan_timeout,
        address_filter=None,
        stats=args.stats,
        json_file=args.json_file,
        profile=args.profile,
        debug=args.debug,
        info=args.info,
    )

    try:
        await wp.work()
    except Exception as e:
        logger.error("Error: %s", e, exc_info=e)
    finally:
        await wp.disconnect()


async def main_async():
    parser = argparse.ArgumentParser(
        description="KingSmith treadmill unified BLE controller",
        prog="ksfit-ctl",
    )
    parser.add_argument("-d", "--debug", action="store_true", help="Enable debug logging")
    parser.add_argument("--info", action="store_true", help="Enable info logging")
    parser.add_argument(
        "-a", "--address", help="Treadmill BLE address (auto-scan if omitted)"
    )
    parser.add_argument(
        "--scan-timeout", type=float, default=5.0, help="BLE scan timeout in seconds"
    )
    parser.add_argument(
        "--protocol",
        choices=["auto", "ftms", "wilink"],
        default="auto",
        help="Force protocol (default: auto-detect)",
    )
    parser.add_argument("-j", "--json-file", help="Write stats to JSON file")
    parser.add_argument("-p", "--profile", help="Profile JSON file")
    parser.add_argument(
        "--stats", type=int, default=None,
        help="Enable periodic stats collecting (ms interval)",
    )
    parser.add_argument(
        "command", nargs="*", help="Command: scan, start, stop, pause, speed <N>, etc."
    )

    args = parser.parse_args()

    if args.debug:
        coloredlogs.install(level=logging.DEBUG)
    elif args.info:
        coloredlogs.install(level=logging.INFO)
    else:
        coloredlogs.install(level=logging.WARNING)

    # Scan mode
    if args.command and args.command[0] == "scan":
        await cmd_scan(args)
        return

    # Auto-detect protocol or use forced protocol
    if args.protocol == "wilink":
        await run_legacy(args)
        return

    if args.protocol == "ftms":
        await run_ftms(args)
        return

    # Auto: try to determine from scan or address
    if args.address:
        # Try FTMS first since it's the newer protocol
        try:
            await run_ftms(args)
        except Exception as e:
            logger.info("FTMS connection failed, trying legacy: %s", e)
            await run_legacy(args)
    else:
        # No address — scan first to find devices
        results = await FtmsScanner.scan(timeout=args.scan_timeout)
        if results:
            # Prefer FTMS devices
            ftms_devs = [d for d in results if d["is_ftms"]]
            if ftms_devs:
                args.address = ftms_devs[0]["address"]
                await run_ftms(args)
            else:
                # Fall back to legacy scan
                await run_legacy(args)
        else:
            await run_legacy(args)


def main():
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

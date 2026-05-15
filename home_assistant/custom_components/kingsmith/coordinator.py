"""Data update coordinator for KingSmith treadmill integration."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any, Optional

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from ph4_walkingpad.ftms import FtmsController, TreadmillStatus

logger = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=5)


class KingSmithDataUpdateCoordinator(DataUpdateCoordinator[TreadmillStatus]):
    """Coordinator to manage data fetching from KingSmith treadmill via BLE."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
    ) -> None:
        super().__init__(
            hass,
            logger,
            name="KingSmith Treadmill",
            update_interval=SCAN_INTERVAL,
        )
        self.address = address
        self.controller: Optional[FtmsController] = None

    async def _async_update_data(self) -> TreadmillStatus:
        """Fetch data from the treadmill via BLE."""
        try:
            # If not connected, connect
            if not self.controller or not self.controller.client or not self.controller.client.is_connected:
                self.controller = FtmsController(address=self.address)
                await self.controller.connect()
                await self.controller.request_control()

            # Return the latest status from notifications
            if self.controller.last_status:
                return self.controller.last_status

            # If no status yet, return a zero-status
            return TreadmillStatus()

        except Exception as exc:
            # Connection might be lost; reset for next cycle
            self.controller = None
            raise UpdateFailed(f"Error communicating with treadmill: {exc}") from exc

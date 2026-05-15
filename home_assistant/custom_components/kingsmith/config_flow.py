"""Config flow for KingSmith treadmill integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.data_entry_flow import FlowResult

from ph4_walkingpad.ftms import FTMS_SERVICE_UUID, FtmsController

KINGSMITH_PREFIXES = FtmsController.KINGSMITH_PREFIXES

DOMAIN = "kingsmith"
logger = logging.getLogger(__name__)


class KingSmithConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for KingSmith treadmill."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered_devices: dict[str, str] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the user step to pick a device."""
        errors: dict[str, str] = {}

        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            name = self._discovered_devices.get(address, "KingSmith Treadmill")
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=name,
                data={CONF_ADDRESS: address, CONF_NAME: name},
            )

        # Discovery
        discovered = async_discovered_service_info(self.hass)
        for service_info in discovered:
            address = service_info.address
            name = service_info.name or "Unknown"

            if address in self._discovered_devices:
                continue

            # Check if this is a KingSmith device:
            # 1. Advertises FTMS service UUID
            is_ftms = any(
                "1826" in str(uuid).lower()
                for uuid in (service_info.service_uuids or [])
            )
            # 2. Has KingSmith device name prefix
            is_ks_name = any(
                prefix in name.lower()
                for prefix in FtmsController.KINGSMITH_PREFIXES
            )

            if is_ftms or is_ks_name:
                self._discovered_devices[address] = name

        if not self._discovered_devices:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(self._discovered_devices),
                }
            ),
            errors=errors,
        )

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> FlowResult:
        """Handle bluetooth discovery."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()

        name = discovery_info.name or "KingSmith Treadmill"
        self._discovered_devices[discovery_info.address] = name

        self.context["title_placeholders"] = {"name": name}
        return await self.async_step_user()

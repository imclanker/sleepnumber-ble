"""Config flow for Sleep Number BLE integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigEntry, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .const import CONF_PRESENCE_DETECTION, DOMAIN

_LOGGER = logging.getLogger(__name__)


class SleepNumberBLEConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Sleep Number BLE."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._discovery_info: BluetoothServiceInfoBleak | None = None

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> FlowResult:
        """Handle Bluetooth discovery."""
        _LOGGER.debug(
            "Discovered Sleep Number bed: %s (%s)",
            discovery_info.name,
            discovery_info.address,
        )
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery_info
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Confirm discovery."""
        assert self._discovery_info is not None
        if user_input is not None:
            return self.async_create_entry(
                title=f"Sleep Number ({self._discovery_info.address})",
                data={
                    "address": self._discovery_info.address,
                    CONF_PRESENCE_DETECTION: user_input.get(
                        CONF_PRESENCE_DETECTION, False
                    ),
                },
            )
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={
                "name": self._discovery_info.name or self._discovery_info.address,
            },
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_PRESENCE_DETECTION, default=False): bool,
                }
            ),
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle manual configuration (fallback)."""
        if user_input is not None:
            await self.async_set_unique_id(user_input["address"])
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=f"Sleep Number ({user_input['address']})",
                data={
                    "address": user_input["address"],
                    CONF_PRESENCE_DETECTION: user_input.get(
                        CONF_PRESENCE_DETECTION, False
                    ),
                },
            )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("address"): str,
                    vol.Optional(CONF_PRESENCE_DETECTION, default=False): bool,
                }
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Create the options flow."""
        return SleepNumberBLEOptionsFlow(config_entry)


class SleepNumberBLEOptionsFlow(OptionsFlow):
    """Handle options flow for Sleep Number BLE."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize options flow."""
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage the options."""
        if user_input is not None:
            new_data = {
                **self._config_entry.data,
                CONF_PRESENCE_DETECTION: user_input.get(CONF_PRESENCE_DETECTION, False),
            }
            self.hass.config_entries.async_update_entry(
                self._config_entry, data=new_data
            )
            await self.hass.config_entries.async_reload(self._config_entry.entry_id)
            return self.async_create_entry(title="", data={})

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_PRESENCE_DETECTION,
                        default=self._config_entry.data.get(
                            CONF_PRESENCE_DETECTION, False
                        ),
                    ): bool,
                }
            ),
        )

"""Sleep Number BLE integration."""

from __future__ import annotations

import logging
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall

from .const import CONF_PRESENCE_DETECTION, DOMAIN, PLATFORMS
from .coordinator import SleepNumberBLECoordinator

_LOGGER = logging.getLogger(__name__)

SERVICE_RUN_DIAGNOSTICS = "run_diagnostics"
SERVICE_MONITOR_PRESENCE = "monitor_presence"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Sleep Number BLE from a config entry."""
    address = entry.data["address"]
    presence_detection = entry.data.get(CONF_PRESENCE_DETECTION, False)
    coordinator = SleepNumberBLECoordinator(
        hass, address, presence_detection=presence_detection
    )

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if presence_detection and coordinator.has_underbed_light:
        coordinator.start_presence_polling()
    elif presence_detection:
        _LOGGER.warning(
            "Presence detection enabled but bed has no underbed light — "
            "auto-light proxy unavailable"
        )

    async def handle_run_diagnostics(call: ServiceCall) -> None:
        """Run presence diagnostics and log results."""
        coord: SleepNumberBLECoordinator = entry.runtime_data
        await coord.async_run_diagnostics()

    async def handle_monitor_presence(call: ServiceCall) -> None:
        """Continuously monitor presence functions for changes."""
        coord: SleepNumberBLECoordinator = entry.runtime_data
        duration = call.data.get("duration_seconds", 300)
        interval = call.data.get("interval_seconds", 5.0)
        await coord.async_monitor_presence(duration, interval)

    hass.services.async_register(
        DOMAIN, SERVICE_RUN_DIAGNOSTICS, handle_run_diagnostics
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_MONITOR_PRESENCE,
        handle_monitor_presence,
        schema=vol.Schema(
            {
                vol.Optional("duration_seconds", default=300): vol.All(
                    vol.Coerce(int), vol.Range(min=10, max=3600)
                ),
                vol.Optional("interval_seconds", default=5.0): vol.All(
                    vol.Coerce(float), vol.Range(min=1.0, max=60.0)
                ),
            }
        ),
    )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator: SleepNumberBLECoordinator = entry.runtime_data
    coordinator.stop_presence_polling()
    await coordinator.bed.async_disconnect()
    hass.services.async_remove(DOMAIN, SERVICE_RUN_DIAGNOSTICS)
    hass.services.async_remove(DOMAIN, SERVICE_MONITOR_PRESENCE)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

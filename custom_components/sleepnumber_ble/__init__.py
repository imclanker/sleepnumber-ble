"""Sleep Number BLE integration."""

from __future__ import annotations

import logging
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall

from .const import CONF_PRESENCE_DETECTION, DOMAIN, PLATFORMS
from .coordinator import SleepNumberBLECoordinator

_LOGGER = logging.getLogger(__name__)

SERVICE_RUN_DIAGNOSTICS = "run_diagnostics"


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

    hass.services.async_register(
        DOMAIN, SERVICE_RUN_DIAGNOSTICS, handle_run_diagnostics
    )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator: SleepNumberBLECoordinator = entry.runtime_data
    coordinator.stop_presence_polling()
    await coordinator.bed.async_disconnect()
    hass.services.async_remove(DOMAIN, SERVICE_RUN_DIAGNOSTICS)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

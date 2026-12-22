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

    if presence_detection:
        coordinator.start_presence_polling()

    async def handle_run_diagnostics(call: ServiceCall) -> None:
        """Run presence diagnostics and log results."""
        coord: SleepNumberBLECoordinator = entry.runtime_data
        async with coord._ble_lock:
            coord._require_device()
            device = coord._get_device()
            _LOGGER.info("=== Starting presence diagnostics for %s ===", address)
            results = await coord.bed.async_run_presence_diagnostics(device)
            _LOGGER.info("=== Diagnostic results for %s ===", address)
            for name, responses in results.items():
                _LOGGER.info("  %s: %s", name, responses)
            _LOGGER.info("=== End diagnostics ===")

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

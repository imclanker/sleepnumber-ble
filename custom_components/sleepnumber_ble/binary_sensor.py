"""Binary sensor entities for Sleep Number BLE."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import SleepNumberBLECoordinator
from .entity import SleepNumberBLEEntity


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up binary sensor entities."""
    coordinator: SleepNumberBLECoordinator = entry.runtime_data

    if not coordinator.presence_enabled or not coordinator.has_underbed_light:
        return

    async_add_entities([BedOccupancySensor(coordinator)])


class BedOccupancySensor(SleepNumberBLEEntity, BinarySensorEntity):
    """Experimental bed occupancy sensor using the auto-light proxy.

    When auto-light is enabled in the SleepIQ app, the underbed light
    turns on at brightness 10 when the bed is occupied and off when empty.
    This sensor polls the light state every 20 seconds and uses debouncing
    to filter false positives from manual light toggles.

    WARNING: This is an experimental feature. It requires auto-light to be
    enabled in the SleepIQ app and may produce false readings when the
    underbed light is manually controlled.
    """

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY
    _attr_name = "Bed Occupied"
    _attr_icon = "mdi:bed"

    def __init__(self, coordinator: SleepNumberBLECoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_occupancy"

    @property
    def is_on(self) -> bool | None:
        """Return true if the bed is occupied."""
        return self.coordinator.presence_state

    @property
    def available(self) -> bool:
        """Return if the sensor is available."""
        return super().available and self.coordinator.presence_state is not None

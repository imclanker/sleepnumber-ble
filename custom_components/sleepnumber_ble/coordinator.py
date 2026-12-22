"""Data coordinator for Sleep Number BLE."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.components.bluetooth import async_ble_device_from_address
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DOMAIN,
    PRESENCE_AUTO_LIGHT_BRIGHTNESS,
    PRESENCE_DEBOUNCE_COUNT,
    PRESENCE_POLL_INTERVAL,
)
from .protocol import BedStatus, SleepNumberBed

_LOGGER = logging.getLogger(__name__)

# Full status poll (firmness, positions, light)
FULL_POLL_INTERVAL = timedelta(seconds=300)

# Fast poll after a set operation
FAST_POLL_INTERVAL = 10
FAST_POLL_COUNT = 12


class SleepNumberBLECoordinator(DataUpdateCoordinator[BedStatus]):
    """Coordinator that polls the bed for status."""

    def __init__(
        self, hass: HomeAssistant, address: str, presence_detection: bool = False
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{address}",
            update_interval=FULL_POLL_INTERVAL,
            always_update=False,
        )
        self.address = address
        self.bed = SleepNumberBed(address)
        self._ble_lock = asyncio.Lock()
        self._fast_poll_remaining = 0
        self._fast_poll_cancel = None

        # Experimental presence detection via auto-light proxy
        self._presence_enabled = presence_detection
        self._presence_state: bool | None = None
        self._presence_pending_state: bool | None = None
        self._presence_debounce_count = 0
        self._presence_poll_cancel = None

    @property
    def presence_state(self) -> bool | None:
        """Return the current presence state (True=occupied, False=empty, None=unknown)."""
        return self._presence_state

    @property
    def presence_enabled(self) -> bool:
        """Return whether presence detection is enabled."""
        return self._presence_enabled

    @property
    def has_foundation(self) -> bool:
        """Return True if the bed has foundation hardware."""
        return self.bed.has_foundation

    @property
    def has_underbed_light(self) -> bool:
        """Return True if the bed has an underbed light."""
        return self.bed.has_underbed_light

    def _get_device(self):
        """Get the BLE device, trying connectable first.

        Returns None only if no device is found AND we don't already have
        a persistent connection. When the bed is connected, HA's scanner
        may stop seeing advertisements, so the lookup can return None even
        though the connection is healthy.
        """
        device = async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if device is None:
            device = async_ble_device_from_address(
                self.hass, self.address, connectable=False
            )
        return device

    def _require_device(self) -> None:
        """Raise if we have no BLE device and no existing connection."""
        if self.bed.is_connected:
            return
        device = self._get_device()
        if device is None:
            raise UpdateFailed(f"Bed {self.address} not found via Bluetooth")

    def _start_fast_polling(self) -> None:
        """Start fast polling after a set operation."""
        self._fast_poll_remaining = FAST_POLL_COUNT
        self._schedule_fast_poll()

    @callback
    def _schedule_fast_poll(self) -> None:
        """Schedule the next fast poll."""
        if self._fast_poll_cancel:
            self._fast_poll_cancel()
        if self._fast_poll_remaining > 0:
            self._fast_poll_cancel = async_call_later(
                self.hass, FAST_POLL_INTERVAL, self._fast_poll_callback
            )

    async def _fast_poll_callback(self, _now) -> None:
        """Fast poll callback."""
        self._fast_poll_remaining -= 1
        _LOGGER.debug("Fast poll (%d remaining)", self._fast_poll_remaining)
        await self.async_request_refresh()

        if self.data and not self._bed_busy(self.data):
            _LOGGER.debug("Bed settled, stopping fast poll")
            self._fast_poll_remaining = 0
        elif self._fast_poll_remaining > 0:
            self._schedule_fast_poll()

    @staticmethod
    def _bed_busy(data: BedStatus) -> bool:
        """True if pump or foundation is actively moving."""
        return data.left_pumping or data.right_pumping or data.foundation_moving

    # --- Experimental presence detection (auto-light proxy) ---

    def start_presence_polling(self) -> None:
        """Start the presence polling timer."""
        if not self._presence_enabled:
            return
        _LOGGER.debug(
            "Starting presence polling (interval=%ds)", PRESENCE_POLL_INTERVAL
        )
        self._schedule_presence_poll()

    def stop_presence_polling(self) -> None:
        """Stop the presence polling timer."""
        if self._presence_poll_cancel:
            self._presence_poll_cancel()
            self._presence_poll_cancel = None

    @callback
    def _schedule_presence_poll(self) -> None:
        """Schedule the next presence poll."""
        if self._presence_poll_cancel:
            self._presence_poll_cancel()
        self._presence_poll_cancel = async_call_later(
            self.hass, PRESENCE_POLL_INTERVAL, self._presence_poll_callback
        )

    async def _presence_poll_callback(self, _now) -> None:
        """Poll the underbed light state for presence detection."""
        async with self._ble_lock:
            try:
                self._require_device()
                device = self._get_device()
                result = await self.bed.async_read_underbed_light(device)
            except UpdateFailed:
                _LOGGER.debug("Presence poll skipped: device not available")
                result = None

        if result is not None:
            is_on, brightness = result
            self._process_presence_reading(is_on, brightness)

        self._schedule_presence_poll()

    def _process_presence_reading(self, is_on: bool, brightness: int) -> None:
        """Process a light reading and update presence state with debouncing.

        Auto-light proxy logic:
        - Light ON at brightness=10 → auto-light triggered → occupied (strong signal)
        - Light OFF → likely empty, but could be manual off → weak signal (needs debounce)
        - Light ON at other brightness → manual toggle → ignore
        """
        if is_on and brightness == PRESENCE_AUTO_LIGHT_BRIGHTNESS:
            # Strong signal: auto-light on = occupied. Fast response (1 read).
            self._update_presence(True, debounce=1)
        elif is_on:
            # Manual light toggle — don't change presence state.
            _LOGGER.debug(
                "Presence: manual light on (brightness=%d), ignoring", brightness
            )
        else:
            # Light off — weak signal for empty. Needs debounce to avoid
            # false negatives from manual light toggles.
            self._update_presence(False, debounce=PRESENCE_DEBOUNCE_COUNT)

    def _update_presence(self, new_state: bool, debounce: int) -> None:
        """Update presence state with debouncing."""
        if self._presence_state == new_state:
            self._presence_pending_state = None
            self._presence_debounce_count = 0
            return

        if self._presence_pending_state != new_state:
            self._presence_pending_state = new_state
            self._presence_debounce_count = 1
        else:
            self._presence_debounce_count += 1

        if self._presence_debounce_count >= debounce:
            _LOGGER.debug(
                "Presence state change: %s → %s (debounce=%d/%d)",
                self._presence_state,
                new_state,
                self._presence_debounce_count,
                debounce,
            )
            self._presence_state = new_state
            self._presence_pending_state = None
            self._presence_debounce_count = 0
            self.async_update_listeners()

    # --- End presence detection ---

    async def _async_update_data(self) -> BedStatus:
        """Full status fetch from the bed."""
        async with self._ble_lock:
            self._require_device()
            device = self._get_device()

            _LOGGER.debug("Full poll from %s", self.address)
            status = await self.bed.async_connect_and_read(device)
            if status is None:
                raise UpdateFailed("Failed to read bed status")

            return status

    async def async_run_diagnostics(self) -> dict[str, list[str]]:
        """Run presence diagnostics and return raw responses.

        Tests various MCR function codes that might contain occupancy data.
        Results are logged and returned as a dict of test name to hex responses.
        """
        async with self._ble_lock:
            self._require_device()
            device = self._get_device()
            _LOGGER.info("=== Starting presence diagnostics for %s ===", self.address)
            results = await self.bed.async_run_presence_diagnostics(device)
            _LOGGER.info("=== Diagnostic results for %s ===", self.address)
            for name, responses in results.items():
                _LOGGER.info("  %s: %s", name, responses)
            _LOGGER.info("=== End diagnostics ===")
            return results

    async def async_monitor_presence(
        self, duration_seconds: int = 300, interval_seconds: float = 5.0
    ) -> list[dict[str, str]]:
        """Continuously monitor presence functions for changes over time."""
        async with self._ble_lock:
            self._require_device()
            device = self._get_device()
            return await self.bed.async_monitor_presence(
                device, duration_seconds, interval_seconds
            )

    async def async_set_sleep_number(self, side: int, value: int) -> None:
        """Set sleep number, update optimistically, and start fast polling."""
        async with self._ble_lock:
            self._require_device()
            device = self._get_device()

            success = await self.bed.async_set_sleep_number(device, side, value)
            if not success:
                raise UpdateFailed("Failed to set sleep number")

        if self.data:
            if side == 0:
                self.data.left_sleep_number = value
            else:
                self.data.right_sleep_number = value
            self.async_set_updated_data(self.data)

        self._start_fast_polling()

    async def async_set_preset(self, preset: int, side: int | None = None) -> None:
        """Set foundation preset."""
        async with self._ble_lock:
            self._require_device()
            device = self._get_device()

            success = await self.bed.async_set_preset(device, preset, side)
            if not success:
                raise UpdateFailed("Failed to set preset")

        self._start_fast_polling()

    async def async_set_underbed_light(self, on: bool) -> None:
        """Turn underbed light on or off."""
        async with self._ble_lock:
            self._require_device()
            device = self._get_device()

            success = await self.bed.async_set_underbed_light(device, on)
            if not success:
                raise UpdateFailed("Failed to set underbed light")

    async def async_set_foundation_position(
        self, side: int, head: int | None, foot: int | None
    ) -> None:
        """Set foundation position and refresh. Pass None to leave an axis unchanged."""
        async with self._ble_lock:
            self._require_device()
            device = self._get_device()

            success = await self.bed.async_set_foundation_position(
                device, side, head, foot
            )
            if not success:
                raise UpdateFailed("Failed to set foundation position")

        self._start_fast_polling()

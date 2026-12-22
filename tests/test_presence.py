"""Tests for Sleep Number BLE presence detection logic."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from custom_components.sleepnumber_ble.const import (
    PRESENCE_AUTO_LIGHT_BRIGHTNESS,
    PRESENCE_DEBOUNCE_COUNT,
)
from custom_components.sleepnumber_ble.coordinator import SleepNumberBLECoordinator


@pytest.fixture
def coordinator() -> SleepNumberBLECoordinator:
    """Create a coordinator with presence detection enabled."""
    hass = MagicMock()
    coord = SleepNumberBLECoordinator(
        hass, "AA:BB:CC:DD:EE:FF", presence_detection=True
    )
    return coord


def test_presence_initial_state(coordinator: SleepNumberBLECoordinator) -> None:
    """Test that presence state starts as None (unknown)."""
    assert coordinator.presence_state is None
    assert coordinator.presence_enabled is True


def test_presence_disabled_by_default() -> None:
    """Test that presence detection is disabled by default."""
    hass = MagicMock()
    coord = SleepNumberBLECoordinator(hass, "AA:BB:CC:DD:EE:FF")
    assert coord.presence_enabled is False
    assert coord.presence_state is None


def test_auto_light_on_immediate_occupied(
    coordinator: SleepNumberBLECoordinator,
) -> None:
    """Test that auto-light on (brightness=10) immediately sets occupied."""
    coordinator._process_presence_reading(True, PRESENCE_AUTO_LIGHT_BRIGHTNESS)
    assert coordinator.presence_state is True


def test_manual_light_on_ignored(coordinator: SleepNumberBLECoordinator) -> None:
    """Test that manual light on (brightness!=10) is ignored."""
    # First set occupied via auto-light
    coordinator._process_presence_reading(True, PRESENCE_AUTO_LIGHT_BRIGHTNESS)
    assert coordinator.presence_state is True

    # Manual light on at different brightness should not change state
    coordinator._process_presence_reading(True, 50)
    assert coordinator.presence_state is True

    coordinator._process_presence_reading(True, 1)
    assert coordinator.presence_state is True


def test_light_off_requires_debounce(coordinator: SleepNumberBLECoordinator) -> None:
    """Test that light off requires multiple consecutive reads to set empty."""
    # First set occupied
    coordinator._process_presence_reading(True, PRESENCE_AUTO_LIGHT_BRIGHTNESS)
    assert coordinator.presence_state is True

    # First light off read — should not change state yet
    coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is True

    # Second light off read — still not enough
    coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is True

    # Third light off read — should now change to empty
    coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is False


def test_debounce_resets_on_state_match(
    coordinator: SleepNumberBLECoordinator,
) -> None:
    """Test that debounce counter resets when reading matches current state."""
    # Set occupied
    coordinator._process_presence_reading(True, PRESENCE_AUTO_LIGHT_BRIGHTNESS)
    assert coordinator.presence_state is True

    # Two light off reads (building up debounce)
    coordinator._process_presence_reading(False, 0)
    coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is True

    # Auto-light on again — should reset debounce and stay occupied
    coordinator._process_presence_reading(True, PRESENCE_AUTO_LIGHT_BRIGHTNESS)
    assert coordinator.presence_state is True

    # Now light off again — debounce should start fresh
    coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is True
    coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is True
    coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is False


def test_debounce_resets_on_pending_state_change(
    coordinator: SleepNumberBLECoordinator,
) -> None:
    """Test that debounce counter resets when pending state changes."""
    # Set occupied
    coordinator._process_presence_reading(True, PRESENCE_AUTO_LIGHT_BRIGHTNESS)
    assert coordinator.presence_state is True

    # Two light off reads
    coordinator._process_presence_reading(False, 0)
    coordinator._process_presence_reading(False, 0)

    # Manual light on (ignored, but shouldn't reset debounce for "off" pending)
    coordinator._process_presence_reading(True, 50)

    # Third light off — should complete the debounce
    coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is False


def test_occupied_to_empty_to_occupied_cycle(
    coordinator: SleepNumberBLECoordinator,
) -> None:
    """Test a full occupancy cycle."""
    # Initially unknown
    assert coordinator.presence_state is None

    # Someone gets in bed — auto-light turns on
    coordinator._process_presence_reading(True, PRESENCE_AUTO_LIGHT_BRIGHTNESS)
    assert coordinator.presence_state is True

    # Someone gets out — light turns off (needs debounce)
    for _ in range(PRESENCE_DEBOUNCE_COUNT):
        coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is False

    # Someone gets back in — auto-light on again (immediate)
    coordinator._process_presence_reading(True, PRESENCE_AUTO_LIGHT_BRIGHTNESS)
    assert coordinator.presence_state is True


def test_manual_toggle_while_occupied_keeps_state(
    coordinator: SleepNumberBLECoordinator,
) -> None:
    """Test that manual light toggles while occupied don't cause false empty."""
    # Set occupied
    coordinator._process_presence_reading(True, PRESENCE_AUTO_LIGHT_BRIGHTNESS)
    assert coordinator.presence_state is True

    # User manually turns light on at different brightness
    coordinator._process_presence_reading(True, 80)
    assert coordinator.presence_state is True

    # User manually turns light off — this starts the debounce for "empty"
    # but it takes PRESENCE_DEBOUNCE_COUNT reads to confirm
    coordinator._process_presence_reading(False, 0)
    assert coordinator.presence_state is True  # Not yet

    # User manually turns light back on at custom brightness — ignored
    coordinator._process_presence_reading(True, 80)
    assert coordinator.presence_state is True

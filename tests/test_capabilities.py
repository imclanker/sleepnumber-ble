"""Tests for Sleep Number BLE hardware capability detection."""

from __future__ import annotations

import pytest

from custom_components.sleepnumber_ble.const import (
    NODE_DEVICE_MGMT,
    NODE_FOUNDATION,
    NODE_PUMP,
    NODE_UNKNOWN_51,
)
from custom_components.sleepnumber_ble.protocol import SleepNumberBed


def test_has_foundation_defaults_true_when_unknown() -> None:
    """Test that has_foundation defaults to True before node list is read."""
    bed = SleepNumberBed("AA:BB:CC:DD:EE:FF")
    assert bed.node_list is None
    assert bed.has_foundation is True
    assert bed.has_underbed_light is True


def test_has_foundation_with_foundation_node() -> None:
    """Test has_foundation returns True when foundation node is present."""
    bed = SleepNumberBed("AA:BB:CC:DD:EE:FF")
    bed._node_list = [NODE_DEVICE_MGMT, NODE_PUMP, NODE_UNKNOWN_51, NODE_FOUNDATION]
    assert bed.has_foundation is True
    assert bed.has_underbed_light is True


def test_has_foundation_without_foundation_node() -> None:
    """Test has_foundation returns False for pump-only beds."""
    bed = SleepNumberBed("AA:BB:CC:DD:EE:FF")
    bed._node_list = [NODE_DEVICE_MGMT, NODE_PUMP, NODE_UNKNOWN_51]
    assert bed.has_foundation is False
    assert bed.has_underbed_light is False


def test_has_foundation_empty_node_list() -> None:
    """Test has_foundation returns False for empty node list."""
    bed = SleepNumberBed("AA:BB:CC:DD:EE:FF")
    bed._node_list = []
    assert bed.has_foundation is False
    assert bed.has_underbed_light is False


def test_node_list_property() -> None:
    """Test node_list property returns the stored list."""
    bed = SleepNumberBed("AA:BB:CC:DD:EE:FF")
    assert bed.node_list is None
    bed._node_list = [NODE_DEVICE_MGMT, NODE_PUMP, NODE_UNKNOWN_51]
    assert bed.node_list == [NODE_DEVICE_MGMT, NODE_PUMP, NODE_UNKNOWN_51]

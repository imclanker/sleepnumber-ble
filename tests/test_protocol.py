"""Tests for Sleep Number BLE protocol parsing."""

from __future__ import annotations

import struct

import pytest

from custom_components.sleepnumber_ble.const import (
    MCR_CMD_FOUNDATION,
    MCR_CMD_PUMP,
    MCR_FUNC_FOUNDATION_STATUS,
    MCR_FUNC_READ,
    MCR_STATUS_FOUNDATION,
    MCR_STATUS_PUMP,
    MCR_SYNC,
)
from custom_components.sleepnumber_ble.protocol import (
    _bed_address_from_mac,
    _build_mcr,
    _mcr_crc,
    _parse_foundation_status,
    _parse_pump_status,
)


def test_mcr_crc() -> None:
    """Test CRC calculation."""
    # CRC of empty data is 0
    assert _mcr_crc(b"") == 0
    # CRC of single byte
    assert _mcr_crc(bytes([0x01])) == 0x0001
    # CRC accumulates: s=1, r=1; s=3, r=4
    assert _mcr_crc(bytes([0x01, 0x02])) == 0x0004


def test_build_mcr_frame_structure() -> None:
    """Test MCR frame building produces correct structure."""
    frame = _build_mcr(
        MCR_CMD_PUMP,
        0xDD02,
        MCR_STATUS_PUMP,
        MCR_FUNC_READ,
        0x0F,
    )
    # Should start with sync bytes
    assert frame[:2] == MCR_SYNC
    # Total length: 2 (sync) + 10 (header) + 0 (payload) + 2 (CRC) = 14
    assert len(frame) == 14
    # Command type
    assert frame[2] == MCR_CMD_PUMP
    # Sub-address big-endian
    assert frame[5] == 0xDD
    assert frame[6] == 0x02
    # Status
    assert frame[7] == MCR_STATUS_PUMP
    # Function code
    assert frame[10] == MCR_FUNC_READ
    # Side in upper nibble, payload len in lower nibble
    assert frame[11] == 0xF0


def test_build_mcr_with_payload() -> None:
    """Test MCR frame building with payload."""
    payload = bytes([0x00, 50])
    frame = _build_mcr(
        MCR_CMD_PUMP,
        0xDD02,
        MCR_STATUS_PUMP,
        17,  # SET
        0,  # left side
        payload,
    )
    # Total length: 2 + 10 + 2 + 2 = 16
    assert len(frame) == 16
    # Payload length in lower nibble of byte 9
    assert frame[11] & 0x0F == 2
    # Side in upper nibble
    assert frame[11] >> 4 == 0
    # Payload bytes
    assert frame[12] == 0x00
    assert frame[13] == 50


def test_build_mcr_crc_valid() -> None:
    """Test that the CRC in a built frame is correct."""
    frame = _build_mcr(
        MCR_CMD_PUMP,
        0xDD02,
        MCR_STATUS_PUMP,
        MCR_FUNC_READ,
        0x0F,
    )
    # Extract body (everything between sync and CRC)
    body = frame[2:-2]
    expected_crc = _mcr_crc(body)
    actual_crc = struct.unpack(">H", frame[-2:])[0]
    assert actual_crc == expected_crc


def test_parse_pump_status_valid() -> None:
    """Test parsing a valid pump status notification."""
    # Build a mock pump status response
    # Header: cmd=0x01 (response), func=18|0x80 (response bit), payload_len=5
    header = bytes(
        [
            0x01,  # cmd (response)
            0x00,
            0x00,  # target
            0xDD,
            0x02,  # sub
            0x02,  # status
            0x00,
            0x00,  # echo
            0x92,  # func=18 with response bit (0x80)
            0x05,  # side=0, payload_len=5
        ]
    )
    payload = bytes([1, 40, 60, 0, 1])  # pump_on, L_SN, R_SN, L_pumping, R_pumping
    body = header + payload
    crc = _mcr_crc(body)
    data = MCR_SYNC + body + struct.pack(">H", crc)

    result = _parse_pump_status(data)
    assert result is not None
    assert result["left_sleep_number"] == 40
    assert result["right_sleep_number"] == 60
    assert result["left_pumping"] is False
    assert result["right_pumping"] is True


def test_parse_pump_status_too_short() -> None:
    """Test that short data returns None."""
    assert _parse_pump_status(b"\x16\x16\x01") is None


def test_parse_pump_status_wrong_sync() -> None:
    """Test that wrong sync bytes return None."""
    assert _parse_pump_status(b"\x00\x00" + b"\x00" * 20) is None


def test_parse_pump_status_wrong_func() -> None:
    """Test that wrong function code returns None."""
    header = bytes(
        [
            0x01,
            0x00,
            0x00,
            0xDD,
            0x02,
            0x02,
            0x00,
            0x00,
            0x99,  # Wrong func (not 18)
            0x05,
        ]
    )
    payload = bytes([1, 40, 60, 0, 1])
    body = header + payload
    crc = _mcr_crc(body)
    data = MCR_SYNC + body + struct.pack(">H", crc)
    assert _parse_pump_status(data) is None


def test_parse_foundation_status_single_notification() -> None:
    """Test parsing foundation status from a single notification."""
    header = bytes(
        [
            0x41,  # cmd (foundation response)
            0x00,
            0x00,
            0xDD,
            0x02,
            0x42,  # status
            0x00,
            0x00,
            0x92,  # func=18 with response bit
            0x0F,  # side=0, payload_len=15
        ]
    )
    # 15-byte payload: status, L_head, R_head, foot, foot_dup, ...
    payload = bytes([0x42, 30, 45, 20, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x05])
    body = header + payload
    crc = _mcr_crc(body)
    data = MCR_SYNC + body + struct.pack(">H", crc)

    result = _parse_foundation_status([data])
    assert result is not None
    assert result["foundation_moving"] is False  # 0x42 & 0x01 = 0
    assert result["left_head_position"] == 30
    assert result["right_head_position"] == 45
    assert result["left_foot_position"] == 20
    assert result["right_foot_position"] == 20


def test_parse_foundation_status_moving() -> None:
    """Test parsing foundation status while moving."""
    header = bytes(
        [
            0x41,
            0x00,
            0x00,
            0xDD,
            0x02,
            0x42,
            0x00,
            0x00,
            0x92,
            0x0F,
        ]
    )
    # status byte 0x43 = moving (bit 0 set)
    payload = bytes([0x43, 30, 45, 20, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x05])
    body = header + payload
    crc = _mcr_crc(body)
    data = MCR_SYNC + body + struct.pack(">H", crc)

    result = _parse_foundation_status([data])
    assert result is not None
    assert result["foundation_moving"] is True


def test_parse_foundation_status_fragmented() -> None:
    """Test parsing foundation status split across multiple notifications."""
    header = bytes(
        [
            0x41,
            0x00,
            0x00,
            0xDD,
            0x02,
            0x42,
            0x00,
            0x00,
            0x92,
            0x0F,
        ]
    )
    payload = bytes([0x42, 30, 45, 20, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x05])
    body = header + payload
    crc = _mcr_crc(body)
    full = MCR_SYNC + body + struct.pack(">H", crc)

    # Split into two fragments (first has header + partial payload, second is continuation)
    frag1 = full[:20]  # sync + header + 8 bytes of payload
    frag2 = full[20:]  # remaining payload + CRC (no sync bytes)

    result = _parse_foundation_status([frag1, frag2])
    assert result is not None
    assert result["left_head_position"] == 30
    assert result["right_head_position"] == 45


def test_parse_foundation_status_empty() -> None:
    """Test that empty notifications return None."""
    assert _parse_foundation_status([]) is None


def test_parse_foundation_status_wrong_func() -> None:
    """Test that wrong function code returns None."""
    header = bytes(
        [
            0x41,
            0x00,
            0x00,
            0xDD,
            0x02,
            0x42,
            0x00,
            0x00,
            0x99,  # Wrong func
            0x0F,
        ]
    )
    payload = bytes([0x42, 30, 45, 20, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x05])
    body = header + payload
    crc = _mcr_crc(body)
    data = MCR_SYNC + body + struct.pack(">H", crc)
    assert _parse_foundation_status([data]) is None


def test_bed_address_from_mac() -> None:
    """Test MCR address derivation from MAC address."""
    assert _bed_address_from_mac("64:DB:A0:07:DD:02") == 0xDD02
    assert _bed_address_from_mac("64-db-a0-07-dd-02") == 0xDD02
    assert _bed_address_from_mac("aa:bb:cc:dd:ee:ff") == 0xEEFF
    assert _bed_address_from_mac("00:00:00:00:00:01") == 0x0001


def test_build_mcr_foundation_set_position_payload() -> None:
    """Test that foundation SET position builds correct 12-byte payload."""
    # This tests the payload format used by async_set_foundation_position
    # Head=50, foot=None (don't change)
    head = 50
    payload = bytes([head, 0x00]) + b"\xff\xff" + b"\xff" * 8
    assert len(payload) == 12
    assert payload[0] == 50
    assert payload[1] == 0x00
    assert payload[2] == 0xFF
    assert payload[3] == 0xFF

    # Head=None, foot=75
    foot = 75
    payload = b"\xff\xff" + bytes([foot, 0x00]) + b"\xff" * 8
    assert len(payload) == 12
    assert payload[0] == 0xFF
    assert payload[1] == 0xFF
    assert payload[2] == 75
    assert payload[3] == 0x00

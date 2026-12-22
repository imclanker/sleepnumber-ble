"""Tests for Sleep Number BLE connection retry logic."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bleak.exc import BleakError

from custom_components.sleepnumber_ble.protocol import SleepNumberBed

pytestmark = pytest.mark.asyncio


@pytest.fixture
def bed() -> SleepNumberBed:
    """Create a SleepNumberBed instance."""
    return SleepNumberBed("AA:BB:CC:DD:EE:FF")


async def test_send_retries_on_ensure_connected_failure(
    bed: SleepNumberBed,
) -> None:
    """Test that _send retries when _ensure_connected fails on first attempt."""
    mock_device = MagicMock()
    mock_client = MagicMock()

    with (
        patch.object(
            bed,
            "_ensure_connected",
            new=AsyncMock(side_effect=[BleakError("start_notify failed"), mock_client]),
        ) as mock_ensure,
        patch.object(
            bed, "_send_raw", new=AsyncMock(return_value=[b"\x16\x16response"])
        ) as mock_send_raw,
        patch.object(bed, "async_disconnect", new=AsyncMock()) as mock_disconnect,
    ):
        result = await bed._send(mock_device, b"\x16\x16test")

        assert result == [b"\x16\x16response"]
        assert mock_ensure.call_count == 2
        mock_disconnect.assert_called_once()
        mock_send_raw.assert_called_once_with(mock_client, b"\x16\x16test", 10.0)


async def test_send_raises_after_retry_exhausted(bed: SleepNumberBed) -> None:
    """Test that _send raises after both attempts fail."""
    mock_device = MagicMock()

    with (
        patch.object(
            bed,
            "_ensure_connected",
            new=AsyncMock(side_effect=BleakError("connection failed")),
        ) as mock_ensure,
        patch.object(bed, "async_disconnect", new=AsyncMock()),
    ):
        with pytest.raises(BleakError, match="connection failed"):
            await bed._send(mock_device, b"\x16\x16test")

        assert mock_ensure.call_count == 2


async def test_send_retries_on_send_raw_failure(bed: SleepNumberBed) -> None:
    """Test that _send retries when _send_raw fails on first attempt."""
    mock_device = MagicMock()
    mock_client = MagicMock()

    with (
        patch.object(
            bed, "_ensure_connected", new=AsyncMock(return_value=mock_client)
        ) as mock_ensure,
        patch.object(
            bed,
            "_send_raw",
            new=AsyncMock(
                side_effect=[BleakError("write failed"), [b"\x16\x16response"]]
            ),
        ) as mock_send_raw,
        patch.object(bed, "async_disconnect", new=AsyncMock()) as mock_disconnect,
    ):
        result = await bed._send(mock_device, b"\x16\x16test")

        assert result == [b"\x16\x16response"]
        assert mock_ensure.call_count == 2
        assert mock_send_raw.call_count == 2
        mock_disconnect.assert_called_once()


async def test_send_succeeds_first_try(bed: SleepNumberBed) -> None:
    """Test that _send succeeds without retry when everything works."""
    mock_device = MagicMock()
    mock_client = MagicMock()

    with (
        patch.object(
            bed, "_ensure_connected", new=AsyncMock(return_value=mock_client)
        ) as mock_ensure,
        patch.object(
            bed, "_send_raw", new=AsyncMock(return_value=[b"\x16\x16response"])
        ) as mock_send_raw,
        patch.object(bed, "async_disconnect", new=AsyncMock()) as mock_disconnect,
    ):
        result = await bed._send(mock_device, b"\x16\x16test")

        assert result == [b"\x16\x16response"]
        assert mock_ensure.call_count == 1
        assert mock_send_raw.call_count == 1
        mock_disconnect.assert_not_called()

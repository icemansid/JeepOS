"""Independent OBD-II adapter and ECU connectivity verification."""

import logging
from typing import Optional

import obd
from obd.decoders import BitArray


logger = logging.getLogger(__name__)


ADAPTER_CONNECTED_STATES = (
    obd.OBDStatus.ELM_CONNECTED,
    obd.OBDStatus.OBD_CONNECTED,
    obd.OBDStatus.CAR_CONNECTED,
)


def adapter_connected(connection) -> bool:
    """Return whether the library reports adapter connectivity."""

    if connection is None:
        return False

    try:
        return connection.status() in ADAPTER_CONNECTED_STATES

    except Exception:
        logger.debug(
            "Unable to determine adapter status",
            exc_info=True,
        )
        return False


def verify_ecu(connection) -> Optional[BitArray]:
    """Verify ECU communication using Mode 01 PID 00.

    Return the verified 32-bit PID capability bitmap,
    or None if ECU communication cannot be confirmed.

    This function must only be called by the current
    owner of the serial connection.
    """

    if not adapter_connected(connection):
        return None

    try:
        if connection.status() != obd.OBDStatus.CAR_CONNECTED:
            return None

        # Clone the command so the library does not pad
        # or truncate the response before validation.
        command = obd.commands.PIDS_A.clone()
        command.bytes = 0

        response = connection.query(command)

        if response is None or response.is_null():
            return None

        if response.command != command:
            return None

        bitmap = response.value

        if not isinstance(bitmap, BitArray):
            return None

        if len(bitmap) != 32:
            return None

        if not response.messages:
            return None

        # The PID decoder uses the first applicable message.
        payload = bytes(response.messages[0].data)

        if len(payload) != 6:
            return None

        if payload[:2] != b"\x41\x00":
            return None

        expected = BitArray(payload[2:])

        if str(bitmap) != str(expected):
            return None

        if connection.status() != obd.OBDStatus.CAR_CONNECTED:
            return None

        return bitmap

    except Exception:
        logger.debug(
            "ECU verification failed",
            exc_info=True,
        )
        return None

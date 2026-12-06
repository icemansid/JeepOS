"""Sensor capabilities derived from verified ECU discovery."""

import logging

import obd

from obd.decoders import BitArray

from src.obd.sensors import SENSORS


logger = logging.getLogger(__name__)


def discover_sensor_capabilities(
    connection,
    bitmap: BitArray,
    configs=None,
) -> dict[str, bool]:
    """Resolve configured sensors using a verified PID bitmap.

    Only configured Mode 01 commands within PID 01-20
    are reconciled against the first capability bitmap.

    Adapter voltage is independent of ECU capability.
    No diagnostic requests are issued by this function.
    """

    if (
        not isinstance(bitmap, BitArray)
        or len(bitmap) != 32
        or bitmap.num_set() == 0
    ):
        raise ValueError("Invalid ECU capability bitmap")

    capabilities = {}

    configured = SENSORS if configs is None else configs

    for name, config in configured.items():
        command = obd.commands[config.command]

        library_supported = connection.supports(
            command
        )

        if name == "battery_voltage":
            supported = True

        elif (
            command.mode == 1
            and command.pid is not None
            and 1 <= command.pid <= 32
        ):
            supported = bitmap[command.pid - 1]

        else:
            raise ValueError(
                f"Sensor outside verified PID range: {name}"
            )

        if supported != library_supported:
            logger.debug(
                "Reconciling sensor capability: %s "
                "library=%s verified=%s",
                name,
                library_supported,
                supported,
            )

            if supported:
                connection.supported_commands.add(
                    command
                )
            else:
                connection.supported_commands.discard(
                    command
                )

        capabilities[name] = supported

    return capabilities

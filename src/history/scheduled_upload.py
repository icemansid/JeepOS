"""Noninteractive, scheduled historical MQTT delivery."""

import argparse
import json
import logging
import os
import stat

from pathlib import Path

from src.history.delivery import DeliveryQueue

from src.history.mqtt_transport import (
    MQTTTransport,
    TransportError,
    history_topics,
)

from src.history.uploader import upload_pending


logger = logging.getLogger(__name__)


class ConfigurationError(ValueError):
    """Invalid or insecure scheduled upload configuration."""


def load_configuration(path):

    path = Path(path).expanduser()

    descriptor = os.open(
        path,
        os.O_RDONLY
        | os.O_NOFOLLOW
        | os.O_NONBLOCK,
    )

    with os.fdopen(
        descriptor,
        "r",
        encoding="utf-8",
    ) as configuration:

        information = os.fstat(
            configuration.fileno()
        )

        if (
            not stat.S_ISREG(information.st_mode)
            or information.st_uid != os.getuid()
            or stat.S_IMODE(information.st_mode) != 0o600
        ):

            raise ConfigurationError(
                "Configuration must be owned by the "
                "service user with mode 0600"
            )

        if information.st_size > 16384:

            raise ConfigurationError(
                "Configuration exceeds size limit"
            )

        data = json.load(configuration)

    if not isinstance(data, dict):

        raise ConfigurationError(
            "Configuration must be a JSON object"
        )

    required = {
        "host",
        "source",
        "database",
        "username",
        "password",
    }

    optional = {
        "device",
        "port",
        "allow_insecure",
        "timeout",
        "max_batches",
    }

    if not required <= data.keys():

        raise ConfigurationError(
            "Missing required configuration fields"
        )

    if set(data) - required - optional:

        raise ConfigurationError(
            "Unknown configuration fields"
        )

    for name in required:

        if (
            not isinstance(data[name], str)
            or not data[name].strip()
        ):

            raise ConfigurationError(
                f"Invalid configuration field: {name}"
            )

    if data["source"] not in {
        "obd", "simulator", "mock"
    }:

        raise ConfigurationError(
            "Invalid telemetry source"
        )

    data.setdefault("device", "wrangler")
    data.setdefault("allow_insecure", False)
    data.setdefault("timeout", 15.0)
    data.setdefault("max_batches", 10)

    if type(data["allow_insecure"]) is not bool:

        raise ConfigurationError(
            "Invalid encryption configuration"
        )

    data.setdefault(
        "port",
        1883 if data["allow_insecure"] else 8883,
    )

    if (
        type(data["port"]) is not int
        or not 1 <= data["port"] <= 65535
    ):

        raise ConfigurationError(
            "Invalid MQTT port"
        )

    if (
        type(data["timeout"]) not in (int, float)
        or not 0 < data["timeout"] <= 20
    ):

        raise ConfigurationError(
            "Invalid MQTT timeout"
        )

    if (
        type(data["max_batches"]) is not int
        or not 1 <= data["max_batches"] <= 10
    ):

        raise ConfigurationError(
            "Invalid maximum batch count"
        )

    history_topics(
        data["device"],
        data["source"],
    )

    database = Path(
        data["database"]
    ).expanduser()

    if not database.is_absolute():

        raise ConfigurationError(
            "Database path must be absolute"
        )

    data["database"] = database

    return data


def run(configuration):

    database = configuration["database"]

    if not database.exists():

        logger.info(
            "Historical database is not yet available"
        )

        return 0

    queue = DeliveryQueue(
        database,
        source=configuration["source"],
    )

    before = queue.statistics()

    if before["pending"] == 0:

        logger.info(
            "No historical observations awaiting delivery"
        )

        return 0

    logger.info(
        "Historical observations awaiting delivery: %d",
        before["pending"],
    )

    transport = MQTTTransport(
        host=configuration["host"],
        port=configuration["port"],
        device=configuration["device"],
        source=configuration["source"],
        username=configuration["username"],
        password=configuration["password"],
        tls=not configuration["allow_insecure"],
        allow_insecure=configuration["allow_insecure"],
        timeout=configuration["timeout"],
    )

    result = upload_pending(
        queue,
        transport,
        max_batches=configuration["max_batches"],
    )

    logger.info(
        "Historical delivery: batches=%d "
        "acknowledged=%d bytes=%d",
        result.batches,
        result.acknowledged,
        result.payload_bytes,
    )

    logger.info(
        "Remaining historical observations: %d",
        queue.statistics()["pending"],
    )

    return 0


def main(argv=None):

    parser = argparse.ArgumentParser(
        description="Scheduled JeepOS historical uploader"
    )

    parser.add_argument(
        "--config",
        required=True,
        type=Path,
    )

    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    try:

        configuration = load_configuration(
            args.config
        )

        return run(configuration)

    except TransportError:

        logger.warning(
            "Historical delivery unavailable; "
            "records retained for retry"
        )

        return 75

    except KeyboardInterrupt:

        return 130

    except Exception as error:

        logger.error(
            "Scheduled historical upload failed: %s",
            type(error).__name__,
        )

        return 1


if __name__ == "__main__":

    raise SystemExit(main())

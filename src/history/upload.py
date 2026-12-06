"""Independent command-line historical MQTT uploader."""

import argparse
import getpass
import json
import logging

from pathlib import Path

from src.history.delivery import DeliveryQueue
from src.history.mqtt_transport import MQTTTransport
from src.history.runtime import default_database_path
from src.history.uploader import upload_pending


logger = logging.getLogger(__name__)


def parse_arguments(argv=None):

    parser = argparse.ArgumentParser(
        description="JeepOS historical MQTT uploader"
    )

    parser.add_argument(
        "--source",
        required=True,
        choices=("obd", "simulator", "mock"),
    )

    parser.add_argument(
        "--database",
        type=Path,
    )

    parser.add_argument(
        "--device",
        default="wrangler",
    )

    parser.add_argument("--host")

    parser.add_argument(
        "--port",
        type=int,
    )

    parser.add_argument("--username")

    parser.add_argument(
        "--allow-insecure",
        action="store_true",
        help="Explicitly permit MQTT without TLS",
    )

    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
    )

    parser.add_argument(
        "--max-batches",
        type=int,
        default=100,
    )

    parser.add_argument(
        "--status",
        action="store_true",
        help="Display local queue status without connecting",
    )

    args = parser.parse_args(argv)

    if not args.status and not args.host:
        parser.error("--host is required for upload")

    if args.port is not None:

        if not 1 <= args.port <= 65535:
            parser.error("Invalid MQTT port")

    if not 0 < args.timeout <= 120:
        parser.error("Invalid MQTT timeout")

    if not 1 <= args.max_batches <= 1000:
        parser.error("Invalid maximum batch count")

    if args.port is None:

        args.port = (
            1883
            if args.allow_insecure
            else 8883
        )

    if args.database is None:

        args.database = default_database_path(
            args.source
        )

    args.database = (
        args.database
        .expanduser()
        .absolute()
    )

    return args


def run(args):

    if not args.database.is_file():

        print("Historical database does not exist.")

        return 1

    queue = DeliveryQueue(
        args.database,
        source=args.source,
    )

    before = queue.statistics()

    print("Historical source:", args.source)

    print(
        "Queue status:",
        json.dumps(before, sort_keys=True),
    )

    if args.status:
        return 0

    if before["pending"] == 0:

        print("No observations awaiting delivery.")

        return 0

    password = None

    if args.username:

        password = getpass.getpass(
            "MQTT password: "
        )

    transport = MQTTTransport(
        host=args.host,
        port=args.port,
        device=args.device,
        source=args.source,
        username=args.username,
        password=password,
        tls=not args.allow_insecure,
        allow_insecure=args.allow_insecure,
        timeout=args.timeout,
    )

    result = upload_pending(
        queue,
        transport,
        max_batches=args.max_batches,
    )

    print("Uploaded batches:", result.batches)

    print(
        "Acknowledged observations:",
        result.acknowledged,
    )

    print(
        "Transferred bytes:",
        result.payload_bytes,
    )

    print(
        "Final queue:",
        json.dumps(
            queue.statistics(),
            sort_keys=True,
        ),
    )

    return 0


def main(argv=None):

    args = parse_arguments(argv)

    try:

        return run(args)

    except KeyboardInterrupt:

        print("Historical upload cancelled.")

        return 130

    except Exception as error:

        # Avoid logging credentials or telemetry.
        logger.error(
            "Historical upload incomplete: %s",
            type(error).__name__,
        )

        print(
            "Unacknowledged records remain queued."
        )

        return 1


if __name__ == "__main__":

    raise SystemExit(main())

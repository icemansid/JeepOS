"""Durable, duplicate-safe historical telemetry receiver."""

import json
import os
import sqlite3
import stat

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from src.history.delivery import (
    MAX_BATCH_BYTES,
    MAX_BATCH_RECORDS,
    SCHEMA_VERSION,
    VALID_SOURCES,
    build_batch,
    encode_json,
)

from src.history.mqtt_transport import history_topics


RECORD_FIELDS = {
    "record_id",
    "session_id",
    "boot_id",
    "observed_at",
    "monotonic_ns",
    "clock_quality",
    "source",
    "connection_state",
    "payload",
}


class ReceiverError(RuntimeError):
    """Historical batch could not be safely accepted."""


def reject_constant(value):
    raise ReceiverError("Nonfinite JSON value")


def unique_object(pairs):

    result = {}

    for key, value in pairs:

        if key in result:
            raise ReceiverError("Duplicate JSON key")

        result[key] = value

    return result


def validate_record(record, source):

    if not isinstance(record, dict):
        raise ReceiverError("Invalid record")

    if set(record) != RECORD_FIELDS:
        raise ReceiverError("Invalid record fields")

    for name in ("record_id", "session_id", "boot_id"):

        try:

            if not isinstance(record[name], str):
                raise ValueError(name)

            UUID(record[name])

        except (ValueError, TypeError):

            raise ReceiverError(
                f"Invalid {name}"
            ) from None

    try:

        timestamp = datetime.fromisoformat(
            record["observed_at"]
        )

        if timestamp.utcoffset() is None:
            raise ValueError("Missing timezone")

    except (ValueError, TypeError):

        raise ReceiverError(
            "Invalid observation timestamp"
        ) from None

    if (
        type(record["monotonic_ns"]) is not int
        or not 0 <= record["monotonic_ns"] < 2**63
    ):
        raise ReceiverError("Invalid monotonic timestamp")

    if record["clock_quality"] not in (
        "unverified", "ntp", "rtc"
    ):
        raise ReceiverError("Invalid clock quality")

    if record["source"] != source:
        raise ReceiverError("Record source mismatch")

    if (
        not isinstance(record["connection_state"], str)
        or not record["connection_state"]
        or len(record["connection_state"]) > 64
    ):
        raise ReceiverError("Invalid connection state")

    if not isinstance(record["payload"], dict):
        raise ReceiverError("Invalid telemetry payload")

    try:
        encode_json(record)

    except (ValueError, TypeError, RecursionError):

        raise ReceiverError(
            "Invalid record encoding"
        ) from None


def validate_batch(payload, source):

    if source not in VALID_SOURCES:
        raise ReceiverError("Invalid source")

    if (
        not isinstance(payload, bytes)
        or not 0 < len(payload) <= MAX_BATCH_BYTES
    ):
        raise ReceiverError("Invalid batch size")

    try:

        document = json.loads(
            payload,
            parse_constant=reject_constant,
            object_pairs_hook=unique_object,
        )

    except (ValueError, UnicodeError, RecursionError):

        raise ReceiverError(
            "Invalid batch JSON"
        ) from None

    if not isinstance(document, dict):
        raise ReceiverError("Invalid batch")

    if set(document) != {
        "schema_version", "batch_id", "source", "records"
    }:
        raise ReceiverError("Invalid batch fields")

    if (
        type(document["schema_version"]) is not int
        or document["schema_version"] != SCHEMA_VERSION
    ):
        raise ReceiverError("Unsupported batch schema")

    if document["source"] != source:
        raise ReceiverError("Batch source mismatch")

    records = document["records"]

    if (
        not isinstance(records, list)
        or not 1 <= len(records) <= MAX_BATCH_RECORDS
    ):
        raise ReceiverError("Invalid record count")

    for record in records:
        validate_record(record, source)

    batch = build_batch(source, records)

    if len(set(batch.record_ids)) != batch.count:
        raise ReceiverError("Duplicate record identifier")

    if batch.batch_id != document["batch_id"]:
        raise ReceiverError("Invalid batch identity")

    if batch.size > MAX_BATCH_BYTES:
        raise ReceiverError("Canonical batch too large")

    return batch, records


class HistoryReceiver:
    """Independent archive with atomic batch storage."""

    def __init__(self, path):

        self.path = Path(path).expanduser().absolute()

        self.path.parent.mkdir(
            parents=True,
            mode=0o700,
            exist_ok=True,
        )

        directory = self.path.parent.lstat()

        if (
            not stat.S_ISDIR(directory.st_mode)
            or directory.st_uid != os.getuid()
            or stat.S_IMODE(directory.st_mode) != 0o700
        ):
            raise ReceiverError(
                "Receiver directory must be private"
            )

        if not self.path.exists():

            descriptor = os.open(
                self.path,
                os.O_WRONLY
                | os.O_CREAT
                | os.O_EXCL
                | os.O_NOFOLLOW,
                0o600,
            )

            os.close(descriptor)

        information = self.path.lstat()

        if (
            not stat.S_ISREG(information.st_mode)
            or information.st_uid != os.getuid()
            or stat.S_IMODE(information.st_mode) != 0o600
        ):
            raise ReceiverError(
                "Receiver database must be private"
            )

        self._initialize()

    @contextmanager
    def _connection(self):

        with closing(
            sqlite3.connect(
                self.path.as_uri() + "?mode=rw",
                uri=True,
                timeout=10,
            )
        ) as connection:

            connection.execute(
                "PRAGMA synchronous = FULL"
            )

            yield connection

    def _initialize(self):

        with self._connection() as connection:

            version = connection.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            tables = {
                row[0]
                for row in connection.execute(
                    """
                    SELECT name FROM sqlite_master
                    WHERE type = 'table'
                    AND name NOT LIKE 'sqlite_%'
                    """
                )
            }

            if version == 1:

                if "received_records" not in tables:
                    raise ReceiverError(
                        "Not a receiver database"
                    )

                return

            if version != 0 or tables:
                raise ReceiverError(
                    "Unsupported receiver database"
                )

            connection.execute(
                "PRAGMA journal_mode = WAL"
            )

            with connection:

                connection.execute("BEGIN IMMEDIATE")

                connection.execute(
                    """
                    CREATE TABLE received_records (
                        device TEXT NOT NULL,
                        record_id TEXT NOT NULL,
                        source TEXT NOT NULL,
                        observed_at TEXT NOT NULL,
                        received_at TEXT NOT NULL,
                        record_json BLOB NOT NULL,
                        PRIMARY KEY (device, record_id)
                    )
                    """
                )

                connection.execute(
                    """
                    CREATE INDEX receiver_observation
                    ON received_records (
                        device, source, observed_at
                    )
                    """
                )

                connection.execute(
                    "PRAGMA user_version = 1"
                )

    def receive(self, *, device, source, payload):

        history_topics(device, source)

        batch, records = validate_batch(
            payload, source
        )

        received_at = datetime.now(
            timezone.utc
        ).isoformat()

        with self._connection() as connection:

            with connection:

                connection.execute("BEGIN IMMEDIATE")

                for record in records:

                    canonical = encode_json(record)

                    result = connection.execute(
                        """
                        INSERT INTO received_records (
                            device,
                            record_id,
                            source,
                            observed_at,
                            received_at,
                            record_json
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT (device, record_id)
                        DO NOTHING
                        """,
                        (
                            device,
                            record["record_id"],
                            source,
                            record["observed_at"],
                            received_at,
                            canonical,
                        ),
                    )

                    if result.rowcount == 0:

                        existing = connection.execute(
                            """
                            SELECT record_json
                            FROM received_records
                            WHERE device = ?
                            AND record_id = ?
                            """,
                            (
                                device,
                                record["record_id"],
                            ),
                        ).fetchone()

                        if (
                            existing is None
                            or existing[0] != canonical
                        ):
                            raise ReceiverError(
                                "Conflicting historical record"
                            )

        # The database transaction has committed.
        return {
            "schema_version": SCHEMA_VERSION,
            "batch_id": batch.batch_id,
            "record_ids": list(batch.record_ids),
            "status": "stored",
        }

    def count(self, *, device, source="obd"):

        with self._connection() as connection:

            return connection.execute(
                """
                SELECT COUNT(*)
                FROM received_records
                WHERE device = ? AND source = ?
                """,
                (device, source),
            ).fetchone()[0]

    def integrity_check(self):

        with self._connection() as connection:

            return connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

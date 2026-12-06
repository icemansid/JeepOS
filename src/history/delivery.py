"""Persistent historical delivery and acknowledgement tracking."""

import hashlib
import json
import sqlite3

from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = 1

MAX_BATCH_RECORDS = 100
MAX_BATCH_BYTES = 128 * 1024

VALID_SOURCES = {
    "obd",
    "simulator",
    "mock",
}


class DeliveryError(RuntimeError):
    """Invalid historical delivery operation."""


def encode_json(value):

    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


@dataclass(frozen=True)
class DeliveryBatch:

    batch_id: str
    source: str
    record_ids: tuple[str, ...]
    payload: bytes

    @property
    def count(self):

        return len(self.record_ids)

    @property
    def size(self):

        return len(self.payload)


def build_batch(source, records):

    record_ids = tuple(
        record["record_id"]
        for record in records
    )

    identity = {
        "schema_version": SCHEMA_VERSION,
        "source": source,
        "record_ids": record_ids,
    }

    batch_id = hashlib.sha256(
        encode_json(identity)
    ).hexdigest()

    payload = encode_json({
        "schema_version": SCHEMA_VERSION,
        "batch_id": batch_id,
        "source": source,
        "records": records,
    })

    return DeliveryBatch(
        batch_id=batch_id,
        source=source,
        record_ids=record_ids,
        payload=payload,
    )


class DeliveryQueue:
    """Track historical delivery without deleting observations."""

    def __init__(
        self,
        path,
        *,
        source="obd",
        max_records=MAX_BATCH_RECORDS,
        max_bytes=MAX_BATCH_BYTES,
    ):

        if source not in VALID_SOURCES:
            raise ValueError("Invalid delivery source")

        if (
            type(max_records) is not int
            or not 1 <= max_records <= MAX_BATCH_RECORDS
        ):
            raise ValueError("Invalid batch record limit")

        if (
            type(max_bytes) is not int
            or not 1 <= max_bytes <= MAX_BATCH_BYTES
        ):
            raise ValueError("Invalid batch byte limit")

        self.path = Path(path).expanduser().resolve()
        self.source = source
        self.max_records = max_records
        self.max_bytes = max_bytes

    @contextmanager
    def _connection(self):

        uri = self.path.as_uri() + "?mode=rw"

        with closing(
            sqlite3.connect(
                uri,
                uri=True,
                timeout=5,
            )
        ) as connection:

            connection.row_factory = sqlite3.Row

            connection.execute(
                "PRAGMA synchronous = FULL"
            )

            version = connection.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            if version != SCHEMA_VERSION:

                raise DeliveryError(
                    "Unsupported history database schema"
                )

            yield connection

    def statistics(self):

        with self._connection() as connection:

            row = connection.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(acknowledged_at) AS acknowledged
                FROM records
                WHERE source = ?
                """,
                (self.source,),
            ).fetchone()

            total = row["total"]
            acknowledged = row["acknowledged"]

        return {
            "total": total,
            "acknowledged": acknowledged,
            "pending": total - acknowledged,
        }

    def next_batch(self):
        """Retrieve the oldest pending observations."""

        with self._connection() as connection:

            rows = connection.execute(
                """
                SELECT
                    record_id,
                    session_id,
                    boot_id,
                    observed_at,
                    monotonic_ns,
                    clock_quality,
                    source,
                    connection_state,
                    payload
                FROM records
                WHERE source = ?
                    AND acknowledged_at IS NULL
                ORDER BY sequence
                LIMIT ?
                """,
                (
                    self.source,
                    self.max_records,
                ),
            ).fetchall()

        records = []

        for row in rows:

            record = dict(row)

            record["payload"] = json.loads(
                record["payload"]
            )

            records.append(record)

        if not records:
            return None

        complete = build_batch(
            self.source,
            records,
        )

        if complete.size <= self.max_bytes:
            return complete

        # Serialized payload size increases with each
        # additional record. Find the largest valid prefix.
        low = 1
        high = len(records) - 1
        selected = None

        while low <= high:

            middle = (low + high) // 2

            candidate = build_batch(
                self.source,
                records[:middle],
            )

            if candidate.size <= self.max_bytes:

                selected = candidate
                low = middle + 1

            else:

                high = middle - 1

        if selected is None:

            raise DeliveryError(
                "Individual historical record "
                "exceeds batch byte limit"
            )

        return selected

    def acknowledge(self, batch, acknowledgement):
        """Mark records only after an exact storage acknowledgement."""

        if not isinstance(batch, DeliveryBatch):
            raise DeliveryError("Invalid delivery batch")

        if batch.source != self.source:
            raise DeliveryError("Batch source mismatch")

        if not batch.record_ids:
            raise DeliveryError("Empty batch")

        if len(batch.record_ids) > self.max_records:
            raise DeliveryError("Batch record limit exceeded")

        if len(set(batch.record_ids)) != batch.count:
            raise DeliveryError("Duplicate record identifiers")

        if not isinstance(acknowledgement, dict):
            raise DeliveryError("Invalid acknowledgement")

        if (
            type(
                acknowledgement.get("schema_version")
            ) is not int
            or acknowledgement["schema_version"]
            != SCHEMA_VERSION
        ):
            raise DeliveryError(
                "Acknowledgement schema mismatch"
            )

        if acknowledgement.get("status") != "stored":
            raise DeliveryError(
                "Receiver storage not confirmed"
            )

        if (
            acknowledgement.get("batch_id")
            != batch.batch_id
        ):
            raise DeliveryError(
                "Acknowledgement batch mismatch"
            )

        if (
            acknowledgement.get("record_ids")
            != list(batch.record_ids)
        ):
            raise DeliveryError(
                "Acknowledgement record mismatch"
            )

        identity = {
            "schema_version": SCHEMA_VERSION,
            "source": batch.source,
            "record_ids": batch.record_ids,
        }

        expected_id = hashlib.sha256(
            encode_json(identity)
        ).hexdigest()

        if batch.batch_id != expected_id:
            raise DeliveryError("Invalid batch identity")

        placeholders = ",".join(
            "?" for _ in batch.record_ids
        )

        parameters = (
            self.source,
            *batch.record_ids,
        )

        timestamp = datetime.now(
            timezone.utc
        ).isoformat()

        with self._connection() as connection:

            with connection:

                connection.execute(
                    "BEGIN IMMEDIATE"
                )

                found = connection.execute(
                    f"""
                    SELECT COUNT(*)
                    FROM records
                    WHERE source = ?
                        AND record_id IN ({placeholders})
                    """,
                    parameters,
                ).fetchone()[0]

                if found != batch.count:

                    raise DeliveryError(
                        "Batch contains unknown records"
                    )

                result = connection.execute(
                    f"""
                    UPDATE records
                    SET acknowledged_at = ?
                    WHERE source = ?
                        AND record_id IN ({placeholders})
                        AND acknowledged_at IS NULL
                    """,
                    (
                        timestamp,
                        *parameters,
                    ),
                )

                return result.rowcount

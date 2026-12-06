"""Persistent, timestamped historical telemetry storage."""

import json
import os
import sqlite3
import stat

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


SCHEMA_VERSION = 1

CLOCK_QUALITIES = {
    "unverified",
    "ntp",
    "rtc",
}

SOURCES = {
    "obd",
    "simulator",
    "mock",
}


@dataclass(frozen=True)
class HistoryRecord:
    """One historical observation."""

    session_id: str
    boot_id: str
    observed_at: datetime
    monotonic_ns: int
    clock_quality: str
    source: str
    connection_state: str
    payload: dict

    record_id: str = field(
        default_factory=lambda: str(uuid4())
    )

    def __post_init__(self):

        if not self.record_id:
            raise ValueError("Record identifier required")

        if not self.session_id or not self.boot_id:
            raise ValueError("Session and boot identifiers required")

        if self.observed_at.utcoffset() is None:
            raise ValueError("Timezone-aware timestamp required")

        if (
            not isinstance(self.monotonic_ns, int)
            or isinstance(self.monotonic_ns, bool)
            or self.monotonic_ns < 0
        ):
            raise ValueError("Invalid monotonic timestamp")

        if self.clock_quality not in CLOCK_QUALITIES:
            raise ValueError("Invalid clock quality")

        if self.source not in SOURCES:
            raise ValueError("Invalid telemetry source")

        if not self.connection_state:
            raise ValueError("Connection state required")

        if not isinstance(self.payload, dict):
            raise ValueError("Payload must be a dictionary")


class HistoryStore:
    """Single-owner SQLite historical telemetry store."""

    def __init__(self, path):

        self.path = Path(path)

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
            mode=0o700,
        )

        if self.path.is_symlink():
            raise ValueError("Database symlinks are not permitted")

        if not self.path.exists():

            descriptor = os.open(
                self.path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )

            os.close(descriptor)

        if not self.path.is_file():
            raise ValueError("Database must be a regular file")

        permissions = stat.S_IMODE(
            self.path.stat().st_mode
        )

        if permissions & 0o077:
            raise PermissionError(
                "Historical database must have private permissions"
            )

        self.connection = sqlite3.connect(
            self.path,
            timeout=1.0,
        )

        self.connection.row_factory = sqlite3.Row

        try:
            self._initialize()
        except Exception:
            self.connection.close()
            raise

    def _initialize(self):

        version = self.connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        if version not in (0, SCHEMA_VERSION):

            raise RuntimeError(
                f"Unsupported historical database version: {version}"
            )

        if version == 0:

            tables = self.connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table'
                  AND name NOT LIKE 'sqlite_%'
                """
            ).fetchall()

            if tables:
                raise RuntimeError(
                    "Unrecognized existing database"
                )

        if version == 0:

            self.connection.execute(
                "PRAGMA auto_vacuum=INCREMENTAL"
            )

        mode = self.connection.execute(
            "PRAGMA journal_mode=WAL"
        ).fetchone()[0]

        if mode.lower() != "wal":
            raise RuntimeError("Unable to enable SQLite WAL")

        self.connection.execute(
            "PRAGMA synchronous=FULL"
        )

        if version == 0:

            with self.connection:

                self.connection.execute(
                    "BEGIN IMMEDIATE"
                )

                self.connection.execute(
                    """
                    CREATE TABLE records (
                        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                        record_id TEXT NOT NULL UNIQUE,
                        session_id TEXT NOT NULL,
                        boot_id TEXT NOT NULL,
                        observed_at TEXT NOT NULL,
                        monotonic_ns INTEGER NOT NULL
                            CHECK(monotonic_ns >= 0),
                        clock_quality TEXT NOT NULL,
                        source TEXT NOT NULL,
                        connection_state TEXT NOT NULL,
                        payload TEXT NOT NULL,
                        acknowledged_at TEXT
                    )
                    """
                )

                self.connection.execute(
                    """
                    CREATE INDEX records_session_idx
                    ON records(session_id, sequence)
                    """
                )

                self.connection.execute(
                    f"PRAGMA user_version={SCHEMA_VERSION}"
                )

    def append(self, record):

        return self.append_many([record])

    def append_many(self, records):
        """Atomically store a group of observations."""

        rows = []

        for record in records:

            rows.append((
                record.record_id,
                record.session_id,
                record.boot_id,
                record.observed_at.astimezone(
                    timezone.utc
                ).isoformat(),
                record.monotonic_ns,
                record.clock_quality,
                record.source,
                record.connection_state,
                json.dumps(
                    record.payload,
                    allow_nan=False,
                    separators=(",", ":"),
                ),
            ))

        if not rows:
            return 0

        with self.connection:

            self.connection.executemany(
                """
                INSERT INTO records (
                    record_id,
                    session_id,
                    boot_id,
                    observed_at,
                    monotonic_ns,
                    clock_quality,
                    source,
                    connection_state,
                    payload
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

        return len(rows)

    def count(self):

        return self.connection.execute(
            "SELECT COUNT(*) FROM records"
        ).fetchone()[0]

    def records(self, after_sequence=0, limit=250):
        """Retrieve observations in durable insertion order."""

        if after_sequence < 0:
            raise ValueError("Invalid sequence")

        if not 1 <= limit <= 10000:
            raise ValueError("Invalid record limit")

        rows = self.connection.execute(
            """
            SELECT *
            FROM records
            WHERE sequence > ?
            ORDER BY sequence
            LIMIT ?
            """,
            (after_sequence, limit),
        ).fetchall()

        result = []

        for row in rows:

            record = dict(row)

            record["payload"] = json.loads(
                record["payload"]
            )

            result.append(record)

        return result

    def integrity_check(self):

        return self.connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

    def close(self):

        self.connection.close()

    def __enter__(self):

        return self

    def __exit__(self, exc_type, exc_value, traceback):

        self.close()

"""GPS time references for read-only historical comparisons."""

import json
import sqlite3

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .clock import GPSAnchor


DB = (
    Path.home()
    / ".local/state/jeepos/clock/anchors.sqlite3"
)


def save(samples, db=DB):
    """Validate and persist GPS time observations."""

    rows = list(samples)

    anchor = GPSAnchor.build(rows)

    raw = json.dumps([
        [
            ns,
            utc.astimezone(timezone.utc).isoformat(),
        ]
        for _, ns, utc in rows
    ])

    db.parent.mkdir(
        mode=0o700,
        parents=True,
        exist_ok=True,
    )

    key = (
        anchor.boot_id,
        anchor.last_ns,
    )

    with closing(sqlite3.connect(db)) as con, con:

        con.execute("PRAGMA synchronous=FULL")

        con.execute("""
            CREATE TABLE IF NOT EXISTS gps_shadow_v1 (
                boot_id TEXT NOT NULL,
                last_ns INTEGER NOT NULL,
                samples TEXT NOT NULL,
                PRIMARY KEY (boot_id, last_ns)
            )
        """)

        con.execute("""
            INSERT INTO gps_shadow_v1
            VALUES (?, ?, ?)
            ON CONFLICT(boot_id, last_ns)
            DO NOTHING
        """, (*key, raw))

        stored, = con.execute("""
            SELECT samples
            FROM gps_shadow_v1
            WHERE boot_id=?
              AND last_ns=?
        """, key).fetchone()

        if stored != raw:
            raise ValueError(
                "Conflicting GPS reference"
            )

    return anchor


def load(boot_id, ns, db=DB):
    """Retrieve the nearest eligible same-boot reference."""

    if ns < 0:
        raise ValueError(
            "Negative monotonic timestamp"
        )

    if not db.exists():
        return None

    with closing(
        sqlite3.connect(
            db.as_uri() + "?mode=ro",
            uri=True,
        )
    ) as con:

        row = con.execute("""
            SELECT last_ns, samples
            FROM gps_shadow_v1
            WHERE boot_id=?
              AND last_ns>=?
            ORDER BY last_ns
            LIMIT 1
        """, (boot_id, ns)).fetchone()

    if row is None:
        return None

    last, raw = row

    anchor = GPSAnchor.build([
        (
            boot_id,
            t,
            datetime.fromisoformat(value),
        )
        for t, value in json.loads(raw)
    ])

    if anchor.last_ns != last:
        raise ValueError(
            "GPS reference key mismatch"
        )

    return anchor

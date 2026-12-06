"""Conservative cleanup of acknowledged historical records."""

import argparse
import json
import os
import sqlite3
import stat
import subprocess

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path


DEFAULT_KEEP_DAYS = 7
DEFAULT_DELETE_LIMIT = 10000

SOURCES = {"obd", "simulator", "mock"}


def clock_synchronized():
    """Require synchronized system time for age-based deletion."""

    try:
        result = subprocess.run(
            [
                "timedatectl",
                "show",
                "-p",
                "NTPSynchronized",
                "--value",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )

    except (OSError, subprocess.TimeoutExpired):
        return False

    return (
        result.returncode == 0
        and result.stdout.strip() == "yes"
    )


def validate_database(path):

    path = Path(path).expanduser().absolute()

    information = path.lstat()

    if (
        not stat.S_ISREG(information.st_mode)
        or information.st_uid != os.getuid()
        or stat.S_IMODE(information.st_mode) != 0o600
    ):
        raise ValueError(
            "History database must be a private regular file"
        )

    return path


def prune(
    path,
    *,
    source,
    keep_days=DEFAULT_KEEP_DAYS,
    limit=DEFAULT_DELETE_LIMIT,
    now=None,
    apply=False,
):
    """Remove only acknowledged observations older than cutoff."""

    if source not in SOURCES:
        raise ValueError("Invalid historical source")

    if type(keep_days) is not int or not 1 <= keep_days <= 3650:
        raise ValueError("Invalid retention period")

    if type(limit) is not int or not 1 <= limit <= 100000:
        raise ValueError("Invalid deletion limit")

    if now is None:
        now = datetime.now(timezone.utc)

    if now.utcoffset() is None:
        raise ValueError("Timezone-aware timestamp required")

    cutoff = now.astimezone(timezone.utc) - timedelta(
        days=keep_days
    )

    path = validate_database(path)

    def acknowledged_before(value):

        if not isinstance(value, str):
            return 0

        try:
            stamp = datetime.fromisoformat(value)

            if stamp.utcoffset() is None:
                return 0

            return int(stamp <= cutoff)

        except (ValueError, OverflowError):
            return 0

    mode = "rw" if apply else "ro"

    with closing(sqlite3.connect(
        path.as_uri() + f"?mode={mode}",
        uri=True,
        timeout=5,
    )) as connection:

        connection.create_function(
            "acknowledged_before",
            1,
            acknowledged_before,
            deterministic=True,
        )

        connection.execute(
            "BEGIN IMMEDIATE" if apply else "BEGIN"
        )

        try:
            eligible = connection.execute(
                """
                SELECT COUNT(*)
                FROM records
                WHERE source = ?
                  AND acknowledged_at IS NOT NULL
                  AND acknowledged_before(acknowledged_at) = 1
                """,
                (source,),
            ).fetchone()[0]

            deleted = 0

            if apply and eligible:

                result = connection.execute(
                    """
                    DELETE FROM records
                    WHERE source = ?
                      AND acknowledged_at IS NOT NULL
                      AND record_id IN (
                          SELECT record_id
                          FROM records
                          WHERE source = ?
                            AND acknowledged_at IS NOT NULL
                            AND acknowledged_before(
                                acknowledged_at
                            ) = 1
                          ORDER BY sequence
                          LIMIT ?
                      )
                    """,
                    (source, source, limit),
                )

                deleted = result.rowcount

            pending = connection.execute(
                """
                SELECT COUNT(*)
                FROM records
                WHERE source = ?
                  AND acknowledged_at IS NULL
                """,
                (source,),
            ).fetchone()[0]

            connection.commit()

        except BaseException:

            connection.rollback()
            raise

        reusable_pages = connection.execute(
            "PRAGMA freelist_count"
        ).fetchone()[0]

        page_size = connection.execute(
            "PRAGMA page_size"
        ).fetchone()[0]

    return {
        "source": source,
        "dry_run": not apply,
        "keep_days": keep_days,
        "eligible": eligible,
        "deleted": deleted,
        "pending": pending,
        "reusable_bytes": reusable_pages * page_size,
    }


def reclaim_free_pages(path, *, page_limit=2048):
    """Release unused SQLite pages without deleting records."""

    if (
        type(page_limit) is not int
        or not 1 <= page_limit <= 4096
    ):
        raise ValueError("Invalid reclamation page limit")

    path = validate_database(path)

    with closing(sqlite3.connect(
        path.as_uri() + "?mode=rw",
        uri=True,
        timeout=0.25,
    )) as connection:

        version = connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        if version != 1:
            raise ValueError("Unsupported historical database")

        connection.execute(
            "SELECT record_id FROM records LIMIT 0"
        )

        mode = connection.execute(
            "PRAGMA auto_vacuum"
        ).fetchone()[0]

        if mode != 2:

            return {
                "supported": False,
                "reclaimed_bytes": 0,
                "checkpoint_busy": False,
            }

        connection.execute(
            "PRAGMA synchronous=FULL"
        )

        connection.execute("BEGIN IMMEDIATE")

        try:

            page_size = connection.execute(
                "PRAGMA page_size"
            ).fetchone()[0]

            before = connection.execute(
                "PRAGMA page_count"
            ).fetchone()[0]

            free_pages = connection.execute(
                "PRAGMA freelist_count"
            ).fetchone()[0]

            pages = min(page_limit, free_pages)

            if pages:

                connection.execute(
                    f"PRAGMA incremental_vacuum({pages})"
                ).fetchall()

            after = connection.execute(
                "PRAGMA page_count"
            ).fetchone()[0]

            connection.commit()

        except BaseException:

            connection.rollback()
            raise

        # Do not wait for other readers or writers.
        connection.execute("PRAGMA busy_timeout=0")

        checkpoint = connection.execute(
            "PRAGMA wal_checkpoint(TRUNCATE)"
        ).fetchone()

    return {
        "supported": True,
        "reclaimed_bytes": (before - after) * page_size,
        "checkpoint_busy": bool(checkpoint[0]),
    }


def main(argv=None):

    parser = argparse.ArgumentParser(
        description="JeepOS historical retention management"
    )

    parser.add_argument(
        "--database",
        required=True,
        type=Path,
    )

    parser.add_argument(
        "--source",
        required=True,
        choices=sorted(SOURCES),
    )

    parser.add_argument(
        "--keep-days",
        type=int,
        default=DEFAULT_KEEP_DAYS,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_DELETE_LIMIT,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually delete eligible acknowledged records",
    )

    parser.add_argument(
        "--reclaim-pages",
        type=int,
        default=0,
        help="Maximum unused SQLite pages to reclaim",
    )

    args = parser.parse_args(argv)

    if not 0 <= args.reclaim_pages <= 4096:
        parser.error("Invalid reclamation page limit")

    if args.apply and not clock_synchronized():

        print("Retention suspended: system clock not synchronized")
        return 2

    try:

        result = prune(
            args.database,
            source=args.source,
            keep_days=args.keep_days,
            limit=args.limit,
            apply=args.apply,
        )

        if args.apply and args.reclaim_pages:

            result["reclamation"] = reclaim_free_pages(
                args.database,
                page_limit=args.reclaim_pages,
            )

    except (OSError, ValueError, sqlite3.Error) as error:

        print(f"Retention failed: {type(error).__name__}")
        return 1

    print(json.dumps(result, indent=2))

    if not args.apply:
        print("Dry run: no records deleted")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""JeepOS GPS-assisted system clock policy."""

import sqlite3
import subprocess
import time

from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .anchors import DB, load


CENTRAL = ZoneInfo("America/Chicago")

SYNC_MARKER = Path(
    "/run/systemd/timesync/synchronized"
)


def log(message):

    stamp = datetime.now(CENTRAL).strftime(
        "%Y-%m-%d %I:%M:%S %p %Z"
    )

    print(f"{stamp} | {message}", flush=True)


def ntp_status():

    try:

        try:
            SYNC_MARKER.stat()
        except FileNotFoundError:
            pass
        else:
            return True

        result = subprocess.run(
            [
                "/usr/bin/timedatectl",
                "show",
                "-p",
                "NTPSynchronized",
                "--value",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=True,
        )

        return {
            "yes": True,
            "no": False,
        }.get(result.stdout.strip().lower())

    except (OSError, subprocess.SubprocessError):
        return None


def decide(a, b, boot, now_ns, wall, ntp):

    if ntp is not False:
        return (
            "SKIP NTP"
            if ntp is True
            else "SKIP unknown"
        )

    if not a or not b:
        return "WAIT"

    if (
        not boot
        or a.boot_id != boot
        or b.boot_id != boot
    ):
        return "REJECT boot"

    if not 10**9 <= b.last_ns - a.last_ns <= 90 * 10**9:
        return "REJECT spacing"

    if not 0 <= now_ns - b.last_ns <= 90 * 10**9:
        return "REJECT age"

    if abs(a.offset_us - b.offset_us) > 100_000:
        return "REJECT disagreement"

    target = b.reconstruct(
        boot, b.last_ns
    ) + timedelta(
        microseconds=(now_ns - b.last_ns) // 1000
    )

    delta = (target - wall).total_seconds()

    if delta <= 1:
        return (
            "SKIP backward"
            if delta < 0
            else "SKIP accurate"
        )

    if delta > 604800:
        return "REJECT range"

    return f"WOULD ADVANCE {delta:.3f} seconds"


def references(boot):

    if not DB.exists():
        return None, None

    with sqlite3.connect(
        DB.as_uri() + "?mode=ro",
        uri=True,
        timeout=2,
    ) as con:

        rows = con.execute("""
            SELECT last_ns
            FROM gps_shadow_v1
            WHERE boot_id = ?
            ORDER BY last_ns DESC
            LIMIT 2
        """, (boot,)).fetchall()

    if len(rows) != 2:
        return None, None

    first = load(boot, rows[1][0])
    second = load(boot, rows[0][0])

    return first, second


def main():

    boot = Path(
        "/proc/sys/kernel/random/boot_id"
    ).read_text().strip()

    log("JeepOS GPS clock policy")
    log("Mode: DRY RUN")
    log(f"Boot: {boot}")

    ntp = ntp_status()

    log(f"NTP protection active: {ntp}")

    first, second = references(boot)

    now_ns = time.monotonic_ns()
    wall = datetime.now(timezone.utc)

    if first and second:

        age = (now_ns - second.last_ns) / 1e9

        spread = abs(
            first.offset_us - second.offset_us
        ) / 1000

        log(f"Latest reference age: {age:.3f} seconds")
        log(f"Reference disagreement: {spread:.3f} ms")

        if 0 <= age <= 90:

            gps = second.reconstruct(
                boot, second.last_ns
            ) + timedelta(
                microseconds=(
                    now_ns - second.last_ns
                ) // 1000
            )

            difference = (
                gps - wall
            ).total_seconds() * 1000

            log(
                f"System: "
                f"{wall.astimezone(CENTRAL):%I:%M:%S.%f %p %Z}"
            )

            log(
                f"GPS: "
                f"{gps.astimezone(CENTRAL):%I:%M:%S.%f %p %Z}"
            )

            log(f"GPS difference: {difference:+.3f} ms")

    else:
        log("Waiting for two GPS references")

    result = decide(
        first,
        second,
        boot,
        now_ns,
        wall,
        ntp,
    )

    log(f"Decision: {result}")
    log("System clock unchanged")

    return result


if __name__ == "__main__":
    main()

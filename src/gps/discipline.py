"""JeepOS GPS-assisted system clock correction."""

import sqlite3
import sys
import time

from datetime import datetime, timezone
from pathlib import Path

from .clock_policy import (
    decide,
    log,
    ntp_status,
    references,
)


def advance(a, b, boot, setter):

    status = ntp_status()

    now = time.monotonic_ns()
    wall = datetime.now(timezone.utc)

    result = decide(
        a, b, boot, now, wall, status
    )

    if not result.startswith("WOULD ADVANCE "):
        return result

    if setter is None:
        return result

    if ntp_status() is not False:
        return "SKIP NTP recheck"

    now = time.monotonic_ns()

    target = b.offset_us * 1000 + now

    delta = target - time.time_ns()

    if not 0 <= now - b.last_ns <= 90_000_000_000:
        return "REJECT age"

    if not 10**9 < delta <= 604800 * 10**9:
        return "REJECT final delta"

    setter(time.CLOCK_REALTIME, target)

    return f"ADVANCED {delta / 1e9:.3f} seconds"


def main():

    boot = Path(
        "/proc/sys/kernel/random/boot_id"
    ).read_text().strip()

    apply = sys.argv[1:] == ["--apply"]

    setter = time.clock_settime_ns if apply else None

    log("JeepOS GPS clock correction started")
    log(f"Boot: {boot}")
    log(f"Mode: {'ACTIVE' if apply else 'DRY RUN'}")

    previous = None

    while True:

        try:

            if ntp_status() is True:
                log("SKIP NTP")
                return

            a, b = references(boot)

            result = advance(
                a, b, boot, setter
            )

        except (
            sqlite3.Error,
            ValueError,
            OverflowError,
        ) as exc:

            result = f"WAIT {type(exc).__name__}"

        if result != previous:
            log(result)
            previous = result

        if not apply or result.startswith(
            ("ADVANCED", "SKIP NTP")
        ):
            return

        time.sleep(10)


if __name__ == "__main__":
    main()

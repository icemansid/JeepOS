"""Collect GPS time references without changing OBD history."""

import time

from collections import deque
from pathlib import Path

from .anchors import DB, load, save


def capture(
    reader,
    boot,
    seconds=75,
    interval=30,
    db=DB,
):

    from .reader import log
    from .telemetry import decode

    end = time.monotonic() + seconds

    due = 0
    session = None
    last = -1

    rows = deque(maxlen=15)

    saved = 0
    rejected = 0

    while time.monotonic() < end:

        if reader.stop_event.wait(0.04):
            break

        if not reader.is_alive():
            raise RuntimeError(
                "GPS reader stopped"
            )

        if session != reader.sessions:

            rows.clear()

            session = reader.sessions
            due = 0

        sample = reader.latest
        now = time.monotonic()

        if (
            sample is None
            or not 0 <= now - sample[0] < 0.5
        ):
            rows.clear()
            continue

        if now < due:
            continue

        ns = round(sample[0] * 1e9)

        if ns <= last:
            continue

        last = ns

        fix = decode(sample[1], ns)

        if fix.utc is None:
            rows.clear()
            continue

        if rows and (
            ns - rows[-1][1] > 500_000_000
            or fix.utc <= rows[-1][2]
        ):
            rows.clear()

        rows.append(
            (boot, ns, fix.utc)
        )

        if len(rows) < rows.maxlen:
            continue

        try:

            anchor = save(rows, db)

        except ValueError as exc:

            rejected += 1

            log(
                f"Reference rejected — {exc}"
            )

            rows.clear()
            continue

        if load(
            boot,
            anchor.last_ns,
            db,
        ) != anchor:

            raise RuntimeError(
                "Reference readback failed"
            )

        saved += 1

        log(
            f"Saved and verified reference "
            f"{saved} | 15 samples"
        )

        rows.clear()

        due = now + interval

    log(
        f"Saved {saved} | "
        f"rejected {rejected} | "
        f"sessions {reader.sessions}"
    )

    return saved


def start_worker():
    """Start independent GPS reference capture."""

    import logging
    from threading import Thread

    from .reader import Reader

    boot = Path(
        "/proc/sys/kernel/random/boot_id"
    ).read_text().strip()

    reader = Reader()

    def collect():

        try:

            reader.start()

            logging.info(
                "GPS shadow capture started"
            )

            capture(
                reader,
                boot,
                seconds=float("inf"),
                interval=60,
            )

        except Exception:

            logging.exception(
                "GPS shadow capture failed"
            )

        finally:

            reader.stop_event.set()

            if reader.ident is not None:
                reader.join()

            logging.info(
                "GPS shadow capture stopped"
            )

    worker = Thread(
        target=collect,
        name="gps-shadow",
    )

    worker.start()

    return reader.stop_event, worker, reader


if __name__ == "__main__":

    from .reader import Reader

    boot = Path(
        "/proc/sys/kernel/random/boot_id"
    ).read_text().strip()

    reader = Reader()

    reader.start()

    try:

        if not capture(reader, boot):
            raise SystemExit(
                "No GPS references saved"
            )

    finally:

        reader.stop_event.set()
        reader.join()

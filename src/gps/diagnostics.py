"""JeepOS native u-blox 7 GPS diagnostics."""

import struct
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

import serial
from serial.tools.list_ports import comports


CENTRAL = ZoneInfo("America/Chicago")

POLL = bytes.fromhex(
    "b5 62 01 07 00 00 08 19"
)


def checksum(body):
    a = b = 0

    for x in body:
        a = (a + x) & 255
        b = (b + a) & 255

    return bytes((a, b))


def poll(port):
    port.write(POLL)

    buf = bytearray()
    deadline = time.monotonic() + 2

    while time.monotonic() < deadline:

        buf.extend(
            port.read(port.in_waiting or 1)
        )

        i = buf.find(
            b"\xb5\x62\x01\x07\x54\x00"
        )

        if i < 0:
            del buf[:-5]

        elif len(buf) >= i + 92:

            frame = buf[i:i + 92]

            if checksum(frame[2:-2]) != frame[-2:]:
                raise ValueError(
                    "Bad NAV-PVT checksum"
                )

            return frame[6:-2]

    raise TimeoutError(
        "No 84-byte NAV-PVT reply"
    )


def describe(p):

    tow, year, month, day, hour, minute, sec, valid = (
        struct.unpack_from("<IH6B", p)
    )

    clock = "GPS time unresolved"

    if valid & 7 == 7 and sec < 60:

        nano = struct.unpack_from(
            "<i", p, 16
        )[0]

        utc = datetime(
            year,
            month,
            day,
            hour,
            minute,
            sec,
            tzinfo=timezone.utc,
        ) + timedelta(
            microseconds=nano // 1000
        )

        clock = utc.astimezone(
            CENTRAL
        ).strftime(
            "%Y-%m-%d %I:%M:%S %p %Z"
        )

    fix = p[20]

    info = f"{clock} | sats {p[23]}"

    if fix not in (2, 3) or not p[21] & 1:
        return tow, info + " | no valid position"

    alt, acc = struct.unpack_from(
        "<iI", p, 36
    )

    speed = struct.unpack_from(
        "<i", p, 60
    )[0]

    info += (
        f" | {fix}D"
        f" | {speed / 447.04:.2f} mph"
        f" | hAcc {acc / 304.8:.1f} ft"
    )

    if fix == 3:
        info += f" | MSL {alt / 304.8:.1f} ft"

    return tow, info


def main():

    print("=== JeepOS GPS Diagnostics ===")
    print("Duration: 60 seconds")
    print("Configuration changes: None")
    print("Automatic recovery: Enabled")
    print()

    end = time.monotonic() + 60

    while time.monotonic() < end:

        try:

            devices = [
                d.device
                for d in comports()
                if (d.vid, d.pid) == (
                    0x1546,
                    0x01A7,
                )
            ]

            if len(devices) != 1:
                raise OSError(
                    f"Expected one u-blox 7, "
                    f"found {len(devices)}"
                )

            with serial.Serial(
                devices[0],
                9600,
                timeout=0.1,
                write_timeout=1,
                exclusive=True,
            ) as port:

                print("Opened", port.name)

                previous = None

                while time.monotonic() < end:

                    start = time.monotonic()

                    tow, line = describe(
                        poll(port)
                    )

                    if tow == previous:
                        raise ValueError(
                            "Repeated GPS epoch"
                        )

                    previous = tow

                    print(line, flush=True)

                    time.sleep(
                        max(
                            0,
                            start + 1.1
                            - time.monotonic()
                        )
                    )

        except (OSError, ValueError) as error:

            print("Retrying:", error)

            time.sleep(2)

    print()
    print("=== Diagnostics Complete ===")


if __name__ == "__main__":
    main()

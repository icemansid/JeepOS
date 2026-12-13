import struct
import threading
import time
from datetime import datetime

import serial
from serial.tools.list_ports import comports

from .diagnostics import CENTRAL, checksum, describe


def log(message):
    import logging

    if (
        logging.getLogger().handlers
        and __name__ != "__main__"
    ):
        logging.info("GPS %s", message)
        return
    print(
        datetime.now(CENTRAL).strftime("%H:%M:%S %Z"),
        message,
        flush=True,
    )


def packet(key, data):
    body = key + struct.pack("<H", len(data)) + data

    return b"\xb5\x62" + body + checksum(body)


def frames(port):
    buf = bytearray()

    while True:
        buf.extend(
            port.read(min(port.in_waiting or 1, 4096))
        )

        while True:
            i = buf.find(b"\xb5\x62")

            if i < 0:
                del buf[:-1]
                break

            del buf[:i]

            if len(buf) < 6:
                break

            n = 8 + int.from_bytes(buf[4:6], "little")

            if n > 1024:
                del buf[0]
                continue

            if len(buf) < n:
                break

            if checksum(buf[2:n-2]) != buf[n-2:n]:
                del buf[0]
                continue

            yield bytes(buf[2:4]), bytes(buf[6:n-2])

            del buf[:n]

        yield None, None


def request(port, stream, key, data, write=False):

    port.write(packet(key, data))

    end = time.monotonic() + 1.5

    for kind, body in stream:

        if time.monotonic() > end:
            raise TimeoutError(
                "Timeout " + key.hex()
            )

        if kind == b"\x05\x00" and body == key:
            raise OSError(
                "Rejected " + key.hex()
            )

        if write:
            if kind == b"\x05\x01" and body == key:
                return

        elif kind == key and body.startswith(data):
            return body

    raise OSError("Stream closed")



RATE = b"\x06\x08"
UART = b"\x06\x00"
MSG = b"\x06\x01"
PVT = b"\x01\x07"

IDLE = struct.pack("<HHH", 1000, 1, 1)
FAST = struct.pack("<HHH", 100, 1, 1)


def read_cfg(port, stream, key, query=b""):

    for attempt in range(4):

        try:
            return request(
                port, stream, key, query
            )

        except TimeoutError:

            if attempt == 3:
                raise

            log(f"Retry poll {key.hex()}")
            time.sleep(0.15)


def ensure(port, stream, key, query, target):

    for attempt in range(3):

        try:
            request(
                port,
                stream,
                key,
                target,
                write=True,
            )

        except TimeoutError:

            log(
                f"Missing ACK {key.hex()}, "
                "checking readback"
            )

        if read_cfg(
            port, stream, key, query
        ) == target:
            return

    raise OSError(
        "Unverified setting " + key.hex()
    )


def prepare(port, stream):

    rate = read_cfg(port, stream, RATE)

    if rate not in (IDLE, FAST):
        raise ValueError(
            "Unexpected rate " + rate.hex()
        )

    if rate == FAST:

        log("Inherited 10 Hz, recovering to 1 Hz")

        ensure(
            port, stream, RATE, b"", IDLE
        )

    uart = read_cfg(
        port, stream, UART, b"\x01"
    )

    msg = read_cfg(
        port, stream, MSG, PVT
    )

    if (
        len(uart) != 20
        or uart[14:16] not in (
            b"\x01\x00",
            b"\x03\x00",
        )
        or len(msg) != 8
        or msg[5] not in (0, 1)
    ):
        raise ValueError(
            "Unexpected UART1 or NAV-PVT configuration"
        )

    return uart, msg


def configure(port, stream, uart, msg, active):

    def set_uart(mask):

        value = (
            uart[:14]
            + bytes([mask])
            + uart[15:]
        )

        ensure(
            port, stream, UART, b"\x01", value
        )

    def set_pvt(on):

        value = (
            msg[:5]
            + bytes([int(on)])
            + msg[6:]
        )

        ensure(
            port, stream, MSG, PVT, value
        )

    def stable():

        time.sleep(1.5)

        return (
            read_cfg(port, stream, RATE)
            == IDLE
        )

    if active:

        set_uart(1)
        set_pvt(True)

        ensure(
            port, stream, RATE, b"", FAST
        )

        return

    log("Beginning GPS shutdown")

    set_uart(1)

    log("UART1 NMEA disabled")

    try:

        set_pvt(False)

        log("USB NAV-PVT disabled")

    finally:

        ensure(
            port, stream, RATE, b"", IDLE
        )

    log("1 Hz requested, waiting for stabilization")

    if not stable():

        log("Rate changed before UART1 restore")

        ensure(
            port, stream, RATE, b"", IDLE
        )

        if not stable():

            raise OSError(
                "1 Hz unstable, UART1 NMEA left off"
            )

    log("1 Hz delayed verification passed")

    try:

        set_uart(3)

        log("UART1 NMEA restored")

        if not stable():

            raise OSError(
                "Rate changed after UART1 restore"
            )

        if read_cfg(
            port, stream, MSG, PVT
        )[5] != 0:

            raise OSError(
                "USB NAV-PVT still enabled"
            )

    except (OSError, ValueError):

        set_uart(1)

        ensure(
            port, stream, RATE, b"", IDLE
        )

        log(
            "Fallback requested 1 Hz "
            "with UART1 NMEA off"
        )

        raise

    log(
        "Idle verified | 1 Hz | "
        "UART1 NMEA on | USB NAV-PVT off"
    )


class Reader(threading.Thread):

    def __init__(self):
        super().__init__()

        self.stop_event = threading.Event()

        self.latest = None
        self.count = 0
        self.gaps = 0
        self.sessions = 0

    def snapshot(self):
        sample = self.latest

        if sample and time.monotonic() - sample[0] < 0.5:
            return sample[1]

        return None

    def session(self, port):

        stream = frames(port)
        uart, msg = prepare(port, stream)

        try:
            configure(port, stream, uart, msg, True)

            self.sessions += 1

            log("10 Hz verified on " + port.name)

            last = None
            deadline = time.monotonic() + 2

            for key, data in stream:

                if self.stop_event.is_set():
                    return

                now = time.monotonic()

                if now > deadline:
                    raise TimeoutError(
                        "GPS stream stalled"
                    )

                if key != b"\x01\x07" or len(data) != 84:
                    continue

                tow = int.from_bytes(
                    data[:4], "little"
                )

                if tow == last:
                    continue

                if last is not None:
                    delta = (tow - last) % 604800000

                    if delta != 100:
                        self.gaps += 1

                last = tow
                deadline = now + 2

                self.latest = (now, data)
                self.count += 1

        finally:

            self.latest = None

            try:
                configure(
                    port, stream, uart, msg, False
                )

            except (OSError, ValueError) as exc:
                log(f"Idle unconfirmed — {exc}")
                raise

    def run(self):

        while not self.stop_event.is_set():

            try:

                ports = [
                    p.device
                    for p in comports()
                    if (p.vid, p.pid) == (
                        0x1546,
                        0x01A7,
                    )
                ]

                if len(ports) != 1:
                    raise OSError(
                        f"Found {len(ports)} receivers"
                    )

                with serial.Serial(
                    ports[0],
                    9600,
                    timeout=0.1,
                    write_timeout=1,
                    exclusive=True,
                ) as port:

                    self.session(port)

            except (OSError, ValueError) as exc:

                log(f"Retrying — {exc}")

                self.stop_event.wait(2)


if __name__ == "__main__":

    reader = Reader()
    reader.start()

    try:

        for _ in range(60):

            time.sleep(1)

            if not reader.is_alive():
                raise RuntimeError(
                    "Reader stopped unexpectedly"
                )

            data = reader.snapshot()

            status = (
                describe(data)[1]
                if data
                else "GPS unavailable"
            )

            log(
                f"{reader.count} frames | "
                f"gaps {reader.gaps} | "
                f"{status}"
            )

    except KeyboardInterrupt:
        pass

    finally:

        reader.stop_event.set()
        reader.join()

        log(
            f"Sessions {reader.sessions} | "
            f"frames {reader.count} | "
            f"gaps {reader.gaps}"
        )

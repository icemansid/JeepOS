"""GPS-assisted historical timestamp reconstruction."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from statistics import median_low


EPOCH = datetime(
    1970, 1, 1,
    tzinfo=timezone.utc,
)


@dataclass(frozen=True)
class GPSAnchor:
    """A validated GPS time reference for one system boot."""

    boot_id: str
    offset_us: int
    last_ns: int

    @classmethod
    def build(cls, samples):
        """Build a reference from resolved GPS timestamps."""

        rows = list(samples)

        if len(rows) < 5:
            raise ValueError(
                "Need five GPS timestamps"
            )

        boot, first, _ = rows[0]

        offsets = []
        last = -1
        previous = None

        for ident, ns, utc in rows:

            if (
                not boot
                or ident != boot
                or ns <= last
            ):
                raise ValueError(
                    "Boot mismatch or invalid receipt order"
                )

            if utc is None or utc.utcoffset() is None:
                raise ValueError(
                    "Unresolved GPS time"
                )

            elapsed = (
                utc.astimezone(timezone.utc)
                - EPOCH
            )

            if (
                previous is not None
                and elapsed <= previous
            ):
                raise ValueError(
                    "Repeated or reversed GPS time"
                )

            offsets.append(
                elapsed // timedelta(microseconds=1)
                - ns // 1000
            )

            previous = elapsed
            last = ns

        if last - first < 1_000_000_000:
            raise ValueError(
                "Sample at least one second"
            )

        if max(offsets) - min(offsets) > 100_000:
            raise ValueError(
                "GPS and monotonic time disagree"
            )

        return cls(
            boot,
            median_low(offsets),
            last,
        )

    def reconstruct(self, boot_id, ns):
        """Recover UTC for an earlier same-boot observation."""

        if (
            boot_id != self.boot_id
            or not 0 <= ns <= self.last_ns
        ):
            raise ValueError(
                "Expected an earlier record from this boot"
            )

        return EPOCH + timedelta(
            microseconds=self.offset_us + ns // 1000
        )

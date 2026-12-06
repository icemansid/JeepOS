"""Bounded, independent historical upload sessions."""

from dataclasses import dataclass


@dataclass(frozen=True)
class UploadResult:

    batches: int
    acknowledged: int
    payload_bytes: int


def upload_pending(
    queue,
    transport,
    *,
    max_batches=100,
):
    """Deliver pending observations without removing them."""

    if (
        type(max_batches) is not int
        or not 1 <= max_batches <= 1000
    ):
        raise ValueError("Invalid upload batch limit")

    batches = 0
    acknowledged = 0
    payload_bytes = 0

    batch = queue.next_batch()

    if batch is None:

        return UploadResult(0, 0, 0)

    try:

        transport.open()

        while batch is not None:

            acknowledgement = transport.exchange(
                batch
            )

            count = queue.acknowledge(
                batch,
                acknowledgement,
            )

            batches += 1
            acknowledged += count
            payload_bytes += batch.size

            if batches >= max_batches:
                break

            batch = queue.next_batch()

    finally:

        transport.close()

    return UploadResult(
        batches,
        acknowledged,
        payload_bytes,
    )

"""Bounded historical reception outside the HA event loop."""

import asyncio
import logging
import shutil

from functools import partial

from .const import (
    MAX_QUEUE_SIZE,
    MIN_FREE_BYTES,
)

from .delivery import (
    MAX_BATCH_BYTES,
    encode_json,
)

from .mqtt_transport import history_topics


_LOGGER = logging.getLogger(__name__)


class HistoryBridge:

    """Connect MQTT messages to the durable receiver."""

    def __init__(
        self,
        receiver,
        *,
        device,
        source,
        execute,
        publish,
        queue_size=MAX_QUEUE_SIZE,
    ):

        if type(queue_size) is not int or queue_size < 1:
            raise ValueError("Invalid receiver queue size")

        self.receiver = receiver
        self.device = device
        self.source = source

        self.batch_topic, self.ack_topic = history_topics(
            device,
            source,
        )

        self.execute = execute
        self.publish = publish

        self.queue = asyncio.Queue(
            maxsize=queue_size
        )

        self.accepting = True

        self.accepted = 0
        self.completed = 0
        self.failed = 0
        self.dropped = 0

    def offer(self, message):

        if not self.accepting:
            return False

        if message.topic != self.batch_topic:
            return False

        if message.retain:
            return False

        payload = message.payload

        if (
            not isinstance(payload, bytes)
            or not 0 < len(payload) <= MAX_BATCH_BYTES
        ):
            return False

        try:

            self.queue.put_nowait(payload)

        except asyncio.QueueFull:

            self.dropped += 1
            return False

        self.accepted += 1

        return True

    def _store(self, payload):

        if (
            shutil.disk_usage(
                self.receiver.path.parent
            ).free < MIN_FREE_BYTES
        ):

            raise OSError(
                "Insufficient historical archive storage"
            )

        return self.receiver.receive(
            device=self.device,
            source=self.source,
            payload=payload,
        )

    async def run(self):

        while True:

            payload = await self.queue.get()

            try:

                if payload is None:
                    return

                acknowledgement = await self.execute(
                    partial(self._store, payload)
                )

                if not self.accepting:
                    continue

                await self.publish(
                    self.ack_topic,
                    encode_json(acknowledgement),
                )

                self.completed += 1

            except Exception as error:

                self.failed += 1

                # Do not log raw telemetry or GPS data.
                _LOGGER.warning(
                    "JeepOS historical reception failed: %s",
                    type(error).__name__,
                )

            finally:

                self.queue.task_done()

    def stop(self):

        if not self.accepting:
            return

        self.accepting = False

        while True:

            try:

                self.queue.get_nowait()
                self.queue.task_done()

                self.dropped += 1

            except asyncio.QueueEmpty:

                break

        self.queue.put_nowait(None)

    def statistics(self):

        return {
            "accepted": self.accepted,
            "completed": self.completed,
            "failed": self.failed,
            "dropped": self.dropped,
        }

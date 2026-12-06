"""Offline tests for native Home Assistant historical reception."""

import asyncio
import json
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from custom_components.jeepos.bridge import HistoryBridge

from custom_components.jeepos.receiver import (
    HistoryReceiver,
)

from src.history.delivery import DeliveryQueue
from src.history.store import HistoryStore

from test_history_delivery import new_record


class TestHomeAssistantBridge(
    unittest.IsolatedAsyncioTestCase
):

    async def asyncSetUp(self):

        directory = tempfile.TemporaryDirectory()

        self.addCleanup(directory.cleanup)

        path = Path(directory.name)

        self.sender_path = path / "sender.sqlite3"
        self.receiver_path = path / "receiver.sqlite3"

        with HistoryStore(self.sender_path) as store:

            store.append_many([
                new_record("simulator")
                for _ in range(3)
            ])

        self.queue = DeliveryQueue(
            self.sender_path,
            source="simulator",
        )

        self.receiver = HistoryReceiver(
            self.receiver_path
        )

        self.messages = []

        async def publish(topic, payload):

            self.messages.append(
                (topic, json.loads(payload))
            )

        self.publish = AsyncMock(
            side_effect=publish
        )

        self.bridge = HistoryBridge(
            self.receiver,
            device="wrangler",
            source="simulator",
            execute=asyncio.to_thread,
            publish=self.publish,
        )

        self.batch = self.queue.next_batch()

        self.worker = None

        capacity = patch(
            "custom_components.jeepos.bridge.MIN_FREE_BYTES",
            0,
        )

        capacity.start()

        self.addCleanup(capacity.stop)

    async def asyncTearDown(self):

        self.bridge.stop()

        if self.worker is not None:

            await asyncio.wait_for(
                self.worker,
                timeout=5,
            )

    def message(self, **changes):

        fields = {
            "topic": self.bridge.batch_topic,
            "retain": False,
            "payload": self.batch.payload,
        }

        fields.update(changes)

        return SimpleNamespace(**fields)

    def start_worker(self):

        self.worker = asyncio.create_task(
            self.bridge.run()
        )

    async def process(self, **changes):

        self.assertTrue(
            self.bridge.offer(
                self.message(**changes)
            )
        )

        await asyncio.wait_for(
            self.bridge.queue.join(),
            timeout=5,
        )

    def count(self):

        return self.receiver.count(
            device="wrangler",
            source="simulator",
        )

    async def test_successful_reception(self):

        self.start_worker()
        await self.process()

        self.assertEqual(self.count(), 3)

        topic, ack = self.messages[0]

        self.assertEqual(topic, self.bridge.ack_topic)

        self.assertEqual(
            self.queue.acknowledge(self.batch, ack),
            3,
        )

    async def test_duplicate_reception(self):

        self.start_worker()

        await self.process()
        await self.process()

        self.assertEqual(self.count(), 3)
        self.assertEqual(len(self.messages), 2)

    async def test_malformed_message(self):

        self.start_worker()

        await self.process(
            payload=b"invalid JSON"
        )

        self.assertEqual(self.count(), 0)
        self.publish.assert_not_called()

    async def test_wrong_topic(self):

        self.assertFalse(
            self.bridge.offer(
                self.message(topic="wrong/topic")
            )
        )

    async def test_retained_message(self):

        self.assertFalse(
            self.bridge.offer(
                self.message(retain=True)
            )
        )

    async def test_empty_payload(self):

        self.assertFalse(
            self.bridge.offer(
                self.message(payload=b"")
            )
        )

    async def test_nonbytes_payload(self):

        self.assertFalse(
            self.bridge.offer(
                self.message(payload="text")
            )
        )

    async def test_bounded_queue(self):

        for _ in range(16):

            self.assertTrue(
                self.bridge.offer(self.message())
            )

        self.assertFalse(
            self.bridge.offer(self.message())
        )

        self.assertEqual(
            self.bridge.statistics()["dropped"],
            1,
        )

    async def test_storage_failure_no_ack(self):

        self.start_worker()

        with patch.object(
            self.receiver,
            "receive",
            side_effect=OSError("disk failure"),
        ):

            await self.process()

        self.publish.assert_not_called()

        self.assertEqual(
            self.queue.statistics()["pending"],
            3,
        )

    async def test_low_space_no_ack(self):

        self.start_worker()

        with patch(
            "custom_components.jeepos.bridge.MIN_FREE_BYTES",
            2**63,
        ):

            await self.process()

        self.assertEqual(self.count(), 0)
        self.publish.assert_not_called()

    async def test_publish_failure_safe_storage(self):

        self.start_worker()

        self.publish.side_effect = OSError("offline")

        await self.process()

        self.assertEqual(self.count(), 3)

        self.assertEqual(
            self.queue.statistics()["pending"],
            3,
        )

    async def test_stop_rejects_new_messages(self):

        self.bridge.stop()

        self.assertFalse(
            self.bridge.offer(self.message())
        )

    async def test_ack_after_database_commit(self):

        async def verify(topic, payload):

            self.assertEqual(self.count(), 3)

        self.publish.side_effect = verify

        self.start_worker()

        await self.process()

        self.publish.assert_awaited_once()

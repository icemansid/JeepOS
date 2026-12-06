"""Offline regression tests for Home Assistant archive access."""

import asyncio
import sqlite3
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from custom_components.jeepos.archive_api import (
    LOCK_KEY,
    handle_list,
    handle_info,
    handle_query,
)

from custom_components.jeepos.delivery import build_batch
from custom_components.jeepos.receiver import HistoryReceiver


class TestArchiveAPI(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):

        directory = tempfile.TemporaryDirectory()

        self.addCleanup(directory.cleanup)

        self.path = Path(directory.name) / "archive.sqlite3"

        self.receiver = HistoryReceiver(self.path)

        self.entries = [
            SimpleNamespace(
                entry_id="simulator-entry",
                disabled_by=None,
                data={
                    "device": "wrangler",
                    "source": "simulator",
                },
            ),
            SimpleNamespace(
                entry_id="physical-entry",
                disabled_by=None,
                data={
                    "device": "wrangler",
                    "source": "obd",
                },
            ),
        ]

        self.hass = SimpleNamespace(
            data={
                LOCK_KEY: asyncio.Lock(),
            },
            config_entries=SimpleNamespace(
                async_entries=Mock(
                    return_value=self.entries,
                ),
            ),
            config=SimpleNamespace(
                path=Mock(
                    return_value=str(self.path),
                ),
            ),
            async_add_executor_job=AsyncMock(
                side_effect=lambda job: job(),
            ),
        )

        self.connection = SimpleNamespace(
            user=SimpleNamespace(is_admin=True),
            send_result=Mock(),
            send_error=Mock(),
        )

        self.message = {
            "id": 1,
            "entry_id": "simulator-entry",
            "start": "2026-12-06T12:00:00+00:00",
            "end": "2026-12-06T13:00:00+00:00",
        }

    def add_record(self, timestamp):

        record = {
            "record_id": str(uuid4()),
            "session_id": str(uuid4()),
            "boot_id": str(uuid4()),
            "observed_at": timestamp,
            "monotonic_ns": 1000000000,
            "clock_quality": "ntp",
            "source": "simulator",
            "connection_state": "connected",
            "payload": {
                "engine_rpm": 850,
                "vehicle_speed_mph": 0,
            },
        }

        batch = build_batch(
            "simulator",
            [record],
        )

        self.receiver.receive(
            device="wrangler",
            source="simulator",
            payload=batch.payload,
        )

    def result(self):

        return self.connection.send_result.call_args.args[1]

    def error_code(self):

        return self.connection.send_error.call_args.args[1]

    async def test_list_configured_archives(self):

        await handle_list(
            self.hass,
            self.connection,
            self.message,
        )

        result = self.result()

        self.assertEqual(
            len(result["archives"]),
            2,
        )

        self.assertEqual(result["max_points"], 5000)

        self.assertIn(
            "engine_rpm",
            result["measurements"],
        )

        self.hass.async_add_executor_job.assert_not_called()

    async def test_nonadministrator_rejected(self):

        self.connection.user.is_admin = False

        for handler in (
            handle_list,
            handle_info,
            handle_query,
        ):

            await handler(
                self.hass,
                self.connection,
                self.message,
            )

            self.assertEqual(
                self.error_code(),
                "unauthorized",
            )

        self.connection.send_result.assert_not_called()

        self.hass.async_add_executor_job.assert_not_called()

    async def test_unknown_archive_rejected(self):

        self.message["entry_id"] = "../../private"

        await handle_query(
            self.hass,
            self.connection,
            self.message,
        )

        self.assertEqual(self.error_code(), "not_found")

        self.hass.config.path.assert_not_called()

    async def test_disabled_archive_rejected(self):

        self.entries[0].disabled_by = "user"

        await handle_info(
            self.hass,
            self.connection,
            self.message,
        )

        self.assertEqual(self.error_code(), "not_found")

    async def test_empty_archive_summary(self):

        await handle_info(
            self.hass,
            self.connection,
            self.message,
        )

        self.assertEqual(self.result()["count"], 0)

        self.assertIsNone(
            self.result()["first_observation"]
        )

    async def test_archive_summary_timestamp_bounds(self):

        self.add_record("2026-12-06T12:30:00+00:00")

        self.add_record("2026-12-06T06:05:00-06:00")

        await handle_info(
            self.hass,
            self.connection,
            self.message,
        )

        result = self.result()

        self.assertEqual(result["count"], 2)

        self.assertEqual(
            result["first_observation"],
            "2026-12-06T12:05:00+00:00",
        )

        self.assertEqual(
            result["last_observation"],
            "2026-12-06T12:30:00+00:00",
        )

    async def test_actual_archive_query(self):

        self.add_record("2026-12-06T12:10:00+00:00")

        self.message["measurements"] = [
            "vehicle_speed_mph",
        ]

        await handle_query(
            self.hass,
            self.connection,
            self.message,
        )

        result = self.result()

        self.assertEqual(result["count"], 1)

        self.assertEqual(
            result["points"][0]["measurements"][
                "vehicle_speed_mph"
            ]["value"],
            0,
        )

        self.hass.config.path.assert_called_once_with(
            "jeepos_archive",
            "wrangler",
            "simulator.sqlite3",
        )

    async def test_invalid_query(self):

        self.message["end"] = "invalid"

        await handle_query(
            self.hass,
            self.connection,
            self.message,
        )

        self.assertEqual(
            self.error_code(),
            "invalid_query",
        )

    async def test_busy_archive(self):

        async with self.hass.data[LOCK_KEY]:

            await handle_query(
                self.hass,
                self.connection,
                self.message,
            )

        self.assertEqual(self.error_code(), "busy")

        self.hass.async_add_executor_job.assert_not_called()

    async def test_missing_database(self):

        self.hass.config.path.return_value = str(
            self.path.parent / "missing.sqlite3"
        )

        await handle_info(
            self.hass,
            self.connection,
            self.message,
        )

        self.assertEqual(
            self.error_code(),
            "archive_unavailable",
        )

    async def test_storage_failure(self):

        self.hass.async_add_executor_job.side_effect = (
            sqlite3.OperationalError(
                "private database details"
            )
        )

        await handle_info(
            self.hass,
            self.connection,
            self.message,
        )

        self.assertEqual(
            self.error_code(),
            "archive_unavailable",
        )

        self.assertNotIn(
            "private database details",
            str(self.connection.send_error.call_args),
        )

        self.assertFalse(
            self.hass.data[LOCK_KEY].locked()
        )

    async def test_integration_setup(self):

        from custom_components.jeepos import async_setup

        with patch(
            "custom_components.jeepos.archive_api.register_commands"
        ) as register:

            result = await async_setup(
                self.hass,
                {},
            )

            self.assertTrue(result)

            register.assert_called_once_with(
                self.hass,
            )


if __name__ == "__main__":
    unittest.main()

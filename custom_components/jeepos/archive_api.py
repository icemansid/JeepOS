"""Authenticated Home Assistant archive access."""

import asyncio
import logging
import sqlite3

from functools import partial

from .archive import (
    MAX_POINTS,
    MEASUREMENTS,
    archive_info,
    query_archive,
)

from .const import (
    DOMAIN,
    CONF_DEVICE,
    CONF_SOURCE,
    SUPPORTED_SOURCES,
)

from .mqtt_transport import history_topics


LOGGER = logging.getLogger(__name__)

LOCK_KEY = f"{DOMAIN}_archive_query_lock"


def authorized(connection, message):

    if not connection.user.is_admin:

        connection.send_error(
            message["id"],
            "unauthorized",
            "Administrator access required",
        )

        return False

    return True


def configured_archives(hass):

    archives = []

    for entry in hass.config_entries.async_entries(DOMAIN):

        if entry.disabled_by is not None:
            continue

        device = entry.data.get(CONF_DEVICE)
        source = entry.data.get(CONF_SOURCE)

        if (
            not isinstance(device, str)
            or not isinstance(source, str)
            or source not in SUPPORTED_SOURCES
        ):
            continue

        try:
            history_topics(device, source)

        except ValueError:
            continue

        archives.append({
            "entry_id": entry.entry_id,
            "device": device,
            "source": source,
        })

    return sorted(
        archives,
        key=lambda archive: (
            archive["device"],
            archive["source"],
        ),
    )


def find_archive(hass, entry_id):

    for archive in configured_archives(hass):

        if archive["entry_id"] == entry_id:
            return archive

    return None


async def handle_list(hass, connection, message):

    if not authorized(connection, message):
        return

    connection.send_result(
        message["id"],
        {
            "archives": configured_archives(hass),
            "max_points": MAX_POINTS,
            "max_hours": 24,
            "measurements": {
                name: {
                    "label": metadata[0],
                    "unit": metadata[1],
                }
                for name, metadata in MEASUREMENTS.items()
            },
        },
    )


async def execute_archive_request(
    hass,
    connection,
    message,
    operation,
    **arguments,
):

    if not authorized(connection, message):
        return

    archive = find_archive(
        hass,
        message["entry_id"],
    )

    if archive is None:

        connection.send_error(
            message["id"],
            "not_found",
            "Configured archive not found",
        )

        return

    device = archive["device"]
    source = archive["source"]

    # Database paths are derived exclusively from configuration.
    # A WebSocket caller cannot supply a filesystem path.

    database = hass.config.path(
        "jeepos_archive",
        device,
        f"{source}.sqlite3",
    )

    lock = hass.data[LOCK_KEY]

    if lock.locked():

        connection.send_error(
            message["id"],
            "busy",
            "Another archive query is running",
        )

        return

    async with lock:

        try:

            result = await hass.async_add_executor_job(
                partial(
                    operation,
                    database,
                    device=device,
                    source=source,
                    **arguments,
                )
            )

        except FileNotFoundError:

            connection.send_error(
                message["id"],
                "archive_unavailable",
                "Historical archive not yet available",
            )

            return

        except (ValueError, TypeError, OverflowError):

            connection.send_error(
                message["id"],
                "invalid_query",
                "Invalid historical query or archive format",
            )

            return

        except (sqlite3.Error, OSError) as error:

            LOGGER.warning(
                "Historical archive query failed: %s",
                type(error).__name__,
            )

            connection.send_error(
                message["id"],
                "archive_unavailable",
                "Historical archive query unavailable",
            )

            return

    connection.send_result(
        message["id"],
        result,
    )


async def handle_info(hass, connection, message):

    await execute_archive_request(
        hass,
        connection,
        message,
        archive_info,
    )


async def handle_query(hass, connection, message):

    await execute_archive_request(
        hass,
        connection,
        message,
        query_archive,
        start=message["start"],
        end=message["end"],
        measurements=message.get("measurements"),
        limit=message.get("limit", MAX_POINTS),
    )


def register_commands(hass):
    """Register commands once during integration setup."""

    from homeassistant.components import websocket_api

    try:

        import probatio as schema

    except ImportError:

        import voluptuous as schema

    if LOCK_KEY in hass.data:
        return

    commands = [
        (
            {
                schema.Required("type"): "jeepos/archive/list",
            },
            handle_list,
        ),
        (
            {
                schema.Required("type"): "jeepos/archive/info",
                schema.Required("entry_id"): str,
            },
            handle_info,
        ),
        (
            {
                schema.Required("type"): "jeepos/archive/query",
                schema.Required("entry_id"): str,
                schema.Required("start"): str,
                schema.Required("end"): str,
                schema.Optional("measurements"): [str],
                schema.Optional("limit"): int,
            },
            handle_query,
        ),
    ]

    for validation, handler in commands:

        command = websocket_api.async_response(handler)

        command = websocket_api.websocket_command(
            validation,
        )(command)

        command = websocket_api.require_admin(command)

        websocket_api.async_register_command(
            hass,
            command,
        )

    hass.data[LOCK_KEY] = asyncio.Lock()

    LOGGER.info("JeepOS historical archive API initialized")

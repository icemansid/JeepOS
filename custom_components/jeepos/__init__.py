"""Native JeepOS historical integration for Home Assistant."""

import logging


_LOGGER = logging.getLogger(__name__)


async def async_setup(hass, config):
    """Initialize shared historical archive commands."""

    from .archive_api import register_commands

    register_commands(hass)

    return True


async def async_setup_entry(hass, entry):

    from homeassistant.components import mqtt
    from homeassistant.core import callback
    from homeassistant.exceptions import ConfigEntryNotReady

    from .bridge import HistoryBridge

    from .const import (
        CONF_DEVICE,
        CONF_SOURCE,
    )

    from .mqtt_transport import history_topics
    from .receiver import HistoryReceiver

    device = entry.data[CONF_DEVICE]
    source = entry.data[CONF_SOURCE]

    history_topics(device, source)

    if not await mqtt.async_wait_for_mqtt_client(hass):

        raise ConfigEntryNotReady(
            "MQTT connection unavailable"
        )

    database = hass.config.path(
        "jeepos_archive",
        device,
        f"{source}.sqlite3",
    )

    try:

        receiver = await hass.async_add_executor_job(
            HistoryReceiver,
            database,
        )

    except Exception as error:

        raise ConfigEntryNotReady(
            "JeepOS archive unavailable"
        ) from error

    async def publish(topic, payload):

        await mqtt.async_publish(
            hass,
            topic,
            payload,
            qos=1,
            retain=False,
        )

    bridge = HistoryBridge(
        receiver,
        device=device,
        source=source,
        execute=hass.async_add_executor_job,
        publish=publish,
    )

    @callback
    def received(message):

        bridge.offer(message)

    unsubscribe = await mqtt.async_subscribe(
        hass,
        bridge.batch_topic,
        received,
        qos=1,
        encoding=None,
    )

    try:

        worker = entry.async_create_background_task(
            hass,
            bridge.run(),
            "JeepOS historical receiver",
        )

    except Exception:

        unsubscribe()
        bridge.stop()
        raise

    entry.runtime_data = (
        bridge,
        unsubscribe,
        worker,
    )

    _LOGGER.info(
        "JeepOS historical receiver initialized for %s",
        device,
    )

    return True


async def async_unload_entry(hass, entry):

    bridge, unsubscribe, worker = entry.runtime_data

    unsubscribe()

    bridge.stop()

    await worker

    _LOGGER.info(
        "JeepOS receiver stopped: %s",
        bridge.statistics(),
    )

    return True

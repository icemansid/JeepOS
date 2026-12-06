"""Independent MQTT transport for historical observations."""

import json
import math
import re
import time

from queue import Empty, Full, Queue
from threading import Event


MAX_ACK_BYTES = 16 * 1024

IDENTIFIER = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}"
)


class TransportError(RuntimeError):
    """Historical transport could not complete delivery."""


def history_topics(device, source="obd"):

    if not isinstance(device, str):
        raise ValueError("Invalid device identifier")

    if not IDENTIFIER.fullmatch(device):
        raise ValueError("Invalid device identifier")

    if source not in {"obd", "simulator", "mock"}:
        raise ValueError("Invalid historical source")

    base = f"jeepos/v1/{device}/{source}/history"

    return (
        f"{base}/batch",
        f"{base}/ack",
    )


class MQTTTransport:
    """Single-session historical upload transport.

    A new upload session is required after connection loss.
    Unacknowledged observations remain in SQLite.
    """

    def __init__(
        self,
        *,
        host,
        port=8883,
        device="wrangler",
        source="obd",
        username=None,
        password=None,
        tls=True,
        allow_insecure=False,
        timeout=15.0,
        mqtt_module=None,
    ):

        if not isinstance(host, str) or not host.strip():
            raise ValueError("Invalid MQTT host")

        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid MQTT port")

        if not math.isfinite(timeout) or not 0 < timeout <= 120:
            raise ValueError("Invalid MQTT timeout")

        if not tls and not allow_insecure:
            raise ValueError(
                "Unencrypted MQTT requires explicit authorization"
            )

        if password is not None and not username:
            raise ValueError("MQTT username required")

        self.publish_topic, self.ack_topic = history_topics(
            device,
            source,
        )

        self.host = host
        self.port = port
        self.source = source
        self.timeout = timeout

        self._ready = Event()
        self._messages = Queue(maxsize=16)

        self._connected = False
        self._started = False
        self._closed = False
        self._failure = None

        if mqtt_module is None:

            try:

                import paho.mqtt.client as mqtt_module

            except ImportError as error:

                raise TransportError(
                    "Optional paho-mqtt dependency not installed"
                ) from error

        self.client = mqtt_module.Client(
            callback_api_version=(
                mqtt_module.CallbackAPIVersion.VERSION2
            ),
            protocol=mqtt_module.MQTTv311,
            clean_session=True,
            reconnect_on_failure=False,
        )

        self.client.connect_timeout = timeout

        if username is not None:

            self.client.username_pw_set(
                username,
                password,
            )

        if tls:

            self.client.tls_set()

        self.client.on_connect = self._on_connect
        self.client.on_connect_fail = self._on_connect_fail
        self.client.on_disconnect = self._on_disconnect
        self.client.on_subscribe = self._on_subscribe
        self.client.on_message = self._on_message

    def _fail(self, message):

        self._failure = message
        self._connected = False
        self._ready.set()

    def _on_connect(
        self,
        client,
        userdata,
        flags,
        reason_code,
        properties,
    ):

        if reason_code != 0:

            self._fail("MQTT connection rejected")
            return

        result, _ = client.subscribe(
            self.ack_topic,
            qos=1,
        )

        if result != 0:

            self._fail(
                "MQTT acknowledgement subscription failed"
            )

    def _on_subscribe(
        self,
        client,
        userdata,
        mid,
        reason_codes,
        properties,
    ):

        if not reason_codes or any(
            code != 1
            for code in reason_codes
        ):

            self._fail(
                "MQTT QoS 1 subscription rejected"
            )

            return

        self._connected = True
        self._ready.set()

    def _on_connect_fail(self, client, userdata):

        self._fail("MQTT connection unavailable")

    def _on_disconnect(
        self,
        client,
        userdata,
        flags,
        reason_code,
        properties,
    ):

        self._fail("MQTT connection closed")

    def _on_message(self, client, userdata, message):

        if message.topic != self.ack_topic:
            return

        if message.retain:
            return

        if len(message.payload) > MAX_ACK_BYTES:
            return

        try:

            acknowledgement = json.loads(
                message.payload
            )

        except (
            ValueError,
            UnicodeError,
            RecursionError,
        ):

            return

        if not isinstance(acknowledgement, dict):
            return

        try:

            self._messages.put_nowait(
                acknowledgement
            )

        except Full:

            # Never block the MQTT network thread.
            pass

    def open(self):

        if self._started or self._closed:

            raise TransportError(
                "MQTT transport cannot be reused"
            )

        try:

            self.client.connect_async(
                self.host,
                self.port,
                keepalive=30,
            )

            result = self.client.loop_start()

            if result != 0:

                raise TransportError(
                    "MQTT network worker failed to start"
                )

            self._started = True

            if not self._ready.wait(self.timeout):

                raise TransportError(
                    "MQTT connection timed out"
                )

            if not self._connected:

                raise TransportError(
                    self._failure or "MQTT unavailable"
                )

        except Exception:

            self.close()
            raise

    def exchange(self, batch):
        """Publish a batch and wait for receiver confirmation."""

        if not self._connected:

            raise TransportError(
                "MQTT transport is not connected"
            )

        if batch.source != self.source:

            raise TransportError(
                "Historical source mismatch"
            )

        # Discard old messages from earlier exchanges.
        while True:

            try:

                self._messages.get_nowait()

            except Empty:

                break

        result = self.client.publish(
            self.publish_topic,
            batch.payload,
            qos=1,
            retain=False,
        )

        if result.rc != 0:

            raise TransportError(
                "MQTT publish failed"
            )

        deadline = time.monotonic() + self.timeout

        while True:

            remaining = deadline - time.monotonic()

            if remaining <= 0:

                raise TransportError(
                    "Receiver storage acknowledgement timed out"
                )

            try:

                acknowledgement = self._messages.get(
                    timeout=min(0.1, remaining)
                )

            except Empty:

                if not self._connected:

                    raise TransportError(
                        "MQTT disconnected before acknowledgement"
                    )

                continue

            if (
                acknowledgement.get("batch_id")
                != batch.batch_id
            ):
                continue

            return acknowledgement

    def close(self):

        if self._closed:
            return

        self._closed = True

        try:

            self.client.disconnect()

        finally:

            if self._started:

                self.client.loop_stop()

            self._started = False
            self._connected = False

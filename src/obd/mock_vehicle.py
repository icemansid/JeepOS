from src.obd.cache import TelemetryCache
from src.obd.sensors import SENSORS
from src.obd.profiles import (
    DEFAULT_PROFILE,
    get_polling_profile,
)
from src.obd.health import ConnectionHealth, ConnectionState
from src.obd.mock_reader import MockSensorReader
from src.obd.poller import SensorPoller
from src.obd.source import VehicleDataSource
from src.obd.telemetry import VehicleTelemetry


class MockVehicle(VehicleDataSource):
    """Simulated vehicle using realistic OBD-II polling."""

    def __init__(
        self,
        engine_running=True,
        failure_rate=0.05,
        simulate_latency=True,
        polling_profile=DEFAULT_PROFILE,
    ):
        self.polling_profile = polling_profile
        self.configs = get_polling_profile(polling_profile)
        self.cache = TelemetryCache(self.configs)
        self.health = ConnectionHealth()

        self.reader = MockSensorReader(
            failure_rate=failure_rate,
            simulate_latency=simulate_latency,
        )

        self.reader.engine_running = engine_running

        self.poller = SensorPoller(
            self.cache,
            self._read_sensor,
        )

    def _read_sensor(self, name):
        try:
            value = self.reader(name)

            if name in SENSORS and name != "battery_voltage":
                if value is None:
                    self.health.record_failure()
                else:
                    self.health.record_success()

            return value

        except Exception:
            if name in SENSORS and name != "battery_voltage":
                self.health.record_failure()
            raise

    def connect(self) -> bool:
        if self.poller.is_running():
            return True

        self.cache.reset()
        self.health.reset()
        self.reader.connected = True
        self.poller.start()

        return True

    def disconnect(self) -> None:
        if not self.poller.stop():
            raise RuntimeError("Mock polling shutdown timed out")

        self.reader.connected = False

    def state(self) -> ConnectionState:
        if not self.poller.is_running():
            return ConnectionState.DISCONNECTED

        return self.health.state()

    def is_connected(self) -> bool:
        return self.state() in (
            ConnectionState.CONNECTED,
            ConnectionState.DEGRADED,
        )

    def read(self) -> VehicleTelemetry:
        return self.cache.snapshot()

    def statistics(self) -> dict:
        return self.cache.statistics()

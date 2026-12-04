import time

from rich.live import Live
from rich.table import Table

from src.obd.cache import TelemetryCache
from src.obd.poller import SensorPoller
from src.obd.mock_reader import MockSensorReader
from src.obd.sensors import SENSORS


def render(cache):
    snapshot = cache.snapshot()
    stats = cache.statistics()

    table = Table(
        title="JeepOS Background Polling Test"
    )

    table.add_column("Sensor")
    table.add_column("Value", justify="right")
    table.add_column("Age", justify="right")
    table.add_column("Status")
    table.add_column("Success", justify="right")
    table.add_column("Failed", justify="right")

    for name, config in SENSORS.items():
        sensor = snapshot.sensors[name]

        age = sensor.age_seconds()
        status = sensor.status(config.stale_after)

        colors = {
            "fresh": "green",
            "stale": "yellow",
            "unavailable": "red",
            "unsupported": "dim",
        }

        color = colors[status.value]

        value = (
            f"{sensor.value:.2f} {config.unit}"
            if sensor.value is not None
            else "--"
        )

        table.add_row(
            name,
            value,
            f"{age:.2f}s" if age is not None else "--",
            f"[{color}]{status.value.upper()}[/{color}]",
            str(sensor.successful_requests),
            str(sensor.failed_requests),
        )

    rate = stats["success_rate"]

    table.caption = (
        f"Requests: {stats['total_requests']} | "
        f"Success rate: {rate:.1f}% | Ctrl+C to exit"
        if rate is not None
        else "Waiting for sensor data..."
    )

    return table


def main():
    cache = TelemetryCache()

    reader = MockSensorReader(
        failure_rate=0.05,
        simulate_latency=True,
    )

    poller = SensorPoller(cache, reader)
    poller.start()

    try:
        with Live(
            render(cache),
            refresh_per_second=4,
            screen=True,
        ) as live:

            while True:
                live.update(render(cache))
                time.sleep(0.25)

    except KeyboardInterrupt:
        print("Polling demonstration stopped.")

    finally:
        if poller.stop():
            print("Polling engine stopped.")
        else:
            print("Polling engine shutdown timed out.")

        print(cache.statistics())


if __name__ == "__main__":
    main()

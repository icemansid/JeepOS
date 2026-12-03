
from datetime import datetime, timezone, timedelta

from src.obd.telemetry import VehicleTelemetry


def main():
    telemetry = VehicleTelemetry(
        timestamp=datetime.now(timezone.utc),
        engine_rpm=850,
        vehicle_speed_mph=0,
        coolant_temp_f=190,
        intake_temp_f=75,
        throttle_position_pct=3.5,
        engine_load_pct=18,
        battery_voltage=14.2,
    )

    print("=== JEEP TELEMETRY TEST ===")

    for key, value in telemetry.as_dict().items():
        print(f"{key}: {value}")

    print(f"\nData age: {telemetry.age_seconds():.3f} seconds")
    print(f"Data stale: {telemetry.is_stale()}")

    empty = VehicleTelemetry.empty()
    print(f"\nEmpty telemetry: {empty.as_dict()}")


if __name__ == "__main__":
    main()

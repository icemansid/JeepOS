import time

from src.obd.simulator import SimulatedVehicle


def main():
    vehicle = SimulatedVehicle(engine_running=True)
    vehicle.connect()

    print("=== JEEP SIMULATOR TEST ===")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            telemetry = vehicle.read()

            print(
                f"RPM: {telemetry.engine_rpm:4} | "
                f"Speed: {telemetry.vehicle_speed_mph:5.1f} MPH | "
                f"Coolant: {telemetry.coolant_temp_f:5.1f} F | "
                f"Throttle: {telemetry.throttle_position_pct:4.1f}% | "
                f"Load: {telemetry.engine_load_pct:4.1f}% | "
                f"Voltage: {telemetry.battery_voltage:.2f} V"
            )

            time.sleep(1)

    except KeyboardInterrupt:
        print("\nSimulator stopped.")
    finally:
        vehicle.disconnect()


if __name__ == "__main__":
    main()

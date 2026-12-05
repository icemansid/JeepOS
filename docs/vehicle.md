# JeepOS Vehicle Configuration

## Vehicle

- Year: 2004
- Manufacturer: Jeep
- Model: Wrangler
- Engine: 4.0L inline-six
- Diagnostic protocol: SAE J1850 VPW
- Protocol ID: 2
- Vehicle bus speed: 10.4 kbps

## OBD-II Adapter

- Manufacturer: Vgate
- Model: vLinker FS
- USB chipset: FTDI FT-X
- USB ID: 0403:6015
- Serial baud rate: 115200
- Linux driver: ftdi_sio
- ELM identification: ELM327 v2.3
- STN identification: STN1170 v4.3.2

The ELM and STN identification values are reported by
the adapter and do not independently verify its
internal hardware.

## Serial Device Configuration

The verified adapter supports automatic discovery.

Inspect available persistent serial device paths:

    ls -l /dev/serial/by-id/

Example persistent device path:

    /dev/serial/by-id/usb-www.vgatemall.com_vLinker_FS_YOUR-SERIAL-if00-port0

The serial number varies between individual adapters.

An explicit port can be configured using `--port` or
the `JEEPOS_OBD_PORT` environment variable.

## Verified Vehicle Compatibility

Integrated physical vehicle validation was completed
on December 5, 2026 using the Raspberry Pi 3 and
Vgate vLinker FS USB adapter.

The production application successfully established
ECU communication using SAE J1850 VPW and discovered
48 supported python-obd commands with the ignition
enabled.

All nine implemented telemetry measurements were
successfully observed.

| Measurement | Diagnostic command | Validated |
|---|---|---|
| Engine speed | 010C | Yes |
| Vehicle speed | 010D | Yes, stationary |
| Throttle position | 0111 | Yes |
| Battery voltage | ATRV | Yes |
| Engine load | 0104 | Yes |
| Manifold absolute pressure | 010B | Yes |
| Ignition timing | 010E | Yes |
| Coolant temperature | 0105 | Yes |
| Intake air temperature | 010F | Yes |

Battery voltage is measured by the OBD-II adapter
and is not an ECU-reported voltage measurement.

Both ignition-on, engine-off and engine-running
operation were successfully validated.

## Physical Vehicle Diagnostics

Activate the project virtual environment:

    cd ~/jeep-display
    source .venv/bin/activate

Stop any running JeepOS service before accessing
the OBD-II adapter manually:

    sudo systemctl stop jeepos.service

Verify adapter discovery and communication:

    python -m tests.test_adapter

With the vehicle stationary and ignition enabled,
verify ECU connectivity and supported measurements:

    python -m tests.test_vehicle

Run the integrated physical vehicle terminal dashboard:

    python -m src.main --source obd --display terminal

Use Ctrl+C to terminate the application gracefully.

Only one application should access the OBD-II adapter
at a time.

Perform engine-running tests in a safely ventilated
location with the vehicle stationary and secured.

## Performance Benchmark

Date: December 3, 2026
Samples per command: 10

| Command | Average ms | Success |
|---|---:|---:|
| RPM | 129.4 | 9/10 |
| SPEED | 121.4 | 10/10 |
| THROTTLE_POS | 110.2 | 10/10 |
| ENGINE_LOAD | 94.2 | 10/10 |
| COOLANT_TEMP | 97.4 | 10/10 |
| INTAKE_TEMP | 94.2 | 10/10 |
| INTAKE_PRESSURE | 94.3 | 10/10 |
| TIMING_ADVANCE | 95.9 | 10/10 |
| ELM_VOLTAGE | 15.8 | 10/10 |

Overall success rate: 98.9%

## Extended Physical Vehicle Performance

Date: December 5, 2026

| Measurement | Result |
|---|---:|
| Total telemetry requests | 1859 |
| Successful requests | 1847 |
| Failed requests | 12 |
| Request success rate | 99.4% |
| Telemetry measurements validated | 9 of 9 |
| Process resident memory | Approximately 34 MiB |
| Process CPU utilization | Approximately 36-40% |

CPU utilization is expressed relative to one logical
CPU rather than total four-core system capacity.

All nine telemetry measurements were displayed with
fresh status at the recorded observation point.

Intermittent J1850 BUS ERROR messages were observed.
Some error messages accompanied usable response data.

The underlying cause of the periodic communication
errors remains under investigation.

## Physical Connection Recovery

The following recovery scenarios were successfully
validated without restarting the application:

- Ignition interruption and restoration.
- Physical USB adapter disconnection.
- Automatic USB adapter rediscovery.
- USB adapter reinsertion into a different physical port.
- Restoration of all nine telemetry measurements.

The configured reconnection delay was five seconds.

Recovery after final USB adapter insertion occurred
in approximately seven seconds.

Recovery with a changed Linux serial device name
was not independently validated.

Physical vehicle operation was also validated using
a temporary systemd service override with the OBD-II
source and terminal display backend.

The service automatically established ECU communication
after ignition-off startup and stopped gracefully
without unexpected systemd restarts.

## Unsupported Commands

- FUEL_LEVEL
- CONTROL_MODULE_VOLTAGE
- RUN_TIME

## Design Considerations

- Sequential OBD-II requests.
- Prioritized sensor polling.
- Independent display refresh rate.
- Individual sensor freshness tracking.
- Read-only diagnostic operations.
- Automatic connection recovery.
- Missing readings must not be interpreted as zero.

## Known Limitations

- Physical testing was performed on a stationary vehicle.
- Moving-vehicle speed accuracy remains unverified.
- Native graphical operation with live vehicle telemetry
  remains unverified.
- Composite video output remains unverified.
- Periodic J1850 communication errors require investigation.
- Ignition-off sensor classification requires refinement.
- Adapter connectivity must be distinguished from ECU
  connectivity.
- Actual engine oil pressure is not currently implemented.
- Low observed resting battery voltage requires independent
  verification of the vehicle battery condition.
- Long-term unattended vehicle operation remains unverified.
- Automotive power management remains under development.

## Additional Documentation

- [Physical Vehicle Validation Report](validation.md)
- [Installation Guide](installation.md)
- [Systemd Service Guide](systemd.md)
- [Project README](../README.md)

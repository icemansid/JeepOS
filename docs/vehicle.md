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

## Comprehensive OBD-II Diagnostic Inventory

An expanded read-only diagnostic investigation
was completed on December 5, 2026.

The investigation identified 48 library-supported
commands, of which 47 were permitted by the
read-only diagnostic utility.

All 21 discovered Mode 01 commands returned
data with the engine running.

Additional verified diagnostic capabilities include:

| Measurement | Command | Verified |
|---|---|---|
| Short-term fuel trim Bank 1 | 0106 | Yes |
| Long-term fuel trim Bank 1 | 0107 | Yes |
| Short-term fuel trim Bank 2 | 0108 | Yes |
| Long-term fuel trim Bank 2 | 0109 | Yes |
| Oxygen sensor B1S1 voltage | 0114 | Yes |
| Oxygen sensor B1S2 voltage | 0115 | Yes |
| Oxygen sensor B2S1 voltage | 0118 | Yes |
| Oxygen sensor B2S2 voltage | 0119 | Yes |
| Fuel system status | 0103 | Yes |
| Oxygen sensor configuration | 0113 | Response received |
| OBD compliance standard | 011C | Yes |
| MIL and readiness status | 0101 | Decoding required |
| Stored trouble codes | 03 | Empty list returned |
| Pending trouble codes | 07 | Empty list returned |

Phase 13C implements fuel trims, fuel system status,
MIL status and emissions readiness in an optional
diagnostics polling profile.

Combined physical validation remains pending.
Continuous oxygen sensor voltage polling and dedicated
DTC retrieval remain deferred.

See the [Polling Profiles Guide](polling-profiles.md).

### Extended Fuel System Sampling

An approximately 30-second warm-idle sampling
test produced the following results:

| Measurement | Result |
|---|---:|
| Total requests | 282 |
| Successful requests | 280 |
| No-data responses | 2 |
| Request success rate | 99.29% |
| Request throughput | 9.38 per second |
| Mean oxygen sensor response | 96.34 ms |
| Mean fuel trim response | 99.71 ms |

Both reported fuel systems operated in closed
loop during all six fuel status observations.

All four oxygen sensors and all four fuel trim
measurements returned usable data.

### Polling Capacity

The previous production polling benchmark
estimated sequential polling utilization
at approximately 80.7%.

Adding fuel trim, fuel system status, and
MIL monitoring at proposed reduced polling
frequencies would increase estimated
utilization to approximately 87.5%.

Continuously polling all four oxygen sensors
at one-second intervals would require
approximately 38.5% additional polling time.

Separate polling profiles are recommended
to preserve primary dashboard responsiveness.

These estimates are not measurements of
physical vehicle bus occupancy.

Combined production polling workloads
remain unverified.

See the [OBD-II Diagnostic Inventory](obd-inventory.md)
for the complete investigation, measurements,
response time benchmarks, and recommendations.

## Phase 13B Communication Improvements

The communication architecture has been enhanced
to distinguish adapter connectivity from verified
ECU communication.

The application supports adapter-only voltage
polling, automatic ECU recovery, verified sensor
capability discovery, and cumulative communication
statistics across supervised reconnections.

Offline historical response replay demonstrated
a 98.99% decoding rate across 4257 ECU telemetry
responses.

All 84 mixed BUS ERROR responses containing usable
diagnostic data decoded identically to their
data-only equivalents.

The underlying cause of the periodic communication
errors remains unconfirmed.

The modified application has passed automated
regression testing but requires additional physical
vehicle validation.

See the [Communication Reliability and Recovery Report](communication-recovery.md)
for detailed results.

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
- Additional diagnostic measurements are not yet
  implemented in the production application.
- Legacy Mode 06 monitoring is restricted by the
  installed python-OBD library.
- Freeze-frame data validity requires further investigation.
- Mode 09 supported PID discovery produced inconsistent
  responses.
- MIL and emissions readiness status require improved
  decoding and serialization.
- Combined diagnostic polling workloads require
  physical vehicle validation.
- Manufacturer-specific diagnostic capabilities
  remain unexplored.

## Additional Documentation

- [OBD-II Diagnostic Inventory](obd-inventory.md)
- [Physical Vehicle Validation Report](validation.md)
- [Installation Guide](installation.md)
- [Systemd Service Guide](systemd.md)
- [Project README](../README.md)


## Vehicle-Specific Throttle Calibration

The factory ECU reports absolute throttle position
using Mode 01 PID 11.

Physical testing on December 5, 2026 established
the following calibration endpoints:

| Position | Raw PID byte | ECU percentage | Dashboard percentage |
|---|---:|---:|---:|
| Fully closed | 30 | 11.7647% | 0% |
| Fully open | 190 | 74.5098% | 100% |

The initial calibration investigation captured
82 valid throttle samples, including 71 samples
at the closed endpoint and eight samples at the
fully open endpoint.

The dashboard normalizes physical throttle travel:

    normalized = 100 * (raw_byte - closed_raw) / (open_raw - closed_raw)

The result is constrained to the range 0-100%.

### Configuration

| Environment variable | Default |
|---|---:|
| JEEPOS_THROTTLE_CLOSED_RAW | 30 |
| JEEPOS_THROTTLE_OPEN_RAW | 190 |

Alternative endpoints can be supplied when launching
JeepOS:

    JEEPOS_THROTTLE_CLOSED_RAW=30 JEEPOS_THROTTLE_OPEN_RAW=190 python -m src.main --source obd --display terminal

Calibration endpoints must satisfy:

    0 <= closed_raw < open_raw <= 255

Setting the endpoints to 0 and 255 restores the
original ECU percentage mapping.

Calibration is applied only to physical OBD throttle
measurements presented by the terminal and graphical
dashboards.

Original telemetry values, timestamps, communication
statistics, and sensor availability remain unchanged.

Simulator and mock-source measurements are not modified.

Calibration does not change ECU configuration,
throttle control, or diagnostic polling frequency.

### Physical Calibration Validation

A subsequent physical test captured an ECU throttle
range of 11.7647% to 74.9020%.

The normalized range was verified as 0% to 100%.
The slightly higher maximum was correctly constrained
to 100%.

Missing throttle values remained unavailable during
adapter-only operation rather than being presented
as zero.

Twenty-three automated calibration tests passed.
The complete regression suite passed all 612 tests.

Physical calibration values were validated through
temporary application snapshot instrumentation.
Graphical output remains subject to physical display
integration testing.

See the [Communication Recovery Guide](communication-recovery.md)
for detailed physical revalidation results.

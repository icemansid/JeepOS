# JeepOS Physical Vehicle Validation

## 1. Overview

Validation date: December 5, 2026

This document records integrated physical vehicle testing
of the JeepOS telemetry engine, connection recovery,
terminal dashboard, persistent logging, and systemd service.

Testing was performed on a stationary vehicle using the
production application and physical OBD-II hardware.

No application source code changes were required during
this validation phase.

## 2. Test Environment

| Component | Configuration |
|---|---|
| Vehicle | 2004 Jeep Wrangler |
| Engine | 4.0L inline-six |
| Diagnostic protocol | SAE J1850 VPW |
| Protocol ID | 2 |
| Vehicle bus speed | 10.4 kbps |
| Computer | Raspberry Pi 3 |
| Architecture | ARM64 |
| Operating system | Raspberry Pi OS Lite, Debian 13 |
| Python | 3.13.5 |
| OBD-II adapter | Vgate vLinker FS USB |
| USB interface | FTDI |
| USB vendor/product ID | 0403:6015 |
| Serial baud rate | 115200 |
| python-obd | 0.7.3 |
| Display backend | Terminal |
| Administration | SSH |
| Application baseline | 9f12a08 |

Native graphical output was not used during this
validation session.

## 3. Validation Objectives

| Objective | Result |
|---|---|
| Physical hardware and software baseline | Passed |
| Automatic USB adapter discovery | Passed |
| Physical ECU connection | Passed |
| All nine telemetry measurements | Passed |
| Ignition-on, engine-off operation | Passed |
| Engine-running operation | Passed |
| Extended telemetry polling | Passed with observations |
| ECU communication interruption recovery | Passed |
| USB disconnection and reconnection | Passed |
| Physical application graceful shutdown | Passed |
| Vehicle-mode systemd operation | Passed |

Documentation and publication are tracked separately
from physical test execution.

## 4. Adapter and ECU Discovery

The Vgate vLinker FS adapter was automatically discovered
without an explicit serial device configuration.

The adapter reported the following identification:

- ELM327 v2.3
- STN1170 v4.3.2

These values represent adapter-reported identification
rather than independent verification of internal hardware.

With the ignition enabled, python-obd discovered
48 supported commands using SAE J1850 VPW.

With the ignition disabled, the adapter remained accessible
but the ECU did not provide valid supported-PID responses.

Adapter connectivity alone is therefore insufficient
to establish vehicle communication health.

## 5. Telemetry Validation

All nine implemented telemetry measurements were
successfully observed using the physical vehicle.

| Measurement | Command | Result |
|---|---|---|
| Engine speed | 010C | Passed |
| Vehicle speed | 010D | Passed |
| Throttle position | 0111 | Passed |
| Battery voltage | ATRV | Passed |
| Engine load | 0104 | Passed |
| Manifold absolute pressure | 010B | Passed |
| Ignition timing | 010E | Passed |
| Coolant temperature | 0105 | Passed |
| Intake air temperature | 010F | Passed |

Battery voltage is measured by the OBD-II adapter
rather than through an ECU voltage PID.

### Ignition-On, Engine-Off

The application successfully displayed physical telemetry
with the ignition enabled and engine stopped.

Representative observations included:

- Engine speed of 0 RPM.
- Vehicle speed of 0 MPH.
- Engine load of 0 percent.
- Manifold pressure near atmospheric pressure.
- Available coolant and intake air temperatures.
- Available throttle position and battery voltage.

Zero engine speed and vehicle speed were represented
as valid measurements rather than unavailable data.

### Engine Running

The application successfully displayed all nine
measurements with the engine running.

Representative observations included:

- Nonzero engine speed.
- Increasing coolant temperature during warm-up.
- Reduced manifold pressure during idle.
- Charging voltage of approximately 14.0 to 14.1 V.
- Valid ignition timing and engine load measurements.
- Fresh status for all nine telemetry measurements.

Vehicle speed remained zero during stationary testing.

Dynamic vehicle speed accuracy has not been validated.

### Unsupported Commands

The following commands were not reported as supported
by the tested vehicle:

- FUEL_LEVEL
- CONTROL_MODULE_VOLTAGE
- RUN_TIME

Actual engine oil pressure is not currently implemented
as a JeepOS telemetry measurement.

## 6. Extended Polling Performance

An extended interactive polling session produced
the following application-level statistics:

| Measurement | Result |
|---|---:|
| Total requests | 1859 |
| Successful requests | 1847 |
| Failed requests | 12 |
| Success rate | 99.4% |

The application remained connected during the observed
extended polling session.

All nine telemetry measurements were displayed with
fresh status at the recorded observation point.

The exact duration of the extended polling session
was not independently measured.

### Raspberry Pi Resource Utilization

Representative measurements during interactive
physical vehicle operation:

| Measurement | Result |
|---|---|
| Process CPU utilization | Approximately 36-40% |
| Process resident memory | Approximately 34 MiB |
| Available system memory | Approximately 701 MiB |
| CPU temperature | 39.2 C |
| Thermal throttling | None reported |

Process CPU utilization is expressed relative to one
logical CPU, not total four-core system capacity.

These observations are specific to the tested hardware,
software configuration, and terminal display backend.

## 7. Vehicle Communication Errors

Raw diagnostic logging revealed intermittent
J1850 BUS ERROR messages.

A separate diagnostic log analysis produced:

| Measurement | Count |
|---|---:|
| Logged diagnostic commands | 2631 |
| BUS ERROR with accompanying response data | 50 |
| BUS ERROR without accompanying response data | 20 |
| NO DATA responses | 2 |
| Total observed error messages | 72 |

The observed error-message count was approximately
2.74 percent of the logged command count.

Raw error messages are not equivalent to failed
application-level telemetry requests.

Some BUS ERROR messages accompanied otherwise usable
vehicle response data.

Most observed intervals between BUS ERROR messages
were approximately 2.9 seconds or multiples of that
interval.

The periodic behavior requires additional investigation.
Its underlying cause has not been established.

The application continued polling without an unexpected
disconnect during the observed extended session.

The raw diagnostic analysis and application-level
success statistics represent different observation
windows and must not be combined into a single
request success rate.

## 8. ECU Communication Recovery

Vehicle communication was interrupted by disabling
the ignition while JeepOS remained running.

The application demonstrated the following behavior:

1. Detected loss of ECU communication.
2. Transitioned to degraded and reconnecting states.
3. Continued automatic connection attempts.
4. Re-established ECU communication after ignition recovery.
5. Resumed polling all nine telemetry measurements.

The application process remained unchanged throughout
the interruption and recovery.

The configured reconnection delay was five seconds.

The exact ignition-on-to-recovery interval was not
independently measured.

The final successful connection initialization took
approximately 2.1 seconds.

### Sensor Status Observation

During ignition-off recovery, ECU-dependent measurements
were temporarily classified as unsupported.

This classification should be improved to distinguish
temporarily unavailable ECU measurements from commands
that are genuinely unsupported by the vehicle.

No unavailable measurement should be interpreted as
a valid zero reading.

## 9. USB Adapter Recovery

The physical USB OBD-II adapter was disconnected
while JeepOS remained running.

The application:

- Detected communication loss.
- Transitioned to reconnecting.
- Continued automatic adapter discovery.
- Detected the adapter after reinsertion.
- Re-established ECU communication.
- Restored all nine telemetry measurements.

The adapter was reconnected using a different
physical USB port.

Recovery occurred approximately seven seconds after
the final adapter insertion.

The original application process remained active.

The Linux serial device name remained unchanged during
this test. Recovery with a changed serial device name
was not independently validated.

## 10. Graceful Interactive Shutdown

Graceful application shutdown was validated using
SIGINT during physical vehicle operation.

The application:

- Requested shutdown.
- Stopped vehicle polling.
- Closed the OBD-II connection.
- Transitioned to disconnected.
- Released the serial device.
- Exited with status 0.

Two observed shutdown sequences completed approximately
44 ms and 18 ms after the application logged receipt
of the shutdown signal.

These measurements do not represent total operating
system shutdown time.

## 11. Vehicle-Mode Systemd Validation

The installed systemd service was temporarily configured
to use the physical OBD-II source and terminal backend.

The temporary service configuration used:

    --source obd --display terminal

The existing non-root service account, persistent logging,
restart policy, and graceful shutdown configuration
were retained.

### Ignition-Off Startup

The service was started with the ignition disabled.

The application discovered the USB adapter but could
not establish valid ECU communication.

The connection supervisor continued automatic recovery
attempts while systemd reported the service as active.

No systemd restarts occurred.

### Automatic ECU Connection

After ignition recovery, the application automatically
established ECU communication without a service restart.

| Measurement | Result |
|---|---|
| Service state | Active |
| Application process | Unchanged |
| Supported commands discovered | 48 |
| Final connection initialization | 2.018 seconds |
| Systemd restarts | 0 |

The exact ignition-on timestamp was not recorded.

### Sustained Service Polling

All nine telemetry commands were observed in the
persistent service application log.

A recent 200-line log sample contained the following
198 polling requests:

| Measurement | Requests |
|---|---:|
| Engine speed | 51 |
| Vehicle speed | 50 |
| Throttle position | 25 |
| Battery voltage | 25 |
| Ignition timing | 13 |
| Engine load | 12 |
| Manifold pressure | 12 |
| Coolant temperature | 5 |
| Intake air temperature | 5 |
| Total | 198 |

The distribution was consistent with the configured
sensor scheduling priorities.

INFO-level logging confirmed polling activity but did
not independently verify every decoded measurement
or its freshness.

Actual measurement values and freshness were verified
during interactive physical vehicle testing.

### Service Resource Utilization

| Measurement | Result |
|---|---|
| Service runtime | Approximately 2 minutes |
| Average process CPU utilization | 7.7% |
| Process resident memory | 32.8 MiB |
| Process memory utilization | 3.6% |
| CPU temperature | 45.1 C |
| Thermal throttling | None reported |

Average CPU utilization includes the ignition-off
connection recovery period and is not a measurement
of sustained connected CPU utilization alone.

### Graceful Systemd Shutdown

| Measurement | Result |
|---|---|
| Total systemctl stop command duration | 476 ms |
| Application shutdown duration | 18 ms |
| Shutdown signal | SIGTERM |
| Application exit status | 0 |
| Service result | Success |
| Final service state | Inactive |
| Remaining application processes | None |
| Remaining serial port users | None |
| Unexpected service restarts | 0 |

Persistent application logging confirmed successful
shutdown and serial connection cleanup.

The service journal confirmed successful deactivation.

### Configuration Restoration

Following validation:

- The temporary vehicle-mode override was removed.
- The systemd manager configuration was reloaded.
- The restored service definition passed verification.
- The installed service matched the repository definition.
- The original simulator and graphics mode was restored.
- The service remained inactive and disabled.
- The application source tree remained unchanged.

## 12. Engineering Observations

The following observations remain open for future
development and investigation.

| Observation | Proposed action |
|---|---|
| Periodic J1850 BUS ERROR messages | Investigate bus traffic and adapter behavior |
| Adapter-only connection logging | Distinguish adapter and ECU connectivity |
| Ignition-off sensor classification | Distinguish unavailable and unsupported measurements |
| Request statistics reset on reconnect | Consider cumulative session statistics |
| Adapter-only connection success counting | Improve ECU connection statistics |
| Routine INFO-level polling messages | Review logging verbosity |
| Headless service operation | Consider a dedicated non-display backend |
| Engine oil pressure | Evaluate independent measurement options |
| Low resting battery voltage | Independently verify vehicle battery condition |

These observations did not prevent completion of
the defined physical telemetry validation objectives.

## 13. Deferred Validation

The following activities remain outside the completed
physical validation scope:

- Native graphical rendering with live vehicle telemetry.
- Native composite video configuration and output.
- Final production display selection and integration.
- Moving-vehicle telemetry validation.
- Vehicle speed accuracy under driving conditions.
- Automotive power supply and ignition management.
- Unexpected power-loss resilience.
- Long-term unattended vehicle operation.
- Full-size production log rotation.
- Repeated hardware recovery reliability cycles.
- Final vehicle installation.
- Home Assistant integration.

## 14. Conclusion

JeepOS successfully demonstrated integrated physical
vehicle telemetry collection on a 2004 Jeep Wrangler
using a Raspberry Pi 3 and Vgate vLinker FS USB adapter.

All nine implemented telemetry measurements were
observed successfully.

Automatic recovery from ECU communication interruption
and physical USB adapter disconnection was demonstrated
without restarting the application process.

The application also operated successfully as a
headless systemd-managed service, recovered automatically
when ECU communication became available, and performed
a graceful shutdown with exit status 0.

No application source code changes were required.

These results establish a validated physical telemetry
foundation for subsequent production display integration
and automotive power management development.

JeepOS remains an experimental supplemental
instrumentation system and is not a replacement
for factory vehicle instrumentation or safety systems.

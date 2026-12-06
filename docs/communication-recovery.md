# JeepOS Communication Reliability and Recovery

## 1. Overview

Development date: December 5, 2026

Phase 13B improved the JeepOS communication architecture
based on the findings from physical vehicle validation
and comprehensive OBD-II diagnostic inventory testing.

The implementation was validated using automated tests
and offline replay of previously captured physical
vehicle responses.

The modified application has not yet undergone
additional physical vehicle validation.

## 2. Development Environment

| Component | Configuration |
|---|---|
| Vehicle | 2004 Jeep Wrangler |
| Engine | 4.0L inline-six |
| Diagnostic protocol | SAE J1850 VPW |
| Vehicle communication speed | 10.4 kbps |
| Computer | Raspberry Pi 3 |
| Operating system | Raspberry Pi OS Lite, Debian 13 |
| Python | 3.13.5 |
| python-OBD | 0.7.3 |
| Adapter | Vgate vLinker FS USB |
| Serial baud rate | 115200 |
| Repository baseline | a5798c9 |

## 3. Independent Connectivity

Adapter connectivity and verified ECU communication
are treated as separate conditions.

The library-reported CAR_CONNECTED status alone is
not considered sufficient evidence of ECU communication.

JeepOS independently verifies ECU communication using
Mode 01 PID 00 and validates the returned capability
bitmap before enabling ECU telemetry polling.

Malformed, missing, and inconsistent capability
responses are rejected.

## 4. Connection States

| State | Description |
|---|---|
| Disconnected | No active supervised connection |
| Connecting | Establishing or verifying communication |
| Adapter only | Adapter connected without verified ECU communication |
| Connected | Verified ECU communication and healthy polling |
| Degraded | ECU communication health has declined |
| Reconnecting | Connection recovery is in progress |

Adapter-only operation does not constitute a
verified ECU connection.

## 5. Adapter-Only Operation

When the adapter remains available but the ECU cannot
be verified, JeepOS enables battery voltage polling
without enabling ECU sensor polling.

Adapter voltage measurements are independent of
ECU communication health.

Previously established sensor capabilities are retained
during ECU communication interruptions.

Unavailable ECU readings are not interpreted as zero
or as evidence that a sensor is unsupported.

Both terminal and graphical dashboards support the
adapter-only connection state.

A fresh adapter voltage measurement can remain fresh
while ECU communication is unavailable.

## 6. Automatic Recovery

The connection supervisor periodically attempts
to restore verified ECU communication.

The configured reconnection interval remains five seconds.

Recovery operations stop the polling worker before
closing or reopening the serial connection.

The adapter-only operating mode is restored when
ECU recovery is unsuccessful but adapter access remains
available.

Physical adapter loss triggers automatic adapter
rediscovery and serial connection initialization.

If serial cleanup fails, further connection attempts
are blocked rather than risking competing serial owners.

## 7. Communication Statistics

The application distinguishes adapter connection
statistics from verified ECU connection statistics.

The supervisor exposes the following counters:

- connection_attempts
- successful_connections
- connection_losses
- adapter_connection_attempts
- successful_adapter_connections
- adapter_connection_losses
- ecu_recovery_attempts
- successful_ecu_recoveries

Communication statistics are preserved across supervised
recovery operations within the same application process.

Sensor values are invalidated as appropriate during
ECU communication loss and physical adapter loss.

Recovery resets clear transient communication-health
conditions while retaining cumulative request totals.

Statistics are not persisted across application
process restarts.

Adapter connection counters describe serial connection
initialization attempts, including planned serial
reinitialization during ECU recovery.

## 8. Verified Sensor Capability Discovery

The verified Mode 01 PID 00 response is used to determine
support for the configured ECU telemetry commands.

JeepOS reconciles the configured sensor capabilities
against python-OBD's initially discovered command list.

This prevents an unsuccessful initial library discovery
request from permanently excluding a subsequently
verified supported sensor.

Unsupported configured sensors are excluded from polling.

Adapter voltage capability is handled independently
of the ECU capability bitmap.

The existing eight ECU telemetry measurements and
adapter voltage measurement remain unchanged.

No additional continuous diagnostic polling load was
introduced by this capability reconciliation.

## 9. Historical Communication Error Analysis

Historical application logs from December 5, 2026
were analyzed after the physical vehicle session.

### Extended Application Session

| Measurement | Result |
|---|---:|
| Observed diagnostic requests | 4788 |
| BUS ERROR responses | 108 |
| BUS ERROR with candidate response data | 79 |
| BUS ERROR without matching response data | 29 |
| BUS ERROR rate | 2.256% |
| BUS ERROR events with candidate response data | 73.15% |
| NO DATA responses | 19 |

The observation window included connection interruption
and recovery testing.

These figures describe raw adapter responses and must
not be interpreted directly as application-level
telemetry failure rates.

### Periodic Error Pattern

Of 107 measured BUS ERROR intervals, 106 were within
150 milliseconds of an integer multiple of 2.88 seconds.

| Rounded interval | Occurrences |
|---|---:|
| 2.9 seconds | 52 |
| 5.8 seconds | 29 |
| 8.7 seconds | 8 |
| 11.5 seconds | 6 |
| 14.4 seconds | 2 |

Additional less frequent intervals were observed.

The recurring error messages were distributed across
the configured ECU telemetry commands.

No BUS ERROR messages were observed for adapter
voltage requests.

The source of the periodic condition remains unconfirmed.

Potential explanations include periodic vehicle bus
activity, adapter protocol timing, and interactions
with the diagnostic polling schedule.

## 10. Offline Protocol Replay

Previously captured ECU telemetry responses were
replayed through the installed SAE J1850 VPW parser.

No serial connection was opened and no diagnostic
commands were transmitted during the replay.

The replay included completed logged request-response
pairs for the eight configured ECU telemetry commands.

| Response category | Total | Decoded | Null |
|---|---:|---:|---:|
| Normal data | 4130 | 4130 | 0 |
| BUS ERROR with matching data | 84 | 84 | 0 |
| BUS ERROR without matching data | 29 | 0 | 29 |
| NO DATA | 14 | 0 | 14 |
| Total | 4257 | 4214 | 43 |

Overall historical replay decoding rate: 98.99%.

All 84 mixed responses produced identical decoded
measurements when compared with their matching
hexadecimal response data alone.

All 32 controlled parser checks passed, covering:

- Mixed data and BUS ERROR responses.
- Reversed response line order.
- BUS ERROR without data.
- NO DATA responses.

Successful offline decoding does not independently
validate physical bus integrity or sensor accuracy.

The historical replay dataset differs from the
extended application session dataset and excludes
adapter voltage and discovery commands.

## 11. Polling Configuration

The existing polling configuration remains unchanged.

| Sensor | Interval | Nominal requests per second |
|---|---:|---:|
| Engine RPM | 0.5 s | 2.00 |
| Vehicle speed | 0.5 s | 2.00 |
| Throttle position | 1.0 s | 1.00 |
| Engine load | 2.0 s | 0.50 |
| Manifold pressure | 2.0 s | 0.50 |
| Ignition timing | 2.0 s | 0.50 |
| Coolant temperature | 5.0 s | 0.20 |
| Intake temperature | 5.0 s | 0.20 |
| Adapter voltage | 1.0 s | 1.00 |
| Total | | 7.90 |

Nominal ECU requests per second: 6.90.

Nominal adapter voltage requests per second: 1.00.

Actual achieved polling rates depend on response times
and scheduler behavior.

No changes were made to the serial baud rate,
protocol selection, response decoding behavior,
or ECU health thresholds.

## 12. Automated Regression Validation

| Development checkpoint | Passing tests |
|---|---:|
| Phase 13A baseline | 442 |
| Recovery lifecycle checkpoint | 556 |
| Supervisor integration | 568 |
| Verified capability discovery | 584 |
| Permanent J1850 parser regression coverage | 589 |

Phase 13B added 147 automated tests.

Permanent parser regression coverage exercises all
eight configured ECU telemetry commands.

No additional Python dependencies were introduced.

## 13. Deferred Physical Validation

The following items require additional physical
vehicle testing:

- Ignition-off startup in adapter-only mode.
- Actual adapter voltage availability with ignition off.
- Automatic ECU connection after ignition is enabled.
- All nine telemetry measurements after recovery.
- ECU interruption with adapter voltage retained.
- Physical USB adapter loss and reconnection.
- Statistics preservation across physical recovery.
- Verified ECU capability discovery on the vehicle.
- Graceful shutdown from each connection state.
- Controlled investigation of periodic J1850 errors.
- Native graphical operation with live vehicle data.

A controlled communication benchmark should compare
different telemetry request rates and command mixes
without changing the production polling configuration
until sufficient evidence is collected.

The existing physical validation report describes
the earlier production application baseline.

## 14. Conclusion

The Phase 13B implementation improves connectivity
classification, automatic recovery, capability
discovery, and diagnostic statistics.

Historical response replay demonstrated that the
installed parser correctly decoded all sampled
mixed BUS ERROR responses containing usable data.

The underlying periodic J1850 error condition remains
an open physical vehicle investigation.

Additional physical vehicle validation is required
before the modified application is considered
validated for production deployment.

## 15. Related Documentation

- [Vehicle Configuration](vehicle.md)
- [Physical Vehicle Validation](validation.md)
- [OBD-II Diagnostic Inventory](obd-inventory.md)
- [Systemd Service Guide](systemd.md)
- [Installation Guide](installation.md)
- [Project README](../README.md)


## Physical Vehicle Revalidation

Physical revalidation of the revised communication
and recovery architecture was completed on
December 5, 2026 using the 2004 Jeep Wrangler
4.0L, Raspberry Pi 3, and Vgate vLinker FS USB adapter.

These results supersede earlier statements that
physical communication recovery revalidation
remained pending.

### Ignition Cycling and Adapter Independence

The application successfully demonstrated:

- Ignition-off startup.
- Independent adapter and ECU connectivity.
- Battery voltage monitoring without ECU communication.
- Verified ECU capability discovery.
- Automatic ECU connection following ignition activation.
- Automatic transition to adapter-only operation.
- Automatic ECU recovery without application restart.
- Preservation of cumulative communication statistics.

All eight ECU-dependent measurements were correctly
classified as unavailable in all five recorded
adapter-only snapshots.

Adapter-reported battery voltage remained fresh
in all five adapter-only snapshots.

### Engine-Running Validation

| Measurement | Result |
|---|---:|
| Recorded application snapshots | 78 |
| Engine-running snapshots | 38 |
| Ignition-on, engine-off snapshots | 26 |
| Telemetry measurements validated | 9 of 9 |
| Total telemetry requests | 1815 |
| Successful requests | 1794 |
| Failed requests | 21 |
| Overall request success rate | 98.84% |
| Unexpected request counter decreases | 0 |

The measured request success rate includes
intentional ignition interruption and recovery.

All nine measurements provided fresh data at
each of the 38 recorded connected engine-running
observation points.

Testing was stationary. Moving-vehicle speed
accuracy remains unverified.

### Engine-Running Measurements

| Measurement | Minimum | Maximum | Average |
|---|---:|---:|---:|
| Engine speed, RPM | 889.25 | 1207.75 | 986.12 |
| Vehicle speed, MPH | 0.00 | 0.00 | 0.00 |
| Raw throttle, percent | 11.76 | 12.16 | 11.82 |
| Engine load, percent | 6.67 | 10.59 | 7.57 |
| Manifold pressure, kPa | 38.00 | 43.00 | 40.16 |
| Ignition timing, degrees | 0.00 | 7.50 | 5.61 |
| Coolant temperature, F | 60.80 | 116.60 | 85.48 |
| Intake temperature, F | 51.80 | 57.20 | 53.88 |
| Adapter voltage, V | 14.30 | 14.40 | 14.38 |

### Physical USB and Systemd Recovery

Physical USB interruption and vehicle-mode systemd
operation were validated together using a temporary
runtime service override.

| Measurement | Result |
|---|---:|
| USB recovery after operator confirmation | Approximately 5.3 seconds |
| Ignition recovery after operator confirmation | Approximately 3.0 seconds |
| Graceful systemd shutdown | 481 milliseconds |
| Application exit code | 0 |
| Unexpected service restarts | 0 |
| Service process CPU utilization | 7.5% |
| Process resident memory | Approximately 32.9 MiB |
| Raspberry Pi temperature | 34.3 C |
| Thermal throttling | None |

Recovery durations are approximate and relative to
operator confirmation timestamps rather than
independently instrumented physical event times.

The original application process remained running
through USB removal, reinsertion, ignition
interruption, and ECU recovery.

The serial port was released during graceful shutdown.

The original installed service configuration was
restored and verified. The service remained inactive
and disabled following testing.

### Remaining Validation

- Native graphical output with physical vehicle telemetry.
- Composite video output.
- Moving-vehicle telemetry accuracy.
- Long-term unattended operation.
- Automotive power management.
- Unexpected power-loss resilience.
- Investigation of intermittent J1850 communication errors.

Physical recovery validation does not establish that
the intermittent bus errors have been eliminated.

Raw diagnostic logs and application snapshot reports
are retained privately outside the public repository.

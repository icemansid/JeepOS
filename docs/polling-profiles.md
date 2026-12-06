# JeepOS Polling Profiles and Engine Diagnostics

## Overview

Phase 13C expands JeepOS with configurable polling profiles,
optimized standard polling intervals, fuel trim monitoring,
fuel system status, MIL status, reported diagnostic trouble
code count and emissions readiness information.

The standard profile remains the default.

All new polling operations are read-only.

## Polling Profiles

| Measurement | Command | Standard interval | Diagnostic interval | Stale threshold |
|---|---|---:|---:|---:|
| Engine RPM | 010C | 0.5 s | 0.5 s | 2 s |
| Vehicle speed | 010D | 0.5 s | 0.5 s | 2 s |
| Throttle position | 0111 | 2 s | 2 s | 6 s |
| Engine load | 0104 | 2 s | 2 s | 6 s |
| Manifold pressure | 010B | 2 s | 2 s | 6 s |
| Ignition timing | 010E | 2 s | 2 s | 6 s |
| Coolant temperature | 0105 | 5 s | 5 s | 15 s |
| Intake temperature | 010F | 5 s | 5 s | 15 s |
| Battery voltage | ATRV | 5 s | 5 s | 15 s |
| Short-term fuel trim Bank 1 | 0106 | Disabled | 10 s | 30 s |
| Long-term fuel trim Bank 1 | 0107 | Disabled | 10 s | 30 s |
| Short-term fuel trim Bank 2 | 0108 | Disabled | 10 s | 30 s |
| Long-term fuel trim Bank 2 | 0109 | Disabled | 10 s | 30 s |
| Fuel system status | 0103 | Disabled | 10 s | 30 s |
| ECU status and readiness | 0101 | Disabled | 10 s | 30 s |

The diagnostic profile contains 15 configured polling
measurements. Some commands return multiple related values
from a single diagnostic response.

Actual polling frequency depends on response latency,
supported commands, communication conditions and scheduling.

## Polling Capacity

| Configuration | Nominal requests per second | Estimated utilization |
|---|---:|---:|
| Original standard configuration | 7.90 | 80.7% (historical estimate) |
| Optimized standard profile | 6.60 | 74.04% |
| Diagnostics profile | 7.20 | 80.04% |

Throttle polling was reduced from once per second to once
every two seconds.

Battery voltage polling was reduced from once per second
to once every five seconds.

The optimized standard profile schedules approximately
16.46% fewer requests than the previous configuration.

The diagnostics profile schedules approximately 8.86%
fewer requests than the previous standard configuration.

An initial estimated utilization limit of 85% is enforced
when selecting a polling profile.

Estimated utilization represents sequential command execution
time, not physical J1850 bus occupancy.

Standard response-time estimates are based on previous
diagnostic measurements. Additional diagnostic requests
currently use a provisional 100 ms response-time estimate.

Combined physical polling performance remains unverified.

## Diagnostic Measurements

The diagnostic profile provides:

- Short-term fuel trims for both reported banks.
- Long-term fuel trims for both reported banks.
- Fuel system open-loop and closed-loop status.
- Malfunction indicator light status.
- ECU-reported diagnostic trouble code count.
- Individual emissions monitor availability and completion.
- Supported and completed monitor counts.

Fuel trim percentages retain their original signed values.

MIL status and DTC count originate from the same Mode 01
status response as emissions readiness information.

A zero reported DTC count is not a comprehensive diagnostic
trouble code scan.

An unsupported readiness monitor is distinct from a
supported monitor that has not completed.

Actual emissions inspection requirements are outside the
scope of this application.

## Running JeepOS

Standard simulated instrument dashboard:

    python -m src.main --source simulator --display terminal

Simulated diagnostic dashboard:

    python -m src.main --source simulator --display terminal --polling-profile diagnostics

Mock diagnostic dashboard:

    python -m src.main --source mock --display terminal --polling-profile diagnostics

Simulated ignition-on, engine-off diagnostics:

    python -m src.main --source simulator --display terminal --polling-profile diagnostics --engine-off

Physical vehicle diagnostics:

    python -m src.main --source obd --display terminal --polling-profile diagnostics

Stop the JeepOS systemd service before manually accessing
the physical OBD-II adapter.

## Graphical Diagnostic Display

The graphical instrument dashboard remains the default page.

When using the diagnostic profile, press D to alternate
between the instruments and diagnostics pages.

Other graphical controls remain unchanged:

- T: Toggle day and night themes.
- F: Toggle the FPS counter.
- Escape: Exit the graphical display.

The terminal display automatically presents the diagnostic
page when diagnostic telemetry is present.

## Connection and Data Availability

Diagnostic sensors participate in the existing capability
discovery and independent sensor polling architecture.

Unsupported sensors are excluded from polling.

Optional diagnostic failures are excluded from the core
ECU communication health calculation.

During adapter-only operation, only adapter voltage
remains eligible for polling.

ECU diagnostic data is invalidated during connection
recovery.

The diagnostic presentation distinguishes fresh, stale,
unavailable and unsupported measurements.

Stale or unavailable MIL and readiness information must
not be interpreted as a healthy ECU status.

## Simulator and Mock Sources

Both simulated sources support the diagnostic profile.

The direct simulator produces synthetic telemetry snapshots.

The mock source uses the production polling scheduler,
estimated response latency, and configurable request
failure simulation.

Simulated fuel trims, MIL and readiness values are
illustrative and are not measurements of a physical vehicle.

Fuel status may be unavailable when the engine is off.

## Offline Validation

Phase 13C offline validation was performed on the
Raspberry Pi 3 development platform on December 5, 2026.

The regression suite contains 672 automated tests.

Coverage includes:

- Standard polling schedule.
- Immutable polling profiles.
- Fuel trim conversion and signed values.
- Unsupported sensor exclusion.
- Real library decoding of synthetic Mode 01 responses.
- Structured diagnostic data and JSON serialization.
- Cache invalidation and recovery statistics.
- Optional diagnostic failure isolation.
- Estimated polling capacity validation.
- Simulator and mock diagnostic profiles.
- Terminal diagnostic rendering.
- Graphical diagnostic page switching and rendering.

Day and night graphical preview images were generated
without a physical display.

## Sustained Mock Polling Results

| Measurement | Result |
|---|---:|
| Test duration | 24 seconds |
| Configured sensors | 15 |
| Total requests | 159 |
| Successful requests | 159 |
| Failed requests | 0 |
| Success rate | 100% |
| Observed requests per second | 6.62 |
| Fresh sensors at final observation | 15 of 15 |

All configured sensors were successfully polled
multiple times using estimated response latency.

Ignition-on, engine-off testing confirmed zero RPM,
zero vehicle speed, simulated adapter voltage and
correct classification of unavailable fuel status.

Unavailable optional diagnostic data did not
trigger an ECU disconnect.

These are simulated integration test results,
not measurements of physical J1850 performance.

## Remaining Physical Validation

Physical validation of the combined diagnostic profile
is deferred until the development system returns to the Jeep.

Planned validation includes:

- Stationary ignition-on, engine-off startup.
- Warm-idle diagnostic polling.
- Comparison of the four fuel trim measurements.
- Fuel system status and MIL response validation.
- Emissions readiness decoding.
- Combined request throughput and success rate.
- Core sensor freshness under extended polling.
- ECU communication interruption and recovery.
- USB adapter disconnection and recovery.
- Graceful application shutdown.

Physical tests must be performed with the vehicle
stationary and secured, in an appropriately ventilated
location.

Native composite video output remains unverified.

## Scope Limitations

The standard systemd service configuration is unchanged.

The following capabilities remain deferred:

- Continuous oxygen sensor voltage polling.
- Dedicated oxygen sensor diagnostic tools.
- On-demand stored and pending DTC lists.
- Diagnostic trouble code clearing.
- Manufacturer-specific diagnostic commands.
- External wideband oxygen sensor integration.
- Home Assistant integration.

JeepOS does not replace the vehicle's original instruments,
warning indicators or professional diagnostic equipment.

## Related Documentation

- [Vehicle configuration](vehicle.md)
- [OBD-II diagnostic inventory](obd-inventory.md)
- [Communication recovery](communication-recovery.md)
- [Physical vehicle validation](validation.md)
- [Project README](../README.md)

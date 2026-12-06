# JeepOS OBD-II Diagnostic Inventory

> Phase 13C adds an optional diagnostics polling profile.
> See the [Polling Profiles Guide](polling-profiles.md)
> for current implementation status.
> This diagnostic inventory preserves the historical
> physical investigation and its measured results.


## Overview

Date: December 5, 2026

This document records the comprehensive OBD-II
diagnostic inventory performed during Phase 13A
of JeepOS development.

The objectives were to identify additional engine
measurements, verify diagnostic command availability,
measure response times, and evaluate the feasibility
of expanding JeepOS telemetry.

The production application was not modified during
this investigation.

## Test Environment

| Property | Configuration |
|---|---|
| Vehicle | 2004 Jeep Wrangler |
| Engine | 4.0L inline-six |
| Computer | Raspberry Pi 3 |
| Operating system | Raspberry Pi OS Lite 64-bit |
| Python | 3.13.5 |
| Diagnostic library | python-OBD 0.7.3 |
| Adapter | Vgate vLinker FS USB |
| Serial baud rate | 115200 |
| Vehicle protocol | SAE J1850 VPW |
| Protocol ID | 2 |
| Vehicle bus speed | 10.4 kbps |

Testing was performed with the vehicle stationary.

The production JeepOS service remained inactive
during diagnostic testing.

A battery tender was used during ignition-on,
engine-off testing.

## Diagnostic Safety

The inventory utility restricted diagnostic requests
to read-only operations.

Permitted diagnostic modes included:

- Mode 01: Current powertrain data.
- Mode 02: Freeze-frame data.
- Mode 03: Stored diagnostic trouble codes.
- Mode 06: Monitoring information.
- Mode 07: Pending diagnostic trouble codes.
- Mode 09: Vehicle information discovery.

Adapter identification and voltage measurement
commands were also permitted.

Mode 04, which clears diagnostic trouble codes
and freeze-frame information, was explicitly blocked.

VIN retrieval and VIN message count requests
were excluded.

No manufacturer-specific commands were issued.

## Supported Command Discovery

The python-OBD library discovered 48 supported
commands with the ignition enabled.

| Command category | Count |
|---|---:|
| Mode 01 current data | 21 |
| Mode 02 freeze-frame data | 20 |
| Mode 03 stored DTCs | 1 |
| Mode 04 clear DTCs | 1 |
| Mode 06 monitor discovery | 1 |
| Mode 07 pending DTCs | 1 |
| Mode 09 information discovery | 1 |
| Adapter commands | 2 |
| Total | 48 |

Of these commands, 47 were permitted by the
read-only diagnostic inventory utility.

Library-discovered support does not guarantee
that a command returns meaningful data.

## Current Data Inventory

The following Mode 01 commands were discovered.

| PID | Command | Measurement | Implemented |
|---|---|---|---|
| 0100 | PIDS_A | Supported PID bitmap | Discovery |
| 0101 | STATUS | MIL and readiness status | No |
| 0103 | FUEL_STATUS | Fuel system status | No |
| 0104 | ENGINE_LOAD | Calculated engine load | Yes |
| 0105 | COOLANT_TEMP | Coolant temperature | Yes |
| 0106 | SHORT_FUEL_TRIM_1 | Short-term fuel trim B1 | No |
| 0107 | LONG_FUEL_TRIM_1 | Long-term fuel trim B1 | No |
| 0108 | SHORT_FUEL_TRIM_2 | Short-term fuel trim B2 | No |
| 0109 | LONG_FUEL_TRIM_2 | Long-term fuel trim B2 | No |
| 010B | INTAKE_PRESSURE | Manifold absolute pressure | Yes |
| 010C | RPM | Engine speed | Yes |
| 010D | SPEED | Vehicle speed | Yes |
| 010E | TIMING_ADVANCE | Ignition timing | Yes |
| 010F | INTAKE_TEMP | Intake air temperature | Yes |
| 0111 | THROTTLE_POS | Throttle position | Yes |
| 0113 | O2_SENSORS | Oxygen sensors present | No |
| 0114 | O2_B1S1 | Bank 1 Sensor 1 voltage | No |
| 0115 | O2_B1S2 | Bank 1 Sensor 2 voltage | No |
| 0118 | O2_B2S1 | Bank 2 Sensor 1 voltage | No |
| 0119 | O2_B2S2 | Bank 2 Sensor 2 voltage | No |
| 011C | OBD_COMPLIANCE | OBD compliance standard | No |

All 21 Mode 01 commands returned data during
the engine-running inventory.

The STATUS command returned a decoded object,
but the inventory utility did not serialize
its individual attributes.

The existing ninth JeepOS telemetry measurement,
battery voltage, is obtained using the adapter
ATRV command.

Battery voltage is measured by the adapter rather
than reported directly by the engine controller.

## Additional Diagnostic Commands

| Command | Description | Observation |
|---|---|---|
| 03 | Stored trouble codes | Empty list |
| 04 | Clear trouble codes | Blocked |
| 0600 | Monitor discovery | Library limitation |
| 07 | Pending trouble codes | Empty list |
| 0900 | Vehicle information discovery | Inconsistent bitmap |
| ATI | Adapter identification | ELM327 v2.3 |
| ATRV | Adapter voltage | Successful |

The adapter identification string is reported
by the adapter and does not independently verify
its internal hardware.

## Ignition-On, Engine-Off Inventory

The complete read-only inventory was performed
with the ignition enabled and engine stopped.

| Metric | Result |
|---|---:|
| Permitted commands | 47 |
| Successful responses | 34 |
| No-data responses | 13 |
| Execution errors | 0 |
| Average successful response | 115.16 ms |
| Total execution time | 16.439 seconds |
| Initial adapter voltage | 12.8 V |
| Final adapter voltage | 12.8 V |

All nine implemented JeepOS measurements
returned successfully.

Fuel system status returned no data.

All four fuel trim measurements returned zero.

All four oxygen sensor voltages returned 1.0 V.

Engine-off fuel trim and oxygen sensor values
must not be interpreted as active fuel mixture
or exhaust measurements.

The battery tender maintained adapter-reported
voltage throughout the recorded inventory.

Long-term battery condition and charging capacity
were not independently established.

## Engine-Running Inventory

The complete inventory was repeated with the
engine running at idle.

| Metric | Result |
|---|---:|
| Permitted commands | 47 |
| Successful responses | 35 |
| No-data responses | 12 |
| Execution errors | 0 |
| Average successful response | 107.21 ms |
| Total execution time | 16.146 seconds |
| Initial adapter voltage | 14.3 V |
| Final adapter voltage | 14.3 V |

Both reported fuel systems operated in closed loop.

All nine implemented JeepOS measurements and
all four fuel trim measurements returned data.

## Engine State Comparison

| Measurement | Engine off | Engine running |
|---|---:|---:|
| Engine speed | 0 RPM | 729.5 RPM |
| Vehicle speed | 0 MPH | 0 MPH |
| Coolant temperature | 167.0 F | 168.8 F |
| Intake temperature | 143.6 F | 111.2 F |
| Engine load | 0.00% | 5.49% |
| Throttle position | 12.55% | 12.55% |
| Manifold pressure | 95 kPa | 38 kPa |
| Ignition timing | 0 degrees | 10.5 degrees |
| Adapter voltage | 12.8 V | 14.2-14.3 V |
| Short-term trim B1 | 0.00% | 2.34% |
| Long-term trim B1 | 0.00% | 6.25% |
| Short-term trim B2 | 0.00% | 0.78% |
| Long-term trim B2 | 0.00% | 2.34% |
| O2 Bank 1 Sensor 1 | 1.00 V | 0.84 V |
| O2 Bank 1 Sensor 2 | 1.00 V | 0.18 V |
| O2 Bank 2 Sensor 1 | 1.00 V | 0.80 V |
| O2 Bank 2 Sensor 2 | 1.00 V | 1.24 V |

These measurements were collected sequentially
and do not represent simultaneous snapshots.

The elevated engine-off intake temperature
may reflect heat soak from earlier testing.

## Extended Fuel System Sampling

An additional approximately 30-second sampling
test was performed at warm idle.

Four oxygen sensor commands were repeatedly
queried in sequence.

Fuel trims, fuel system status, engine speed,
coolant temperature, and adapter voltage were
queried approximately every five seconds.

| Metric | Result |
|---|---:|
| Sampling duration | 30.074 seconds |
| Total requests | 282 |
| Successful requests | 280 |
| No-data responses | 2 |
| Query execution errors | 0 |
| Request success rate | 99.29% |
| Observed request throughput | 9.38 per second |

The original sampling utility encountered a
statistics-generation exception after saving
the collected measurements.

The exception resulted from attempting to
calculate numeric statistics for an empty
sample list associated with a nonnumeric
fuel system status response.

The utility was corrected and all 282 recorded
requests were recovered from the saved CSV.

No additional physical sampling was required.

## Oxygen Sensor Statistics

| Sensor | Samples | Minimum V | Maximum V | Mean V | Std. dev. V |
|---|---:|---:|---:|---:|---:|
| B1S1 | 58 | 0.080 | 0.840 | 0.500 | 0.272 |
| B1S2 | 59 | 0.840 | 0.880 | 0.851 | 0.011 |
| B2S1 | 58 | 0.080 | 0.820 | 0.480 | 0.283 |
| B2S2 | 58 | 0.940 | 0.980 | 0.957 | 0.016 |

Both upstream oxygen sensors demonstrated
substantial voltage variation.

Both downstream oxygen sensors demonstrated
comparatively stable voltage readings.

The previously observed 1.24 V reading from
Bank 2 Sensor 2 did not recur during the
extended sampling test.

All 58 successful Bank 2 Sensor 2 samples
reported one of three voltage values:
0.94 V, 0.96 V, or 0.98 V.

The decoded values were consistent with
the corresponding response data bytes
and the standard voltage conversion.

The associated oxygen sensor fuel trim byte
indicated unavailable data.

The extended sampling results do not establish
oxygen sensor switching frequency, sensor
health, or catalytic converter efficiency.

## Fuel Trim Statistics

| Measurement | Samples | Minimum % | Maximum % | Mean % |
|---|---:|---:|---:|---:|
| Short-term B1 | 6 | -0.781 | 2.344 | 0.911 |
| Long-term B1 | 6 | 7.812 | 7.812 | 7.812 |
| Short-term B2 | 6 | 0.000 | 1.562 | 0.521 |
| Long-term B2 | 5 | 3.906 | 3.906 | 3.906 |

Approximate combined average fuel correction,
calculated by adding short-term and long-term
fuel trim averages:

- Bank 1: +8.72%.
- Bank 2: +4.43%.

Bank 1 required more positive fuel correction
than Bank 2 during the recorded idle test.

These observations are useful for establishing
a vehicle-specific baseline but do not establish
the presence or absence of a mechanical fault.

## Extended Sampling Operating Conditions

| Measurement | Minimum | Maximum | Average |
|---|---:|---:|---:|
| Engine speed, RPM | 659.0 | 672.75 | 665.875 |
| Coolant temperature, F | 188.6 | 190.4 | 189.2 |
| Adapter voltage, V | 14.2 | 14.3 | 14.267 |

Both reported fuel systems remained in closed
loop during all six fuel status observations.

## Response Time Benchmark

Response times below represent successful
requests during the extended sampling test.

| Command | Success | Minimum ms | Average ms | Maximum ms |
|---|---|---:|---:|---:|
| O2_B1S1 | 58/59 | 91.97 | 98.26 | 143.35 |
| O2_B1S2 | 59/59 | 77.96 | 96.94 | 142.34 |
| O2_B2S1 | 58/58 | 46.75 | 95.50 | 126.89 |
| O2_B2S2 | 58/58 | 46.72 | 94.64 | 127.37 |
| SHORT_FUEL_TRIM_1 | 6/6 | 93.96 | 103.03 | 142.47 |
| LONG_FUEL_TRIM_1 | 6/6 | 94.19 | 102.80 | 142.34 |
| SHORT_FUEL_TRIM_2 | 6/6 | 79.42 | 92.33 | 96.01 |
| LONG_FUEL_TRIM_2 | 5/6 | 93.59 | 100.68 | 126.22 |
| FUEL_STATUS | 6/6 | 93.88 | 105.47 | 143.23 |
| RPM | 6/6 | 94.99 | 100.73 | 126.66 |
| COOLANT_TEMP | 6/6 | 94.58 | 103.07 | 143.56 |
| ELM_VOLTAGE | 6/6 | 14.11 | 14.84 | 15.75 |

Two requests returned no data:

| Command | Elapsed seconds | Response ms |
|---|---:|---:|
| O2_B1S1 | 2.175 | 124.36 |
| LONG_FUEL_TRIM_2 | 21.097 | 30.31 |

The sampling utility continued operating
after both unsuccessful requests.

Adapter voltage measurements were significantly
faster than ECU requests because they did not
require vehicle bus communication.

## Polling Capacity Analysis

JeepOS performs sequential diagnostic requests.

The estimated polling utilization is calculated
by dividing each command's average response
duration by its configured polling interval
and summing the resulting utilization values.

The previous production polling benchmark
estimated utilization at approximately 80.7%.

The following additional polling intervals
are proposed for future development.

| Measurement | Interval seconds | Estimated cost |
|---|---:|---:|
| Short-term fuel trim B1 | 5 | 2.06% |
| Short-term fuel trim B2 | 5 | 1.85% |
| Long-term fuel trim B1 | 15 | 0.69% |
| Long-term fuel trim B2 | 15 | 0.67% |
| Fuel system status | 10 | 1.05% |
| MIL and readiness | 30 | 0.47% |
| Total additional | | 6.79% |

MIL and readiness utilization uses the
140.23 ms ignition-on response measurement.

The resulting estimated utilization is
approximately 87.5%.

Polling all four oxygen sensors once per
second would require approximately 38.5%
additional sequential polling time.

Combining that oxygen sensor workload with
the existing telemetry and proposed fuel
diagnostics would produce an estimated
utilization of approximately 126%.

This exceeds the theoretical available
sequential polling capacity.

These estimates represent request execution
time rather than physical vehicle bus occupancy.

They do not fully account for scheduling
overhead, retries, communication failures,
or changing ECU response times.

Combined production workloads remain unverified.

## Proposed Polling Profiles

Future development should consider separate
polling profiles to preserve the responsiveness
of the primary driving dashboard.

| Measurement | Driving | Diagnostics | O2 analysis |
|---|---|---|---|
| RPM and speed | Fast | Fast | Reduced |
| Existing engine data | Normal | Normal | Reduced |
| Fuel trims | Disabled | Enabled | Enabled |
| Fuel system status | Disabled | Enabled | Enabled |
| MIL status | Enabled | Enabled | Enabled |
| Oxygen sensor voltage | Disabled | Optional | Fast |
| Stored and pending DTCs | On demand | On demand | On demand |

The profiles are proposed designs and are
not implemented in the production application.

All polling intervals require physical
vehicle validation before production use.

## Additional Diagnostic Findings

### Freeze-Frame Data

Several Mode 02 commands returned apparently
default or empty measurements.

Examples included:

- Coolant temperature of -40 degrees Celsius.
- Fuel trim values of -100%.
- Manifold pressure of 0 kPa.
- Engine speed of 0 RPM.

These responses must not be treated as a
valid historical engine operating snapshot.

Freeze-frame existence and associated trouble
code information require further validation.

### Legacy Mode 06

The installed python-OBD library restricts
Mode 06 commands to CAN protocols.

The tested vehicle uses SAE J1850 VPW.

The observed limitation does not establish
whether the vehicle supports legacy Mode 06
diagnostic monitoring.

A separate compatible read-only implementation
may be investigated in future development.

### Vehicle Information

The Mode 09 supported PID bitmap differed
between the ignition-on, engine-off and
engine-running inventories.

The reason for this discrepancy remains
unresolved.

Additional vehicle information commands
must not be considered verified based
solely on these bitmap responses.

VIN retrieval remains excluded.

### Diagnostic Status Serialization

The STATUS command returned a python-OBD
status object rather than a directly usable
numeric measurement.

Future diagnostic development must extract
and validate the individual status attributes,
including MIL state, trouble code count,
and emissions readiness information.

## Recommended Development Priorities

High priority:

- Investigate periodic J1850 communication errors.
- Distinguish adapter connectivity from ECU connectivity.
- Improve ignition-off sensor classification.
- Preserve communication statistics across reconnects.
- Implement fuel trim telemetry.
- Implement MIL and fuel system status monitoring.

Medium priority:

- Implement configurable polling profiles.
- Implement emissions readiness reporting.
- Implement an on-demand diagnostic trouble code viewer.
- Implement dedicated oxygen sensor diagnostics.
- Validate combined polling workloads.

Research priorities:

- Verify freeze-frame availability.
- Investigate legacy Mode 06 monitoring.
- Investigate inconsistent Mode 09 discovery responses.
- Investigate manufacturer-specific read-only diagnostics.

No additional telemetry features were implemented
during this inventory investigation.

## Data Privacy

Raw diagnostic reports and temporary diagnostic
utilities were stored outside the Git repository.

The diagnostic directory was restricted to its
owner using permissions of 0700.

Diagnostic reports were stored with permissions
of 0600.

Raw logs, unique adapter identifiers, vehicle
identification numbers, and private network
information must not be committed to the
public project repository.

Only summarized and sanitized findings are
included in this document.

## Validation Limitations

- Testing was performed on a stationary vehicle.
- Extended sampling was limited to warm idle.
- Measurements were collected sequentially.
- Oxygen sensor switching frequency remains unverified.
- Mechanical component health was not established.
- Combined production polling capacity remains unverified.
- Manufacturer-specific commands were not investigated.
- The inventory was limited to library-discovered commands.
- The corrected sampling utility was compiled and its
  saved data recovered, but the complete corrected
  live sampling execution was not repeated.
- Native graphical operation with live vehicle
  telemetry remains unverified.
- Composite video operation remains unverified.

## Conclusion

The Phase 13A investigation confirmed additional
standard OBD-II diagnostic capabilities on the
tested 2004 Jeep Wrangler.

All 21 discovered Mode 01 commands returned
data with the engine running.

Extended sampling demonstrated a 99.29%
request success rate and approximately
9.38 sequential requests per second.

Fuel trims, fuel system status, oxygen sensor
voltages, and diagnostic status information
provide useful opportunities for expanding
JeepOS functionality.

The primary engineering constraint is the
available sequential J1850 polling capacity.

Future development should prioritize reliable
vehicle communication and configurable polling
profiles before substantially expanding
continuous telemetry collection.

## Additional Documentation

- [Vehicle Configuration](vehicle.md)
- [Physical Vehicle Validation Report](validation.md)
- [Installation Guide](installation.md)
- [Systemd Service Guide](systemd.md)
- [Project README](../README.md)

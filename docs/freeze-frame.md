# JeepOS Freeze-Frame Diagnostics

## Overview

The JeepOS freeze-frame viewer provides read-only
access to historical engine operating conditions
recorded by the vehicle ECU.

Freeze-frame measurements are not live telemetry.

## Graphical Controls

| Key | Function |
|---|---|
| H | Open or close historical freeze-frame viewer |
| R | Explicitly request freeze-frame retrieval |
| T | Change day/night theme |
| C or D | Close the historical viewer |
| Esc | Exit application |

Opening the viewer does not initiate an OBD-II request.

Perform physical diagnostic scans only while safely parked.

## Supported Measurements

| PID | Measurement | Unit |
|---|---|---|
| 04 | Calculated engine load | Percent |
| 05 | Engine coolant temperature | Fahrenheit |
| 06 | Short-term fuel trim Bank 1 | Percent |
| 07 | Long-term fuel trim Bank 1 | Percent |
| 08 | Short-term fuel trim Bank 2 | Percent |
| 09 | Long-term fuel trim Bank 2 | Percent |
| 0B | Intake manifold absolute pressure | kPa |
| 0C | Engine speed | RPM |
| 0D | Vehicle speed | MPH |
| 0E | Ignition timing advance | Degrees |
| 0F | Intake air temperature | Fahrenheit |
| 11 | Absolute throttle position | Percent |

The historical throttle measurement retains the
ECU-reported absolute percentage. The live dashboard
throttle calibration is not applied to freeze-frame data.

## Retrieval Procedure

The implementation is restricted to SAE J1850 VPW.

The reader uses explicit Mode 02 frame-zero requests.

1. Verify ECU communication.
2. Request PID 02 to identify the triggering trouble code.
3. Stop retrieval if a valid empty trigger is returned.
4. Request PID 00 to discover freeze-frame capabilities.
5. Retrieve supported measurements.
6. Verify the triggering trouble code again.
7. Publish the historical report.

Requests outside the implemented allowlist are rejected.

The original ECU transmitter identity is preserved across
the requested measurements. Conflicting responses and
unexpected frame numbers are rejected.

A repeated matching trigger code improves report
consistency but does not prove that underlying ECU
storage remained unchanged throughout retrieval.

## Data Availability

The application distinguishes:

- Not scanned.
- Scan in progress.
- Stored freeze frame.
- No stored freeze frame.
- Unsupported protocol.
- Unavailable response.
- Invalid or conflicting response.

A valid zero measurement is not treated as missing.

Unavailable measurements are not converted to zero.

Unsupported and malformed measurements are identified
independently.

## Serial Ownership

The connection supervisor owns the diagnostic request
and executes it on its existing worker thread.

Normal telemetry polling pauses while the scan is
performed and resumes after the scan completes.

Trouble-code scans and freeze-frame scans share the
same supervisor thread and do not execute concurrently.

Duplicate outstanding freeze-frame requests are
coalesced.

Queued requests are cancelled during recovery or shutdown.

Active freeze-frame retrieval checks the shutdown signal
between diagnostic requests. An individual blocking serial
request must complete or time out before cancellation
can be observed.

## Report Timestamp

The graphical viewer shows the UTC report retrieval time.

This timestamp must not be interpreted as the time
at which the original vehicle fault occurred.

## Offline Simulation

Example:

    python -m src.main --source simulator --display graphics --freeze-frame-scenario stored

Press H to open the viewer and R to read the simulated
freeze frame.

Available scenarios:

- empty
- stored
- partial
- unavailable
- malformed

All simulated diagnostic codes and values are synthetic
and are not evidence of physical vehicle faults.

The simulator does not access the physical OBD-II adapter.

## Validation

Offline validation includes:

- Actual installed SAE J1850 parser replay.
- Trigger-code decoding.
- Explicit freeze-frame number validation.
- Capability bitmap decoding.
- Twelve historical measurement decoders.
- Missing and malformed response handling.
- Conflicting transmitter rejection.
- Read-only command restrictions.
- Polling suspension and resumption.
- Connection supervisor request ownership.
- Active scan cancellation during shutdown.
- Graphical application navigation.
- Day and night rendering.
- Simulated report generation.

## Remaining Physical Validation

Physical vehicle validation remains pending.

Remaining activities include:

- Validate explicit frame-zero requests on the Jeep ECU.
- Verify the response when no freeze frame is stored.
- Compare naturally occurring freeze-frame data against
  an independent diagnostic scan tool when available.
- Confirm telemetry polling recovery after a physical scan.
- Measure scan duration and shutdown responsiveness.
- Validate graphical output on the final composite display.

Do not deliberately induce vehicle faults to obtain
freeze-frame diagnostic data.

JeepOS does not replace the vehicle's factory
instruments or warning indicators.

## Additional Documentation

- [Trouble code viewer](trouble-codes.md)
- [OBD-II diagnostic inventory](obd-inventory.md)
- [Polling profiles](polling-profiles.md)
- [Communication recovery](communication-recovery.md)
- [Vehicle configuration](vehicle.md)
- [Project README](../README.md)

# JeepOS Read-Only Trouble Code Viewer

## Overview

JeepOS provides an on-demand diagnostic trouble code
viewer for the stored and pending codes available
through the vehicle's OBD-II system.

The implementation is read-only.

No trouble code clearing, actuator control, ECU
programming, or emissions readiness reset is provided.

## Diagnostic Commands

| Command | Purpose |
|---|---|
| Mode 01 PID 00 | Verify ECU communication |
| Mode 03 | Retrieve stored trouble codes |
| Mode 07 | Retrieve pending trouble codes |

The diagnostic backend is designed for SAE J1850 VPW
and requires verified ECU connectivity.

An empty valid diagnostic response is distinguished
from an unavailable or unsuccessful diagnostic request.
If the adapter returns only `NO DATA`, the affected list
is unavailable. A zero count from the MIL status query
does not establish whether pending codes exist.

Multiframe pending-code decoding remains limited
pending additional protocol validation.

## Graphical Dashboard

| Key | Function |
|---|---|
| C | Open or close trouble code viewer |
| R | Explicitly request a diagnostic scan |
| Left arrow | Previous code page |
| Right arrow | Next code page |
| T | Change day/night theme |
| Esc | Exit application |

Opening the viewer does not automatically transmit
diagnostic requests.

Diagnostic scans should be performed only while
the vehicle is stationary and safely parked.

The JeepOS display does not replace the vehicle's
factory instruments or warning indicators.

## Serial Connection Ownership

The connection supervisor processes diagnostic scan
requests using the existing vehicle connection.

Normal telemetry polling is stopped before the
diagnostic request begins and resumed afterward.

Concurrent diagnostic requests are coalesced.

A scan must not compete with telemetry polling for
ownership of the serial adapter.

Queued scan requests are cancelled during connection
recovery or application shutdown.

## Offline Simulation

Run the graphical dashboard without a vehicle:

    python -m src.main --source simulator --display graphics --dtc-scenario mixed

Available simulation scenarios:

- clear
- stored
- pending
- mixed
- unavailable

All simulated codes are synthetic diagnostic examples.
They are not evidence of faults in the physical Jeep.

For a standalone terminal report:

    python -m src.dtc --source simulator --scenario mixed

For an offline graphical preview:

    python -m src.dtc --source simulator --scenario mixed --display graphics --theme day --output /tmp/jeepos-dtc-preview.png

## Validation Status

Automated offline validation covers:

- Stored and pending code decoding.
- Synthetic SAE J1850 response parsing.
- Empty, missing, and malformed responses.
- Unsupported protocol handling.
- Read-only diagnostic command selection.
- Graphical presentation and pagination.
- Day and night themes.
- Serial connection ownership.
- Polling suspension and resumption.
- Duplicate scan request handling.
- Supervisor shutdown and recovery.
- Graphical application event handling.
- Simulator isolation from physical OBD-II hardware.

## Remaining Physical Validation

- Stored and pending code retrieval on the physical Jeep.
- Confirmation of valid empty responses from the ECU.
- Comparison against an independent diagnostic tool.
- Physical polling resumption following a scan.
- Recovery during an interrupted diagnostic request.
- Additional multiframe response investigation.
- Native graphical and composite video presentation.

Do not deliberately create vehicle faults solely
to validate the diagnostic display.

## Additional Documentation

- [Polling profiles](polling-profiles.md)
- [OBD-II diagnostic inventory](obd-inventory.md)
- [Communication recovery](communication-recovery.md)
- [Vehicle configuration](vehicle.md)
- [Project README](../README.md)

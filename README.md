# JeepOS

[![JeepOS Tests](https://github.com/icemansid/JeepOS/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/icemansid/JeepOS/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/Python-3.13-blue)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Raspberry%20Pi-A22846)](https://www.raspberrypi.com/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

A custom embedded vehicle telemetry and digital instrumentation
system designed for a 2004 Jeep Wrangler.

JeepOS uses a Raspberry Pi to collect real-time vehicle telemetry
through the OBD-II diagnostic interface and present it through a
custom graphical dashboard.

The application is designed to operate independently without a
desktop environment, internet connection, or external cloud services.

## Project Objectives

- Provide real-time vehicle instrumentation.
- Operate on low-power embedded hardware.
- Support native composite video output.
- Maintain reliable communication with the vehicle ECU.
- Automatically recover from communication interruptions.
- Provide readable daytime and nighttime dashboards.
- Support hardware-independent development and testing.
- Maintain a modular and extensible software architecture.
- Operate using read-only vehicle diagnostic requests.

## Current Capabilities

### Vehicle Communication

- USB OBD-II adapter support.
- SAE J1850 VPW protocol support.
- Automatic vehicle connection establishment.
- Background sensor polling.
- Configurable sensor polling intervals.
- Individual sensor freshness tracking.
- Communication health monitoring.
- Automatic connection recovery.
- Communication statistics and diagnostics.
- Thread-safe telemetry caching.
- Physical validation of SAE J1850 VPW communication.
- Comprehensive read-only OBD-II diagnostic investigation.

### Graphical Dashboard

- Native SDL2 KMSDRM rendering.
- No desktop environment required.
- Resolution-independent 640x480 logical canvas.
- Proportional display scaling.
- Automatic letterboxing and pillarboxing.
- Smooth animated analog gauges.
- Digital instrumentation with fixed unit positioning.
- Day and night display themes.
- Sensor warning and critical indicators.
- Stale, unavailable, and unsupported sensor indicators.
- Real-time connection status.
- Optional frame rate indicator.
- Target rendering rate of 30 frames per second.

### Terminal Dashboard

- Live terminal-based vehicle instrumentation.
- Individual sensor status and age.
- Communication statistics.
- Connection health indicators.
- Remote diagnostics through SSH.

## Supported Telemetry

| Measurement | Unit | Polling Interval |
|-------------|------|------------------|
| Engine speed | RPM | 500 ms |
| Vehicle speed | MPH | 500 ms |
| Throttle position | % | 1 second |
| Battery voltage | V | 1 second |
| Engine load | % | 2 seconds |
| Manifold absolute pressure | kPa | 2 seconds |
| Ignition timing | Degrees | 2 seconds |
| Coolant temperature | F | 5 seconds |
| Intake air temperature | F | 5 seconds |

Polling intervals represent configured scheduling targets.
Actual update rates depend on vehicle communication latency
and ECU responsiveness.

Battery voltage is obtained from the OBD-II adapter and is
not included in ECU communication health calculations.

### Additional Diagnostic Capabilities

A comprehensive read-only OBD-II investigation
performed on December 5, 2026 identified 48
library-supported commands.

All 21 discovered Mode 01 commands returned
data with the engine running.

Phase 13C implements an optional diagnostics polling
profile containing four fuel trim measurements, fuel
system status, MIL status, reported DTC count and
emissions readiness information.

The standard profile remains the default.

The diagnostic profile is available with all three
data sources. The terminal dashboard provides a
diagnostic view, and the graphical dashboard provides
a separate diagnostic page selected using the D key.

Offline validation is complete. Combined physical
diagnostic polling remains unverified.

Stored and pending DTC retrieval and dedicated
oxygen sensor diagnostics remain planned capabilities.

See the [OBD-II Diagnostic Inventory](docs/obd-inventory.md)
and [Polling Profiles Guide](docs/polling-profiles.md)
for detailed findings.

## Hardware

### Development Platform

- Raspberry Pi 3
- ARM64 architecture
- Raspberry Pi OS Lite
- USB OBD-II interface
- HDMI development display
- JetKVM for remote graphical development
- SSH for remote administration

### Vehicle

- 2004 Jeep Wrangler
- 4.0L inline-six engine
- SAE J1850 VPW
- OBD-II protocol ID 2
- Vehicle communication rate of 10.4 kbps

### OBD-II Adapter

- Vgate vLinker FS USB
- FTDI USB serial interface
- Serial communication rate of 115200 baud

### Production Display

The intended production display uses the Raspberry Pi native
composite video output.

Composite video compatibility and final display configuration
are pending physical hardware validation.

## Verified Software Environment

| Component | Version |
|-----------|---------|
| Operating system | Debian 13.8 Trixie |
| Architecture | ARM64 |
| Linux kernel | 6.18.65+rpt-rpi-v8 |
| Python | 3.13.5 |
| Pygame | 2.6.1 |
| SDL2 | 2.32.4 |
| python-obd | 0.7.3 |
| PySerial | 3.5 |
| Rich | 15.0.0 |
| Systemd | 257 |

These versions represent the verified development environment
and are not necessarily minimum supported versions.

## Software Architecture

JeepOS separates vehicle communication, telemetry processing,
and graphical presentation into independent components.

    Vehicle ECU
        |
        v
    USB OBD-II Adapter
        |
        v
    Vehicle Data Source
        |
        +-- Connection Supervisor
        |
        +-- Communication Health Monitor
        |
        v
    Background Sensor Poller
        |
        v
    Thread-Safe Telemetry Cache
        |
        v
    JeepOS Application
        |
        +-- Terminal Dashboard
        |
        +-- Graphical Dashboard
                |
                +-- Analog Gauges
                +-- Digital Instruments
                +-- Theme Management
                +-- Font Management
                |
                v
            Graphics Engine
                |
                v
            Vehicle Display

Vehicle communication and graphical rendering operate
independently, allowing smooth display updates even when
vehicle telemetry arrives at a lower frequency.

## Project Structure

    jeep-display/
    |
    |-- README.md
    |-- LICENSE
    |-- install.sh
    |-- requirements.txt
    |
    |-- .github/
    |   `-- workflows/
    |       `-- tests.yml
    |
    |-- deployment/
    |   `-- systemd/
    |       `-- jeepos.service
    |
    |-- docs/
    |   |-- communication-recovery.md
    |   |-- installation.md
    |   |-- obd-inventory.md
    |   |-- systemd.md
    |   |-- validation.md
    |   `-- vehicle.md
    |
    |-- src/
    |   |-- main.py
    |   |-- shutdown.py
    |   |-- logging_config.py
    |   |
    |   |-- obd/
    |   |   |-- adapter.py
    |   |   |-- telemetry.py
    |   |   |-- source.py
    |   |   |-- sensors.py
    |   |   |-- cache.py
    |   |   |-- poller.py
    |   |   |-- vehicle.py
    |   |   |-- health.py
    |   |   |-- supervisor.py
    |   |   |-- simulator.py
    |   |   |-- mock_reader.py
    |   |   `-- mock_vehicle.py
    |   |
    |   `-- display/
    |       |-- graphics.py
    |       |-- dashboard.py
    |       |-- gauge.py
    |       |-- instrument.py
    |       |-- fonts.py
    |       |-- theme.py
    |       `-- terminal.py
    |
    `-- tests/
        |-- Hardware and interactive tests
        `-- unit/
            |-- test_logging_config.py
            |-- test_shutdown.py
            |-- test_shutdown_process.py
            |-- test_supervisor_shutdown.py
            `-- Other automated unit tests

## Installation

JeepOS uses a Python virtual environment and system-provided
SDL2 graphics libraries.

### Quick Start

The automated installer requires:

- Raspberry Pi OS Lite 64-bit (Debian 13 Trixie).
- An ARM64 Raspberry Pi.
- A normal user account with sudo access.
- Internet connectivity during installation.

Install Git and obtain the JeepOS source code:

    sudo apt update
    sudo apt install -y git
    git clone https://github.com/icemansid/JeepOS.git ~/jeep-display
    cd ~/jeep-display

Run the automated installer:

    ./install.sh

Do not run the installer with sudo.

The installer performs the following operations:

- Validates the operating system and architecture.
- Installs required system packages.
- Verifies hardware access permissions.
- Creates or reuses an isolated Python virtual environment.
- Installs the pinned Python dependencies.
- Builds Pygame against system SDL2 when required.
- Verifies native KMSDRM support.
- Checks Python dependency integrity.
- Runs the automated regression test suite.

Native Pygame compilation may take 15 minutes or longer
on a Raspberry Pi 3.

The installer can be executed again without unnecessarily
rebuilding a compatible native Pygame installation.

Installation logs are stored by default in:

    ~/.local/state/jeepos/

The installer also respects XDG_STATE_HOME when configured.

### Manual Installation

See the [Installation Guide](docs/installation.md) for
operating system preparation, manual installation,
troubleshooting, and hardware verification.

### Important Graphics Dependency

The standard precompiled Pygame wheel may not include
KMSDRM support.

The verified JeepOS environment uses Pygame compiled against
the system-installed SDL2 libraries.

Installing requirements.txt alone may therefore be insufficient
for native graphical output.

## Running JeepOS

From the directory where JeepOS was cloned, activate
the project virtual environment.

For the example installation directory:

    cd ~/jeep-display
    source .venv/bin/activate

Display available command-line options:

    python -m src.main --help

### Data Sources

JeepOS supports three interchangeable data sources.

| Source | Description |
|--------|-------------|
| simulator | Lightweight synthetic vehicle telemetry |
| mock | Simulated background polling and communication failures |
| obd | Physical vehicle communication through an OBD-II adapter |

The simulator and mock sources allow development without
connecting to a vehicle.

### Simulated Graphical Dashboard

    python -m src.main --source simulator --display graphics

### Mock Graphical Dashboard

    python -m src.main --source mock --display graphics

### Physical Vehicle Dashboard

    python -m src.main --source obd --display graphics

Native graphical operation with live vehicle telemetry
requires additional physical validation.

### Terminal Dashboard

    python -m src.main --source obd --display terminal

The terminal dashboard has been validated using all nine
telemetry measurements on the physical vehicle during
stationary ignition-on, engine-off and engine-running
operation.

### Simulated Engine-Off Mode

    python -m src.main --source simulator --display graphics --engine-off

### Daytime Theme

    python -m src.main --source simulator --display graphics --theme day

### Nighttime Theme

    python -m src.main --source simulator --display graphics --theme night

### Display Performance Information

    python -m src.main --source simulator --display graphics --show-fps

### Custom Display Resolution

    python -m src.main --source simulator --display graphics --width 1024 --height 768

### Headless Graphics Development

    python -m src.main --source simulator --display graphics --driver dummy --width 640 --height 480

Headless mode renders without a physical display.
Use Ctrl+C to terminate the application.

### Polling Profiles

JeepOS supports two selectable polling profiles.

| Profile | Configured measurements | Nominal requests/sec |
|---|---:|---:|
| Standard (default) | 9 | 6.60 |
| Diagnostics | 15 | 7.20 |

Start the simulated diagnostic terminal dashboard:

    python -m src.main --source simulator --display terminal --polling-profile diagnostics

Start the physical vehicle diagnostic terminal dashboard:

    python -m src.main --source obd --display terminal --polling-profile diagnostics

In graphical mode, press D to switch between the
instrument and diagnostic pages when the diagnostics
profile is enabled.

See the [Polling Profiles Guide](docs/polling-profiles.md)
for polling intervals, configuration and limitations.

## Systemd Service

JeepOS can run as a non-root systemd-managed service
with native KMSDRM graphics, graceful shutdown, and
automatic recovery from application failures.

The initial service configuration uses simulated
telemetry and a 1024 x 768 graphical display.

Install the service:

    sudo systemd-analyze verify deployment/systemd/jeepos.service

    sudo install -m 644 deployment/systemd/jeepos.service /etc/systemd/system/jeepos.service

    sudo systemctl daemon-reload
    sudo systemctl start jeepos.service

Manage the service:

    sudo systemctl stop jeepos.service
    sudo systemctl restart jeepos.service
    systemctl status jeepos.service --no-pager
    sudo journalctl -u jeepos.service -n 50 --no-pager

A compatible display output must be available when
using KMSDRM.

After validating service operation, enable automatic
startup:

    sudo systemctl enable jeepos.service

Disable automatic startup when required:

    sudo systemctl disable jeepos.service

JeepOS has been validated during unattended warm reboot
and cold boot operation.

Application failures trigger automatic restart attempts
with a 15-second delay and no startup rate limit.

Physical vehicle operation has also been validated using
a temporary systemd override with the OBD-II source and
terminal display backend.

The service successfully recovered from ignition-off
startup, established ECU communication automatically,
and performed graceful SIGTERM shutdown without an
unexpected systemd restart.

The repository service definition retains the simulator
and graphical display configuration until final vehicle
deployment is validated.

Stop the service before manually launching another
JeepOS instance that would use the same graphics device,
OBD-II adapter, or application log file.

See the [Systemd Service Guide](docs/systemd.md)
for configuration, troubleshooting, and validation
details.

## Keyboard Controls

| Key | Action |
|-----|--------|
| T | Toggle day and night themes |
| F | Toggle frame rate indicator |
| D | Toggle diagnostic page (diagnostics profile) |
| C | Toggle trouble code viewer |
| H | Toggle historical freeze-frame viewer |
| R | Request scan on active diagnostic viewer |
| Left / Right | Navigate trouble code pages |
| ESC | Exit graphical dashboard |
| Ctrl+C | Stop application |

## Default Configuration

| Setting | Default |
|---------|---------|
| Data source | simulator |
| Polling profile | standard |
| Display type | terminal |
| Graphical theme | night |
| Logical canvas | 640x480 |
| Output resolution | 1024x768 |
| Target frame rate | 30 FPS |
| SDL video driver | kmsdrm |
| Telemetry snapshot interval | 250 ms |
| OBD-II baud rate | 115200 |
| OBD-II protocol | 2 |
| OBD-II timeout | 2 seconds |
| Reconnection interval | 5 seconds |
| Mock failure probability | 5% |

## Connection States

| State | Description |
|-------|-------------|
| Disconnected | Vehicle communication is not active |
| Connecting | Establishing vehicle communication |
| Connected | Normal vehicle communication |
| Degraded | Communication failures or delayed ECU responses |
| Reconnecting | Attempting to restore vehicle communication |

The graphical dashboard remains operational during
communication interruptions.

Unavailable sensor values are not represented as valid zero
readings.

## Logging

JeepOS uses centralized, size-based rotating application logs.

| Setting | Value |
|---------|-------|
| Manual execution log | jeepos.log |
| Systemd application log | /var/log/jeepos/jeepos.log |
| Default logging level | INFO |
| Maximum configured file size | 5 MiB |
| Rotated backups | 4 |
| Nominal total log storage | 25 MiB |
| Newly created file permissions | 0600 |

The application retains the active log and up to four
rotated backups. Older backups are removed automatically.

Application logs include startup, shutdown, graphics
initialization, vehicle communication, connection state
transitions, theme changes, and application exceptions.

Enable additional diagnostic logging:

    python -m src.main --source obd --display graphics --debug

Override the default application log location:

    JEEPOS_LOG_FILE=/tmp/jeepos-debug.log python -m src.main --debug

The parent directory must exist and be writable.

View recent service application events:

    tail -n 50 /var/log/jeepos/jeepos.log

Follow the application log across rotation:

    tail -F /var/log/jeepos/jeepos.log

View systemd lifecycle events:

    sudo journalctl -u jeepos.service -n 50 --no-pager

Application logs persist across operating system restarts.
Systemd journal retention is managed separately.

Do not run multiple application instances using the
same log file.

## Testing

JeepOS currently includes 442 automated regression tests.

GitHub Actions runs the hardware-independent regression
suite for changes to the main branch and pull requests.

Run the complete automated regression suite:

    python -m unittest discover -s tests/unit -v

Run the regression suite with reduced output:

    python -m unittest discover -s tests/unit -q

Automated tests cover:

- Telemetry data models.
- Sensor caching and polling.
- Vehicle communication.
- Connection health and recovery.
- Simulated vehicle behavior.
- Graphics initialization and cleanup.
- Display scaling.
- Font caching.
- Theme management.
- Analog gauges.
- Digital instruments.
- Dashboard integration.
- Application lifecycle.
- Graphical event handling.
- Command-line argument validation.
- Logging configuration and rotation.
- Logging initialization failure handling.
- Process-level graceful shutdown.

Interactive hardware tests are maintained separately from
the automated unit test suite.

## Performance

The Raspberry Pi 3 development platform has demonstrated:

- Approximately 30 FPS native graphical rendering.
- Independent telemetry polling and display rendering.
- Stable 1024x768 HDMI output through JetKVM.
- Successful headless rendering at 640x480.
- Optimized caching of fonts and gauge graphics.

The December 3, 2026 physical vehicle communication
benchmark demonstrated 89 successful requests out of
90 diagnostic requests (98.9%).

Extended physical vehicle testing on December 5, 2026
demonstrated the following application-level results:

| Measurement | Result |
|---|---:|
| Total telemetry requests | 1859 |
| Successful requests | 1847 |
| Failed requests | 12 |
| Request success rate | 99.4% |
| Telemetry measurements validated | 9 of 9 |
| USB recovery after final insertion | Approximately 7 seconds |
| Physical vehicle systemd shutdown | 476 ms |
| Unexpected systemd restarts | 0 |

The application recovered automatically from ECU
communication interruptions and physical USB adapter
disconnection without restarting the application process.

Intermittent J1850 BUS ERROR messages were observed
during diagnostic logging and remain under investigation.

An additional read-only diagnostic investigation
on December 5, 2026 demonstrated:

| Measurement | Result |
|---|---:|
| Library-supported commands | 48 |
| Permitted read-only commands | 47 |
| Successful engine-running Mode 01 commands | 21 of 21 |
| Extended sampling duration | Approximately 30 seconds |
| Extended sampling requests | 282 |
| Successful sampling requests | 280 |
| Sampling request success rate | 99.29% |
| Sequential request throughput | 9.38 per second |
| Mean oxygen sensor response | 96.34 ms |
| Mean fuel trim response | 99.71 ms |

The extended diagnostic sampling test was
performed independently of the production
JeepOS application.

The original telemetry polling configuration
had an estimated sequential polling utilization
of approximately 80.7%.

Phase 13C reduces estimated utilization to
74.04% for the optimized standard profile and
80.04% for the expanded diagnostics profile.

Before polling interval optimization, adding
fuel trims, fuel status and MIL monitoring was
estimated to increase utilization to 87.5%.

Polling all four oxygen sensors once per second
would require approximately 38.5% additional
sequential polling time.

Configurable polling profiles have now been
implemented with an initial estimated utilization
limit of 85%.

These utilization estimates represent request
execution time rather than physical vehicle
bus occupancy.

Combined production polling workloads remain
unverified.

See the [OBD-II Diagnostic Inventory](docs/obd-inventory.md)
for the complete diagnostic benchmarks and
polling capacity analysis.

Performance results are specific to the tested hardware,
software configuration, and observation windows.

See the [Physical Vehicle Validation Report](docs/validation.md)
for detailed results, engineering observations, and
remaining validation requirements.

### Communication Reliability Improvements

Phase 13B implemented independent adapter and ECU
connectivity verification, adapter-only voltage
monitoring, automatic ECU recovery, verified sensor
capability discovery, and cumulative communication
statistics.

Offline replay successfully decoded 4214 of 4257
historical ECU telemetry responses (98.99%).

All 84 mixed BUS ERROR responses containing matching
diagnostic data decoded identically to their
corresponding data-only responses.

The underlying periodic J1850 communication error
condition remains under investigation.

The enhanced communication architecture passed
589 automated regression tests. Additional physical
vehicle validation remains required.

See the [Communication Reliability and Recovery Report](docs/communication-recovery.md)
for detailed implementation and engineering findings.

## Phase 13B Physical Validation Results

The enhanced adapter and ECU connectivity,
communication recovery, and vehicle-specific
throttle calibration implementations were
physically validated on December 5, 2026.

| Measurement | Result |
|---|---:|
| Automated regression tests | 612 passed |
| New throttle calibration tests | 23 passed |
| Physical telemetry measurements | 9 of 9 |
| Physical validation requests | 1815 |
| Successful requests | 1794 |
| Overall request success rate | 98.84% |
| Unexpected counter decreases during ignition cycling | 0 |
| Verified calibrated throttle range | 0-100% |
| Approximate USB recovery after confirmation | 5.3 seconds |
| Approximate ignition recovery after confirmation | 3.0 seconds |
| Graceful systemd shutdown | 481 ms |
| Unexpected systemd restarts | 0 |

The throttle dashboard now presents normalized
physical throttle travel while preserving the
original ECU percentage in the telemetry layer.

Battery voltage remains available during adapter-only
operation when the adapter is powered and responsive.

All ECU-dependent measurements were correctly
classified as unavailable during the recorded
adapter-only observations.

These results supersede earlier pending physical
communication recovery validation statements.

See the [Communication Recovery Guide](docs/communication-recovery.md)
and [Vehicle Configuration Guide](docs/vehicle.md)
for the complete results and calibration configuration.

## Phase 13C Offline Development Results

| Measurement | Result |
|---|---:|
| Standard configured sensors | 9 |
| Diagnostic configured sensors | 15 |
| Standard nominal requests/sec | 6.60 |
| Diagnostic nominal requests/sec | 7.20 |
| Standard estimated utilization | 74.04% |
| Diagnostic estimated utilization | 80.04% |
| Automated regression tests | 672 |
| Offline graphical diagnostic previews | 2 |
| Sustained mock polling duration | 24 seconds |
| Successful mock requests | 159 of 159 |
| Fresh sensors at final observation | 15 of 15 |
| Observed mock requests/sec | 6.62 |

Combined physical diagnostic polling and native
composite video operation remain unverified.

## Development Status

### Completed

- [x] OBD-II hardware validation
- [x] Vehicle telemetry data model
- [x] Background sensor polling
- [x] Thread-safe telemetry cache
- [x] Automatic vehicle connection recovery
- [x] Terminal dashboard
- [x] Native graphics engine
- [x] Day and night themes
- [x] Cached font management
- [x] Analog gauges
- [x] Digital instruments
- [x] Integrated graphical dashboard
- [x] Graphics performance optimization
- [x] Main application integration
- [x] Centralized application logging
- [x] Complete simulated telemetry
- [x] Automated application and graphical loop testing

- [x] Installation documentation
- [x] Portable OBD-II adapter discovery
- [x] GitHub Actions continuous integration
- [x] Independent clean operating system installation
- [x] Automated installer implementation
- [x] Installer repeatability and static analysis

- [x] Automated fresh operating system installation
- [x] Centralized graceful shutdown handling
- [x] SIGTERM and SIGINT support
- [x] Connection supervisor shutdown hardening
- [x] Process-level shutdown regression testing
- [x] Systemd service deployment
- [x] Native graphical service validation
- [x] Automatic application crash recovery
- [x] Centralized rotating log configuration
- [x] Persistent service application logging
- [x] Restricted log file permissions
- [x] Extended startup failure recovery
- [x] Automatic startup through systemd
- [x] Unattended warm reboot validation
- [x] Unattended cold boot validation
- [x] Graceful operating system shutdown
- [x] Integrated stationary physical vehicle telemetry testing
- [x] Physical validation of all nine telemetry measurements
- [x] Ignition-on, engine-off vehicle operation
- [x] Engine-running vehicle operation
- [x] Extended physical vehicle polling validation
- [x] Physical ECU communication interruption recovery
- [x] Physical USB adapter disconnection and recovery
- [x] Physical vehicle graceful application shutdown
- [x] Headless vehicle-mode systemd validation
- [x] Physical vehicle validation documentation
- [x] Comprehensive read-only OBD-II command discovery
- [x] Ignition-on, engine-off diagnostic inventory
- [x] Engine-running diagnostic inventory
- [x] Physical fuel trim and oxygen sensor validation
- [x] Extended warm-idle diagnostic sampling
- [x] Diagnostic response time benchmarking
- [x] Expanded telemetry polling capacity analysis
- [x] Independent adapter and ECU connectivity
- [x] Verified ECU communication
- [x] Adapter-only battery voltage monitoring
- [x] Automatic ECU recovery lifecycle
- [x] Communication statistics preservation across reconnects
- [x] Verified ECU sensor capability discovery
- [x] Adapter-only terminal and graphical dashboard support
- [x] Historical J1850 communication error analysis
- [x] Offline J1850 response replay
- [x] Permanent J1850 response regression coverage

- [x] Optimized throttle and battery polling intervals
- [x] Configurable standard and diagnostic polling profiles
- [x] Estimated polling capacity safeguards
- [x] Fuel trim telemetry implementation and offline validation
- [x] Fuel status, MIL and emissions readiness implementation
- [x] Simulated and mock diagnostic profiles
- [x] Terminal and graphical diagnostic presentation
- [x] Phase 13C automated offline regression validation

### In Progress

- [ ] Production display and vehicle configuration

### Planned

- [ ] Physical investigation of periodic J1850 communication errors
- [ ] Physical revalidation of Phase 13B communication improvements
- [ ] On-demand stored and pending trouble code viewer
- [ ] Dedicated oxygen sensor diagnostics
- [ ] Combined diagnostic polling workload validation
- [ ] Freeze-frame data validation
- [ ] Legacy J1850 Mode 06 diagnostic research
- [ ] Mode 09 discovery consistency investigation
- [ ] Manufacturer-specific read-only diagnostic research
- [ ] Native graphical validation with live vehicle telemetry
- [ ] Composite video validation
- [ ] Final production display selection and integration
- [ ] Moving-vehicle telemetry validation
- [ ] Automotive power management
- [ ] Unexpected power-loss resilience
- [ ] Long-term unattended vehicle operation
- [ ] Final vehicle installation
- [ ] Home Assistant integration

## Safety and Limitations

JeepOS is an experimental supplemental instrumentation system.

It is not intended to replace factory vehicle instrumentation,
warning indicators, or safety systems.

Vehicle communication is intended to remain read-only.
The application does not modify ECU configuration or clear
diagnostic trouble codes.

Displayed measurements and warning thresholds must be
validated before relying on them during vehicle operation.

The available sequential J1850 polling capacity
limits the number and frequency of continuously
monitored diagnostic measurements.

Additional diagnostic capabilities require
appropriate polling schedules and physical
vehicle validation before production use.

Diagnostic measurements must not be interpreted
as definitive evidence of mechanical component
health without appropriate diagnostic procedures.

Raw diagnostic reports and unique vehicle or
adapter identifiers must not be published
in the public project repository.

## Read-Only Trouble Code Viewer

JeepOS includes an on-demand graphical diagnostic
trouble code viewer for stored and pending codes.

Opening the viewer does not initiate a scan.
Diagnostic requests must be explicitly requested.

The viewer supports simulated diagnostic scenarios,
day and night themes, and paginated results.

Telemetry polling temporarily pauses during a
physical diagnostic scan to preserve exclusive
serial connection ownership.

The implementation is read-only and does not clear
diagnostic trouble codes.

Offline automated validation has been completed.
Physical vehicle validation remains pending.

See the [Trouble Code Viewer Guide](docs/trouble-codes.md)
for usage, architecture, and validation limitations.

## Historical Freeze-Frame Diagnostics

JeepOS includes an on-demand viewer for historical
engine operating conditions stored by the vehicle ECU.

The viewer supports twelve historical measurements,
explicit trigger-code verification, and separate
classification of missing and unsupported data.

The implementation uses read-only SAE J1850 VPW
Mode 02 frame-zero requests.

Freeze-frame retrieval is handled by the connection
supervisor using exclusive serial ownership.

All graphical and retrieval behavior has been validated
offline. Physical vehicle validation remains pending.

See the [Freeze-Frame Diagnostics Guide](docs/freeze-frame.md)
for operating instructions and limitations.

## Additional Documentation

- [Freeze-frame diagnostics](docs/freeze-frame.md)

- [Trouble code viewer](docs/trouble-codes.md)

- [Vehicle hardware and communication findings](docs/vehicle.md)
- [Installation guide](docs/installation.md)
- [Systemd service guide](docs/systemd.md)
- [Physical vehicle validation report](docs/validation.md)
- [OBD-II diagnostic inventory](docs/obd-inventory.md)
- [Communication reliability and recovery report](docs/communication-recovery.md)

- [Polling profiles and diagnostic guide](docs/polling-profiles.md)

## OBD-II Adapter Selection

JeepOS selects the serial adapter in the following order:

1. Explicit `--port` command-line argument.
2. `JEEPOS_OBD_PORT` environment variable.
3. Automatic discovery of a recognized USB OBD-II adapter.

Automatic discovery currently supports the Vgate vLinker FS
with USB vendor ID `0403`, product ID `6015`, and matching
USB product identification.

Other compatible serial OBD-II adapters can be configured
explicitly.

Automatic discovery:

    python -m src.main --source obd

Explicit serial device:

    python -m src.main --source obd --port /dev/ttyUSB0

Environment variable:

    export JEEPOS_OBD_PORT=/dev/ttyUSB0
    python -m src.main --source obd

Persistent serial device paths can be inspected with:

    ls -l /dev/serial/by-id/

Persistent paths are recommended for explicit configuration
because Linux serial device numbering may change.

If no recognized adapter is available, JeepOS waits and
retries automatically.

If multiple recognized adapters are available, an explicit
port configuration is required.

The adapter is resolved again during each connection attempt.

The hardware diagnostic tools use the same selection logic:

    python -m tests.test_adapter
    python -m tests.test_vehicle
    python -m tests.test_polling

Each diagnostic tool also accepts the `--port` argument.

## License

JeepOS is distributed under the MIT License.

Copyright (c) 2026 icemansid.

See the [LICENSE](LICENSE) file for details.

## Validated Automatic Startup

Automatic headless JeepOS startup was physically
validated on December 6, 2026.

The Raspberry Pi automatically launches JeepOS
using systemd without requiring an SSH session.

Verified capabilities include:

- Automatic startup following an operating system reboot.
- Startup without ECU communication.
- Startup without a connected USB OBD-II adapter.
- Automatic USB adapter discovery and recovery.
- Automatic application restart following a crash.
- Graceful application termination.
- Persistent application logging.

The measured application startup time was
23.925 seconds after boot.

Automatic application crash recovery was observed
after approximately 16 seconds.

The tested systemd override is retained in
`deployment/systemd/jeepos-headless-startup.conf`.

See the [Automatic Startup Guide](docs/automatic-startup.md)
for configuration, administration, validation results
and manual shutdown procedures.

Automotive power management remains deferred.
Raspberry Pi power and operating system shutdown
are currently controlled manually.

## Historical Telemetry

[Historical Vehicle Telemetry](docs/historical-telemetry.md)

# JeepOS Installation Guide

## Automated Installation

The automated installer is the preferred method for
installing JeepOS on a supported Raspberry Pi.

### Prerequisites

- Raspberry Pi OS Lite 64-bit based on Debian 13 Trixie.
- ARM64 architecture.
- A normal user account with sudo privileges.
- Internet connectivity.
- Sufficient storage for system packages and native compilation.

The hostname, username, and project directory may be
selected by the administrator.

Prepare the operating system using Sections 4 and 5
of this guide before running the installer.

### Obtain JeepOS

    sudo apt update
    sudo apt install -y git
    git clone https://github.com/icemansid/JeepOS.git ~/jeep-display
    cd ~/jeep-display

### Run the Installer

    ./install.sh

Run the installer as a normal user, not as root.

The installer validates the operating system, installs
system dependencies, checks hardware permissions, creates
an isolated Python virtual environment, installs Python
dependencies, verifies native SDL2 and KMSDRM support,
and runs the automated regression tests.

Native Pygame compilation may take 15 minutes or longer
on a Raspberry Pi 3.

If required hardware group memberships are missing,
the installer displays the command needed to add them.

After applying group membership changes, log out and
back in before rerunning the installer.

### Installation Logs

Installation logs are stored by default in:

    ~/.local/state/jeepos/

When XDG_STATE_HOME is configured, the installer uses
its jeepos subdirectory instead.

Each execution creates a separate installation log with
owner-only read and write permissions.

Inspect the available logs:

    ls -lht "${XDG_STATE_HOME:-$HOME/.local/state}/jeepos/"

### Repeat Installation

The installer can be executed multiple times.

An existing compatible native Pygame installation is
preserved rather than unnecessarily rebuilt.

### Launch JeepOS

From the project directory:

    source .venv/bin/activate
    python -m src.main --source simulator --display terminal

For native graphical output:

    python -m src.main --source simulator --display graphics

After automated installation, continue with the hardware
and application verification procedures in Sections 13
through 20.

### Optional Systemd Service

After completing installation and verifying native
graphics operation, JeepOS can be installed as a
systemd-managed service.

The initial service uses simulated telemetry and
native KMSDRM graphics.

See the [Systemd Service Guide](systemd.md) for
installation, service management, shutdown behavior,
and troubleshooting.

Automatic boot startup should remain disabled until
service validation is complete.

After successful validation, enable automatic startup:

    sudo systemctl enable jeepos.service

The service creates its persistent application log
directory automatically:

    /var/log/jeepos/

Application logs rotate at a configured size of 5 MiB
with four retained backups.

Stop the service before performing interactive native
graphics tests:

    sudo systemctl stop jeepos.service

### Manual Installation

The following numbered sections document the complete
manual installation process for troubleshooting,
development, and recovery.

## 1. Overview

This document describes the installation and configuration
of JeepOS on a Raspberry Pi.

JeepOS is designed to operate without a graphical desktop
environment. Native graphical output is provided through
Pygame, SDL2, and the Linux KMSDRM graphics subsystem.

## 2. Verified Installation Environment

| Component | Configuration |
|-----------|---------------|
| Hardware | Raspberry Pi 3 |
| Operating system | Raspberry Pi OS Lite |
| Distribution | Debian 13.8 Trixie |
| Architecture | ARM64 |
| Kernel | 6.18.65+rpt-rpi-v8 |
| Python | 3.13.5 |
| Pygame | 2.6.1 |
| SDL2 | 2.32.4 |
| Systemd | 257 |
| Hostname | JeepOS |
| Application user | pi |
| Project directory | /home/pi/jeep-display |

The hostname, application username, and project directory
shown above are examples from the verified environment
and are not fixed installation requirements.

Other hardware and software versions may work but have not
been formally validated.

## 3. Hardware Requirements

### Required Hardware

- Raspberry Pi 3
- MicroSD card
- Suitable Raspberry Pi power supply
- USB OBD-II adapter
- Compatible video display

### Verified OBD-II Adapter

- Manufacturer: Vgate
- Model: vLinker FS USB
- USB interface: FTDI
- Serial baud rate: 115200

### Optional Development Hardware

- HDMI monitor
- USB keyboard
- JetKVM
- Ethernet connection
- Wireless network adapter

### Production Hardware

The intended production installation uses the Raspberry Pi
native composite video output.

Composite video configuration and automotive power management
will be documented after physical validation.

## 4. Operating System Installation

Use Raspberry Pi Imager to install the 64-bit Raspberry Pi
OS Lite operating system.

Configure the following during installation:

- Hostname: JeepOS or another preferred hostname
- Username: pi or another normal user with sudo access
- A secure, unique password
- SSH access
- Network connectivity
- Appropriate time zone
- Appropriate keyboard layout

A graphical desktop environment is not required.

After installation, connect to the Raspberry Pi using SSH.

    ssh pi@JeepOS.local

Replace the example username and hostname with the
values configured during operating system installation.

If hostname resolution is unavailable, use the Raspberry Pi
IP address instead.

## 5. Operating System Updates

Update the package database and installed packages.

    sudo apt update
    sudo apt full-upgrade -y

Restart the Raspberry Pi.

    sudo reboot

Reconnect using SSH after the restart.

Verify the operating system and architecture.

    cat /etc/os-release
    uname -a
    uname -m

The expected architecture is aarch64.

## 6. Install System Dependencies

Install Git, Python, virtual environment support, compiler
tools, and graphics development libraries.

    sudo apt install -y --no-install-recommends \
        git \
        python3 \
        usbutils \
        python3-venv \
        python3-dev \
        build-essential \
        pkg-config \
        libsdl2-dev \
        libsdl2-image-dev \
        libsdl2-mixer-dev \
        libsdl2-ttf-dev \
        libfreetype-dev \
        libportmidi-dev \
        libjpeg-dev \
        libpng-dev

These packages provide the build environment required to
compile Pygame against the system SDL2 libraries.

## 7. Configure User Permissions

The application user requires access to serial devices,
graphics devices, and input devices.

Add the application user to the required groups.

    sudo usermod -aG dialout,video,render,input "$(id -un)"

Restart the Raspberry Pi to apply group membership changes.

    sudo reboot

Verify the current user permissions.

    id

The following groups should be present:

| Group | Purpose |
|-------|---------|
| dialout | USB serial and OBD-II adapter access |
| video | Graphics device access |
| render | Graphics rendering device access |
| input | Keyboard and input device access |

JeepOS should run as an unprivileged user rather than root.

## 8. Obtain the JeepOS Source Code

Clone the public JeepOS Git repository:

    git clone https://github.com/icemansid/JeepOS.git ~/jeep-display

The example installation directory is ~/jeep-display.
Another writable project directory may be used.

Verify the project files.

    cd ~/jeep-display
    git status
    ls -la

The project should contain:

- README.md
- LICENSE
- install.sh
- requirements.txt
- src/
- tests/
- docs/

## 9. Create the Python Virtual Environment

From the project directory:

    python3 -m venv .venv

Activate the virtual environment.

    source .venv/bin/activate

Verify that the virtual environment is active.

    which python
    python --version

The Python executable should be located under the
project's .venv/bin/ directory.

For the example installation:

    ~/jeep-display/.venv/bin/

Update the Python package installation tools.

    python -m pip install --upgrade pip setuptools wheel

Do not install JeepOS Python dependencies globally.

## 10. Install Python Dependencies

Install the dependencies defined in requirements.txt.

    python -m pip install -r requirements.txt

Verify the installed packages.

    python -m pip list
    python -m pip check

The standard Pygame package installed during this step may
not provide native KMSDRM support.

The following section addresses this requirement.

## 11. Build Pygame with Native SDL2 Support

### Background

The standard precompiled Pygame wheel tested during JeepOS
development included its own SDL2 library.

That SDL2 library did not provide KMSDRM support.

Although headless graphics rendering worked, native graphics
output could not be initialized using the required driver.

The system-provided SDL2 library includes KMSDRM support.

Building Pygame from source against the system SDL2 library
resolved this issue.

### Build the Pygame Wheel

Create a temporary build output directory.

    mkdir -p /tmp/jeepos-wheels

Compile Pygame from source.

    python -m pip wheel \
        --no-binary=pygame \
        --no-cache-dir \
        --no-deps \
        --wheel-dir=/tmp/jeepos-wheels \
        pygame==2.6.1

Compilation may take several minutes on a Raspberry Pi 3.

Verify that the wheel was created.

    ls -lh /tmp/jeepos-wheels/

### Install the Compiled Wheel

Replace the previously installed Pygame package.

    python -m pip install \
        --force-reinstall \
        --no-deps \
        /tmp/jeepos-wheels/pygame-2.6.1-*.whl

Verify the installed version.

    python - <<'PY'
    import pygame

    print("Pygame:", pygame.version.ver)
    print("SDL:", pygame.get_sdl_version())
    PY

The verified development environment reports:

    Pygame: 2.6.1
    SDL: (2, 32, 4)

Future operating system updates may provide newer SDL2
versions.

The presence of KMSDRM support is more important than
matching the SDL2 version exactly.

## 12. Verify SDL2 Video Drivers

Inspect the SDL2 library loaded by Pygame.

    python - <<'PY'
    import ctypes
    import pygame.base

    sdl = ctypes.CDLL(pygame.base.__file__)

    sdl.SDL_GetNumVideoDrivers.restype = ctypes.c_int

    sdl.SDL_GetVideoDriver.argtypes = [ctypes.c_int]
    sdl.SDL_GetVideoDriver.restype = ctypes.c_char_p

    drivers = [
        sdl.SDL_GetVideoDriver(i).decode()
        for i in range(sdl.SDL_GetNumVideoDrivers())
    ]

    print("Available SDL2 video drivers:")

    for driver in drivers:
        print(" -", driver)

    supported = any(
        driver.lower() == "kmsdrm"
        for driver in drivers
    )

    print("KMSDRM supported:", supported)

    if not supported:
        raise SystemExit(1)
    PY

The expected result is:

    KMSDRM supported: True

If KMSDRM is unavailable, verify that Pygame was compiled
against the system SDL2 library rather than installed from
a precompiled wheel.

## 13. Verify Linux Graphics Devices

Inspect the available Direct Rendering Manager devices.

    ls -l /dev/dri/

The verified Raspberry Pi 3 environment contains:

    /dev/dri/card0
    /dev/dri/renderD128

Inspect available display connectors.

    ls /sys/class/drm/

Inspect HDMI display modes when the HDMI connector is
available.

    cat /sys/class/drm/card0-HDMI-A-1/modes

The graphics device numbering and connector names may
differ between systems.

The presence of a framebuffer device under /dev/fb is
not required for the JeepOS KMSDRM graphics engine.

## 14. Verify OBD-II Adapter Access

Connect the USB OBD-II adapter.

Verify USB enumeration:

    lsusb

Inspect available serial devices:

    python -m serial.tools.list_ports -v

Verify automatic discovery:

    python -c "from src.obd.adapter import discover_adapters; print(discover_adapters())"

The verified Vgate vLinker FS should appear as a recognized
serial device.

### OBD-II Adapter Selection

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

Physical ECU communication requires the adapter to be
connected to the vehicle with the ignition switched on.


## 15. Run Automated Regression Tests

Run the complete hardware-independent test suite.

    python -m unittest discover -s tests/unit -q

The current development test suite contains 442 passing
automated regression tests.

The test count will increase as development continues.

Communication warnings may appear during tests that
intentionally simulate vehicle connection failures.

The final result should report OK.

## 16. Verify Headless Graphics

Headless graphics testing does not require a physical
monitor or OBD-II adapter.

Run the graphics engine test.

    python -m tests.test_display_engine \
        --driver dummy \
        --width 640 \
        --height 480 \
        --duration 5

Run the integrated dashboard test.

    python -m tests.test_dashboard \
        --driver dummy \
        --width 640 \
        --height 480 \
        --duration 10

Both tests should complete successfully.

## 17. Verify Native Graphics Output

Connect a compatible HDMI display or JetKVM.

Run the native graphics engine test.

    python -m tests.test_display_engine \
        --width 1024 \
        --height 768 \
        --duration 30

The verified development configuration uses:

| Setting | Value |
|---------|-------|
| SDL video driver | KMSDRM |
| Logical canvas | 640x480 |
| HDMI output | 1024x768 |
| Target frame rate | 30 FPS |

During development, 1024x768 provided stable JetKVM output.

The tested 640x480 HDMI mode produced intermittent JetKVM
output, while 1280x720 did not produce a usable image.

These observations apply to the tested HDMI and JetKVM
configuration and do not establish limitations of the
JeepOS rendering engine.

## 18. Verify the Complete Application

### Simulator

    python -m src.main \
        --source simulator \
        --display graphics \
        --show-fps

### Mock Vehicle

    python -m src.main \
        --source mock \
        --display graphics \
        --show-fps

### Simulated Engine-Off Mode

    python -m src.main \
        --source simulator \
        --display graphics \
        --engine-off

### Terminal Dashboard

    python -m src.main \
        --source simulator \
        --display terminal

Verify the following:

- All nine telemetry instruments display values.
- Analog gauges animate smoothly.
- Digital measurement units remain stationary.
- The graphical display remains responsive.
- The T key toggles day and night themes.
- The F key toggles the frame rate indicator.
- ESC exits the graphical application.
- Ctrl+C terminates the application cleanly.

## 19. Verify Connection Recovery

With the physical OBD-II adapter disconnected, run:

    python -m src.main \
        --source obd \
        --display graphics \
        --show-fps

The application should remain operational while attempting
to establish vehicle communication.

The dashboard should indicate that the vehicle connection
is being established or recovered.

Unavailable telemetry should not be displayed as valid
zero measurements.

Review the application log.

    tail -n 50 jeepos.log

Connection attempts should occur approximately every five
seconds with the default configuration.

## 20. Installation Acceptance Checklist

- [ ] Raspberry Pi OS Lite installed
- [ ] ARM64 architecture verified
- [ ] SSH access configured
- [ ] System packages installed
- [ ] Application user permissions configured
- [ ] JeepOS source code available
- [ ] Python virtual environment created
- [ ] Python dependencies installed
- [ ] Pygame compiled against system SDL2
- [ ] KMSDRM support verified
- [ ] Graphics devices accessible
- [ ] OBD-II adapter detected
- [ ] Automated regression tests passed
- [ ] Headless graphics verified
- [ ] Native HDMI graphics verified
- [ ] Simulator dashboard verified
- [ ] Mock vehicle dashboard verified
- [ ] Day and night themes verified
- [ ] Connection recovery verified
- [ ] Clean application shutdown verified

## 21. Known Limitations

- Native composite video output has not yet been validated.
- Integrated graphical operation in the physical vehicle
  has not yet been validated.
- Automotive power management remains under development.
- Unexpected power-loss resilience has not been validated.
- The manual and automated installation procedures have
  been validated using a separately imaged microSD card.
- Repeated installer execution and native Pygame
  preservation were validated on the development system.
- Additional fresh-install adapter tests and installer
  repeatability tests were waived.
- One unattended warm reboot and one unattended cold boot
  have been validated successfully.
- Additional reboot reliability cycles were waived.
- Log rotation is covered by automated testing, but
  full-size production log rotation remains unverified.

## 22. Next Steps

Systemd deployment, automatic startup, graceful shutdown,
automatic application restart, and persistent rotating
application logging have been implemented and validated
within the documented development scope.

Integrated stationary physical vehicle telemetry
testing was completed on December 5, 2026.

The production application successfully demonstrated
all nine telemetry measurements, automatic ECU
communication recovery, physical USB adapter recovery,
and graceful shutdown.

Physical vehicle operation was also validated using
a temporary systemd override with the OBD-II source
and terminal display backend.

See the [Physical Vehicle Validation Report](validation.md)
for detailed results, measured performance, engineering
observations, and deferred validation.

See the [Vehicle Configuration Guide](vehicle.md) for
verified vehicle compatibility and diagnostic procedures.

See the [Systemd Service Guide](systemd.md) for temporary
physical vehicle service configuration and restoration.

Remaining production deployment activities include:

- Investigation of periodic J1850 communication errors
- Refinement of ECU connectivity and sensor status reporting
- Native graphical validation with live vehicle telemetry
- Composite video configuration and validation
- Final production display selection and integration
- Moving-vehicle telemetry validation
- Automotive power management
- Automatic boot startup using the physical OBD-II source
- Unexpected power-loss resilience
- Long-term unattended vehicle operation
- Final vehicle installation
- Home Assistant integration

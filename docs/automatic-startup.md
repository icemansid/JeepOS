# Automatic Application Startup

## Overview

JeepOS supports automatic application startup using
systemd on Raspberry Pi OS.

Headless physical OBD-II startup was validated on
December 6, 2026, using a Raspberry Pi 3 and the
vLinker FS USB adapter.

Automatic application startup is independent of
automotive ignition and power management.

The Raspberry Pi currently uses manually controlled
power and manually initiated operating system shutdown.

## Validated Configuration

| Setting | Value |
|---|---|
| Service | jeepos.service |
| Service user | pi |
| Application source | obd |
| Polling profile | standard |
| Display backend | terminal |
| Snapshot interval | 1 second |
| Restart policy | on-failure |
| Restart delay | 15 seconds |
| Service stop timeout | 90 seconds |
| Persistent log | /var/log/jeepos/jeepos.log |

The terminal dashboard output is suppressed while
running headless to avoid excessive journal output.

Persistent application logging remains enabled.

## Installation

The standard JeepOS systemd service must already
be installed.

The validated headless override is stored at:

    deployment/systemd/jeepos-headless-startup.conf

Review existing service overrides before installation
to avoid replacing unrelated configuration.

From the project directory:

    sudo install -D -m 0644 \
        deployment/systemd/jeepos-headless-startup.conf \
        /etc/systemd/system/jeepos.service.d/90-headless-startup.conf

    sudo systemctl daemon-reload
    sudo systemd-analyze verify jeepos.service
    sudo systemctl enable --now jeepos.service

The original systemd service file is preserved.

## Service Administration

Check service status:

    systemctl status jeepos.service

Stop the application:

    sudo systemctl stop jeepos.service

Start the application:

    sudo systemctl start jeepos.service

Restart the application:

    sudo systemctl restart jeepos.service

Disable automatic startup and stop the application:

    sudo systemctl disable --now jeepos.service

Re-enable automatic startup:

    sudo systemctl enable --now jeepos.service

View the current boot service journal:

    sudo journalctl -b -u jeepos.service

View the persistent application log:

    sudo tail -f /var/log/jeepos/jeepos.log

Stop the service before running independent diagnostics
that require exclusive ownership of the USB adapter.

## Manual Raspberry Pi Shutdown

Request a graceful operating system shutdown:

    sudo shutdown -h now

Wait for shutdown to complete before disconnecting
the Raspberry Pi power supply.

When power is manually restored, Linux boots and
the enabled JeepOS service starts automatically.

Automotive power switching is not currently implemented.

## Physical Validation

| Validation | Result |
|---|---|
| Service configuration | Passed |
| Graceful application stop | Passed |
| Automatic boot startup | Passed |
| Startup with ECU unavailable | Passed |
| Startup without USB adapter | Passed |
| Automatic USB adapter discovery | Passed |
| Hotplug recovery without application restart | Passed |
| Automatic application crash recovery | Passed |
| Post-recovery application stability | Passed |
| Persistent application logging | Passed |

### Measured Startup Performance

| Measurement | Result |
|---|---:|
| Application process startup | 23.925 seconds |
| Complete system startup | 30.230 seconds |
| Configured crash restart delay | 15 seconds |
| Observed crash recovery detection | 16 seconds |
| Post-recovery stability checks | 4 of 4 |
| Unexpected systemd restarts during hotplug test | 0 |

These measurements describe the tested Raspberry Pi
and software configuration and are not guaranteed
startup times for other hardware configurations.

Application startup does not imply that ECU
communication has already been established.

### Adapter Recovery

JeepOS successfully started without a USB adapter
and remained operational while periodically
attempting adapter discovery.

After the adapter was connected, JeepOS established
adapter-only operation without restarting the
application process.

The vehicle ignition remained off during this test.

Live ECU communication following automatic boot
with the expanded diagnostic features remains
subject to physical vehicle validation.

## Deferred Work

The following activities remain deferred:

- Composite video startup configuration.
- Automatic graphical dashboard presentation.
- Automotive ignition sensing.
- Automatic hardware power switching.
- Ignition-controlled operating system shutdown.
- Unexpected electrical power loss resilience.
- Long-term unattended vehicle operation.

The hardware-independent ignition state machine
is retained under src/power for future integration.

No GPIO access or automatic ignition-triggered
operating system shutdown is currently enabled.

## Related Documentation

- [Installation guide](installation.md)
- [Systemd service guide](systemd.md)
- [Vehicle configuration](vehicle.md)
- [Communication recovery](communication-recovery.md)
- [Physical validation](validation.md)
- [Project README](../README.md)

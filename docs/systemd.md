# JeepOS Systemd Service

## Overview

JeepOS supports operation as a systemd-managed service
on Raspberry Pi OS Lite.

The service provides:

- Non-root application execution
- Native KMSDRM graphics
- Graceful SIGTERM shutdown
- Automatic recovery from application failures
- Restart rate limiting
- Systemd journal integration

## Prerequisites

- Completed JeepOS installation
- Functional Python virtual environment
- Native SDL2 and Pygame installation
- Available DRM-compatible display output
- Appropriate video, render, input, and dialout
  group membership

## Service Definition

The service definition is located at:

    deployment/systemd/jeepos.service

The initial configuration uses:

| Setting | Value |
| --- | --- |
| User | pi |
| Group | pi |
| Installation | /home/pi/jeep-display |
| Data source | Simulator |
| Display | Graphics |
| Driver | KMSDRM |
| Resolution | 1024 x 768 |
| Target FPS | 30 |
| Restart policy | On failure |
| Restart delay | 5 seconds |
| Shutdown timeout | 90 seconds |

Adjust the user, group, installation directory, and
Python executable before installation if necessary.

## Installation

From the JeepOS repository:

    sudo systemd-analyze verify deployment/systemd/jeepos.service

    sudo install -m 644 deployment/systemd/jeepos.service \
        /etc/systemd/system/jeepos.service

    sudo systemctl daemon-reload

Automatic startup is not enabled during initial
service validation.

## Service Management

Start JeepOS:

    sudo systemctl start jeepos.service

Stop JeepOS:

    sudo systemctl stop jeepos.service

Restart JeepOS:

    sudo systemctl restart jeepos.service

View service status:

    systemctl status jeepos.service --no-pager -l

View service logs:

    sudo journalctl -u jeepos.service -n 50 --no-pager

Follow service logs:

    sudo journalctl -u jeepos.service -f

View application logs from the installation directory:

    tail -f jeepos.log

## Graceful Shutdown

JeepOS handles SIGTERM and SIGINT through a centralized
shutdown controller.

During normal shutdown, JeepOS:

1. Requests application shutdown.
2. Exits the active display loop.
3. Releases graphical resources.
4. Disconnects the active telemetry source.
5. Waits for applicable background workers.
6. Reports the final application exit status.

Cleanup failures are reported as application failures
rather than successful shutdowns.

The systemd service allows up to 90 seconds for shutdown
before forcibly terminating remaining processes.

## Automatic Failure Recovery

Systemd restarts JeepOS following unexpected application
failures.

The configured restart delay is five seconds.

The service limits startup attempts to five within a
60-second interval to prevent continuous restart loops.

A normal service stop does not trigger automatic restart.

## Troubleshooting

### KMSDRM Not Available

If JeepOS reports:

    pygame.error: kmsdrm not available

Verify that a compatible display is connected.

Check DRM connector status:

    for connector in /sys/class/drm/card*-*/status; do
        echo "$connector: $(cat "$connector")"
    done

Check graphics device permissions:

    ls -l /dev/dri/
    id

Check for competing graphics processes:

    sudo fuser -v /dev/dri/card0 /dev/dri/renderD128

During Raspberry Pi 3 validation, KMSDRM initialization
failed when the HDMI KVM was disconnected.

Connecting the KVM restored successful operation without
changes to the service configuration.

### Service Start Rate Limit

After correcting a startup failure:

    sudo systemctl reset-failed jeepos.service
    sudo systemctl start jeepos.service

## Validation Results

Validated on Raspberry Pi 3 using Raspberry Pi OS Lite,
64-bit Debian 13, Python 3.13.5, Pygame 2.6.1, and
system SDL2 2.32.4.

| Validation | Result |
| --- | --- |
| Automated regression tests | 421 passed |
| Service definition verification | Passed |
| Non-root service execution | Passed |
| Native KMSDRM initialization | Passed |
| Graceful shutdown | 0.979 seconds |
| Normal shutdown exit code | 0 |
| Graphics resource release | Passed |
| Manual service restart | Passed |
| Automatic crash recovery | Passed |
| Graphics reinitialization | Passed |

## Current Limitations

Initial service validation uses simulated telemetry
and HDMI video output.

Physical OBD-II shutdown behavior, composite video,
repeated signals during cleanup, and automatic boot
startup require additional validation.

Application file log rotation is not yet implemented.

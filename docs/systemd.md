# JeepOS Systemd Service

## Overview

JeepOS supports operation as a systemd-managed service
on Raspberry Pi OS Lite.

The service provides:

- Non-root application execution
- Native KMSDRM graphics
- Graceful SIGTERM shutdown
- Automatic recovery from application failures
- Automatic startup at operating system boot
- Persistent application logging
- Automatic size-based log rotation
- Restricted log file permissions
- Continuous failure recovery with a restart delay
- Systemd journal integration

## Prerequisites

- Completed JeepOS installation
- Functional Python virtual environment
- Native SDL2 and Pygame installation
- Available DRM-compatible display output when using
  the native graphical backend
- Appropriate video, render, input, and dialout
  group membership
- Compatible USB OBD-II adapter when using the
  physical vehicle data source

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
| Restart delay | 15 seconds |
| Startup rate limit | Disabled |
| Application log | /var/log/jeepos/jeepos.log |
| Log directory permissions | 0750 |
| Service umask | 0077 |
| Configured log file size | 5 MiB |
| Rotated log backups | 4 |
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

View recent application logs:

    tail -n 50 /var/log/jeepos/jeepos.log

Follow application logs across rotation:

    tail -F /var/log/jeepos/jeepos.log

## Physical Vehicle Service Configuration

The repository service definition defaults to simulated
telemetry and native graphical output.

Physical vehicle operation can be tested without modifying
the repository service definition by creating a temporary
systemd drop-in override.

### Enable Temporary Vehicle Mode

Stop the existing service:

    sudo systemctl stop jeepos.service

Create the service override directory:

    sudo mkdir -p /etc/systemd/system/jeepos.service.d

Verify that vehicle-test.conf does not already exist
before creating the temporary override.

Create the temporary override:

    sudo tee /etc/systemd/system/jeepos.service.d/vehicle-test.conf >/dev/null <<'EOF'
    [Service]
    ExecStart=
    ExecStart=/home/pi/jeep-display/.venv/bin/python -m src.main --source obd --display terminal
    EOF

Adjust the Python executable path if the installation
directory differs from the example configuration.

The empty ExecStart assignment clears the original
command before assigning the replacement command.

Reload and verify the service configuration:

    sudo systemctl daemon-reload
    sudo systemd-analyze verify jeepos.service
    systemctl cat jeepos.service

Start the service:

    sudo systemctl start jeepos.service

Inspect service state and restart counters:

    systemctl show jeepos.service -p ActiveState -p SubState -p MainPID -p NRestarts

Monitor physical vehicle communication:

    tail -F /var/log/jeepos/jeepos.log

The terminal backend does not require HDMI or another
physical display connection.

The terminal dashboard is not intended to provide a
live interactive display through the systemd journal.

The application log provides connection transitions,
diagnostic command activity, and shutdown events.

### Ignition-Off Operation

The USB OBD-II adapter may remain accessible while
the vehicle ECU is unavailable.

JeepOS continues automatic connection attempts using
the configured five-second reconnection delay.

The systemd service can remain active while the
application connection supervisor is reconnecting.

An active systemd service does not necessarily indicate
that valid ECU telemetry is available.

Application-level connection recovery is separate from
systemd process-level failure recovery.

### Restore Original Service Configuration

Stop the service:

    sudo systemctl stop jeepos.service

Remove only the temporary vehicle-mode override:

    sudo rm /etc/systemd/system/jeepos.service.d/vehicle-test.conf

Reload and verify the restored configuration:

    sudo systemctl daemon-reload
    sudo systemd-analyze verify jeepos.service
    systemctl cat jeepos.service

Verify the installed base service definition:

    cmp deployment/systemd/jeepos.service /etc/systemd/system/jeepos.service

This comparison assumes the installed base service
has not been intentionally customized.

The original simulator and graphical display
configuration is restored when no other overrides
modify ExecStart.

The temporary override does not change whether
automatic startup is enabled.

Leave automatic startup disabled during initial
physical vehicle testing.

Do not run another JeepOS instance against the same
OBD-II adapter or application log file while the
service is active.

## Automatic Startup

After successful manual service validation, enable
automatic startup:

    sudo systemctl enable jeepos.service

Verify automatic startup:

    systemctl is-enabled jeepos.service

Disable automatic startup:

    sudo systemctl disable jeepos.service

Disabling startup does not stop an already running service.

JeepOS starts without an interactive login, SSH session,
or graphical desktop environment.

## Persistent Application Logging

Systemd creates the application log directory using
LogsDirectory=jeepos and LogsDirectoryMode=0750.

The service sets JEEPOS_LOG_FILE to:

    /var/log/jeepos/jeepos.log

Manual execution defaults to jeepos.log in the current
working directory unless JEEPOS_LOG_FILE is configured.

The configured parent directory must exist and be writable.

The rotating file handler uses a configured maximum size
of 5 MiB and retains four backups:

    jeepos.log
    jeepos.log.1
    jeepos.log.2
    jeepos.log.3
    jeepos.log.4

The nominal combined storage allocation is 25 MiB.
This is not a filesystem quota or a strict disk usage limit.

New log files are created with owner-only permissions.
Existing file permissions are not automatically corrected.

The default logging level is INFO. The --debug argument
enables DEBUG logging.

Systemd journal storage and retention are independent
of the application log rotation policy.

Multiple application instances must not share a log file.

Inspect log files and permissions:

    ls -lh /var/log/jeepos/
    stat -c '%a %U:%G %n' /var/log/jeepos/jeepos.log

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

The configured restart delay is 15 seconds.

Startup rate limiting is disabled so that temporary
hardware or display failures do not leave the service
permanently stopped.

The restart delay reduces the frequency of repeated
startup attempts.

A normal service stop or successful application exit
does not trigger automatic restart.

Extended failure recovery was validated by disconnecting
the HDMI KVM and allowing repeated startup failures.
JeepOS recovered automatically after nine restart
attempts when the display became available again.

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

### Repeated Startup Failures

Inspect service state and restart counters:

    systemctl show jeepos.service -p ActiveState -p NRestarts

Review the application log:

    tail -n 50 /var/log/jeepos/jeepos.log

Stop the service while investigating persistent failures:

    sudo systemctl stop jeepos.service

After correcting the underlying problem:

    sudo systemctl start jeepos.service

### Logging Initialization Failure

Verify that the configured log directory exists and is
writable by the service account.

Inspect startup errors in the systemd journal:

    sudo journalctl -u jeepos.service -n 50 --no-pager

## Validation Results

Validated on Raspberry Pi 3 using Raspberry Pi OS Lite,
64-bit Debian 13, Python 3.13.5, Pygame 2.6.1, and
system SDL2 2.32.4.

| Validation | Result |
| --- | --- |
| Automated regression tests | 442 passed |
| Service definition verification | Passed |
| Non-root service execution | Passed |
| Native KMSDRM initialization | Passed |
| Graceful shutdown | 0.979 seconds |
| Normal shutdown exit code | 0 |
| Graphics resource release | Passed |
| Manual service restart | Passed |
| Automatic crash recovery | Passed |
| Graphics reinitialization | Passed |
| Persistent application logging | Passed |
| Production log permissions | Passed |
| Automated log rotation tests | Passed |
| Extended startup failure recovery | Passed |
| Automatic boot startup | Passed |
| Unattended warm reboot | Passed |
| Unattended cold boot | Passed |
| Operating system shutdown | Passed |
| Additional reboot cycles | Waived |

### Boot Performance

| Measurement | Warm reboot | Cold boot |
|-------------|-------------|-----------|
| Kernel startup | 4.747s | 4.770s |
| Userspace startup | 26.801s | 26.790s |
| Total OS startup | 31.548s | 31.560s |
| Graphics initialization | 5.547s | 5.529s |
| Automatic restart attempts | 0 | 0 |

Both boot cycles initialized the graphical dashboard
without SSH login or manual service intervention.

Persistent application logs confirmed successful
SIGTERM shutdown and exit code 0 before both boots.

These measurements apply to the tested Raspberry Pi 3
development configuration.

### Physical Vehicle Service Validation

Date: December 5, 2026

Physical vehicle service operation was validated using
a Raspberry Pi 3, Vgate vLinker FS USB adapter, and
2004 Jeep Wrangler with a 4.0L inline-six engine.

The service used the physical OBD-II source and
terminal backend through a temporary systemd override.

| Validation | Result |
|---|---|
| Physical USB adapter discovery | Passed |
| Ignition-off service startup | Passed |
| Automatic ECU communication recovery | Passed |
| Application process retained during recovery | Passed |
| Supported commands discovered after recovery | 48 |
| Final ECU connection initialization | 2.018 seconds |
| Polling activity for all nine telemetry commands | Passed |
| Persistent physical vehicle logging | Passed |
| Unexpected systemd restarts | 0 |
| Graceful systemctl stop duration | 476 ms |
| Application shutdown duration | 18 ms |
| Normal shutdown exit code | 0 |
| Serial device release | Passed |
| Remaining application processes | None |
| Service configuration restoration | Passed |

The service remained active during ignition-off ECU
unavailability and established vehicle communication
automatically after ignition recovery.

No manual service restart was required.

The exact ignition-on-to-connection interval was not
independently measured.

A recent application log sample contained 198 polling
requests distributed across all nine telemetry commands.

INFO-level service logging confirmed polling activity
but did not independently verify every decoded value
or its freshness.

All nine measurement values and freshness indicators
were verified separately during interactive physical
vehicle testing.

The temporary override was removed following validation.
The original simulator and graphical configuration was
restored, and the service was left inactive and disabled.

See the [Physical Vehicle Validation Report](validation.md)
for detailed results and engineering observations.

## Current Limitations

Native graphical service validation used simulated
telemetry and HDMI video output.

Physical vehicle service validation used the terminal
backend without a connected display.

The following require additional validation:

- Native graphical service operation with live vehicle telemetry
- Automatic boot startup using the physical OBD-II source
- Moving-vehicle telemetry operation
- Automotive power and ignition management
- Composite video output
- Repeated signals during application cleanup
- Unexpected power-loss resilience
- Full-size production log rotation
- Long-term unattended operation

One warm reboot and one cold boot were successfully
validated. Additional reboot reliability cycles were
waived.

The service is not yet configured for final vehicle
operation.

# Historical Vehicle Telemetry

JeepOS records timestamped vehicle observations locally and
delivers them directly to Home Assistant through MQTT.

Internet connectivity is not required.

## Production configuration

- Source: physical OBD-II
- Polling profile: standard
- Historical interval: one second
- Automatic upload interval: 60 seconds
- Database capacity threshold: 512 MiB
- Minimum free disk space: 512 MiB
- Automatic deletion: disabled pending RTC validation

## Local storage

Production observations are stored in:

    ~/.local/state/jeepos/history/obd.sqlite3

Physical, simulated and mock data sources are isolated.

Observations preserve original timestamps, clock quality,
connection state, sensor values and sensor freshness.

## MQTT delivery

Historical observations remain queued when the broker is
unreachable. Delivery resumes during future upload attempts.

MQTT transport uses QoS 1 and non-retained messages.

Records are marked acknowledged only after Home Assistant
confirms durable database storage.

Repeated deliveries do not create duplicate observations.

## Credentials

Production configuration is stored in:

    ~/.config/jeepos/history-upload-obd.json

The configuration directory has permissions 700.
The credentials file has permissions 600.

Credentials are stored outside the repository.

MQTT without TLS requires explicit opt-in and should only
be used on a trusted private network or protected VPN.

## Home Assistant

The JeepOS custom integration uses the existing MQTT broker.

Historical data is stored in a dedicated SQLite archive
within Home Assistant's configuration directory.

No intermediary server or external database is required.

The Vehicle History card supports:

- Physical and simulated archive selection
- UTC date and time selection
- Measurement selection
- Historical graphs
- Minimum, average and maximum measurements
- Individual observation inspection
- Missing and stale measurement handling
- Clock quality warnings

Historical queries are limited to 24-hour windows and
5000 returned observations per request.

## Validation

Validated on Raspberry Pi and Home Assistant:

- Persistent SQLite recording
- Complete simulated telemetry
- Original historical timestamp preservation
- Automatic MQTT delivery
- Broker outage retention
- Duplicate prevention
- Saved MQTT credentials
- Historical dashboard visualization
- Production service and upload timer activation

Production connection-event delivery has been verified.
Fresh physical vehicle measurement validation remains pending.

## Deferred work

- DS3231 real-time clock integration
- VK-162 GPS integration
- Historical route visualization
- Automatic acknowledged-record maintenance
- Physical composite video validation

## Physical road test validation

Completed December 6, 2026.

- Physical observations recorded: 834
- Moving vehicle observations: 621
- Connected observations: 831
- All nine standard measurements validated
- Automatic wireless reconnection verified
- Offline backlog delivered: 679 observations
- Upload batches: 8
- Recovery to completed delivery: 28 seconds
- Pending observations after recovery: 0
- SQLite database integrity verified
- Physical Home Assistant graphs verified

Clock quality:

- NTP verified: 804 observations
- Unverified: 30 observations

Hardware RTC integration remains planned to improve
timestamp reliability during offline cold starts.

No manual application restart or upload was required
to recover historical delivery.

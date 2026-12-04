# JeepOS Vehicle Configuration

## Vehicle

- Year: 2004
- Manufacturer: Jeep
- Model: Wrangler
- Diagnostic protocol: SAE J1850 VPW
- Protocol ID: 2
- Vehicle bus speed: 10.4 kbps

## OBD-II Adapter

- Manufacturer: Vgate
- Model: vLinker FS
- USB chipset: FTDI FT-X
- USB ID: 0403:6015
- Serial baud rate: 115200
- Linux driver: ftdi_sio
- ELM identification: ELM327 v2.3
- STN identification: STN1170 v4.3.2

## Serial Device Configuration

The verified adapter supports automatic discovery.

Inspect available persistent serial device paths:

    ls -l /dev/serial/by-id/

Example persistent device path:

    /dev/serial/by-id/usb-www.vgatemall.com_vLinker_FS_YOUR-SERIAL-if00-port0

The serial number varies between individual adapters.

An explicit port can be configured using `--port` or
the `JEEPOS_OBD_PORT` environment variable.

## Performance Benchmark

Date: December 3, 2026
Samples per command: 10

| Command | Average ms | Success |
|---|---:|---:|
| RPM | 129.4 | 9/10 |
| SPEED | 121.4 | 10/10 |
| THROTTLE_POS | 110.2 | 10/10 |
| ENGINE_LOAD | 94.2 | 10/10 |
| COOLANT_TEMP | 97.4 | 10/10 |
| INTAKE_TEMP | 94.2 | 10/10 |
| INTAKE_PRESSURE | 94.3 | 10/10 |
| TIMING_ADVANCE | 95.9 | 10/10 |
| ELM_VOLTAGE | 15.8 | 10/10 |

Overall success rate: 98.9%

## Unsupported Commands

- FUEL_LEVEL
- CONTROL_MODULE_VOLTAGE
- RUN_TIME

## Design Considerations

- Sequential OBD-II requests.
- Prioritized sensor polling.
- Independent display refresh rate.
- Individual sensor freshness tracking.
- Read-only diagnostic operations.
- Automatic connection recovery.
- Missing readings must not be interpreted as zero.

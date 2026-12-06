"""Integrated JeepOS graphical dashboard."""

import pygame

from src.display.fonts import FontManager
from src.display.gauge import AnalogGauge, GaugeConfig
from src.display.instrument import (
    DigitalInstrument,
    InstrumentConfig,
)
from src.display.theme import DEFAULT_THEME, TYPOGRAPHY
from src.display.calibration import ThrottleCalibration
from src.obd.health import ConnectionState
from src.obd.sensors import SENSORS
from src.obd.telemetry import SensorStatus
from src.display.diagnostic_view import diagnostic_rows


class GraphicalDashboard:
    """Render vehicle telemetry on a 640x480 canvas."""

    WIDTH = 640
    HEIGHT = 480

    def __init__(self, theme=DEFAULT_THEME):
        self.throttle_calibration = (
            ThrottleCalibration.from_environment()
        )
        self.theme = theme
        self.fonts = FontManager(max_cache_size=512)

        self.connection_state = (
            ConnectionState.DISCONNECTED
        )

        self.source = "UNKNOWN"

        self.diagnostics_enabled = False
        self.show_diagnostics = False
        self._diagnostic_telemetry = None

        self.gauges = {
            "vehicle_speed_mph": AnalogGauge(
                config=GaugeConfig(
                    label="VEHICLE SPEED",
                    unit="MPH",
                    maximum=100,
                    major_intervals=10,
                    minor_intervals=5,
                ),
                center=(170, 144),
                radius=88,
                fonts=self.fonts,
                theme=theme,
                compact=True,
            ),

            "engine_rpm": AnalogGauge(
                config=GaugeConfig(
                    label="ENGINE SPEED",
                    unit="RPM",
                    maximum=6000,
                    major_intervals=6,
                    minor_intervals=5,
                    label_divisor=1000,
                ),
                center=(470, 144),
                radius=88,
                fonts=self.fonts,
                theme=theme,
                compact=True,
            ),
        }

        configs = [
            (
                "coolant_temp_f",
                InstrumentConfig(
                    "COOLANT", "°F",
                    maximum=260,
                    warning_high=225,
                    critical_high=245,
                ),
            ),
            (
                "battery_voltage",
                InstrumentConfig(
                    "BATTERY", "V",
                    maximum=16,
                    decimals=1,
                    warning_low=12,
                    critical_low=11,
                    warning_high=15,
                    critical_high=15.5,
                ),
            ),
            (
                "engine_load_pct",
                InstrumentConfig(
                    "ENGINE LOAD", "%",
                ),
            ),
            (
                "intake_temp_f",
                InstrumentConfig(
                    "INTAKE", "°F",
                    minimum=-40,
                    maximum=180,
                ),
            ),
            (
                "manifold_pressure_kpa",
                InstrumentConfig(
                    "MANIFOLD", "kPa",
                    maximum=110,
                ),
            ),
            (
                "throttle_position_pct",
                InstrumentConfig(
                    "THROTTLE", "%",
                ),
            ),
        ]

        self.instruments = {}

        for index, (name, config) in enumerate(configs):
            column = index % 3
            row = index // 3

            self.instruments[name] = DigitalInstrument(
                config=config,
                rect=(
                    30 + column * 196,
                    264 + row * 72,
                    188,
                    64,
                ),
                fonts=self.fonts,
                theme=theme,
                compact=True,
            )

        self.timing = DigitalInstrument(
            config=InstrumentConfig(
                "IGNITION TIMING", "°",
                minimum=-30,
                maximum=60,
                signed_timing=True,
                show_bar=False,
            ),
            rect=(30, 408, 580, 40),
            fonts=self.fonts,
            theme=theme,
            compact=True,
        )

    def set_theme(self, theme):
        self.theme = theme

        for gauge in self.gauges.values():
            gauge.set_theme(theme)

        for instrument in self.instruments.values():
            instrument.set_theme(theme)

        self.timing.set_theme(theme)

    def sensor_reading(self, telemetry, name):
        sensor = telemetry.sensors.get(name)

        if sensor is not None:
            value = sensor.value
            status = sensor.status(
                SENSORS[name].stale_after
            )
        else:
            value = getattr(telemetry, name, None)

            if value is None:
                status = SensorStatus.UNAVAILABLE
            elif telemetry.is_stale(
                SENSORS[name].stale_after
            ):
                status = SensorStatus.STALE
            else:
                status = SensorStatus.FRESH

        if (
            status == SensorStatus.FRESH
            and self.connection_state not in (
                ConnectionState.CONNECTED,
                ConnectionState.DEGRADED,
            )
            and not (
                name == "battery_voltage"
                and self.connection_state
                == ConnectionState.ADAPTER_ONLY
            )
        ):
            status = SensorStatus.STALE

        value = self.throttle_calibration.display_value(
            name, value, self.source
        )

        return value, status

    def update(
        self,
        telemetry,
        dt,
        source="UNKNOWN",
        connection_state=ConnectionState.CONNECTED,
    ):
        self.source = source.upper()
        self._diagnostic_telemetry = telemetry
        self.connection_state = ConnectionState(
            connection_state
        )

        for name, gauge in self.gauges.items():
            value, status = self.sensor_reading(
                telemetry, name
            )

            gauge.set_value(value, status)
            gauge.update(dt)

        for name, instrument in self.instruments.items():
            value, status = self.sensor_reading(
                telemetry, name
            )

            instrument.set_value(value, status)

        value, status = self.sensor_reading(
            telemetry, "ignition_timing_deg"
        )

        self.timing.set_value(value, status)

    def connection_color(self):
        colors = {
            ConnectionState.CONNECTED:
                self.theme.success,

            ConnectionState.CONNECTING:
                self.theme.muted,

            ConnectionState.ADAPTER_ONLY:
                self.theme.muted,

            ConnectionState.DEGRADED:
                self.theme.warning,

            ConnectionState.RECONNECTING:
                self.theme.warning,

            ConnectionState.DISCONNECTED:
                self.theme.danger,
        }

        return colors[self.connection_state]

    def _draw_header(self, target):
        self.fonts.draw(
            target,
            "JeepOS",
            (30, 20),
            TYPOGRAPHY.title,
            self.theme.primary,
            bold=True,
        )

        status = (
            self.connection_state.value
            .upper()
            .replace("_", " ")
        )

        self.fonts.draw(
            target,
            f"{self.source} | {status}",
            (610, 33),
            18,
            self.connection_color(),
            align="midright",
            bold=True,
        )

        pygame.draw.line(
            target,
            self.theme.border,
            (30, 49),
            (610, 49),
            2,
        )

    def _draw_timing(self, target):
        """Compact single-line ignition timing panel."""

        rect = self.timing.rect

        pygame.draw.rect(
            target,
            self.theme.panel,
            rect,
            border_radius=5,
        )

        pygame.draw.rect(
            target,
            self.theme.border,
            rect,
            width=1,
            border_radius=5,
        )

        self.fonts.draw(
            target,
            "IGNITION TIMING",
            (40, 428),
            16,
            self.theme.muted,
            align="midleft",
        )

        color = (
            self.theme.text
            if self.timing.severity() == "normal"
            else self.timing.indicator_color()
        )

        self.fonts.draw(
            target,
            self.timing.formatted_value(),
            (225, 428),
            28,
            color,
            align="midright",
            bold=True,
        )

        self.fonts.draw(
            target,
            self.timing.formatted_unit(),
            (235, 428),
            18,
            self.theme.muted,
            align="midleft",
        )

        status = self.timing.status_text()

        if status:
            self.fonts.draw(
                target,
                status,
                (600, 428),
                16,
                color,
                align="midright",
            )

    def toggle_diagnostics(self):

        if not self.diagnostics_enabled:
            return False

        self.show_diagnostics = not self.show_diagnostics

        return self.show_diagnostics

    def _diagnostic_color(self, row):

        if row.status == "unsupported":
            return self.theme.muted

        if row.status == "unavailable":
            return self.theme.danger

        if row.status == "stale":
            return self.theme.warning

        if row.severity == "danger":
            return self.theme.danger

        if row.severity == "warning":
            return self.theme.warning

        return self.theme.text

    def _draw_diagnostic_page(self, target, fps=None):

        summary, monitors = diagnostic_rows(
            self._diagnostic_telemetry,
            self.connection_state,
        )

        panels = (
            (30, 278, "ENGINE DIAGNOSTICS", summary),
            (322, 288, "EMISSIONS READINESS", monitors),
        )

        for x, width, heading, rows in panels:

            rect = (x, 60, width, 384)

            pygame.draw.rect(
                target,
                self.theme.panel,
                rect,
                border_radius=5,
            )

            pygame.draw.rect(
                target,
                self.theme.border,
                rect,
                width=1,
                border_radius=5,
            )

            self.fonts.draw(
                target,
                heading,
                (x + 10, 80),
                16,
                self.theme.primary,
                align="midleft",
                bold=True,
            )

            pygame.draw.line(
                target,
                self.theme.border,
                (x + 10, 96),
                (x + width - 10, 96),
                1,
            )

            spacing = min(
                30,
                324 // max(1, len(rows))
            )

            for index, row in enumerate(rows):

                y = 111 + index * spacing

                self.fonts.draw(
                    target,
                    row.label,
                    (x + 10, y),
                    14,
                    self.theme.text,
                    align="midleft",
                )

                self.fonts.draw(
                    target,
                    row.display_text,
                    (x + width - 10, y),
                    14,
                    self._diagnostic_color(row),
                    align="midright",
                    bold=True,
                )

        footer = "D: INSTRUMENTS | T: THEME"

        if fps is not None:
            footer += f" | FPS: {fps:.1f}"

        self.fonts.draw(
            target,
            "2004 JEEP WRANGLER",
            (30, 461),
            TYPOGRAPHY.footer,
            self.theme.muted,
            align="midleft",
        )

        self.fonts.draw(
            target,
            footer,
            (610, 461),
            TYPOGRAPHY.footer,
            self.theme.muted,
            align="midright",
        )

    def draw(self, target, fps=None):
        target.fill(self.theme.background)

        self._draw_header(target)

        if self.show_diagnostics:
            self._draw_diagnostic_page(target, fps)
            return

        for gauge in self.gauges.values():
            gauge.draw(target)

        for instrument in self.instruments.values():
            instrument.draw(target)

        self._draw_timing(target)

        self.fonts.draw(
            target,
            "2004 JEEP WRANGLER",
            (30, 461),
            TYPOGRAPHY.footer,
            self.theme.muted,
            align="midleft",
        )

        footer = self.theme.name.upper()

        if self.diagnostics_enabled:
            footer = "D: DIAGNOSTICS | " + footer

        if fps is not None:
            footer += f" | FPS: {fps:.1f}"

        self.fonts.draw(
            target,
            footer,
            (610, 461),
            TYPOGRAPHY.footer,
            self.theme.muted,
            align="midright",
        )

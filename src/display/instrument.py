"""Reusable digital instruments for JeepOS."""

import math
from dataclasses import dataclass

import pygame

from src.display.theme import (
    DEFAULT_THEME,
    TYPOGRAPHY,
    LAYOUT,
)
from src.obd.telemetry import SensorStatus


@dataclass(frozen=True)
class InstrumentConfig:
    """Configuration for a digital instrument."""

    label: str
    unit: str

    minimum: float = 0
    maximum: float = 100
    decimals: int = 0

    warning_low: float | None = None
    warning_high: float | None = None

    critical_low: float | None = None
    critical_high: float | None = None

    show_bar: bool = True
    signed_timing: bool = False

    def __post_init__(self):
        if not math.isfinite(self.minimum):
            raise ValueError("Invalid minimum")

        if not math.isfinite(self.maximum):
            raise ValueError("Invalid maximum")

        if self.maximum <= self.minimum:
            raise ValueError("Invalid instrument range")

        if self.decimals < 0:
            raise ValueError("Invalid decimal precision")

        for threshold in (
            self.warning_low,
            self.warning_high,
            self.critical_low,
            self.critical_high,
        ):
            if threshold is not None:
                if not self.minimum <= threshold <= self.maximum:
                    raise ValueError("Invalid threshold")

        low_thresholds = [
            value for value in (
                self.critical_low,
                self.warning_low,
            )
            if value is not None
        ]

        high_thresholds = [
            value for value in (
                self.warning_high,
                self.critical_high,
            )
            if value is not None
        ]

        if low_thresholds != sorted(low_thresholds):
            raise ValueError("Invalid low threshold order")

        if high_thresholds != sorted(high_thresholds):
            raise ValueError("Invalid high threshold order")

        if low_thresholds and high_thresholds:
            if max(low_thresholds) >= min(high_thresholds):
                raise ValueError("Overlapping thresholds")


class DigitalInstrument:
    """Theme-aware digital telemetry instrument."""

    def __init__(
        self,
        config,
        rect,
        fonts,
        theme=DEFAULT_THEME,
        compact=False,
    ):
        self.config = config
        self.rect = pygame.Rect(rect)
        self.compact = compact
        self.fonts = fonts
        self.theme = theme

        if self.rect.width < 100:
            raise ValueError("Instrument is too narrow")

        minimum_height = (
            40 if self.compact
            and not self.config.show_bar
            else 60
        )

        if self.rect.height < minimum_height:
            raise ValueError("Instrument is too short")

        self.value = None
        self.status = SensorStatus.UNAVAILABLE

    def set_theme(self, theme):
        self.theme = theme

    def set_value(
        self,
        value,
        status=SensorStatus.FRESH,
    ):
        self.status = SensorStatus(status)

        if self.status == SensorStatus.UNSUPPORTED:
            self.value = None
            return

        if value is None or not math.isfinite(value):
            self.value = None
            self.status = SensorStatus.UNAVAILABLE
            return

        if self.status == SensorStatus.UNAVAILABLE:
            self.value = None
            return

        self.value = float(value)

    def progress(self):
        """Return normalized progress between zero and one."""

        if self.value is None:
            return 0.0

        fraction = (
            (self.value - self.config.minimum)
            / (self.config.maximum - self.config.minimum)
        )

        return max(0.0, min(1.0, fraction))

    def severity(self):
        """Return the severity of the current reading."""

        if self.status != SensorStatus.FRESH:
            return self.status.value

        if self.value is None:
            return "unavailable"

        config = self.config
        value = self.value

        if (
            config.critical_low is not None
            and value <= config.critical_low
        ):
            return "critical"

        if (
            config.critical_high is not None
            and value >= config.critical_high
        ):
            return "critical"

        if (
            config.warning_low is not None
            and value <= config.warning_low
        ):
            return "warning"

        if (
            config.warning_high is not None
            and value >= config.warning_high
        ):
            return "warning"

        return "normal"

    def indicator_color(self):
        colors = {
            "normal": self.theme.primary,
            "warning": self.theme.warning,
            "critical": self.theme.danger,
            "stale": self.theme.warning,
            "unavailable": self.theme.unavailable,
            "unsupported": self.theme.unavailable,
        }

        return colors[self.severity()]

    def formatted_value(self):
        if self.value is None:
            return "--"

        value = self.value

        if self.config.signed_timing:
            value = abs(value)

        return f"{value:,.{self.config.decimals}f}"

    def formatted_unit(self):
        if not self.config.signed_timing:
            return self.config.unit

        if self.value is None:
            return self.config.unit

        if self.value > 0:
            return f"{self.config.unit} BTDC"

        if self.value < 0:
            return f"{self.config.unit} ATDC"

        return f"{self.config.unit} TDC"

    def status_text(self):
        severity = self.severity()

        if severity == "normal":
            return ""

        return severity.upper()

    def draw(self, target):
        """Draw the instrument onto a target surface."""

        rect = self.rect
        theme = self.theme
        padding = 8 if self.compact else 10

        pygame.draw.rect(
            target,
            theme.panel,
            rect,
            border_radius=LAYOUT.panel_radius,
        )

        pygame.draw.rect(
            target,
            theme.border,
            rect,
            width=1,
            border_radius=LAYOUT.panel_radius,
        )

        self.fonts.draw(
            target,
            self.config.label,
            (rect.x + padding,
             rect.y + (4 if self.compact else 7)),
            16 if self.compact
            else TYPOGRAPHY.instrument_label,
            theme.muted,
        )

        value = self.formatted_value()
        unit = self.formatted_unit()

        severity = self.severity()
        indicator = self.indicator_color()

        value_color = (
            theme.text
            if severity == "normal"
            else indicator
        )

        value_size = (
            28 if self.compact
            else TYPOGRAPHY.instrument_value
        )
        unit_size = (
            16 if self.compact
            else TYPOGRAPHY.instrument_label
        )

        available_width = rect.width - padding * 2

        # Reserve space for the widest possible unit.
        possible_units = [self.config.unit]

        if self.config.signed_timing:
            possible_units.extend([
                f"{self.config.unit} BTDC",
                f"{self.config.unit} ATDC",
                f"{self.config.unit} TDC",
            ])

        unit_width = max(
            self.fonts.measure(u, unit_size)[0]
            for u in possible_units
        )

        # Reserve space for the largest configured reading.
        possible_values = [
            self.config.minimum,
            self.config.maximum,
        ]

        if self.config.signed_timing:
            possible_values = [
                abs(v) for v in possible_values
            ]

        samples = [
            f"{v:,.{self.config.decimals}f}"
            for v in possible_values
        ]

        samples.extend(["--", "OVR"])

        value_space = available_width - unit_width - 8

        while value_size > 16:
            widest = max(
                self.fonts.measure(
                    sample,
                    value_size,
                    bold=True,
                )[0]
                for sample in samples
            )

            if widest <= value_space:
                break

            value_size -= 1

        # Fixed numerical field and unit positions.
        value_width = max(
            self.fonts.measure(
                sample,
                value_size,
                bold=True,
            )[0]
            for sample in samples
        )

        actual_width = self.fonts.measure(
            value,
            value_size,
            bold=True,
        )[0]

        if actual_width > value_width:
            value = "OVR"
            value_color = theme.warning

        value_right = rect.x + padding + value_width
        baseline = rect.y + (
            17 if self.compact else 23
        ) + self.fonts.get_font(
            value_size,
            bold=True,
        ).get_height()

        self.fonts.draw(
            target,
            value,
            (value_right, baseline),
            value_size,
            value_color,
            align="bottomright",
            bold=True,
        )

        self.fonts.draw(
            target,
            unit,
            (value_right + 8, baseline),
            unit_size,
            theme.muted,
            align="bottomleft",
        )

        status = self.status_text()

        if status:
            self.fonts.draw(
                target,
                status,
                (
                    rect.right - padding,
                    rect.bottom - 10,
                ),
                12 if self.compact else 14,
                indicator,
                align="bottomright",
                bold=True,
            )

        if self.config.show_bar:
            bar_width = rect.width - padding * 2

            bar_rect = pygame.Rect(
                rect.x + padding,
                rect.bottom - 8,
                bar_width,
                LAYOUT.progress_height,
            )

            pygame.draw.rect(
                target,
                theme.track,
                bar_rect,
                border_radius=2,
            )

            fill_width = round(
                bar_width * self.progress()
            )

            if fill_width > 0:
                fill_rect = bar_rect.copy()
                fill_rect.width = fill_width

                pygame.draw.rect(
                    target,
                    indicator,
                    fill_rect,
                    border_radius=2,
                )

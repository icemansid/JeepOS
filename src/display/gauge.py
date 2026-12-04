"""Reusable analog instruments for JeepOS."""

import math
from dataclasses import dataclass

import pygame

from src.display.theme import DEFAULT_THEME, TYPOGRAPHY
from src.obd.telemetry import SensorStatus


@dataclass(frozen=True)
class GaugeConfig:
    """Configuration for an analog instrument."""

    label: str
    unit: str

    minimum: float = 0
    maximum: float = 100

    major_intervals: int = 10
    minor_intervals: int = 5

    start_angle: float = 135
    sweep_angle: float = 270

    decimals: int = 0
    label_divisor: float = 1

    warning_at: float | None = None
    critical_at: float | None = None

    smoothing: float = 8.0

    def __post_init__(self):
        if not math.isfinite(self.minimum):
            raise ValueError("Invalid minimum")

        if not math.isfinite(self.maximum):
            raise ValueError("Invalid maximum")

        if self.maximum <= self.minimum:
            raise ValueError("Invalid gauge range")

        if self.major_intervals < 1:
            raise ValueError("Invalid major intervals")

        if self.minor_intervals < 1:
            raise ValueError("Invalid minor intervals")

        if not 0 < self.sweep_angle <= 360:
            raise ValueError("Invalid sweep angle")

        if self.label_divisor <= 0:
            raise ValueError("Invalid label divisor")

        if self.smoothing <= 0:
            raise ValueError("Invalid smoothing")

        if self.decimals < 0:
            raise ValueError("Invalid decimal precision")

        for threshold in (
            self.warning_at,
            self.critical_at,
        ):
            if threshold is not None:
                if not self.minimum <= threshold <= self.maximum:
                    raise ValueError("Invalid warning threshold")

        if (
            self.warning_at is not None
            and self.critical_at is not None
            and self.warning_at > self.critical_at
        ):
            raise ValueError("Invalid threshold order")


class AnalogGauge:
    """Theme-aware analog gauge with animated needle."""

    def __init__(
        self,
        config,
        center,
        radius,
        fonts,
        theme=DEFAULT_THEME,
        compact=False,
    ):
        if radius < 60:
            raise ValueError("Gauge radius is too small")

        self.config = config
        self.center = center
        self.radius = radius
        self.compact = compact
        self._scale_cache = None
        self._scale_cache_key = None
        self.fonts = fonts
        self.theme = theme

        self.value = None
        self.display_value = config.minimum
        self.target_value = config.minimum

        self.status = SensorStatus.UNAVAILABLE

    def set_theme(self, theme):
        self.theme = theme

    def clamp(self, value):
        return max(
            self.config.minimum,
            min(self.config.maximum, value),
        )

    def value_to_angle(self, value):
        fraction = (
            (self.clamp(value) - self.config.minimum)
            / (self.config.maximum - self.config.minimum)
        )

        return (
            self.config.start_angle
            + fraction * self.config.sweep_angle
        )

    def point(self, angle, radius):
        radians = math.radians(angle)

        return (
            round(
                self.center[0]
                + math.cos(radians) * radius
            ),
            round(
                self.center[1]
                + math.sin(radians) * radius
            ),
        )

    def set_value(
        self,
        value,
        status=SensorStatus.FRESH,
    ):
        self.status = SensorStatus(status)

        if self.status == SensorStatus.UNSUPPORTED:
            self.value = None
            self.target_value = self.config.minimum
            return

        if value is None or not math.isfinite(value):
            self.value = None
            self.target_value = self.config.minimum
            self.status = SensorStatus.UNAVAILABLE
            return

        if self.status == SensorStatus.UNAVAILABLE:
            self.value = None
            self.target_value = self.config.minimum
            return

        self.value = float(value)
        self.target_value = self.clamp(self.value)

    def update(self, dt):
        """Advance needle animation by elapsed seconds."""

        if not math.isfinite(dt) or dt < 0:
            raise ValueError("Invalid frame duration")

        factor = 1 - math.exp(
            -self.config.smoothing * dt
        )

        self.display_value += (
            self.target_value - self.display_value
        ) * factor

        if abs(
            self.target_value - self.display_value
        ) < 0.01:
            self.display_value = self.target_value

    def indicator_color(self):
        if self.status in (
            SensorStatus.UNAVAILABLE,
            SensorStatus.UNSUPPORTED,
        ):
            return self.theme.unavailable

        if self.status == SensorStatus.STALE:
            return self.theme.warning

        if self.value is not None:
            if (
                self.config.critical_at is not None
                and self.value >= self.config.critical_at
            ):
                return self.theme.danger

            if (
                self.config.warning_at is not None
                and self.value >= self.config.warning_at
            ):
                return self.theme.warning

        return self.theme.gauge_needle

    def formatted_value(self):
        if self.value is None:
            return "--"

        return f"{self.value:,.{self.config.decimals}f}"

    def _draw_arc(
        self,
        target,
        start,
        end,
        radius,
        color,
        width,
    ):
        if end <= start:
            return

        segments = max(
            2,
            math.ceil((end - start) / 3),
        )

        points = [
            self.point(
                start + (end - start) * i / segments,
                radius,
            )
            for i in range(segments + 1)
        ]

        pygame.draw.lines(
            target,
            color,
            False,
            points,
            width,
        )

    def _draw_static_scale(self, target):
        config = self.config
        radius = self.radius

        self._draw_arc(
            target,
            config.start_angle,
            config.start_angle + config.sweep_angle,
            radius,
            self.theme.track,
            7,
        )

        total_ticks = (
            config.major_intervals
            * config.minor_intervals
        )

        for index in range(total_ticks + 1):
            fraction = index / total_ticks

            value = (
                config.minimum
                + fraction
                * (config.maximum - config.minimum)
            )

            angle = self.value_to_angle(value)

            major = (
                index % config.minor_intervals == 0
            )

            outer = radius - 12
            inner = radius - (25 if major else 18)

            color = self.theme.gauge_ticks

            if (
                config.critical_at is not None
                and value >= config.critical_at
            ):
                color = self.theme.danger

            elif (
                config.warning_at is not None
                and value >= config.warning_at
            ):
                color = self.theme.warning

            pygame.draw.line(
                target,
                color,
                self.point(angle, inner),
                self.point(angle, outer),
                3 if major else 1,
            )

            if major:
                label = (
                    f"{value / config.label_divisor:g}"
                )

                self.fonts.draw(
                    target,
                    label,
                    self.point(angle, radius - 38),
                    TYPOGRAPHY.tick_label,
                    self.theme.gauge_labels,
                    align="center",
                )

    def _draw_scale(self, target):
        """Reuse static gauge artwork between frames."""

        cache_key = (
            self.theme,
            self.config,
            self.center,
            self.radius,
            target.get_size(),
        )

        if (
            self._scale_cache is None
            or self._scale_cache_key != cache_key
        ):
            # Render the static artwork once.
            static_surface = pygame.Surface(
                target.get_size(),
                pygame.SRCALPHA,
            )

            self._draw_static_scale(static_surface)

            # Retain only the region containing the gauge.
            padding = 6
            extent = self.radius + padding

            bounds = pygame.Rect(
                self.center[0] - extent,
                self.center[1] - extent,
                extent * 2,
                extent * 2,
            )

            bounds = bounds.clip(
                static_surface.get_rect()
            )

            self._scale_cache = (
                static_surface.subsurface(bounds).copy()
            )

            self._scale_cache_position = bounds.topleft
            self._scale_cache_key = cache_key

        target.blit(
            self._scale_cache,
            self._scale_cache_position,
        )

        config = self.config
        radius = self.radius

        if self.value is not None:
            self._draw_arc(
                target,
                config.start_angle,
                self.value_to_angle(self.display_value),
                radius,
                self.indicator_color(),
                7,
            )

    def _draw_needle(self, target):
        if self.value is None:
            return

        angle = self.value_to_angle(
            self.display_value
        )

        color = self.indicator_color()

        pygame.draw.line(
            target,
            color,
            self.center,
            self.point(angle, self.radius - 5),
            5,
        )

        pygame.draw.circle(
            target,
            color,
            self.center,
            7,
        )

    def _draw_readout(self, target):
        x, y = self.center

        if self.compact:
            self._draw_compact_readout(target)
            return

        color = (
            self.theme.text
            if self.status == SensorStatus.FRESH
            else self.indicator_color()
        )

        self.fonts.draw(
            target,
            self.formatted_value(),
            (x, y + round(self.radius * 0.82)),
            min(
                TYPOGRAPHY.gauge_value,
                round(self.radius * 0.40),
            ),
            color,
            align="center",
            bold=True,
        )

        self.fonts.draw(
            target,
            self.config.unit,
            (x, y + round(self.radius * 1.08)),
            TYPOGRAPHY.gauge_unit,
            self.theme.muted,
            align="center",
        )

        label = self.config.label

        if self.status != SensorStatus.FRESH:
            label = self.status.value.upper()

        self.fonts.draw(
            target,
            label,
            (x, y + self.radius + 35),
            TYPOGRAPHY.instrument_label,
            self.theme.muted,
            align="center",
        )

    def _draw_compact_readout(self, target):
        x, y = self.center

        color = (
            self.theme.text
            if self.status == SensorStatus.FRESH
            else self.indicator_color()
        )

        self.fonts.draw(
            target,
            self.formatted_value(),
            (x, y + round(self.radius * 0.94)),
            min(44, round(self.radius * 0.46)),
            color,
            align="center",
            bold=True,
        )

        label = self.config.unit

        if self.status != SensorStatus.FRESH:
            label += " | " + self.status.value.upper()

        self.fonts.draw(
            target,
            label,
            (x, y + self.radius + 16),
            18,
            self.theme.muted
            if self.status == SensorStatus.FRESH
            else self.indicator_color(),
            align="center",
        )

    def draw(self, target):
        """Render the complete instrument."""

        self._draw_scale(target)
        self._draw_needle(target)
        self._draw_readout(target)

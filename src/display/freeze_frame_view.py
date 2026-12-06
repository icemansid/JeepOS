"""Graphical presentation of historical ECU measurements."""

import pygame

from obd.decoders import DTC

from src.display.theme import DEFAULT_THEME


LABELS = {
    "engine_rpm": "ENGINE SPEED",
    "vehicle_speed_mph": "VEHICLE SPEED",
    "coolant_temp_f": "COOLANT TEMP",
    "intake_temp_f": "INTAKE TEMP",
    "engine_load_pct": "ENGINE LOAD",
    "throttle_position_pct": "THROTTLE (RAW)",
    "manifold_pressure_kpa": "MANIFOLD PRESSURE",
    "ignition_timing_deg": "IGNITION TIMING",
    "short_fuel_trim_1_pct": "SHORT TRIM B1",
    "long_fuel_trim_1_pct": "LONG TRIM B1",
    "short_fuel_trim_2_pct": "SHORT TRIM B2",
    "long_fuel_trim_2_pct": "LONG TRIM B2",
}


STATUS_LABELS = {
    "not_scanned": "PRESS R TO READ FREEZE FRAME",
    "scanning": "READING STORED FREEZE FRAME",
    "empty": "NO STORED FREEZE FRAME",
    "unavailable": "FREEZE FRAME UNAVAILABLE",
    "unsupported": "FREEZE FRAME UNSUPPORTED",
    "error": "FREEZE FRAME READ ERROR",
}


class FreezeFramePage:

    WIDTH = 640
    HEIGHT = 480

    def __init__(self):

        if not pygame.font.get_init():

            pygame.font.init()

        self.fonts = {}

    def text(
        self,
        target,
        value,
        x,
        y,
        size,
        color,
        *,
        align="left",
        width=None,
    ):

        if size not in self.fonts:

            self.fonts[size] = pygame.font.Font(
                None,
                size,
            )

        font = self.fonts[size]

        value = str(value)

        if width is not None:

            original = value

            while (
                value
                and font.size(value)[0] > width
            ):

                value = value[:-1]

            if value != original:

                while (
                    value
                    and font.size(value + "...")[0] > width
                ):

                    value = value[:-1]

                value += "..."

        surface = font.render(
            value,
            True,
            color,
        )

        rect = surface.get_rect()

        if align == "center":

            rect.midtop = (x, y)

        elif align == "right":

            rect.topright = (x, y)

        else:

            rect.topleft = (x, y)

        target.blit(surface, rect)

    @staticmethod
    def measurement_value(reading):

        if reading.status != "available":

            return {
                "unsupported": "N/A",
                "unavailable": "--",
                "error": "ERROR",
            }.get(reading.status, "--")

        if reading.value is None:

            return "--"

        unit = {
            "F": "°F",
            "deg": "°",
            "rpm": "RPM",
            "mph": "MPH",
        }.get(reading.unit, reading.unit)

        if "fuel_trim" in reading.name:

            return f"{reading.value:+.1f} {unit}"

        if reading.name == "engine_rpm":

            return f"{reading.value:.0f} {unit}"

        return f"{reading.value:.1f} {unit}"

    def draw(self, target, report, theme=DEFAULT_THEME):

        canvas = pygame.Surface(
            (self.WIDTH, self.HEIGHT)
        )

        canvas.fill(theme.background)

        self.text(
            canvas,
            "JEEPOS FREEZE FRAME",
            20, 15, 27,
            theme.primary,
        )

        self.text(
            canvas,
            report.source.upper(),
            620, 17, 19,
            theme.warning,
            align="right",
        )

        pygame.draw.line(
            canvas,
            theme.border,
            (20, 43),
            (620, 43),
            2,
        )

        if report.status == "stored":

            self.text(
                canvas,
                report.trigger_code or "UNKNOWN",
                20, 54, 34,
                theme.warning,
            )

            description = DTC.get(
                report.trigger_code,
                "Description unavailable",
            )

            self.text(
                canvas,
                description,
                140, 57, 21,
                theme.text,
                width=480,
            )

            self.text(
                canvas,
                "Stored frame 00",
                140, 79, 17,
                theme.muted,
            )

            retrieved = (
                report.timestamp[:19]
                .replace("T", " ")
            )

            self.text(
                canvas,
                "READ UTC " + retrieved,
                620, 79, 17,
                theme.muted,
                align="right",
                width=350,
            )

            readings = {
                reading.name: reading
                for reading in report.readings
            }

            for index, (name, label) in enumerate(
                LABELS.items()
            ):

                x = 20 + (index % 2) * 305
                y = 105 + (index // 2) * 49

                rect = pygame.Rect(
                    x, y, 295, 45
                )

                pygame.draw.rect(
                    canvas,
                    theme.panel,
                    rect,
                    border_radius=4,
                )

                pygame.draw.rect(
                    canvas,
                    theme.border,
                    rect,
                    width=1,
                    border_radius=4,
                )

                reading = readings.get(name)

                self.text(
                    canvas,
                    label,
                    x + 8, y + 5, 16,
                    theme.muted,
                )

                if reading is None:

                    value = "--"
                    color = theme.muted

                else:

                    value = self.measurement_value(
                        reading
                    )

                    color = (
                        theme.text
                        if reading.status == "available"
                        else theme.muted
                    )

                    if reading.status == "error":

                        color = theme.danger

                self.text(
                    canvas,
                    value,
                    x + 8, y + 20, 25,
                    color,
                )

            if report.detail:

                self.text(
                    canvas,
                    report.detail,
                    320, 402, 16,
                    theme.warning,
                    align="center",
                    width=600,
                )

        else:

            label = STATUS_LABELS.get(
                report.status,
                "FREEZE FRAME UNAVAILABLE",
            )

            color = (
                theme.danger
                if report.status == "error"
                else theme.warning
            )

            if report.status == "empty":

                color = theme.success

            self.text(
                canvas,
                label,
                320, 190, 28,
                color,
                align="center",
                width=600,
            )

            self.text(
                canvas,
                report.detail,
                320, 230, 20,
                theme.muted,
                align="center",
                width=600,
            )

        self.text(
            canvas,
            "HISTORICAL DATA - NOT LIVE TELEMETRY",
            320, 422, 19,
            theme.warning,
            align="center",
        )

        pygame.draw.line(
            canvas,
            theme.border,
            (20, 445),
            (620, 445),
            1,
        )

        self.text(
            canvas,
            "H: Return   R: Read frame   T: Theme",
            320, 454, 18,
            theme.muted,
            align="center",
        )

        if target.get_size() != canvas.get_size():

            canvas = pygame.transform.scale(
                canvas,
                target.get_size(),
            )

        target.blit(canvas, (0, 0))

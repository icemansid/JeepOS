"""Graphical presentation of read-only trouble-code reports."""

from math import ceil

import pygame

from src.display.theme import DEFAULT_THEME


class TroubleCodePage:
    """Render diagnostic trouble codes on a 640x480 canvas."""

    WIDTH = 640
    HEIGHT = 480
    CODES_PER_PAGE = 2

    def __init__(self, report, theme=DEFAULT_THEME):

        self.report = report
        self.theme = theme
        self.page = 0

        if not pygame.font.get_init():
            pygame.font.init()

        self.fonts = {}

    def set_theme(self, theme):
        self.theme = theme

    def set_report(self, report):
        self.report = report
        self.page = 0

    @property
    def page_count(self):

        count = max(
            len(self.report.stored.codes or ()),
            len(self.report.pending.codes or ()),
        )

        return max(
            1,
            ceil(count / self.CODES_PER_PAGE),
        )

    def set_page(self, page):

        self.page = max(
            0,
            min(int(page), self.page_count - 1),
        )

    def next_page(self):
        self.set_page(self.page + 1)

    def previous_page(self):
        self.set_page(self.page - 1)

    def group_rows(self, group):

        if group.status != "ok":
            return [
                (
                    group.status.upper(),
                    group.detail,
                )
            ]

        if group.codes is None:
            return [
                (
                    "UNAVAILABLE",
                    "No valid diagnostic response",
                )
            ]

        if not group.codes:
            return [
                ("No codes returned", "")
            ]

        offset = self.page * self.CODES_PER_PAGE

        codes = group.codes[
            offset:offset + self.CODES_PER_PAGE
        ]

        if not codes:
            return [("End of list", "")]

        return [
            (
                code.code,
                code.description
                or "Description unavailable",
            )
            for code in codes
        ]

    def font(self, size, bold=False):

        key = (size, bold)

        if key not in self.fonts:

            font = pygame.font.Font(None, size)
            font.set_bold(bold)

            self.fonts[key] = font

        return self.fonts[key]

    def fit(self, text, size, width, bold=False):

        font = self.font(size, bold)

        if font.size(text)[0] <= width:
            return text

        while text and font.size(text + "...")[0] > width:
            text = text[:-1]

        return text.rstrip() + "..."

    def text(
        self,
        target,
        text,
        x,
        y,
        size,
        color,
        bold=False,
        align="topleft",
    ):

        surface = self.font(
            size,
            bold,
        ).render(text, True, color)

        rect = surface.get_rect()

        setattr(rect, align, (x, y))

        target.blit(surface, rect)

    def group_color(self, group):

        if group.status == "error":
            return self.theme.danger

        if group.status != "ok":
            return self.theme.muted

        if group.codes is None:
            return self.theme.muted

        if group.codes:
            return self.theme.warning

        return self.theme.success

    def group_summary(self, group):

        if group.status != "ok":
            return group.status.upper()

        if group.codes is None:
            return "UNAVAILABLE"

        count = len(group.codes)

        return (
            f"{count} CODE"
            if count == 1
            else f"{count} CODES"
        )

    def draw_group(self, target, label, group, y):

        rect = pygame.Rect(24, y, 592, 148)

        pygame.draw.rect(
            target,
            self.theme.panel,
            rect,
            border_radius=6,
        )

        pygame.draw.rect(
            target,
            self.theme.border,
            rect,
            width=1,
            border_radius=6,
        )

        color = self.group_color(group)

        self.text(
            target,
            label,
            38,
            y + 12,
            25,
            self.theme.text,
            bold=True,
        )

        self.text(
            target,
            self.group_summary(group),
            602,
            y + 23,
            22,
            color,
            bold=True,
            align="midright",
        )

        pygame.draw.line(
            target,
            self.theme.border,
            (38, y + 39),
            (602, y + 39),
        )

        for index, (code, description) in enumerate(
            self.group_rows(group)
        ):

            row_y = y + 48 + index * 44

            if group.status == "ok" and group.codes:

                self.text(
                    target,
                    code,
                    38,
                    row_y,
                    29,
                    color,
                    bold=True,
                )

                self.text(
                    target,
                    self.fit(description, 23, 448),
                    150,
                    row_y + 4,
                    23,
                    self.theme.text,
                )

            else:

                self.text(
                    target,
                    code,
                    38,
                    row_y,
                    25,
                    color,
                    bold=True,
                )

                if description:

                    self.text(
                        target,
                        self.fit(description, 21, 552),
                        38,
                        row_y + 30,
                        21,
                        self.theme.muted,
                    )

    def draw(self, target):

        if target.get_size() != (self.WIDTH, self.HEIGHT):
            raise ValueError(
                "Trouble-code page requires a 640x480 canvas"
            )

        target.fill(self.theme.background)

        self.text(
            target,
            "JeepOS",
            24,
            14,
            38,
            self.theme.primary,
            bold=True,
        )

        self.text(
            target,
            self.report.source.upper(),
            616,
            30,
            22,
            self.theme.muted,
            bold=True,
            align="midright",
        )

        pygame.draw.line(
            target,
            self.theme.border,
            (24, 52),
            (616, 52),
        )

        self.text(
            target,
            "DIAGNOSTIC TROUBLE CODES",
            320,
            73,
            27,
            self.theme.text,
            bold=True,
            align="center",
        )

        self.draw_group(
            target,
            "STORED CODES",
            self.report.stored,
            94,
        )

        self.draw_group(
            target,
            "PENDING CODES",
            self.report.pending,
            252,
        )

        stamp = (
            self.report.timestamp[:19]
            .replace("T", " ")
        )

        activity = (
            "R: Scan | C: Return | Arrows: Page"
            if self.report.stored.status in (
                "not scanned",
                "scanning",
            )
            else f"Report: {stamp} UTC"
        )

        self.text(
            target,
            activity,
            24,
            414,
            20,
            self.theme.muted,
        )

        self.text(
            target,
            "READ-ONLY REPORT",
            24,
            446,
            22,
            self.theme.muted,
        )

        self.text(
            target,
            f"PAGE {self.page + 1} / {self.page_count}",
            616,
            456,
            22,
            self.theme.muted,
            align="midright",
        )

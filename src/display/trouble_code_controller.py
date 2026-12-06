"""Non-blocking dashboard diagnostic scan controller."""

from dataclasses import replace

from src.display.trouble_code_view import TroubleCodePage

from src.obd.trouble_codes import (
    simulated_report,
    status_report,
)


class TroubleCodeController:

    def __init__(self, vehicle, source, scenario="clear"):

        self.vehicle = vehicle
        self.source = source.lower()
        self.scenario = scenario

        self.active = False
        self.future = None
        self.page = None

        self.report = status_report(
            "not scanned",
            "Press R to request a diagnostic scan",
            source=self.source,
        )

    @property
    def scanning(self):

        return (
            self.future is not None
            and not self.future.done()
        )

    def toggle(self):
        self.active = not self.active

    def set_report(self, report):

        self.report = report

        if self.page is not None:
            self.page.set_report(report)

    def request_scan(self):

        if not self.active or self.future is not None:
            return False

        if self.source in ("simulator", "mock"):

            report = simulated_report(
                self.scenario
            )

            self.set_report(
                replace(
                    report,
                    source=self.source,
                )
            )

            return True

        if self.source != "obd":

            self.set_report(
                status_report(
                    "unsupported",
                    "Diagnostic source unavailable",
                    source=self.source,
                )
            )

            return False

        try:
            self.future = (
                self.vehicle.request_trouble_codes()
            )

        except Exception as error:

            self.set_report(
                status_report(
                    "error",
                    str(error),
                    source=self.source,
                )
            )

            return False

        self.set_report(
            status_report(
                "scanning",
                "Waiting for ECU diagnostic response",
                source=self.source,
            )
        )

        return True

    def update(self):

        if (
            self.future is None
            or not self.future.done()
        ):
            return

        try:
            report = self.future.result()

        except Exception as error:

            report = status_report(
                "error",
                str(error),
                source=self.source,
            )

        self.future = None

        self.set_report(report)

    def next_page(self):

        if self.page is not None:
            self.page.next_page()

    def previous_page(self):

        if self.page is not None:
            self.page.previous_page()

    def draw(self, target, theme):

        if self.page is None:

            self.page = TroubleCodePage(
                self.report,
                theme=theme,
            )

        else:
            self.page.set_theme(theme)

        self.page.draw(target)

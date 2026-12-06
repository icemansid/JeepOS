"""On-demand graphical freeze-frame controller."""

from src.display.freeze_frame_view import FreezeFramePage

from src.obd.freeze_frame import (
    FRAME_NUMBER,
    FreezeFrameReport,
    simulated_report,
    timestamp,
)


class FreezeFrameController:

    def __init__(
        self,
        vehicle,
        source,
        scenario="empty",
    ):

        self.vehicle = vehicle
        self.source = source.lower()
        self.scenario = scenario

        self.active = False
        self.future = None

        self.page = FreezeFramePage()

        self.report = self.status_report(
            "not_scanned",
            "No diagnostic request has been sent",
        )

    def status_report(self, status, detail):

        return FreezeFrameReport(
            timestamp(),
            self.source,
            status,
            FRAME_NUMBER,
            detail=detail,
        )

    def toggle(self):

        self.active = not self.active

    def request_scan(self):

        if not self.active:

            return False

        if self.future is not None:

            return False

        if self.source in ("simulator", "mock"):

            self.report = simulated_report(
                self.scenario
            )

            if self.source == "mock":

                from dataclasses import replace

                self.report = replace(
                    self.report,
                    source="mock",
                )

            return True

        if self.source != "obd":

            self.report = self.status_report(
                "unsupported",
                "Unsupported telemetry source",
            )

            return False

        try:

            self.future = (
                self.vehicle.request_freeze_frame()
            )

            self.report = self.status_report(
                "scanning",
                "Normal telemetry polling pauses during retrieval",
            )

        except Exception:

            self.report = self.status_report(
                "error",
                "Unable to request freeze frame",
            )

            return False

        return True

    def update(self):

        if self.future is None:

            return

        if not self.future.done():

            return

        try:

            self.report = self.future.result()

        except Exception:

            self.report = self.status_report(
                "error",
                "Freeze-frame request failed",
            )

        finally:

            self.future = None

    def draw(self, target, theme):

        self.update()

        self.page.draw(
            target,
            self.report,
            theme,
        )

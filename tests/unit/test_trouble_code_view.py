"""Offline graphical trouble-code presentation tests."""

import unittest

from dataclasses import replace

import pygame

from src.display.theme import DAY, NIGHT
from src.display.trouble_code_view import TroubleCodePage

from src.obd.trouble_codes import (
    TroubleCode,
    TroubleCodeGroup,
    simulated_report,
)


class TestTroubleCodePage(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        pygame.font.init()

    def setUp(self):

        self.report = simulated_report("mixed")

        self.page = TroubleCodePage(
            self.report,
            theme=DAY,
        )

        self.canvas = pygame.Surface((640, 480))

    def many_codes(self):

        codes = tuple(
            TroubleCode(
                f"P03{i:02d}",
                f"Simulated fault {i}",
            )
            for i in range(5)
        )

        return replace(
            self.report,
            stored=TroubleCodeGroup("ok", codes),
        )

    def test_stored_code(self):

        rows = self.page.group_rows(
            self.report.stored
        )

        self.assertEqual(rows[0][0], "P0171")

    def test_pending_code(self):

        rows = self.page.group_rows(
            self.report.pending
        )

        self.assertEqual(rows[0][0], "P0301")

    def test_empty(self):

        report = simulated_report("clear")

        self.assertEqual(
            self.page.group_rows(report.stored),
            [("No codes returned", "")],
        )

    def test_unavailable_not_empty(self):

        report = simulated_report("unavailable")

        rows = self.page.group_rows(report.stored)

        self.assertEqual(rows[0][0], "UNAVAILABLE")

    def test_error_not_empty(self):

        group = TroubleCodeGroup(
            "error",
            detail="Invalid response",
        )

        rows = self.page.group_rows(group)

        self.assertEqual(rows[0][0], "ERROR")

    def test_unknown_description(self):

        group = TroubleCodeGroup(
            "ok",
            (TroubleCode("P1999", ""),),
        )

        rows = self.page.group_rows(group)

        self.assertEqual(
            rows[0][1],
            "Description unavailable",
        )

    def test_pagination(self):

        self.page.set_report(self.many_codes())

        self.assertEqual(self.page.page_count, 3)

        self.page.next_page()

        rows = self.page.group_rows(
            self.page.report.stored
        )

        self.assertEqual(rows[0][0], "P0302")

        self.page.next_page()

        rows = self.page.group_rows(
            self.page.report.stored
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "P0304")

    def test_page_limits(self):

        self.page.set_report(self.many_codes())

        self.page.set_page(100)
        self.assertEqual(self.page.page, 2)

        self.page.set_page(-100)
        self.assertEqual(self.page.page, 0)

    def test_report_resets_page(self):

        self.page.set_report(self.many_codes())
        self.page.next_page()

        self.page.set_report(self.report)

        self.assertEqual(self.page.page, 0)

    def test_end_of_shorter_list(self):

        self.page.set_report(self.many_codes())
        self.page.next_page()

        rows = self.page.group_rows(
            self.page.report.pending
        )

        self.assertEqual(
            rows,
            [("End of list", "")],
        )

    def test_long_description_fits(self):

        text = self.page.fit(
            "Long diagnostic description " * 30,
            23,
            448,
        )

        self.assertLessEqual(
            self.page.font(23).size(text)[0],
            448,
        )

        self.assertTrue(text.endswith("..."))

    def test_day_rendering(self):

        self.page.draw(self.canvas)

        self.assertEqual(
            tuple(self.canvas.get_at((0, 0)))[:3],
            tuple(DAY.background)[:3],
        )

    def test_night_rendering(self):

        self.page.set_theme(NIGHT)
        self.page.draw(self.canvas)

        self.assertEqual(
            tuple(self.canvas.get_at((0, 0)))[:3],
            tuple(NIGHT.background)[:3],
        )

    def test_all_scenarios_render(self):

        for scenario in (
            "clear",
            "stored",
            "pending",
            "mixed",
            "unavailable",
        ):

            with self.subTest(scenario=scenario):

                self.page.set_report(
                    simulated_report(scenario)
                )

                self.page.draw(self.canvas)

    def test_wrong_canvas_size(self):

        with self.assertRaises(ValueError):

            self.page.draw(
                pygame.Surface((320, 240))
            )


if __name__ == "__main__":
    unittest.main()

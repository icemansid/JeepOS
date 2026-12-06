"""Standalone JeepOS read-only trouble-code viewer."""

import argparse
from pathlib import Path

from src.obd.trouble_codes import (
    SCENARIOS,
    format_report,
    simulated_report,
)


def save_preview(report, theme, output):

    import pygame

    from src.display.theme import get_theme
    from src.display.trouble_code_view import TroubleCodePage

    try:

        canvas = pygame.Surface((640, 480))

        page = TroubleCodePage(
            report,
            theme=get_theme(theme),
        )

        page.draw(canvas)

        destination = Path(output).expanduser()

        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        pygame.image.save(
            canvas,
            str(destination),
        )

        destination.chmod(0o600)

        print(f"Saved preview: {destination}")

    finally:
        pygame.font.quit()


def run_graphics(report, theme, driver):

    import pygame

    from src.display.graphics import GraphicsDisplay
    from src.display.theme import DAY, NIGHT, get_theme
    from src.display.trouble_code_view import TroubleCodePage

    with GraphicsDisplay(
        width=640,
        height=480,
        fps=15,
        driver=driver,
    ) as display:

        page = TroubleCodePage(
            report,
            theme=get_theme(theme),
        )

        running = True

        while running:

            for event in pygame.event.get():

                if event.type == pygame.QUIT:
                    running = False

                elif event.type == pygame.KEYDOWN:

                    if event.key == pygame.K_ESCAPE:
                        running = False

                    elif event.key == pygame.K_RIGHT:
                        page.next_page()

                    elif event.key == pygame.K_LEFT:
                        page.previous_page()

                    elif event.key == pygame.K_t:
                        page.set_theme(
                            DAY
                            if page.theme == NIGHT
                            else NIGHT
                        )

            if not running:
                break

            page.draw(display.canvas)
            display.present()
            display.tick()


def main():

    parser = argparse.ArgumentParser(
        description="JeepOS read-only trouble-code viewer"
    )

    parser.add_argument(
        "--source",
        choices=("simulator",),
        default="simulator",
    )

    parser.add_argument(
        "--scenario",
        choices=SCENARIOS,
        default="clear",
    )

    parser.add_argument(
        "--display",
        choices=("terminal", "graphics"),
        default="terminal",
    )

    parser.add_argument(
        "--theme",
        choices=("day", "night"),
        default="day",
    )

    parser.add_argument(
        "--driver",
        default="kmsdrm",
    )

    parser.add_argument(
        "--output",
        help="Save graphical preview as a PNG",
    )

    args = parser.parse_args()

    if args.output and args.display != "graphics":
        parser.error(
            "--output requires --display graphics"
        )

    report = simulated_report(args.scenario)

    if args.display == "terminal":
        print(format_report(report))

    elif args.output:
        save_preview(
            report,
            args.theme,
            args.output,
        )

    else:
        run_graphics(
            report,
            args.theme,
            args.driver,
        )


if __name__ == "__main__":
    main()

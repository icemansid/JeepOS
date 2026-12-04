"""JeepOS graphical dashboard themes."""

from dataclasses import dataclass


Color = tuple[int, int, int]


@dataclass(frozen=True)
class Theme:
    """Immutable dashboard color configuration."""

    name: str

    background: Color
    panel: Color
    primary: Color
    text: Color
    muted: Color
    border: Color
    track: Color

    success: Color
    warning: Color
    danger: Color
    unavailable: Color

    gauge_needle: Color
    gauge_ticks: Color
    gauge_labels: Color


@dataclass(frozen=True)
class Typography:
    """Font sizes for the 640x480 rendering canvas."""

    title: int = 32
    gauge_value: int = 64
    gauge_unit: int = 22
    instrument_value: int = 34
    instrument_label: int = 18
    status: int = 18
    footer: int = 16
    tick_label: int = 16


@dataclass(frozen=True)
class Layout:
    """Shared dashboard layout measurements."""

    width: int = 640
    height: int = 480

    margin: int = 30
    spacing: int = 8
    panel_radius: int = 5

    border_width: int = 2
    gauge_width: int = 8
    needle_width: int = 5
    progress_height: int = 5


NIGHT = Theme(
    name="night",

    background=(8, 12, 10),
    panel=(17, 26, 21),
    primary=(70, 220, 110),
    text=(230, 235, 230),
    muted=(130, 150, 138),
    border=(48, 64, 57),
    track=(48, 64, 57),

    success=(70, 220, 110),
    warning=(255, 181, 71),
    danger=(255, 82, 82),
    unavailable=(100, 110, 105),

    gauge_needle=(70, 220, 110),
    gauge_ticks=(130, 150, 138),
    gauge_labels=(230, 235, 230),
)


DAY = Theme(
    name="day",

    background=(16, 24, 32),
    panel=(29, 41, 53),
    primary=(240, 245, 250),
    text=(255, 255, 255),
    muted=(158, 175, 191),
    border=(64, 82, 99),
    track=(64, 82, 99),

    success=(70, 220, 110),
    warning=(255, 181, 71),
    danger=(255, 82, 82),
    unavailable=(110, 125, 140),

    gauge_needle=(240, 245, 250),
    gauge_ticks=(158, 175, 191),
    gauge_labels=(255, 255, 255),
)


THEMES = {
    "day": DAY,
    "night": NIGHT,
}

DEFAULT_THEME = NIGHT

TYPOGRAPHY = Typography()
LAYOUT = Layout()


def get_theme(name: str = "night") -> Theme:
    """Return a named dashboard theme."""

    normalized = name.strip().lower()

    if normalized not in THEMES:
        raise ValueError(f"Unknown theme: {name}")

    return THEMES[normalized]

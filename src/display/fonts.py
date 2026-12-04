"""JeepOS font management and text rendering cache."""

from collections import OrderedDict

import pygame


class FontManager:
    """Manages reusable fonts and cached text surfaces."""

    def __init__(self, font_path=None, max_cache_size=256):
        if max_cache_size < 1:
            raise ValueError("Cache size must be positive")

        if not pygame.font.get_init():
            pygame.font.init()

        self.font_path = font_path
        self.max_cache_size = max_cache_size

        self._fonts = {}
        self._text_cache = OrderedDict()

        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def get_font(self, size, bold=False, italic=False):
        """Return a cached font instance."""

        if size <= 0:
            raise ValueError("Font size must be positive")

        key = (size, bold, italic)

        if key not in self._fonts:
            font = pygame.font.Font(
                self.font_path,
                size,
            )

            font.set_bold(bold)
            font.set_italic(italic)

            self._fonts[key] = font

        return self._fonts[key]

    def render(
        self,
        text,
        size,
        color,
        bold=False,
        italic=False,
        antialias=True,
        cache=True,
    ):
        """Render text, optionally using the text cache."""

        text = str(text)
        color = tuple(color)

        key = (
            text,
            size,
            color,
            bold,
            italic,
            antialias,
        )

        if cache and key in self._text_cache:
            self._hits += 1
            self._text_cache.move_to_end(key)

            return self._text_cache[key]

        font = self.get_font(
            size,
            bold=bold,
            italic=italic,
        )

        surface = font.render(
            text,
            antialias,
            color,
        )

        if cache:
            self._misses += 1
            self._text_cache[key] = surface

            while len(self._text_cache) > self.max_cache_size:
                self._text_cache.popitem(last=False)
                self._evictions += 1

        return surface

    def draw(
        self,
        target,
        text,
        position,
        size,
        color,
        align="topleft",
        bold=False,
        italic=False,
        cache=True,
    ):
        """Render and position text on a target surface."""

        valid_alignments = {
            "topleft",
            "topright",
            "midtop",
            "midleft",
            "midright",
            "center",
            "bottomleft",
            "bottomright",
            "midbottom",
        }

        if align not in valid_alignments:
            raise ValueError(
                f"Invalid text alignment: {align}"
            )

        surface = self.render(
            text=text,
            size=size,
            color=color,
            bold=bold,
            italic=italic,
            cache=cache,
        )

        rect = surface.get_rect()
        setattr(rect, align, position)

        target.blit(surface, rect)

        return rect

    def measure(
        self,
        text,
        size,
        bold=False,
        italic=False,
    ):
        """Return the dimensions of rendered text."""

        font = self.get_font(
            size,
            bold=bold,
            italic=italic,
        )

        return font.size(str(text))

    def clear_text_cache(self):
        """Clear rendered text without discarding fonts."""

        self._text_cache.clear()

    def clear(self):
        """Clear fonts, rendered text, and statistics."""

        self._fonts.clear()
        self._text_cache.clear()

        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def statistics(self):
        """Return font and text cache statistics."""

        total = self._hits + self._misses

        return {
            "fonts": len(self._fonts),
            "cached_text": len(self._text_cache),
            "max_cache_size": self.max_cache_size,
            "hits": self._hits,
            "misses": self._misses,
            "evictions": self._evictions,
            "hit_rate": (
                self._hits / total * 100
                if total else 0.0
            ),
        }

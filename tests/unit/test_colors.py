"""--accent, --palette and the themes. Run: py -3 -m unittest discover tests/unit"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from diagonaldiagrams._theme import PALETTES, THEMES, get_theme, series_palette, set_colors  # noqa: E402
from diagonaldiagrams.errors import SpecError  # noqa: E402
from diagonaldiagrams.style.parse import color, contrast  # noqa: E402


class Colors(unittest.TestCase):
    def test_every_theme_can_be_read(self):
        for name, t in THEMES.items():
            paper = color(t["paper"])
            for key, least in (("ink", 7), ("muted", 4.5), ("soft", 4.5), ("link", 3), ("accent", 2.8)):
                with self.subTest(theme=name, key=key):
                    self.assertGreaterEqual(contrast(color(t[key]), paper), least)

    def test_accent_takes_any_color_and_keeps_the_themes_as_they_were(self):
        before = dict(THEMES["ink"])
        t = set_colors(get_theme("ink"), accent="teal")
        self.assertEqual((t["accent"], t["accent_tint"]), ("#008080", "rgba(0,128,128,0.12)"))
        self.assertEqual(THEMES["ink"], before)
        with self.assertRaises(SpecError):
            set_colors(get_theme(), accent="notacolor")

    def test_a_palette_is_used_in_order_and_whole(self):
        t = set_colors(get_theme(), accent="#7c3aed", palette="#7c3aed, teal")
        self.assertEqual(series_palette(t, reserve=True), ["#7c3aed", "#008080"])
        with self.assertRaises(SpecError):
            set_colors(get_theme(), palette="nope")

    def test_a_named_palette_stands_out_on_every_theme(self):
        for name in THEMES:
            for palette in PALETTES:
                t = set_colors(get_theme(name), palette=palette)
                for c in t["series"]:
                    with self.subTest(theme=name, palette=palette, color=c):
                        self.assertGreaterEqual(contrast(color(c), color(t["paper"])), 1.85)


if __name__ == "__main__":
    unittest.main()

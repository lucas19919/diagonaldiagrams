"""--fit, --text-scale and --font on every data figure. Run: py -3 -m unittest discover tests/unit"""
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from diagonaldiagrams import _text  # noqa: E402
from diagonaldiagrams.api import run  # noqa: E402
from diagonaldiagrams.charts.catalog import KINDS  # noqa: E402

LINE = "x,y,group\n1,2,A\n2,5,A\n1,3,B\n2,1,B\n"
PLACES = "name,lat,lon\na,50,0\nb,51,1\n"


class Sizes(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = folder.name

    def draw(self, argv, data, *flags):
        """The verdict, and the SVG with its canvas and the width it is shown at."""
        path = os.path.join(self.at, "in.csv" if isinstance(data, str) else "in.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))
        out = os.path.join(self.at, "out.svg")
        said = json.loads(run([*argv, path, *flags, "-o", out])[1].strip().splitlines()[-1])
        if "svg" not in said:
            return said, "", None
        with open(out, encoding="utf-8") as f:
            svg = f.read()
        w, h, shown = map(float, re.search(r'viewBox="0 0 (\S+) (\S+)" width="(\S+)"', svg).groups())
        return said, svg, (w, h, shown)

    def figures(self):
        for kind, k in KINDS.items():
            yield kind, ["chart", kind], k["example"]
        for kind in ("bar", "line", "scatter"):
            yield kind, [kind], LINE
        yield "geo", ["geo"], PLACES

    def test_every_figure_takes_every_size_and_passes_its_check(self):
        for kind, argv, data in self.figures():
            flags = KINDS.get(kind, {}).get("flags", "").split()
            for fit, shape in (("slide", 960 / 540), ("480x720", 480 / 720), ("1200x400", 3), ("column", None)):
                with self.subTest(kind=kind, fit=fit):
                    said, _, (w, h, shown) = self.draw(argv, data, *flags, "--fit", fit)
                    self.assertTrue(said["ok"], said)
                    self.assertEqual(shown, {"slide": 960, "column": 640}.get(fit) or int(fit.split("x")[0]))
                    if shape:
                        self.assertAlmostEqual(w / h, shape, delta=shape * .01)

    def test_text_scale_shows_a_smaller_canvas_at_the_same_width(self):
        _, _, plain = self.draw(["line"], LINE)
        said, _, big = self.draw(["line"], LINE, "--text-scale", "1.5")
        self.assertTrue(said["ok"], said)
        self.assertEqual((plain, big[0], big[2]), ((760, plain[1], 760), 507, 760))
        self.assertAlmostEqual(big[1] * 1.5, plain[1], delta=2)  # and about as high

    def test_what_cannot_get_that_small_says_so(self):
        steps = {"lanes": [{"id": "a"}], "nodes": [{"id": str(i), "lane": "a"} for i in range(6)],
                 "edges": [{"from": str(i), "to": str(i + 1)} for i in range(5)]}
        said, _, (w, _, shown) = self.draw(["chart", "swim"], steps, "--fit", "column")
        self.assertGreater(w, shown)
        self.assertIn("of its usual size", said["warnings"][0]["msg"])

    def test_a_size_that_is_none_is_refused_with_the_ones_there_are(self):
        for flags in (("--fit", "poster"), ("--fit", "90x50"), ("--fit", "1x2x3"), ("--text-scale", "9"), ("--text-scale", "big")):
            with self.subTest(flags=flags):
                said = self.draw(["line"], LINE, *flags)[0]
                self.assertFalse(said["ok"])
                self.assertIn("use ", said["errors"][0]["fix"])

    def test_a_long_heading_wraps(self):
        said, svg, _ = self.draw(["line"], LINE, "--title", "A long title " * 8, "--fit", "column")
        self.assertTrue(said["ok"], said)
        self.assertGreater(svg.count('font-size="18"'), 1)

    def test_a_font_is_named_on_every_text_and_measured_only_for_its_figure(self):
        before = _text._text_w("Signups", 11)
        said, svg, _ = self.draw(["line"], LINE, "--font", 'No Such "Font"')
        self.assertIn("measured by estimate", str(said["warnings"]))
        self.assertNotIn("system-ui", svg)
        self.assertEqual((_text.FACES, _text._text_w("Signups", 11)), ([], before))

    def test_export_draws_the_same_figure_again(self):
        _, svg, _ = self.draw(["bar"], "cat,val\nA,3\nB,5\n", "--fit", "slide", "--text-scale", "1.3", "--font", "Georgia")
        again = os.path.join(self.at, "again.svg")
        run(["export", os.path.join(self.at, "out.svg"), "--to", "svg", "-o", again])
        with open(again, encoding="utf-8") as f:
            self.assertEqual(f.read(), svg)

    def test_a_mermaid_pie_takes_them_too(self):
        path = os.path.join(self.at, "p.mmd")
        with open(path, "w", encoding="utf-8") as f:
            f.write('pie title Pets\n  "Dogs" : 6\n  "Cats" : 4\n')
        out = os.path.join(self.at, "p.svg")
        said = json.loads(run(["mermaid", path, "--fit", "slide", "--font", "Georgia", "-o", out])[1])
        self.assertTrue(said["ok"], said)
        self.assertNotIn("warnings", {k for k, v in said.items() if v and "changes nothing" in str(v)})
        with open(out, encoding="utf-8") as f:
            self.assertIn('width="960"', f.read(400))


if __name__ == "__main__":
    unittest.main()

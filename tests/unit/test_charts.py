"""charts: what is drawn against the data it was drawn from, and what is refused.
Run: py -3 -m unittest discover tests/unit"""
import json
import math
import os
import re
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from diagonaldiagrams._data import date, date_ticks, number  # noqa: E402
from diagonaldiagrams._draw import axis_ticks, nice_ticks, tick_labels  # noqa: E402
from diagonaldiagrams.audit import _report  # noqa: E402
from diagonaldiagrams.charts import kinds, more  # noqa: E402
from diagonaldiagrams.charts.catalog import KINDS, REMOVED, _chart_meta  # noqa: E402
from diagonaldiagrams.charts.mathplot import _math_parse, _math_sample, _math_value  # noqa: E402
from diagonaldiagrams.charts.render import render_chart  # noqa: E402
from diagonaldiagrams.errors import SpecError  # noqa: E402
from diagonaldiagrams.geo import render_geo  # noqa: E402
from diagonaldiagrams.plots import render_bar, render_line  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.warn = []

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def file(self, data):
        csv = isinstance(data, str)
        path = os.path.join(self.dir, "in.csv" if csv else "in.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(data if csv else json.dumps(data))
        return path

    def draw(self, kind, data, **kw):
        self.warn.clear()
        self.svg = render_chart(kind, self.file(data), warn=self.warn, **kw)[0]
        return ET.fromstring(self.svg)

    def refused(self, kind, data, *words, **kw):
        with self.assertRaises(SpecError) as got:
            self.draw(kind, data, **kw)
        for w in words:
            self.assertIn(w, got.exception.msg)
        self.assertTrue(got.exception.fix)

    def texts(self, root):
        return [el.text for el in root.iter(SVG + "text")]

    def rects(self, root, fills=None):
        """The filled rects but for the background and the key, as (x, y, width, height)."""
        out = [el for el in root.iter(SVG + "rect") if el.get("fill") not in ("none", None) and el.get("width") not in ("9", "9.0")][1:]
        return [tuple(float(el.get(k)) for k in ("x", "y", "width", "height")) for el in out if fills is None or el.get("fill") in fills]

    def near(self, got, want, places=1):
        self.assertEqual(len(got), len(want), (got, want))
        for a, b in zip(got, want):
            self.assertAlmostEqual(a, b, places, (got, want))


class Reading(Case):
    def test_numbers(self):
        for said, want in (("1,200", 1200), ("$300", 300), ("12%", 12), ("(45)", -45), ("-1.5e3", -1500), (" 7 ", 7), ("€1,000.50", 1000.5)):
            self.assertEqual(number(said), want, said)
        for said in ("n/a", "nan", "inf", "1,20", "12 apples", "1_000", "--4", ""):
            self.assertIsNone(number(said), said)

    def test_dates(self):
        self.assertEqual(date("2026-03-02") - date("2026-03-01"), 1)
        self.assertEqual(date("2026-03"), date("2026-03-01"))
        self.assertEqual(date("2026-01-01T12:00") - date("2026-01-01"), 0.5)
        for said in ("2024-13-45", "03/04/2025", "soon"):
            self.assertIsNone(date(said), said)

    def test_a_word_in_a_number_column_names_its_lines(self):
        self.refused("pie", "cat,val\nA,1\nB,n/a\nC,?\n", "val", "'n/a'", "lines 3, 4")

    def test_blank_cells_are_one_warning_with_the_count(self):
        root = self.draw("pie", 'cat,val\nA,"1,200"\nB,\nC,$300\nD,\n')
        self.assertEqual(len(self.warn), 1)
        self.assertIn("2 of 4 rows", self.warn[0]["msg"])
        self.assertIn("n=2 · total 1,500", self.texts(root))

    def test_a_column_that_is_not_there(self):
        self.refused("pie", "cat,val\nA,1\n", "valu", val="valu")

    def test_an_unquoted_comma_is_not_read_as_a_smaller_number(self):
        self.refused("pie", "cat,val\nA,1,200\n", "line 2")


class Refused(Case):
    def test_values_a_kind_cannot_show(self):
        for kind, data, *words in (
                ("pie", "cat,val\nA,3\nB,-1\n", "line 3"), ("pie", "cat,val\nA,3\nA,1\n", "'A'", "twice"),
                ("treemap", "name,parent,val\nR,,\nA,R,-3\n", "line 3"), ("treemap", "name,parent,val\nA,,1\nA,,2\n", "twice"),
                ("tree", "name,parent\nA,B\nB,A\n", "circle"), ("tree", "name,parent\nA,\nB,Z\n", "line 3"),
                ("heatmap", "x,y,val\na,p,1\na,p,9\n", "twice"), ("radar", "axis,series,val\na,s,1\na,s,2\nb,s,1\nc,s,1\n", "twice"),
                ("sankey", "src,dst,val\nA,B,1\nB,A,1\n", "circle"), ("funnel", "cat,val\nA,3\nB,-1\n", "line 3"),
                ("status", "row,col,state\na,b,meh\n", "line 2"), ("forest", "cat,est,lo,hi\nA,5,1,2\n", "line 2"),
                ("candle", "x,open,high,low,close\n1,5,4,3,4\n", "line 2"), ("bubble", "x,y,size\n1,1,-2\n", "line 2"),
                ("od", "lat,lon,lat2,lon2,val\n95,0,1,1,2\n", "globe"),
                ("gantt", {"tasks": [{"name": "A", "start": "2026-02-01", "end": "2026-01-01"}]}, "ends before"),
                ("journey", {"stages": [{"name": "A", "score": 9}]}, "0 to 5"),
                ("timeline", {"events": [{"name": "A", "at": "soon"}]}, "soon"),
                ("swim", {"lanes": [{"id": "l"}], "nodes": [{"id": "a", "lane": "l"}], "edges": [{"from": "a", "to": "zz"}]}, "zz"),
                ("swim", {"lanes": [{"id": "l"}], "nodes": [{"id": "a", "lane": "typo"}], "edges": []}, "typo")):
            with self.subTest(kind=kind, data=data):
                self.refused(kind, data, *words)

    def test_past_the_limit(self):
        many = "cat,val\n" + "".join(f"S{i},{i + 1}\n" for i in range(9))
        self.refused("pie", many, "9 slices > 8")
        self.draw("pie", many, unbounded=True)

    def test_a_removed_kind_names_what_draws_it_now(self):
        others = {"bar", "scatter", "iso", "schema", "flow", "seq", "arch", "geo"}
        for kind, new in REMOVED.items():
            self.assertNotIn(kind, KINDS)
            if new:
                self.assertIn(new.split(",")[0], others | set(KINDS))
            with self.assertRaises(SpecError) as got:
                render_chart(kind, "unread.csv")
            self.assertIn(new or "nothing replaces it", got.exception.msg)

    def test_an_unknown_kind_lists_the_kinds(self):
        with self.assertRaises(SpecError) as got:
            render_chart("piechart", "unread.csv")
        self.assertIn("pie", got.exception.fix)


class Examples(Case):
    def test_every_kind_is_drawn_from_its_example_and_passes_the_audit(self):
        self.assertEqual({n for n in KINDS if n != "math"}, {n[3:] for m in (kinds, more) for n in dir(m) if n.startswith("_c_")})
        for kind, meta in _chart_meta().items():
            with self.subTest(kind=kind):
                flags = dict(re.findall(r"--(\w+) (\w+)", meta["run"]))
                root = self.draw(kind, meta["example"], title="T", **flags)
                self.assertEqual(self.warn, [])
                self.assertEqual(_report(root, self.svg, self.svg)["errors"], [])


class Geometry(Case):
    """Lengths, areas and places against the numbers."""

    def test_pie_angles(self):
        root = self.draw("pie", "cat,val\nA,1\nB,2\nC,5\n")
        got = []
        for el in root.iter(SVG + "path"):
            x, y, x0, y0, *_, x1, y1 = [float(v) for v in re.findall(r"-?\d+\.?\d*", el.get("d"))]
            got.append((math.degrees(math.atan2(y1 - y, x1 - x) - math.atan2(y0 - y, x0 - x))) % 360)
        self.near(got, [45, 90, 225], 0)

    def test_treemap_areas(self):
        got = [w * h for _, _, w, h in self.rects(self.draw("treemap", "name,parent,val\nR,,\nA,R,60\nB,R,30\nC,R,10\n"))]
        self.assertEqual(len(got), 3)
        self.near(sorted(v / sum(got) for v in got), [0.1, 0.3, 0.6], 2)

    def test_columns3d_heights_and_no_value_hidden(self):
        vals = [90, 5, 60, 8, 95, 12, 3, 70, 4]
        rows = "x,y,val\n" + "".join(f"{x},{y},{v}\n" for (x, y), v in zip(((x, y) for x in "abc" for y in "pqr"), vals))
        root = self.draw("columns3d", rows)
        boxes = {e.get("data-solid"): [float(v) for v in e.get("data-box3").split()] for e in root.iter(SVG + "polygon") if e.get("data-box3")}
        self.near([boxes[f"{x}, {y}"][5] / boxes["b, q"][5] for x in "abc" for y in "pqr"], [v / 95 for v in vals], 1)
        self.assertEqual(_report(root, self.svg, self.svg)["errors"], [])

    def test_mekko_widths_and_heights_are_shares(self):
        got = self.rects(self.draw("mekko", "cat,group,val\nA,p,30\nA,q,10\nB,p,60\nB,q,60\n"))[:4]
        self.near([got[2][2] / got[0][2], got[0][3] / got[1][3], got[2][3] / got[3][3]], [3, 3, 1], 1)

    def test_pareto_sorts_and_counts_to_80(self):
        root = self.draw("pareto", "cat,val\nA,10\nB,60\nC,25\nD,5\n")
        self.assertIn("2 of 4 make 80%", self.svg)
        heights = [r[3] for r in self.rects(root)[:4]]
        self.assertEqual(heights, sorted(heights, reverse=True))

    def test_hexbin_counts_every_row(self):
        self.draw("hexbin", "x,y\n" + "1,1\n" * 7 + "9,9\n")
        self.assertIn("n=8", self.svg)
        self.assertIn(">7<", self.svg)

    def test_venn_writes_a_shared_item_once(self):
        self.draw("venn", {"sets": [{"name": "A", "items": ["one", "both"]}, {"name": "B", "items": ["both", "two"]}]})
        self.assertEqual(self.svg.count(">both<"), 1)
        with self.assertRaises(SpecError):
            self.draw("venn", {"sets": [{"name": n, "items": []} for n in "ABCD"]})

    def test_mindmap_needs_one_center(self):
        with self.assertRaises(SpecError):
            self.draw("mindmap", {"nodes": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]})

    def test_funnel_widths(self):
        got = [r[2] for r in self.rects(self.draw("funnel", "cat,val\nA,50\nB,200\nC,100\n"))]  # one that grows stays inside
        self.near([w / got[1] for w in got], [0.25, 1, 0.5], 2)

    def test_combo_bars_below_zero_hang_from_the_line(self):
        a, b, c = self.rects(self.draw("combo", "x,bar,line\na,10,1\nb,-5,2\nc,20,3\n"))[:3]
        self.near([b[3] / a[3], c[3] / a[3], b[1]], [0.5, 2, a[1] + a[3]])

    def test_histogram_counts(self):
        got = [r[3] for r in self.rects(self.draw("histogram", "val\n" + "\n".join("1 1.5 2 6 7 11".split()) + "\n"))]
        self.assertAlmostEqual(sum(got) / min(h for h in got if h), 6, 1)

    def test_waterfall_ends_where_the_steps_add_up_to(self):
        root = self.draw("waterfall", "cat,val\nStart,10\nGain,4\nLoss,-2\nTotal,12\n")
        self.near([r[3] / 10 for r in self.rects(root)], [self.rects(root)[0][3] / 10 * k for k in (1, 0.4, 0.2, 1.2)])
        self.draw("waterfall", "cat,val\nStart,10\nTotal,12\n")
        self.assertIn("add up to 10", self.warn[0]["msg"])

    def test_bubble_area_follows_size(self):
        r = sorted(float(el.get("r")) for el in self.draw("bubble", "x,y,size\n1,1,4\n2,2,16\n").iter(SVG + "circle"))
        self.assertAlmostEqual(r[1] / r[0], 2, 1)

    def test_sankey_widths(self):
        bars = [r[3] for r in self.rects(self.draw("sankey", "src,dst,val\na,b,3\na,c,1\n"), fills=("#2d3142",))]
        self.near([b / max(bars) for b in sorted(bars)], [0.25, 0.75, 1], 2)

    def test_timeline_and_gantt_keep_time_to_scale(self):
        root = self.draw("timeline", {"events": [{"name": "C", "at": "2026-01-31"}, {"name": "A", "at": "2026-01-01"}, {"name": "B", "at": "2026-01-11"}]})
        a, b, c = sorted(float(el.get("cx")) for el in root.iter(SVG + "circle"))
        self.assertAlmostEqual((b - a) / (c - a), 1 / 3, 2)
        root = self.draw("gantt", {"tasks": [{"name": "A", "start": "2026-01-01", "end": "2026-01-11"}, {"name": "B", "start": "2026-01-11", "end": "2026-01-31"}]})
        a, b = self.rects(root)[:2]
        self.near([b[2] / a[2], a[0] + a[2]], [2, b[0]])

    def test_step_places_dates_to_scale(self):
        root = self.draw("step", "x,y\n2026-01-01,1\n2026-01-11,2\n2026-03-02,3\n")
        a, b, c = sorted(float(el.get("cx")) for el in root.iter(SVG + "circle"))
        self.assertAlmostEqual((b - a) / (c - a), 1 / 6, 2)

    def test_a_radar_axis_without_a_value_leaves_the_outline_open(self):
        self.draw("radar", "axis,series,val\na,s,1\nb,s,2\nc,s,3\nd,s,2\na,t,1\nb,t,2\nc,t,3\n")
        self.assertIn("no value for d of t", self.warn[0]["msg"])

    def test_choropleth_does_not_draw_a_missing_value_as_0(self):
        def area(name, x, **props):
            ring = [[x, 50], [x + 1, 50], [x + 1, 51], [x, 51], [x, 50]]
            return {"type": "Feature", "properties": {"name": name, **props}, "geometry": {"type": "Polygon", "coordinates": [ring]}}
        root = self.draw("choropleth", {"type": "FeatureCollection", "features": [area("P", 0, value=5), area("Q", 1), area("R", 2, value=9)]})
        self.assertIn("Q", self.warn[0]["msg"])
        self.assertIn("Q: no value", [el.text for el in root.iter(SVG + "title")])

    def test_cut_names_are_reported(self):
        self.draw("treemap", "name,parent,val\nBig,,9999\nTiny,,1\n")
        self.assertIn("Tiny", self.warn[0]["msg"])


class Plots(Case):
    def circles(self, svg):
        return [(float(el.get("cx")), float(el.get("cy"))) for el in ET.fromstring(svg).iter(SVG + "circle")]

    def line(self, text, **kw):
        return self.circles(render_line(self.file(text), "x", "y", "T", "", **kw)[0])

    def test_line_places_dates_to_scale_in_any_row_order(self):
        a, b, c = self.line("x,y\n2026-01-31,3\n2026-01-01,1\n2026-01-11,2\n")
        self.assertLess(a[0], b[0])
        self.assertAlmostEqual((b[0] - a[0]) / (c[0] - a[0]), 1 / 3, 2)
        self.assertGreater(a[1], b[1])

    def test_one_odd_x_is_an_error_not_a_change_of_axis(self):
        with self.assertRaises(SpecError) as got:
            self.line("x,y\n1,1\n2,2\nsoon,3\n4,4\n")
        self.assertIn("line 4", got.exception.msg)

    def test_names_stand_evenly(self):
        a, b, c = self.line("x,y\nMon,1\nTue,2\nWed,3\n")
        self.assertAlmostEqual(b[0] - a[0], c[0] - b[0], 1)

    def test_bar_lengths_and_a_negative_bar_that_passes_the_audit(self):
        svg = render_bar(self.file("cat,val\nA,10\nB,-5\nC,20\n"), "cat", "val", "T", "")[0]
        root = ET.fromstring(svg)
        self.assertEqual(_report(root, svg, svg)["errors"], [])
        got = []
        for el in root.iter(SVG + "path"):
            ys = [float(v) for v in re.findall(r"-?\d+\.?\d*", el.get("d"))][1::2]
            got.append(max(ys) - min(ys))
        got = got or [r[3] for r in self.rects(root)]
        self.near([h / got[0] for h in got], [1, 0.5, 2], 1)

    def test_geo_dot_area_follows_the_value(self):
        root = ET.fromstring(render_geo(self.file("name,lat,lon,value\na,50,0,100\nb,51,1,400\n"))[0])
        r = sorted(float(el.get("r")) for el in root.iter(SVG + "circle"))
        self.assertAlmostEqual(r[1] / r[0], 2, 1)
        self.assertIn("km", "".join(self.texts(root)))
        wide = ET.fromstring(render_geo(self.file("name,lat,lon\na,60,10\nb,-34,18\n"))[0])
        self.assertNotIn("km", "".join(self.texts(wide)))  # one length does not hold from Oslo to Cape Town
        for bad in ("name,lat,lon\na,95,0\n", "name,lat,lon,value\na,50,0,-1\n"):
            with self.assertRaises(SpecError):
                render_geo(self.file(bad))


    def test_the_examples_describe_prints_are_drawn(self):
        from diagonaldiagrams.describe import DESCRIBE
        bar, line, geo = (DESCRIBE[k]["example"] for k in ("bar", "line", "geo"))
        for svg in (render_bar(self.file(bar), "service", "p99", "T", "")[0], render_geo(self.file(geo), labelcol="city", valcol="people")[0],
                    render_line(self.file(line), "month", "signups", "T", "", groupcol="product")[0]):
            self.assertEqual(_report(ET.fromstring(svg), svg, svg)["errors"], [])


class Ticks(unittest.TestCase):
    def test_no_two_labels_are_alike(self):
        for lo, hi in ((1766400000, 1766412000), (1e-9, 4e-9), (0.00012, 0.00019), (0, 1), (-5, 20), (99999, 100001), (1e12, 5e12)):
            for ticks in (nice_ticks(lo, hi), axis_ticks(lo, hi)):
                labels = tick_labels(ticks)
                self.assertEqual(len(set(labels)), len(labels), labels)
                self.assertTrue(ticks[0] <= lo + abs(lo) * 1e-9 and ticks[-1] >= hi - abs(hi) * 1e-9, ticks)

    def test_date_ticks_fall_on_month_starts(self):
        marks = date_ticks(date("2026-01-01"), date("2026-06-30"))
        self.assertEqual(marks[0][1], "Jan 2026")
        self.assertIn(date("2026-04-01"), [m[0] for m in marks])


class Math(unittest.TestCase):
    def at(self, src, x):
        return _math_value(_math_parse(src), {"x": x, "y": 0})

    def test_what_is_written_is_what_is_read(self):
        for src, x, want in (
                ("sin 2x", 0.5, math.sin(1)), ("sin(x)^2", 0.5, math.sin(0.5) ** 2), ("sin^2 x", 0.5, math.sin(0.5) ** 2),
                ("sin x cos x", 0.5, math.sin(0.5) * math.cos(0.5)), ("2sin(x)x", 0.5, math.sin(0.5)), ("log(x)", 1000, 3), ("log(x, 2)", 8, 3),
                ("ln x", math.e, 1), ("sqrt(x)^2", 9, 9), ("|x|", -3, 3), ("2|x - 1|", -1, 4), ("|x| + |x - 1|", 3, 5),
                ("1/x + 1", 2, 1.5), ("-x^2", 3, -9), ("arcsin x", 1, math.pi / 2), ("x^-1", 4, 0.25), ("2^x^2", 2, 16)):
            self.assertAlmostEqual(self.at(src, x), want, 6, src)

    def test_no_value_where_there_is_none(self):
        for src, x in (("1/x + 1", 0), ("sqrt(x)", -1), ("ln x", 0), ("x^0.5", -4)):
            self.assertIsNone(self.at(src, x), src)

    def test_lines_break_at_poles_and_jumps_only(self):
        for src, lines in (("tan(x)", 7), ("1/(x-2) + 3", 2), ("floor(x)", 20), ("x^3", 1), ("sin(8x)", 1), ("exp(x)", 1)):
            self.assertEqual(len(_math_sample(_math_parse(src), "x", -10, 10, 400, 10)), lines, src)


if __name__ == "__main__":
    unittest.main()

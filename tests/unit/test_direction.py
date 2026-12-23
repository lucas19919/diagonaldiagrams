"""Direction, frames inside frames, and arrows with two heads, none, or that only constrain the
layout. Run: py -3 -m unittest discover tests/unit"""
import os
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from diagonaldiagrams.audit import _report  # noqa: E402
from diagonaldiagrams.diagrams import render_arch, render_flow  # noqa: E402
from diagonaldiagrams.diff import diff  # noqa: E402
from diagonaldiagrams.outline import layout_rows, outline, read_figure  # noqa: E402
from diagonaldiagrams.validate import _validate_spec_dict  # noqa: E402


def spec(**more):
    return {"title": "Orders", "nodes": [{"id": i, "name": i.upper()} for i in "abcd"],
            "edges": [{"from": "a", "to": "b", "label": "asks for a long time"}, {"from": "b", "to": "c"}, {"from": "a", "to": "d"}], **more}


NESTED = [{"id": "in", "name": "Inner", "parent": "out", "nodes": ["b", "c"]}, {"id": "out", "name": "The whole platform"},
          {"id": "mid", "name": "Beside", "parent": "out", "nodes": ["d"]}]


def draw(s, render=render_flow):
    info = {}
    svg, _, _ = render(s, info=info)
    rep = _report(ET.fromstring(svg), svg, svg)
    return svg, info, read_figure(svg), rep


def errors(s):
    e, w = [], []
    _validate_spec_dict(s, e, w, "flow")
    return [x["msg"] for x in e]


class Direction(unittest.TestCase):
    def test_each_way_runs_that_way_with_room_for_its_labels_and_frames(self):
        for way, axis, sign in (("TB", "y", 1), ("BT", "y", -1), ("LR", "x", 1), ("RL", "x", -1)):
            for render in (render_flow, render_arch):
                for groups in ([], NESTED):
                    s = spec(direction=way, groups=groups)
                    if render is render_arch:
                        for n, layer in zip(s["nodes"], (0, 1, 2, 1)):
                            n["layer"] = layer
                    _, info, fig, rep = draw(s, render)
                    self.assertEqual((rep["errors"], rep["warnings"]), ([], []), (way, render.__name__))
                    at = [fig["nodes"][i][axis] * sign for i in "abc"]
                    self.assertEqual(at, sorted(at))
                    self.assertGreater(at[1] - at[0], 60)
                    self.assertEqual(info["across"], way in ("LR", "RL"))

    def test_the_outline_and_the_diff_say_columns(self):
        svg, info, fig, _ = draw(spec(direction="LR"))
        self.assertEqual(layout_rows(fig, info["layers"], info["across"])[:2], ["column 1: A", "column 2: B | D"])
        s = spec(direction="LR")
        s["nodes"][2]["rank"] = 1
        self.assertIn("column", " ".join(diff(svg, render_flow(s)[0])["sentences"]))

    def test_a_long_run_folds_into_bands_that_fit_the_width(self):
        s = {"title": "t", "direction": "LR", "size": {"fit": "page"}, "nodes": [{"id": f"n{i}", "name": f"Step {i}"} for i in range(9)],
             "edges": [{"from": f"n{i}", "to": f"n{i + 1}"} for i in range(8)] + [{"from": "n7", "to": "n1"}]}
        _, info, fig, rep = draw(s)
        self.assertEqual(rep["errors"], [])
        self.assertLessEqual(fig["size"][0], 640)
        self.assertGreater(len(info["columns"]), 1)

    def test_a_wrong_value_is_an_error(self):
        self.assertEqual(errors(spec(direction="left")), ['direction is "left", not one of TB, LR, BT, RL'])
        self.assertEqual(errors(spec(direction="lr")), [])


class Frames(unittest.TestCase):
    def test_a_frame_holds_the_frames_whose_parent_it_is(self):
        svg, info, fig, _ = draw(spec(groups=NESTED))
        f = {x["id"]: x for x in fig["frames"]}
        self.assertEqual([x["id"] for x in fig["frames"]][0], "out")  # drawn first, so under the others
        for i in ("in", "mid"):
            self.assertLess(f["out"]["x"], f[i]["x"])
            self.assertLess(f["out"]["y"] + 20, f[i]["y"])
            self.assertGreater(f["out"]["x"] + f["out"]["w"], f[i]["x"] + f[i]["w"])
            self.assertGreater(f["out"]["y"] + f["out"]["h"], f[i]["y"] + f[i]["h"])
        self.assertEqual(sorted(f["out"]["members"]), ["b", "c", "d"])
        rows = layout_rows(fig, info["layers"])
        self.assertIn("frame The whole platform: frame Inner, frame Beside", rows)
        self.assertEqual({n["id"]: n.get("group") for n in outline(fig)["nodes"]}, {"a": None, "b": "in", "c": "in", "d": "mid"})

    def test_parents_are_checked(self):
        self.assertEqual(errors(spec(groups=NESTED)), [])
        self.assertIn("not a group", errors(spec(groups=[{"id": "g", "parent": "x", "nodes": ["a"]}]))[0])
        loop = [{"id": "g", "parent": "h", "nodes": ["a"]}, {"id": "h", "parent": "g", "nodes": ["b"]}]
        self.assertIn("contains itself", errors(spec(groups=loop))[0])
        render_flow(spec(groups=loop))  # and drawing it anyway ends


class Arrows(unittest.TestCase):
    def test_heads_at_both_ends_or_none(self):
        s = spec()
        s["edges"][0]["arrow"], s["edges"][1]["arrow"] = "both", "none"
        svg, _, fig, rep = draw(s)
        self.assertEqual([e["arrow"] for e in fig["edges"]], ["both", "none", "end"])
        self.assertEqual(rep["errors"], [])
        self.assertIn('id="a-back"', svg)
        self.assertNotIn("-back", render_flow(spec())[0])
        s["edges"][2]["arrow"] = "start"
        self.assertEqual(errors(s), ['edges[2] arrow is "start", not one of end, none, both'])

    def test_a_line_without_a_head_is_still_audited(self):
        line = '<path d="M50,130 L500,130" fill="none" stroke="#000" data-from="a" data-to="b"/>'
        box = '<rect x="200" y="100" width="100" height="60" fill="#fff" stroke="#000" data-node="c"/>'
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 300"><title>t</title><desc>d</desc>{box}{line}</svg>'
        self.assertEqual([e["code"] for e in _report(ET.fromstring(svg), svg, svg)["errors"]], ["through"])

    def test_a_hidden_arrow_places_its_nodes_and_is_not_drawn(self):
        s = spec()
        s["nodes"].append({"id": "z", "name": "Z"})
        plain = draw(s)[1]["layers"]
        s["edges"].append({"from": "c", "to": "z", "hidden": True, "label": "never shown"})
        svg, info, fig, _ = draw(s)
        self.assertEqual(plain[0], ["a", "z"])
        self.assertEqual(info["layers"][3], ["z"])
        self.assertEqual(len(fig["edges"]), 3)
        self.assertNotIn("never shown", svg)
        s["edges"][-1]["hidden"] = "yes"
        self.assertEqual(errors(s), ['edges[3] hidden is "yes", not true or false'])


if __name__ == "__main__":
    unittest.main()

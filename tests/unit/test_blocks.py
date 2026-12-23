"""The isometric view of a flow or arch: blocks that hide nothing, joined by the arrows the spec has.
Run: py -3 -m unittest discover tests/unit"""
import json
import math
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from diagonaldiagrams import blocks  # noqa: E402
from diagonaldiagrams.audit import _audit_drawn  # noqa: E402

EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "examples")


def draw(spec, kind="arch"):
    info = {}
    blocks.render(spec, kind, info=info)
    return info["drawing"]


def spec(heights, **over):
    names = [f"n{k}" for k in range(len(heights))]
    return {"title": "T", "nodes": [{"id": n, "name": n.upper(), "style": {"height": h}} for n, h in zip(names, heights)],
            "edges": [{"from": a, "to": b} for a, b in zip(names, names[1:])], **over}


class View(unittest.TestCase):
    def clean(self, dr):
        rep = _audit_drawn(dr, dr.tree())
        self.assertEqual((rep["errors"], rep["warnings"]), ([], []))

    def test_examples_pass_the_audit(self):
        for name, kind in (("checkout_groups.json", "arch"), ("flow_decision.json", "flow"), ("load.json", "arch")):
            with self.subTest(name=name), open(os.path.join(EXAMPLES, name), encoding="utf-8") as f:
                self.clean(draw(json.load(f), kind))

    def test_every_node_and_arrow_is_drawn_once(self):
        svg = draw(spec([20, 20, 20])).svg()
        for n in ("n0", "n1", "n2"):
            self.assertEqual(svg.count(f'data-node="{n}"'), 1)
        self.assertEqual(svg.count('data-from="'), 2)

    def test_an_arrow_reaches_a_low_block_beside_a_tall_one(self):
        for heights in ([110, 12, 12], [12, 110, 12], [90, 40, 14]):
            for direction in ("TB", "LR"):
                with self.subTest(heights=heights, direction=direction):
                    dr = draw(spec(heights, direction=direction))
                    self.clean(dr)
                    iso = dr.projection
                    for e in dr.items:
                        if not e.attrs.get("data-from"):
                            continue
                        pts = points(e.attrs["d"])
                        for p, end in ((pts[0], "data-from"), (pts[-1], "data-to")):
                            b = iso.solids[e.attrs[end]]
                            hull = blocks.hull([iso.flat(x, y, z) for x in (b[0], b[3]) for y in (b[1], b[4]) for z in (b[2], b[5])])
                            self.assertLess(away(p, hull), 1.5)

    def test_layers_left_out_stay_left_out_through_the_scene(self):
        from diagonaldiagrams.inputs.v1 import from_v1, to_v1
        from diagonaldiagrams.scene import check
        scene, errors, _ = check(from_v1(spec([20, 20]), "arch"))
        self.assertEqual(errors, [])
        self.assertTrue(all("layer" not in n for n in to_v1(scene)[1]["nodes"]))

    def test_a_gradient_and_a_border_color_a_block(self):
        dr = draw(spec([20, 20], style={"rules": {"node": {"fill": "linear-gradient(180deg, #ff0000, #0000ff)", "border": "3px solid #00aa00"}}}))
        lid = next(e for e in dr.items if e.attrs.get("data_node") or e.attrs.get("data-node"))
        self.assertEqual((lid.attrs["fill"], lid.attrs["stroke"], lid.attrs["stroke-width"]), ("#800080", "#00aa00", 3))

    def test_what_a_node_stands_as(self):
        look = {"computed": {}}
        self.assertEqual([blocks._solid(n, look) for n in ({}, {"shape": "oval"}, {"shape": "diamond"}, {"tag": "DB"}, {"icon": "database"})],
                         ["block", "disc", "octagon", "store", "store"])


def points(d):
    v = [float(x) for x in re.findall(r"-?\d+\.?\d*", d)]
    return list(zip(v[::2], v[1::2]))


def away(p, poly):
    """How far p is from the polygon's outline."""
    best = 1e9
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy or 1)))
        best = min(best, math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy))
    return best


if __name__ == "__main__":
    unittest.main()

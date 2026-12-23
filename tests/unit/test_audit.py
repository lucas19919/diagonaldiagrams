"""The audit's checks on small hand-written figures: each finds what it is for, and leaves its near
misses alone. Run: py -3 -m unittest discover tests/unit"""
import os
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from diagonaldiagrams.audit import _svg_geometry  # noqa: E402
from diagonaldiagrams.audit.checks import WARNINGS  # noqa: E402


def issues(*parts, kind="flow diagram", size=600):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" aria-roledescription="{kind}" viewBox="0 0 {size} {size}">'
           + "".join(parts) + "</svg>")
    return _svg_geometry(ET.fromstring(svg), size, size)


def codes(*parts, **kw):
    return [i["code"] for i in issues(*parts, **kw)]


def box(x, y, w, h, node):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff" stroke="#000" data-node="{node}"/>'


def text(x, y, s):
    return f'<text x="{x}" y="{y}" font-size="12" text-anchor="middle">{s}</text>'


def arrow(*pts, label="", ends="ab"):
    d = "M" + " L".join(f"{x},{y}" for x, y in pts)
    return (f'<path d="{d}" fill="none" stroke="#000" marker-end="url(#a)" data-from="{ends[0]}" data-to="{ends[1]}" '
            f'data-label="{label}"/>')


class Nodes(unittest.TestCase):
    def test_a_node_covering_another_is_an_error(self):
        found = issues(box(100, 100, 200, 100, "big"), box(150, 120, 60, 40, "small"))
        self.assertEqual([i["msg"] for i in found], ["node 'big' covers node 'small'"])
        self.assertEqual(codes(box(100, 100, 160, 60, "x"), box(100, 100, 160, 60, "y")), ["overlap"])

    def test_a_frame_around_a_node_and_a_node_beside_one_are_not(self):
        frame = '<rect x="90" y="80" width="200" height="120" fill="none" stroke="#000" data-group="g" data-members="x,y"/>'
        self.assertEqual(codes(frame, box(100, 110, 80, 60, "x"), box(190, 110, 80, 60, "y")), [])

    def test_two_boxes_with_one_label_on_top_of_each_other(self):
        one = '<rect x="100" y="100" width="160" height="60" fill="#fff"/>' + text(180, 134, "Orders")
        self.assertEqual(codes(one, one), ["collide"])
        self.assertEqual(codes(one, text(180, 134, "Orders")), [])  # a halo under its own label


class TurnedText(unittest.TestCase):
    @staticmethod
    def turned(x, y, s, deg=-32):
        return f'<text x="{x}" y="{y}" font-size="11" text-anchor="end" transform="rotate({deg} {x} {y})">{s}</text>'

    def test_axis_names_side_by_side_at_an_angle_are_clear_of_each_other(self):
        self.assertEqual(codes(self.turned(200, 100, "Internationalization"), self.turned(240, 100, "Telecommunications")), [])
        self.assertEqual(codes(self.turned(200, 100, "Internationalization"), self.turned(206, 100, "Telecommunications")), ["collide"])
        self.assertEqual(codes(self.turned(200, 100, "Internationalization"), text(120, 150, "upright")), ["collide"])

    def test_an_arrow_past_the_corner_of_the_box_around_it_does_not_strike_it(self):
        name = self.turned(200, 100, "Internationalization")
        self.assertEqual(codes(name, arrow((80, 112), (140, 112))), [])
        self.assertEqual(codes(name, arrow((150, 60), (150, 250))), ["strike"])


class Arrows(unittest.TestCase):
    def test_a_slanted_arrow_is_an_error_where_arrows_turn_at_right_angles(self):
        bent = arrow((100, 100), (100, 200), (300, 260), (300, 400))
        self.assertEqual(codes(bent), ["slant"])
        self.assertEqual(codes(bent, kind="layer stack diagram"), [])
        self.assertEqual(codes('<path d="M100,100 L100,192 Q100,200 108,200 L300,200" fill="none" stroke="#000" marker-end="url(#a)"/>'), [])

    def test_many_crossings_warn_with_their_count_and_a_few_do_not(self):
        def grid(n):
            return ([arrow((50 + 20 * i, 20), (50 + 20 * i, 400)) for i in range(n)]
                    + [arrow((20, 50 + 20 * i), (400, 50 + 20 * i)) for i in range(n)])
        self.assertEqual([(i["code"], i["msg"][:22]) for i in issues(*grid(4))], [("crossings", "8 arrows cross 16 time")])
        self.assertEqual(codes(*grid(3)), [])
        self.assertIn("crossings", WARNINGS)

    def test_a_label_on_another_arrow_warns(self):
        mine, other = arrow((100, 50), (100, 400), label="reads"), arrow((130, 50), (130, 400), ends="cd")
        found = issues(mine, other, text(125, 204, "reads"))
        self.assertEqual([i["code"] for i in found if i["code"] in WARNINGS], ["label-near"])
        self.assertIn("'reads' on the arrow c -> d", found[-1]["msg"])
        self.assertEqual(codes(mine, arrow((180, 50), (180, 400), ends="cd"), text(125, 204, "reads")), [])


class Caps(unittest.TestCase):
    def test_two_arrows_on_one_line_are_found_past_the_first_three_hundred(self):
        many = [arrow((5, 5 + i), (12, 5 + i)) for i in range(300)]
        self.assertEqual(codes(*many, arrow((300, 50), (300, 350)), arrow((300, 40), (300, 360))), ["shared"])

    def test_a_figure_with_too_many_labels_says_it_was_not_checked(self):
        found = issues(*[text(20, 20, "x")] * 1501)
        self.assertEqual([i["code"] for i in found], ["dense"])
        self.assertIn("collisions were not looked for", found[0]["msg"])


if __name__ == "__main__":
    unittest.main()

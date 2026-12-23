"""The command line: what args.read makes of an argument list, and the one line of JSON every answer is.
Run: py -3 -m unittest discover tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, HERE)

from diagonaldiagrams import api  # noqa: E402
from diagonaldiagrams.args import COMMANDS, REMOVED, read  # noqa: E402
from diagonaldiagrams.errors import UsageError  # noqa: E402

FLOW = '{"nodes": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], "edges": [{"from": "a", "to": "b"}]}'


class Reading(unittest.TestCase):
    def test_options(self):
        a = read(["flow", "s.json", "-o", "o.html", "--auto", "--no-audit", "--style", "a.json", "--style=b.json", "--figure=Fig. 2",
                  "--theme", "ink", "--fit", "column"])
        self.assertEqual((a.cmd, a.spec, a.o, a.auto, a.no_audit, a.style, a.figure, a.theme, a.fit, a.corners, a.outline),
                         ("flow", "s.json", "o.html", True, True, ["a.json", "b.json"], "Fig. 2", "ink", "column", None, False))
        a = read(["bar", "-o", "o", "x.csv", "--ref", "-5=low", "--no-grid", "--unit", "-", "--title="])
        self.assertEqual((a.csv, a.ref, a.grid, a.markers, a.unit, a.title), ("x.csv", ["-5=low"], False, True, "-", ""))
        self.assertEqual(read(["mermaid", "-", "-o", "x"]).spec, "-")
        self.assertEqual(read(["audit", "--", "-odd.svg"]).target, "-odd.svg")
        for name in ("-s", "--string", "--spec-text"):
            self.assertEqual(read(["seq", name, "sequenceDiagram", "-o", "x"]).spec_text, "sequenceDiagram")
        self.assertEqual(read(["export", "f", "--width", "800"]).width, 800)

    def test_mistakes(self):
        for argv, msg, fix in (
                (["flwo"], "no command 'flwo'", "mean flow"),
                (["flow", "s.json"], "needs -o", "-o figure.svg"),
                (["flow", "a", "b", "-o", "o"], "got 2: a b", "[SPEC]"),
                (["flow", "--captoin", "x", "-o", "o"], "no option --captoin", "mean --caption"),
                (["flow", "--qqq", "x", "-o", "o"], "no option --qqq", "--caption"),
                (["arch", "s", "--auto", "-o", "o"], "no option --auto", "use:"),
                (["flow", "--theme", "inc", "-o", "o"], "not one of editorial", "mean ink"),
                (["flow", "s", "-o"], "-o needs a value", "-o OUT"),
                (["flow", "--caption", "-o", "o"], "--caption needs a value", "--caption TEXT"),
                (["flow", "--no-audit=1", "-o", "o"], "takes no value", "only --no-audit"),
                (["export", "f", "--width", "wide"], "not a whole number", "--width 1600"),
                (["chart", "sankey", "-o", "o"], "needs SRC", "KIND SRC -o OUT"),
                (["bar", "x.csv", "--caption", "c", "-o", "o"], "no option --caption", "")):
            with self.subTest(argv=argv), self.assertRaises(UsageError) as e:
                read(argv)
            self.assertIn(msg, e.exception.msg)
            self.assertIn(fix, e.exception.fix)

    def test_removed_commands_say_what_to_do_instead(self):
        for cmd in REMOVED:
            code, out, _ = api.run([cmd, "x"])
            self.assertEqual((code, json.loads(out)["errors"]), (2, [{"msg": f"the {cmd} command was removed", "fix": REMOVED[cmd]}]))

    def test_help(self):
        for argv in ([], ["--help"], ["help", "flow"], *([c, "--help"] for c in COMMANDS)):
            self.assertEqual(read(argv).cmd, "help")
        self.assertIn("--caption TEXT", read(["flow", "-h"]).text)
        self.assertTrue(all(c in read(["-h"]).text for c in COMMANDS))
        self.assertRegex(read(["--version"]).text, r"^diagonaldiagrams \d")


class Answers(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def path(self, name, text=None):
        path = os.path.join(self.dir, name)
        if text is not None:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        return path

    def run_cli(self, *argv):
        code, out, err = api.run(argv)
        self.assertEqual((out.count("\n"), err), (1, ""), out + err)
        return code, json.loads(out)

    def test_a_render_says_only_what_it_must(self):
        spec, svg = self.path("f.json", FLOW), self.path("f.svg")
        self.assertEqual(self.run_cli("flow", spec, "-o", svg), (0, {"ok": True, "svg": svg, "layout": ["row 1: A", "row 2: B"]}))
        self.assertTrue(all(os.path.exists(self.path("f" + ext)) for ext in (".html", ".graph.json")))
        self.assertEqual(self.run_cli("audit", svg), (0, {"ok": True}))
        self.assertEqual(self.run_cli("validate", spec), (0, {"ok": True}))
        self.assertEqual(self.run_cli("diff", svg, svg), (0, {"ok": True, "changed": "nothing"}))
        self.assertEqual(self.run_cli("export", svg, "--to", "drawio"),
                         (0, {"ok": True, "out": self.path("f.drawio"), "boxes": 2, "arrows": 1, "frames": 0}))

    def test_text_is_not_escaped(self):
        _, out, _ = api.run(["mermaid", "-s", "flowchart TD\nA[Größe] --> B", "-o", self.path("u.svg")])
        self.assertIn("Größe", out)

    def test_failures_are_json_with_a_fix(self):
        csv = self.path("d.csv", "cat,val\na,1\nb,2\n")
        for argv, code, stage in (
                (("flow", self.path("none.json"), "-o", self.path("x")), 1, "validate"),
                (("mermaid", self.path("none.mmd"), "-o", self.path("x")), 1, "render"),
                (("mermaid", "-s", "gantt", "-o", self.path("x")), 1, "validate"),
                (("export", self.path("none")), 1, "render"),
                (("flow", self.path("f.json", FLOW), "-o", self.path("x.png")), 2, "usage"),
                (("flow", "-o", self.path("x")), 2, "usage"),
                (("flow", self.path("f.json", FLOW), "-s", FLOW, "-o", self.path("x")), 2, "usage"),
                (("bar", csv, "-o", self.path("x"), "--note", "peak"), 2, "usage"),
                (("flow", self.path("f.json", FLOW), "--style", self.path("none.css"), "-o", self.path("x")), 1, "validate"),
                (("describe", "sankye"), 2, "usage"), (("audit", self.path("none.svg")), 1, None)):
            with self.subTest(argv=argv):
                got, rep = self.run_cli(*argv)
                self.assertEqual((got, rep["ok"], rep.get("stage")), (code, False, stage))
                self.assertTrue(all(e["msg"] and e["fix"] for e in rep["errors"]), rep)

    def test_a_highlight_the_data_lacks_is_said(self):
        csv = self.path("d.csv", "cat,val\na,1\nb,2\n")
        _, rep = self.run_cli("bar", csv, "-o", self.path("x"), "--highlight", "zed", "--highlight", "a")
        self.assertEqual([w["msg"] for w in rep["warnings"]], ["--highlight zed is not in d.csv, so nothing shows it"])

    def test_the_config_gives_defaults_a_flag_overrides(self):
        self.path("diagonaldiagrams.toml", '[defaults]\ntheme = "ink"\ncorners = "sharp"\n')
        spec = self.path("f.json", FLOW)

        def drawn(*flags):
            self.assertEqual(self.run_cli("flow", spec, "-o", self.path("x"), *flags)[0], 0)
            with open(self.path("x.graph.json"), encoding="utf-8") as f:
                r = json.load(f)
            return r["theme"], r["corners"]
        self.assertEqual(drawn(), ("ink", "sharp"))
        self.assertEqual(drawn("--theme", "editorial", "--corners", "rounded"), ("editorial", "rounded"))
        self.path("diagonaldiagrams.toml", '[defaults]\ntheme = "night"\n')
        self.assertIn("night", self.run_cli("flow", spec, "-o", self.path("x"))[1]["errors"][0]["msg"])

    def test_the_palette_holds_for_a_theme_file(self):
        self.path("diagonaldiagrams.toml", '[palette]\nallowed = ["#0f172a", "accent"]\n')
        spec, theme = self.path("f.json", FLOW), self.path("t.json", '{"ink": "#ff00ff"}')
        self.assertIn("#ff00ff", self.run_cli("flow", spec, "-o", self.path("x"), "--theme-file", theme)[1]["errors"][0]["msg"])
        self.path("t.json", '{"ink": "#0f172a"}')
        self.assertEqual(self.run_cli("flow", spec, "-o", self.path("x"), "--theme-file", theme)[0], 0)

    def test_a_flow_loads_none_of_what_it_does_not_use(self):
        """No argparse, no xml.etree (the verdict reads the drawing in memory), no describe or chart catalog."""
        spec = os.path.join(HERE, "tests", "golden", "inputs", "flows", "flow-11.json")
        code = ("import sys\nfrom diagonaldiagrams.cli import cli\n"
                f"sys.argv = ['diagonaldiagrams', 'flow', {spec!r}, '-o', {self.path('o.html')!r}]\n"
                "cli()\n"
                "print(sorted(m for m in ('argparse', 'shutil', 'difflib', 'tempfile', 'xml.etree.ElementTree', "
                "'diagonaldiagrams.describe', 'diagonaldiagrams.charts.catalog', 'diagonaldiagrams.plots') if m in sys.modules))")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=HERE)
        verdict, loaded = out.stdout.splitlines()
        self.assertEqual((json.loads(verdict)["ok"], loaded), (True, "[]"), out.stderr)


if __name__ == "__main__":
    unittest.main()

"""The MCP server: its tool list stays documented and short, and no message kills it or gets anything
but JSON-RPC back.
Run: py -3 -m unittest discover tests/unit"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, HERE)

from diagonaldiagrams.mcp import tools  # noqa: E402

NAMES = {"describe", "render", "validate", "audit", "export", "infer", "apply", "story", "diff"}


class McpToolDocs(unittest.TestCase):
    """Directories such as Glama score a tool on its annotations, parameter descriptions and guidance."""

    def setUp(self):
        self.tools = {t["name"]: t for t in tools()}

    def test_names_are_the_contract(self):
        self.assertEqual(set(self.tools), NAMES)

    def test_every_tool_says_what_it_does(self):
        for name, t in self.tools.items():
            with self.subTest(tool=name):
                self.assertTrue(t.get("title"))
                self.assertTrue(60 <= len(t["description"]) <= 400, len(t["description"]))

    def test_the_list_is_short(self):
        """Every model that has this server reads the whole list, whether or not it draws anything."""
        self.assertLess(len(json.dumps({"tools": tools()}, separators=(",", ":"))), 5000)

    def test_every_tool_has_annotations(self):
        for name, t in self.tools.items():
            with self.subTest(tool=name):
                a = t["annotations"]
                self.assertIsInstance(a["readOnlyHint"], bool)
                self.assertIs(a["openWorldHint"], False)
                if not a["readOnlyHint"]:
                    self.assertIsInstance(a["idempotentHint"], bool)
                    self.assertIsInstance(a["destructiveHint"], bool)

    def test_tools_that_only_read_say_so(self):
        for name in ("describe", "validate", "audit", "infer", "diff"):
            self.assertTrue(self.tools[name]["annotations"]["readOnlyHint"], name)
        for name in ("render", "export", "apply", "story"):
            self.assertFalse(self.tools[name]["annotations"]["readOnlyHint"], name)

    def test_apply_edits_in_place_so_it_is_destructive(self):
        self.assertTrue(self.tools["apply"]["annotations"]["destructiveHint"])

    def test_every_parameter_has_a_description(self):
        for name, t in self.tools.items():
            props = t["inputSchema"]["properties"]
            for p, spec in props.items():
                with self.subTest(tool=name, param=p):
                    self.assertTrue(spec.get("description"))
            for r in t["inputSchema"].get("required", []):
                self.assertIn(r, props, f"{name} requires {r}, which is not a property")

    def test_export_choices_match_the_command(self):
        props = self.tools["export"]["inputSchema"]["properties"]
        self.assertEqual(set(props["to"]["enum"]), {"png", "pdf", "svg", "drawio", "excalidraw"})
        for fmt in props["to"]["enum"]:
            self.assertIn(fmt, self.tools["export"]["description"])


class Server(unittest.TestCase):
    """One server process for each group of messages, all on its stdin."""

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

    def serve(self, *lines, flags=()):
        """The replies, after checking that the server answered a last ping and wrote only JSON-RPC."""
        text = "\n".join(line if isinstance(line, str) else json.dumps(line) for line in [*lines, {"id": "last", "method": "ping"}])
        p = subprocess.run([sys.executable, "-m", "diagonaldiagrams", "mcp", *flags], input=text.encode("utf-8"),
                           capture_output=True, cwd=HERE)
        self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace"))
        replies = [json.loads(line) for line in p.stdout.decode("utf-8").splitlines()]
        self.assertTrue(all(r["jsonrpc"] == "2.0" for r in replies))
        self.assertEqual(replies.pop(), {"jsonrpc": "2.0", "id": "last", "result": {}})
        return replies

    def call(self, *calls, flags=()):
        """[(isError, the JSON in the result), ...] for calls given as (tool, arguments)."""
        replies = self.serve(*({"id": k, "method": "tools/call", "params": {"name": n, "arguments": a}}
                               for k, (n, a) in enumerate(calls)), flags=flags)
        self.assertEqual([r["id"] for r in replies], list(range(len(calls))))
        return [(r["result"].get("isError", False), json.loads(r["result"]["content"][0]["text"])) for r in replies]

    def test_the_protocol(self):
        got = self.serve({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
                         {"method": "notifications/initialized"}, "", "not json", [{"id": 2, "method": "ping"}], "7",
                         {"id": 3, "method": "no/such"}, {"id": 4, "method": 5}, {"id": 5, "method": "tools/call", "params": [1]},
                         {"id": 6, "result": {}}, "[" * 100000, {"id": 7, "method": "tools/list"})
        self.assertEqual(got[0]["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual([(r["id"], r["error"]["code"]) for r in got[1:-1]],
                         [(None, -32700), (None, -32600), (None, -32600), (3, -32601), (4, -32600), (5, -32602), (None, -32700)])
        self.assertEqual(len(got[-1]["result"]["tools"]), len(NAMES))

    def test_bad_arguments_get_a_fix(self):
        spec = {"nodes": [{"id": "a"}]}
        calls = [("nope", {}), ("render", "flow"), ("render", {}), ("render", {"type": 5}), ("render", {"type": "flow"}),
                 ("render", {"type": "flow", "spec": "x"}), ("render", {"type": "flow", "spec": spec, "data": "x"}),
                 ("render", {"type": "flow", "spec": spec, "out": 5}), ("render", {"type": "flow", "spec": spec, "options": "x"}),
                 ("render", {"type": "flow", "spec": spec, "optoins": {}}),
                 ("render", {"type": "flow", "spec": spec, "options": {"titel": "x"}, "out": self.path("t")}),
                 ("render", {"type": "flow", "spec": spec, "out": self.path("f.txt", "") + "/x/f.svg"}),
                 ("render", {"type": "flow", "path": "-"}),
                 ("render", {"type": "bar", "data": "a,b\nx,1", "options": {"title": {"a": 1}}, "out": self.path("b")}),
                 ("export", {"path": "x", "to": "bmp"}), ("audit", {}), ("audit", {"path": self.path("none.svg")}), ("diff", {"old": "a"}),
                 ("apply", {"spec": self.path("none/s.json"), "patch": []}),
                 ("story", {"story": self.path("none.json"), "out": self.path("s")})]
        for sent, (failed, rep) in zip(calls, self.call(*calls)):
            with self.subTest(sent):
                self.assertEqual((failed, rep["ok"]), (True, False))
                self.assertTrue(rep["errors"][0]["msg"] and rep["errors"][0]["fix"], rep)

    def test_drawing(self):
        svg = self.path("Größe.svg")
        (_, drew), (_, checked), (_, exported) = self.call(
            ("render", {"type": "mermaid", "data": "flowchart TD\nA[Größe] --> B", "out": svg}), ("audit", {"target": svg}),
            ("export", {"path": svg, "to": "excalidraw"}))
        self.assertEqual(drew, {"ok": True, "svg": svg, "layout": ["row 1: Größe", "row 2: B"]})
        self.assertEqual((checked, exported["ok"]), ({"ok": True}, True))
        scene = {"nodes": [{"id": "a", "name": "A"}], "edges": []}
        bars, places = "a,b\nx,1\ny,2", "n,la,lo\nx,1,2"
        got = self.call(("render", {"type": "flow", "scene": scene, "out": self.path("s.svg")}),
                        ("render", {"type": "flow", "spec": json.dumps(scene), "out": self.path("t.svg"),
                                    "options": {"style": {"rules": {"node": {"fill": "#eee"}}}}}),
                        ("render", {"type": "bar", "data": bars, "out": self.path("b.svg"),
                                    "options": {"cat": "a", "val": "b", "title": "--x", "grid": False}}),
                        ("validate", {"type": "bar", "data": bars, "options": {"cat": "a", "val": "b", "title": "T"}}),
                        ("validate", {"spec": scene}),
                        ("validate", {"type": "geo", "data": places, "options": {"lat": "la", "lon": "lo"}}), flags=["--isolate"])
        self.assertEqual([rep["ok"] for _, rep in got], [True] * 6, got)

    def test_apply_leaves_other_files_alone(self):
        text = '{"compilerOptions": {"strict": true}}'
        other, listed = self.path("tsconfig.json", text), self.path("l.json", "[1]")
        spec = self.path("s.json", '{"nodes": [{"id": "a", "name": "A"}], "edges": []}')
        rename = [{"op": "text", "id": "a", "name": "New"}]
        got = self.call(("apply", {"spec": other, "patch": rename}), ("apply", {"spec": listed, "patch": rename}),
                        ("apply", {"spec": spec, "patch": []}),
                        ("apply", {"spec": spec, "patch": [{"op": "text", "id": "zz", "name": "New"}]}),
                        ("apply", {"spec": spec, "patch": rename}))
        self.assertEqual([rep["ok"] for _, rep in got], [False] * 4 + [True])
        for path, want in ((other, text), (listed, "[1]")):
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), want)
        with open(spec, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["nodes"][0]["name"], "New")

    def test_a_stray_print_stays_off_stdout(self):
        from diagonaldiagrams import mcp
        saved = sys.stdin, sys.stdout, sys.stderr, mcp.run
        out, err = io.StringIO(), io.StringIO()
        try:
            sys.stdin = io.StringIO(json.dumps({"id": 1, "method": "tools/call", "params": {"name": "describe", "arguments": {}}}) + "\n")
            sys.stdout, sys.stderr = out, err
            mcp.run = lambda argv: print("stray") or (0, "{}", "")
            mcp.do_mcp(type("Args", (), {"isolate": False}))
        finally:
            sys.stdin, sys.stdout, sys.stderr, mcp.run = saved
        self.assertEqual((json.loads(out.getvalue())["id"], err.getvalue()), (1, "stray\n"))


if __name__ == "__main__":
    unittest.main()

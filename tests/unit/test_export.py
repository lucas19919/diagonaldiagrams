"""Export: PNG and PDF through a headless browser (export._raster_svg), and what the draw.io and
Excalidraw files hold. Run: py -3 -m unittest discover tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from diagonaldiagrams import api, export  # noqa: E402

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 30"><rect width="40" height="30"/></svg>'
REFUSED = ("FATAL:sandbox/linux/suid/client/setuid_sandbox_host.cc:172] The SUID sandbox helper binary was found, "
           "but is not configured correctly.")


def browser(calls, refuse=True):
    """A stand-in for subprocess.run: a browser that cannot start its sandbox unless told not to use one."""
    def run(cmd, **kw):
        calls.append(cmd)
        if refuse and "--no-sandbox" not in cmd:
            return subprocess.CompletedProcess(cmd, -6, "", REFUSED)
        shot = next(a.split("=", 1)[1] for a in cmd if a.startswith("--screenshot="))
        with open(shot, "wb") as f:
            f.write(b"\x89PNG" + b"\0" * 600)
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return run


class Sandbox(unittest.TestCase):
    def raster(self, platform, refuse=True):
        calls, clock = [], [0.0]  # a clock of its own: the wait for a late file passes at once
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(sys.modules, {"cairosvg": None}), \
                mock.patch.object(export, "_browser", return_value="/usr/bin/microsoft-edge"), \
                mock.patch("subprocess.run", browser(calls, refuse)), mock.patch("sys.platform", platform), \
                mock.patch("time.time", lambda: clock[0]), mock.patch("time.sleep", lambda s: clock.__setitem__(0, clock[0] + s)):
            how, why = export._raster_svg(SVG, os.path.join(d, "a.png"), "png", 40)
        return how, why, calls

    def test_a_browser_that_cannot_start_its_sandbox_runs_once_more_without_it(self):
        how, why, calls = self.raster("linux")
        self.assertEqual((how, why), ("browser", ""))
        self.assertEqual(["--no-sandbox" in c for c in calls], [False, True])

    def test_a_browser_that_starts_keeps_its_sandbox(self):
        how, _, calls = self.raster("linux", refuse=False)
        self.assertEqual((how, len(calls), "--no-sandbox" in calls[0]), ("browser", 1, False))

    def test_windows_never_drops_the_sandbox(self):
        how, why, calls = self.raster("win32")
        self.assertEqual((how, len(calls)), (None, 1))
        self.assertIn("sandbox", why)


class Editable(unittest.TestCase):
    """Nothing a diagram says is missing from its draw.io or Excalidraw copy."""

    def export(self, text, to, kind="mermaid", **kw):
        """(the answer, the file's text) of a figure drawn from Mermaid text or a chart's file."""
        with tempfile.TemporaryDirectory() as d:
            svg = os.path.join(d, "f.svg")
            drew = api.render(kind, out=svg, **({"data": text} if text else kw))
            self.assertTrue(drew["ok"], drew)
            code, out, err = api.run(["export", svg, "--to", to])
            self.assertEqual((code, err), (0, ""), out)
            with open(os.path.join(d, "f." + to), encoding="utf-8") as f:
                return json.loads(out), f.read()

    def holds(self, mermaid, words, arrows):
        said, text = self.export(mermaid, "drawio")
        values = " | ".join(c.get("value") or "" for c in ET.fromstring(text).iter("mxCell"))
        drawn = [c for c in ET.fromstring(text).iter("mxCell") if c.get("edge") and not c.get("id").startswith("line:")]
        self.assertEqual((said["arrows"], len(drawn)), (arrows, arrows))
        self.assertTrue(all(c.get("source") or c.find("*/mxPoint[@as='sourcePoint']") is not None for c in drawn))
        said, text = self.export(mermaid, "excalidraw")
        els = json.loads(text)["elements"]
        texts = " | ".join(e["text"] for e in els if e["type"] == "text")
        self.assertEqual(sum(e["type"] == "arrow" for e in els), arrows)
        for word in words:
            self.assertIn(word, values)
            self.assertIn(word, texts)

    def test_a_sequence_keeps_its_messages(self):
        self.holds("sequenceDiagram\ntitle: Pay\nactor U as User\nU->>A: POST /pay\nA->>A: check\nA-->>U: 200 OK",
                   ["Pay", "User", "USER", "POST /pay", "check", "200 OK"], 3)

    def test_a_schema_keeps_its_columns(self):
        self.holds("erDiagram\nUSER {\nint id PK\nvarchar(20) email\n}\nUSER ||--o{ POST : writes\nPOST {\nint user_id FK\n}",
                   ["USER", "PK  id  int", "email  varchar(20)", "FK  user_id  int", "1:N writes"], 1)

    def test_text_that_looks_like_markup_stays_text(self):
        _, text = self.export('flowchart TD\nA["List<T>"] --> B', "drawio")
        self.assertIn("<b>List&lt;T&gt;</b>", [c.get("value") for c in ET.fromstring(text).iter("mxCell")])

    def test_an_isometric_figure_is_flat_in_an_editor(self):
        flow = "flowchart TD\nA[One] --> B[Two] --> C[Three]"
        _, flat = self.export(flow, "drawio")
        _, iso = self.export("---\nview: iso\n---\n" + flow, "drawio")
        self.assertEqual(iso, flat)

    def test_what_a_chart_loses_is_said(self):
        lanes = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "golden", "inputs", "charts", "swim.json")
        said, _ = self.export(None, "drawio", kind="swim", path=lanes)
        self.assertIn("Review", said["warnings"][0]["msg"])


if __name__ == "__main__":
    unittest.main()

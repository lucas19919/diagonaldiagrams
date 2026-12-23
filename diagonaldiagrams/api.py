"""The engine from Python, in this process.

    import diagonaldiagrams as dd
    verdict = dd.render("flow", spec={"nodes": [...], "edges": [...]}, out="out/flow.html")
    code, stdout, stderr = dd.run(["describe", "flow"])

run() runs any command line as the `diagonaldiagrams` command would and captures what it prints.
tool_argv() turns an MCP tool call into that command line.
"""
import contextlib
import io
import json
import os
import tempfile

from ._lazy import lazy
from ._output import out_base
from .args import COMMANDS
from .errors import UsageError

_mermaid_kind = lazy("diagonaldiagrams.mermaid", "_mermaid_kind")


def run(argv):
    """Run one command in this process. Returns (exit code, stdout, stderr), as a subprocess would."""
    from .cli import cli
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            cli([str(a) for a in argv])
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


def flags(options):
    """CLI flags from an options dict: {"x": "month", "grid": False, "highlight": ["A", "B"]}."""
    out = []
    for k, v in (options or {}).items():
        flag = "--" + str(k).lstrip("-").replace("_", "-")
        if v is True or v is False and k in ("grid", "markers"):
            out.append(flag if v else "--no-" + k)
        elif v is not None and v is not False:
            for item in v if isinstance(v, list) else [v]:
                if isinstance(item, (dict, list)):
                    raise UsageError(f"the option {k} is a JSON {'object' if isinstance(item, dict) else 'list'}", "give it as text")
                out.append(f"{flag}={item}")  # with =, so a value may start with a dash
    return out


def _path(a, *names):
    path = next((a[n] for n in names if a.get(n) is not None), None)
    if path == "-":  # the command line's stdin, which is the server's own here
        raise UsageError("a path is needed, not -", "pass the text inline")
    return path


def source(a, base=None):
    """The input as a file. Inline input is written beside the output, so export can redraw it."""
    given = [k for k in ("path", "spec", "scene", "data") if a.get(k) is not None]
    if len(given) != 1:
        raise UsageError(f"{' and '.join(given)} are given" if given else "no input is given", "pass one of: spec (a JSON object), data (text), path")
    if given == ["path"]:
        return _path(a, "path")
    if given == ["data"]:
        body = str(a["data"])
        if a.get("type") == "mermaid" or _mermaid_kind(body):
            ext = ".mmd"
        else:
            ext = (".geojson" if a.get("type") == "geo" else ".json") if body.lstrip().startswith(("{", "[")) else ".csv"
    else:
        spec = a["spec"] if given == ["spec"] else {"version": 2, **a["scene"]}
        body, ext = json.dumps(spec, indent=1), ".json"
    if base:
        dest = base + ".input" + ext
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    else:
        fd, dest = tempfile.mkstemp(prefix="diagonaldiagrams-", suffix=ext)
        os.close(fd)
    with open(dest, "w", encoding="utf-8") as f:
        f.write(body)
    return dest


def tool_argv(name, a):
    """The command line for an MCP tool call. A mistake in the call raises UsageError."""
    kind = a.get("type")
    if name == "describe":
        return ["describe", "--", *([kind] if kind else [])]
    if name == "diff":
        return ["diff", "--", _path(a, "old"), _path(a, "new")]
    if name == "story":
        return ["story", "-o=" + a["out"], "--", _path(a, "story")]
    if name == "audit":
        return ["audit", "--", _path(a, "path")]
    if name == "infer":
        return ["infer", "--", source(a)]
    if name == "export":
        return ["export", *flags({"to": a.get("to")}), *(["-o=" + a["out"]] if a.get("out") else []), "--", _path(a, "path")]
    if name == "apply":
        spec, patch = _path(a, "spec"), a["patch"]
        if not os.path.isfile(spec):
            raise UsageError(f"no file {spec}", "pass the path of the spec file to change")
        if isinstance(patch, (list, dict)):
            dest = os.path.splitext(spec)[0] + ".patch.json"  # beside the spec, like an inline style
            with open(dest, "w", encoding="utf-8") as f:
                json.dump(patch, f, indent=1)
            patch = dest
        return ["apply", "--", spec, patch]
    if name == "validate":
        reads = {flag.lstrip("-").replace("-", "_") for names in COMMANDS["validate"][1] for flag in names.split()}
        columns = {k: v for k, v in (a.get("options") or {}).items() if k in reads}  # the rest only changes how it's drawn
        return ["validate", *([f"--type={kind}"] if kind else []), *flags(columns), "--", source(a)]
    out = a.get("out") or "diagonaldiagrams-out.html"
    base = out_base(out)
    draw = [kind] if kind in COMMANDS and "-o" in COMMANDS[kind][1] and kind not in ("export", "apply", "story", "chart") else ["chart"]
    return [*draw, *flags(_style_files(a.get("options"), base)), "-o=" + out, "--", *([kind] if draw == ["chart"] else []), source(a, base)]


def _style_files(options, base):
    """An inline `style` option (a stylesheet object, or a list of them) written beside the output, so
    the command line gets the --style files it reads. Paths pass through."""
    options = dict(options or {})
    style = options.get("style")
    if style is None:
        return options
    many = isinstance(style, list)
    options["style"] = []
    for k, sheet in enumerate(style if many else [style]):
        if isinstance(sheet, dict):
            dest = base + (f".style{k + 1}.json" if many else ".style.json")
            os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
            with open(dest, "w", encoding="utf-8") as f:
                json.dump(sheet, f, indent=1)
            sheet = dest
        options["style"].append(sheet)
    return options


def render(kind, spec=None, data=None, path=None, out="diagonaldiagrams-out.html", scene=None, **options):
    """Validate, draw and audit one figure. Returns the verdict the command line prints, as a dict:
    ok, svg, layout, errors, warnings. The page and the receipt are beside the svg (.html, .graph.json).

    kind: flow, arch, seq, schema, iso, mermaid, bar, line, scatter, geo, or any `chart` kind.
    spec: a JSON-like dict; scene: a v2 scene dict whose preset is kind; data: CSV,
    GeoJSON or Mermaid text; path: a file. Pass one.
    options: the command's flags without dashes, e.g. x="month", group="product", grid=False."""
    argv = tool_argv("render", {"type": kind, "spec": spec, "scene": scene, "data": data, "path": path, "out": out,
                                "options": options})
    code, stdout, stderr = run(argv)
    try:
        return json.loads(stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "errors": [{"msg": (stdout + stderr).strip()[-2000:] or f"exit {code}"}]}

"""The MCP server: the CLI as tools over stdio."""
import json, sys

from . import __version__
from .api import run, tool_argv
from .args import FORMATS, near
from .errors import SpecError

VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


def tools():
    """The tool list the server advertises. A model reads all of it before every task, so each sentence
    is one it needs; tests/unit/test_mcp_tools.py keeps the list complete and short."""
    def text(about, **more):
        return {"type": "string", "description": about, **more}

    def tool(name, title, about, needs=(), edits=False, writes=False, **params):
        return {"name": name, "title": title, "description": about,
                "annotations": {"readOnlyHint": not (writes or edits), "openWorldHint": False,
                                **({"destructiveHint": edits, "idempotentHint": not edits} if writes or edits else {})},
                "inputSchema": {"type": "object", "properties": params, **({"required": list(needs)} if needs else {})}}
    kind = text("mermaid, flow, arch, seq, schema, iso (3D layers), bar, line, scatter, geo, or a chart kind describe lists")
    figure = {"spec": {"type": "object", "description": "The figure as JSON, as describe shows. Pass one of spec, data, path"},
              "data": text("Mermaid, CSV or GeoJSON text"), "path": text("A file with the spec or data"),
              "options": {"type": "object", "description": 'Flags without dashes: {"x": "month", "y": "users", "title": "...", "highlight": ["EU"]}. '
                                                           'Any figure takes "theme", "accent", "font" and "fit" (slide, page, column). '
                                                           'Diagrams take "view" (iso: 3D blocks) and "style", charts "text-scale": 1.3'}}
    drawing = "Path of a .svg or .html"
    return [
        tool("describe", "Describe a figure kind", "Shows how to write a kind's spec: its fields, rules and an example. Without a type, lists "
             "the kinds. Call it first when you don't know the shape.", type=text("A kind, or style, or story")),
        tool("render", "Draw and check a figure", "Draws a figure and checks it for overlaps, clipped text and arrows through boxes. Writes OUT.svg "
             "and OUT.html. Returns ok, svg and layout (what stands where). When ok is false each error has a fix: "
             "change the input, call again.", ["type"], writes=True, type=kind, out=text("Where to draw, as figures/login.svg"), **figure),
        tool("validate", "Check a spec", "Checks a spec or data without drawing. render does this too, so use it only while shaping a large spec.",
             [], type=text("As in render; a spec says its own"), **{k: dict(v, description="As in render") for k, v in figure.items()}),
        tool("audit", "Check a drawing", "Checks any SVG for text over text, text outside its box, arrows through boxes and low contrast. "
             "render checks its own; use this on others.", ["path"], path=text(drawing)),
        tool("export", "Export a figure", "Redraws a rendered figure as png, pdf, svg, drawio or excalidraw, from the .graph.json beside it. "
             "png and pdf need Edge, Chrome or cairosvg.", ["path"], writes=True, path=text("The figure's .svg"), to=text("The format (png)", enum=list(FORMATS)),
             out=text("Where to write it")),
        tool("apply", "Edit a spec", "Changes a spec file in place, so you need not write it all again. Then render it to the same out: "
             "changed says what moved.", ["spec", "patch"], edits=True, spec=text("Path of the JSON spec"),
             patch={"description": 'A list of operations: [{"op": "text", "id": "api", "name": "API gateway"}]. Others: place, order, style, '
                                   "add, remove, move-to-group"}),
        tool("diff", "Compare two drawings", "Says what was added, removed, renamed or moved between two drawings of a figure.",
             ["old", "new"], old=text(drawing), new=text(drawing)),
        tool("story", "Animate a figure", "Makes an HTML page that moves between views of one figure. describe story shows the file.", ["story", "out"], writes=True, story=text("Path of the story, JSON"), out=text("The .html to write")),
        tool("infer", "Suggest a scatter", "Suggests a scatter's columns and labels from a CSV, to edit and pass to render.",
             data=text("CSV text"), path=text("A CSV file")),
    ]


# Arguments a tool takes without listing them: {name: the listed one it stands for}
ALSO = {"target": "path", "scene": "spec"}
TYPES = {"string": str, "object": dict}


def _checked(tool, a):
    """The call's arguments, or SpecError for one that is missing, unknown or of the wrong type."""
    if a is None:
        a = {}
    if not isinstance(a, dict):
        raise SpecError(f"arguments is a JSON {type(a).__name__}, not an object", 'write "arguments": {...}')
    schema = tool["inputSchema"]
    props, out = schema["properties"], {}
    for k, v in a.items():
        known = k if k in props else ALSO.get(k) if ALSO.get(k) in props else None
        if known is None:
            raise SpecError(f"{tool['name']} has no argument {k}", near(k, props) or f"use: {', '.join(props)}")
        want = props[known].get("type")
        if v is None:
            continue
        if want == "object" and k != "options" and isinstance(v, str):  # a spec sent as JSON text
            try:
                v = json.loads(v)
            except ValueError as e:
                raise SpecError(f"{k} is text that isn't JSON: {e}", "pass a JSON object, or Mermaid and CSV text as data") from None
        if want and not isinstance(v, TYPES[want]):
            raise SpecError(f"{k} is a JSON {type(v).__name__}, not {'text' if want == 'string' else 'an object'}", props[known]["description"])
        words = props[known].get("enum")
        if words and v not in words:
            raise SpecError(f"{k} is '{v}'", near(v, words) or f"use one of: {', '.join(words)}")
        out["scene" if k == "scene" else known] = v
    for k in schema.get("required", []):
        if k not in out:
            raise SpecError(f"{tool['name']} needs {k}", props[k]["description"])
    return out


def _result(text, failed=False):
    return {"content": [{"type": "text", "text": text}], **({"isError": True} if failed else {})}


def _call(listed, params, isolate):
    """A tools/call's result. What goes wrong in it is the result's text, with a fix, never an exception."""
    name = params.get("name")
    try:
        if name not in listed:
            raise SpecError(f"no tool '{name}'", f"use one of: {', '.join(listed)}")
        argv = tool_argv(name, _checked(listed[name], params.get("arguments")))
        code, out, err = _isolated(argv) if isolate else run(argv)
        return _result((out or err).strip(), bool(code))
    except SpecError as e:
        issue = {"msg": e.msg, "fix": e.fix}
    except OSError as e:
        issue = {"msg": f"{e.strerror or e}: {e.filename or ''}".rstrip(": "), "fix": "check the path"}
    except Exception as e:  # a bug, or an input nested past Python's limit: the server stays up
        issue = {"msg": f"{name} failed: {type(e).__name__}: {e}", "fix": "check the arguments; if they are right, this is a bug worth reporting"}
    return _result(json.dumps({"ok": False, "errors": [issue]}, ensure_ascii=False), True)


def _isolated(argv):
    import subprocess
    from ._proc import _self_cmd
    me, env = _self_cmd()
    try:
        p = subprocess.run(me + argv, capture_output=True, text=True, env=env, encoding="utf-8", errors="replace", timeout=180,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise SpecError("the call took over 180 s", "draw a smaller figure") from None
    return p.returncode, p.stdout, p.stderr


def _answer(m, listed, isolate):
    """The reply to one message, or None for a notification."""
    if not isinstance(m, dict) or not isinstance(m.get("method"), str):
        if isinstance(m, dict) and ("result" in m or "error" in m):
            return None  # a reply to something this server never asked
        return {"id": m.get("id") if isinstance(m, dict) else None, "error": {"code": -32600, "message": "not a JSON-RPC request object"}}
    if "id" not in m:
        return None
    method, params = m["method"], m.get("params")
    params = {} if params is None else params
    if not isinstance(params, dict):
        return {"id": m["id"], "error": {"code": -32602, "message": "params must be an object"}}
    if method == "initialize":
        want = params.get("protocolVersion")
        result = {"protocolVersion": want if want in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                  "serverInfo": {"name": "diagonaldiagrams", "version": __version__}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": list(listed.values())}
    elif method == "tools/call":
        result = _call(listed, params, isolate)
    else:
        return {"id": m["id"], "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"id": m["id"], "result": result}


def do_mcp(args):
    """Newline-delimited JSON-RPC on stdin and stdout. Each call runs in this process (api.run); --isolate
    runs each in its own, for at most 180 s."""
    said, sys.stdout = sys.stdout, sys.stderr  # only replies reach stdout: a stray print goes to stderr
    for stream in (sys.stdin, said):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    listed = {t["name"]: t for t in tools()}
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            reply = _answer(json.loads(line), listed, args.isolate)
        except (ValueError, RecursionError):
            reply = {"id": None, "error": {"code": -32700, "message": "parse error"}}
        if reply is not None:
            said.write(json.dumps({"jsonrpc": "2.0", **reply}, ensure_ascii=False, separators=(",", ":")) + "\n")
            said.flush()
    return 0

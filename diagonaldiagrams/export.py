"""export: redraw from a receipt as PNG, PDF, SVG, draw.io or Excalidraw."""
import html, json, os, sys

from ._issues import _SPEC_KEYS
from ._lazy import lazy
from ._output import LAYOUTS, _RECEIPT_PATHS, _receipt_inputs, emit
from ._text import _text_w
from ._theme import get_theme, set_colors
from .errors import SpecError
from .figures import DATA, draw_data, draw_diagram, with_flags

load_spec = lazy("diagonaldiagrams.mermaid", "load_spec")


def _browser():
    import shutil
    for name in ("msedge", "microsoft-edge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _page(svg, w, h):
    """The HTML page a browser draws the SVG from: w x h CSS pixels, nothing else on it."""
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
            f"html,body{{margin:0;padding:0;width:{w}px;height:{h}px;overflow:hidden;background:#fff}}"
            "svg{display:block;width:100%;height:100%}</style></head><body>"
            + svg + "</body></html>")


def _sandbox_refused(out):
    """Whether a headless browser's output says it could not start its sandbox, as on Linux CI
    runners, in containers and as root. It is then run once more with --no-sandbox; it only ever
    loads a local page the engine wrote from its own SVG."""
    return not sys.platform.startswith("win") and "sandbox" in (out or "").lower()


def _raster_svg(svg, dest, kind, width_hint, scale=2):
    """Write a PNG or PDF of the SVG. Cairo if it imports, otherwise Edge or Chrome headless.
    scale is the browser's pixels per SVG unit (cairo takes width_hint as the width).
    Returns (how, why): how is "cairosvg" or "browser", or None with why it failed."""
    import re, shutil, subprocess, tempfile
    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    w = max(1, int(round(float(m.group(1))))) if m else int(width_hint)
    h = max(1, int(round(float(m.group(2))))) if m else int(width_hint * 0.75)
    shown = re.match(r'<svg[^>]* width="(\d+)"', svg)
    if m and shown:  # a chart with --text-scale is shown larger than its canvas
        w, h = int(shown.group(1)), max(1, round(h * int(shown.group(1)) / w))
    try:
        import cairosvg
        kw = {"write_to": dest, "output_width": width_hint} if kind == "png" else {"write_to": dest}
        getattr(cairosvg, f"svg2{kind}")(bytestring=svg.encode("utf-8"), **kw)
        return "cairosvg", ""
    except (ImportError, OSError):
        pass
    browser = _browser()
    if not browser:
        return None, "no Edge, Chrome, or cairosvg on this machine"
    folder = tempfile.mkdtemp(prefix="graph-raster-")
    page = os.path.join(folder, "fig.html")
    with open(page, "w", encoding="utf-8") as f:
        f.write(_page(svg, w, h))
    url = "file:///" + os.path.abspath(page).replace("\\", "/")
    dest_abs = os.path.abspath(dest)
    import time
    for flags in ([], ["--no-sandbox"]):  # the second only when the browser could not start its sandbox
        profile = os.path.join(folder, "profile" + "".join(flags))
        if kind == "pdf":
            cmd = [browser, "--headless=new", "--disable-gpu", *flags, f"--user-data-dir={profile}",
                   "--no-pdf-header-footer", f"--print-to-pdf={dest_abs}", url]
        else:
            cmd = [browser, "--headless=new", "--disable-gpu", *flags, "--hide-scrollbars",
                   f"--force-device-scale-factor={scale}", f"--user-data-dir={profile}",
                   f"--window-size={w},{h}", f"--screenshot={dest_abs}", url]
        if os.path.exists(dest_abs):
            os.remove(dest_abs)
        try:
            p = subprocess.run(cmd, timeout=90, capture_output=True, text=True, errors="replace")
        except (subprocess.TimeoutExpired, OSError) as e:
            shutil.rmtree(folder, ignore_errors=True)
            return None, f"{os.path.basename(browser)} did not finish: {e}"
        if not flags and p.returncode != 0 and _sandbox_refused((p.stderr or "") + (p.stdout or "")):
            continue
        # Edge and Chrome on Windows can hand the job to a running browser and exit at once.
        # The file lands a second or two later, so wait for it before the page is deleted.
        last, deadline = -1, time.time() + 30
        while time.time() < deadline:
            size = os.path.getsize(dest_abs) if os.path.isfile(dest_abs) else -1
            if size > 400 and size == last:
                break
            last = size
            time.sleep(0.4)
        break
    shutil.rmtree(folder, ignore_errors=True)
    if os.path.isfile(dest_abs) and os.path.getsize(dest_abs) > 400:
        return "browser", ""
    tail = ((p.stderr or "") + (p.stdout or "")).strip().splitlines()[-2:]
    return None, (f"{browser} ran (exit {p.returncode}) but wrote no {kind}"
                  + (f": {' / '.join(tail)}" if tail else ""))


def _model(svg, spec):
    """What the editable exports draw: the figure's boxes, arrows and frames read back from its SVG
    (outline.svg_model), with the words the boxes hold from its spec. A sequence's messages are arrows that
    aren't tied to a box ("free"), across its lifelines; a table's columns are its "rows"."""
    from .outline import read_figure, svg_model
    m = svg_model(read_figure(svg))
    m["frames"].sort(key=lambda f: -f["w"] * f["h"])  # a frame inside another is drawn over it
    said = {str(n.get("id")): n for key in ("nodes", "actors", "tables") for n in spec.get(key) or []}
    for n in m["nodes"]:
        own = said.get(n["id"], {})
        n["over"], n["under"] = str(own.get("tag") or ""), str(own.get("sub") or "")
        n["rows"] = ["  ".join([*(k.upper() for k in ("pk", "fk") if c.get(k)), str(c.get("name")), str(c.get("type") or "")]).strip()
                     for c in own.get("columns") or []]
    ends = [y for e in m["messages"] for _, y in e["points"]]
    m["lines"] = [(n["x"] + n["w"] / 2, n["y"] + n["h"], max(ends) + 24) for n in m["nodes"]] if ends else []
    m["edges"] += [dict(e, free=True) for e in m.pop("messages")]
    m["texts"] = []
    top = min((b["y"] for b in m["nodes"] + m["frames"]), default=0)
    for text, size, y in ((spec.get("title"), 18, top - 40), (spec.get("sub"), 13, top - 18)):
        if text:
            m["texts"].append((min(b["x"] for b in m["nodes"]), y, size, str(text)))
    if spec.get("caption"):
        low = max([b["y"] + b["h"] for b in m["nodes"] + m["frames"]] + [y for *_, y in m["lines"]])
        m["texts"].append((min(b["x"] for b in m["nodes"]), low + 24, 13, str(spec["caption"])))
    return m


def _table_name(n):
    return n["label"] + (f" ({n['over']})" if n["over"] else "")


def _cell_ids(model):
    """Export ids from the figure's own ids: node:ID, edge:FROM->TO:LABEL, group:ID. The same
    element keeps its cell across exports of an edited spec."""
    return ({n["id"]: f"node:{n['id']}" for n in model["nodes"]},
            [f"edge:{e['id']}" for e in model["edges"]],
            [f"group:{f['id']}" for f in model["frames"]])


def _to_drawio(model, title=""):
    """draw.io (diagrams.net) file: boxes and frames keep their place, arrows keep their bends and stay
    attached to their boxes, so dragging a box drags its arrows."""
    def a(v):
        return html.escape(str(v), quote=True)

    def cell(cid, value, style, x, y, w, h, parent="1"):  # values are HTML (html=1), so text is escaped twice
        return (f'<mxCell id="{a(cid)}" value="{a(value)}" style="{style}html=1;" vertex="1" parent="{a(parent)}">'
                f'<mxGeometry x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" as="geometry"/></mxCell>')

    def point(xy, name=""):
        return f'<mxPoint x="{xy[0]:.0f}" y="{xy[1]:.0f}"' + (f' as="{name}"' if name else "") + "/>"
    ids, edge_ids, frame_ids = _cell_ids(model)
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    for k, f in enumerate(model["frames"]):
        cells.append(cell(frame_ids[k], html.escape(f["label"].upper()),
                          "rounded=1;arcSize=6;dashed=1;fillColor=#eeeeee;strokeColor=#888888;verticalAlign=top;align=left;"
                          "spacingLeft=10;fontSize=10;fontStyle=1;fontColor=#4f5d75;", f["x"], f["y"], f["w"], f["h"]))
    for k, (x, y0, y1) in enumerate(model["lines"]):
        cells.append(f'<mxCell id="line:{k}" style="endArrow=none;dashed=1;strokeColor=#7d8699;" edge="1" parent="1">'
                     f'<mxGeometry relative="1" as="geometry">{point((x, y0), "sourcePoint")}{point((x, y1), "targetPoint")}</mxGeometry></mxCell>')
    for n in model["nodes"]:
        cid = ids[n["id"]]
        if n["rows"]:  # a table: its name in the header, a cell a column under it
            cells.append(cell(cid, html.escape(_table_name(n)), f"swimlane;startSize=36;fillColor=#f3f4f6;swimlaneFillColor=#ffffff;"
                                                            f"strokeColor={n['stroke']};fontStyle=1;", n["x"], n["y"], n["w"], n["h"]))
            cells += [cell(f"{cid}:{k}", html.escape(row), "text;align=left;verticalAlign=middle;spacingLeft=10;fontSize=11;",
                           0, 43 + 24 * k, n["w"], 24, cid) for k, row in enumerate(n["rows"])]
            continue
        shape = {"diamond": "rhombus;", "oval": "rounded=1;arcSize=40;"}.get(n["shape"], "rounded=1;arcSize=8;")
        label = "<b>" + html.escape(n["label"]) + "</b>"
        if n["over"]:
            label = f'<font style="font-size:9px">{html.escape(n["over"].upper())}</font><br>' + label
        if n["under"]:
            label += f'<br><font style="font-size:10px">{html.escape(n["under"])}</font>'
        cells.append(cell(cid, label, f"{shape}whiteSpace=wrap;fillColor=#ffffff;strokeColor={n['stroke']};", n["x"], n["y"], n["w"], n["h"]))
    heads = {"end": "endArrow=block;endFill=1;", "none": "endArrow=none;", "both": "startArrow=block;startFill=1;endArrow=block;endFill=1;"}
    for k, e in enumerate(model["edges"]):
        free = e.get("free")
        style = (("verticalAlign=bottom;" if free else "edgeStyle=orthogonalEdgeStyle;rounded=1;") + heads[e.get("arrow", "end")]
                 + f"strokeColor={e['stroke']};" + ("dashed=1;" if e["dashed"] else ""))
        ends = "" if free else f' source="{a(ids[e["from"]])}" target="{a(ids[e["to"]])}"'
        at = point(e["points"][0], "sourcePoint") + point(e["points"][-1], "targetPoint") if free else ""
        cells.append(f'<mxCell id="{a(edge_ids[k])}" value="{a(html.escape(e["label"] or ""))}" style="{style}html=1;" edge="1" parent="1"{ends}>'
                     f'<mxGeometry relative="1" as="geometry">{at}<Array as="points">{"".join(map(point, e["points"][1:-1]))}</Array></mxGeometry></mxCell>')
    for k, (x, y, size, text) in enumerate(model["texts"]):
        cells.append(cell(f"text:{k}", html.escape(text), f"text;align=left;verticalAlign=middle;fontSize={size};" + ("fontStyle=1;" if size > 13 else ""),
                          x, y - size, _text_w(text, size) + 20, size * 2))
    return ('<mxfile host="diagonaldiagrams"><diagram id="d1" name="' + a(title or "Page-1") + '">'
            '<mxGraphModel grid="1" gridSize="10" guides="1" connect="1" arrows="1" page="0"><root>'
            + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>\n")


def _to_excalidraw(model):
    """Excalidraw scene: shapes with their text bound inside, arrows bound to the shapes they join."""
    import zlib
    ids, edge_ids, frame_ids = _cell_ids(model)
    els = []

    def seed(eid, salt=""):  # from the id, so an unchanged element exports unchanged
        return zlib.crc32((eid + salt).encode("utf-8")) % (2 ** 31 - 1) + 1

    def base(eid, kind, x, y, w, h, **kw):
        return {"id": eid, "type": kind, "x": x, "y": y, "width": w, "height": h, "angle": 0,
                "strokeColor": "#2d3142", "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 1,
                "strokeStyle": "solid", "roughness": 0, "opacity": 100, "groupIds": [], "frameId": None,
                "roundness": None, "seed": seed(eid), "version": 1, "versionNonce": seed(eid, "#nonce"),
                "isDeleted": False, "boundElements": [], "updated": 1, "link": None, "locked": False, **kw}

    def text(eid, label, cx, cy, size, container=None, align="center", **kw):
        """Text centered on cx, or starting there with align left."""
        lines = label.split("\n")
        w, h = max(_text_w(line, size) for line in lines), size * 1.25 * len(lines)
        return base(eid, "text", cx - w / 2 if align == "center" else cx, cy - h / 2, w, h, text=label, originalText=label,
                    fontSize=size, fontFamily=2, textAlign=align, verticalAlign="middle", containerId=container, lineHeight=1.25, **kw)

    def line(eid, kind, points, **kw):
        (x0, y0), xs, ys = points[0], [x for x, _ in points], [y for _, y in points]
        return base(eid, kind, x0, y0, max(xs) - min(xs), max(ys) - min(ys), points=[[x - x0, y - y0] for x, y in points], **kw)
    for k, f in enumerate(model["frames"]):
        els.append(base(frame_ids[k], "rectangle", f["x"], f["y"], f["w"], f["h"], strokeStyle="dashed",
                        backgroundColor="#eeeeee", strokeColor="#888888", roundness={"type": 3}))
        els.append(text(frame_ids[k] + ":text", f["label"].upper(), f["x"] + 12, f["y"] + 14, 12, align="left"))
    for k, (x, y0, y1) in enumerate(model["lines"]):
        els.append(line(f"line:{k}", "line", [(x, y0), (x, y1)], strokeStyle="dashed", strokeColor="#7d8699"))
    for n in model["nodes"]:
        sid = ids[n["id"]]
        tid = sid + ":text"
        look = {"backgroundColor": "#ffffff", "strokeColor": n["stroke"], **({} if n["shape"] == "diamond" else {"roundness": {"type": 3}})}
        kind = "diamond" if n["shape"] == "diamond" else "rectangle"
        if n["rows"]:  # a table: a group, so it moves as one
            group = {"groupIds": [sid + ":table"]}
            els.append(base(sid, kind, n["x"], n["y"], n["w"], n["h"], **look, **group))
            els.append(text(tid, _table_name(n), n["x"] + 12, n["y"] + 18, 16, align="left", **group))
            els.append(line(sid + ":rule", "line", [(n["x"], n["y"] + 36), (n["x"] + n["w"], n["y"] + 36)], strokeColor=n["stroke"], **group))
            els += [text(f"{sid}:{k}", row, n["x"] + 12, n["y"] + 55 + 24 * k, 12, align="left", **group) for k, row in enumerate(n["rows"])]
            continue
        els.append(base(sid, kind, n["x"], n["y"], n["w"], n["h"], boundElements=[{"type": "text", "id": tid}], **look))
        words = "\n".join(w for w in (n["over"].upper(), n["label"], n["under"]) if w)
        els.append(text(tid, words, n["x"] + n["w"] / 2, n["y"] + n["h"] / 2, 16 if words == n["label"] else 13, sid))
    shapes = {e["id"]: e for e in els}
    for k, e in enumerate(model["edges"]):
        aid, head = edge_ids[k], e.get("arrow", "end")
        ties = {} if e.get("free") else {name: {"elementId": ids[e[end]], "focus": 0, "gap": 2}
                                         for name, end in (("startBinding", "from"), ("endBinding", "to"))}
        els.append(line(aid, "arrow", e["points"], strokeColor=e["stroke"], strokeStyle="dashed" if e["dashed"] else "solid",
                        startArrowhead="arrow" if head == "both" else None, endArrowhead=None if head == "none" else "arrow",
                        roundness={"type": 2} if not e.get("free") else None, elbowed=False,
                        boundElements=[{"type": "text", "id": aid + ":text"}] if e["label"] else [], **ties))
        for tie in ties.values():
            shapes[tie["elementId"]]["boundElements"].append({"type": "arrow", "id": aid})
        if e["label"]:
            (x0, y0), (x1, y1) = e["points"][0], e["points"][-1]
            mx, my = ((x0 + x1) / 2, y0 - 10) if e.get("free") else e["points"][len(e["points"]) // 2]
            els.append(text(aid + ":text", e["label"], mx, my, 12, None if e.get("free") else aid))
            if e.get("free"):
                els[-2]["boundElements"] = []
    els += [text(f"text:{k}", words, x, y, size, align="left") for k, (x, y, size, words) in enumerate(model["texts"])]
    return json.dumps({"type": "excalidraw", "version": 2, "source": "diagonaldiagrams", "elements": els,
                       "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None}, "files": {}}, indent=1)


def _left_out(svg, written):
    """The words a figure shows that its editable copy doesn't, for a chart whose drawing holds more than
    boxes and arrows."""
    import re
    shown = [html.unescape(re.sub(r"<[^>]+>", " ", t)).strip() for t in re.findall(r"<text[^>]*>(.*?)</text>", svg, re.S)]
    have = set(re.findall(r"\w+", html.unescape(html.unescape(written)).lower()))
    return list(dict.fromkeys(t for t in shown if not set(re.findall(r"\w+", t.lower())) <= have))


def _redrawn(r, layout, theme, flat=False):
    """The figure a receipt describes: (its SVG, a diagram's spec or {}). layout: a scatter's page size.
    flat: leave out the isometric view, for the editors, whose boxes are flat."""
    cmd = r.get("cmd")
    if cmd in DATA:
        return draw_data(r, theme, **(LAYOUTS[layout] if layout and cmd == "scatter" else {}))[0], {}
    if cmd not in (*_SPEC_KEYS, "iso"):
        raise SpecError(f"the receipt names no command this version draws ('{cmd}')", "draw the figure again")
    if r.get("scene"):  # the scene that was drawn
        from .inputs.v1 import scene_as_v1
        spec = scene_as_v1(dict(r["scene"], version=2), cmd)
    else:
        spec = load_spec(r["spec"], cmd)
    spec = with_flags(spec, r)
    if flat:
        spec.pop("view", None)
    return draw_diagram(cmd, spec, theme, r.get("corners") or "editorial", r.get("styles") or (), bool(r.get("auto")))[0], spec


def do_export(args):
    base = args.target
    for ext in (".graph.json", ".html", ".svg"):
        base = base.removesuffix(ext)
    rcpt = base + ".graph.json"
    if not os.path.exists(rcpt):
        raise SpecError(f"no receipt {rcpt}", "draw the figure first: export takes the .svg a render wrote, with its .graph.json beside it")
    with open(rcpt, encoding="utf-8") as f:
        r = _receipt_inputs(json.load(f), rcpt)
    # a diagram's receipt holds the scene it drew, so its spec file may have moved or changed
    missing = [r[k] for k in _RECEIPT_PATHS if isinstance(r.get(k), str) and not os.path.exists(r[k])
               and not (k == "spec" and r.get("scene"))]
    if missing:
        raise SpecError(f"the input {missing[0]} named in {rcpt} is gone", "draw the figure again from its data")
    theme = get_theme(args.theme or r.get("theme") or "editorial", args.theme_file)
    if not (args.theme or args.theme_file):
        theme.update(r.get("theme_overrides") or {})  # the colors the figure was drawn with
    set_colors(theme, args.accent, args.palette)
    scatter = r.get("cmd") == "scatter"
    dest = args.o or (f"{base}-{args.layout or 'figure'}.{args.to}" if scatter else f"{base}.{args.to}")
    svg, spec = _redrawn(r, args.layout, theme, flat=args.to in ("drawio", "excalidraw"))
    said = OUTPUTS[args.to](svg, dest, r, args, spec)
    unused = [{"msg": "--layout changes only a scatter", "fix": "leave it out"}] if args.layout and not scatter else []
    return emit({"ok": True, "out": dest, **said, "warnings": unused + said.get("warnings", [])})


def _write_svg(svg, dest, r, args, spec):
    with open(dest, "w", encoding="utf-8") as f:
        f.write(svg)
    return {}


def _editable(svg, dest, r, args, spec):
    model = _model(svg, spec) if "data-node" in svg else {"nodes": []}
    if not model["nodes"]:
        raise SpecError(f"{args.to} takes figures of boxes and arrows, and this {r.get('kind') or r['cmd']} has none",
                        "export it --to svg, png or pdf")
    text = _to_drawio(model, spec.get("title") or r.get("title") or "") if args.to == "drawio" else _to_excalidraw(model)
    with open(dest, "w", encoding="utf-8") as f:
        f.write(text)
    left = [] if spec else _left_out(svg, text)
    return {**{k: len(model[of]) for k, of in (("boxes", "nodes"), ("arrows", "edges"), ("frames", "frames"))},
            "warnings": [{"msg": f"{args.to} leaves out: {', '.join(left)}", "fix": "add them there, or export --to svg for all of it"}] if left else []}


def _raster(svg, dest, r, args, spec):
    how, why = _raster_svg(svg, dest, args.to, args.width)
    if not how:
        raise SpecError(f"{args.to} export failed: {why}", "use --to svg, which needs nothing, or Export PNG on the .html page")
    return {}


# {format: its writer}: writer(svg, dest, receipt, args, a diagram's spec) returns what else the answer says
OUTPUTS = {"svg": _write_svg, "drawio": _editable, "excalidraw": _editable, "png": _raster, "pdf": _raster}

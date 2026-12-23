"""What a finished figure shows, read back from its SVG: for the verdict and the editable exports.

Every renderer marks what it draws with data-* attributes (data-node, data-from, data-group,
data-msg, data-role). read_figure() parses them once; layout_rows() is the compact outline in every
render verdict, outline() the structured one behind --outline, and svg_model() what the draw.io and
Excalidraw exports are built from.
"""
import re

from .scene.ids import EdgeIds

ROLES = (("xaxis", "x axis"), ("yaxis", "y axis"), ("series", "series"), ("table", "tables"))
CAP = 60  # nodes or edges listed in the structured outline before "more"


def _num(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _path_points(d):
    """A path's corner points: M and L points, and the end of each Q corner (its control point is
    the corner itself, rounded off)."""
    pts = []
    for cmd, a, b, c, e in re.findall(r"([MLQ])\s*([-\d.]+),([-\d.]+)(?:\s+([-\d.]+),([-\d.]+))?", d or ""):
        pts.append((float(c), float(e)) if cmd == "Q" and c else (float(a), float(b)))
    for x, y in re.findall(r"A[-\d.]+,[-\d.]+ [01. -]+? ([-\d.]+),([-\d.]+)", d or ""):  # an arc's end
        pts.append((float(x), float(y)))
    return pts


def read_figure(svg):
    """The marked parts of a figure, in document order. svg is the SVG text (an HTML page works too
    if it is passed already cut down to its <svg>), or the figure's tree as parsing it gives it (a
    drawing's paint.Drawing.tree)."""
    if isinstance(svg, str):
        import xml.etree.ElementTree as ET
        root = ET.fromstring(svg)
    else:
        root = svg
    vb = (root.get("viewBox") or "").split()
    fig = {"size": [_num(vb[2]), _num(vb[3])] if len(vb) == 4 else None, "nodes": {}, "edges": [], "frames": [],
           "actors": [], "messages": [], "roles": {}, "solids": []}
    for el in root.iter():
        tag = str(el.tag).split("}")[-1]
        get = el.get
        role = get("data-role")
        if role:
            fig["roles"].setdefault(role, []).append((el.text or ""))
        if get("data-msg") is not None:
            ends = [tuple(_num(get(k)) for k in xy) for xy in (("x1", "y1"), ("x2", "y2"))]
            fig["messages"].append({"id": get("data-id"), "label": get("data-msg"), "from": get("data-msg-from"), "to": get("data-msg-to"),
                                    "points": ends if tag == "line" else _path_points(get("d")), "stroke": get("stroke"),
                                    "dashed": get("stroke-dasharray") is not None})
        if get("data-node") is not None and get("data-label") is not None:
            nid, label = get("data-node"), get("data-label")
            fig["actors"].append(label)
            if tag == "rect":
                x, y, w, h = (_num(get(k)) for k in ("x", "y", "width", "height"))
                fig["nodes"][nid] = {"id": nid, "label": label, "x": x, "y": y, "w": w, "h": h,
                                     "shape": "oval" if _num(get("rx")) >= 20 else "rect", "stroke": get("stroke")}
            elif tag == "path":  # a box with a radius per corner
                pts = _path_points(get("d"))
                if pts:
                    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                    fig["nodes"][nid] = {"id": nid, "label": label, "x": min(xs), "y": min(ys), "w": max(xs) - min(xs),
                                         "h": max(ys) - min(ys), "shape": "rect", "stroke": get("stroke")}
            elif tag == "polygon":
                v = [float(p) for p in re.findall(r"-?\d*\.?\d+", get("points") or "")]
                xs, ys = v[0::2], v[1::2]
                if xs:
                    fig["nodes"][nid] = {"id": nid, "label": label, "x": min(xs), "y": min(ys), "w": max(xs) - min(xs),
                                         "h": max(ys) - min(ys), "shape": get("data-shape") or "diamond", "stroke": get("stroke"),
                                         "cx": _num(get("data-cx"), None), "cy": _num(get("data-cy"), None)}
        if tag == "polygon" and get("data-box3") is not None and get("data-label") is not None and get("data-node") is None:  # a stack's
            box = [_num(v) for v in get("data-box3").split()]
            v = [float(p) for p in re.findall(r"-?\d*\.?\d+", get("points") or "")]
            xs, ys = v[0::2] or [0.0], v[1::2] or [0.0]
            fig["solids"].append({"id": get("data-solid"), "label": get("data-label"), "layer": get("data-layer"),
                                  "rank": _num(get("data-rank"), None), "x": box[0] if box else 0.0,
                                  "page": {"id": get("data-solid"), "label": get("data-label"), "shape": "diamond", "x": min(xs),
                                           "y": min(ys), "w": max(xs) - min(xs), "h": max(ys) - min(ys)}})
        if tag == "path" and get("data-from") is not None and get("data-to") is not None:
            fig["edges"].append({"id": get("data-id"), "from": get("data-from"), "to": get("data-to"), "label": get("data-label") or "",
                                 "dashed": get("stroke-dasharray") is not None, "stroke": get("stroke"),
                                 "arrow": "both" if get("marker-start") else "end" if get("marker-end") else "none",
                                 "points": _path_points(get("d"))})
        if get("data-group") is not None:
            x, y, w, h = (_num(get(k)) for k in ("x", "y", "width", "height"))
            if tag == "polygon":  # a plate
                v = [float(p) for p in re.findall(r"-?\d*\.?\d+", get("points") or "")]
                x, y = min(v[0::2]), min(v[1::2])
                w, h = max(v[0::2]) - x, max(v[1::2]) - y
            fig["frames"].append({"id": get("data-group"), "label": get("data-name") or "", "parent": get("data-parent"),
                                  "x": x, "y": y, "w": w, "h": h,
                                  "members": [m for m in (get("data-members") or "").split(",") if m]})
    # figures drawn before edges carried data-id: the ids the renderer would have written
    for key in ("edges", "messages"):
        name = EdgeIds()
        for e in fig[key]:
            e["id"] = name(e["from"], e["to"], e["label"], e["id"])
    return fig


def _middle(n):
    if n["shape"] == "diamond" and n.get("cx") is not None and n.get("cy") is not None:
        return n["cx"], n["cy"]
    return n["x"] + n["w"] / 2, n["y"] + n["h"] / 2


def _layer_rows(fig, layers, across=False, columns=None):
    """[[node ids in order], ...] of the layout's layers (left to right, or top to bottom across),
    with a row of its own for any box the layers miss, and the line that says where a wrapped
    figure's columns break."""
    nodes = fig["nodes"]
    rows = [r for r in ([i for i in layer if i in nodes] for layer in layers) if r]
    rows += [[i] for i in nodes if not any(i in r for r in rows)]
    k = 1 if across else 0
    rows = [sorted(r, key=lambda i: _middle(nodes[i])[k]) for r in rows]
    word = "column" if across else "row"
    lines = []
    if columns and len(columns) > 1:  # a wrapped figure: its layers stand in columns (bands, across)
        lines.append(f"wrapped into {len(columns)} {'bands' if across else 'columns'}: " +
                     ", ".join(f"{word}s {lo}-{hi}" if hi > lo else f"{word} {lo}" for lo, hi in columns))
    return rows, word, lines


def _numbered(word, rows):
    """A line per row of names. Three or more rows in a row with one box each share a line: a long chain
    then costs its names and little else."""
    out, k = [], 0
    while k < len(rows):
        end = k
        while end < len(rows) and len(rows[end]) == 1:
            end += 1
        if end - k > 2:
            out.append(f"{word}s {k + 1}-{end}: " + " / ".join(r[0] for r in rows[k:end]))
            k = end
        else:
            out.append(f"{word} {k + 1}: " + " | ".join(rows[k]))
            k += 1
    return out


def layout_rows(fig, layers=None, across=False, columns=None):
    """The compact outline every render verdict carries: chart axes and series, a sequence's
    messages in order, or a diagram's rows of boxes left to right and each frame's members.
    layers: the layout's own layers, when the renderer gave them. Rows are then those layers (a
    schema's columns, across), which a wrapped figure's heights don't show; columns: where a
    wrapped figure's layers break, as [(first, last), ...] numbered from 1."""
    def named(n):
        return n["label"] + (" (decision)" if n["shape"] == "diamond" else "")
    if fig["roles"]:
        out = []
        by_layer = bool(layers and fig["nodes"])  # a schema: its columns of tables name them all
        for role, name in ROLES:
            vals = list(dict.fromkeys(fig["roles"].get(role, [])))
            if vals and not (by_layer and role == "table"):
                out.append(f"{name}: " + ", ".join(vals))
        if by_layer:
            rows, word, lines = _layer_rows(fig, layers, across, columns)
            out += _numbered(word, [[named(fig["nodes"][i]) for i in r] for r in rows]) + lines
        return out or None
    if fig["solids"]:
        return _stack_rows(fig)
    if fig["messages"]:
        return (["actors: " + " | ".join(fig["actors"])] +
                [f"{k}. {m['from']} -> {m['to']}" + (f": {m['label']}" if m["label"] else "")
                 for k, m in enumerate(fig["messages"], 1)])
    label = {n["id"]: n["label"] for n in fig["nodes"].values()}
    if layers and fig["nodes"]:
        rows, word, lines = _layer_rows(fig, layers, across, columns)
        return _numbered(word, [[named(fig["nodes"][i]) for i in r] for r in rows]) + lines + _frame_rows(fig, label)
    boxes = []
    for n in fig["nodes"].values():
        if n["shape"] == "diamond":
            if n.get("cx") is not None and n.get("cy") is not None:
                boxes.append((n["cy"], n["cx"], n["label"] + " (decision)"))
        else:
            boxes.append((n["y"] + n["h"] / 2, n["x"] + n["w"] / 2, n["label"]))
    if not boxes:
        return None
    rows = []
    for cy, cx, name in sorted(boxes):
        if rows and abs(rows[-1][0] - cy) < 30:
            rows[-1][1].append((cx, name))
        else:
            rows.append([cy, [(cx, name)]])
    return _numbered("row", [[n for _, n in sorted(r[1])] for r in rows]) + _frame_rows(fig, label)


def _frame_rows(fig, label):
    """A line per frame: the frames right inside it, then the boxes that are in none of those."""
    out = []
    for f in fig["frames"]:
        inner = [g for g in fig["frames"] if g["parent"] == f["id"]]
        held = {m for g in inner for m in g["members"]}
        out.append(f"frame {f['label']}: " + ", ".join([f"frame {g['label']}" for g in inner]
                                                       + [label.get(m, m) for m in f["members"] if m not in held]))
    return out


def _stacked(fig):
    """An iso stack's layers top first, each with its blocks left to right: [(layer, [blocks])]."""
    plates = sorted((s for s in fig["solids"] if s["layer"] is None), key=lambda s: s["rank"] if s["rank"] is not None else 0)
    return [(p, sorted((s for s in fig["solids"] if s["layer"] == p["id"]), key=lambda s: s["x"])) for p in plates]


def _stack_rows(fig):
    """The verdict's layout for an iso stack: a line per layer, top first, then its links."""
    name = {s["id"]: s["label"] for s in fig["solids"]}
    out = [f"layer {k + 1} {p['label']}: " + (" | ".join(b["label"] for b in blocks) or "(empty)")
           for k, (p, blocks) in enumerate(_stacked(fig))]
    out += [f"link {name.get(e['from'], e['from'])} -> {name.get(e['to'], e['to'])}" + (f": {e['label']}" if e["label"] else "")
            for e in fig["edges"]]
    return out


def outline(fig, layers=None, across=False):
    """The structured outline (--outline): nodes with their row and position, edges with labels,
    groups with members, sequence messages, chart axes and series. Long lists are capped. layers:
    as layout_rows takes them; a node's row is then its layer (its "column", across)."""
    out = {"size": fig["size"]}
    if fig["solids"]:
        out["layers"] = [{"id": p["id"], "name": p["label"], "items": [{"id": b["id"], "name": b["label"]} for b in blocks]}
                         for p, blocks in _stacked(fig)]
    nodes = list(fig["nodes"].values())
    if nodes and not fig["messages"]:
        word = "row"
        if layers:
            rows, word, _ = _layer_rows(fig, layers, across)
            at = {i: k + 1 for k, r in enumerate(rows) for i in r}
            row = {n["id"]: at[n["id"]] for n in nodes}
        else:
            centers = sorted({round(n["y"] + n["h"] / 2) for n in nodes})
            rows, row_of = [], {}
            for c in centers:
                if not rows or c - rows[-1] >= 30:
                    rows.append(c)
                row_of[c] = len(rows)
            row = {n["id"]: row_of[round(n["y"] + n["h"] / 2)] for n in nodes}
        group_of = {m: f["id"] for f in fig["frames"] for m in f["members"]}
        out["nodes"] = [{"id": n["id"], "name": n["label"], "shape": n["shape"],
                         word: row[n["id"]],
                         "x": round(n["x"] + n["w"] / 2), "y": round(n["y"] + n["h"] / 2),
                         **({"group": group_of[n["id"]]} if n["id"] in group_of else {})} for n in nodes[:CAP]]
    if fig["edges"]:
        out["edges"] = [{"id": e["id"], "from": e["from"], "to": e["to"], **({"label": e["label"]} if e["label"] else {}),
                         **({"dashed": True} if e["dashed"] else {}), **({"arrow": e["arrow"]} if e["arrow"] != "end" else {})} for e in fig["edges"][:CAP]]
    if fig["frames"]:
        out["groups"] = [{"id": f["id"], "name": f["label"], **({"parent": f["parent"]} if f["parent"] else {}), "members": f["members"]} for f in fig["frames"]]
    if fig["messages"]:
        out["actors"] = fig["actors"]
        out["messages"] = [{k: m[k] for k in ("id", "label", "from", "to")} for m in fig["messages"][:CAP]]
    for role, name in ROLES:
        if fig["roles"].get(role):
            out[name.replace(" ", "_")] = list(dict.fromkeys(fig["roles"][role]))
    more = {k: n - CAP for k, n in (("nodes", len(nodes)), ("edges", len(fig["edges"])), ("messages", len(fig["messages"])))
            if n > CAP}
    if more:
        out["more"] = more
    return out


def svg_model(fig):
    """The boxes, arrows, messages and frames of a figure: the editable exports' input."""
    nodes = fig["nodes"]
    model_nodes = [{k: v for k, v in n.items() if k not in ("cx", "cy")} for n in nodes.values()]
    return {"nodes": model_nodes, "edges": [e for e in fig["edges"] if e["from"] in nodes and e["to"] in nodes],
            "messages": fig["messages"],
            "frames": [{k: v for k, v in f.items() if k != "members"} for f in fig["frames"]]}

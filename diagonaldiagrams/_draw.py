"""SVG building blocks: markers, boxes, diamonds, ports, arrow routing, frames, labels, ticks, icons."""
from ._text import _text_w, _wrap, _wrap_px, esc
from ._theme import FONT, MONO, SERIF
from .geom import slots
from .route.labels import label_box, pill_width


def render_pincallout(t, px, py, text, above=True, top=None, rx=3):
    """In-plot journal callout: masked italic label + leader dot on the point."""
    lines = _wrap(text, 26, 2)
    w = max([len(l) for l in lines] + [4]) * 6.8 + 16
    h = 12 + 15 * len(lines)
    ty = py - 12 - h if above else py + 12
    if top is not None:
        ty = max(ty, top)
    yo = py + (-4 if above else 4)
    s = [f'<line x1="{px:.1f}" y1="{yo:.1f}" x2="{px:.1f}" y2="{(ty + h) if above else ty:.1f}" stroke="{t["soft"]}" stroke-width="1"/>',
         f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="{t["accent"]}"/>',
         f'<rect x="{px - w/2:.1f}" y="{ty:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:g}" fill="{t["card"]}" stroke="{t["rule"]}" stroke-width="1"/>']
    for j, ln in enumerate(lines):
        s.append(f'<text x="{px:.1f}" y="{ty + 16 + j*15:.1f}" font-size="11.5" font-style="italic" font-family="{SERIF}" fill="{t["ink"]}" text-anchor="middle">{esc(ln)}</text>')
    return "\n".join(s)


def figure_heading(t, title, subtitle, x=28, width=760):
    """Title and subtitle drawn on the figure, wrapped to its width. Returns (svg bits, block height)."""
    bits, y = [], 8
    for i, s in enumerate(_wrap_px(title, width - 2 * x, 18, True) if title else ()):
        y += 22 if i else 18
        bits.append(
            f'<text x="{x}" y="{y}" font-size="18" font-weight="600" font-family="{FONT}" fill="{t["ink"]}">{esc(s)}</text>')
    for i, s in enumerate(_wrap_px(subtitle, width - 2 * x, 13) if subtitle else ()):
        y += 17 if i else 18
        bits.append(
            f'<text x="{x}" y="{y}" font-size="13" font-family="{FONT}" fill="{t["muted"]}">{esc(s)}</text>')
    return bits, ((y + 16) if bits else 8)


def markers(t):
    def one(mid, fill):
        # userSpaceOnUse keeps the head a fixed size, so direction stays readable on a thin stroke
        return (f'<marker id="{mid}" markerWidth="12" markerHeight="9" refX="11" refY="4.5" '
                f'orient="auto" markerUnits="userSpaceOnUse">'
                f'<polygon points="0 0,12 4.5,0 9" fill="{fill}"/></marker>')
    return "<defs>" + one("a", t["muted"]) + one("aa", t["accent"]) + one("al", t["link"]) + one("ar", t["soft"]) + "</defs>"


def axis_ticks(vmin, vmax, n=5):
    """Nice ticks with one spare step above vmax so a bar and its label stay inside the plot."""
    ticks = nice_ticks(vmin, vmax, n=n)
    step = ticks[-1] - ticks[-2]
    if vmax >= ticks[-1] - step * 1e-6:
        ticks.append(float(f"{ticks[-1] + step:.12g}"))
    return ticks


def bar_path(x, y, w, h, rx, cap="top"):
    """Bar path. The end on the baseline is square; only the free end is rounded.
    cap is 'top' or 'bottom' (vertical) or 'right' or 'left' (horizontal)."""
    if w <= 0 or h <= 0:
        return ""
    rx = 0 if rx <= 0 else min(float(rx), w / 2.0, h / 2.0)
    if rx <= 0.01:
        return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"'
    x2, y2 = x + w, y + h
    if cap == "top":
        d = (f"M{x:.1f},{y2:.1f} L{x:.1f},{y+rx:.1f} Q{x:.1f},{y:.1f} {x+rx:.1f},{y:.1f} "
             f"L{x2-rx:.1f},{y:.1f} Q{x2:.1f},{y:.1f} {x2:.1f},{y+rx:.1f} L{x2:.1f},{y2:.1f} Z")
    elif cap == "bottom":
        d = (f"M{x:.1f},{y:.1f} L{x:.1f},{y2-rx:.1f} Q{x:.1f},{y2:.1f} {x+rx:.1f},{y2:.1f} "
             f"L{x2-rx:.1f},{y2:.1f} Q{x2:.1f},{y2:.1f} {x2:.1f},{y2-rx:.1f} L{x2:.1f},{y:.1f} Z")
    elif cap == "left":
        d = (f"M{x2:.1f},{y:.1f} L{x+rx:.1f},{y:.1f} Q{x:.1f},{y:.1f} {x:.1f},{y+rx:.1f} "
             f"L{x:.1f},{y2-rx:.1f} Q{x:.1f},{y2:.1f} {x+rx:.1f},{y2:.1f} L{x2:.1f},{y2:.1f} Z")
    else:
        d = (f"M{x:.1f},{y:.1f} L{x2-rx:.1f},{y:.1f} Q{x2:.1f},{y:.1f} {x2:.1f},{y+rx:.1f} "
             f"L{x2:.1f},{y2-rx:.1f} Q{x2:.1f},{y2:.1f} {x2-rx:.1f},{y2:.1f} L{x:.1f},{y2:.1f} Z")
    return f'<path d="{d}"'


_SIDE = {"n": (0.0, -1.0), "s": (0.0, 1.0), "e": (1.0, 0.0), "w": (-1.0, 0.0)}


def _node_box(node):
    sh = (node or {}).get("shape", "rect")
    if sh == "dot":
        return sh, 4.0, 4.0
    if sh == "diamond":
        return sh, 80.0, float(node.get("_h", 64)) / 2.0
    return "box", 80.0, float((node or {}).get("_h", BOX_H)) / 2.0


def node_side(cx, cy, node, tx, ty):
    """Side of the node that faces (tx, ty)."""
    sh, hw, hh = _node_box(node)
    if sh == "dot":
        return "s"
    dx, dy = tx - cx, ty - cy
    if abs(dx) <= hw and abs(dy) > abs(dx):
        return "s" if dy > 0 else "n"
    if abs(dy) <= hh and abs(dx) >= abs(dy):
        return "e" if dx > 0 else "w"
    if abs(dx) >= abs(dy):
        return "e" if dx >= 0 else "w"
    return "s" if dy >= 0 else "n"


def port_on(cx, cy, node, side, along=0.0):
    """Point on a side. along slides it so two arrows do not share one pixel.
    A lone diamond exit stays on the vertex (along 0)."""
    sh, hw, hh = _node_box(node)
    if sh == "dot":
        return cx, cy
    vx, vy = _SIDE[side]
    tx, ty = -vy, vx
    lim = 12.0 if sh == "diamond" else max(8.0, (hh if side in ("e", "w") else hw) - 10.0)
    along = max(-lim, min(lim, along))
    return cx + vx * hw + tx * along, cy + vy * hh + ty * along


def assign_ports(pos, edges, fixed=None):
    """Spread arrows along a side. Outgoing and incoming on the same side get opposite halves,
    so a return arrow does not leave from the pixel it arrived on. fixed: {edge index: its two sides}."""
    sides = []
    buckets = {}
    for i, e in enumerate(edges):
        if e.get("from") not in pos or e.get("to") not in pos:
            sides.append(None)
            continue
        x1, y1, n1 = pos[e["from"]]
        x2, y2, n2 = pos[e["to"]]
        if fixed and i in fixed:
            s1, s2 = fixed[i]
        else:
            s1 = node_side(x1, y1, n1, x2, y2)
            s2 = node_side(x2, y2, n2, x1, y1)
        sides.append((s1, s2))
        # port_on slides along the side's tangent, which runs right-to-left on "s" and
        # bottom-to-top on "w". Flip the key there, so the leftmost target gets the leftmost port.
        k_out = (y2 if s1 in ("e", "w") else x2) * (-1 if s1 in ("s", "w") else 1)
        k_in = (y1 if s2 in ("e", "w") else x1) * (-1 if s2 in ("s", "w") else 1)
        buckets.setdefault((e["from"], s1), []).append((i, "out", k_out))
        buckets.setdefault((e["to"], s2), []).append((i, "in", k_in))
    along = {}
    for (nid, side), items in buckets.items():
        sh, hw, hh = _node_box(pos[nid][2])
        lim = 0.0 if sh in ("diamond", "dot") else max(8.0, (hh if side in ("e", "w") else hw) - 10.0)
        outs = sorted((it for it in items if it[1] == "out"), key=lambda t: t[2])
        ins = sorted((it for it in items if it[1] == "in"), key=lambda t: t[2])
        if sh == "diamond" and len(items) > 1:
            ordered = outs + ins
            for (ei, role, _), v in zip(ordered, slots(len(ordered), -10.0, 10.0)):
                along[(ei, role)] = v
            continue
        if outs and ins and lim >= 8:
            for (ei, role, _), v in zip(outs, slots(len(outs), -lim, -6.0)):
                along[(ei, role)] = v
            for (ei, role, _), v in zip(ins, slots(len(ins), 6.0, lim)):
                along[(ei, role)] = v
        else:
            group = outs + ins
            vals = [0.0] * len(group) if lim < 1 else slots(len(group), -lim, lim)
            for (ei, role, _), v in zip(group, vals):
                along[(ei, role)] = v
    out = {}
    for i, e in enumerate(edges):
        if sides[i] is None:
            continue
        s1, s2 = sides[i]
        x1, y1, n1 = pos[e["from"]]
        x2, y2, n2 = pos[e["to"]]
        ax, ay = port_on(x1, y1, n1, s1, along.get((i, "out"), 0.0))
        bx, by = port_on(x2, y2, n2, s2, along.get((i, "in"), 0.0))
        out[i] = (ax, ay, s1, bx, by, s2)
    return out


def _tail(x, y, side, col):
    """Dot on the outgoing stub so the start of the arrow is not only an arrowhead at the far end."""
    vx, vy = _SIDE.get(side, (0.0, 1.0))
    return f'<circle cx="{x + vx * 7:.1f}" cy="{y + vy * 7:.1f}" r="2.7" fill="{col}"/>'


def _round_poly(pts, r=8):
    clean = []
    for p in pts:
        if not clean or abs(p[0] - clean[-1][0]) > 0.4 or abs(p[1] - clean[-1][1]) > 0.4:
            clean.append((float(p[0]), float(p[1])))
    pruned = []
    for i, p in enumerate(clean):
        if 0 < i < len(clean) - 1:
            x0, y0 = pruned[-1]
            x1, y1 = p
            x2, y2 = clean[i + 1]
            if (abs(x0 - x1) < 0.4 and abs(x1 - x2) < 0.4) or (abs(y0 - y1) < 0.4 and abs(y1 - y2) < 0.4):
                continue
        pruned.append(p)
    if len(pruned) < 2:
        return ""
    if len(pruned) == 2:
        (x1, y1), (x2, y2) = pruned
        return f"M{x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f}"
    d = [f"M{pruned[0][0]:.1f},{pruned[0][1]:.1f}"]
    for i in range(1, len(pruned) - 1):
        x0, y0 = pruned[i - 1]
        x1, y1 = pruned[i]
        x2, y2 = pruned[i + 1]
        l1 = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 or 1.0
        l2 = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 or 1.0
        rr = min(r, l1 / 2.0, l2 / 2.0)
        ax, ay = x1 - (x1 - x0) / l1 * rr, y1 - (y1 - y0) / l1 * rr
        bx, by = x1 + (x2 - x1) / l2 * rr, y1 + (y2 - y1) / l2 * rr
        d.append(f"L{ax:.1f},{ay:.1f} Q{x1:.1f},{y1:.1f} {bx:.1f},{by:.1f}")
    d.append(f"L{pruned[-1][0]:.1f},{pruned[-1][1]:.1f}")
    return " ".join(d)


def route_edge(x1, y1, side1, x2, y2, side2, stub=16):
    """Leave one side-center, arrive at the other. Returns path, label x/y, label-is-vertical,
    and the corner points."""
    vx, vy = _SIDE[side1]
    ux, uy = _SIDE[side2]
    ax, ay = x1 + vx * stub, y1 + vy * stub
    bx, by = x2 + ux * stub, y2 + uy * stub
    pts = [(x1, y1), (ax, ay)]
    leave_h = side1 in ("e", "w")
    enter_h = side2 in ("e", "w")
    if leave_h and enter_h:
        if side1 == side2 and abs(ay - by) >= 0.5:
            # both ends on the same side (a loop going back): run outside both boxes, not between them
            mx = min(ax, bx) if side1 == "w" else max(ax, bx)
            pts += [(mx, ay), (mx, by)]
        elif abs(ay - by) >= 0.5:
            lo, hi = sorted((ax, bx))
            mx = min(max((ax + bx) / 2.0, lo + 8), hi - 8)
            pts += [(mx, ay), (mx, by)]
        pts.append((bx, by))
    elif (not leave_h) and (not enter_h):
        if abs(ax - bx) >= 0.5:
            my = (ay + by) / 2.0
            pts += [(ax, my), (bx, my)]
        pts.append((bx, by))
    elif leave_h and not enter_h:
        pts += [(x2, ay), (bx, by)]
    else:
        pts += [(ax, y2), (bx, by)]
    pts.append((x2, y2))
    best, mx, my, vert = 0.0, (x1 + x2) / 2.0, (y1 + y2) / 2.0, False
    for (px, py), (qx, qy) in zip(pts, pts[1:]):
        length = abs(qx - px) + abs(qy - py)
        if length > best:
            best = length
            mx, my = (px + qx) / 2.0, (py + qy) / 2.0
            vert = abs(qy - py) > abs(qx - px)
    return _round_poly(pts), mx, my, vert, pts


def corner_rx(corners):
    return {"sharp": 0, "rounded": 10, "editorial": 6}.get(corners, 6)


def _groups_of(spec, ids):
    """Groups from spec["groups"] ({id, name, nodes, parent}, or members for nodes) and from each node's
    "group" field, a group before the ones inside it. members: the nodes it lists; all: those and the
    ones its inner groups hold. A group that holds no node, itself or through others, is left out."""
    out, seen = [], {}
    for g in spec.get("groups") or []:
        if isinstance(g, dict) and g.get("id") is not None:
            seen[g["id"]] = {"id": g["id"], "name": g.get("name", g["id"]), "tag": g.get("tag", ""), "parent": g.get("parent"),
                             "members": [m for m in g.get("nodes") or g.get("members") or [] if m in ids]}
            out.append(seen[g["id"]])
    for n in spec.get("nodes") or []:
        gid = n.get("group") if isinstance(n, dict) else None
        if gid is None:
            continue
        if gid not in seen:
            seen[gid] = {"id": gid, "name": str(gid), "tag": "", "parent": None, "members": []}
            out.append(seen[gid])
        if n.get("id") in ids and n["id"] not in seen[gid]["members"]:
            seen[gid]["members"].append(n["id"])
    depth = {}
    for g in out:
        g["all"] = list(g["members"])
    for g in out:
        up, k = seen.get(g["parent"]), 0
        g["parent"] = up["id"] if up else None
        while up is not None and k < len(out):
            up["all"] += [m for m in g["members"] if m not in up["all"]]
            up, k = seen.get(up["parent"]), k + 1
        if k == len(out):  # parents in a circle, which validation reports
            g["parent"], k = None, 0
        depth[g["id"]] = k
    return sorted((g for g in out if g["all"]), key=lambda g: depth[g["id"]])


def _seg_boxes(pts):
    return [(min(p[0], q[0]) - 1, min(p[1], q[1]) - 1, max(p[0], q[0]) + 1, max(p[1], q[1]) + 1)
            for p, q in zip(pts or [], (pts or [])[1:])]


BOX_W, BOX_H = 160, 56


BOX_LABEL = {"font-size": 12, "font-weight": 600}  # what a box's text is without a style
BOX_SUB = {"font-size": 9}


def _bold(st):
    w = str(st.get("font-weight") or "")
    return w == "bold" or (w.isdigit() and int(w) >= 600)


_BOXED = {}  # box_text's answers by value: every draft of a figure lays out the same boxes


def box_text(name, sub="", w=BOX_W, st=None, pad=8):
    """A box's text laid out in its computed style: (name lines, sub lines, label style,
    sub style), each line a list of (text, kind) runs, the styles carrying the size the text ended
    up at and its line pitch. Nothing is cut unless the style asks for overflow: ellipsis. Lines wrap
    at w less pad on each side. The answer is shared between calls with the same text and style: read
    it, don't change it."""
    label, subst = (st or {}).get("label") or {}, (st or {}).get("sub") or {}
    try:
        key = (name, sub, w, pad, tuple(label.items()), tuple(subst.items()))
        hit = _BOXED.get(key)
    except TypeError:  # a style value that can't be a key: lay it out every time
        key, hit = None, None
    if hit is None:
        hit = _box_text(name, sub, w - 2 * pad, label, subst)
        if key is not None:
            if len(_BOXED) > 8192:
                _BOXED.clear()
            _BOXED[key] = hit
    return hit


def _box_text(name, sub, room, label, subst):
    from .text.measure import line_height, wrap
    lab = dict(BOX_LABEL, **{k: v for k, v in label.items() if v is not None})
    sb = dict(BOX_SUB, **{k: v for k, v in subst.items() if v is not None})
    nl, lab["font-size"] = wrap(name, room, lab["font-size"], _bold(lab), lab.get("max-lines"), lab.get("overflow") or "wrap",
                                lab.get("font"))
    sl = []
    if sub:
        sl, sb["font-size"] = wrap(sub, room, sb["font-size"], _bold(sb), sb.get("max-lines"), sb.get("overflow") or "wrap",
                                   sb.get("font"))
    lab["pitch"] = line_height(lab, 1.25)
    sb["pitch"] = line_height(sb, 4 / 3)
    return nl, sl, lab, sb


# Line glyphs on a 16x16 grid, drawn with the box's stroke. Generic shapes, no brand marks.
ICONS = {
    "user": "M8 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM2.5 14c.8-2.8 3-4 5.5-4s4.7 1.2 5.5 4",
    "database": "M3 4c0-1.1 2.2-2 5-2s5 .9 5 2-2.2 2-5 2-5-.9-5-2zM3 4v8c0 1.1 2.2 2 5 2s5-.9 5-2V4M3 8c0 1.1 2.2 2 5 2s5-.9 5-2",
    "server": "M2.5 2.5h11v4h-11zM2.5 9.5h11v4h-11zM5 4.5h1M5 11.5h1",
    "cloud": "M4.5 12.5h7a3 3 0 0 0 .4-6A4 4 0 0 0 4.3 7a2.8 2.8 0 0 0 .2 5.5z",
    "queue": "M2 4.5h12M2 8h12M2 11.5h12M11.5 2.5l2.5 2-2.5 2",
    "lock": "M4.5 7V5a3.5 3.5 0 0 1 7 0v2M3 7h10v7H3z",
    "globe": "M8 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM1.5 8h13M8 1.5c2 2 2.5 4 2.5 6.5S10 12.5 8 14.5M8 1.5C6 3.5 5.5 5.5 5.5 8s.5 4.5 2.5 6.5",
    "mobile": "M5 1.5h6v13H5zM7.5 12.5h1",
    "web": "M1.5 3h13v10h-13zM1.5 6h13M3.5 4.5h1",
    "mail": "M1.5 3.5h13v9h-13zM1.5 4l6.5 5 6.5-5",
    "gear": "M8 5.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2M3.4 3.4l1.4 1.4M11.2 11.2l1.4 1.4M3.4 12.6l1.4-1.4M11.2 4.8l1.4-1.4",
    "key": "M5.5 10.5a3 3 0 1 1 2.1-.9L14 3.2M11.5 5.5l2 2",
    "bot": "M3 6h10v7H3zM8 3v3M6 9.5h1M9 9.5h1M7 2.5h2",
    "file": "M4 1.5h5.5L12 4v10.5H4zM9.5 1.5V4H12",
    "chart": "M2.5 13.5h11M4.5 11V8M8 11V4.5M11.5 11V6.5",
    "shield": "M8 1.5l5.5 2v4c0 3.5-2.4 6-5.5 7-3.1-1-5.5-3.5-5.5-7v-4z",
    "bolt": "M9 1.5L3.5 9H8l-1 5.5L12.5 7H8z",
}


# Mermaid writers reach for Font Awesome names; these map onto the glyphs above
_FA_ICONS = {"user": "user", "users": "user", "person": "user", "database": "database", "db": "database",
             "server": "server", "cloud": "cloud", "lock": "lock", "globe": "globe", "mobile": "mobile",
             "phone": "mobile", "desktop": "web", "laptop": "web", "browser": "web", "envelope": "mail",
             "cog": "gear", "gear": "gear", "key": "key", "robot": "bot", "file": "file", "chart-bar": "chart",
             "shield": "shield", "bolt": "bolt", "list": "queue", "inbox": "queue"}


def diamond_text(name, st=None, room=100):
    """A decision's question laid out in its style, wrapped at room: (lines of runs, label style with its
    pitch)."""
    from .text.measure import line_height, wrap
    lab = dict(BOX_LABEL, **{k: v for k, v in ((st or {}).get("label") or {}).items() if v is not None})
    lines, lab["font-size"] = wrap(name, room, lab["font-size"], _bold(lab), lab.get("max-lines"),
                                   lab.get("overflow") or "wrap", lab.get("font"))
    lab["pitch"] = line_height(lab, 1.25)
    return lines, lab


def _diamond_h(name, st=None, room=100):
    """64 for one line, and four thirds of a line's pitch more for each line after (84, 104, ...)."""
    lines, lab = diamond_text(name, st, room)
    return round(64 * lab["font-size"] / 12) + (len(lines) - 1) * lab["pitch"] * 4 / 3


def arrow_label(t, mx, ay, text, vertical=False, flip=False):
    """Label sitting off the shaft, on the paper, so it does not cut the arrow.
    flip puts it on the other side: left of a vertical shaft, below a horizontal one."""
    x0, y0, _, _ = label_box(mx, ay, text, vertical, flip)
    w = pill_width(text)
    return (f'<rect x="{x0}" y="{y0}" width="{w}" height="16" rx="2" fill="{t["paper"]}"/>'
            f'<text x="{x0 + w / 2}" y="{y0 + 12}" font-size="10" font-family="{MONO}" fill="{t["muted"]}" text-anchor="middle">{esc(text)}</text>')


def nice_ticks(vmin, vmax, n=5):
    """Round tick positions covering vmin to vmax, about n steps apart (Heckbert's nice numbers)."""
    import math
    if not vmax > vmin:
        vmax = vmin + (abs(vmin) or 1)
    step0 = (vmax - vmin) / n
    mag = 10.0 ** math.floor(math.log10(step0))
    step = next((m * mag for m in (1, 2, 2.5, 5) if step0 <= m * mag * (1 + 1e-9)), 10 * mag)
    lo, hi = math.floor(vmin / step + 1e-6), math.ceil(vmax / step - 1e-6)
    return [float(f"{k * step:.12g}") for k in range(lo, max(hi, lo + 1) + 1)]


def fmt_value(v):
    """One value as a reader says it, to three figures: 1,816, 20k, 12.5k, 3.4M. Axes use tick_labels."""
    if abs(v) >= 9999.5:
        for div, unit in ((1e3, "k"), (1e6, "M"), (1e9, "B")):
            txt = f"{v / div:.3g}"
            if "e" not in txt and abs(float(txt)) < 1000:
                return txt + unit
        return f"{v / 1e9:,.0f}B" if abs(v) < 1e15 else f"{v:.3g}"
    return f"{v:,.0f}" if abs(v) >= 100 or v == int(v) else f"{v:.3g}"


def stacked(names, slot, size):
    """Category names in up to 3 lines each, to stand upright in slots this wide, or None when a word is too
    wide for one or a name needs more lines: then they have to be turned."""
    room = slot * 0.92
    if any(_text_w(w, size) > room for s in names for w in s.split()):
        return None
    lines = [_wrap_px(s, room, size, max_lines=9) or [""] for s in names]
    return lines if max(map(len, lines)) <= 3 else None


def tick_labels(ticks, unit=""):
    """An axis's tick labels in one style: 2,500 up to 10,000, then 5k, 10k, then 0.5M, 1M, and a % on each
    when the unit is a percent. An axis too narrow for its size (1,766,400,100 to 1,766,400,500) is written
    out in full, so no two ticks read the same."""
    top = max((abs(v) for v in ticks), default=0)
    size, suffix = next(((s, u) for s, u, at in ((1e9, "B", 1e9), (1e6, "M", 1e6), (1e3, "k", 1e4))
                         if at <= top < 1e13), (1, ""))

    def write(v):
        if not 1e-4 <= top < 1e15:
            return f"{v:.6g}"
        if suffix and abs(v) < 1000 and v == int(v):
            return f"{v:g}"
        s = f"{v / size:,.{3 if suffix else 10}f}".rstrip("0").rstrip(".")
        return s + suffix
    out = [write(v) for v in ticks]
    if len(set(out)) < len(set(ticks)):
        size, suffix = 1, ""
        out = [write(v) for v in ticks]
    return [s + "%" if unit == "%" else s for s in out]

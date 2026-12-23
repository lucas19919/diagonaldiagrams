"""The isometric view of a flow or arch ("view": "iso", --view iso): the same spec and the same layout,
drawn as blocks standing on a floor.

The layered layout works on the floor, seen from above, and iso.Iso projects what it returns. A block
h tall hides the h px of floor behind it, so the layout gives every block that much more room at its
back: a cell. Arrows keep off cells as they keep off boxes, so none runs behind a block, and the floor
(plates, then arrows) is painted before the blocks with nothing to repair. Text is never slanted: names
lie across the blocks' tops, and labels and group names find a free place beside what they name.
"""
import math

from . import paint
from ._draw import ICONS, _groups_of, _round_poly
from ._theme import THEME
from .geom import clip_convex, depth_in_convex, in_convex, length_in_convex
from .iso import COS, SIN, Iso, _pitch, _w, _wrap, box_faces, hull, mix
from .scene.ids import edge_ids
from .style.styler import Styler
from .text.markup import plain

RISE, STORE = 22, 34  # how tall a block stands, and a store
NAME_W = 112  # a block's name wraps past this width
LIP = 6  # how far a group's plate drops below the floor
ICON, PILL = 18, 16  # an icon's room above the name; a label's height
STORES = {"store", "db", "database", "cache", "bucket", "warehouse"}  # tags that say a node keeps data
ROUND = {"oval": "disc", "circle": "disc", "dot": "disc", "diamond": "octagon"}


class _Floor(Iso):
    """The projection, with every plate painted before every block: a plate lies in the floor."""
    plates = ()

    def order(self, faces):
        flat = [e for e in faces if e.attrs.get("data-solid") in self.plates]
        return flat + super().order([e for e in faces if e.attrs.get("data-solid") not in self.plates])


def _solid(n, st):
    """What a node stands as: block, disc (start or end), octagon (decision) or store."""
    shape = st["computed"].get("shape") or n.get("shape") or "rect"
    if shape in ROUND:
        return ROUND[shape]
    return "store" if n.get("icon") == "database" or str(n.get("tag") or "").strip().lower() in STORES else "block"


def _across(lines, solid):
    """The least width of a top whose middle holds these lines: [(width, y0, y1)] about its center."""
    need = 0
    for w, y0, y1 in lines:
        far, half = max(abs(y0), abs(y1)) + 3, w / 2 + 6
        if solid == "block":  # a square's top is a rhombus
            need = max(need, half / COS + 2 * far)
        else:  # a circle's is an ellipse
            need = max(need, 2 * math.hypot(half / 1.2247, far / .7071))
    return math.ceil(need)


def _outline(solid, x0, y0, a):
    """The footprint on the floor, clockwise seen from above."""
    if solid == "block":
        return [(x0, y0), (x0 + a, y0), (x0 + a, y0 + a), (x0, y0 + a)]
    n, r = (8, a / 2 / math.cos(math.pi / 8)) if solid == "octagon" else (32, a / 2)
    turn = math.pi / n if solid == "octagon" else math.pi / 4
    return [(x0 + a / 2 + r * math.cos(turn + 2 * math.pi * k / n), y0 + a / 2 + r * math.sin(turn + 2 * math.pi * k / n))
            for k in range(n)]


def _faces(solid, foot, box, key, look, shade, tint, top, a11y):
    """A solid's visible faces, top first (box_faces for any footprint). look: its fill, stroke and
    stroke width; shade: the color its sides move toward, tint: how far on the left and on the right."""
    fill, stroke, width = look
    if solid == "block":
        return box_faces(box, key, (fill, mix(fill, shade, tint[0]), mix(fill, shade, tint[1])), stroke, width, owner=key,
                         top=top, a11y=a11y)
    z0, z1 = box[2], box[5]

    def face(side, pts, paint_, **extra):
        e = paint.el("polygon", owner=key, role="solid." + side, fill=paint_, stroke=stroke, stroke_width=width,
                     stroke_linejoin="round", data_solid=key, **extra)
        e.pts3d = pts
        return e
    lid = face("top", [(x, y, z1) for x, y in foot], fill, data_box3=" ".join(paint.fmt(round(v, 2)) for v in box), **top)
    lid.a11y = a11y
    if solid == "octagon":
        out = [lid]
        for (xa, ya), (xb, yb) in zip(foot, foot[1:] + foot[:1]):
            nx, ny = yb - ya, xa - xb  # outward, as the footprint turns
            if nx + ny > 1e-6:
                part = nx / (nx + ny) if min(nx, ny) >= 0 else (1.0 if nx > ny else 0.0)
                out.append(face("side", [(xa, ya, z1), (xb, yb, z1), (xb, yb, z0), (xa, ya, z0)],
                                mix(fill, shade, tint[0] + (tint[1] - tint[0]) * part)))
        return out
    # a round one is painted from the floor up, each disk as its whole outline (convex, as the audit
    # reads faces) and the lid over it; a store is a stack of three
    disks = 3 if solid == "store" else 1
    cx, cy, r = (box[0] + box[3]) / 2, (box[1] + box[4]) / 2, (box[3] - box[0]) / 2
    step, side, out = (z1 - z0) / disks, mix(fill, shade, sum(tint) / 2), []
    for k in range(disks):
        lo, hi = z0 + step * k, z0 + step * (k + 1)
        front = [(x, y, lo) for x, y in foot if x + y >= cx + cy - r * 1e-6]
        back = [(x, y, hi) for x, y in foot if x + y <= cx + cy + r * 1e-6]
        out.append(face("side", _turn(front, cx, cy) + _turn(back, cx, cy), side))
    return out + [lid]


def _turn(pts, cx, cy):
    """Points of a half circle about (cx, cy) in order around it, from its end nearer the page's left:
    the front half's, or its right for the back half's."""
    front = sum(p[0] + p[1] for p in pts) / len(pts) > cx + cy
    return sorted(pts, key=lambda p: (p[0] - p[1]) if front else (p[1] - p[0]))


def _bounds(pts, room=0):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs) - room, min(ys) - room, max(xs) + room, max(ys) + room


def _meets(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _boxed(polys):
    """Polygons each with its bounds, as _hits takes them."""
    return [(_bounds(p), p) for p in polys]


def _hits(rect, boxed):
    return _meets(rect, boxed[0]) and depth_in_convex(_corners(rect), boxed[1]) > 0


def _run(rect, lines):
    """How much of the arrows' lines a rectangle covers."""
    x0, y0, x1, y1 = rect
    poly = _corners(rect)
    return sum(length_in_convex(p, q, poly) for p, q in lines
               if min(p[0], q[0]) < x1 and max(p[0], q[0]) > x0 and min(p[1], q[1]) < y1 and max(p[1], q[1]) > y0)


def _beside(pts, w, solid, lines):
    """Where an arrow's label goes, (x, y) of its corner: beside one of its runs, clear of every block
    and of the labels placed, over as little of other arrows as can be, near a run's middle."""
    runs = [(p, q, math.hypot(q[0] - p[0], q[1] - p[1])) for p, q in zip(pts, pts[1:])]
    longest = max(n for _, _, n in runs)
    x0, y0, x1, y1 = _bounds(pts, w + 6)  # no candidate reaches past this
    solid = [s for s in solid if _meets(s[0], (x0, y0, x1, y1))]
    lines = [s for s in lines if _meets(_bounds(s), (x0, y0, x1, y1))]
    best = None
    for p, q, n in runs:
        for f in (.5, .38, .62, .25, .75, .12, .88):
            x, y = p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f
            down = (q[0] - p[0]) * (q[1] - p[1]) > 0  # the run goes down to the right
            for side, (cx, cy) in enumerate(((x + 5, y - 3 - PILL), (x - 5 - w, y + 3)) if down else
                                            ((x + 5, y + 3), (x - 5 - w, y - 3 - PILL))):
                rect = (cx, cy, cx + w, cy + PILL)
                hard = sum(_hits(rect, s) for s in solid)
                if best and hard > best[0][0]:
                    continue
                score = (hard, round(_run(rect, lines)), round((longest - n) / 40), abs(f - .5), side)
                if best is None or score < best[0]:
                    best = score, (cx, cy)
    return best[1]


def _label_room(widths):
    """The floor between two layers that lets the widest label stand beside an arrow there: the blocks'
    edges climb SIN / COS across its width."""
    return max([60.0] + [w * SIN / COS + PILL + 18 for w in widths])


def render(spec, kind, theme=None, sheets=(), embed=False, info=None, auto=False):
    """Draw a flow or arch spec as blocks. Returns (svg, W, H), as diagrams.render_flow does."""
    from .diagrams import (LEGEND_RULE, LEGEND_TEXT, MARGIN, SAID_BY_SHAPE, _bottom, _direction, _edge_name, _fit, _fonts, _has_legend, _layout_input, _legend,
                           _min_width, _more_markers, _owned_opacity, _phrases)
    from .layout import layered
    from .style.parse import color
    t = theme or THEME

    class Look(Styler):
        @staticmethod
        def _scene(spec, _):
            return Styler._scene(spec, kind)
    sty = Look(spec, "iso", t, sheets=sheets)
    fig = sty.figure()

    # each block: what it stands as, its text, and its size. Blocks with text share one width, so
    # the floor reads as a grid
    nodes, wide = [], 40
    ranked = kind == "arch" and any("layer" in n or "rank" in n for n in spec["nodes"])
    for n in spec["nodes"]:
        n = dict(n, name=n.get("name", n.get("id", "")))
        st = sty.node(n["id"])
        n["_solid"] = _solid(n, st)
        n["_h"] = float(st["computed"].get("height") or (STORE if n["_solid"] == "store" else RISE))
        dot = (st["computed"].get("shape") or n.get("shape")) == "dot"
        tag = plain(str(n.get("tag") or ""))
        if dot or n["_solid"] == "store" or tag.strip().lower() in SAID_BY_SHAPE.get(n.get("shape", "rect"), ()):
            tag = ""  # what it stands as says it
        rows = [] if dot else ([("tag", tag)] if tag else []) + [("label", x) for x in _wrap(plain(str(n["name"])), st["label"], NAME_W)] + \
            ([("sub", plain(str(n["sub"])))] if n.get("sub") else [])
        rows = [(part, paint.transformed(x, st[part]), _pitch(st[part])) for part, x in rows]
        n["_icon"] = ICON if n.get("icon") in ICONS and n["_solid"] != "store" and not dot else 0
        y = -(sum(p for _, _, p in rows) + n["_icon"]) / 2
        lines = [(16, y, y + ICON)] if n["_icon"] else []
        y += n["_icon"]
        n["_rows"] = []
        for part, x, pitch in rows:
            n["_rows"].append((part, x, y, pitch))
            lines.append((_w(x, st[part]), y, y + pitch))
            y += pitch
        n["_a"] = 16 if dot else _across(lines, n["_solid"])
        wide = max(wide, n["_a"])
        if kind == "arch":
            n.pop("shape", None)
            if ranked:
                n["rank"] = n.get("layer", n.get("rank", 0))
        elif auto:
            n.pop("rank", None)
        nodes.append(n)
    tall = max([n["_h"] for n in nodes], default=0)
    for n in nodes:  # one cell size too, so blocks of different heights still stand in line
        dot = n["_a"] == 16
        n["_a"] = 16 if dot else wide
        n["_cell"] = n["_a"] + (n["_h"] if dot else tall)

    # the floor plan
    edges = spec.get("edges") or []
    eids, ids = edge_ids(edges), {n["id"] for n in nodes}
    groups = _groups_of(spec, ids)
    label_w = {eids[i]: _w(paint.transformed(e["label"], sty.edge(eids[i])["label"]), sty.edge(eids[i])["label"]) + 8
               for i, e in enumerate(edges) if e.get("label") and not e.get("hidden") and e.get("from") in ids and e.get("to") in ids}
    room = _label_room(label_w.values())
    lnodes, ledges, same = _layout_input(spec, [dict(n, _w=n["_cell"], _h=n["_cell"], shape="rect") for n in nodes], edges, eids)
    direction = _direction(spec)
    aspect, most = _fit(spec)
    res = layered.layout(lnodes, ledges, [{"id": g["id"], "members": g["members"], "parent": g["parent"]} for g in groups], {
        "direction": direction, "rank_gap": room, "node_gap": 34.0, "margin": MARGIN, "labels": label_w, "group_head": 16.0,
        "flat_room": {(e["from"], e["to"]): room for i, e in enumerate(edges) if eids[i] in label_w}, "same_rank": same,
        "aspect": 1.0 if aspect else None, "fold": direction in ("LR", "RL"), "gap_room": dict.fromkeys(label_w, room),
        **({"trunk": True, "straight": True} if kind == "flow" else {"back": "ports", "balance": True})})

    # where everything lands on the page, before the page has a size
    iso = _Floor()
    iso.plates = {g["id"] for g in groups}
    by_id = {n["id"]: n for n in nodes}
    for nid, (cx, cy) in res.pos.items():
        n = by_id[nid]
        reach = (n["_a"] + n["_h"]) / 2  # what it covers of the floor stands about the cell's middle, where arrows meet it
        x1, y1 = cx + reach, cy + reach
        x0, y0 = x1 - n["_a"], y1 - n["_a"]
        n["_box"] = (x0, y0, 0, x1, y1, n["_h"])
        n["_foot"] = _outline(n["_solid"], x0, y0, n["_a"])
        n["_seen"] = hull([iso.flat(x, y, z) for x, y in n["_foot"] for z in (0, n["_h"])])
    stand = [n["_seen"] for n in nodes]
    drawn = []
    for i, e in enumerate(edges):
        r = res.routes.get(eids[i])
        if r is None:
            continue
        pts = [iso.flat(x, y, 0) for x, y in r.points]
        for end, nid in ((0, e["from"]), (-1, e["to"])):  # from the cell's side on to the block itself
            _reach(pts, r.points, end, by_id[nid], iso)
        drawn.append((e, eids[i], pts))
    lines = [(p, q) for _, _, pts in drawn for p, q in zip(pts, pts[1:])]
    rims = {k: [iso.flat(*p, 0) for p in _corners(f)] for k, f in res.frames.items()}  # the plates' edges
    rimmed = lines + [(p, q) for r in rims.values() for p, q in zip(r, r[1:] + r[:1])]
    pills, taken = [], _boxed(stand)
    for e, eid, pts in drawn:
        if eid in label_w:
            x, y = _beside(pts, label_w[eid], taken, rimmed)
            pills.append((eid, (x, y, x + label_w[eid], y + PILL)))
            taken += _boxed([_corners(pills[-1][1])])
    names = []
    for g in groups:
        ts = sty.group(g["id"])["title"]
        text = paint.transformed(plain(str(g.get("name") or "")), ts)
        if text:
            names.append((g, text, _named(iso, res.frames[g["id"]], _w(text, ts), ts["font-size"] + 4, taken, lines,
                                          _boxed([r for k, r in rims.items() if k != g["id"] and k != g["parent"]]))))
            taken += _boxed([_corners(names[-1][2])])

    # the page around it
    every = [p for s in stand for p in s] + [p for _, _, pts in drawn for p in pts] + \
        [p for _, b in pills for p in _corners(b)] + [p for _, _, b in names for p in _corners(b)] + \
        [(x, y + dz) for r in rims.values() for x, y in r for dz in (0, LIP)]
    left, up, right, low = (f(p[k] for p in every) for f, k in ((min, 0), (min, 1), (max, 0), (max, 1)))
    solids = {n["_solid"] for n in nodes if n["_a"] != 16}
    http = next((eid for e, eid, _ in drawn if str(e.get("proto", "")).startswith("http")), None)
    hot = any(n.get("focal") for n in nodes) or any(e.get("focal") for e, _, _ in drawn)
    sentence = _phrases(("octagon" in solids, "octagon = decision"), ("disc" in solids, "disc = start or end"),
                        ("store" in solids, "stacked disks = store"),
                        (http is not None, f"{paint.color_word(sty.edge(http)['stroke'])} = HTTP call" if http else ""),
                        (any(e.get("async") for e, _, _ in drawn), "dashed = sent in the background"),
                        (hot, f"{paint.color_word(sty.token('accent'))} = highlighted"))
    head, head_h = paint.heading(t, spec.get("title") or "", spec.get("sub") or "", x=30, st=fig, eyebrow=spec.get("figure"))
    W = max(_min_width(spec, t, sty, sentence), math.ceil(right - left + 2 * MARGIN))
    ox, oy = round((W - right - left) / 2, 1), round(max(MARGIN, head_h + 8) - up, 1)
    iso.ox, iso.oy = ox, oy
    extra = _bottom(t, sty, spec, W)
    H = math.ceil(low + oy + (64 if _has_legend(spec, sty, sentence) else MARGIN)) + extra
    if info is not None:
        info["layers"] = [x for x in ([i for i in layer if i in ids] for layer in res.layers) if x]
        info["across"] = direction in ("LR", "RL")
        if most and W > most:
            info["over"] = (W, int(most))

    dr = paint.Drawing(W, H, spec.get("title") or kind, spec.get("sub") or spec.get("title") or kind, projection=iso,
                       kind=f"isometric {'flow' if kind == 'flow' else 'architecture'} diagram", legible=True)
    dr.add(paint.paper(t, W, H, fig["paper"]), paint.marker_defs(t), *head)
    p = color(fig["paper"])
    shade = "#000000" if (.2126 * p.r + .7152 * p.g + .0722 * p.b) / 255 < .5 else sty.token("ink")
    depth = {g["id"]: _deep(g, groups) for g in groups}
    for g in sorted(groups, key=lambda g: depth[g["id"]]):  # a plate inside a plate lies flat in it
        x0, y0, x1, y1 = res.frames[g["id"]]
        gs = sty.group(g["id"])
        name = plain(str(g.get("name") or ""))
        box = (x0, y0, -LIP if not depth[g["id"]] else 0, x1, y1, 0)
        fill, stroke, width = _look(gs, fig["paper"])
        faces = box_faces(box, g["id"], (gs["fill"], mix(fill, shade, .10), mix(fill, shade, .18)), stroke, width or 1, owner=g["id"],
                          top={"data_group": g["id"], "data_name": name, "data_parent": g["parent"], "data_members": ",".join(g["all"])},
                          a11y={"name": name, "kind": "group"})
        dr.add(*(faces if not depth[g["id"]] else faces[:1]))
    pos = {n["id"]: (0, 0, n) for n in nodes}
    both = {}
    for e, eid, pts in drawn:
        es = sty.edge(eid)
        mid = sty.marker(es["stroke"])
        path = paint.edge_path(_round_poly([(round(x + ox, 1), round(y + oy, 1)) for x, y in pts], 6), es["stroke"], mid, eid, False,
                               {"data-from": e["from"], "data-to": e["to"], "data-label": e.get("label", ""), "data-id": eid},
                               width=es["stroke-width"], dash=es["dasharray"], arrow=e.get("arrow", "end"))
        if e.get("arrow") == "both":
            both.setdefault(es["stroke"], mid)
        path.a11y = {"name": _edge_name(pos, e), "kind": "arrow"}
        path.attach = {"from": {"node": e["from"]}, "to": {"node": e["to"]}}
        dr.add(path)
    _more_markers(dr, sty, both)
    texts = []
    for n in nodes:
        st = sty.node(n["id"])
        box = n["_box"]
        iso.solids[n["id"]] = box
        name = plain(str(n["name"]))
        cx, cy = iso.flat((box[0] + box[3]) / 2, (box[1] + box[4]) / 2, box[5])
        tint, dark = ((.13, .27), st["stroke"]) if n.get("focal") else ((.08, .16), shade)
        dr.add(*_faces(n["_solid"], n["_foot"], box, n["id"], _look(st, st["paper"]), dark, tint,
                       {"data_node": n["id"], "data_label": name, "data_cx": round(cx, 1), "data_cy": round(cy, 1),
                        "data_shape": {"octagon": "diamond", "disc": "oval"}.get(n["_solid"], "rect")},
                       {"name": name + (f", {plain(str(n['sub']))}" if n.get("sub") else ""),
                        "kind": {"octagon": "decision", "store": "store"}.get(n["_solid"], "block")}))
        if n["_icon"]:
            y = cy - (sum(r[3] for r in n["_rows"]) + ICON) / 2
            texts.append(paint.el("path", owner=n["id"], role="node.icon", d=ICONS[n["icon"]], fill="none", stroke=st["stroke"],
                                  transform=f"translate({paint.fmt(round(cx - 8, 1))},{paint.fmt(round(y, 1))})", stroke_width=1.3,
                                  stroke_linecap="round", stroke_linejoin="round"))
        for part, text, y, pitch in n["_rows"]:
            e = paint.text_el(text, st[part], n["id"], "node." + part, round(cx, 1), paint._baseline(cy + y, pitch, st[part]["font-size"]))
            e.attrs["data-face"] = n["id"]
            texts.append(e)
    for eid, (x0, y0, x1, y1) in pills:
        es = sty.edge(eid)
        text = paint.transformed(next(e["label"] for e, i, _ in drawn if i == eid), es["label"])
        texts.append(paint.el("rect", owner=eid, role="edge.label.pill", x=round(x0 + ox, 1), y=round(y0 + oy, 1), width=round(x1 - x0, 1),
                              height=PILL, rx=2, fill=_under((x0, y0, x1, y1), groups, res.frames, depth, sty, es["paper"])))
        texts.append(paint.text_el(text, es["label"], eid, "edge.label", round((x0 + x1) / 2 + ox, 1),
                                   paint._baseline(y0 + oy, PILL, es["label"]["font-size"])))
    for g, text, (x0, y0, x1, y1) in names:
        ts = sty.group(g["id"])["title"]
        texts.append(paint.text_el(text, ts, g["id"], "group.title", round((x0 + x1) / 2 + ox, 1),
                                   paint._baseline(y0 + oy, y1 - y0, ts["font-size"])))
    dr.add(*texts)
    _legend(dr, t, sty, W, H, extra, LEGEND_RULE, LEGEND_TEXT, sentence, spec)
    _owned_opacity(dr, sty)
    _fonts(dr, sty, embed)
    svg = dr.svg()
    if info is not None:
        info["drawing"] = dr
    return svg, W, H


def _look(st, paper):
    """A solid's fill as one opaque color (its faces are shaded from it), and its lines' color and width:
    a style's border if it has one, as in the flat view, else its stroke."""
    c = st["computed"]
    fill, sides = c.get("fill"), [c.get("border-" + side) for side in ("top", "right", "bottom", "left")]
    border = sides[0] if sides.count(sides[0]) == 4 else None  # a border of one side has no edge to go on
    if isinstance(fill, dict):  # a gradient: halfway between its ends
        fill = mix(fill["stops"][0][1].css, fill["stops"][-1][1].css, .5)
    else:
        fill = st["fill"]
    stroke, width = st["stroke"], c.get("stroke-width")
    if border:
        stroke, width = border["color"].css if border["color"] else stroke, border["width"]
    return _flat(fill, paper), stroke, width


def _flat(fill, paper):
    """A fill laid over the paper, as one opaque color."""
    from .style.parse import color
    try:
        c = color(fill)
    except Exception:
        return paper
    return mix(paper, c.css if c.a >= 1 else f"#{int(c.r + .5):02x}{int(c.g + .5):02x}{int(c.b + .5):02x}", c.a)


def _corners(f):
    return [(f[0], f[1]), (f[2], f[1]), (f[2], f[3]), (f[0], f[3])]


def _deep(g, groups):
    up = {x["id"]: x["parent"] for x in groups}
    k, at = 0, g["parent"]
    while at is not None and k < len(groups):
        k, at = k + 1, up.get(at)
    return k


def _under(rect, groups, frames, depth, sty, paper):
    """The color under a label: the innermost plate that holds its middle, else the paper."""
    x, y = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    flat = Iso()
    held = [g for g in groups if in_convex((x, y), [flat.flat(*p, 0) for p in _corners(frames[g["id"]])])]
    return sty.group(max(held, key=lambda g: depth[g["id"]])["id"])["fill"] if held else paper


def _reach(pts, floor, end, n, iso):
    """Carry an arrow's end from the side of its block's cell, on its way in, to where the block starts
    on the page. floor: the arrow's points on the floor; pts: the same on the page, changed in place."""
    k, before = (0, 1) if end == 0 else (len(floor) - 1, len(floor) - 2)
    (x, y), (u, v) = floor[k], floor[before]
    d = math.hypot(x - u, y - v)
    if not d:
        return
    far = iso.flat(x + (x - u) / d * n["_cell"], y + (y - v) / d * n["_cell"], 0)
    cut = clip_convex(pts[k], far, n["_seen"])
    if cut:
        pts[k] = tuple(a + (b - a) * cut[0] for a, b in zip(pts[k], far))


def _named(iso, f, w, h, taken, lines, plates):
    """Where a plate's name goes: a rectangle off one of its corners (left, right, back, front) or along
    its two back edges, the first that is clear, else the least crowded."""
    x0, y0, x1, y1 = f
    (lx, ly), (rx, ry), (bx, by), (fx, fy) = iso.flat(x0, y1, 0), iso.flat(x1, y0, 0), iso.flat(x0, y0, 0), iso.flat(x1, y1, 0)
    spots = [(bx - w / 2, by - h - 4)]
    for part in (.25, .5, .75):
        spots += [(bx + (lx - bx) * part - w - 6, by + (ly - by) * part - h - 2), (bx + (rx - bx) * part + 6, by + (ry - by) * part - h - 2)]
    spots += [(lx - w - 8, ly - h / 2), (rx + 8, ry - h / 2), (fx - w / 2, fy + LIP + 4)]
    best = None
    for k, (x, y) in enumerate(spots):
        rect = (x, y, x + w, y + h)
        score = (sum(_hits(rect, s) for s in taken), round(_run(rect, lines)), sum(_hits(rect, s) for s in plates), k)
        if best is None or score < best[0]:
            best = score, rect
    return best[1]

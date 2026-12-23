"""More `chart <kind>` renderers, as kinds.py's: 3D columns, sets, a mind map, shares of shares, targets,
causes by size, and dense clouds of points."""
import math

from ..errors import SpecError
from .._data import no_repeats
from .._draw import fmt_value
from .._theme import is_dark
from .._text import _text_w, _wrap_px, esc
from ._base import (
    FIXED, _mix, base, begin, cap, colors, finish, fit, heat, hit, line, objects, ordered, path, ramp, rect, refuse, room, table, text,
    ticks_for, tree_of, trail, x_axis, y_axis, dot,
)
from .kinds import _on, _rows_across


def _c_columns3d(opt):
    """Columns on a floor. No column hides another's top: they get lower, then stand further apart, until
    every value can be read."""
    from ..geom import depth_in_convex
    from ..iso import Iso, box_faces, hull
    rows = table(opt)
    no_repeats(rows, lambda r: (r["x"], r["y"]), "column")
    refuse(rows, lambda r: r["val"] < 0, "a val below 0", "a column stands on the floor: use 0 or more, or a heatmap")
    xs, ys = ordered(r["x"] for r in rows), ordered(r["y"] for r in rows)
    cap(opt, len(rows), "columns")
    most = max(r["val"] for r in rows) or 1
    said = {id(r): fmt_value(r["val"]) for r in rows}
    side = max(34, math.ceil(max(_text_w(s, 10) for s in said.values()) / 1.73 + 22))
    iso = Iso()

    def stand(tall, pitch):
        return [(xs.index(r["x"]) * pitch, ys.index(r["y"]) * pitch, 0, xs.index(r["x"]) * pitch + side,
                 ys.index(r["y"]) * pitch + side, max(1.5, r["val"] / most * tall)) for r in rows]

    def hides(boxes):
        lids = [[iso.flat(x, y, b[5]) for x, y in ((b[0], b[1]), (b[3], b[1]), (b[3], b[4]), (b[0], b[4]))] for b in boxes]
        walls = [iso.outline(b) for b in boxes]
        return any(a is not b and b[0] >= a[0] and b[1] >= a[1] and depth_in_convex(lid, wall) > .5
                   for a, lid in zip(boxes, lids) for b, wall in zip(boxes, walls))
    tall, pitch = 160.0, side + 12.0
    while hides(boxes := stand(tall, pitch)):
        if tall > 70:
            tall *= .9
        else:
            pitch += 6
    LX, LY = (len(xs) - 1) * pitch + side, (len(ys) - 1) * pitch + side
    pad = 14
    floor = (-pad, -pad, -6, LX + pad, LY + pad, 0)
    seen = hull([p for b in [floor, *boxes] for p in iso.corners(b)])
    beside = [max(_text_w(n, 11) for n in names) for names in (xs, ys)]
    left, right = min(p[0] for p in seen), max(p[0] for p in seen)
    top, low = min(p[1] for p in seen), max(p[1] for p in seen)
    left = min(left, iso.flat(side / 2, LY + pad, 0)[0] - 14 - beside[0])
    right = max(right, iso.flat(LX + pad, side / 2, 0)[0] + 14 + beside[1])
    W = room(opt, right - left + 56, 560)
    f = begin(opt, low - top + 12, left=28, right=28, W=W, least=FIXED)
    iso.ox, iso.oy = (W - right - left) / 2, f.oy - top
    t = f.t
    color = colors(opt, ys)
    shade = "#000000" if is_dark(t) else t["ink"]
    faces = box_faces(floor, "floor", [_mix(t["paper"], t["ink"], u) for u in (.05, .12, .18)], _mix(t["paper"], t["ink"], .3), 1)
    iso.solids["floor"] = floor
    for r, b in zip(rows, boxes):
        key = f"{r['x']}, {r['y']}"
        col = t["accent"] if hit(f, r["x"], r["y"]) else color[r["y"]]
        iso.solids[key] = b
        faces += box_faces(b, key, (col, _mix(col, shade, .16), _mix(col, shade, .32)), t["card"], .8, top={"data_label": key, "data_layer": "floor"})
    for e in iso.order(faces):
        e.attrs["points"] = " ".join(f"{x:.1f},{y:.1f}" for x, y in (iso.flat(*p) for p in e.pts3d))
        f.parts.append(e.svg())
    if opt["markers"]:
        for r, b in zip(rows, boxes):
            x, y = iso.flat((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, b[5])
            key = f"{r['x']}, {r['y']}"
            col = t["accent"] if hit(f, r["x"], r["y"]) else color[r["y"]]
            text(f, x, y + 3.6, said[id(r)], 10, _on(f, col), "middle", f' font-weight="600" data-face="{esc(key)}"')
    for i, n in enumerate(xs):
        x, y = iso.flat(i * pitch + side / 2, LY + pad, 0)
        text(f, x - 8, y + 14, n, 11, "ink", "end")
    for j, n in enumerate(ys):
        x, y = iso.flat(LX + pad, j * pitch + side / 2, 0)
        text(f, x + 8, y + 14, n, 11)
    return finish(f, len(rows), f"height = {opt['cols']['val']}")


def _c_venn(opt):
    sets = objects(opt["spec"], "sets", "venn")
    if len(sets) not in (2, 3):
        raise SpecError(f"venn has {len(sets)} sets, and 2 or 3 can be drawn", "leave some out, or use chart status: a row per item, a column per set")
    names = [str(s.get("name") or f"Set {k + 1}") for k, s in enumerate(sets)]
    where = {}  # item -> the sets it is in
    for k, s in enumerate(sets):
        items = s.get("items") or []
        if not isinstance(items, list):
            raise SpecError(f"the items of {names[k]} are not a list", 'write "items": ["one", "two"]')
        for it in items:
            where.setdefault(str(it), []).append(k)
    regions = {}
    for it, at in where.items():
        regions.setdefault(tuple(sorted(set(at))), []).append(it)
    three = len(sets) == 3
    r, away = 148, 92
    turns = [-math.pi / 2, math.pi / 6, math.pi * 5 / 6] if three else [math.pi, 0]
    f = begin(opt, (2 * r + away * 1.5 if three else 2 * r) + 44, left=28, right=28, W=room(opt, 640), least=FIXED)
    cx, cy = f.W / 2, f.oy + 22 + (r + away if three else r)
    color = colors(opt, names)
    at = [(cx + away * math.cos(a), cy + away * math.sin(a)) for a in turns]
    for (x, y), n in zip(at, names):
        f.parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color[n]}" fill-opacity="0.13" stroke="{color[n]}" stroke-width="1.6"/>')
    for k, n in enumerate(names):  # outside its circle
        if three and k == 0:
            text(f, cx, at[0][1] - r - 9, fit(f, n, 320, 13), 13, "ink", "middle", ' font-weight="600"')
        else:
            right = math.cos(turns[k]) > 0
            wide = f.W - 28 - (at[k][0] + r * .72) if right else at[k][0] - r * .72 - 28
            text(f, at[k][0] + r * (.72 if right else -.72) + (8 if right else -8), at[k][1] + (r * .8 if three else -r * .78),
                 fit(f, n, wide - 10, 13), 13, "ink", "start" if right else "end", ' font-weight="600"')
    left_out = 0
    for key, items in regions.items():
        if len(key) == len(sets):
            x, y, across, lines = cx, cy, 112 if not three else 88, 9 if not three else 5
        elif len(key) == 1:
            far = away + (70 if three else 78)
            a = turns[key[0]]
            x, y, across, lines = cx + far * math.cos(a), cy + far * math.sin(a), 132 if three else 128, 6 if three else 11
        else:
            a = turns[({0, 1, 2} - set(key)).pop()] + math.pi
            x, y, across, lines = cx + 98 * math.cos(a), cy + 98 * math.sin(a), 74, 4
        shown = items if len(items) <= lines else items[:lines - 1]
        rows = [fit(f, s, across, 11) for s in shown] + ([f"+{len(items) - len(shown)} more"] if len(items) > lines else [])
        left_out += len(items) - len(shown)
        for i, s in enumerate(rows):
            lit = i < len(shown) and hit(f, shown[i])
            text(f, x, y + (i - (len(rows) - 1) / 2) * 15 + 4, s, 11, "ink", "middle", ' font-weight="700"' if lit else "")
    if left_out:
        opt["warn"].append({"msg": f"{left_out} items did not fit and are counted, not named", "fix": "fewer items, or chart status: a row per item"})
    return finish(f, len(where))


def _c_mindmap(opt):
    rows = table(opt)
    nodes, roots = tree_of(rows)
    cap(opt, len(nodes), "nodes")
    if len(roots) != 1:
        raise SpecError(f"a mindmap has one center, and {len(roots)} nodes have no parent: " + ", ".join(n.name for n in roots[:4]),
                        "give all but one a parent")
    root = roots[0]

    def leaves(n):
        return sum(map(leaves, n.kids)) if n.kids else 1
    # the branches go around: the first ones down the right side, the rest down the left, half the leaves each
    half, sides, n_right = leaves(root) / 2, ([], []), 0
    for k in root.kids:
        on_right = n_right + leaves(k) / 2 <= half or not sides[0]
        sides[0 if on_right else 1].append(k)
        n_right += leaves(k) if on_right else 0
    size = {0: 14, 1: 12.5}
    pitch, gap, most = 26, 44, 190
    for n in nodes:
        n.size = size.get(_depth(n), 11.5)
        n.lines = _wrap_px(n.name, most, n.size, max_lines=2)
        if n.lines and n.lines[-1].endswith("…"):
            opt["warn"].append({"msg": f"the name '{n.name[:30]}' is cut to fit", "fix": "shorten it"})
        n.w = max([_text_w(s, n.size) for s in n.lines] or [0]) + 12

    def reach(n):  # how far a branch stretches from where it starts
        return gap + n.w + max(map(reach, n.kids), default=0)
    span = [max(map(reach, kids), default=0) for kids in sides]
    rows_of = [sum(leaves(k) for k in kids) for kids in sides]
    ph = max(max(rows_of) * pitch, 80)
    rw = root.w + 22
    W = room(opt, span[0] + span[1] + rw + 56, 560)
    f = begin(opt, ph, left=28, right=28, W=W, least=FIXED)
    root.x, root.y = 28 + (W - 56 - span[0] - span[1] - rw) / 2 + span[1] + rw / 2, f.oy + ph / 2
    color = colors(opt, [k.it["id"] for k in root.kids]) if len(root.kids) > 1 else {k.it["id"]: f.t["link"] for k in root.kids}

    def place(n, side, at, slot):
        n.way = 1 if side == 0 else -1
        n.at = at + n.way * gap  # the end of its line nearer the center
        if not n.kids:
            n.y = f.oy + (ph - rows_of[side] * pitch) / 2 + (slot + .5) * pitch
            return slot + 1
        for k in n.kids:
            slot = place(k, side, n.at + n.way * n.w, slot)
        n.y = (n.kids[0].y + n.kids[-1].y) / 2
        return slot
    for side, kids in enumerate(sides):
        slot = 0
        for k in kids:
            slot = place(k, side, root.x + (rw / 2 if side == 0 else -rw / 2), slot)

    def branch(n, x, y, col, w):
        rule = n.y + (9 if len(n.lines) < 2 else 14)
        end = n.at + n.way * n.w
        mid = (x + n.at) / 2
        path(f, f"M {x:.1f} {y:.1f} C {mid:.1f} {y:.1f} {mid:.1f} {rule:.1f} {n.at:.1f} {rule:.1f} H {end:.1f}", col, w)
        lit = hit(f, n.name)
        for i, s in enumerate(n.lines):
            text(f, n.at + n.way * 6, n.y + 4 + (i - (len(n.lines) - 1) / 2) * 13, s, n.size, "accent" if lit else "ink", "start" if n.way > 0 else "end",
                 ' font-weight="600"' if w > 2 or lit else "")
        for k in n.kids:
            branch(k, end, rule, col, max(1.2, w - .8))
    for k in root.kids:
        branch(k, root.x + (rw / 2 if k.way > 0 else -rw / 2), root.y, f.t["accent"] if hit(f, k.name) else color[k.it["id"]], 2.4)
    rh = 18 + 17 * len(root.lines)
    rect(f, root.x - rw / 2, root.y - rh / 2, rw, rh, "card", "ink", 1.4, f' rx="{min(rh / 2, 16):.0f}"')
    for i, s in enumerate(root.lines):
        text(f, root.x, root.y + 5 + (i - (len(root.lines) - 1) / 2) * 17, s, 14, "ink", "middle", ' font-weight="600"')
    return finish(f, len(nodes))


def _depth(n):
    d = 0
    while n.up:
        n, d = n.up, d + 1
    return d


def _c_mekko(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: (r["cat"], r["group"]), "cell")
    refuse(rows, lambda r: r["val"] < 0, "a val below 0", "a share needs 0 or more")
    cats, groups = ordered(r["cat"] for r in rows), ordered(r["group"] for r in rows)
    cap(opt, len(cats), "categories")
    cap(opt, len(groups), "groups")
    total = {c: sum(r["val"] for r in rows if r["cat"] == c) for c in cats}
    every = sum(total.values())
    empty = [c for c in cats if not total[c]]
    if empty:
        raise SpecError(f"{empty[0]} adds up to 0, so it has no shares", "leave it out, or check its values")
    color = colors(opt, groups)
    f = begin(opt, 320, left=56, right=28, key=[(color[g], g) for g in groups], under=34)
    x, gap, last = f.ox, 3, -1e9
    shared = f.pw - gap * (len(cats) - 1)
    for v in (0, 25, 50, 75, 100):
        text(f, f.ox - 8, f.oy + f.ph * (1 - v / 100) + 3, f"{v}%", 10, "muted", "end")
    for c in cats:
        w = shared * total[c] / every
        y = f.oy + f.ph
        for r in sorted((r for r in rows if r["cat"] == c), key=lambda r: groups.index(r["group"])):
            h = f.ph * r["val"] / total[c]
            y -= h
            col = f.t["accent"] if hit(f, c, r["group"]) else color[r["group"]]
            rect(f, x, y, w, h, col, "paper", .8)
            s = f"{round(r['val'] / total[c] * 100)}%"
            if opt["markers"] and h >= 16 and w >= _text_w(s, 10) + 6:
                text(f, x + w / 2, y + h / 2 + 3.6, s, 10, _on(f, col), "middle")
        name = f"{c} · {round(total[c] / every * 100)}%"
        wide = _text_w(name, 11)
        mid = min(x + w / 2, f.W - 16 - wide / 2)  # a narrow bar's name stands a line lower, if there is room
        if w >= wide:
            text(f, x + w / 2, f.oy + f.ph + 15, name, 11, "ink", "middle")
        elif mid - wide / 2 > last + 8:
            line(f, x + w / 2, f.oy + f.ph + 3, x + w / 2, f.oy + f.ph + 19, "muted")
            text(f, mid, f.oy + f.ph + 30, name, 11, "ink", "middle")
            last = mid + wide / 2
        else:
            f.cut.append(c)
        x += w + gap
    return finish(f, len(rows), f"width = share of all {opt['cols']['val']}")


def _c_bullet(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: r["cat"], "row")
    cap(opt, len(rows), "rows")
    c = opt["cols"]
    said = [f"{fmt_value(r['val'])} / {fmt_value(r['target'])}" for r in rows]
    f, x, ys = _rows_across(opt, rows, [v for r in rows for v in (r["val"], r["target"])], zero=True,
                            right=int(max(_text_w(s, 11) for s in said)) + 40, key=[("link", c["val"]), ("ink", f"{c['target']} (mark)")])
    for r, y, s in zip(rows, ys, said):
        a, b = sorted((x(0), x(r["val"])))
        rect(f, a, y - 6, b - a, 12, "accent" if hit(f, r["cat"]) else "link")
        rect(f, x(r["target"]) - 1.5, y - 10, 3, 20, "ink", "paper", 1)
        text(f, f.ox + f.pw + 14, y + 4, s, 11, "ink")
    line(f, x(0), f.oy, x(0), f.oy + f.ph)
    return finish(f, len(rows), f"{sum(r['val'] >= r['target'] for r in rows)} of {len(rows)} at or past {c['target']}")


def _c_pareto(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: r["cat"], "bar")
    refuse(rows, lambda r: r["val"] < 0, "a val below 0", "a share of the total needs 0 or more")
    cap(opt, len(rows), "categories")
    rows.sort(key=lambda r: -r["val"])
    total = sum(r["val"] for r in rows)
    if not total:
        raise SpecError("the vals add up to 0", "check the values")
    c = opt["cols"]["val"]
    f = begin(opt, 300, right=60, cats=[r["cat"] for r in rows], key=[("link", f"{c} (left)"), ("accent", "running share (right)")])
    y = y_axis(f, ticks_for([r["val"] for r in rows], zero=True, spare=True))
    share = y_axis(f, [0, 20, 40, 60, 80, 100], right=True)
    line(f, f.ox, share(80), f.ox + f.pw, share(80), "muted", 1, ' stroke-dasharray="4 4"')
    bw, run, pts = min(46, f.pw / len(rows) * .66), 0, []
    for r, x in zip(rows, f.xs):
        rect(f, x - bw / 2, y(r["val"]), bw, y(0) - y(r["val"]), "accent" if hit(f, r["cat"]) else "link")
        run += r["val"]
        pts.append((x, share(run / total * 100)))
    base(f, y(0))
    path(f, trail(pts), "accent")
    for x, v in pts:
        dot(f, x, v, 3.2, "accent")
    need = next(i for i in range(len(rows)) if sum(r["val"] for r in rows[:i + 1]) >= .8 * total - 1e-9) + 1
    return finish(f, len(rows), f"{need} of {len(rows)} make 80%")


def _c_hexbin(opt):
    rows = table(opt)
    c = opt["cols"]
    f = begin(opt, 360, xaxis=True, xname=c["x"], yname=c["y"], extra=34)
    y = y_axis(f, ticks_for([r["y"] for r in rows]))
    x = x_axis(f, [r["x"] for r in rows])
    r0 = 9.0
    dx, dy = r0 * math.sqrt(3), r0 * 1.5
    bins = {}
    for r in rows:  # the nearer of the two rows' closest centers
        px, py = x(r["x"]) - f.ox, y(r["y"]) - f.oy
        best = None
        for j in (math.floor(py / dy), math.floor(py / dy) + 1):
            i = round(px / dx - (j % 2) / 2)
            far = (px - (i + (j % 2) / 2) * dx) ** 2 + (py - j * dy) ** 2
            if best is None or far < best[0]:
                best = far, (i, j)
        bins[best[1]] = bins.get(best[1], 0) + 1
    most = max(bins.values())
    color = heat(f.t, 0, math.sqrt(most))  # a root scale: one crowded cell doesn't fade the rest
    f.parts.append(f'<clipPath id="plot"><rect x="{f.ox}" y="{f.oy}" width="{f.pw}" height="{f.ph}"/></clipPath><g clip-path="url(#plot)">')
    for (i, j), n in sorted(bins.items(), key=lambda b: (b[0][1], b[0][0])):
        cx, cy = f.ox + (i + (j % 2) / 2) * dx, f.oy + j * dy
        d = "M " + " L ".join(f"{cx + r0 * math.sin(k * math.pi / 3):.1f} {cy - r0 * math.cos(k * math.pi / 3):.1f}" for k in range(6)) + " Z"
        path(f, d, "paper", .6, color(math.sqrt(n))[0])
    f.parts.append("</g>")
    base(f, f.oy + f.ph)
    line(f, f.ox, f.oy, f.ox, f.oy + f.ph)
    ramp(f, f.ox, f.below + 12, 1, most)
    text(f, f.ox + 150, f.below + 20, "points in a cell", 10, "muted")
    return finish(f, len(rows))

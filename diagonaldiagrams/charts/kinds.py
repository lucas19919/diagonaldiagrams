"""The `chart <kind>` renderers. Each takes opt (render.render_chart) and returns (svg, width, height, count)."""
import math
from types import SimpleNamespace
from ..errors import SpecError
from .._data import date_ticks, no_repeats, number, say_date
from .._draw import _tail, arrow_label, assign_ports, fmt_value, markers, port_on, route_edge, tick_labels
from .._text import _text_w, _wrap_px, esc
from ..geo import check_places, map_close, map_open, shape
from ._base import (
    FIXED, base, begin, cap, colors, dot, finish, fit, gutter, heat, hit, line, objects, ordered, path, quartiles, ramp, rect,
    refuse, room, scale, spread, table, text, ticks_for, trail, tree_of, x_axis, y_axis,
)


# --- points and lines ---

def _c_bubble(opt):
    rows = table(opt)
    refuse(rows, lambda r: r["size"] < 0, "a size below 0", "size is an area: use 0 or more, or color in a scatter --group")
    cap(opt, len(rows), "points")
    names = ordered(r["group"] or "" for r in rows)
    cap(opt, len(names), "groups")
    color = colors(opt, names)
    c = opt["cols"]
    f = begin(opt, 320, xaxis=True, xname=c["x"], yname=c["y"], key=[(color[n], n or "no group") for n in names] if len(names) > 1 else ())
    y = y_axis(f, ticks_for([r["y"] for r in rows], spare=True))
    x = x_axis(f, [r["x"] for r in rows])
    most = max(r["size"] for r in rows) or 1
    for r in sorted(rows, key=lambda r: -r["size"]):  # the small ones on top
        lit = hit(f, r["group"], r["_row"][c["x"]])
        if lit or opt["markers"]:
            col = f.t["accent"] if lit else color[r["group"] or ""]
            f.parts.append(f'<circle cx="{x(r["x"]):.1f}" cy="{y(r["y"]):.1f}" r="{max(1, 22 * (r["size"] / most) ** 0.5):.2f}" '
                           f'fill="{col}" fill-opacity="0.8" stroke="{f.t["card"]}" stroke-width="1"/>')
    return finish(f, len(rows), f"largest dot: {c['size']} {fmt_value(most)}")


def _c_step(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: (r["group"] or "", str(r["_row"][opt["cols"]["x"]])), "x")
    names = ordered(r["group"] or "" for r in rows)
    cap(opt, len(names), "series")
    color = colors(opt, names)
    c = opt["cols"]
    f = begin(opt, 300, xaxis=True, xname=c["x"], yname=c["y"], key=[(color[n], n or "no group") for n in names] if len(names) > 1 else ())
    y = y_axis(f, ticks_for([r["y"] for r in rows]))
    x = x_axis(f, [r["x"] for r in rows], "x" in opt["dated"])
    for n in names:
        pts = sorted((r["x"], r["y"], r["_row"][c["x"]]) for r in rows if (r["group"] or "") == n)
        path(f, f"M {x(pts[0][0]):.1f} {y(pts[0][1]):.1f} " + " ".join(f"H {x(a):.1f} V {y(b):.1f}" for a, b, _ in pts[1:]), color[n])
        for a, b, raw in pts:
            dot(f, x(a), y(b), 3.2, color[n], hit(f, raw))
    return finish(f, len(rows))


def _c_slope(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: r["cat"], "line")
    cap(opt, len(rows), "lines")
    color = colors(opt, [r["cat"] for r in rows])
    ends = [[f"{r['cat']}  {fmt_value(r['a'])}" for r in rows], [fmt_value(r["b"]) for r in rows]]
    left = gutter(ends[0])
    f = begin(opt, max(260, 20 * len(rows)), left=left, right=left, yname=" ", extra=14, least=max(140, 20 * len(rows)))
    ticks = ticks_for([v for r in rows for v in (r["a"], r["b"])])
    y = scale(ticks[0], ticks[-1], f.oy + f.ph, f.oy)
    xs = (f.ox, f.ox + f.pw)
    for x, name in zip(xs, "ab"):
        line(f, x, f.oy, x, f.oy + f.ph, "rule")
        text(f, x, f.oy - 10, opt["cols"][name], 11, "muted", "middle")
    for r in rows:
        line(f, xs[0], y(r["a"]), xs[1], y(r["b"]), color[r["cat"]], 1.8)
        for x, v in zip(xs, (r["a"], r["b"])):
            dot(f, x, y(v), 3.4, color[r["cat"]])
    for x, name, labels, dx in zip(xs, "ab", ends, (-1, 1)):
        at = [y(r[name]) for r in rows]
        for r, y0, y1, lab in zip(rows, at, spread(at, 14), labels):
            if abs(y1 - y0) > 5:
                line(f, x + dx * 5, y0, x + dx * 11, y1, "soft", 0.8)
            text(f, x + dx * 13, y1 + 4, fit(f, lab, left - 20, 11), 11, "ink", "end" if dx < 0 else "start")
    return finish(f, len(rows))


def _c_bump(opt):
    rows = table(opt)
    refuse(rows, lambda r: r["rank"] < 1 or r["rank"] != int(r["rank"]), "a rank that is no whole number from 1 up", "rank 1 is the top")
    no_repeats(rows, lambda r: (r["x"], r["name"]), "rank of")
    names, xs = ordered(r["name"] for r in rows), ordered(r["x"] for r in rows)
    cap(opt, len(names), "names")
    color = colors(opt, names)
    f = begin(opt, 300, left=60, right=gutter(names), cats=xs, yname=opt["cols"]["rank"])
    lo, hi = min(r["rank"] for r in rows), max(r["rank"] for r in rows)
    y = scale(lo, hi, f.oy + 8, f.oy + f.ph - 8) if hi > lo else lambda v: f.oy + f.ph / 2
    every = max(1, math.ceil((hi - lo) / 12))
    for v in range(int(lo), int(hi) + 1, every):
        if opt["grid"]:
            line(f, f.ox, y(v), f.ox + f.pw, y(v), "rule")
        text(f, f.ox - 8, y(v) + 3, v, 10, "muted", "end")
    at = dict(zip(xs, f.xs))
    last = []
    for n in names:
        pts = sorted((at[r["x"]], y(r["rank"])) for r in rows if r["name"] == n)
        path(f, trail(pts), color[n])
        for px, py in pts:
            dot(f, px, py, 4, color[n])
        last.append(pts[-1])
    for n, (px, py), y1 in zip(names, last, spread([p[1] for p in last], 14)):
        text(f, f.ox + f.pw + 4, y1 + 4, fit(f, n, f.W - f.ox - f.pw - 12, 11), 11, color[n])
    return finish(f, len(rows))


def _c_quadrant(opt):
    rows = table(opt)
    cap(opt, len(rows), "points")
    c = opt["cols"]
    f = begin(opt, 320, xaxis=True, xname=c["x"], yname=c["y"])
    xs, ys = [r["x"] for r in rows], [r["y"] for r in rows]
    y = y_axis(f, ticks_for(ys, spare=True))
    x = x_axis(f, xs)
    mx, my = quartiles(xs)[1], quartiles(ys)[1]
    line(f, x(mx), f.oy, x(mx), f.oy + f.ph, "soft", 1.2, ' stroke-dasharray="4 3"')
    line(f, f.ox, y(my), f.ox + f.pw, y(my), "soft", 1.2, ' stroke-dasharray="4 3"')
    taken = [(x(r["x"]) - 5, y(r["y"]) - 5, x(r["x"]) + 5, y(r["y"]) + 5) for r in rows]
    taken += [(x(mx) - 1, f.oy, x(mx) + 1, f.oy + f.ph), (f.ox, y(my) - 1, f.ox + f.pw, y(my) + 1)]
    for r in rows:
        dot(f, x(r["x"]), y(r["y"]), 4.2, "link", hit(f, r["label"]))
        if r["label"]:
            _tag(f, x(r["x"]), y(r["y"]), r["label"], taken)
    return finish(f, len(rows), f"dashed: the medians, {fmt_value(mx)} and {fmt_value(my)}")


def _tag(f, x, y, s, taken):
    """Write s beside a dot where it touches no other dot or name. With no such place it counts as cut."""
    w = _text_w(s, 10)
    for tx, ty, anchor in ((x + 8, y + 4, "start"), (x - 8, y + 4, "end"), (x, y - 9, "middle"), (x, y + 16, "middle"),
                           (x + 7, y - 7, "start"), (x + 7, y + 14, "start"), (x - 7, y - 7, "end"), (x - 7, y + 14, "end")):
        x0 = tx - (w if anchor == "end" else w / 2 if anchor == "middle" else 0)
        b = (x0, ty - 9, x0 + w, ty + 2)
        if b[0] > f.ox and b[2] < f.W - 6 and b[1] > f.oy - 4 and b[3] < f.oy + f.ph and not any(
                b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3] for o in taken):
            taken.append(b)
            text(f, tx, ty, s, 10, "ink", anchor)
            return
    f.cut.append(s)


def _c_qq(opt):
    vals = sorted(r["val"] for r in table(opt))
    cap(opt, len(vals), "points")
    if len(vals) < 3:
        raise SpecError(f"qq needs 3 values or more, got {len(vals)}", "add rows")
    from statistics import NormalDist
    z = [NormalDist().inv_cdf((i + 0.5) / len(vals)) for i in range(len(vals))]
    f = begin(opt, 320, xaxis=True, xname="normal quantile", yname=opt["cols"]["val"])
    y = y_axis(f, ticks_for(vals))
    x = x_axis(f, z)
    q1, _, q3 = quartiles(vals)
    slope = (q3 - q1) / (2 * NormalDist().inv_cdf(0.75))
    mid = (q1 + q3) / 2
    ends = [(v, mid + slope * v) for v in (z[0], z[-1])]
    f.parts.append(f'<clipPath id="qq"><rect x="{f.ox}" y="{f.oy}" width="{f.pw}" height="{f.ph}"/></clipPath>')
    path(f, trail([(x(a), y(b)) for a, b in ends]), "accent", 1.2, extra=' clip-path="url(#qq)"')
    for a, b in zip(z, vals):
        dot(f, x(a), y(b), 3.2, "link")
    return finish(f, len(vals), "line through the quartiles")


# --- bars ---

def _c_stack(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: (r["cat"], r["group"]), "bar")
    cats, groups = ordered(r["cat"] for r in rows), ordered(r["group"] for r in rows)
    cap(opt, len(cats), "categories")
    cap(opt, len(groups), "groups")
    color = colors(opt, groups)
    f = begin(opt, 300, cats=cats, yname=opt["cols"]["val"], key=[(color[g], g) for g in groups])
    ends = {c: [sum(max(r["val"], 0) for r in rows if r["cat"] == c), sum(min(r["val"], 0) for r in rows if r["cat"] == c)] for c in cats}
    y = y_axis(f, ticks_for([v for e in ends.values() for v in e], zero=True, spare=True))
    bw = min(46, f.pw / len(cats) * 0.62)
    for c, x in zip(cats, f.xs):
        tops = [0, 0]
        for r in sorted((r for r in rows if r["cat"] == c), key=lambda r: groups.index(r["group"])):
            side = r["val"] < 0
            a, tops[side] = tops[side], tops[side] + r["val"]
            col = f.t["accent"] if hit(f, c) else color[r["group"]]
            rect(f, x - bw / 2, y(max(a, tops[side])), bw, abs(y(a) - y(tops[side])), col, "paper", 0.8)
        if opt["markers"] and not tops[1]:
            text(f, x, y(tops[0]) - 5, fmt_value(tops[0]), 10, "muted", "middle")
    base(f, y(0))
    return finish(f, len(rows))


def _c_waterfall(opt):
    rows = table(opt)
    cap(opt, len(rows), "steps")
    at, bars = 0.0, []
    for r in rows:
        whole = r["cat"].lower() in ("total", "net", "end")
        if whole and abs(r["val"] - at) > 1e-6 * max(1, abs(at)):
            opt["warn"].append({"msg": f"{r['cat']} is {fmt_value(r['val'])} but the steps before it add up to {fmt_value(at)}",
                                "fix": "correct the total, or add the missing step"})
        bars.append((r, 0.0, r["val"], True) if whole else (r, at, at + r["val"], False))
        at = bars[-1][2]
    f = begin(opt, 300, cats=[r["cat"] for r in rows], yname=opt["cols"]["val"])
    y = y_axis(f, ticks_for([v for b in bars for v in b[1:3]], zero=True, spare=True))
    bw = min(42, f.pw / len(rows) * 0.62)
    for i, (r, a, b, whole) in enumerate(bars):
        x = f.xs[i]
        col = "accent" if hit(f, r["cat"]) or (not whole and b < a) else "ink" if whole else "link"
        rect(f, x - bw / 2, y(max(a, b)), bw, abs(y(a) - y(b)), col)
        if i:
            level = bars[i - 1][2]
            line(f, f.xs[i - 1] + bw / 2, y(level), x - bw / 2, y(level), "soft", 1, ' stroke-dasharray="3 3"')
        if opt["markers"]:
            text(f, x, y(max(a, b)) - 5, ("" if whole or r["val"] < 0 else "+") + fmt_value(r["val"]), 10, "muted", "middle")
    base(f, y(0))
    return finish(f, len(rows))


def _c_histogram(opt):
    vals = [r["val"] for r in table(opt)]
    from .._draw import nice_ticks
    lo, hi = min(vals), max(vals)
    if lo == hi:
        lo, hi = lo - (abs(lo) or 1) / 2, hi + (abs(hi) or 1) / 2
    edges = nice_ticks(lo, hi, min(20, max(5, math.ceil(math.log2(len(vals)) + 1))))
    k, step = len(edges) - 1, edges[1] - edges[0]
    counts = [0] * k
    for v in vals:
        counts[min(k - 1, max(0, math.floor((v - edges[0]) / step + 1e-9)))] += 1
    f = begin(opt, 300, xaxis=True, xname=opt["cols"]["val"], yname="count")
    ticks = ticks_for([0, max(counts)], zero=True, spare=True)
    y = y_axis(f, ticks if ticks[1] >= 1 else range(max(counts) + 2))
    x = scale(edges[0], edges[-1], f.ox, f.ox + f.pw)
    for a, b, n in zip(edges, edges[1:], counts):
        rect(f, x(a) + 0.5, y(n), x(b) - x(a) - 1, y(0) - y(n), "link")
    labels = tick_labels(edges)
    every = 1 + int(max(_text_w(s, 10) for s in labels) + 8 > f.pw / k)
    for v, lab in list(zip(edges, labels))[::every]:
        text(f, x(v), f.oy + f.ph + 16, lab, 10, "muted", "middle")
    base(f, y(0))
    return finish(f, len(vals), f"bins of {fmt_value(step)}, each from its left edge up to its right")


def _c_funnel(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: r["cat"], "stage")
    refuse(rows, lambda r: r["val"] < 0, "a stage below 0", "a stage is a count: use 0 or more")
    cap(opt, len(rows), "stages")
    first = rows[0]["val"]
    if first == 0:
        raise SpecError("the first stage is 0, so nothing can be a share of it", "start with the largest stage")
    left = gutter([r["cat"] for r in rows], 12)
    f = begin(opt, len(rows) * 44, left=left, right=130, least=len(rows) * 28)
    step = f.ph / len(rows)
    bh = step * 34 / 44
    most = max(r["val"] for r in rows)
    for i, r in enumerate(rows):
        y, w = f.oy + i * step, f.pw * r["val"] / most
        x = f.ox + (f.pw - w) / 2
        rect(f, x, y, w, bh, "accent" if hit(f, r["cat"]) else "link")
        text(f, f.ox - 12, y + bh / 2 + 4, fit(f, r["cat"], left - 20, 12), 12, "ink", "end")
        if opt["markers"]:
            text(f, f.ox + f.pw + 12, y + bh / 2 + 4, f"{fmt_value(r['val'])} · {fmt_value(round(r['val'] / first * 100, 1))}%", 12)
    return finish(f, len(rows), "share of the first stage")


def _c_combo(opt):
    rows = table(opt)
    cap(opt, len(rows), "points")
    c = opt["cols"]
    f = begin(opt, 300, right=72, cats=[r["x"] for r in rows], key=[("link", f"{c['bar']} (left)"), ("accent", f"{c['line']} (right)")])
    y = y_axis(f, ticks_for([r["bar"] for r in rows], zero=True, spare=True))
    y2 = y_axis(f, ticks_for([r["line"] for r in rows]), right=True)
    bw = min(28, f.pw / len(rows) * 0.5)
    for r, x in zip(rows, f.xs):
        rect(f, x - bw / 2, y(max(r["bar"], 0)), bw, abs(y(r["bar"]) - y(0)), "link")
    base(f, y(0))
    path(f, trail([(x, y2(r["line"])) for r, x in zip(rows, f.xs)]), "accent")
    for r, x in zip(rows, f.xs):
        dot(f, x, y2(r["line"]), 3.4, "accent", hit(f, r["x"]))
    return finish(f, len(rows))


def _c_candle(opt):
    rows = table(opt)
    refuse(rows, lambda r: not r["low"] <= min(r["open"], r["close"]) <= max(r["open"], r["close"]) <= r["high"],
           "open or close outside low to high", "low is the smallest of the four and high the largest")
    cap(opt, len(rows), "candles")
    f = begin(opt, 300, cats=[r["x"] for r in rows], key=[("link", "closed up"), ("accent", "closed down")])
    y = y_axis(f, ticks_for([r[k] for r in rows for k in ("low", "high")]))
    base(f, f.oy + f.ph)
    bw = min(14, f.pw / len(rows) * 0.6)
    for r, x in zip(rows, f.xs):
        col = "accent" if r["close"] < r["open"] else "link"
        line(f, x, y(r["high"]), x, y(r["low"]), col, 1.2)
        top = y(max(r["open"], r["close"]))
        rect(f, x - bw / 2, top, bw, max(1, y(min(r["open"], r["close"])) - top), col)
    return finish(f, len(rows))


# --- rows across ---

def _rows_across(opt, rows, vals, right=36, key=(), zero=False):
    """A figure with one line per row, its name on the left and a value axis below. Returns f, x and the rows' ys."""
    names = [r["cat"] for r in rows]
    left = gutter(names)
    f = begin(opt, max(120, len(rows) * 30), left=left, right=right, xaxis=True, key=key, least=len(rows) * 22)
    x = x_axis(f, vals, zero=zero)
    ys = [f.oy + (i + 0.5) * f.ph / len(rows) for i in range(len(rows))]
    for y, n in zip(ys, names):
        text(f, f.ox - 10, y + 4, fit(f, n, left - 18, 11), 11, "ink", "end")
    return f, x, ys


def _c_dumbbell(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: r["cat"], "row")
    cap(opt, len(rows), "rows")
    c = opt["cols"]
    f, x, ys = _rows_across(opt, rows, [v for r in rows for v in (r["a"], r["b"])], key=[("muted", c["a"]), ("link", c["b"])])
    for r, y in zip(rows, ys):
        lit = hit(f, r["cat"])
        line(f, x(r["a"]), y, x(r["b"]), y, "accent" if lit else "soft", 2)
        dot(f, x(r["a"]), y, 5, "muted")
        dot(f, x(r["b"]), y, 5, "link", lit)
    return finish(f, len(rows))


def _c_forest(opt):
    rows = table(opt)
    refuse(rows, lambda r: not r["lo"] <= r["est"] <= r["hi"], "an estimate outside its interval", "lo is at most est, and est at most hi")
    cap(opt, len(rows), "rows")
    said = [f"{fmt_value(r['est'])} [{fmt_value(r['lo'])}, {fmt_value(r['hi'])}]" for r in rows]
    f, x, ys = _rows_across(opt, rows, [v for r in rows for v in (r["lo"], r["hi"])], right=int(max(_text_w(s, 11) for s in said)) + 40)
    if x(0) >= f.ox and x(0) <= f.ox + f.pw:
        line(f, x(0), f.oy, x(0), f.oy + f.ph, "muted", 1.2, ' stroke-dasharray="3 3"')
    for r, y, s in zip(rows, ys, said):
        lit = hit(f, r["cat"])
        col = "accent" if lit else "link"
        line(f, x(r["lo"]), y, x(r["hi"]), y, col, 1.4)
        for v in (r["lo"], r["hi"]):
            line(f, x(v), y - 4, x(v), y + 4, col, 1.4)
        dot(f, x(r["est"]), y, 4.2, col, lit)
        text(f, f.ox + f.pw + 14, y + 4, s, 11)
    return finish(f, len(rows))


def _c_gantt(opt):
    rows = table(opt)
    if len(opt["dated"] & {"start", "end"}) == 1:
        raise SpecError("start and end mix dates with numbers", "use dates for both, or numbers for both")
    refuse(rows, lambda r: r["end"] < r["start"], "a task that ends before it starts", "swap start and end, or fix the date")
    cap(opt, len(rows), "tasks")
    names = [r["name"] for r in rows]
    left = gutter(names)
    f = begin(opt, len(rows) * 30, left=left, right=40, xaxis=True, least=len(rows) * 22)
    x = x_axis(f, [v for r in rows for v in (r["start"], r["end"])], "start" in opt["dated"])
    for i, r in enumerate(rows):
        y, col = f.oy + (i + 0.5) * f.ph / len(rows), "accent" if hit(f, r["name"]) else "link"
        if r["start"] == r["end"]:
            path(f, f"M {x(r['start']):.1f} {y - 8:.1f} l 8 8 l -8 8 l -8 -8 Z", fill=col)
        else:
            rect(f, x(r["start"]), y - 8, x(r["end"]) - x(r["start"]), 16, col, extra=' rx="2"')
        text(f, f.ox - 10, y + 4, fit(f, r["name"], left - 18, 11), 11, "ink", "end")
    return finish(f, len(rows))


# --- distributions ---

def _by_group(opt):
    """name -> values, and the axis they share."""
    groups = {}
    for r in table(opt):
        groups.setdefault(r["group"], []).append(r["val"])
    cap(opt, len(groups), "groups")
    f = begin(opt, 300, cats=list(groups), yname=opt["cols"]["val"])
    y = y_axis(f, ticks_for([v for vals in groups.values() for v in vals]))
    base(f, f.oy + f.ph)
    return f, y, groups, sum(map(len, groups.values()))


def _whiskers(vals):
    """q1, median, q3, the last values within 1.5 IQR of the box, and the values past them."""
    q1, med, q3 = quartiles(vals)
    reach = 1.5 * (q3 - q1)
    near = [v for v in vals if q1 - reach <= v <= q3 + reach]
    return q1, med, q3, min(near), max(near), [v for v in vals if v < min(near) or v > max(near)]


def _c_box(opt):
    f, y, groups, n = _by_group(opt)
    bw = min(36, f.pw / len(groups) * 0.45)
    for x, (name, vals) in zip(f.xs, groups.items()):
        q1, med, q3, lo, hi, far = _whiskers(vals)
        col = "accent" if hit(f, name) else "link"
        for a, b in ((lo, q1), (q3, hi)):
            line(f, x, y(a), x, y(b), col, 1.2)
        for v in (lo, hi):
            line(f, x - 8, y(v), x + 8, y(v), col, 1.2)
        rect(f, x - bw / 2, y(q3), bw, y(q1) - y(q3), "card", col, 1.4)
        line(f, x - bw / 2, y(med), x + bw / 2, y(med), col, 2)
        for v in far:
            dot(f, x, y(v), 2.8, col)
    return finish(f, n)


def _c_violin(opt):
    f, y, groups, n = _by_group(opt)
    cap(opt, n, "values")
    half = min(34, f.pw / len(groups) * 0.38)
    for x, (name, vals) in zip(f.xs, groups.items()):
        col = f.t["accent"] if hit(f, name) else f.t["link"]
        mean = sum(vals) / len(vals)
        sd = (sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5
        if len(vals) < 5 or sd == 0:
            for v in vals:
                f.parts.append(f'<circle cx="{x:.1f}" cy="{y(v):.1f}" r="3.4" fill="{col}" fill-opacity="0.6"/>')
            continue
        q1, med, q3, lo, hi, _ = _whiskers(vals)
        wide = 1.06 * sd * len(vals) ** -0.2
        at = [min(vals) + (max(vals) - min(vals)) * j / 40 for j in range(41)]
        dens = [sum(math.exp(-0.5 * ((a - v) / wide) ** 2) for v in vals) for a in at]
        side = [(half * d / max(dens), y(a)) for a, d in zip(at, dens)]
        pts = [(x + w, py) for w, py in side] + [(x - w, py) for w, py in reversed(side)]
        path(f, trail(pts) + " Z", col, 1.2, col, ' fill-opacity="0.22"')
        line(f, x, y(lo), x, y(hi), "ink", 1.2)
        rect(f, x - 5, y(q3), 10, y(q1) - y(q3), "card", "ink")
        line(f, x - 5, y(med), x + 5, y(med), "ink", 2)
    return finish(f, n, "each shape is as wide as its own peak")


def _c_strip(opt):
    f, y, groups, n = _by_group(opt)
    room = f.pw / len(groups) * 0.45
    for x, (name, vals) in zip(f.xs, groups.items()):
        cap(opt, len(vals), "dots")
        lit, placed, hidden = hit(f, name), [], 0
        for v in sorted(vals):
            py = y(v)
            near = [(px, qy) for px, qy in placed[-120:] if py - 7 < qy < py + 7]
            for k in range(2 * int(room / 3.5) + 1):
                px = x + (k + 1) // 2 * 3.5 * (1 if k % 2 else -1)
                if all((px - a) ** 2 + (py - b) ** 2 >= 47 for a, b in near):
                    break
            else:
                px, hidden = x, hidden + 1
            placed.append((px, py))
            f.parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="{f.t["accent" if lit else "link"]}" fill-opacity="0.75"/>')
        if hidden:
            opt["warn"].append({"msg": f"{hidden} dots of {name!r} lie on others: more equal values than fit side by side",
                                "fix": "chart violin or box shows this many values better"})
    return finish(f, n)


# --- shares and grids ---

def _c_pie(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: r["cat"], "slice")
    refuse(rows, lambda r: r["val"] < 0, "a slice below 0", "a share can't be negative; use bar or waterfall")
    cap(opt, len(rows), "slices")
    total = sum(r["val"] for r in rows)
    if total == 0:
        raise SpecError("every slice is 0", "a pie needs at least one value above 0")
    color = colors(opt, [r["cat"] for r in rows])
    names = min(200, max(_text_w(r["cat"], 12) for r in rows) + 2)
    f = begin(opt, max(260, len(rows) * 24 + 20), left=40, right=40, W=room(opt, 470 + names), least=max(180, len(rows) * 24))
    cy, r0 = f.oy + f.ph / 2, min(f.ph / 2 - 10, (f.W - 310 - names) / 2) if opt["width"] else 120
    cx, a = f.ox + r0 + 40, -math.pi / 2
    for i, r in enumerate(rows):
        share, col = r["val"] / total, color[r["cat"]]
        b = a + share * math.tau
        if share > 0.9999:
            f.parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r0:g}" fill="{col}"/>')
        elif share:
            (x0, y0), (x1, y1) = ((cx + r0 * math.cos(v), cy + r0 * math.sin(v)) for v in (a, b))
            path(f, f"M {cx:.1f} {cy:.1f} L {x0:.1f} {y0:.1f} A {r0:g} {r0:g} 0 {int(share > 0.5)} 1 {x1:.1f} {y1:.1f} Z", "paper", 1.2, col)
        a = b
        y = cy + (i - (len(rows) - 1) / 2) * 24
        x = cx + r0 + 60
        said = f"{fmt_value(r['val'])} · {'under 1' if 0 < share < 0.005 else f'{share * 100:.0f}'}%"
        rect(f, x, y - 9, 11, 11, col)
        text(f, x + 20, y + 1, fit(f, r["cat"], f.W - x - 170, 12), 12)
        text(f, f.W - 40, y + 1, said, 12, "muted", "end")
    return finish(f, len(rows), f"total {fmt_value(total)}")


def _c_treemap(opt):
    rows = table(opt)
    for r in rows:
        r["id"] = r["name"]
    refuse(rows, lambda r: (r["val"] or 0) < 0, "a value below 0", "an area can't be negative")
    nodes, roots = tree_of(rows)
    cap(opt, len(nodes), "nodes")
    missing = [n.name for n in nodes if not n.kids and n.it["val"] is None]
    if missing:
        opt["warn"].append({"msg": f"{len(missing)} left out: no value for {', '.join(missing[:3])}", "fix": "give each leaf a val"})

    def add(n):
        n.sum = sum(add(k) for k in n.kids) if n.kids else n.it["val"] or 0
        if n.kids and n.it["val"] and abs(n.it["val"] - n.sum) > 1e-6 * max(1, n.sum):
            opt["warn"].append({"msg": f"{n.name} says {fmt_value(n.it['val'])} but what is in it adds up to {fmt_value(n.sum)}, which is drawn",
                                "fix": "leave its val blank, or add the rest as a leaf"})
        return n.sum
    total = sum(add(n) for n in roots)
    if not total:
        raise SpecError("every value is 0 or blank", "a treemap needs at least one leaf above 0")
    tops = roots
    while len(tops) == 1 and tops[0].kids:  # a lone root says nothing: color by what it holds
        tops = tops[0].kids
    color = colors(opt, [n.name for n in tops])
    f = begin(opt, 360, left=28, right=28, key=[(color[n.name], f"{n.name} {fmt_value(n.sum)}") for n in tops] if any(n.kids for n in tops) else ())

    def lay(ns, x, y, w, h, col, above):
        ns = sorted((n for n in ns if n.sum), key=lambda n: -n.sum)
        if not ns:
            return
        if len(ns) == 1:
            n = ns[0]
            if n.kids:
                return lay(n.kids, x, y, w, h, color.get(n.name, col) if n in tops else col, above + [n.name] if n not in tops else [])
            col = color[n.name] if n in tops else col
            rect(f, x, y, w, h, "accent" if hit(f, n.name) else col, "paper", 1.5, ' fill-opacity="0.85"')
            name = " / ".join(above + [n.name])
            if _text_w(n.name, 11) + 12 <= w and h >= 20:
                text(f, x + 6, y + 15, name if _text_w(name, 11) + 12 <= w else n.name, 11, _on(f, col))
                if opt["markers"] and h >= 34 and _text_w(fmt_value(n.sum), 10) + 12 <= w:
                    text(f, x + 6, y + 29, fmt_value(n.sum), 10, _on(f, col))
            else:
                f.cut.append(n.name)
            return
        half, cum, i = sum(n.sum for n in ns) / 2, ns[0].sum, 1
        while i < len(ns) - 1 and cum + ns[i].sum <= half:
            cum += ns[i].sum
            i += 1
        u = cum / (half * 2)
        if w >= h:
            lay(ns[:i], x, y, w * u, h, col, above), lay(ns[i:], x + w * u, y, w * (1 - u), h, col, above)
        else:
            lay(ns[:i], x, y, w, h * u, col, above), lay(ns[i:], x, y + h * u, w, h * (1 - u), col, above)
    lay(tops, f.ox, f.oy, f.pw, f.ph, "link", [])
    return finish(f, sum(not n.kids for n in nodes), f"total {fmt_value(total)}")


def _on(f, col):
    """Ink or paper, whichever reads on col."""
    def light(c):
        r, g, b = (int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        return 0.3 * r + 0.59 * g + 0.11 * b
    lum = light(f.t.get(col, col))
    return max((f.t["ink"], f.t["card"]), key=lambda c: abs(light(c) - lum))


def _grid(opt, rows, ph=36, key=()):
    """A figure of cells: r["y"] down the left and r["x"] along the bottom. Returns f and each cell's box by (x, y)."""
    no_repeats(rows, lambda r: (r["x"], r["y"]), "cell")
    xs, ys = ordered(r["x"] for r in rows), ordered(r["y"] for r in rows)
    cap(opt, len(xs) * len(ys), "cells")
    left = gutter(ys)
    f = begin(opt, len(ys) * ph, left=left, right=28, cats=xs, key=key, extra=30 if not key else 0, least=len(ys) * 22)
    ph = f.ph / len(ys)
    w = f.pw / len(xs)
    for i, y in enumerate(ys):
        text(f, f.ox - 10, f.oy + (i + 0.5) * ph + 4, fit(f, y, left - 18, 11), 11, "ink", "end")
    return f, {(x, y): (f.ox + i * w + 1, f.oy + j * ph + 1, w - 2, ph - 2) for i, x in enumerate(xs) for j, y in enumerate(ys)}


def _c_heatmap(opt):
    rows = table(opt)
    f, cells = _grid(opt, rows)
    lo, hi = min(r["val"] for r in rows), max(r["val"] for r in rows)
    color = heat(f.t, lo, hi)
    said = {(r["x"], r["y"]): fmt_value(r["val"]) for r in rows}
    w = next(iter(cells.values()))[2]
    write = opt["markers"] and max(_text_w(s, 10) for s in said.values()) + 4 <= w
    for r in rows:
        x, y, _, h = cells.pop((r["x"], r["y"]))
        col, dark = color(r["val"])
        rect(f, x, y, w, h, col, "accent" if hit(f, r["x"], r["y"]) else None, 2)
        if write:
            text(f, x + w / 2, y + h / 2 + 4, said[r["x"], r["y"]], 10, "card" if dark else "ink", "middle")
    for x, y, _, h in cells.values():
        rect(f, x, y, w, h, "none", "rule")
    ramp(f, f.ox, f.below + 10, lo, hi)
    return finish(f, len(rows), f"{len(cells)} empty cells have no row" if cells else "")


def _c_status(opt):
    rows = table(opt)
    known = {"ok": "ok", "up": "ok", "good": "ok", "warn": "warn", "warning": "warn", "down": "down", "bad": "down",
             "fail": "down", "failed": "down", "other": "other"}
    refuse(rows, lambda r: r["state"].lower() not in known, "a state that is none of ok, warn, down, other",
           "use one of those; other is for anything else")
    look = {"ok": "link", "warn": "accent", "down": "ink", "other": "card"}
    rows = [dict(r, x=r["col"], y=r["row"]) for r in rows]
    f, cells = _grid(opt, rows, key=[(opt["t"][look[s]], s) for s in look])
    for r in rows:
        x, y, w, h = cells[r["x"], r["y"]]
        s = known[r["state"].lower()]
        rect(f, x + 1, y + 1, w - 2, h - 2, look[s], "accent" if hit(f, r["x"], r["y"], s) else "rule", 1, ' rx="3"')
        if w >= 40:
            text(f, x + w / 2, y + h / 2 + 4, s, 10, _on(f, f.t[look[s]]), "middle")
    return finish(f, len(rows))


def _c_calendar(opt):
    rows = table(opt)
    for r in rows:
        r["date"] = int(r["date"])
    no_repeats(rows, lambda r: say_date(r["date"]), "day")
    first = min(r["date"] for r in rows)
    first -= (first - 1) % 7  # the Monday of the first week: day 1 of year 1 was one
    last = max(r["date"] for r in rows)
    weeks = (last - first) // 7 + 1
    cap(opt, weeks, "weeks")
    f = begin(opt, 7 * 17, left=56, right=28, W=room(opt, 90 + weeks * 17), extra=36, yname=" ", least=FIXED)
    lo, hi = min(r["val"] for r in rows), max(r["val"] for r in rows)
    color, val = heat(f.t, lo, hi), {r["date"]: r["val"] for r in rows}
    for i in (0, 2, 4):
        text(f, f.ox - 6, f.oy + i * 17 + 11, ("Mon", "", "Wed", "", "Fri")[i], 10, "muted", "end")
    end = -40
    for v, lab in date_ticks(first, last + 1, weeks / 4.3 + 2) if weeks > 6 else [(first, say_date(first))]:
        x = f.ox + (v - first) // 7 * 17
        if x - end >= 6:
            text(f, x, f.oy - 8, lab, 10, "muted")
            end = x + _text_w(lab, 10)
    for d in range(first, last + 1):
        x, y = f.ox + (d - first) // 7 * 17, f.oy + (d - first) % 7 * 17
        rect(f, x, y, 14, 14, color(val[d])[0] if d in val else "none", None if d in val else "rule", 1, ' rx="2"')
    ramp(f, f.ox, f.below + 12, lo, hi, 120)
    return finish(f, len(rows), f"{say_date(min(val))} to {say_date(last)}; an outline is a day without a row")


def _c_radar(opt):
    rows = table(opt)
    no_repeats(rows, lambda r: (r["axis"], r["series"]), "value")
    axes, names = ordered(r["axis"] for r in rows), ordered(r["series"] for r in rows)
    if len(axes) < 3:
        raise SpecError(f"radar needs 3 axes or more, got {len(axes)}", "use bar for one or two")
    cap(opt, len(axes), "axes")
    cap(opt, len(names), "series")
    val = {(r["axis"], r["series"]): r["val"] for r in rows}
    gaps = [f"{a} of {n}" for n in names for a in axes if (a, n) not in val]
    if gaps:
        opt["warn"].append({"msg": f"no value for {', '.join(gaps[:4])}{' ...' if len(gaps) > 4 else ''}: the outline is open there",
                            "fix": "add the rows"})
    color = colors(opt, names)
    f = begin(opt, 380, left=40, right=40, W=room(opt, 480), key=[(color[n], n) for n in names] if len(names) > 1 else ())
    ticks = ticks_for(list(val.values()), zero=True)
    cx, cy = f.W / 2, f.oy + f.ph / 2 + 4
    far = min((f.ph - 80) / 2, f.W / 2 - 90)
    r = scale(ticks[0], ticks[-1], 0, far)

    def at(i, v):
        a = -math.pi / 2 + i * math.tau / len(axes)
        return cx + r(v) * math.cos(a), cy + r(v) * math.sin(a)
    for i, a in enumerate(axes):
        x, y = at(i, ticks[-1])
        line(f, cx, cy, x, y, "rule")
        dx, dy = (x - cx) / far, (y - cy) / far
        text(f, x + dx * 14, y + dy * 14 + 4, fit(f, a, f.W / 2 - far - 30 if abs(dx) > 0.3 else 240, 11), 11, "ink",
             "middle" if abs(dx) < 0.3 else "start" if dx > 0 else "end")
    for v, lab in zip(ticks, tick_labels(ticks)):
        path(f, trail([at(i, v) for i in range(len(axes))]) + " Z", "rule", 1)
        text(f, cx + 4, at(0, v)[1] + 11, lab, 10, "muted")
    for n in names:
        pts = [at(i, val[a, n]) if (a, n) in val else None for i, a in enumerate(axes)]
        if None not in pts:
            path(f, trail(pts) + " Z", color[n], 1.8, color[n], ' fill-opacity="0.14"')
        else:
            for p, q in zip(pts, pts[1:] + pts[:1]):
                if p and q:
                    path(f, trail([p, q]), color[n], 1.8)
        for p in pts:
            if p:
                dot(f, *p, 3.2, color[n])
    return finish(f, len(rows))


# --- flows ---

def _c_sankey(opt):
    rows = table(opt)
    refuse(rows, lambda r: r["val"] <= 0, "a flow of 0 or less", "leave the row out, or turn src and dst round")
    refuse(rows, lambda r: r["src"] == r["dst"], "a flow from a node to itself", "leave it out")
    cap(opt, len(rows), "links")
    names = ordered(n for r in rows for n in (r["src"], r["dst"]))
    col = {}
    left = list(names)
    while left:  # a node stands one column past the last one that feeds it
        ready = [n for n in left if all(r["src"] in col for r in rows if r["dst"] == n)]
        if not ready:
            raise SpecError(f"the flows run in a circle through {', '.join(left[:4])}", "a sankey goes one way: rename the later stage, or use flow")
        for n in ready:
            col[n] = max((col[r["src"]] + 1 for r in rows if r["dst"] == n), default=0)
        left = [n for n in left if n not in col]
    cols = [[n for n in names if col[n] == c] for c in range(max(col.values()) + 1)]
    for _ in range(6):  # put each node level with what it is joined to, so ribbons cross less
        for near, far, order in (("dst", "src", cols[1:]), ("src", "dst", cols[-2::-1])):
            for c in order:
                place = {n: i / len(k) for k in cols for i, n in enumerate(k)}

                def level(n):
                    ws = [(place[r[far]], r["val"]) for r in rows if r[near] == n]
                    return sum(p * w for p, w in ws) / sum(w for _, w in ws) if ws else place[n]
                c.sort(key=level)
    out = {n: sum(r["val"] for r in rows if r["src"] == n) for n in names}
    into = {n: sum(r["val"] for r in rows if r["dst"] == n) for n in names}
    weight = {n: max(out[n], into[n]) for n in names}
    lw = [gutter(cols[c], 12, 200) + 10 for c in (0, -1)]
    f = begin(opt, max(300, 30 * max(map(len, cols))), left=lw[0], right=lw[1], W=room(opt, max(sum(lw) + len(cols) * 90, 0 if opt["width"] else 160 + len(cols) * 210), 780), least=max(140, 24 * max(map(len, cols))))
    gap, nw = 14, 12
    k = min((f.ph - gap * (len(c) - 1)) / sum(weight[n] for n in c) for c in cols)
    top, at = {}, {}
    for i, c in enumerate(cols):
        y = f.oy + (f.ph - sum(weight[n] * k for n in c) - gap * (len(c) - 1)) / 2
        for n in c:
            top[n], at[n] = y, f.ox + i * (f.pw - nw) / (len(cols) - 1)
            y += weight[n] * k + gap
    sources = [n for n in names if out[n]]
    color = colors(opt, sources)
    ends = {}
    for side, other in (("src", "dst"), ("dst", "src")):
        used = dict(top)
        for r in sorted(rows, key=lambda r: top[r[other]]):
            ends[r["_at"], side] = used[r[side]]
            used[r[side]] += r["val"] * k
    for r in rows:
        x0, x1, h = at[r["src"]] + nw, at[r["dst"]], r["val"] * k
        a, b, m = ends[r["_at"], "src"], ends[r["_at"], "dst"], (x0 + x1) / 2
        lit = hit(f, r["src"], r["dst"])
        path(f, f"M {x0:.1f} {a:.1f} C {m:.1f} {a:.1f} {m:.1f} {b:.1f} {x1:.1f} {b:.1f} L {x1:.1f} {b + h:.1f} "
                f"C {m:.1f} {b + h:.1f} {m:.1f} {a + h:.1f} {x0:.1f} {a + h:.1f} Z",
             fill="accent" if lit else color[r["src"]], extra=' fill-opacity="0.55"')
    for n in names:
        x, y, h = at[n], top[n], weight[n] * k
        rect(f, x, y, nw, h, "ink")
        said = f"{n} {fmt_value(weight[n])}" if opt["markers"] else n
        if col[n] == 0 or col[n] == len(cols) - 1:
            first = col[n] == 0
            text(f, x - 10 if first else x + nw + 10, y + h / 2 + 4, fit(f, said, lw[0 if first else 1] - 24, 12), 12, "ink",
                 "end" if first else "start")
        else:
            text(f, x + nw + 8, y + h / 2 + 4, said, 12, "ink", "start", f' stroke="{f.t["paper"]}" stroke-width="3.5" paint-order="stroke fill"')
    return finish(f, len(rows))


def _box(f, x, y, w, h, node, name, sub="", lit=False):
    """A named box centered on x, y. Its name wraps to two lines."""
    rect(f, x - w / 2, y - h / 2, w, h, "accent_tint" if lit else "card", "accent" if lit else "ink", 1.5 if lit else 1.1,
         f' rx="2" data-node="{esc(node)}" data-label="{esc(name)}"')
    lines = _wrap_px(name, w - 14, 12, max_lines=1 if sub else 2)
    if lines and lines[-1].endswith("…"):
        f.cut.append(name)
    rows = [(s, 12, "ink") for s in lines] + ([(fit(f, sub, w - 12, 10), 10, "muted")] if sub else [])
    for i, (s, size, col) in enumerate(rows):
        text(f, x, y + (i - (len(rows) - 1) / 2) * 15 + 4, s, size, col, "middle")


def _c_tree(opt):
    rows = table(opt)
    nodes, roots = tree_of(rows)
    cap(opt, len(nodes), "nodes")
    slots = [0]

    def place(n, depth):
        n.depth = depth
        for k in n.kids:
            place(k, depth + 1)
        if n.kids:
            n.slot = (n.kids[0].slot + n.kids[-1].slot) / 2
        else:
            n.slot = slots[0]
            slots[0] += 1
    for n in roots:
        place(n, 0)
    bw, bh, gap = 130, 44, 92 if any(r["edge"] for r in rows) else 78
    pitch = bw + 20
    W = room(opt, slots[0] * pitch + 36)
    f = begin(opt, max(n.depth for n in nodes) * gap + bh, left=28, right=28, W=W, least=FIXED)
    x0 = (W - (slots[0] - 1) * pitch) / 2
    for n in nodes:
        n.x, n.y = x0 + n.slot * pitch, f.oy + n.depth * gap + bh / 2
    for n in nodes:
        for k in n.kids:
            mid = n.y + bh / 2 + 16
            d = f"M {n.x:.1f} {n.y + bh / 2:.1f} V {k.y - bh / 2:.1f}" if abs(n.x - k.x) < 0.1 else \
                f"M {n.x:.1f} {n.y + bh / 2:.1f} V {mid:.1f} H {k.x:.1f} V {k.y - bh / 2:.1f}"
            path(f, d, "muted", 1.3)
            if k.it["edge"]:
                text(f, k.x + 5, k.y - bh / 2 - 9, fit(f, k.it["edge"], bw / 2, 10), 10, "muted")
    for n in nodes:
        _box(f, n.x, n.y, bw, bh, n.it["id"], n.name, n.it["sub"], hit(f, n.name))
    return finish(f, len(nodes))


def _steps(spec, kind):
    """A spec's nodes by id, and its edges, each end of which must be one of them."""
    nodes = {}
    for i, n in enumerate(objects(spec, "nodes", kind)):
        key = str(n.get("id") or n.get("name") or "")
        if not key:
            raise SpecError(f"nodes item {i + 1} has no id", 'give each node an "id" and a "name"')
        if key in nodes:
            raise SpecError(f"two nodes have the id {key!r}", "give each its own id")
        nodes[key] = n
    edges = spec.get("edges") or []
    for i, e in enumerate(edges):
        for end in ("from", "to"):
            if str(e.get(end)) not in nodes:
                raise SpecError(f"edge {i + 1}: {end} {e.get(end)!r} is no node", f"use one of: {', '.join(list(nodes)[:12])}")
    return nodes, [dict(e, **{"from": str(e["from"]), "to": str(e["to"])}) for e in edges]


def _c_swim(opt):
    spec = opt["spec"]
    nodes, edges = _steps(spec, "swim")
    cap(opt, len(nodes), "nodes")
    lanes = [str(lane.get("id") or lane.get("name")) for lane in objects(spec, "lanes", "swim")]
    lost = [k for k, n in nodes.items() if str(n.get("lane")) not in lanes]
    if lost:
        raise SpecError(f"node {lost[0]!r} is in lane {nodes[lost[0]].get('lane')!r}, which is no lane", f"use one of: {', '.join(lanes)}")
    # each step stands one column past what leads to it; an edge back to an earlier step does not count
    col, order, open_ = {}, [], set()

    def visit(k):
        open_.add(k)
        for e in edges:
            if e["from"] == k and e["to"] not in open_ and e["to"] not in order:
                visit(e["to"])
        open_.discard(k)
        order.insert(0, k)
    for k in reversed(nodes):
        if k not in order and not any(e["to"] == k for e in edges):
            visit(k)
    for k in nodes:
        if k not in order:
            visit(k)
    full = set()
    for k in order:
        c = max([col[e["from"]] + 1 for e in edges if e["to"] == k and e["from"] in col] or [0])
        while (c, str(nodes[k]["lane"])) in full:
            c += 1
        col[k] = c
        full.add((c, str(nodes[k]["lane"])))
    bw, bh, lane_h, pitch = 160, 46, 104, 216  # the ports in _draw.py are 160 apart
    names = [str(lane.get("name") or lane.get("id")) for lane in spec["lanes"]]
    left = gutter(names, 12, 160)
    W = room(opt, int(left + 40 + (max(col.values()) + 1) * pitch))
    f = begin(opt, len(lanes) * lane_h, left=left, right=28, W=W, least=len(lanes) * lane_h)
    lane_h = f.ph / len(lanes)
    f.parts.append(markers(f.t))
    rect(f, f.ox, f.oy, f.pw, f.ph, "card", "rule")
    for i, name in enumerate(names):
        if i:
            line(f, f.ox, f.oy + i * lane_h, f.ox + f.pw, f.oy + i * lane_h, "rule")
        text(f, f.ox - 12, f.oy + (i + 0.5) * lane_h, fit(f, name, left - 20, 12), 12, "ink", "end")
    x0 = f.ox + (f.pw - max(col.values()) * pitch) / 2
    pos = {k: (x0 + col[k] * pitch, f.oy + (lanes.index(str(n["lane"])) + 0.5) * lane_h, dict(n, shape="rect", _h=bh)) for k, n in nodes.items()}
    _links(f, pos, edges, bw, bh)
    for k, (x, y, n) in pos.items():
        _box(f, x, y, bw, bh, k, n.get("name") or k, n.get("sub") or "", bool(n.get("focal")) or hit(f, k, n.get("name")))
    return finish(f, len(nodes))


def _links(f, pos, edges, bw, bh):
    """Arrows between boxes. Each leaves and enters by the pair of sides whose route crosses the fewest boxes."""
    from ..scene.ids import edge_ids

    def crossed(pts, ends):
        n = 0
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            for k, (x, y, _) in pos.items():
                if k not in ends and min(x0, x1) < x + bw / 2 + 4 and max(x0, x1) > x - bw / 2 - 4 \
                        and min(y0, y1) < y + bh / 2 + 4 and max(y0, y1) > y - bh / 2 - 4:
                    n += 1
        return n
    sides = {}
    for i, e in enumerate(edges):
        a, b = pos[e["from"]], pos[e["to"]]
        down = "s" if b[1] > a[1] else "n"
        up = "n" if down == "s" else "s"
        ways = [("e", "w"), (down, "w"), ("e", up), (down, up), ("s", "s"), ("n", "n")] if b[0] > a[0] else \
            [("n", "n"), ("s", "s"), (down, up), ("w", "e")] if a[1] == b[1] else [(down, up), (down, "e"), ("w", up), ("w", "e")]
        sides[i] = min(ways, key=lambda s: (crossed(route_edge(*port_on(*a, s[0]), s[0], *port_on(*b, s[1]), s[1])[4], (e["from"], e["to"])), ways.index(s)))
    ports, ids = assign_ports(pos, edges, fixed=sides), edge_ids(edges)
    for i, e in enumerate(edges):
        x1, y1, s1, x2, y2, s2 = ports[i]
        d, lx, ly, vertical, _ = route_edge(x1, y1, s1, x2, y2, s2)
        col = f.t["accent"] if e.get("focal") else f.t["muted"]
        label = f' data-label="{esc(e["label"])}"' if e.get("label") else ""
        path(f, d, col, 1.6, extra=f' marker-end="url(#{"aa" if e.get("focal") else "a"})" data-from="{esc(e["from"])}" data-to="{esc(e["to"])}"{label} data-id="{esc(ids[i])}"')
        f.parts.append(_tail(x1, y1, s1, col))
        if e.get("label"):
            f.parts.append(arrow_label(f.t, lx, ly, str(e["label"]), vertical=vertical))


# --- lists ---

def _c_fishbone(opt):
    spec = opt["spec"]
    ribs = objects(spec, "ribs", "fishbone")
    if not spec.get("problem"):
        raise SpecError("fishbone needs a problem", 'name what the causes lead to: "problem": "Slow page"')
    cap(opt, len(ribs), "ribs")
    most = max(len(r.get("causes") or []) for r in ribs)
    cap(opt, most, "causes on a rib")
    pairs, arm = (len(ribs) + 1) // 2, max(90, 30 + most * 24)
    pitch = 210
    W = room(opt, 60 + pairs * pitch + 170)
    f = begin(opt, 2 * arm + 50, left=36, right=28, W=W, least=2 * arm + 50)
    arm = (f.ph - 50) / 2
    y, end = f.oy + arm + 25, W - 188
    line(f, 40, y, end, y, "ink", 1.6)
    _box(f, end + 80, y, 160, 48, "problem", str(spec["problem"]), lit=True)
    for i, rib in enumerate(ribs):
        x = 48 + i // 2 * pitch + (end - 48 - pairs * pitch) / 2
        up = -1 if i % 2 == 0 else 1
        line(f, x + 56, y, x, y + up * arm, "muted", 1.3)
        text(f, x - 6, y + up * arm + (-7 if up < 0 else 15), fit(f, rib.get("name") or "", pitch - 14, 12), 12, "ink", "start", ' font-weight="600"')
        causes = rib.get("causes") or []
        for j, c in enumerate(causes):
            u = (j + 1) / (len(causes) + 1)
            cx, cy = x + 56 * u, y + up * arm * (1 - u)
            line(f, cx, cy, cx + 14, cy, "muted")
            text(f, cx + 19, cy + 4, fit(f, c, pitch - 24 - 56 * u, 11), 11)
    return finish(f, len(ribs))


def _c_flywheel(opt):
    nodes = objects(opt["spec"], "nodes", "flywheel")
    cap(opt, len(nodes), "steps")
    if len(nodes) < 2:
        raise SpecError("flywheel needs 2 steps or more", "add a node")
    f = begin(opt, 430, left=28, right=28, W=room(opt, 480), least=FIXED)
    f.parts.append(markers(f.t))
    cx, cy, rad, r0 = f.W / 2, f.oy + 215, 165, 42

    def at(a, r=rad):
        return cx + r * math.cos(a), cy + r * math.sin(a)
    turn, clear = math.tau / len(nodes), 2 * math.asin((r0 + 5) / (2 * rad))
    for i, n in enumerate(nodes):
        a = i * turn - math.pi / 2
        (x0, y0), (x1, y1) = at(a + clear), at(a + turn - clear)
        path(f, f"M {x0:.1f} {y0:.1f} A {rad} {rad} 0 {int(turn - 2 * clear > math.pi)} 1 {x1:.1f} {y1:.1f}", "muted", 1.6, extra=' marker-end="url(#a)"')
        x, y = at(a)
        name = str(n.get("name") or "")
        lit = hit(f, name)
        f.parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r0}" fill="{f.t["accent_tint" if lit else "card"]}" stroke="{f.t["accent" if lit else "ink"]}"/>')
        lines = _wrap_px(name, 68, 12, max_lines=3)
        if lines and lines[-1].endswith("…"):
            f.cut.append(name)
        for j, s in enumerate(lines):
            text(f, x, y + (j - (len(lines) - 1) / 2) * 14 + 4, s, 12, "ink", "middle")
    if opt["spec"].get("hub"):
        text(f, cx, cy + 5, fit(f, opt["spec"]["hub"], 200, 16), 16, "ink", "middle")
    return finish(f, len(nodes))


def _c_kanban(opt):
    cols = objects(opt["spec"], "columns", "kanban")
    cap(opt, len(cols), "columns")
    tall = max(len(c.get("cards") or []) for c in cols)
    f = begin(opt, 28 + max(1, tall) * 56, left=24, right=24, W=room(opt, 48 + len(cols) * 110), least=28 + max(1, tall) * 56)
    w, n = f.pw / len(cols), 0
    for i, c in enumerate(cols):
        x, cards = f.ox + i * w, c.get("cards") or []
        text(f, x + 8, f.oy + 14, fit(f, f"{c.get('name') or ''} · {len(cards)}", w - 14, 13), 13, "ink", "start", ' font-weight="600"')
        for j, card in enumerate(cards):
            card = card if isinstance(card, dict) else {"name": card}
            name = str(card.get("name") or "")
            _box(f, x + w / 2, f.oy + 28 + j * 56 + 24, w - 16, 48, f"{i}.{j}", name, "blocked" if card.get("blocked") else "", bool(card.get("blocked")) or hit(f, name))
            n += 1
    return finish(f, n)


def _c_timeline(opt):
    rows = sorted(table(opt), key=lambda r: r["at"])
    cap(opt, len(rows), "events")
    W, left, right = room(opt, 420), 60, 60
    lo, hi = rows[0]["at"], rows[-1]["at"]
    x = scale(lo, hi, left, W - right) if hi > lo else lambda v: W / 2
    said = [(r["name"], str(r["_row"][opt["cols"]["at"]]).strip()) for r in rows]
    # names stand in rows above and below the line, each in the nearest one where neither it nor its stem touches another
    put, tags = [], []
    for r, (name, when) in zip(rows, said):
        px, w = x(r["at"]), min(230, max(_text_w(name, 12), _text_w(when, 10)))
        cx = min(max(px, 14 + w / 2), W - 14 - w / 2)
        box = (cx - w / 2 - 6, cx + w / 2 + 6)
        level = next(k for k in range(2 * len(rows) + 2) if all(
            not (side == k % 2 and (row == k // 2 and box[0] < b[1] and b[0] < box[1] or row < k // 2 and b[0] < px < b[1]
                                    or row > k // 2 and box[0] < qx < box[1])) for side, row, b, qx in put))
        put.append((level % 2, level // 2, box, px))
        tags.append((px, cx, w, level % 2, level // 2))
    ups, downs = (max([row + 1 for side, row, *_ in put if side == s] or [0]) for s in (0, 1))
    f = begin(opt, ups * 42 + downs * 42 + 40, left=left, right=right, W=W, least=FIXED)
    y = f.oy + ups * 42 + 20
    line(f, left, y, W - right, y, "ink", 1.4)
    for r, (name, when), (px, cx, w, below, row) in zip(rows, said, tags):
        end = y + (22 + row * 42) * (1 if below else -1)
        line(f, px, y, px, end, "soft")
        top = end + 12 if below else end - 18
        text(f, cx, top, fit(f, name, 230, 12), 12, "ink", "middle")
        text(f, cx, top + 14, when, 10, "muted", "middle")
    for r in rows:
        dot(f, x(r["at"]), y, 4.5, "link", hit(f, r["name"]))
    return finish(f, len(rows))


def _c_journey(opt):
    rows = table(opt)
    refuse(rows, lambda r: not 0 <= r["score"] <= 5, "a score outside 0 to 5", "scale the scores to 0 to 5")
    cap(opt, len(rows), "stages")
    slot = (room(opt, 360) - 120) / len(rows)
    notes = [_wrap_px(r["note"] or "", slot - 10, 10, max_lines=4) for r in rows]
    f = begin(opt, 220, left=64, right=40, cats=[r["name"] for r in rows], yname="score", extra=13 * max(map(len, notes)))
    y = y_axis(f, [0, 1, 2, 3, 4, 5])
    base(f, f.oy + f.ph)
    pts = [(x, y(r["score"])) for x, r in zip(f.xs, rows)]
    path(f, trail(pts), "link")
    for (px, py), r, note in zip(pts, rows, notes):
        dot(f, px, py, 5, "link", hit(f, r["name"]))
        if note and note[-1].endswith("…"):
            f.cut.append(r["note"])
        for i, s in enumerate(note):
            text(f, px, f.below + 13 + i * 13, s, 10, "muted", "middle")
    return finish(f, len(rows))


# --- maps ---

def _c_choropleth(opt):
    feats = [opt["spec"]] if opt["spec"].get("type") == "Feature" else objects(opt["spec"], "features", "choropleth")
    cap(opt, len(feats), "areas")
    key = opt["val"] or "value"
    areas, bad = [], []
    for i, ft in enumerate(feats):
        geom, props = ft.get("geometry") or {}, ft.get("properties") or {}
        polys = {"Polygon": [geom.get("coordinates")], "MultiPolygon": geom.get("coordinates")}.get(geom.get("type"))
        name = str(props.get("name") or f"area {i + 1}")
        if not polys or not polys[0]:
            raise SpecError(f"{name} is a {geom.get('type') or 'feature without geometry'}, not a Polygon or MultiPolygon", "geo draws points; leave other shapes out")
        raw = props.get(key)
        val = number(raw)
        if val is None and raw not in (None, ""):
            bad.append(f"{name}: {raw!r}")
        areas.append((name, val, [[c[:2] for c in ring] for poly in polys for ring in poly]))
    if bad:
        raise SpecError(f"{key} is not a number for {', '.join(bad[:3])}", "write plain numbers, or leave it out for no value")
    vals = [v for _, v, _ in areas if v is not None]
    if not vals:
        raise SpecError(f"no area has a property {key!r}", "name the number to color by with --val NAME")
    gone = [n for n, v, _ in areas if v is None]
    if gone:
        opt["warn"].append({"msg": f"{len(gone)} areas have no {key} and are gray: {', '.join(gone[:3])}{' ...' if len(gone) > 3 else ''}", "fix": "add it if you know it"})
    places = [p for _, _, rings in areas for ring in rings for p in ring]
    if any(abs(p[0]) > 180.001 or abs(p[1]) > 90.001 for p in places):
        raise SpecError("coordinates off the globe", "GeoJSON holds [longitude, latitude] in degrees; convert from the projected grid first")
    m = map_open(opt["t"], opt["title"], opt["sub"], places, opt["grid"], room(opt, 360), extra=30, grow=opt["grow"])
    m.opt = opt
    color = heat(m.t, min(vals), max(vals))
    for name, val, rings in areas:
        m.parts.append(f'<path d="{shape(m.proj, rings)}" fill="{color(val)[0] if val is not None else m.t["rule"]}" fill-opacity="0.85" fill-rule="evenodd" '
                       f'stroke="{m.t["accent" if hit(m, name) else "ink"]}" stroke-width="0.7">'
                       f'<title>{esc(name)}: {fmt_value(val) if val is not None else "no value"}</title></path>')
    for name, val, rings in areas if opt["markers"] and len(areas) <= 12 else ():
        pts = [m.proj(*p) for p in max(rings, key=len)]
        x, y = ((min(p[k] for p in pts) + max(p[k] for p in pts)) / 2 for k in (0, 1))
        w = _text_w(name, 11)
        if w < max(p[0] for p in pts) - min(p[0] for p in pts):
            text(m, x, y + 4, name, 11, "card" if val is not None and color(val)[1] else "ink", "middle")
    ramp(SimpleNamespace(parts=m.labels, t=m.t), m.x0, m.below + 44, min(vals), max(vals))
    return map_close(m, len(areas), opt["source"] or f"n={len(areas)}")


def _c_od(opt):
    rows = table(opt)
    check_places(rows)
    check_places(rows, "lat2", "lon2")
    refuse(rows, lambda r: r["val"] is not None and r["val"] < 0, "a val below 0", "width follows val: use 0 or more")
    cap(opt, len(rows), "arcs")
    m = map_open(opt["t"], opt["title"], opt["sub"], [p for r in rows for p in ((r["lon"], r["lat"]), (r["lon2"], r["lat2"]))], opt["grid"], room(opt, 360), grow=opt["grow"])
    m.parts.append(markers(m.t))
    most = max(r["val"] or 0 for r in rows)
    for r in rows:
        (x0, y0), (x1, y1) = m.proj(r["lon"], r["lat"]), m.proj(r["lon2"], r["lat2"])
        bend = min(36.0, math.hypot(x1 - x0, y1 - y0) * 0.2) / (math.hypot(x1 - x0, y1 - y0) or 1)
        w = max(0.6, 6 * r["val"] / most) if r["val"] is not None and most else 1.6
        m.parts.append(f'<path d="M {x0:.1f} {y0:.1f} Q {(x0 + x1) / 2 - (y1 - y0) * bend:.1f} {(y0 + y1) / 2 + (x1 - x0) * bend:.1f} {x1:.1f} {y1:.1f}" fill="none" '
                       f'stroke="{m.t["accent"]}" stroke-width="{w:.2f}" stroke-opacity="0.8" marker-end="url(#aa)"/>')
    return map_close(m, len(rows), (opt["source"] or f"n={len(rows)}") + (f" · widest arc: {fmt_value(most)}" if most else ""))

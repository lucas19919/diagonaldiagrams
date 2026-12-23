"""What the `chart <kind>` renderers share: reading rows, the frame, scales, axes, keys and marks.

begin() opens a figure and returns it as one namespace: parts (the SVG so far), t (theme), opt, and the
plot's box ox, oy, pw, ph. The other helpers draw into it, and finish() closes it."""
import json
import math
from types import SimpleNamespace
from ..errors import SpecError
from .._data import column, date_ticks, no_repeats, read_columns, read_csv, say_date, where
from .._draw import axis_ticks, figure_heading, nice_ticks, stacked, tick_labels
from .._text import _text_w, esc
from .._theme import FONT, _hit, series_palette
from .catalog import KINDS, NAMES


# --- reading ---

def load_input(path):
    """A chart's input as (spec, columns, rows): a JSON object, or a CSV's columns and rows."""
    if not str(path).lower().endswith(".json"):
        return (None, *read_csv(path))
    try:
        with open(path, encoding="utf-8-sig") as f:
            spec = json.load(f)
    except FileNotFoundError:
        raise SpecError(f"no file {path}", "check the path; write the spec first") from None
    except ValueError as e:
        raise SpecError(f"bad JSON: {e}", "strict JSON: double quotes, no trailing commas, no comments") from None
    if not isinstance(spec, dict):
        raise SpecError("the spec is not a JSON object", "wrap it: {...}")
    return spec, [], []


def table(opt):
    """The rows a kind reads, one dict per row by role (charts/catalog.py). opt["cols"] gets each role's
    column name, and opt["dated"] the roles read as dates."""
    kind, spec, rows, cols = opt["kind"], opt["spec"], opt["rows"], opt["cols"]
    k = KINDS[kind]
    if spec is not None:
        if "rows" not in k:
            raise SpecError(f"chart {kind} reads a CSV", f"write the rows as a .csv with columns {', '.join(k['columns'])}")
        rows = objects(spec, k["rows"], kind)
        cols = list(dict.fromkeys(c for r in rows for c in r))
    fields, found = {}, {}
    for role, (how, *flags) in k["columns"].items():
        need, role = not role.endswith("?"), role.rstrip("?")
        given = next(((f, opt[f]) for f in flags if opt.get(f)), None)
        found[role] = column(cols, given and given[1], NAMES[role])
        if need and not found[role]:
            flag = f", or pass --{flags[0]} NAME" if flags and spec is None else ""
            raise SpecError(f"chart {kind} needs a {role} column; found {', '.join(cols)}", f"name it {role}{flag}")
        if found[role]:
            fields[role] = (found[role], how, need)
    items, opt["dated"] = read_columns(rows, fields, opt["warn"])
    for role in found:
        if role not in fields:
            for it in items:
                it[role] = None
    opt["cols"] = found
    return items


def objects(spec, key, what):
    """The list of objects a spec holds under key."""
    got = spec.get(key)
    if not isinstance(got, list) or not got:
        raise SpecError(f"{what} needs {key}, a list with at least one item", f"add {key}: [...]; describe {what} has an example")
    odd = next((i for i, x in enumerate(got) if not isinstance(x, dict)), None)
    if odd is not None:
        raise SpecError(f"{key} item {odd + 1} is not an object", 'write each as {"name": "..."}')
    return got


def cap(opt, n, what):
    """An error past the kind's limit for what (charts/catalog.py), unless the budget is off."""
    most = KINDS[opt["kind"]]["most"][what]
    if n > most and not opt["unbounded"] and not (opt["spec"] and opt["spec"].get("budget") is False):
        raise SpecError(f"{n} {what} > {most}, the most that reads well", "split the figure or keep the top ones; --no-budget draws it anyway")


def refuse(items, bad, why, fix):
    """An error naming the rows for which bad(item) is true."""
    odd = [it for it in items if bad(it)]
    if odd:
        raise SpecError(f"{why} ({where(odd)})", fix)


def ordered(vals):
    return list(dict.fromkeys(vals))


# --- the frame ---

FIXED = -1  # begin's least, for content that is drawn at one size


def room(opt, need, usual=760):
    """A figure's width: the one asked for, or the usual one, but never less than its content needs."""
    return max(opt["width"] or usual, math.ceil(need))


def begin(opt, ph, left=78, right=44, W=None, cats=None, xaxis=False, key=(), xname="", yname="", extra=0, under=0, least=None):
    """Open a figure whose plot is ph high. opt["grow"] makes it that much higher or lower, down to least
    (half, unless said); FIXED content keeps its size and gets the room around it instead. cats are category names under it, xaxis leaves room for tick
    labels, key is (color, name) pairs, xname and yname title the axes, under is more room below the plot
    and extra below the key."""
    t, grow, pad = opt["t"], opt["grow"], 0
    W = W or room(opt, 360)
    if least == FIXED:
        pad = max(0, grow)
    elif grow:
        ph = max(least or max(ph / 2, 120), ph + grow)
    head, hh = figure_heading(t, opt["title"], opt["sub"], width=W)
    f = SimpleNamespace(opt=opt, t=t, W=W, ox=left, oy=hh + (26 if yname else 10) + pad // 2, pw=W - left - right, ph=ph,
                        parts=[], cut=[], xs=[])
    y = f.oy + ph + under
    if cats:
        y += _categories(f, cats)
    elif xaxis:
        y += 20
    if xname:
        text(f, f.ox + f.pw / 2, y + 14, xname, 11, "ink", "middle")
        y += 18
    if yname:
        text(f, 28, f.oy - 10, yname, 11)
    if key:
        y = _key(f, key, y + 18)
    f.below = y
    f.H = int(y + extra + 38 + pad - pad // 2)
    f.parts[:0] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" viewBox="0 0 {W} {f.H}" width="{W}"><title>{esc(opt["title"])}</title>',
        f'<desc>{esc(opt["sub"] or opt["title"])}</desc>', f'<rect width="{W}" height="{f.H}" fill="{t["paper"]}"/>', *head]
    return f


def finish(f, n, extra=""):
    """Close the figure: the footer, and one warning for every label that had to be cut."""
    text(f, 28, f.H - 16, (f.opt["source"] or f"n={n}") + (" · " + extra if extra else ""), 11, "muted")
    f.parts.append("</svg>")
    if f.cut:
        f.opt["warn"].append({"msg": f"{len(f.cut)} name{'s' if len(f.cut) > 1 else ''} cut to fit: " + ", ".join(f.cut[:3])
                              + (" ..." if len(f.cut) > 3 else ""), "fix": "shorten them"})
    return "\n".join(f.parts), f.W, f.H, n


def _categories(f, cats):
    """Category names under the plot, centered on f.xs, in up to 3 lines, or turned when a word is wider than its slot.
    Past the point where turned names would touch, every second or third one is written."""
    slot = f.pw / len(cats)
    f.xs = [f.ox + (i + 0.5) * slot for i in range(len(cats))]
    y = f.oy + f.ph + 16
    lines = stacked(cats, slot, 11)
    if lines:
        for x, ls in zip(f.xs, lines):
            for i, s in enumerate(ls):
                text(f, x, y + i * 13, s, 11, "ink", "middle")
        return 7 + 13 * max(map(len, lines))
    every = max(1, -(-17 // slot))
    longest = 0
    for i, (x, c) in enumerate(zip(f.xs, cats)):
        if i % every == 0:
            c = fit(f, c, min(170, (x - 6) / 0.85), 11)
            longest = max(longest, _text_w(c, 11))
            text(f, x + 4, y, c, 11, "ink", "end", f' transform="rotate(-32 {x + 4:.1f} {y:.1f})"')
    return 14 + longest * 0.53


def _key(f, items, y):
    """Swatches and names in rows under the plot. Returns the last row's baseline."""
    x = f.ox
    for col, name in items:
        name = fit(f, name, 220, 11)
        w = 13 + _text_w(name, 11) + 18
        if x > f.ox and x + w - 18 > f.W - 28:
            x, y = f.ox, y + 18
        rect(f, x, y - 9, 9, 9, col, f.t["rule"] if col == f.t["card"] else None)
        text(f, x + 13, y, name, 11)
        x += w
    return y


def gutter(names, size=11, most=220):
    """Room on the left for row names."""
    return max(70, min(most, max(_text_w(n, size) for n in names)) + 28)


# --- scales and axes ---

def scale(lo, hi, p0, p1):
    """A function from a value between lo and hi to a pixel between p0 and p1."""
    span = (hi - lo) or 1
    return lambda v: p0 + (v - lo) / span * (p1 - p0)


def ticks_for(vals, zero=False, spare=False):
    """Ticks covering vals. zero keeps 0 on the axis (bars need it); without it, 0 is still the start when
    the values run down to a third of the largest or less. spare leaves a step above for labels."""
    lo, hi = min(vals), max(vals)
    if zero or (0 <= lo <= hi / 3):
        lo = min(lo, 0)
    if zero:
        hi = max(hi, 0)
    return (axis_ticks if spare else nice_ticks)(lo, hi)


def y_axis(f, ticks, right=False):
    """The value axis with its grid. right puts it on the right side, without a grid. Returns its scale."""
    y = scale(ticks[0], ticks[-1], f.oy + f.ph, f.oy)
    x = f.ox + f.pw if right else f.ox
    for v, lab in zip(ticks, tick_labels(ticks)):
        if f.opt["grid"] and not right:
            line(f, f.ox, y(v), f.ox + f.pw, y(v), "rule")
        text(f, x + (8 if right else -8), y(v) + 3, lab, 10, "muted", "start" if right else "end")
    line(f, x, f.oy, x, f.oy + f.ph)
    return y


def x_axis(f, vals, dated=False, zero=False):
    """The axis under the plot, numbers or dates, with its grid. Returns its scale."""
    if dated:
        lo, hi = min(vals), max(vals)
        if lo == hi:
            lo, hi = lo - 1, hi + 1
        marks = date_ticks(lo, hi) or [(v, say_date(v)) for v in (lo, hi)]
    else:
        ticks = ticks_for(vals, zero)
        lo, hi, marks = ticks[0], ticks[-1], list(zip(ticks, tick_labels(ticks)))
    x = scale(lo, hi, f.ox, f.ox + f.pw)
    for v, lab in marks:
        if f.opt["grid"]:
            line(f, x(v), f.oy, x(v), f.oy + f.ph, "rule")
        text(f, x(v), f.oy + f.ph + 16, lab, 10, "muted", "middle")
    base(f, f.oy + f.ph)
    return x


def base(f, y):
    line(f, f.ox, y, f.ox + f.pw, y)


# --- marks ---

def _ink(f, col):
    return f.t.get(col, col)


def text(f, x, y, s, size=11, col="ink", anchor="start", extra=""):
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    f.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-family="{FONT}" fill="{_ink(f, col)}"{a}{extra}>{esc(s)}</text>')


def line(f, x1, y1, x2, y2, col="ink", w=1, extra=""):
    f.parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{_ink(f, col)}" stroke-width="{w}"{extra}/>')


def rect(f, x, y, w, h, fill, stroke=None, sw=1, extra=""):
    s = f' stroke="{_ink(f, stroke)}" stroke-width="{sw}"' if stroke else ""
    f.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{_ink(f, fill)}"{s}{extra}/>')


def path(f, d, stroke=None, w=1.8, fill="none", extra=""):
    s = f' stroke="{_ink(f, stroke)}" stroke-width="{w}"' if stroke else ""
    f.parts.append(f'<path d="{d}" fill="{_ink(f, fill)}"{s}{extra}/>')


def trail(pts):
    return " ".join(f'{"L" if i else "M"} {x:.1f} {y:.1f}' for i, (x, y) in enumerate(pts))


def dot(f, x, y, r, col, lit=False):
    """A dot. --no-markers leaves out all but the highlighted ones, which are larger and in the accent."""
    if lit or f.opt["markers"]:
        f.parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 2.5 if lit else r:.1f}" fill="{f.t["accent"] if lit else _ink(f, col)}" '
                       f'stroke="{f.t["card"]}" stroke-width="1"/>')


def fit(f, s, width, size):
    """s, ending in an ellipsis when it is wider than width. finish() reports what was cut."""
    s = str(s)
    if _text_w(s, size) <= width:
        return s
    f.cut.append(s)
    while len(s) > 1 and _text_w(s + "…", size) > width:
        s = s[:-1]
    return s.rstrip() + "…"


def hit(f, *names):
    return _hit(f.opt["highlights"], *names)


def colors(opt, names):
    """A color per name: the accent when highlighted, the link color for a lone series, else the palette."""
    pal = series_palette(opt["t"], opt["highlights"])
    return {n: opt["t"]["accent"] if _hit(opt["highlights"], n) else opt["t"]["link"] if len(names) == 1 else pal[i % len(pal)]
            for i, n in enumerate(names)}


def spread(ys, gap):
    """Label positions near ys and at least gap apart, in the same order."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out = list(ys)
    for a, b in zip(order, order[1:]):
        out[b] = max(out[b], out[a] + gap)
    shift = (sum(out) - sum(ys)) / len(ys)
    return [y - shift for y in out]


def _mix(h1, h2, u):
    a, b = ([int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)] for h in (h1, h2))
    return "#" + "".join(f"{int(p + (q - p) * u):02x}" for p, q in zip(a, b))


def heat(t, lo, hi):
    """A function from a value between lo and hi to (color, whether it is dark enough for light text). One
    hue, from pale to full, so darker always means more."""
    def color(v):
        u = 0.5 if hi == lo else (v - lo) / (hi - lo)
        c = _mix("#d6dde8", t["link"], u)
        r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
        return c, 0.3 * r + 0.59 * g + 0.11 * b < 140
    return color


def ramp(f, x, y, lo, hi, w=140):
    """The color scale from lo to hi, with both ends labelled."""
    color = heat(f.t, 0, 9)
    for i in range(10):
        rect(f, x + i * w / 10, y, w / 10 + 0.5, 8, color(i)[0])
    a, b = tick_labels([lo, hi])
    text(f, x, y + 20, a, 10, "muted")
    text(f, x + w, y + 20, b, 10, "muted", "end")


def quartiles(vals):
    s = sorted(vals)

    def q(p):
        i = p * (len(s) - 1)
        lo = int(i)
        return s[lo] + (s[min(lo + 1, len(s) - 1)] - s[lo]) * (i - lo)
    return q(0.25), q(0.5), q(0.75)


def tree_of(items):
    """Nodes from rows of id, name and parent, as (all nodes, the roots). Each has kids, up and row's item."""
    no_repeats(items, lambda it: it["id"], "node")
    by = {it["id"]: SimpleNamespace(it=it, name=it["name"], kids=[], up=None) for it in items}
    refuse(items, lambda it: it["parent"] and it["parent"] not in by, "a parent that is no node",
           "add a row for the parent, or leave parent blank for a root")
    for it in items:
        if it["parent"]:
            by[it["id"]].up = by[it["parent"]]
            by[it["parent"]].kids.append(by[it["id"]])
    roots = [n for n in by.values() if not n.up]
    seen, todo = set(), list(roots)
    while todo:
        n = todo.pop()
        seen.add(id(n))
        todo += n.kids
    refuse(items, lambda it: id(by[it["id"]]) not in seen, "nodes whose parents run in a circle", "one of them needs a blank parent")
    return list(by.values()), roots



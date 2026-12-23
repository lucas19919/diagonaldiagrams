"""Drawing a figure from what its receipt says, for the render commands and for export alike."""
import os
from contextlib import contextmanager

from ._lazy import lazy
from ._text import esc, measure_with
from ._theme import FONT
from .errors import UsageError

render_flow = lazy("diagonaldiagrams.diagrams", "render_flow")
render_arch = lazy("diagonaldiagrams.diagrams", "render_arch")
render_seq = lazy("diagonaldiagrams.diagrams", "render_seq")
render_schema = lazy("diagonaldiagrams.diagrams", "render_schema")
render_iso = lazy("diagonaldiagrams.iso", "render")
render_blocks = lazy("diagonaldiagrams.blocks", "render")
render_bar = lazy("diagonaldiagrams.plots", "render_bar")
render_line = lazy("diagonaldiagrams.plots", "render_line")
render_scatter = lazy("diagonaldiagrams.plots", "render_scatter")
render_geo = lazy("diagonaldiagrams.geo", "render_geo")
render_chart = lazy("diagonaldiagrams.charts.render", "render_chart")

# {command: (the receipt's fields after cmd, what the verdict counts)}. The first field is the input
# file (after a chart's kind). Every data figure's receipt ends with theme, grid, markers and highlights.
DATA = {
    "bar": (("csv", "cat", "val", "title", "subtitle", "group", "orientation", "sort", "unit", "xlabel", "ylabel", "source", "corners"),
            "bars"),
    "line": (("csv", "x", "y", "title", "subtitle", "group", "xlabel", "xunit", "ylabel", "yunit", "source", "corners"), "points"),
    "scatter": (("csv", "x", "y", "title", "subtitle", "xlabel", "xunit", "ylabel", "yunit", "group", "yerr", "facet", "source",
                 "corners"), "points"),
    "geo": (("src", "lat", "lon", "label", "val", "title", "subtitle", "source"), "places"),
    "chart": (("kind", "src", "title", "subtitle", "source", "x", "y", "group", "size", "label", "parent", "val", "a", "b", "lo", "hi"),
              "items"),
}


SIZES = {"slide": (960, 540), "page": (640, None), "column": (640, None)}  # a data figure's --fit


def _size(r):
    """What --fit and --text-scale ask of a data figure: (width, height, scale), None for what they leave open."""
    fit, scale = str(r.get("fit") or "").strip().lower(), r.get("text_scale")
    try:
        w, h = SIZES.get(fit) or [int(n) for n in fit.split("x")] + [None] * (1 - fit.count("x")) if fit else (None, None)
        if not all(n is None or 240 <= n <= 4000 for n in (w, h)):
            raise ValueError
    except ValueError:
        raise UsageError(f"--fit {fit} is no size", "use slide (960x540), page or column (640 wide), or pixels from 240 to 4000: 900 or 900x500") from None
    try:
        scale = float(scale or 1)
        if not 0.5 <= scale <= 3:
            raise ValueError
    except ValueError:
        raise UsageError(f"--text-scale {scale} is no size", "use 0.5 to 3; 1.3 makes the text 30% larger") from None
    return w, h, scale


def _sized(draw, w, h, scale, said):
    """draw(width, grow) as a figure w wide and h high, its text scale times the usual size: laid out on a
    canvas that much smaller, then shown at w. Its plot grows or shrinks to the height; a figure that can't
    be that low, or that narrow, is laid out larger and shown smaller."""
    width, grow, low = round((w or 760) / scale), 0, False
    for _ in range(7):
        svg, wide, high, n = draw(width, grow)
        high = round(high)
        want = round(wide * h / w) if h else high if grow or scale <= 1 else round(high / scale)
        if high == want or not h and grow:
            break
        if high > want and low:
            width, grow, low = max(wide + 1, -(-high * w // h)), 0, False
        else:
            grow, low = grow + want - high, want < high
    head, body = svg.split(">", 1)
    if h and high < want:  # a map that has reached the poles
        head = head.replace(f'viewBox="0 0 {wide} {high}"', f'viewBox="0 0 {wide} {want}"')
        body = body.replace(f'<rect width="{wide}" height="{high}"', f'<rect width="{wide}" height="{want}"', 1)
    shown = w or round(wide * scale)
    if shown / wide < scale * .85:
        said.append({"msg": f"what it shows needs {round(wide * scale)} px, so its text is {round(shown / wide * 100)}% of its usual size" + (f", not {round(scale * 100)}%" if scale != 1 else ""),
                     "fix": "a larger --fit, a smaller --text-scale, fewer items or shorter names"})
    return head.replace(f'width="{wide}"', f'width="{shown}"') + ">" + body, wide, high, n


@contextmanager
def typeface(r, said=None):
    """Measure a data figure's text with its --font while it is drawn and checked. Gives the font files."""
    family, files = r.get("font"), []
    if family:
        from .text.fonts import find
        own = {family: r["font_file"]} if r.get("font_file") else None
        files = [find(family, weight, files=own) for weight in (400, 600)]
        missing, files = files[0][1], [f for f, _ in files if f]
        if missing and said is not None:
            said.append({"msg": f"the font '{missing}' isn't installed here, so its text was measured by estimate and may not fit",
                         "fix": "install it, or pass its file: --font PATH"})
    measure_with(*(files if len(files) == 2 else ()))
    try:
        yield files
    finally:
        measure_with()


def draw_data(r, theme, said=None, **page):
    """A data figure from its receipt: (the SVG, how many bars, points, places or items it shows). said, a
    list, gets what to warn about. page: a scatter's width, facet_dir and chrome (_output.LAYOUTS)."""
    said = [] if said is None else said
    with typeface(r, said) as files:
        w, h, scale = _size(r)

        def draw(width=None, grow=0):
            return _draw_data(r, theme, **{"width": width, "grow": grow, **page})
        svg, _, _, n = draw() if page or not (w or scale != 1) else _sized(draw, w, h, scale, said)
    if r.get("font"):
        family = r["font"] if "," in r["font"] else f"'{r['font']}', sans-serif"
        for stack in (FONT, esc(FONT)):
            svg = svg.replace(f'font-family="{stack}"', f'font-family="{esc(family)}"')
        if r.get("embed_fonts") and files:
            from .text.fonts import faces
            css, refused = faces({(f.path, f.index): f for f in files}.values())
            svg = svg.replace("</desc>", f"</desc><style>{css}</style>", 1) if css else svg
            if refused:
                said.append({"msg": f"the font {refused[0]} forbids embedding, so it is only named", "fix": "install it where the figure is shown"})
    return svg, n


def _draw_data(r, theme, **page):
    """draw_data's figure at one width: (svg, width, height, count)."""
    cmd = r["cmd"]
    text = {k: r.get(k) or "" for k in ("title", "subtitle", "xlabel", "ylabel", "xunit", "yunit", "unit", "source")}
    look = {"theme": theme, "grid": r.get("grid", True), "markers": r.get("markers", True), "highlights": r.get("highlights") or None}
    corners = r.get("corners") or "editorial"
    if cmd == "bar":
        drawn = render_bar(r["csv"], r.get("cat"), r.get("val"), text["title"], text["subtitle"], r.get("group"),
                           r.get("orientation") or "v", r.get("sort") or "none", r.get("xlabel"), r.get("ylabel"), text["unit"],
                           text["source"], corners, notes=r.get("notes"), refs=r.get("refs"), **page, **look)
    elif cmd == "line":
        drawn = render_line(r["csv"], r.get("x"), r.get("y"), text["title"], text["subtitle"], r.get("group"),
                            r.get("xlabel"), text["xunit"], r.get("ylabel"), text["yunit"], text["source"], corners,
                            notes=r.get("notes"), refs=r.get("refs"), **page, **look)
    elif cmd == "scatter":
        drawn = render_scatter(r["csv"], r.get("x"), r.get("y"), text["title"], text["subtitle"],
                               text["xlabel"] or r.get("x") or "", text["xunit"], text["ylabel"] or r.get("y") or "", text["yunit"],
                               r.get("group"), r.get("yerr"), r.get("facet"), text["source"], corners, notes=r.get("notes"),
                               **page, **look)
    elif cmd == "geo":
        drawn = render_geo(r["src"], r.get("lat"), r.get("lon"), r.get("label"), r.get("val"), text["title"], text["subtitle"],
                           text["source"], **page, **look)
    else:
        columns = {k: r.get(k) for k in ("x", "y", "group", "size", "label", "parent", "val", "a", "b", "lo", "hi")}
        drawn = render_chart(r["kind"], r["src"], title=text["title"], subtitle=text["subtitle"], source=text["source"],
                             unbounded=r.get("budget") is False, **columns, **page, **look)
    name = esc(os.path.basename(r.get("csv") or r.get("src") or ""))  # a screen reader still needs one
    return drawn[0].replace("<title></title>", f"<title>{name}</title>", 1), *drawn[1:]


def with_flags(spec, r):
    """The spec with what the command line said over it: --caption, --figure, --view and --fit. r holds them,
    as the receipt does."""
    spec.update({k: r[k] for k in ("caption", "figure", "view") if r.get(k)})
    if r.get("fit"):
        spec["size"] = dict(spec["size"] if isinstance(spec.get("size"), dict) else {}, fit=r["fit"])
    return spec


def draw_diagram(kind, spec, theme, corners="editorial", sheets=(), auto=False, embed=False, prev=None, info=None):
    """A diagram as (its SVG, width, height). auto, prev and info are as in diagrams.render_flow; a kind that has no use for one
    is not given it."""
    if kind in ("flow", "arch") and spec.get("view") == "iso":
        return render_blocks(spec, kind, theme, sheets, embed, info=info, auto=auto)
    if kind == "flow":
        return render_flow(spec, corners, auto, theme, sheets, embed, prev=prev, info=info)
    if kind == "arch":
        return render_arch(spec, corners, theme, sheets, embed, prev=prev, info=info)
    if kind == "seq":
        return render_seq(spec, corners, theme, sheets, embed)
    if kind == "schema":
        return render_schema(spec, corners, theme, sheets, embed, info=info)
    return render_iso(spec, theme, info=info, sheets=sheets, embed=embed)

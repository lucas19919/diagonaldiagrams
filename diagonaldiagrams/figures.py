"""Drawing a figure from what its receipt says, for the render commands and for export alike."""
import os

from ._lazy import lazy
from ._text import esc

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


def draw_data(r, theme, **page):
    """A data figure from its receipt: (the SVG, how many bars, points, places or items it shows).
    page: a scatter's width, facet_dir and chrome (_output.LAYOUTS)."""
    cmd = r["cmd"]
    text = {k: r.get(k) or "" for k in ("title", "subtitle", "xlabel", "ylabel", "xunit", "yunit", "unit", "source")}
    look = {"theme": theme, "grid": r.get("grid", True), "markers": r.get("markers", True), "highlights": r.get("highlights") or None}
    corners = r.get("corners") or "editorial"
    if cmd == "bar":
        drawn = render_bar(r["csv"], r.get("cat"), r.get("val"), text["title"], text["subtitle"], r.get("group"),
                           r.get("orientation") or "v", r.get("sort") or "none", r.get("xlabel"), r.get("ylabel"), text["unit"],
                           text["source"], corners, notes=r.get("notes"), refs=r.get("refs"), **look)
    elif cmd == "line":
        drawn = render_line(r["csv"], r.get("x"), r.get("y"), text["title"], text["subtitle"], r.get("group"),
                            r.get("xlabel"), text["xunit"], r.get("ylabel"), text["yunit"], text["source"], corners,
                            notes=r.get("notes"), refs=r.get("refs"), **look)
    elif cmd == "scatter":
        drawn = render_scatter(r["csv"], r.get("x"), r.get("y"), text["title"], text["subtitle"],
                               text["xlabel"] or r.get("x") or "", text["xunit"], text["ylabel"] or r.get("y") or "", text["yunit"],
                               r.get("group"), r.get("yerr"), r.get("facet"), text["source"], corners, notes=r.get("notes"),
                               **page, **look)
    elif cmd == "geo":
        drawn = render_geo(r["src"], r.get("lat"), r.get("lon"), r.get("label"), r.get("val"), text["title"], text["subtitle"],
                           text["source"], **look)
    else:
        columns = {k: r.get(k) for k in ("x", "y", "group", "size", "label", "parent", "val", "a", "b", "lo", "hi")}
        drawn = render_chart(r["kind"], r["src"], title=text["title"], subtitle=text["subtitle"], source=text["source"],
                             unbounded=r.get("budget") is False, **columns, **look)
    name = esc(os.path.basename(r.get("csv") or r.get("src") or ""))  # a screen reader still needs one
    return drawn[0].replace("<title></title>", f"<title>{name}</title>", 1), drawn[3]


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

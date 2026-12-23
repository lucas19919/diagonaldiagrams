"""render_chart: a chart from its input. _validate_chart: the same read and drawing, for the errors and warnings."""
from ..errors import SpecError
from .._issues import _vissue
from .._theme import THEME
from . import kinds, more
from ._base import load_input
from .catalog import KINDS, removed
from .mathplot import _c_math, _math_compile_item, _math_items, math_spec

_FLAGS = ("x", "y", "group", "size", "label", "parent", "val", "a", "b", "lo", "hi")


def render_chart(kind, path, title="", subtitle="", source="", theme=None, x=None, y=None, group=None,
                 size=None, label=None, parent=None, val=None, a=None, b=None, lo=None, hi=None,
                 grid=True, markers=True, highlights=None, unbounded=False, warn=None, width=None, grow=0):
    """Draw one chart: (svg, width, height, count). warn, a list, gets what was left out or cut. width and grow
    size it (figures.sized)."""
    kind = str(kind or "").strip().lower()
    if kind not in KINDS:
        raise SpecError(*removed(kind))
    spec, cols, rows = (math_spec(path), [], []) if kind == "math" else load_input(path)
    if spec is None and "json" in KINDS[kind]:
        raise SpecError(f"chart {kind} reads JSON, not a CSV", f"write {KINDS[kind]['json']}")
    said = spec or {}
    opt = {"kind": kind, "spec": spec, "rows": rows, "cols": cols, "dated": set(), "warn": [] if warn is None else warn,
           "title": title or str(said.get("title") or kind), "sub": subtitle or str(said.get("sub") or said.get("subtitle") or ""),
           "source": source, "t": theme or THEME, "grid": grid, "markers": markers, "highlights": highlights or [],
           "unbounded": unbounded, "width": width, "grow": grow, **dict(zip(_FLAGS, (x, y, group, size, label, parent, val, a, b, lo, hi)))}
    return (_c_math if kind == "math" else getattr(kinds, "_c_" + kind, None) or getattr(more, "_c_" + kind))(opt)


def _validate_math_spec(spec, errors, warnings):
    """The checks a spec with equations gets when no chart kind was named."""
    try:
        curves = [_math_compile_item(item) for item in _math_items(spec)]
    except ValueError as exc:
        _vissue(errors, warnings, "E", str(exc), "use y=f(x), (x(t), y(t)), or f(x,y)=0")
        return
    if spec.get("budget", True) is not False and len(curves) > KINDS["math"]["most"]["equations"]:
        _vissue(errors, warnings, "E", f"{len(curves)} equations > 8", "split the figure, or set budget false")


def _validate_chart(kind, target, args, errors, warnings):
    """Draw it and keep only what went wrong: a chart that validates is a chart that draws."""
    try:
        render_chart(kind, target, unbounded=bool(getattr(args, "no_budget", False)), warn=warnings,
                     **{f: getattr(args, f, None) for f in _FLAGS})
    except SpecError as e:
        _vissue(errors, warnings, "E", e.msg, e.fix)

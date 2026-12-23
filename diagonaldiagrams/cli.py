"""The command line's answers: draws, checks and reports, one line of JSON a call."""
import json, os, sys

from ._lazy import lazy
from ._output import emit, out_base, save_receipt, write_out
from ._theme import THEMES, get_theme, set_colors
from .args import DIAGRAMS, near, read
from .errors import SpecError, UsageError
from .figures import DATA, draw_data, draw_diagram, typeface, with_flags

_audit_file = lazy("diagonaldiagrams.audit", "_audit_file")
_audit_drawn = lazy("diagonaldiagrams.audit", "_audit_drawn")
_mermaid_kind = lazy("diagonaldiagrams.mermaid", "_mermaid_kind")
load_spec = lazy("diagonaldiagrams.mermaid", "load_spec")
do_describe = lazy("diagonaldiagrams.describe", "do_describe")
_json_where = lazy("diagonaldiagrams.validate", "_json_where")
_validate_target = lazy("diagonaldiagrams.validate", "_validate_target")


class Refused(SpecError):
    """The input failed its checks, so nothing is drawn: errors is the whole list of them."""

    def __init__(self, errors, warnings=()):
        super().__init__(errors[0]["msg"], errors[0].get("fix", ""))
        self.errors, self.warnings = errors, list(warnings)


def _refuse(msg, fix):
    raise Refused([{"msg": msg, "fix": fix}])


def _font(a):
    """--font as (the family, its file or None): a font file gives its own family name."""
    if not a.font or not os.path.isfile(a.font):
        return a.font, None
    from .text.fonts import FontError, describe
    try:
        return describe(a.font)["family"], os.path.abspath(a.font)
    except (OSError, FontError, ValueError) as e:
        _refuse(f"--font {a.font} can't be read as a font: {e}", "pass a .ttf, .otf, .ttc or .woff file, or a family name")


def _sheets(a, cfg):
    """The project config's sheets, then --style files and --font, then the config's locked policy: the
    stylesheets after the spec's own. A file that can't be read, or a rule with a mistake in it, stops here."""
    from .style.cascade import Cascade
    from .config import read_sheet
    sheets = list(cfg.sheets)
    if cfg.font_files:
        sheets.append({"name": "the config's fonts", "fonts": dict(cfg.font_files)})
    sheets += [read_sheet(path, "--style") for path in a.style]
    family, file = _font(a)
    if family:
        sheets.append({"name": "--font", "tokens": {"font": f"'{family}', sans-serif" if file else family}, **({"fonts": {family: file}} if file else {})})
    sheets += [dict(p, policy=True) for p in cfg.policies]
    if sheets:
        Cascade(["editorial", *sheets])
    return sheets


def _brand_check(cfg, a, spec, theme, sheets):
    """The brand policy: an override of a locked value, or a color or font the config
    doesn't allow, stops the render with each one named."""
    if not (cfg.policies or cfg.palette is not None or cfg.fonts is not None):
        return
    if a.cmd == "iso":
        from .iso import styler
        sty = styler(spec, theme, sheets)
    else:
        from .style.styler import Styler
        sty = Styler(spec, a.cmd, theme, a.corners, sheets)
    issues = sty.off_brand(cfg.palette, cfg.fonts)
    if (a.theme_file or a.accent) and cfg.palette is not None:
        issues += cfg.off_palette(a.theme_file or "--accent", theme)
    if issues:
        raise Refused(issues)


def _settings(a, source):
    """The theme and corners, from the flags, else the project config's defaults, else editorial. Returns
    (the config, the theme)."""
    from . import config
    cfg = config.load(source if os.path.exists(source) else None)
    a.theme = a.theme or cfg.defaults.get("theme") or "editorial"
    if hasattr(a, "corners"):
        a.corners = a.corners or cfg.defaults.get("corners") or "editorial"
    return cfg, set_colors(get_theme(a.theme, a.theme_file), a.accent, a.palette)


def _receipt(a, theme, payload, scene=None, sheets=None):
    """What export needs to draw the same figure again: the command's fields, the theme keys --theme-file
    changed, and for a diagram its stylesheets and the scene that was drawn, so it can be redrawn even if
    those files move or change."""
    base = THEMES.get(theme.get("_name"), THEMES["editorial"])
    out = {"receipt": 2, **payload}
    over = {k: v for k, v in theme.items() if not k.startswith("_") and base.get(k) != v}
    if over:
        out["theme_overrides"] = over
    for key in ("caption", "figure"):
        if getattr(a, key, None) is not None:
            out[key] = getattr(a, key)
    if a.no_audit:
        out["audit"] = False
    if scene is not None:
        out["scene"] = scene
    if sheets:
        out["styles"] = sheets
    return out


def _drawn_scene(spec, kind):
    """The scene a diagram spec draws as, for its receipt (None if it can't be read as one)."""
    if kind == "iso":
        return None
    from .inputs.v1 import from_v1
    from .scene import check
    from .scene.ids import compact
    scene, errors, _ = check(from_v1({k: v for k, v in spec.items() if k not in ("_warnings", "_errors")}, kind))
    return None if errors else compact(scene.to_dict())


def _checked(errors, warnings):
    """The warnings, or Refused when there are errors: a bad spec stops before anything is drawn."""
    if errors:
        raise Refused(errors, warnings)
    return warnings


def _outline(svg_path, structured=False, info=None, root=None):
    """The drawn layout as text (the verdict's layout rows), and with structured=True the --outline
    object too. Lets an agent check the structure for a few dozen tokens instead of a picture.
    info: the layout's layers from the renderer, which the rows then follow. root: the figure's tree
    in memory (paint.Drawing.tree), read instead of the file."""
    from .outline import layout_rows, outline, read_figure
    if root is None:
        with open(svg_path, encoding="utf-8") as f:
            root = f.read()
    try:
        fig = read_figure(root)
    except SyntaxError:  # ElementTree's ParseError is one
        return None, None
    info = info or {}
    layers, across = info.get("layers"), bool(info.get("across"))
    return (layout_rows(fig, layers, across, info.get("columns")),
            (outline(fig, layers, across) if structured else None))


def _report(a, svg, warnings, counted=None, changed=None, info=None):
    """The verdict on a drawn figure: whether its audit passed, where it is, what it shows, and what changed
    since it was last drawn at this path. info: the layout's layers (_outline), and a diagram's drawing,
    which the audit and the outline read in memory instead of the file. Returns the exit code."""
    drawing = (info or {}).get("drawing")
    root = drawing.tree() if drawing is not None else None
    if a.no_audit:
        rep = {"ok": True, "errors": [], "warnings": []}
    else:
        rep = _audit_drawn(drawing, root) if root is not None else _audit_file(svg)
    layout, structured = _outline(svg, a.outline, info, root)
    return emit({"ok": rep["ok"], "svg": svg, **(counted or {}), "layout": layout, "changed": changed, "outline": structured,
                 "errors": rep["errors"], "warnings": [*warnings, *rep["warnings"]]})


def _previous(a):
    """The figure last drawn at -o, when it was of the same command and spec: (its SVG, its boxes' {id: x},
    its layers), so an edit keeps what it left alone near its place and can say what changed. Else Nones."""
    base = out_base(a.o)
    try:
        with open(base + ".graph.json", encoding="utf-8") as f:
            r = json.load(f)
        spec = r.get("spec")
        if r.get("cmd") != a.cmd or not isinstance(spec, str):
            return None, None, None
        if not os.path.isabs(spec):
            spec = os.path.join(os.path.dirname(os.path.abspath(base)), spec)
        if os.path.normcase(os.path.abspath(spec)) != os.path.normcase(os.path.abspath(a.spec)):
            return None, None, None
        with open(base + ".svg", encoding="utf-8") as f:
            old = f.read()
        from .diff import middles, page_layers
        at = {k: x for k, (x, _) in middles(old).items()}
    except (OSError, ValueError, AttributeError):  # nothing there, or not a figure this engine drew
        return None, None, None
    try:
        with open(base + ".html", encoding="utf-8") as f:
            return old, at, page_layers(f.read())
    except OSError:
        return old, at, None


def _spec_to_file(a):
    """The spec as a file path. Text given with -s, or piped in with -, is saved beside the output
    as NAME.spec.mmd or NAME.spec.json, so validation, the receipt, and export all read a file."""
    if a.spec is not None and a.spec_text is not None:
        raise UsageError("two specs given", "pass a file, or -s TEXT, not both")
    if a.spec is None and a.spec_text is None:
        raise UsageError("no spec given", "pass a file, -s TEXT, or - to read stdin")
    if a.spec_text is None and a.spec != "-":
        return
    # stdin as UTF-8 bytes: a Windows console code page would garble anything past ASCII
    text = sys.stdin.buffer.read().decode("utf-8-sig", "replace") if a.spec_text is None else a.spec_text
    a.spec = out_base(a.o) + ".spec" + (".json" if text.lstrip().startswith(("{", "[")) else ".mmd")
    os.makedirs(os.path.dirname(os.path.abspath(a.spec)), exist_ok=True)
    with open(a.spec, "w", encoding="utf-8") as f:
        f.write(text)


def _diagram(a):
    _spec_to_file(a)
    if a.cmd == "mermaid":
        with open(a.spec, encoding="utf-8-sig") as f:
            text = f.read()
        kind = _mermaid_kind(text)
        if kind not in ("flow", "seq", "schema"):
            from .mermaid_more import CHARTS
            if kind in CHARTS:
                return _mermaid_chart(a, text, kind)
            _refuse(f"Mermaid's {kind} is not read" if kind else "this doesn't start with a Mermaid diagram type",
                    "start with flowchart TD, stateDiagram-v2, sequenceDiagram, erDiagram, mindmap, pie or journey; describe lists the other figures")
        a.cmd = kind
    kind = a.cmd
    warnings = _checked(*_validate_target(a.spec, "iso" if kind == "iso" else "spec", kind=None if kind == "iso" else kind))
    spec = with_flags(load_spec(a.spec, kind), vars(a))
    if (kind == "iso" or spec.get("view") == "iso") and a.corners not in (None, "editorial"):
        warnings.append({"msg": "--corners does nothing in iso: its blocks are square", "fix": "leave it out"})
    try:
        cfg, theme = _settings(a, a.spec)
        sheets = _sheets(a, cfg)
    except Refused:
        raise
    except SpecError as e:
        _refuse(e.msg, e.fix)
    _brand_check(cfg, a, spec, theme, sheets)
    iso = kind == "iso" or spec.get("view") == "iso"
    if spec.get("view") == "iso" and kind not in ("flow", "arch"):
        _refuse(f"a {kind} has no iso view", "--view iso draws a flow, an arch or a Mermaid flowchart; iso draws layers")
    if iso and spec.get("notes"):
        warnings.append({"msg": f"the iso view leaves out {len(spec['notes'])} note(s)", "fix": "say it in the subtitle or caption, or draw it flat"})
    styled = json.dumps([spec.get("style"), sheets, [n.get("style") for n in spec.get("nodes") or []]], default=str)
    lost = [p for p in ("box-shadow", "glow", "pattern", "border-radius", "border-top", "border-right", "border-bottom", "border-left") if f'"{p}"' in styled]
    if spec.get("view") == "iso" and lost:
        warnings.append({"msg": f"a block has no {', '.join(lost)}", "fix": "style its fill, border, height and text, or draw it flat"})
    if not iso and '"height"' in styled:
        warnings.append({"msg": "height does nothing in a flat view", "fix": 'it says how tall a block stands: add "view": "iso"'})
    old, at, old_layers = _previous(a) if not iso else (None, None, None)
    info = {}  # the layout's layers, for the verdict and the page (diff reads them back)
    auto = getattr(a, "auto", False)
    svg, _, _ = draw_diagram(kind, spec, theme, a.corners, sheets, auto, a.embed_fonts, at, info)
    if kind == "seq":
        info = {"layers": [[str(x.get("id")) for x in spec.get("actors", [])]], "across": False}
    if info.get("over"):
        warnings.append({"msg": f"the stack is {info['over'][0]} px wide, past the {info['over'][1]} px this fit allows",
                         "fix": "fewer columns or shorter names, or a wider fit"})
    changed = None
    if old is not None:
        from .diff import diff
        changed = diff(old, svg, old_layers, info.get("layers"))["sentences"]
    page = None if kind == "iso" else {"kind": kind, "previous": old if changed else None, "changed": changed or [],
                                       "layers": info.get("layers")}
    path = write_out(svg, spec.get("title", kind), a.o, theme, page)
    drawn = {"cmd": kind, "spec": a.spec, **({} if kind == "iso" else {"corners": a.corners}), "theme": theme.get("_name")}
    if kind != "iso":
        drawn["auto"] = auto
    drawn.update({k: v for k, v in (("fit", a.fit), ("view", getattr(a, "view", None))) if v})
    save_receipt(a.o, _receipt(a, theme, drawn, _drawn_scene(spec, kind), sheets))
    return _report(a, path, warnings, changed=changed, info=info)


def _mermaid_chart(a, text, word):
    """A Mermaid mindmap, pie or journey, drawn as the chart of that kind from a data file beside the output."""
    from .mermaid_more import CHARTS, chart
    body, ext, title, warnings = chart(text, word)
    path = out_base(a.o) + ".data" + ext
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(body)
    b = read(["chart", "-o", a.o, "--title", title, "--no-budget", "--", CHARTS[word], path])  # the author chose its size
    vars(b).update({k: getattr(a, k) for k in ("theme", "theme_file", "accent", "palette", "fit", "font", "embed_fonts", "no_audit", "outline")})
    unread = [f"--{k.replace('_', '-')}" for k in ("view", "caption", "figure", "corners", "style") if getattr(a, k)]
    if unread:
        warnings.append({"msg": f"{', '.join(unread)} changes nothing in a {word}", "fix": "leave it out"})
    b.said = warnings
    return _data(b)


def _callouts(a):
    """The --note texts with their --note-at places, and the --ref lines, as the receipt keeps them."""
    notes, refs = [], []
    texts, places = getattr(a, "note", []), getattr(a, "note_at", [])
    if len(texts) != len(places):
        raise UsageError(f"{len(texts)} --note and {len(places)} --note-at", "give each --note its own --note-at")
    for text, at in zip(texts, places):
        if a.cmd == "scatter":
            x, comma, y = at.partition(",")
            if not comma:
                raise UsageError(f"--note-at {at} is not a point", "in a scatter write --note-at X,Y")
            notes.append({"x": x.strip(), "y": y.strip(), "text": text})
        else:
            notes.append({"at": at, "text": text})
    for ref in getattr(a, "ref", []):  # VALUE or VALUE=label
        at, _, text = ref.partition("=")
        refs.append({"at": at.strip(), "text": text.strip()})
    return notes, refs


def _data(a):
    fields, unit = DATA[a.cmd]
    src = a.csv if "csv" in fields else a.src
    notes, refs = _callouts(a)
    if a.cmd == "chart":
        roles = {f: getattr(a, f) for f in ("size", "label", "parent", "val", "a", "b", "lo", "hi")}
        found = _validate_target(src, a.kind, a.x, a.y, a.group, unbounded=a.no_budget, roles=roles)
    elif a.cmd == "bar":
        found = _validate_target(src, "bar", a.cat, a.val)
    elif a.cmd == "geo":
        found = _validate_target(src, "geo", a.lon, a.lat)
    else:
        found = _validate_target(src, a.cmd, a.x, a.y, a.group, getattr(a, "facet", None))
    warnings = getattr(a, "said", []) + _checked(*found)
    cfg, theme = _settings(a, src)
    font, file = _font(a)
    if font and cfg.fonts is not None and font.split(",")[0].strip(" '\"").lower() not in cfg.fonts:
        _refuse(f"--font {font} is not a font the project allows", f"use one of: {', '.join(sorted(cfg.fonts))}")
    r = {"cmd": a.cmd, **{f: getattr(a, f) for f in fields}, "theme": theme.get("_name"), "grid": a.grid, "markers": a.markers,
         "highlights": a.highlight}
    if a.cmd == "chart":
        r["budget"] = not a.no_budget
    if refs:
        r["refs"] = refs
    if notes:
        r["notes"] = notes
    r.update({k: v for k, v in (("fit", a.fit), ("text_scale", a.text_scale), ("font", font), ("font_file", file or font and cfg.font_files.get(font)),
                                ("embed_fonts", a.embed_fonts)) if v})
    svg, n = draw_data(r, theme, warnings)
    path = write_out(svg, a.title or os.path.basename(src), a.o, theme)
    save_receipt(a.o, _receipt(a, theme, r))
    with typeface(r):
        return _report(a, path, warnings + _unmatched(a, src), {unit: n})


def _unmatched(a, src):
    """A warning for each --highlight, and each place a note points at, that the data doesn't have."""
    named = [("--highlight", v) for v in a.highlight] + [("--note-at", v) for v in getattr(a, "note_at", []) if a.cmd != "scatter"]
    if not named:
        return []
    with open(src, encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    return [{"msg": f"{flag} {value} is not in {os.path.basename(src)}, so nothing shows it", "fix": "write it as the data does"}
            for flag, value in named if value not in text]


def _audit(a):
    rep = _audit_file(a.target)
    return emit({k: rep[k] for k in ("ok", "errors", "warnings")})


# The commands that don't draw: {command: (module, function)}
OTHERS = {c: (f"diagonaldiagrams.{module}", f"do_{c}") for c, module in (
    ("mcp", "mcp"), ("apply", "apply"), ("diff", "diff"), ("story", "story"), ("export", "export"),
    ("validate", "validate"), ("infer", "validate"))}


def main(argv):
    a = read(argv)
    if a.cmd == "help":
        print(a.text)
        return a.code
    if a.cmd == "audit":
        return _audit(a)
    if a.cmd == "describe":
        try:
            return do_describe(a)
        except KeyError:
            from .describe import DESCRIBE
            raise UsageError(f"there is no kind '{a.type}'", near(a.type, DESCRIBE) or "describe without a kind lists them") from None
    if a.cmd in OTHERS:
        return lazy(*OTHERS[a.cmd])(a)
    out_base(a.o)  # refuses a name no figure can have, before any work
    return _diagram(a) if a.cmd in DIAGRAMS else _data(a)


def _failed(stage, errors, warnings=(), code=1):
    emit({"ok": False, "stage": stage, "errors": errors, "warnings": list(warnings)})
    return code


def _said(e):
    return [{"msg": e.msg, "fix": e.fix} if e.fix else {"msg": e.msg}]


def cli(argv=None):
    """Entry point. What can't be read or drawn comes back as JSON with a fix, not as a traceback."""
    try:
        code = main(sys.argv[1:] if argv is None else argv)
    except Refused as e:
        code = _failed("validate", e.errors, e.warnings)
    except UsageError as e:
        code = _failed("usage", _said(e), code=2)
    except SpecError as e:
        code = _failed("render", _said(e))
    except json.JSONDecodeError as e:
        code = _failed("render", [{"msg": f"bad JSON at {_json_where(e)}", "fix": "strict JSON: double quotes, no trailing commas, no comments"}])
    except OSError as e:
        what = "no file" if isinstance(e, FileNotFoundError) else (e.strerror or "can't open").lower() + ":"
        code = _failed("render", [{"msg": f"{what} {e.filename or ''}".strip(), "fix": "check the path"}])
    except UnicodeDecodeError as e:
        code = _failed("render", [{"msg": f"the file is not UTF-8 text ({e.reason})", "fix": "save it as UTF-8"}])
    except Exception as e:
        import traceback
        where = traceback.extract_tb(e.__traceback__)[-1]
        code = _failed("render", [{
            "msg": f"diagonaldiagrams could not draw this input ({type(e).__name__}: {e}, {os.path.basename(where.filename)} line {where.lineno})",
            "fix": "run validate on it; if that passes, this is a bug in diagonaldiagrams worth reporting with the input"}], code=2)
    if code:
        raise SystemExit(code)

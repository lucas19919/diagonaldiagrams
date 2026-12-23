"""validate and infer."""
import json, os
from ._draw import ICONS
from .errors import SpecError
from ._issues import _FITS, _SPEC_KEYS, _vissue
from ._output import emit
from ._text import _wrap_px
from .mermaid import load_spec
from ._lazy import lazy

_validate_chart = lazy("diagonaldiagrams.charts.render", "_validate_chart")
_validate_math_spec = lazy("diagonaldiagrams.charts.render", "_validate_math_spec")


OWN_TYPES = ("spec", *_SPEC_KEYS, "iso", "mermaid", "scatter", "bar", "line", "geo")  # every other type is a chart kind


def do_validate(args):
    vtype = args.type or "scatter"
    kind = vtype if vtype in ("flow", "arch", "seq", "schema") else None  # a diagram spec of that kind
    roles = {f: getattr(args, f) for f in ("size", "label", "parent", "val", "a", "b", "lo", "hi")}
    x, y = args.x, args.y
    if vtype == "bar":  # the names bar and geo give their columns
        x, y = args.cat or x, args.val or y
    elif vtype == "geo":
        x, y = args.lon or x, args.lat or y
    errors, warnings = _validate_target(args.target, vtype, x, y, args.group, args.facet, kind=kind, roles=roles)
    return emit({"ok": not errors, "errors": errors, "warnings": warnings})


def _validate_target(target, vtype="scatter", x=None, y=None, group=None, facet=None, kind=None, unbounded=False,
                     roles=None):
    """Every check `validate` runs, as (errors, warnings). Render calls it before drawing.
    roles: the other column flags a chart type reads (size, label, parent, val, a, b, lo, hi)."""
    from types import SimpleNamespace
    args = SimpleNamespace(target=target, type=vtype, x=x, y=y, group=group, facet=facet, no_budget=unbounded,
                           **(roles or {}))
    errors, warnings = [], []
    if vtype not in OWN_TYPES:  # a chart kind, or one that was removed: that says what to use
        _validate_chart(vtype, target, args, errors, warnings)
        return errors, warnings
    if not os.path.isfile(target):
        return [{"msg": f"no file {target}", "fix": "check the path; write the spec or CSV first"}], []
    if vtype == "iso":
        from .iso import check
        try:
            return check(load_spec(target, "iso"))
        except ValueError as e:  # JSON's errors are ValueErrors
            return [{"msg": f"bad JSON: {e}", "fix": "strict JSON: double quotes, no trailing commas, no comments"}], []
    if target.lower().endswith((".mmd", ".mermaid")):
        from .mermaid import _mermaid_kind
        from .mermaid_more import CHARTS, chart
        with open(target, encoding="utf-8-sig") as f:
            text = f.read()
        word = _mermaid_kind(text)
        if word in CHARTS:
            return _check_mermaid_chart(text, word, chart, CHARTS[word])
    if vtype == "geo" or args.target.endswith(".csv"):
        from .plots import check_table
        try:
            check_table(vtype, args.target, args.x, args.y, args.group, args.facet, warnings)
        except SpecError as e:
            _vissue(errors, warnings, "E", e.msg, e.fix)
    else:
        try:
            spec = load_spec(args.target, kind)
        except (FileNotFoundError, json.JSONDecodeError, SystemExit, ValueError) as e:
            return [{"msg": f"the JSON can't be read: {_json_where(e)}", "fix": "use double quotes, and no trailing commas or comments"}], []
        if isinstance(spec, dict) and (spec.get("equations") or spec.get("expr")) and "nodes" not in spec and "actors" not in spec:
            _validate_math_spec(spec, errors, warnings)
        else:
            _validate_spec_dict(spec, errors, warnings, kind)
            if not errors and isinstance(spec, dict):
                errors.extend(_brand(args.target, spec, kind))
    return errors, warnings


def _check_mermaid_chart(text, word, chart, kind):
    """What a Mermaid mindmap, pie or journey says of itself, and the chart it is drawn as."""
    import tempfile
    try:
        body, ext, _, warnings = chart(text, word)
    except SpecError as e:
        return [{"msg": e.msg, "fix": e.fix}], []
    fd, path = tempfile.mkstemp(prefix="diagonaldiagrams-", suffix=ext)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(body)
        errors, more = _validate_target(path, kind, unbounded=True)
    finally:
        os.remove(path)
    return errors, warnings + more


def _brand(target, spec, kind):
    """The project's brand policy (diagonaldiagrams.toml) checked the way render checks it."""
    from . import config
    from .errors import SpecError
    from .inputs.v1 import KINDS, detect
    try:
        cfg = config.load(target)
    except SpecError as e:
        return [{"msg": e.msg, "fix": e.fix}]
    if not (cfg.policies or cfg.palette is not None or cfg.fonts is not None):
        return []
    from .style.styler import Styler
    sheets = list(cfg.sheets) + ([{"name": "the config's fonts", "fonts": cfg.font_files}] if cfg.font_files else [])
    sheets += [dict(p, policy=True) for p in cfg.policies]
    try:
        return Styler(spec, kind if kind in KINDS else detect(spec), sheets=sheets).off_brand(cfg.palette, cfg.fonts)
    except SpecError as e:
        return [{"msg": e.msg, "fix": e.fix}]


def _json_where(e):
    if isinstance(e, json.JSONDecodeError):
        return f"line {e.lineno} column {e.colno}: {e.msg}"
    return str(e)


def _validate_spec_dict(spec, errors, warnings, kind=None):
    """The checks on a diagram spec: appends each finding to errors or warnings."""
    if not _structure_ok(spec, errors, warnings, kind):
        return
    if isinstance(spec, dict) and (spec.get("style") is not None or any(
            isinstance(el, dict) and "style" in el for k in ("nodes", "edges", "actors", "messages", "tables", "relations")
            for el in spec.get(k) or [])):
        from .style.styler import check_styles
        errors.extend(check_styles(spec, kind))
    fit = spec.get("size").get("fit") if isinstance(spec.get("size"), dict) else None
    if fit is not None and str(fit).strip().lower() not in _FITS:
        _vissue(errors, warnings, "E", f"size.fit is {json.dumps(fit)[:40]}, not one of {', '.join(_FITS)}",
                "slide: a slide or a screen-wide figure; page: a document page; column: a docs or notes column, read by scrolling")
    if "actors" in spec or "messages" in spec:
        actors, messages = spec.get("actors", []), spec.get("messages", [])
        a_ids = [a.get("id") for a in actors]
        if len(set(a_ids)) != len(a_ids):
            _vissue(errors, warnings, "E", "duplicate actor ids", "make actor ids unique")
        if len(actors) > 6 and spec.get("budget", True) is not False:
            _vissue(errors, warnings, "W", f"{len(actors)} actors: past 6 a sequence gets hard to read", "split it into sub-sequences if it does; budget false hides this")
        if len(messages) > 16 and spec.get("budget", True) is not False:
            _vissue(errors, warnings, "W", f"{len(messages)} messages: past 16 a sequence gets hard to read", "keep the main exchange if it does; budget false hides this")
        if sum(1 for a in actors if a.get("focal")) > 2 and spec.get("budget", True) is not False:
            _vissue(errors, warnings, "E", "focal on >2 actors erases signal", "max 2 focal actors")
        for m in messages:
            for k in ("from", "to"):
                if m.get(k) not in a_ids:
                    _vissue(errors, warnings, "E", f"a message names '{m.get(k)}', which is not an actor", f"use one of: {', '.join(map(str, a_ids))}")
    elif "tables" in spec or "relations" in spec:
        tables, relations = spec.get("tables", []), spec.get("relations", [])
        t_ids = [t.get("id") for t in tables]
        if len(set(t_ids)) != len(t_ids):
            _vissue(errors, warnings, "E", "duplicate table ids", "make table ids unique")
        if len(tables) > 6 and spec.get("budget", True) is not False:
            _vissue(errors, warnings, "W", f"{len(tables)} tables: past 6 a schema gets hard to read", "split it into views if it does; budget false hides this")
        if sum(1 for t in tables if t.get("focal")) > 2 and spec.get("budget", True) is not False:
            _vissue(errors, warnings, "E", "focal on >2 tables erases signal", "max 2 focal tables")
        for t in tables:
            cols = t.get("columns", [])
            if len(cols) > 12:
                warnings.append({"msg": f"table '{t.get('id')}' has {len(cols)} columns (>12)", "fix": "hide non-essential columns"})
        for rel in relations:
            if rel.get("from") not in t_ids or rel.get("to") not in t_ids:
                _vissue(errors, warnings, "E", f"a relation names '{rel.get('from') if rel.get('from') not in t_ids else rel.get('to')}', which is not a table", f"use one of: {', '.join(map(str, t_ids))}")
    else:
        nodes, edges = spec.get("nodes", []), spec.get("edges", [])
        ids = [n.get("id") for n in nodes]
        if len(set(ids)) != len(ids):
            _vissue(errors, warnings, "E", "duplicate node ids", "make ids unique")
        pinned = [str(n.get("id")) for n in nodes if isinstance(n, dict) and n.get("pin") is not None]
        if pinned:  # a layered figure's boxes stand in rows: a row and a place say where one goes
            warnings.append({"code": "not-drawn", "msg": f"pins are not drawn ({', '.join(pinned[:3])}{', ...' if len(pinned) > 3 else ''})",
                             "fix": "to move a node, give it a row with a place patch, or a rank or order; drop the pin if unwanted"})
        for e in edges:
            for k in ("from", "to"):
                if e.get(k) not in ids:
                    _vissue(errors, warnings, "E", f"an arrow {'starts at' if k == 'from' else 'goes to'} '{e.get(k)}', but there is no node with that id",
                            f"add a node with id '{e.get(k)}', or use one of: {', '.join(map(str, ids))}")
        from .scene.normalize import CHOICES
        directions, arrows = CHOICES["direction"], CHOICES["arrow"]
        if spec.get("direction") is not None and str(spec["direction"]).upper() not in directions:
            _vissue(errors, warnings, "E", f"direction is {json.dumps(spec['direction'])[:40]}, not one of {', '.join(directions)}",
                    "TB runs top to bottom, LR left to right")
        if spec.get("view") not in (None, *CHOICES["view"]):
            _vissue(errors, warnings, "E", f"view is {json.dumps(spec['view'])[:40]}, not one of {', '.join(CHOICES['view'])}",
                    "iso draws the same diagram as blocks on a floor")
        for i, e in enumerate(edges):
            if e.get("arrow", "end") not in arrows:
                _vissue(errors, warnings, "E", f"edges[{i}] arrow is {json.dumps(e['arrow'])[:40]}, not one of {', '.join(arrows)}",
                        "end points at \"to\"; both has a head at each end; none has no head")
            if not isinstance(e.get("hidden", False), bool):
                _vissue(errors, warnings, "E", f"edges[{i}] hidden is {json.dumps(e['hidden'])[:40]}, not true or false",
                        "true places the two nodes as if joined and draws nothing")
        edges = [e for e in edges if e.get("hidden") is not True]  # what the reader sees
        _parents(spec.get("groups") or [], errors, warnings)
        homes = {}
        parents = {g.get("parent") for g in spec.get("groups") or [] if isinstance(g, dict)}
        for g in spec.get("groups") or []:
            if not isinstance(g, dict) or g.get("id") is None:
                _vissue(errors, warnings, "E", f"group {g} has no id", 'write {"id": "core", "name": "Core", "nodes": ["a", "b"]}')
                continue
            members = g.get("nodes") or g.get("members") or []
            unknown = [m for m in members if m not in ids]
            members = members or [n.get("id") for n in nodes if n.get("group") == g["id"]]
            if unknown:
                _vissue(errors, warnings, "E", f"group '{g['id']}' names unknown nodes {unknown}", f"use ids from {ids}")
            if not members and g["id"] not in parents:
                _vissue(errors, warnings, "E", f"group '{g['id']}' lists no nodes, so no frame is drawn",
                        'list its node ids: "nodes": ["a", "b"]')
            for m in members:
                if m in homes and homes[m] != g["id"]:
                    _vissue(errors, warnings, "E", f"node '{m}' is in groups '{homes[m]}' and '{g['id']}'",
                            "a node sits in one frame; keep it in one group")
                homes.setdefault(m, g["id"])
        if spec.get("budget", True) is not False:
            if len(nodes) > 9:
                _vissue(errors, warnings, "W", f"{len(nodes)} nodes: past 9 a figure gets hard to read", "split it into overview and detail views if it does; budget false hides this")
            if len(edges) > 12:
                _vissue(errors, warnings, "W", f"{len(edges)} edges: past 12 a figure gets hard to read", "drop arrows the layout already shows if it does; budget false hides this")
        if sum(1 for n in nodes if n.get("focal")) > 2 and spec.get("budget", True) is not False:
            _vissue(errors, warnings, "E", "focal on >2 nodes erases signal", "keep 1-2 focal, demote rest")
        from collections import Counter
        outdeg = Counter(e["from"] for e in edges if "from" in e)
        shapes = {n["id"]: n.get("shape", "rect") for n in nodes}
        for nid, deg in outdeg.items():
            if shapes.get(nid) == "diamond" and deg > 3 and spec.get("budget", True) is not False:
                _vissue(errors, warnings, "W", f"decision '{nid}' has {deg} exits: past 3 it gets hard to read", "split it into two decisions if it does; budget false hides this")
        unlabeled = []
        for e in edges:
            if shapes.get(e.get("from")) == "diamond" and not e.get("label") and e.get("from") not in unlabeled:
                unlabeled.append(e.get("from"))
        for nid in unlabeled:
            warnings.append({"msg": f"unlabeled exit from diamond '{nid}'", "fix": "label Yes/No or condition"})


_NAMES, _ENDS = (("label", "name"), ("title", "name"), ("text", "name")), (("source", "from"), ("target", "to"), ("name", "label"), ("text", "label"))
# {list: the names other tools give a field, with the one it has here}
OTHER_NAMES = {"nodes": _NAMES, "actors": _NAMES, "tables": _NAMES, "edges": _ENDS, "messages": _ENDS, "relations": _ENDS}


def _parents(groups, errors, warnings):
    """Each group's parent is another group, and none holds itself."""
    up = {g["id"]: g.get("parent") for g in groups if isinstance(g, dict) and g.get("id") is not None}
    for gid, parent in up.items():
        if parent is None:
            continue
        if parent not in up:
            _vissue(errors, warnings, "E", f"group '{gid}' has parent '{parent}', which is not a group",
                    f"use a group id: {', '.join(map(str, up))}")
            continue
        seen = {gid}
        while parent is not None and parent not in seen:
            seen.add(parent)
            parent = up.get(parent)
        if parent == gid:
            _vissue(errors, warnings, "E", f"group '{gid}' contains itself through its parents",
                    "remove one parent so the groups form a tree")


def _structure_ok(spec, errors, warnings, kind=None):
    """The shape every diagram renderer assumes. Run first, so a malformed spec
    gets a sentence and a fix, not a traceback."""
    if not isinstance(spec, dict):
        _vissue(errors, warnings, "E", f"the spec is a JSON {type(spec).__name__}, not an object",
                'wrap it: {"title": "...", "nodes": [...], "edges": [...]}')
        return False
    warnings.extend(spec.get("_warnings") or [])
    if spec.get("_errors"):
        errors.extend(spec["_errors"])
        return False
    have = next((k for k in ("nodes", "actors", "tables") if k in spec), None)
    want = _SPEC_KEYS.get(kind)
    if want and want not in spec:
        other = {"nodes": "flow or arch", "actors": "seq", "tables": "schema"}.get(have)
        _vissue(errors, warnings, "E", f"{kind} needs a '{want}' list" + (f"; this spec has '{have}', which is a {other} spec" if other else ""),
                f"run `describe {kind}` for the shape" + (f", or render it with {other}" if other else ""))
        return False
    lists = {"nodes": ("id", "name"), "edges": ("from", "to"), "actors": ("id",),
             "messages": ("from", "to"), "tables": ("id",), "relations": ("from", "to")}
    main = want or have
    if main and isinstance(spec.get(main), list) and not spec[main]:
        warnings.append({"msg": f"'{main}' is empty, so the figure has nothing in it",
                         "fix": f"add at least one item to '{main}' (describe {kind or 'flow'} shows one)"})
    ok = True
    for key, need in lists.items():
        if key not in spec:
            continue
        items = spec[key]
        if not isinstance(items, list):
            _vissue(errors, warnings, "E", f"'{key}' is a {type(items).__name__}, not a list", f"make '{key}' a JSON array of objects")
            ok = False
            continue
        for i, it in enumerate(items):
            if not isinstance(it, dict):
                eg = "{" + ", ".join(f'"{k}": "..."' for k in need) + "}"
                _vissue(errors, warnings, "E", f"{key}[{i}] is {json.dumps(it)[:40]}, not an object", f"write it as {eg}")
                ok = False
                break
            other = next(((o, k) for o, k in OTHER_NAMES[key] if o in it and it.get(k) in (None, "")), None)
            if other:
                _vissue(errors, warnings, "E", f"{key}[{i}] has '{other[0]}', which is called '{other[1]}' here", f"rename '{other[0]}' to '{other[1]}' in every item of '{key}'")
                ok = False
                break
            miss = [k for k in need if k not in it or it[k] in (None, "")]
            if key in ("nodes", "actors", "tables") and miss == ["name"]:
                continue  # a name falls back to the id
            if miss:
                _vissue(errors, warnings, "E", f"{key}[{i}] has no '{miss[0]}'", f"every item in '{key}' needs {', '.join(need)}")
                ok = False
                break
    for i, n in enumerate(spec.get("nodes") or []):
        if not isinstance(n, dict):
            break
        for k in ("rank", "lane"):
            if k in n and (isinstance(n[k], bool) or not isinstance(n[k], (int, float))):
                _vissue(errors, warnings, "E", f"nodes[{i}] '{n.get('id')}': {k} is {json.dumps(n[k])}, not a number",
                        f"{k} is an integer" + (": -1 left, 0 center, 1 right" if k == "lane" else ": 0 is the top row"))
                ok = False
        if kind == "flow" and n.get("shape") not in (None, "oval", "rect", "diamond", "dot"):
            warnings.append({"msg": f"node '{n.get('id')}' shape '{n.get('shape')}' draws as rect",
                             "fix": "oval | rect | diamond | dot"})
        if kind in ("flow", "arch") and isinstance(n.get("name", ""), str):
            dia = kind == "flow" and n.get("shape") == "diamond"
            need = len(_wrap_px(n.get("name", ""), 100 if dia else 144, 12, True, 99))
            if need > 3:
                warnings.append({"msg": f"node '{n.get('id')}' name needs {need} lines, so its box grows taller than the rest",
                                 "fix": "shorten it" + ("; a decision is a short question" if dia else "; put detail in sub")})
        if n.get("icon") and n.get("icon") not in ICONS:
            warnings.append({"msg": f"node '{n.get('id')}' icon '{n.get('icon')}' is not built in; drawn without it",
                             "fix": "one of " + ", ".join(sorted(ICONS))})
        if kind == "flow" and n.get("shape") == "diamond" and n.get("sub"):
            warnings.append({"msg": f"diamond '{n.get('id')}' does not draw its sub",
                             "fix": "put the detail in the step before the decision"})
    return ok


def do_infer(args):
    from ._data import blank, number, read_csv
    try:
        cols, rows = read_csv(args.target)
    except SpecError as e:
        return emit({"ok": False, "errors": [{"msg": e.msg, "fix": e.fix}]})
    numeric = [c for c in cols if not all(blank(r[c]) for r in rows) and all(number(r[c]) is not None for r in rows if not blank(r[c]))]
    cats = {}
    for c in cols:
        if c not in numeric:
            vals = sorted({r[c] for r in rows if r.get(c)})
            if 1 < len(vals) <= 12:
                cats[c] = vals
    err = next((c for c in numeric if {"err", "error", "sd", "ci", "sem"} & set(c.lower().replace("-", "_").split("_"))), None)
    nums = [c for c in numeric if c != err]
    if len(nums) < 2:
        return emit({"ok": False, "errors": [{"msg": f"a scatter needs 2 numeric columns; found {len(nums)} in {', '.join(cols)}",
                                                   "fix": "for one number per name use bar, for one over time use line"}]})
    ck = list(cats)
    group = ck[0] if ck and len(cats[ck[0]]) <= 8 else None
    facet = next((c for c in ck[1:] if len(cats[c]) <= 4), None)
    said = {"x": nums[0], "y": nums[1], "group": group, "yerr": err, "facet": facet}
    flags = "".join(f' --{k} "{v}"' if " " in v else f" --{k} {v}" for k, v in said.items() if v)
    return emit({"ok": True, "cmd": "scatter", **{k: v for k, v in said.items() if v}, "groups_found": cats,
                      "render": f"diagonaldiagrams scatter {args.target}{flags} -o OUT.svg"})

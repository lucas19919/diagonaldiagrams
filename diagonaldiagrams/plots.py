"""bar, line and scatter."""
from .errors import SpecError
from ._data import clock, column, date, date_ticks, number, read_columns, read_csv, where
from ._draw import axis_ticks, bar_path, corner_rx, figure_heading, fmt_value, nice_ticks, render_pincallout, stacked, tick_labels
from ._text import _humanize, _text_w, _with_unit, esc
from ._theme import MONO, SANS, THEME, _assign_colors, _hit, series_palette


def _read(path, wanted, warn):
    """A CSV's rows by role. wanted: role -> (column asked for, how it is read, required). A required role
    without a name takes the header's next column. Returns (items, dated, role -> column)."""
    cols, rows = read_csv(path)
    names, spare = {}, [c for c in cols if c not in [w[0] for w in wanted.values()]]
    for role, (given, _, required) in wanted.items():
        names[role] = column(cols, given, ()) or (spare.pop(0) if required and spare else None)
        if required and not names[role]:
            raise SpecError(f"no column left for {role} in {', '.join(cols)}", "the CSV needs a column for each axis")
    items, dated = read_columns(rows, {r: (names[r], how, req) for r, (_, how, req) in wanted.items() if names[r]}, warn)
    for role in wanted:
        if not names[role]:
            for it in items:
                it[role] = None
    return items, dated, names


def read_bar(path, cat=None, val=None, group=None, warn=None):
    return _read(path, {"cat": (cat, "text", True), "val": (val, "number", True), "g": (group, "text", False)}, [] if warn is None else warn)


def read_scatter(path, x=None, y=None, group=None, yerr=None, facet=None, warn=None):
    items, _, names = got = _read(path, {"x": (x, "number", True), "y": (y, "number", True), "g": (group, "text", False),
                                         "ye": (yerr, "number", False), "f": (facet, "text", False)}, [] if warn is None else warn)
    low = [it for it in items if it["ye"] is not None and it["ye"] < 0]
    if low:
        raise SpecError(f"{names['ye']} is below 0 ({where(low)})", "an error bar is a distance: use 0 or more")
    return got


def read_line(path, x=None, y=None, group=None, warn=None):
    """Rows sorted along x within each series, each with its place "x" and what the cell says, "said".
    Returns (items, how x is placed: number, date, clock or name, role -> column)."""
    warn = [] if warn is None else warn
    items, _, names = _read(path, {"said": (x, "text", True), "y": (y, "number", True), "g": (group, "text", False)}, warn)
    how, best = "name", 0
    for name, read in (("number", number), ("date", date), ("clock", clock)):
        n = sum(read(it["said"]) is not None for it in items)
        if n > best:
            how, best, reader = name, n, read
    if best < len(items) and best > len(items) / 2:
        odd = [it for it in items if reader(it["said"]) is None]
        raise SpecError(f"{names['said']}: {', '.join(repr(it['said']) for it in odd[:3])} ({where(odd)}) is not a {how}, as the others are",
                        "write them all one way, dates as 2026-03-14, or leave the cell blank to skip the row")
    if best < len(items):
        how = "name"
    order = {s: i for i, s in enumerate(dict.fromkeys(it["said"] for it in items))}
    for it in items:
        it["x"] = order[it["said"]] if how == "name" else reader(it["said"])
    series = {}
    for it in items:
        series.setdefault(it["g"] or "", []).append(it)
    if how == "clock" and any(a["x"] > b["x"] for s in series.values() for a, b in zip(s, s[1:])):
        how = "name"  # past midnight, a clock without a date does not say which day
        for it in items:
            it["x"] = order[it["said"]]
    twice = 0
    for s in series.values():
        s.sort(key=lambda it: it["x"])
        twice += sum(a["x"] == b["x"] for a, b in zip(s, s[1:]))
    if twice:
        warn.append({"msg": f"rows that repeat an x of their series: {twice}, drawn as a vertical step",
                     "fix": "pass --group with the column that tells them apart, or average them"})
    return [it for s in series.values() for it in s], how, names


def check_table(kind, path, x, y, group, facet, warnings):
    """What validate checks of a bar, line, scatter or geo table: that it reads, and that it isn't too full."""
    def over(n, most, what, fix):
        if n > most:
            warnings.append({"msg": f"{n} {what} > {most}", "fix": fix})
    if kind == "geo":
        from .geo import read_places
        over(len(read_places(path, y, x, warn=warnings)[0]), 400, "points", "aggregate, or keep the area you want to show")
    elif kind == "bar":
        items, _, _ = read_bar(path, x, y, warn=warnings)
        over(len({it["cat"] for it in items}), 12, "categories", "sort, keep the top 11 and add the rest up as Other")
        over(len(items), 24, "bars", "aggregate or keep the top ones")
    elif kind == "line":
        items, _, _ = read_line(path, x, y, group, warnings)
        over(len({it["g"] for it in items}), 6, "series", "keep the ones that matter")
    else:
        items, _, _ = read_scatter(path, x, y, group, facet=facet, warn=warnings)
        if len(items) > 5000:
            warnings.append({"msg": f"{len(items)} points: 5,000 of them, picked at random, are drawn", "fix": "aggregate or --facet if that hides the pattern"})
        for name, role in ((group, "g"), (facet, "f")):
            over(len({it[role] for it in items}), 8, f"values in {name}", "keep the top 7 and join the rest as Other")


def render_scatter(spec_path, xcol, ycol, title, subtitle, xlabel, xunit, ylabel, yunit,
                    groupcol=None, yerrcol=None, facetcol=None, source="", corners="editorial",
                    chrome=True, width=None, facet_dir="row", theme=None, notes=None,
                    grid=True, markers=True, highlights=None, grow=0):
    """Scatter: title and subtitle on the figure, nice ticks, groups, error bars, facets.
    chrome=False skips the heading. grid draws the tick rules. markers draws the dots.
    highlights (category, x, or group) are drawn larger in accent.
    facet_dir=row (side-by-side) or col (stacked, for social)."""
    t = theme or THEME
    items, _, cols = read_scatter(spec_path, xcol, ycol, groupcol, yerrcol, facetcol)
    xc, yc = cols["x"], cols["y"]
    # a blank group, error or facet is left off its row
    rows = [{k: v for k, v in it.items() if k in ("x", "y") or (k in ("g", "ye", "f") and v not in (None, ""))} for it in items]
    facets = sorted({d.get("f", "") for d in rows})
    groups = sorted({d.get("g", "") for d in rows if d.get("g")})
    _pal = series_palette(t, highlights)
    palette = _assign_colors(groups, _pal, highlights) if groups else {}
    # One scale for every facet, including the error bars, so panel B is comparable to panel A.
    xs = [d["x"] for d in rows]
    ylo = [d["y"] - d.get("ye", 0) for d in rows]
    yhi = [d["y"] + d.get("ye", 0) for d in rows]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ylo), max(yhi)
    if xmin == xmax:
        xmax = xmin + 1
    if ymin == ymax:
        ymax = ymin + 1
    padx, pady = (xmax - xmin) * 0.06, (ymax - ymin) * 0.08
    xmin -= padx
    xmax += padx
    ymin -= pady
    ymax += pady
    if min(xs) >= 0:
        xmin = max(0, xmin)
    if min(ylo) >= 0:
        ymin = max(0, ymin)
    xt = nice_ticks(xmin, xmax)
    yt = axis_ticks(ymin, ymax)

    def panel_svg(dset, panel_tag, px, py, pw, ph, show_y):
        sx = lambda v: px + (v - xt[0]) / (xt[-1] - xt[0]) * pw if len(xt) > 1 and xt[-1] != xt[0] else px + pw / 2
        sy = lambda v: (py + ph) - (v - yt[0]) / (yt[-1] - yt[0]) * ph if len(yt) > 1 and yt[-1] != yt[0] else py + ph / 2
        p = []
        # panel tag A/B
        if panel_tag:
            p.append(f'<text x="{px}" y="{py-10}" font-size="13" font-weight="600" font-family="{SANS}" fill="{t["ink"]}">{esc(panel_tag)}</text>')
        if grid:
            for v in xt:
                p.append(f'<line x1="{sx(v):.1f}" y1="{py}" x2="{sx(v):.1f}" y2="{py+ph}" stroke="{t["rule"]}" stroke-width="0.8"/>')
            for v in yt:
                p.append(f'<line x1="{px}" y1="{sy(v):.1f}" x2="{px+pw}" y2="{sy(v):.1f}" stroke="{t["rule"]}" stroke-width="0.8"/>')
        # decluttered spines: bottom + left only
        p.append(f'<line x1="{px}" y1="{py+ph}" x2="{px+pw}" y2="{py+ph}" stroke="{t["ink"]}" stroke-width="1.2"/>')
        p.append(f'<line x1="{px}" y1="{py}" x2="{px}" y2="{py+ph}" stroke="{t["ink"]}" stroke-width="1.2"/>')
        # Every point is drawn: up to 400 as dots with a tooltip, up to 5,000 as small translucent
        # dots so density shows, past that a fixed random sample of 5,000 (the footer says so).
        many = len(dset) > 400
        shown = dset if len(dset) <= 5000 else __import__("random").Random(7).sample(dset, 5000)
        # error bars first, then points
        for d in ([] if many else dset):
            if "ye" in d:
                y1 = sy(d["y"] - d["ye"]); y2 = sy(d["y"] + d["ye"])
                col = palette.get(d.get("g", ""), t["muted"])
                p.append(f'<line x1="{sx(d["x"]):.1f}" y1="{y1:.1f}" x2="{sx(d["x"]):.1f}" y2="{y2:.1f}" stroke="{col}" stroke-width="1"/>')
                p.append(f'<line x1="{sx(d["x"])-4:.1f}" y1="{y1:.1f}" x2="{sx(d["x"])+4:.1f}" y2="{y1:.1f}" stroke="{col}"/>')
                p.append(f'<line x1="{sx(d["x"])-4:.1f}" y1="{y2:.1f}" x2="{sx(d["x"])+4:.1f}" y2="{y2:.1f}" stroke="{col}"/>')
        for d in shown:
            hit = _hit(highlights, d.get("g"), d["x"], f"{d['x']:g}")
            if not markers and not hit:
                continue
            col = t["accent"] if hit else palette.get(d.get("g", ""), t["muted"])
            if many and not hit:
                p.append(f'<circle cx="{sx(d["x"]):.1f}" cy="{sy(d["y"]):.1f}" r="2.2" fill="{col}" fill-opacity=".35"/>')
                continue
            rad = 6.4 if hit else 4.2
            tip = (f'{d["g"]} · ' if d.get("g") else "") + f'{d["x"]:,.10g}, {d["y"]:,.10g}'
            p.append(f'<circle cx="{sx(d["x"]):.1f}" cy="{sy(d["y"]):.1f}" r="{rad}" fill="{col}" fill-opacity=".9" stroke="{t["card"]}" stroke-width="1">'
                     f'<title>{esc(tip)}</title></circle>')
        for ni, pn in enumerate(notes or []):
            try:
                nx, ny = float(pn["x"]), float(pn["y"])
            except (KeyError, TypeError, ValueError):
                continue
            if len(xt) > 1 and len(yt) > 1 and xt[0] <= nx <= xt[-1] and yt[0] <= ny <= yt[-1] \
                    and ni not in drawn_notes:
                drawn_notes.add(ni)
                p.append(render_pincallout(t, sx(nx), sy(ny), pn.get("text", ""), top=py + 4, rx=corner_rx(corners) / 2))
        # ticks
        for v, s in zip(xt, tick_labels(xt)):
            p.append(f'<text x="{sx(v):.1f}" y="{py+ph+18}" font-size="10" font-family="{MONO}" fill="{t["soft"]}" text-anchor="middle">{esc(s)}</text>')
        if show_y:
            for v, s in zip(yt, tick_labels(yt)):
                p.append(f'<text x="{px-8}" y="{sy(v)+3:.1f}" font-size="10" font-family="{MONO}" fill="{t["soft"]}" text-anchor="end">{esc(s)}</text>')
        return "\n".join(p), len(dset)

    W = width or 760
    faceted = bool(facetcol and len(facets) > 1)
    if chrome:
        head_bits, head_h = figure_heading(t, title, subtitle, x=36, width=W)
        if faceted:
            head_h += 18
    else:
        head_bits, head_h = [], 12
    if facet_dir == "col" and faceted:
        panel_h, gap = 250, 64
        fig_h = panel_h * len(facets) + gap * (len(facets) - 1)
        fig_w = W - 72
    else:
        fig_w, fig_h = W - 72, max(200, 360 + grow)
    keys, kx, ky = [], 72, 0  # the legend's places, in rows
    for g in groups:
        wide = 16 + max(len(g) * 7, _text_w(g, 11))
        if kx > 72 and kx + wide > W - 20:
            kx, ky = 72, ky + 18
        keys.append((g, kx, ky))
        kx += wide + 24
    foot_h = 96 + ky if groups else 70
    H = head_h + fig_h + foot_h + 30
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" role="img" viewBox="0 0 {W} {H}" width="{W}"><title>{esc(title)}</title>',
         f'<desc>{esc((subtitle + " " if subtitle else "") + (xlabel or "") + " vs " + (ylabel or ""))}</desc>',
         f'<rect width="{W}" height="{H}" fill="{t["card"]}"/>']
    s.extend(head_bits)
    ox, oy = 72, head_h
    drawn_notes = set()  # each pin drawn once (first panel whose domain contains it)
    if faceted and facet_dir == "col":
        for i, fv in enumerate(facets):
            dset = [d for d in rows if d.get("f") == fv]
            tag = chr(65 + i)
            label = tag if not fv or fv == tag else f"{tag} · {fv}"
            blk, _ = panel_svg(dset, label, ox, oy + i * (panel_h + gap), fig_w - 72, panel_h - 40, show_y=True)
            s.append(blk)
    elif faceted:
        gutter = 48
        pw = (fig_w - 72 - gutter * (len(facets) - 1)) / len(facets)
        for i, fv in enumerate(facets):
            dset = [d for d in rows if d.get("f") == fv]
            tag = chr(65 + i)
            label = tag if not fv or fv == tag else f"{tag} · {fv}"
            blk, _ = panel_svg(dset, label, ox + i * (pw + gutter), oy, pw, fig_h - 40, show_y=True)
            s.append(blk)
    else:
        blk, _ = panel_svg(rows, "", ox, oy, fig_w - 72, fig_h - 40, show_y=True)
        s.append(blk)
    # axis titles with units (clear of tick labels at +18)
    xlab = _with_unit(xlabel or _humanize(xc), xunit)
    ylab = _with_unit(ylabel or _humanize(yc), yunit)
    foot_top = oy + fig_h
    s.append(f'<text x="{ox + (fig_w-72)/2}" y="{foot_top+42}" font-size="12" font-weight="600" font-family="{SANS}" fill="{t["ink"]}" text-anchor="middle" data-role="xaxis">{esc(xlab)}</text>')
    s.append(f'<text x="20" y="{oy + fig_h/2}" font-size="12" font-weight="600" font-family="{SANS}" fill="{t["ink"]}" text-anchor="middle" transform="rotate(-90 20,{oy + fig_h/2})" data-role="yaxis">{esc(ylab)}</text>')
    # legend row below axis title
    if groups:
        for g, lx, ly in keys:
            ly += foot_top + 66
            s.append(f'<circle cx="{lx+6}" cy="{ly-4}" r="5" fill="{palette[g]}" stroke="{t["card"]}"/>')
            s.append(f'<text x="{lx+16}" y="{ly}" font-size="11" font-family="{SANS}" fill="{t["ink"]}" data-role="series">{esc(g)}</text>')
    # stats + source inside figure (no duplicated n)
    n = len(rows)
    note = f"n = {n}" + (" · 5,000 shown, a random sample" if n > 5000 else "")
    if len(rows) > 2:
        try:
            mx = sum(d["x"] for d in rows) / n; my = sum(d["y"] for d in rows) / n
            num = sum((d["x"] - mx) * (d["y"] - my) for d in rows)
            den = (sum((d["x"] - mx) ** 2 for d in rows) * sum((d["y"] - my) ** 2 for d in rows)) ** 0.5
            if den:
                note += f" · Pearson r = {num/den:.2f}"
        except Exception:
            pass
    src = (source or "").strip()
    if src:
        import re as _re
        src = _re.sub(r"^\s*n\s*=\s*\d+\s*[·•\-–]\s*", "", src)  # caller already gets n
        note += f" · Source: {src}" if not src.lower().startswith("source") else f" · {src}"
    s.append(f'<text x="36" y="{H-12}" font-size="10.5" font-family="{MONO}" fill="{t["soft"]}">{esc(note)}</text>')
    s.append("</svg>")
    return "\n".join(s), W, H, n


def _val(v, unit):
    """A value with its unit, as a reader writes it: 85%, 154 ms."""
    s = fmt_value(v)
    return s + unit if unit == "%" else (f"{s} {unit}" if unit else s)


def _ref_lines(refs):
    """Reference lines as (value, label) pairs, from dicts with "at" and an optional "text"."""
    out = []
    for r in refs or []:
        try:
            out.append((float(r["at"]), str(r.get("text") or "")))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _value_ticks(vmin, vmax, unit, spare=True):
    """A value axis's ticks. Percents that reach past 50 but stay within 0 to 100 run 0, 25, 50, 75,
    100, so the axis ends at the whole. Otherwise nice ticks, with a spare step past the longest bars
    when spare, so their labels stay inside the plot."""
    if unit == "%" and vmin >= 0 and 50 <= vmax <= 100:
        return [0, 25, 50, 75, 100]
    ticks = axis_ticks(vmin, vmax, n=5) if spare else nice_ticks(vmin, vmax, n=5)
    if spare and vmin < 0 and vmin - ticks[0] < (ticks[-1] - ticks[0]) * 0.06:  # the same room under a negative bar
        ticks.insert(0, float(f"{2 * ticks[0] - ticks[1]:.12g}"))
    return ticks


def _key(t, items, top, left, right):
    """A row of series keys under the heading, a swatch then the name, wrapping before right.
    Returns (svg bits, height); no items is no key and no height."""
    if not items:
        return [], 0
    bits, x, base = [], left, top + 6
    for name, col in items:
        w = 18 + _text_w(name, 11.5) + 22
        if x > left and x + w - 22 > right:
            x, base = left, base + 20
        bits.append(f'<rect x="{x:.1f}" y="{base - 10}" width="12" height="12" rx="2" fill="{col}"/>')
        bits.append(f'<text x="{x + 18:.1f}" y="{base}" font-size="11.5" font-family="{SANS}" fill="{t["ink"]}" '
                    f'data-role="series">{esc(name)}</text>')
        x += w
    return bits, base - top + 14


def _ref_svg(t, x1, y1, x2, y2):
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{t["muted"]}" '
            f'stroke-width="1.2" stroke-dasharray="5 4"/>')


def _axis_title(t, text, x, y, role, anchor="start"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="12" font-weight="600" font-family="{SANS}" fill="{t["ink"]}" '
            f'text-anchor="{anchor}" data-role="{role}">{esc(text)}</text>')


def _bar_el(shape, fill, hit, tip):
    """A bar with its tooltip. Sharp corners are a rect; rounded corners are a path."""
    end = "rect" if shape.startswith("<rect") else "path"
    opacity = "1" if hit else "0.85"
    return f'{shape} fill="{fill}" fill-opacity="{opacity}"><title>{esc(tip)}</title></{end}>'


def render_bar(spec_path, catcol, valcol, title, subtitle="",
               groupcol=None, orientation="v", sort="none", xlabel="", ylabel="",
               unit="", source="", corners="editorial", chrome=True, width=None, theme=None, notes=None,
               grid=True, markers=True, highlights=None, refs=None, grow=0):
    """Bars from a CSV: vertical or horizontal (orientation h), grouped by a column, sorted or not.
    The value axis's title sits above the plot, the key under the heading in the order the bars are
    drawn, and refs (dicts with at and text) draw dashed reference lines."""
    t = theme or THEME
    items, _, cols = read_bar(spec_path, catcol, valcol, groupcol)
    cc, vc = cols["cat"], cols["val"]
    rows = [{k: it[k] for k in ("cat", "val", "g") if it[k] is not None} for it in items]
    if sort == "asc":
        rows.sort(key=lambda d: d["val"])
    elif sort == "desc":
        rows.sort(key=lambda d: d["val"], reverse=True)
    lines = _ref_lines(refs)
    vals = [d["val"] for d in rows] + [v for v, _ in lines]
    vmin, vmax = min(vals), max(vals)
    if vmin >= 0:
        vmin = 0
    if vmin == vmax:
        vmax = vmin + 1
    ticks = _value_ticks(vmin, vmax, unit)
    tick_txt = tick_labels(ticks, unit)
    span = (ticks[-1] - ticks[0]) or 1
    W = width or 760
    head_bits, head_h = figure_heading(t, title, subtitle, x=36, width=W) if chrome else ([], 12)
    groups = sorted({d.get("g", "") for d in rows if d.get("g")})
    colors = _assign_colors(groups, series_palette(t, highlights, reserve=True), highlights)
    horizontal = orientation == "h"
    cats, buckets = [], {}
    for d in rows:
        buckets.setdefault(d["cat"], []).append(d)
        if d["cat"] not in cats:
            cats.append(d["cat"])
    # one slot per category when a group column splits it; otherwise one bar per row
    slot_members = [buckets[c] for c in cats] if groups else [[d] for d in rows]
    n = len(slot_members)
    rx = corner_rx(corners)

    def color(d):
        return t["accent"] if _hit(highlights, d["cat"], d.get("g")) else colors.get(d.get("g", ""), t["link"])

    # the key, in drawing order; left out when it would only repeat the category names
    key_items = []
    if groups and not all(len(m) == 1 and m[0].get("g") == m[0]["cat"] for m in slot_members):
        for d in rows:
            if d.get("g") and d["g"] not in [k for k, _ in key_items]:
                key_items.append((d["g"], t["accent"] if _hit(highlights, d["g"]) else colors[d["g"]]))
    key_bits, key_h = _key(t, key_items, head_h, 36, W - 36)
    top = head_h + key_h
    vtitle = _with_unit(ylabel or _humanize(valcol), "" if unit == "%" else unit) if (ylabel or valcol) else ""
    ctitle = xlabel or (_humanize(catcol) if catcol and not horizontal else "")
    labelled = any(txt for _, txt in lines)
    if horizontal:
        most = max(len(m) for m in slot_members)
        label_w = min(240, max(48, max(_text_w(m[0]["cat"], 12) for m in slot_members)))
        ox = 36 + label_w + 12
        oy = top + (24 if ctitle else 0) + (20 if labelled else 8)
        row_h = (30 if n > 8 else 38) + 18 * (most - 1)
        ph = max(80, n * row_h) + grow
        ph = max(ph, 60, n * (row_h - 10)) if grow else ph
        pw = W - ox - 64
        H = oy + ph + (78 if vtitle else 46)
    else:
        oy = top + (26 if vtitle else 10)
        ox = 36 + max(_text_w(s, 10) for s in tick_txt) + 10
        pw, ph = W - ox - 36, max(160, 320 + grow)
        slot_w = pw / max(1, n)
        names = stacked([m[0]["cat"] for m in slot_members], slot_w, 10.5)
        drop = 13 + 13 * max(map(len, names)) if names else max(_text_w(m[0]["cat"], 10.5) for m in slot_members) * 0.65 + 24
        H = oy + ph + drop + (28 if ctitle else 0) + 34
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" role="img" viewBox="0 0 {W} {H:.0f}" width="{W}"><title>{esc(title)}</title>',
             f'<desc>{esc(subtitle or (cc + " vs " + vc))}</desc>',
             f'<rect width="{W}" height="{H:.0f}" fill="{t["card"]}"/>']
    parts.extend(head_bits)
    parts.extend(key_bits)

    def _sx(v):
        return ox + (v - ticks[0]) / span * pw

    def _sy(v):
        return (oy + ph) - (v - ticks[0]) / span * ph

    zero = 0 if ticks[0] <= 0 <= ticks[-1] else ticks[0]
    if horizontal:
        for v, txt in zip(ticks, tick_txt):
            x_pos = _sx(v)
            if grid:
                parts.append(f'<line x1="{x_pos:.1f}" y1="{oy}" x2="{x_pos:.1f}" y2="{oy+ph}" stroke="{t["rule"]}" stroke-width="0.8"/>')
            parts.append(f'<text x="{x_pos:.1f}" y="{oy+ph+16}" font-size="10" font-family="{MONO}" fill="{t["soft"]}" text-anchor="middle">{esc(txt)}</text>')
        parts.append(f'<line x1="{_sx(zero):.1f}" y1="{oy}" x2="{_sx(zero):.1f}" y2="{oy+ph}" stroke="{t["ink"]}" stroke-width="1.2"/>')
        band = ph / max(1, n)
        for i, members in enumerate(slot_members):
            cy = oy + (i + 0.5) * band
            gap = 3
            bh = min(22 if grow <= 0 else 34, (band * 0.74 - gap * (len(members) - 1)) / len(members))
            top0 = cy - (bh * len(members) + gap * (len(members) - 1)) / 2
            parts.append(f'<text x="{ox-12}" y="{cy+4:.1f}" font-size="12" font-family="{SANS}" fill="{t["ink"]}" text-anchor="end">{esc(members[0]["cat"])}</text>')
            for j, d in enumerate(members):
                by = top0 + j * (bh + gap)
                x0, x1 = _sx(zero), _sx(d["val"])
                bx, bw = (x1, x0 - x1) if d["val"] < zero else (x0, x1 - x0)
                cap = "left" if d["val"] < zero else "right"
                hit = _hit(highlights, d["cat"], d.get("g"))
                more = 2 if hit else 0
                shape = bar_path(bx, by - more / 2, bw, bh + more, rx, cap)
                if shape:
                    tip = (f'{d["g"]} · ' if d.get("g") else "") + f'{d["cat"]}: {_val(d["val"], unit)}'
                    parts.append(_bar_el(shape, color(d), hit, tip))
                if markers:
                    val_str = _val(d["val"], unit)
                    outside = (bx - 6) if d["val"] < zero else (bx + bw + 6)
                    weight = ' font-weight="600"' if hit else ""
                    if d["val"] >= zero and outside + _text_w(val_str, 10.5) > ox + pw + 56:
                        parts.append(f'<text x="{bx+bw-6:.1f}" y="{by+bh/2+4:.1f}" font-size="10.5"{weight} font-family="{MONO}" fill="{t["card"]}" text-anchor="end">{esc(val_str)}</text>')
                    else:
                        anchor = "end" if d["val"] < zero else "start"
                        parts.append(f'<text x="{outside:.1f}" y="{by+bh/2+4:.1f}" font-size="10.5"{weight} font-family="{MONO}" fill="{t["ink"]}" text-anchor="{anchor}">{esc(val_str)}</text>')
        for v, txt in lines:
            parts.append(_ref_svg(t, _sx(v), oy - 4, _sx(v), oy + ph))
            if txt:
                parts.append(f'<text x="{_sx(v):.1f}" y="{oy-9:.1f}" font-size="10.5" font-family="{SANS}" fill="{t["muted"]}" text-anchor="middle">{esc(txt)}</text>')
        if ctitle:
            parts.append(_axis_title(t, ctitle, 36, top + 14, "yaxis"))
        if vtitle:
            parts.append(_axis_title(t, vtitle, ox + pw / 2, oy + ph + 40, "xaxis", "middle"))
    else:
        for v, txt in zip(ticks, tick_txt):
            y_pos = _sy(v)
            if grid:
                parts.append(f'<line x1="{ox}" y1="{y_pos:.1f}" x2="{ox+pw}" y2="{y_pos:.1f}" stroke="{t["rule"]}" stroke-width="0.8"/>')
            parts.append(f'<text x="{ox-10}" y="{y_pos+3:.1f}" font-size="10" font-family="{MONO}" fill="{t["soft"]}" text-anchor="end">{esc(txt)}</text>')
        base_y = _sy(zero)
        parts.append(f'<line x1="{ox}" y1="{base_y:.1f}" x2="{ox+pw}" y2="{base_y:.1f}" stroke="{t["ink"]}" stroke-width="1.2"/>')
        for i, members in enumerate(slot_members):
            gap = 4
            inner = slot_w * 0.7
            bw = min(48, (inner - gap * (len(members) - 1)) / max(1, len(members)))
            origin = ox + i * slot_w + (slot_w - (bw * len(members) + gap * (len(members) - 1))) / 2
            for j, d in enumerate(members):
                bx = origin + j * (bw + gap)
                y_val = _sy(d["val"])
                by, bh = (y_val, base_y - y_val) if d["val"] >= zero else (base_y, y_val - base_y)
                by = min(max(by, oy), oy + ph)
                bh = max(0.0, min(bh, oy + ph - by))
                cap = "bottom" if d["val"] < zero else "top"
                hit = _hit(highlights, d["cat"], d.get("g"))
                more = 3 if hit else 0
                shape = bar_path(bx - more / 2, by, bw + more, bh, rx, cap)
                if shape:
                    tip = (f'{d["g"]} · ' if d.get("g") else "") + f'{d["cat"]}: {_val(d["val"], unit)}'
                    parts.append(_bar_el(shape, color(d), hit, tip))
                if markers:
                    val_str = _val(d["val"], unit)
                    tip_y = by if d["val"] >= zero else by + bh
                    weight = ' font-weight="600"' if hit else ""
                    if d["val"] >= zero and tip_y < oy + 18:
                        parts.append(f'<text x="{bx+bw/2:.1f}" y="{tip_y+13:.1f}" font-size="10"{weight} font-family="{MONO}" fill="{t["card"]}" text-anchor="middle">{esc(val_str)}</text>')
                    else:
                        ly = tip_y - 6 if d["val"] >= zero else tip_y + 14
                        parts.append(f'<text x="{bx+bw/2:.1f}" y="{ly:.1f}" font-size="10"{weight} font-family="{MONO}" fill="{t["ink"]}" text-anchor="middle">{esc(val_str)}</text>')
            cx = ox + (i + 0.5) * slot_w
            ly = oy + ph + 18
            if not names:
                parts.append(f'<text x="{cx:.1f}" y="{ly:.1f}" font-size="10.5" font-family="{SANS}" fill="{t["ink"]}" text-anchor="end" transform="rotate(-40 {cx:.1f} {ly:.1f})">{esc(members[0]["cat"])}</text>')
            for k, s in enumerate(names[i] if names else ()):
                parts.append(f'<text x="{cx:.1f}" y="{ly + k * 13:.1f}" font-size="10.5" font-family="{SANS}" fill="{t["ink"]}" text-anchor="middle">{esc(s)}</text>')
        for v, txt in lines:
            parts.append(_ref_svg(t, ox, _sy(v), ox + pw, _sy(v)))
            if txt:
                parts.append(f'<text x="{ox+pw:.1f}" y="{_sy(v)-5:.1f}" font-size="10.5" font-family="{SANS}" fill="{t["muted"]}" text-anchor="end">{esc(txt)}</text>')
        if vtitle:
            parts.append(_axis_title(t, vtitle, 36, oy - 14, "yaxis"))
        if ctitle:
            parts.append(_axis_title(t, ctitle, ox + pw / 2, oy + ph + drop + 16, "xaxis", "middle"))
    for nt in (notes or [])[:2]:
        hit = next((d for d in rows if d["cat"] == nt.get("at")), None)
        if hit is None:
            continue
        if horizontal:
            idx = next(i for i, m in enumerate(slot_members) if m[0]["cat"] == hit["cat"])
            cy = oy + (idx + 0.5) * (ph / max(1, n))
            parts.append(render_pincallout(t, _sx(hit["val"]), cy, nt.get("text", ""), above=False, top=oy + 4, rx=corner_rx(corners) / 2))
        else:
            idx = next(i for i, m in enumerate(slot_members) if any(d["cat"] == hit["cat"] for d in m))
            cx = ox + (idx + 0.5) * (pw / max(1, n))
            parts.append(render_pincallout(t, cx, _sy(hit["val"]), nt.get("text", ""), top=oy + 4, rx=corner_rx(corners) / 2))
    src_note = f"{len(rows)} bars" + (f" · Source: {source}" if source else "")  # what it counts, not "n ="
    parts.append(f'<text x="36" y="{H-14:.0f}" font-size="10.5" font-family="{MONO}" fill="{t["soft"]}">{esc(src_note)}</text>')
    parts.append("</svg>")
    return "\n".join(parts), W, H, len(rows)


def _lttb(pts, n):
    """Largest-Triangle-Three-Buckets: the n points that keep a long line's shape (peaks and dips)."""
    if len(pts) <= n or n < 3:
        return pts
    out, a, every = [pts[0]], 0, (len(pts) - 2) / (n - 2)
    for i in range(n - 2):
        lo, hi = int(i * every) + 1, int((i + 1) * every) + 1
        nlo, nhi = hi, min(int((i + 2) * every) + 1, len(pts))
        ax = sum(p[0] for p in pts[nlo:nhi]) / max(1, nhi - nlo)
        ay = sum(p[1] for p in pts[nlo:nhi]) / max(1, nhi - nlo)
        px, py = pts[a]
        best = max(range(lo, hi), key=lambda j: abs((px - ax) * (pts[j][1] - py) - (px - pts[j][0]) * (ay - py)))
        out.append(pts[best])
        a = best
    out.append(pts[-1])
    return out


def render_line(spec_path, xcol, ycol, title, subtitle="",
                groupcol=None, xlabel="", xunit="", ylabel="", yunit="",
                source="", corners="editorial", chrome=True, width=None, theme=None, notes=None,
                grid=True, markers=True, highlights=None, refs=None, grow=0):
    """Lines from a CSV, one per group, each named at its end. The y axis's title sits above the plot;
    a few numeric x values get a tick each; refs (dicts with at and text) draw dashed reference lines."""
    t = theme or THEME
    rows, how, cols = read_line(spec_path, xcol, ycol, groupcol)
    xc, yc = cols["said"], cols["y"]
    groups = sorted({d["g"] or "" for d in rows})
    palette = _assign_colors(groups, series_palette(t, highlights, reserve=True), highlights)
    lines = _ref_lines(refs)
    ys = [d["y"] for d in rows] + [v for v, _ in lines]
    ymin, ymax = min(ys), max(ys)
    if min(ys) >= 0:
        ymin = 0
    if ymin == ymax:
        ymax = ymin + 1
    yt = _value_ticks(ymin, ymax, yunit, spare=False)
    ytxt = tick_labels(yt, yunit)
    W = width or 760
    head_bits, head_h = figure_heading(t, title, subtitle, x=36, width=W) if chrome else ([], 12)
    multi = len(groups) > 1
    ends = {}
    if multi:
        for g in groups:
            last = [d for d in rows if (d["g"] or "") == g][-1]
            ends[g] = f"{g or 'no group'} {_val(last['y'], yunit if yunit == '%' else '')}"
    right = max([40] + [int(_text_w(v, 11, True)) + 24 for v in ends.values()])
    oy = head_h + 26
    ox = 36 + max(_text_w(s, 10) for s in ytxt) + 10
    pw, ph = W - ox - right, max(160, 320 + grow)
    H = oy + ph + 80
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" role="img" viewBox="0 0 {W} {H:.0f}" width="{W}"><title>{esc(title)}</title>',
             f'<desc>{esc(subtitle or (xc + " vs " + yc))}</desc>',
             f'<rect width="{W}" height="{H:.0f}" fill="{t["card"]}"/>']
    parts.extend(head_bits)
    sy = lambda v: (oy + ph) - (v - yt[0]) / (yt[-1] - yt[0]) * ph if yt[-1] != yt[0] else oy + ph / 2
    for v, txt in zip(yt, ytxt):
        y_pos = sy(v)
        if grid:
            parts.append(f'<line x1="{ox}" y1="{y_pos:.1f}" x2="{ox+pw}" y2="{y_pos:.1f}" stroke="{t["rule"]}" stroke-width="0.8"/>')
        parts.append(f'<text x="{ox-10}" y="{y_pos+4:.1f}" font-size="10" font-family="{MONO}" fill="{t["soft"]}" text-anchor="end">{esc(txt)}</text>')
    xs = [d["x"] for d in rows]
    lo, hi = min(xs), max(xs)
    if how == "number":
        # a handful of x values each get a tick, when they sit far enough apart to label
        seen = sorted(set(xs))
        few = 2 <= len(seen) <= 8 and min(b - a for a, b in zip(seen, seen[1:])) / (hi - lo) * pw >= 32
        xt = seen if few else nice_ticks(lo, hi, n=5)
        lo, hi, marks = xt[0], xt[-1], list(zip(xt, tick_labels(xt)))
    elif how == "name":
        marks = list({d["x"]: d["said"] for d in sorted(rows, key=lambda d: d["x"])}.items())
        every = -(-(max(_text_w(s, 10) for _, s in marks) + 10) * len(marks) // (pw + 60))
        marks = marks[::max(1, int(every))]
    else:
        marks = date_ticks(lo, hi) if hi > lo else [(lo, rows[0]["said"])]
    sx = (lambda v: ox + (v - lo) / (hi - lo) * pw) if hi > lo else (lambda v: ox + pw / 2)
    for v, s in marks:
        parts.append(f'<text x="{sx(v):.1f}" y="{oy+ph+18}" font-size="10" font-family="{MONO}" fill="{t["soft"]}" text-anchor="middle">{esc(s)}</text>')
    parts.append(f'<line x1="{ox}" y1="{oy+ph}" x2="{ox+pw}" y2="{oy+ph}" stroke="{t["ink"]}" stroke-width="1.2"/>')
    for v, txt in lines:
        parts.append(_ref_svg(t, ox, sy(v), ox + pw, sy(v)))
        if txt:
            parts.append(f'<text x="{ox+pw:.1f}" y="{sy(v)-5:.1f}" font-size="10.5" font-family="{SANS}" fill="{t["muted"]}" text-anchor="end">{esc(txt)}</text>')
    end_marks = []
    # a highlighted series is drawn last, over the others
    for g in sorted(groups, key=lambda g: len(groups) > 1 and _hit(highlights, g)):
        g_rows = [d for d in rows if (d["g"] or "") == g]
        pts = []
        for d in g_rows:
            pts.append((sx(d["x"]), sy(d["y"])))
        # a highlighted series is coral end to end: line, dots, and end label
        lit = len(groups) > 1 and _hit(highlights, g)
        col = t["accent"] if lit else palette[g]
        if len(groups) == 1:
            poly_pts = f"{pts[0][0]:.1f},{oy+ph} " + " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in pts) + f" {pts[-1][0]:.1f},{oy+ph}"
            parts.append(f'<polygon points="{poly_pts}" fill="{col}" fill-opacity="0.08"/>')
        drawn = _lttb(pts, 600)  # a long series keeps its shape at a fraction of the points
        path_d = f"M{drawn[0][0]:.1f},{drawn[0][1]:.1f} " + " ".join(f"L{p[0]:.1f},{p[1]:.1f}" for p in drawn[1:])
        parts.append(f'<path d="{path_d}" fill="none" stroke="{col}" stroke-width="{3 if lit else 2.2}" stroke-linecap="round" stroke-linejoin="round"/>')
        dense = len(pts) > 80  # past this the dots merge into a band; keep the highlighted ones
        for i, (xp, yp) in enumerate(pts):
            d = g_rows[i]
            hit = _hit(highlights, d["said"], d["g"], d["x"])
            if (not markers or dense) and not hit:
                continue
            mcol = t["accent"] if hit else col
            rad = 5.6 if hit else 3.5
            tip = (f"{g} · " if multi else "") + f"{d['said']}: {d['y']:,.10g}"
            parts.append(f'<circle cx="{xp:.1f}" cy="{yp:.1f}" r="{rad}" fill="{mcol}" stroke="{t["card"]}" stroke-width="1.2">'
                         f'<title>{esc(tip)}</title></circle>')
        if multi:
            end_marks.append([yp, xp, g, col])
    for nt in (notes or [])[:2]:
        ax = nt.get("at")
        at = {"number": number, "date": date, "clock": clock}.get(how, lambda s: None)(ax)
        if at is None:
            best = next((d for d in rows if d["said"] == str(ax)), None)
        else:
            best = min(rows, key=lambda d: abs(d["x"] - at))
        if best is None:
            continue
        parts.append(render_pincallout(t, sx(best["x"]), sy(best["y"]), nt.get("text", ""), top=oy + 4, rx=corner_rx(corners) / 2))
    end_marks.sort()
    for k in range(1, len(end_marks)):
        end_marks[k][0] = max(end_marks[k][0], end_marks[k - 1][0] + 14)
    for ly, lx, g, col in end_marks:
        parts.append(f'<text x="{ox + pw + 10:.1f}" y="{ly + 4:.1f}" font-size="11" font-weight="600" font-family="{SANS}" '
                     f'fill="{col}" data-role="series">{esc(ends[g])}</text>')
    xlab = _with_unit(xlabel or _humanize(xc), xunit)
    ylab = _with_unit(ylabel or _humanize(yc), "" if yunit == "%" else yunit)
    parts.append(_axis_title(t, xlab, ox + pw / 2, oy + ph + 42, "xaxis", "middle"))
    parts.append(_axis_title(t, ylab, 36, oy - 14, "yaxis"))
    src_note = f"{len(rows)} points" + (f" · Source: {source}" if source else "")  # what it counts, not "n ="
    parts.append(f'<text x="36" y="{H-14:.0f}" font-size="10.5" font-family="{MONO}" fill="{t["soft"]}">{esc(src_note)}</text>')
    parts.append("</svg>")
    return "\n".join(parts), W, H, len(rows)

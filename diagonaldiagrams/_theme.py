"""Themes, palettes and the font stack."""
from .style.tokens import THEME_NAMES, read_theme_file, v1_theme


# The flat theme dicts the renderers read, built from the theme stylesheets (style/themes/*.json).
THEMES = {name: v1_theme(name) for name in THEME_NAMES}
THEME = THEMES["editorial"]  # named, like every theme
CORNERS = ("editorial", "rounded", "sharp")


# --palette's names
PALETTES = {"vivid": ["#4059ad", "#e4572e", "#17a398", "#f3a712", "#8d5a97", "#5fa8d3", "#a8c256", "#5c4742"],
            "earth": ["#7f4f24", "#588157", "#bc6c25", "#457b9d", "#a3b18a", "#dda15e", "#6b705c", "#9d6b53"],
            "ocean": ["#03396c", "#0a7e8c", "#2a9d8f", "#4aa8d8", "#7cc6c3", "#9fb8d9", "#5c7c9d", "#b9d6e8"],
            "mono": ["#1f2937", "#4b5563", "#6b7280", "#8b93a1", "#a7afbb", "#c3c9d2", "#374151", "#9ca3af"]}


def set_colors(t, accent=None, palette=None):
    """--accent and --palette over a theme: the accent with its tint, and the series colors."""
    from .errors import SpecError
    from .style.parse import color
    if accent:
        c = color(accent)
        t["accent"] = f"#{int(c.r):02x}{int(c.g):02x}{int(c.b):02x}"
        t["accent_tint"] = f"rgba({int(c.r)},{int(c.g)},{int(c.b)},{0.12 if is_dark(t) else 0.08})"
    if palette:
        found = PALETTES.get(str(palette).strip().lower())
        if found:
            found = [_seen_on(c, t) for c in found]
        else:
            names = palette if isinstance(palette, list) else str(palette).split(",")
            if len(names) < 2:
                raise SpecError(f"--palette {palette} is one color, or no palette's name", "write 2 or more: #7c3aed,#0891b2; or one of: " + ", ".join(PALETTES))
            found = [f"#{int(c.r):02x}{int(c.g):02x}{int(c.b):02x}" for c in (color(n.strip()) for n in names)]
        t["series"] = found
    return t


def _seen_on(c, t):
    """A named palette's color, moved toward the ink until it stands out from the theme's paper."""
    from .style.parse import color, contrast
    c, paper, ink = color(c), color(t["paper"]), color(t["ink"])
    while contrast(c, paper) < 1.9:
        c = color(f"mix({c.css}, {ink.css}, 12%)")
    return color(c.css).css


def is_dark(t):
    """Is the theme's paper dark?"""
    c = str(t.get("paper", "#fff")).lstrip("#")
    if len(c) != 6:
        return False
    r, g, b = (int(c[k:k + 2], 16) for k in (0, 2, 4))
    return .3 * r + .59 * g + .11 * b < 128


OKABE_ITO_DARK = ["#56B4E9", "#E69F00", "#2dd4a7", "#CC79A7", "#7cc7ff", "#f08a59", "#F0E442", "#e8e8e8"]


def get_theme(name=None, path=None):
    """Resolve a theme dict: a builtin name, plus the keys a --theme-file overrides (its flat v1 keys,
    or a stylesheet's tokens; accent_tint and accent-tint both work)."""
    t = dict(THEMES.get(name or "editorial", THEMES["editorial"]))
    if path:
        t.update(read_theme_file(path))
        if not name:
            name = "custom"
    t["_name"] = name or "editorial"
    return t


def _assign_colors(groups, pal, highlights=None):
    """Palette colors in order, skipping highlighted groups: they draw in the accent, so they
    should not use up a color the next series needs."""
    out, k = {}, 0
    for g in groups:
        if highlights and _hit(highlights, g):
            out[g] = pal[0]
            continue
        out[g] = pal[k % len(pal)]
        k += 1
    return out


def series_palette(t, highlights=None, reserve=False):
    """Colorblind-safe series colors fitting the theme (dark gets brightened set). With a highlight, or
    reserve (bar and line, where --highlight can give the accent to any series), colors close to the
    accent are left out, so only a highlighted series reads as coral, and a series keeps its color
    across figures whether or not one is highlighted."""
    pal = t.get("series") or (OKABE_ITO_DARK if is_dark(t) else OKABE_ITO)
    if not highlights and (not reserve or t.get("series")):  # colors that were asked for are all used
        return pal

    def rgb(c):
        c = str(c).lstrip("#")
        return tuple(int(c[k:k + 2], 16) for k in (0, 2, 4)) if len(c) == 6 else (0, 0, 0)
    acc = rgb(t.get("accent", "#eb6c36"))
    # 90 drops vermillion and the Okabe-Ito orange beside a coral accent; both read as the accent
    far = [c for c in pal if sum((a - b) ** 2 for a, b in zip(rgb(c), acc)) ** 0.5 > 90]
    return far or pal


OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442", "#000000"]


FONT = "system-ui, 'Segoe UI', sans-serif"


SANS = MONO = SERIF = FONT


def _hit(highlights, *vals):
    want = {str(h) for h in (highlights or [])}
    return any(str(v) in want for v in vals if v is not None)

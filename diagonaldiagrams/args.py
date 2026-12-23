"""The command line as data: each command's arguments and options, with the parser and the help that
read them. Not argparse: loading it costs a call more than drawing a small figure does, and its errors
are text on stderr, where every answer of this tool is one line of JSON."""
from types import SimpleNamespace

from ._issues import _FITS
from ._output import LAYOUTS
from ._theme import CORNERS, THEMES
from .errors import UsageError

FORMATS = ("png", "pdf", "svg", "drawio", "excalidraw")
DIAGRAMS = ("flow", "arch", "seq", "schema", "iso", "mermaid")


# An option: {"flags": (takes, default, help)}. takes is a name for the value (text), int, a tuple of the
# words it can be, a list holding any of those for an option that can be
# repeated, or True or False for a switch that stores it. The first long flag names the attribute, and
# RENAMED names the ones that differ.
RENAMED = {"-s --string --spec-text": "spec_text", "-o": "o", "--no-grid": "grid", "--no-markers": "markers", "--svg": "anim"}

_OUT = {"-o": ("OUT", None, "where to draw: writes OUT.svg, OUT.html and the receipt OUT.graph.json")}
_THEME = {"--theme": (tuple(THEMES), None, "the figure's colors (editorial)"),
          "--theme-file": ("FILE", None, "JSON with colors to change in the theme"),
          "--accent": ("COLOR", None, "the highlight color, as #7c3aed"),
          "--palette": ("COLORS", None, "the series colors in order: #7c3aed,#0891b2,... or a name (vivid, earth, ocean, mono)")}
_CORNERS = {"--corners": (CORNERS, None, "the boxes' corners (editorial)")}
_STYLE = {"--style": (["FILE"], None, "a JSON stylesheet, tokens and rules; repeat it, later files win (describe style)")}
_CHECK = {"--no-audit": (True, False, "keep the figure as it is, without the check after drawing"),
          "--outline": (True, False, "add ids and positions to the answer")}
_FONT = {"--font": ("FONT", None, "a font family, or a .ttf, .otf, .ttc or .woff file to measure with"),
         "--embed-fonts": (True, False, "put the font files inside the figure")}
_DRAWING = {
    **_OUT, "-s --string --spec-text": ("TEXT", None, "the spec itself instead of a file"),
    "--fit": (_FITS, None, "where it goes: slide (long flows wrap), page, or column (about 640 px, no wrap)"),
    "--caption": ("TEXT", None, "a line under the figure"), "--figure": ("LABEL", None, 'a label above the title, as "Fig. 3"'),
    **_THEME, **_CORNERS, **_STYLE,
    **_FONT, **_CHECK}
_VIEW = {"--view": (("flat", "iso"), None, "iso: the same diagram as 3D blocks on a floor")}
_DATA = {
    **_OUT, "--title": ("TEXT", "", "the title"), "--subtitle": ("TEXT", "", "a line under the title"),
    "--source": ("TEXT", "", "where the data is from, under the figure"),
    "--highlight": (["VALUE"], None, "a category, x value, group or place to draw in the accent; repeat it"),
    "--no-grid": (False, True, "no gridlines"), "--no-markers": (False, True, "no dots, or no labels on bars"),
    "--grid": (True, True, "gridlines (on)"), "--markers": (True, True, "dots, or labels on bars (on)"),
    "--fit": ("SIZE", None, "slide (960x540), page or column (640 wide), or pixels: 900 or 900x500"),
    "--text-scale": ("N", None, "the text's size: 1.3 is 30% larger"), **_FONT, **_THEME, **_CHECK}
_NOTES = {"--note": (["TEXT"], None, "a callout; give each one its --note-at"),
          "--note-at": (["PLACE"], None, "where a --note points: a category, an x value, or x,y in a scatter")}
_REF = {"--ref": (["VALUE[=LABEL]"], None, "a dashed reference line; repeat it")}


_COLUMN = {"cat": "the categories", "val": "the values", "x": "the x values", "y": "the y values", "group": "a color for each of its values",
           "facet": "a panel for each of its values", "yerr": "how far each error bar reaches", "lat": "latitudes", "lon": "longitudes",
           "label": "the names", "size": "the dots' sizes", "parent": "the item each one is under", "a": "the first value",
           "b": "the second value", "lo": "the low ends", "hi": "the high ends"}


def _columns(*names):
    return {f"--{n}": ("COLUMN", None, "the column with " + _COLUMN[n]) for n in names}


_AXES = {"--xlabel": ("TEXT", None, "the x axis's title"), "--ylabel": ("TEXT", None, "the y axis's title")}
_UNITS = {"--xunit": ("UNIT", "", "after the x title"), "--yunit": ("UNIT", "", "after the y title")}
_ROLES = _columns("x", "y", "group", "size", "label", "parent", "val", "a", "b", "lo", "hi")

# {command: (what it takes, "?" for one that can be left out, its options, what it does)}
COMMANDS = {
    "mermaid": (["spec?"], {**_DRAWING, **_VIEW}, "draw Mermaid: flowchart, stateDiagram, sequenceDiagram, erDiagram, mindmap, pie or journey"),
    "flow": (["spec?"], {**_DRAWING, **_VIEW, "--auto": (True, False, "ignore the ranks in the spec")}, "draw steps and decisions from JSON"),
    "arch": (["spec?"], {**_DRAWING, **_VIEW}, "draw services in layers"),
    "seq": (["spec?"], _DRAWING, "draw messages between actors"),
    "schema": (["spec?"], _DRAWING, "draw tables and their relations"),
    "iso": (["spec?"], _DRAWING, "draw a 3D stack of layers"),
    "bar": (["csv"], {**_columns("cat", "val", "group"), "--orientation": (("v", "h"), "v", "upright or lying bars"),
                      "--sort": (("none", "asc", "desc"), "none", "order the bars by value"), "--unit": ("UNIT", "", "after each value"),
                      **_AXES, **_REF, **_NOTES, **_CORNERS, **_DATA}, "draw bars from a CSV"),
    "line": (["csv"], {**_columns("x", "y", "group"), **_AXES, **_UNITS, **_REF, **_NOTES, **_CORNERS, **_DATA}, "draw lines from a CSV"),
    "scatter": (["csv"], {**_columns("x", "y", "group", "yerr", "facet"), **_AXES, **_UNITS, **_NOTES, **_CORNERS, **_DATA},
                "draw points from a CSV"),
    "geo": (["src"], {**_columns("lat", "lon", "label", "val"), **_DATA}, "draw a map from a CSV with lat and lon, or GeoJSON"),
    "chart": (["kind", "src"], {**_ROLES, "--no-budget": (True, False, "draw more items than the kind's limit"), **_DATA},
              "draw any other kind: chart KIND FILE (describe lists them)"),
    "describe": (["type?"], {}, "show a kind's spec, rules and an example; without one, list the kinds"),
    "validate": (["target"], {"--type": ("KIND", None, "what the file is for (a CSV: scatter; a spec says itself)"), **_ROLES,
                              **_columns("facet", "cat", "lat", "lon")}, "check a spec or CSV without drawing"),
    "audit": (["target"], {}, "check a finished .svg or .html"),
    "export": (["target"], {"--to": (FORMATS, "png", "the format"), "-o": ("FILE", None, "where to write it"),
                            "--layout": (tuple(LAYOUTS), None, "a scatter's page size"),
                            "--width": (int, 1600, "a png's width in pixels"), **_THEME}, "redraw a figure as png, pdf, svg, drawio or excalidraw"),
    "apply": (["spec", "patch"], {"-o": ("FILE", None, "write here, not over the spec"),
                                  "--type": (("flow", "arch", "seq", "schema"), None, "what kind the spec is, when its fields don't say")},
              "change a spec with a JSON list of operations ('-' reads them from stdin)"),
    "diff": (["old", "new"], {}, "say what changed between two drawings"),
    "story": (["story"], {"-o": ("OUT", None, "the page to write"), "--svg": ("FILE", None, "also write a view's motion as an animated SVG"),
                          "--gif": ("FILE", None, "also film it (needs ffmpeg)"),
                          "--video": ("FILE", None, "also film it as .mp4 or .webm (needs ffmpeg)"),
                          "--view": ("ID", None, "the view to film (the first that moves)"), "--fps": (int, 20, "frames a second, 1 to 50"),
                          "--theme-file": _THEME["--theme-file"], **_CORNERS, **_STYLE}, "present one figure as an animated page"),
    "infer": (["target"], {}, "suggest a scatter from a CSV"),
    "mcp": ([], {"--isolate": (True, False, "run each call in its own process, for at most 180 s")}, "serve these commands over MCP on stdio"),
}
NEEDS_OUT = {c for c, (_, options, _) in COMMANDS.items() if "-o" in options} - {"export", "apply"}
REMOVED = {"doc": "draw each figure with mermaid, flow or chart, and link its .svg from the page",
           "sync": "render the specs again, and compare two drawings with diff",
           "monitor": "render the specs again, and compare two drawings with diff",
           "extract": "write the spec yourself, and draw it with flow or arch"}


def near(word, words):
    """ "did you mean X?" for a mistyped word, or None."""
    import difflib
    bare = {w.lstrip("-"): w for w in words}
    hit = difflib.get_close_matches(word.lstrip("-"), list(bare), n=1)
    return f"did you mean {bare[hit[0]]}?" if hit else None


def _dest(flags):
    return RENAMED.get(flags) or flags.split()[0].lstrip("-").replace("-", "_")


def read(argv):
    """The arguments as a namespace with cmd. --help and --version come back as cmd "help", with the
    text to print; a mistake raises UsageError."""
    cmd = argv[0] if argv else "--help"
    if cmd in ("-h", "--help", "help"):
        topic = argv[1] if len(argv) > 1 and argv[1] in COMMANDS else None
        return SimpleNamespace(cmd="help", text=_help(topic) if topic else _overview(), code=0 if argv else 2)
    if cmd == "--version":
        from . import __version__
        return SimpleNamespace(cmd="help", text=f"diagonaldiagrams {__version__}", code=0)
    if cmd in REMOVED:
        raise UsageError(f"the {cmd} command was removed", REMOVED[cmd])
    if cmd not in COMMANDS:
        raise UsageError(f"no command '{cmd}'", near(cmd, COMMANDS) or f"use one of: {', '.join(COMMANDS)}")
    if "-h" in argv or "--help" in argv:
        return SimpleNamespace(cmd="help", text=_help(cmd), code=0)
    wants, options, _ = COMMANDS[cmd]
    a = SimpleNamespace(cmd=cmd)
    flags = {}
    for names, (takes, default, _) in options.items():
        setattr(a, _dest(names), [] if isinstance(takes, list) else default)
        for name in names.split():
            flags[name] = names
    given, k = [], 1
    while k < len(argv):
        arg = argv[k]
        k += 1
        if arg == "--":
            given += argv[k:]
            break
        if arg == "-" or arg[:1] != "-":
            given.append(arg)
            continue
        flag, eq, value = arg.partition("=")
        if flag not in flags:
            raise UsageError(f"{cmd} has no option {flag}", near(flag, flags) or f"use: {' '.join(flags) or 'no options'}")
        names = flags[flag]
        takes = options[names][0]
        if isinstance(takes, bool):
            if eq:
                raise UsageError(f"{flag} takes no value", f"write only {flag}")
            setattr(a, _dest(names), takes)
            continue
        if not eq:
            if k == len(argv) or argv[k] in flags:
                raise UsageError(f"{flag} needs a value", f"write {_shown(flag, takes)}")
            value, k = argv[k], k + 1
        many = isinstance(takes, list)
        value = _value(flag, takes[0] if many else takes, value)
        setattr(a, _dest(names), [*getattr(a, _dest(names)), value] if many else value)
    if len(given) > len(wants):
        raise UsageError(f"{cmd} takes {len(wants) or 'no'} argument{'' if len(wants) == 1 else 's'}, and got {len(given)}: {' '.join(given)}",
                         f"write {_usage(cmd)}")
    for i, want in enumerate(wants):
        if i >= len(given) and not want.endswith("?"):
            raise UsageError(f"{cmd} needs {want.upper()}", f"write {_usage(cmd)}")
        setattr(a, want.rstrip("?"), given[i] if i < len(given) else None)
    if cmd in NEEDS_OUT and not a.o:
        raise UsageError(f"{cmd} needs -o OUT", f"add -o figure.{'html' if cmd == 'story' else 'svg'}")
    return a


def _value(flag, takes, value):
    if takes is int:
        try:
            return int(value)
        except ValueError:
            raise UsageError(f"{flag} is '{value}', not a whole number", f"write {flag} {20 if flag == '--fps' else 1600}") from None
    if isinstance(takes, tuple) and value not in takes:
        raise UsageError(f"{flag} is '{value}', not one of {', '.join(takes)}", near(value, takes) or f"use one of: {', '.join(takes)}")
    return value


def _shown(flag, takes):
    takes = takes[0] if isinstance(takes, list) else takes
    if isinstance(takes, bool):
        return flag
    return f"{flag} " + ("N" if takes is int else "|".join(takes) if isinstance(takes, tuple) else takes)


def _usage(cmd):
    wants, options, _ = COMMANDS[cmd]
    words = [f"[{w[:-1].upper()}]" if w.endswith("?") else w.upper() for w in wants]
    return " ".join(["diagonaldiagrams", cmd, *words, *(["-o OUT"] if cmd in NEEDS_OUT else []), *(["[options]"] if options else [])])


def _table(rows):
    wide = min(34, max(len(left) for left, _ in rows)) + 2
    return "\n".join(f"  {left:<{wide}}{right}" if len(left) < wide else f"  {left}\n  {'':<{wide}}{right}" for left, right in rows)


def _help(cmd):
    _, options, about = COMMANDS[cmd]
    rows = [(_shown(names.replace(" ", ", "), takes), about) for names, (takes, _, about) in options.items()]
    said = "SPEC is a file, or - for stdin.\n\n" if cmd in DIAGRAMS else ""
    return f"{_usage(cmd)}\n\n{about[0].upper()}{about[1:]}.\n\n{said}" + (_table(rows) if rows else "").rstrip()


def _overview():
    return ("diagonaldiagrams COMMAND ... (COMMAND --help for its options)\n\n"
            + _table([(c, about) for c, (_, _, about) in COMMANDS.items()])
            + "\n\nEach answer is one line of JSON: ok, and on failure errors, each with a fix. Exit codes: 0 ok, 1 not ok, 2 a wrong command line.")

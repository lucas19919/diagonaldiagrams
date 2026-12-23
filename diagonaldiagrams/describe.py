"""describe: the contract for every figure type."""
from ._output import emit
from ._draw import ICONS
from .charts.catalog import _chart_meta

FIT = "slide (default) wraps near 4:3 | page wraps toward portrait | column about 640 px wide, no wrap. As size.fit or --fit"
VIEW = "flat (default) | iso: the same diagram as 3D blocks on a floor. A style's height sets how tall a block stands"
FOCAL = "bool, at most 2: drawn in the accent"
_CELLS = ("1,200, $300, 12% and (45) are read as numbers. A cell that is no number is an error; a row with a blank one is "
          "left out and counted in a warning")
_LOOKS = "--title --subtitle --source --theme --accent --palette --no-grid --no-markers"


DESCRIBE = {
    "scatter": {
        "draws": "A dot per row, with Pearson's r in the footer.",
        "reads": "CSV --x --y (numbers), --group, --facet (a panel per value), --yerr (half the bar's length)",
        "cells": _CELLS,
        "options": f"--xlabel --xunit --ylabel --yunit --highlight GROUP|X {_LOOKS}",
        "rules": "Past 400 rows dots are small, past 5,000 a random 5,000 are drawn. Panels share one scale, which need not start at 0.",
        "run": "diagonaldiagrams scatter examples/scatter_groups.csv --x dose --y expr --yerr expr_err --group tissue --facet cohort --xunit mg -o OUT.svg",
    },
    "bar": {
        "draws": "A bar per row from 0, with its value; with --group, a bar per group in each category.",
        "reads": "CSV --cat (names) --val (numbers), --group",
        "cells": _CELLS,
        "options": f"--sort none|asc|desc --orientation v|h --unit ms|% --ref VALUE[=label] (dashed line) --xlabel --ylabel --highlight CATEGORY|GROUP {_LOOKS}",
        "rules": "Past 12 categories or 24 bars is a warning. --unit % ends the axis at 100.",
        "example": "service,p99\nAPI,120\nSearch,340\n",
        "run": "diagonaldiagrams bar DATA.csv --cat service --val p99 --unit ms --sort desc -o OUT.svg",
    },
    "line": {
        "draws": "A line per group, named at its end.",
        "reads": "CSV --x --y (numbers), --group. x is placed to scale when it is numbers, dates (2026-03-14, 2026-03) or "
                 "clock times (10:05), in any row order; other names stand evenly in row order",
        "cells": _CELLS,
        "options": f"--xlabel --xunit --ylabel --yunit --ref VALUE[=label] --highlight GROUP|X {_LOOKS}",
        "rules": "Values of 0 or more start the axis at 0. Past 6 groups is a warning. A line past 600 points is thinned to its shape.",
        "example": "month,signups,product\n2026-01,120,Atlas\n2026-02,150,Atlas\n2026-01,90,Beacon\n2026-02,80,Beacon\n",
        "run": "diagonaldiagrams line DATA.csv --x month --y signups --group product -o OUT.svg",
    },
    "geo": {
        "draws": "Places on a coastline; dot area follows --val. GeoJSON polygons are outlined.",
        "reads": "CSV --lat --lon (found when named lat, lon), --label, --val (0 or more); or GeoJSON Points and Polygons",
        "cells": _CELLS,
        "options": f"--highlight PLACE {_LOOKS}",
        "rules": "Up to 16 places are named. Color areas by a value with chart choropleth.",
        "example": "city,lat,lon,people\nLondon,51.5,-0.1,8.8\nParis,48.9,2.4,2.1\n",
        "run": "diagonaldiagrams geo DATA.csv --label city --val people -o OUT.svg",
    },
    "flow": {
        "reads": "JSON title, sub, nodes[], edges[], groups[]",
        "node": {"id": "", "name": "2-4 words", "shape": "oval start or end | rect step | diamond decision | dot merge", "sub": "small line",
                 "tag": "a kind the shape does not say, e.g. MANUAL", "focal": FOCAL, "rank": "row, 0 on top; automatic when left out",
                 "lane": "-1 | 0 | 1; automatic when left out"},
        "edge": {"from": "id", "to": "id", "label": "always on a decision's exits, at most 3", "focal": "bool: the main path"},
        "view": VIEW,
        "size": FIT,
        "budgets": {"nodes": 9, "edges": 12, "focal": 2, "over": "a warning; split it, or budget false"},
        "example": {"title": "Deploy", "nodes": [{"id": "a", "shape": "oval", "name": "Push"}, {"id": "d", "shape": "diamond", "name": "Risky?", "focal": True},
                                                 {"id": "r", "name": "Review"}, {"id": "s", "shape": "oval", "name": "Ship"}],
                    "edges": [{"from": "a", "to": "d"}, {"from": "d", "to": "r", "label": "yes"}, {"from": "d", "to": "s", "label": "no"}, {"from": "r", "to": "s"}]},
        "run": "diagonaldiagrams flow SPEC.json -o OUT.svg",
    },
    "arch": {
        "reads": "JSON title, sub, nodes[], edges[], groups[]",
        "node": {"id": "", "name": "service", "layer": "row, 0 on top", "sub": "tech, e.g. Go:8080", "tag": "UI|API|SVC|STORE", "icon": "describe icons lists them", "focal": FOCAL},
        "edge": {"from": "id", "to": "id", "label": "verb", "proto": "https: blue arrow", "async": "bool: dashed", "focal": "bool"},
        "view": VIEW,
        "size": FIT,
        "budgets": {"nodes": 9, "edges": 12, "over": "a warning; one view per level, or budget false"},
        "example": {"title": "Shop", "nodes": [{"id": "w", "name": "Web", "layer": 0, "tag": "UI"}, {"id": "a", "name": "Orders", "layer": 1, "sub": "Go:8080", "focal": True},
                                               {"id": "d", "name": "Postgres", "layer": 2, "tag": "STORE"}],
                    "edges": [{"from": "w", "to": "a", "label": "order", "proto": "https"}, {"from": "a", "to": "d", "label": "write"}]},
        "run": "diagonaldiagrams arch SPEC.json -o OUT.svg",
    },
    "seq": {
        "reads": "JSON title, sub, actors[], messages[] in time order",
        "actor": {"id": "", "name": "", "sub": "tech", "tag": "USER|UI|GATEWAY|SVC|STORE", "focal": FOCAL},
        "message": {"from": "id", "to": "id", "label": "call", "proto": "https: blue arrow", "reply": "bool: dashed", "async": "bool: dashed", "focal": "bool"},
        "budgets": {"actors": 6, "messages": 16, "focal": 2, "over": "a warning; split it, or budget false"},
        "example": {"title": "Sign in", "actors": [{"id": "u", "name": "User"}, {"id": "api", "name": "API", "focal": True}],
                    "messages": [{"from": "u", "to": "api", "label": "POST /login"}, {"from": "api", "to": "u", "label": "token", "reply": True}]},
        "run": "diagonaldiagrams seq SPEC.json -o OUT.svg",
    },
    "schema": {
        "reads": "JSON title, sub, tables[], relations[]",
        "table": {"id": "", "name": "", "tag": "AUTH|CORE|AUDIT", "focal": FOCAL,
                  "columns": [{"name": "", "type": "", "pk": "bool", "fk": "bool", "unique": "bool"}]},
        "relation": {"from": "id", "from_col": "", "to": "id", "to_col": "", "label": "1:N|1:1|M:N", "focal": "bool"},
        "size": FIT,
        "budgets": {"tables": 6, "columns_per_table": 12, "over": "a warning; split it, or budget false"},
        "example": {"title": "Teams", "tables": [{"id": "t", "name": "teams", "columns": [{"name": "id", "type": "uuid", "pk": True}]},
                                                 {"id": "u", "name": "users", "columns": [{"name": "id", "type": "uuid", "pk": True}, {"name": "team_id", "type": "uuid", "fk": True}]}],
                    "relations": [{"from": "u", "from_col": "team_id", "to": "t", "to_col": "id", "label": "N:1"}]},
        "run": "diagonaldiagrams schema SPEC.json -o OUT.svg",
    },
    "iso": {
        "reads": "JSON title, sub, layers[], links[], columns (1-8 items a row, default 6): slabs stacked in isometric 3D, the first on top",
        "layer": {"id": "", "name": "left of its slab", "sub": "one short line", "items": "blocks on the slab"},
        "item": {"id": "unique in the figure", "name": "on the block's top, 2 lines", "sub": "tech", "focal": FOCAL,
                 "col": "0-7, optional; else under the item it links to above", "row": "0-7, 0 in front, optional", "style": "", "class": ""},
        "link": {"from": "item id", "to": "item id in another layer", "label": "short", "proto": "https: blue arrow", "async": "bool: dashed", "focal": "bool"},
        "size": FIT,
        "rules": ["a link past a layer goes through a port in its slab; a block in the way is an error",
                  "stylesheets call a layer group, an item node, a link edge; group::title and group::sub are a layer's name and sub",
                  "the audit reads depth: a hidden label, a name off its block's top, or a link through a block is an error"],
        "budgets": {"layers": 8, "items_per_layer": 12, "focal": 2, "over": "past 12 items a warning; past 24, or 8 layers, an error"},
        "example": {"title": "Platform", "layers": [{"id": "apps", "name": "Apps", "items": [{"id": "web", "name": "Web app"}]},
                                                    {"id": "data", "name": "Data", "items": [{"id": "db", "name": "Postgres"}]}],
                    "links": [{"from": "web", "to": "db", "label": "SQL"}]},
        "run": "diagonaldiagrams iso SPEC.json -o OUT.svg",
    },
    "mermaid": {
        "reads": "Mermaid text: flowchart or graph, stateDiagram, sequenceDiagram, erDiagram, mindmap, pie, journey",
        "flowchart": {
            "nodes": "A[step]  A(step)  A([start or end])  A((start or end))  A{decision?}  A[(store)]",
            "arrows": "A --> B   A -->|label| B   A -- label --> B   A -.-> B (dashed)   A ==> B (focal)   A & B --> C",
            "groups": "subgraph id [Title] ... end", "focal": "A:::focal", "icons": "fa:fa-user, fa:fa-database, ... in a label",
        },
        "sequenceDiagram": "participant A as Name | actor U as User | A->>B: call | B-->>A: reply | A-)B: async event",
        "erDiagram": "A ||--o{ B : verb | A { type name PK }",
        "stateDiagram-v2": "[*] --> A : event | A : what it does | state B <<choice>> | state C { ... }",
        "fit": "--fit and --view, or fit: column and view: iso in the front matter between --- lines",
        "not drawn": "classDef and style colors; alt and loop become [guards] on their messages",
        "example": "flowchart TD\n  A([Push]) --> B{Risky?}\n  B -->|yes| C[Review]\n  B -->|no| D([Ship])\n  C --> D",
        "run": "diagonaldiagrams mermaid DIAGRAM.mmd -o OUT.svg",
    },
    "icons": {"use": 'set "icon" on a flow or arch node', "names": sorted(ICONS)},
    "export": {
        "input": "Receipt OUT.graph.json written beside every render.",
        "writes": "diagonaldiagrams export OUT --to png|pdf|svg [--layout figure|wide|slide|social] [--width 1600] [-o FILE]",
        "rules": ["svg works everywhere, zero deps (re-render from receipt)",
                  "layouts figure/wide/slide/social apply to scatter; other types export single layout",
                  "png and pdf use cairosvg when it imports, otherwise headless Edge or Chrome",
                  "the HTML page has Export PNG, which saves the figure from the browser"],
        "budgets": {"png_width_default": 1600},
        "example": "diagonaldiagrams export out/scatter --to svg --layout social",
    },
}


DESCRIBE.update(_chart_meta())
DESCRIBE["story"] = {
    "input": "Story JSON: one figure and its views.",
    "writes": "diagonaldiagrams story STORY.json -o OUT.html [--svg OUT.svg] [--gif OUT.gif] [--video OUT.mp4] [--view ID] [--fps 20] "
              "(the figure itself is drawn as OUT.figure.svg)",
    "shape": {"title": "...", "figure": {"type": "flow|arch|seq|schema|iso|mermaid",
                                         "spec": "a path relative to the story file, or the spec itself"},
              "views": [{"id": "...", "title": "...", "text": "shown under the figure", "notes": "speaker notes (N)",
                         "focus": "selector: the camera frames it", "dim": "selector", "hide": "selector",
                         "highlight": "selector: accent color, heavier line", "reveal": ["one selector per step"],
                         "motion": [{"trace": "a -> b -> c (box ids)", "speed": "px/s, 320", "hold": "s, 1.2",
                                     "packet": "dot|dash", "color": "token or color, accent"},
                                    {"flow": "selector of arrows", "speed": "px/s, 60", "gap": "px, 24", "color": "link"}]}]},
    "rules": ["selectors are the stylesheet's (describe style): #id, group#id node, edge[from=a][to=b], :not(...); a comma lists several",
              "highlight undoes a dim; hide beats both; reveal shows each step at full strength, and an arrow once both its ends show",
              "a selector that matches nothing is a warning; every view has the same layout, so the page animates looks and camera",
              "keys: arrows, Space, Home, End; N shows the notes; a link to #view or #view/step opens it; printing gives a page per step",
              "motion (flow, arch, schema, iso): trace runs a packet along the arrows' routes and lights them; a hop may run against "
              "an arrow; flow runs dots along arrows; traces play in order and their total is the loop; P pauses",
              "--svg writes the first view with motion (or --view) as a seamless animated SVG, in pure Python; "
              "--gif and --video film it through ffmpeg"],
    "example": "diagonaldiagrams story examples/story_platform.json -o out/story.html",
}


DESCRIBE["style"] = None  # built on request: it reads the style package, which most commands never load


def describe_style():
    """The style system, from the code that reads it, so this never drifts from what it accepts."""
    from .style import parse, select
    from .style.tokens import THEME_NAMES, tokens

    def kind(k):
        return "|".join(k) if isinstance(k, tuple) else k
    return {
        "use": "--style FILE (repeatable; later files win) and --font FAMILY on flow, arch, seq and schema; a spec's "
               "\"style\" (one stylesheet or a list); an element's own \"style\"; options.style in MCP and the API",
        "sheet": {"name": "brand", "extends": [" | ".join(THEME_NAMES)], "tokens": {"accent": "#7c3aed"},
                  "rules": {"SELECTOR": {"PROPERTY": "VALUE"}}},
        "cascade": "theme < preset < spec style < --style files < element style < policy; within one sheet the more "
                   "specific selector wins, then the later rule; text properties inherit",
        "selectors": "TYPE #id .class [attr] [attr=v] [attr!=v] [attr^=v] [attr>n] [attr<n] (fields, then data), "
                     "A B (descendant), A > B (child), :pseudo-class, ::pseudo-element",
        "types": list(select.TYPES),
        "pseudo_classes": [":" + p for p in select.PSEUDO_CLASSES],
        "pseudo_elements": ["::" + p for p in select.PSEUDO_ELEMENTS],
        "properties": {name: kind(k) for name, k in sorted(parse.PROPERTIES.items())},
        "values": {"color": "#rgb #rrggbb #rrggbbaa rgb() rgba() hsl() CSS names transparent tokens var(--token) "
                            "mix(a, b, 30%)",
                   "length": "a number (px), 12px, or 1.5em (of the element's font size), or a size token",
                   "border": "WIDTH STYLE COLOR in any order (solid dashed dotted double none), or none",
                   "padding, border-radius": "1 to 4 lengths, in CSS order",
                   "box-shadow": "X Y [BLUR [SPREAD]] COLOR [inset], comma-separated, or none",
                   "paint": "a color, or linear-gradient(ANGLE | to SIDE, COLOR [STOP%], ...)",
                   "encoding": "{\"field\": \"p99\", \"scale\": {...}}: the value comes from each element's data"},
        "sides": {"rect, oval, table": ["top", "right", "bottom", "left"],
                  "diamond": ["top-left", "top-right", "bottom-right", "bottom-left", "(top, right, bottom, left: two edges each)"]},
        "tokens": sorted(k for k, v in tokens("editorial").items() if not isinstance(v, list)),
        "palettes": sorted(k for k, v in tokens("editorial").items() if isinstance(v, list)),
        "example": {"rules": {"node": {"border-top": "3px solid accent"},
                              "node[team=pay]": {"border-left": "4px solid #e11d48"},
                              "edge.critical": {"stroke": "accent", "stroke-width": 2.5},
                              "edge::label": {"text-transform": "none"}}},
    }


def do_describe(args):
    """One line of JSON: it is read by agents, and indenting it costs a third more tokens."""
    if not args.type:
        emit({"types": sorted(DESCRIBE)})
    else:
        emit(describe_style() if args.type == "style" else DESCRIBE[args.type])

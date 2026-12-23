"""The `chart <kind>` types: what each draws, the columns or JSON it reads, its limits, and an example.

Validation, the renderers and describe all read this one table."""

# The header names each role answers to when no flag names its column.
NAMES = {
    "x": ("x", "time", "ts", "date", "day", "at"), "y": ("y",), "val": ("val", "value", "v", "n", "count"),
    "size": ("size", "z", "r"), "cat": ("cat", "category", "name", "label"), "group": ("group", "series", "g"),
    "a": ("a", "left", "start", "before", "lo"), "b": ("b", "right", "end", "after", "hi"),
    "lo": ("lo", "low", "min", "lower"), "hi": ("hi", "high", "max", "upper"),
    "open": ("open", "o"), "high": ("high", "h"), "low": ("low", "l"), "close": ("close", "c"),
    "src": ("src", "from", "source"), "dst": ("dst", "to", "target"),
    "lat": ("lat", "latitude"), "lon": ("lon", "lng", "long", "longitude"),
    "lat2": ("lat2", "latitude2", "dst_lat"), "lon2": ("lon2", "lng2", "longitude2", "dst_lon"),
    "rank": ("rank", "r"), "name": ("name", "id", "node"), "id": ("id", "name", "node"), "parent": ("parent", "pid"),
    "axis": ("axis", "dim", "criteria"), "series": ("series", "group", "g"), "row": ("row", "r"),
    "col": ("col", "column", "c"), "state": ("state", "status"), "est": ("est", "estimate", "effect", "val", "value"),
    "bar": ("bar", "bars"), "line": ("line", "lines"), "date": ("date", "day", "at"), "label": ("label", "name"),
    "start": ("start", "from", "begin"), "end": ("end", "to", "finish"), "at": ("at", "date", "when", "x"),
    "score": ("score", "val", "value"), "note": ("note",), "sub": ("sub", "title", "role"), "edge": ("label", "edge"),
    "target": ("target", "goal", "plan", "budget"),
}

_CAT_VAL = {"cat": ("text", "label", "x"), "val": ("number", "val", "y")}
_GROUP_VAL = {"group": ("text", "group", "x"), "val": ("number", "val", "y")}

# kind: draws, then columns (role -> how its cells are read, then the flags that name its column, the first set
# wins; a role ending in ? may be missing) or json (the spec's shape), rows (the JSON list a spec may hold the
# same rows in), most (the limits --no-budget lifts), and an example that draws as it is.
KINDS = {
    "bubble": {"draws": "A dot at x, y; its area follows size.",
               "columns": {"x": ("number", "x"), "y": ("number", "y"), "size": ("number", "size"), "group?": ("text", "group")},
               "most": {"points": 400, "groups": 8},
               "example": "x,y,size,group\n1,2,3,a\n2,3,8,a\n3,1,2,b\n"},
    "step": {"draws": "A line that holds each y until the next x. x is numbers or dates.",
             "columns": {"x": ("when", "x"), "y": ("number", "y"), "group?": ("text", "group")},
             "most": {"series": 6},
             "example": "date,y\n2026-01-01,4\n2026-02-10,6\n2026-03-01,5\n"},
    "slope": {"draws": "A line per cat from a to b.",
              "columns": {"cat": ("text", "label", "x"), "a": ("number", "a"), "b": ("number", "b")},
              "most": {"lines": 16},
              "example": "team,2024,2025\nAtlas,20,52\nBeacon,40,31\n", "flags": "--label team --a 2024 --b 2025"},
    "bump": {"draws": "Rank over x, rank 1 at the top.",
             "columns": {"x": ("text", "x"), "name": ("text", "label"), "rank": ("number", "y", "val")},
             "most": {"names": 8},
             "example": "x,name,rank\nJan,Atlas,1\nJan,Beacon,2\nFeb,Atlas,2\nFeb,Beacon,1\n"},
    "stack": {"draws": "Stacked bars, one per cat, split by group.",
              "columns": {"cat": ("text", "x", "label"), "group": ("text", "group"), "val": ("number", "val", "y")},
              "most": {"categories": 12, "groups": 8},
              "example": "cat,group,val\nMon,read,2\nMon,write,1\nTue,read,3\nTue,write,2\n"},
    "dumbbell": {"draws": "Two dots per cat, a and b, joined by a line.",
                 "columns": {"cat": ("text", "label", "x"), "a": ("number", "a", "lo"), "b": ("number", "b", "hi")},
                 "most": {"rows": 16},
                 "example": "cat,before,after\nAPI,40,10\nDB,25,20\n"},
    "waterfall": {"draws": "Each val added to the last, in row order. A row named total, net or end is a full bar and must match the sum.",
                  "columns": {"cat": ("text", "x", "label"), "val": ("number", "val", "y")},
                  "most": {"steps": 16},
                  "example": "cat,val\nStart,10\nGain,4\nLoss,-2\nTotal,12\n"},
    "histogram": {"draws": "How many vals fall in each bin.",
                  "columns": {"val": ("number", "val", "y", "x")},
                  "example": "ms\n12\n14\n15\n15\n18\n21\n22\n30\n", "flags": "--val ms"},
    "box": {"draws": "Quartiles per group; whiskers reach the last val within 1.5 IQR, dots are past them.",
            "columns": _GROUP_VAL, "most": {"groups": 8},
            "example": "group,val\nA,1\nA,2\nA,2.2\nA,3\nA,9\nB,4\nB,4.5\nB,5\nB,5.2\n"},
    "violin": {"draws": "Density per group with its quartiles. A group under 5 vals is drawn as dots.",
               "columns": _GROUP_VAL, "most": {"groups": 8, "values": 5000},
               "example": "group,val\nA,1\nA,1.4\nA,2\nA,2.2\nA,3\nB,4\nB,4.2\nB,5\nB,5.5\nB,6\n"},
    "strip": {"draws": "Every row as a dot, packed sideways so equal vals stay apart.",
              "columns": _GROUP_VAL, "most": {"groups": 8, "dots": 400},
              "example": "group,val\nA,1\nA,2\nA,2\nB,4\nB,4.2\n"},
    "pie": {"draws": "Shares of a whole. No negatives.",
            "columns": _CAT_VAL, "most": {"slices": 8},
            "example": "cat,val\nRent,1200\nFood,600\nFun,200\n"},
    "treemap": {"draws": "Leaf area follows val; color is the top branch. No negatives.",
                "columns": {"name": ("text", "label"), "parent?": ("text", "parent"), "val?": ("number", "val", "y")},
                "rows": "nodes", "most": {"nodes": 60},
                "example": "name,parent,val\nCloud,,\nCompute,Cloud,60\nStorage,Cloud,25\nPeople,,90\n"},
    "heatmap": {"draws": "A grid; cell color follows val. A pair without a row is an empty cell.",
                "columns": {"x": ("text", "x"), "y": ("text", "y"), "val": ("number", "val")},
                "most": {"cells": 400},
                "example": "x,y,val\nMon,am,1\nMon,pm,3\nTue,am,2\nTue,pm,4\n"},
    "calendar": {"draws": "A square per day, weeks across; color follows val.",
                 "columns": {"date": ("date", "x"), "val": ("number", "val", "y")},
                 "most": {"weeks": 60},
                 "example": "date,val\n2026-01-05,1\n2026-01-06,3\n2026-01-12,2\n"},
    "radar": {"draws": "One shape per series over 3 or more axes on one shared scale.",
              "columns": {"axis": ("text", "x", "label"), "series": ("text", "group"), "val": ("number", "val", "y")},
              "most": {"axes": 8, "series": 4},
              "example": "axis,series,val\nspeed,one,3\ncost,one,2\nrisk,one,4\nspeed,two,2\ncost,two,4\nrisk,two,1\n"},
    "candle": {"draws": "Open, high, low and close per x.",
               "columns": {"x": ("text", "x"), "open": ("number",), "high": ("number",), "low": ("number",), "close": ("number",)},
               "most": {"candles": 80},
               "example": "x,open,high,low,close\nMon,100,104,99,103\nTue,103,103,97,98\nWed,98,105,98,104\n"},
    "status": {"draws": "A grid of states: ok, warn, down or other.",
               "columns": {"row": ("text", "y", "label"), "col": ("text", "x"), "state": ("text", "group", "val")},
               "most": {"cells": 200},
               "example": "row,col,state\nweb,Mon,ok\nweb,Tue,warn\ndb,Mon,down\ndb,Tue,ok\n"},
    "forest": {"draws": "An estimate and its interval per cat, with a line at 0 when it is in range.",
               "columns": {"cat": ("text", "label", "x"), "est": ("number", "val", "y"), "lo": ("number", "lo"), "hi": ("number", "hi")},
               "most": {"rows": 20},
               "example": "cat,est,lo,hi\nTrial A,1.2,0.4,2.0\nTrial B,-0.3,-1.1,0.4\n"},
    "qq": {"draws": "Sorted vals against normal quantiles; a normal sample follows the line.",
           "columns": {"val": ("number", "val", "y", "x")}, "most": {"points": 2000},
           "example": "val\n1\n1.2\n2\n2.4\n3\n3.1\n4\n"},
    "sankey": {"draws": "Flows from src to dst, left to right; width follows val. No loops.",
               "columns": {"src": ("text", "x", "label"), "dst": ("text", "y"), "val": ("number", "val")},
               "most": {"links": 40},
               "example": "src,dst,val\nAds,Site,3\nSearch,Site,5\nSite,Cart,2\nSite,Left,6\n"},
    "funnel": {"draws": "A centered bar per stage, in row order, with its share of the first.",
               "columns": _CAT_VAL, "most": {"stages": 8},
               "example": "cat,val\nVisit,1000\nTry,400\nPay,100\n"},
    "combo": {"draws": "Bars on the left scale and a line on the right one.",
              "columns": {"x": ("text", "x"), "bar": ("number", "a", "val"), "line": ("number", "b", "y")},
              "most": {"points": 24},
              "example": "month,orders,rate\nJan,200,2.1\nFeb,260,2.6\nMar,240,2.4\n", "flags": "--x month --a orders --b rate"},
    "quadrant": {"draws": "Named dots at x, y, with lines at the two medians.",
                 "columns": {"x": ("number", "x"), "y": ("number", "y"), "label?": ("text", "label")},
                 "most": {"points": 40},
                 "example": "x,y,label\n1,2,Search\n4,3,Alerts\n2,5,Export\n5,1,Themes\n"},
    "tree": {"draws": "A box per node under its parent: org charts, breakdowns, decision trees. label is written on the line to the parent.",
             "columns": {"id": ("text",), "name": ("text", "label"), "parent?": ("text", "parent"), "sub?": ("text",), "edge?": ("text",)},
             "rows": "nodes", "most": {"nodes": 24},
             "example": {"nodes": [{"id": "a", "name": "Mia", "sub": "CEO"}, {"id": "b", "name": "Tom", "parent": "a", "sub": "Sales"},
                                   {"id": "c", "name": "Ada", "parent": "a", "sub": "Product"}]}},
    "gantt": {"draws": "A bar per task from start to end, dates or numbers. Start equal to end is a milestone.",
              "columns": {"name": ("text", "label"), "start": ("when", "a"), "end": ("when", "b")},
              "rows": "tasks", "most": {"tasks": 16},
              "example": {"tasks": [{"name": "Design", "start": "2026-01-01", "end": "2026-01-10"},
                                    {"name": "Build", "start": "2026-01-08", "end": "2026-02-01"}]}},
    "timeline": {"draws": "Events along a line, placed by date or number.",
                 "columns": {"name": ("text", "label"), "at": ("when", "x")}, "rows": "events", "most": {"events": 16},
                 "example": {"events": [{"name": "Alpha", "at": "2026-01"}, {"name": "Beta", "at": "2026-03"}, {"name": "Live", "at": "2026-09"}]}},
    "journey": {"draws": "A score from 0 to 5 per stage, with a note under it.",
                "columns": {"name": ("text", "label"), "score": ("number", "val", "y"), "note?": ("text",)},
                "rows": "stages", "most": {"stages": 8},
                "example": {"stages": [{"name": "Find", "score": 3, "note": "from an ad"}, {"name": "Try", "score": 4},
                                       {"name": "Pay", "score": 2, "note": "no invoice"}]}},
    "swim": {"draws": "Steps in lanes, left to right in the order the edges give.",
             "json": "lanes[{id,name}], nodes[{id,name,lane,sub?,focal?}], edges[{from,to,label?}]",
             "most": {"nodes": 16},
             "example": {"lanes": [{"id": "d", "name": "Author"}, {"id": "r", "name": "Reviewer"}],
                         "nodes": [{"id": "a", "name": "Write", "lane": "d"}, {"id": "b", "name": "Check", "lane": "r"},
                                   {"id": "c", "name": "Merge", "lane": "d"}],
                         "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c", "label": "ok"}]}},
    "fishbone": {"draws": "A problem and its causes, one rib per group of causes.",
                 "json": "problem, ribs[{name,causes[]}]", "most": {"ribs": 6, "causes on a rib": 6},
                 "example": {"problem": "Slow page", "ribs": [{"name": "Code", "causes": ["N+1 query", "Lock"]}, {"name": "Data", "causes": ["No index"]}]}},
    "flywheel": {"draws": "Steps in a circle, clockwise, each feeding the next.",
                 "json": "nodes[{name}], hub?", "most": {"steps": 8},
                 "example": {"hub": "Trust", "nodes": [{"name": "Ship"}, {"name": "Learn"}, {"name": "Fix"}]}},
    "kanban": {"draws": "Columns of cards; a blocked card is marked.",
               "json": "columns[{name,cards[{name,blocked?}]}]", "most": {"columns": 6},
               "example": {"columns": [{"name": "Todo", "cards": [{"name": "Spec"}]}, {"name": "Doing", "cards": [{"name": "Draw", "blocked": True}]}]}},
    "choropleth": {"draws": "Areas colored by properties.value, or the property --val names. Areas without one are gray.",
                   "json": "GeoJSON features[] of Polygon or MultiPolygon", "most": {"areas": 80},
                   "example": {"type": "FeatureCollection", "features": [
                       {"type": "Feature", "properties": {"name": "West", "value": 2},
                        "geometry": {"type": "Polygon", "coordinates": [[[-4, 51], [-2, 51], [-2, 53], [-4, 53], [-4, 51]]]}},
                       {"type": "Feature", "properties": {"name": "East", "value": 8},
                        "geometry": {"type": "Polygon", "coordinates": [[[-2, 51], [0, 51], [0, 53], [-2, 53], [-2, 51]]]}}]}},
    "od": {"draws": "An arc on the map from lon, lat to lon2, lat2; width follows val.",
           "columns": {"lon": ("number", "x"), "lat": ("number", "y"), "lon2": ("number", "a"), "lat2": ("number", "b"), "val?": ("number", "val")},
           "most": {"arcs": 40},
           "example": "lon,lat,lon2,lat2,val\n-1.5,52.4,4.4,51.9,4\n-2.2,53.4,4.5,51.9,2\n"},
    "math": {"draws": "Curves from equations: y=f(x), x=f(y), (x(t), y(t)) for t in [0, 1], f(x,y)=0, y<f(x).",
             "json": "equations[], xmin?, xmax?, ymin?, ymax?, equal?, points[{x,y,name}]?; or a text file with one equation or xmin=0 per line",
             "language": "+ - * / ^, 2x, |x|, \\frac{a}{b}, pi e tau; sin cos tan asin acos atan sinh cosh tanh sqrt cbrt abs floor ceil round "
                         "sign ln log exp min max. log is base 10, ln is natural, sin 2x is sin(2x). x is -10 to 10 unless set.",
             "most": {"equations": 8},
             "example": {"xmin": -6.3, "xmax": 6.3, "equations": ["y = sin(x)", "y = x/4"]}},
    "columns3d": {"draws": "Isometric columns on a floor, x by y; height and the number on top are val. No column hides another's top.",
                  "columns": {"x": ("text", "x", "cat"), "y": ("text", "y", "group"), "val": ("number", "val")},
                  "most": {"columns": 48},
                  "example": "x,y,val\nQ1,North,12\nQ2,North,18\nQ1,South,9\nQ2,South,14\n"},
    "venn": {"draws": "2 or 3 circles. An item listed in several sets is written where they overlap.",
             "json": "sets[{name, items[]}]", "most": {"sets": 3},
             "example": {"sets": [{"name": "Fast", "items": ["Go", "Rust"]}, {"name": "Easy", "items": ["Go", "Python"]}]}},
    "mindmap": {"draws": "One center with its branches to both sides, a color each.",
                "columns": {"id": ("text",), "name": ("text", "label"), "parent?": ("text", "parent")},
                "rows": "nodes", "most": {"nodes": 60},
                "example": {"nodes": [{"id": "a", "name": "Launch"}, {"id": "b", "name": "Product", "parent": "a"},
                                      {"id": "c", "name": "Beta", "parent": "b"}, {"id": "d", "name": "Press", "parent": "a"}]}},
    "mekko": {"draws": "Marimekko: a bar per cat as wide as its share of all, split into its groups' shares.",
              "columns": {"cat": ("text", "x", "label"), "group": ("text", "group"), "val": ("number", "val", "y")},
              "most": {"categories": 10, "groups": 8},
              "example": "cat,group,val\nEU,Pro,30\nEU,Free,20\nUS,Pro,60\nUS,Free,40\n"},
    "bullet": {"draws": "A bar per cat with a mark at its target, all on one scale.",
               "columns": {"cat": ("text", "label", "x"), "val": ("number", "val", "y"), "target": ("number", "b", "hi")},
               "most": {"rows": 16},
               "example": "cat,val,target\nSales,82,90\nTrials,64,50\n"},
    "pareto": {"draws": "Bars from largest to smallest, a line for their running share, and a rule at 80%.",
               "columns": _CAT_VAL, "most": {"categories": 16},
               "example": "cat,val\nTimeouts,48\nBad input,21\nAuth,9\nOther,4\n"},
    "hexbin": {"draws": "Thousands of points as hexagons; color follows how many fall in each.",
               "columns": {"x": ("number", "x"), "y": ("number", "y")},
               "example": "x,y\n1,2\n1.1,2.1\n1.2,2\n3,4\n5,3\n"},
}

# Kinds that were removed: what draws the same thing now, or None when nothing does.
REMOVED = {
    "donut": "pie", "waffle": "pie", "icicle": "treemap", "sunburst": "treemap", "beeswarm": "strip", "ridgeline": "violin",
    "polar": "bar", "volcano": "scatter", "stream": "stack", "dtree": "tree", "org": "tree", "layers": "iso",
    "er": "schema", "dag": "flow", "state": "flow", "bpmn": "flow", "flowsheet": "flow", "decision": "flow",
    "process": "seq", "context": "arch", "container": "arch", "component": "arch", "deploy": "arch", "nested": "arch",
    "integration": "arch", "current": "arch", "point": "geo", "cluster": "geo", "print": "geo, then export --to pdf",
    "contour": None, "kg": None, "uml": None, "force": None, "radial": None, "wardley": None,
    "story": None, "heatgeo": None, "terrain": None,
}


def removed(kind):
    """The error for a kind that isn't drawn, as (msg, fix)."""
    if kind not in REMOVED:
        return f"unknown chart type {kind!r}", "use one of: " + ", ".join(sorted(KINDS))
    new = REMOVED[kind]
    if new is None:
        return f"chart {kind} was removed and nothing replaces it", "diagonaldiagrams describe lists what can be drawn"
    name = new.split(",")[0]
    return (f"chart {kind} was removed; use {'chart ' if name in KINDS else ''}{new}",
            f"diagonaldiagrams describe {name} shows its input")


def reads(kind):
    """What a kind reads, in one line: its columns with the flags that name them, or its JSON."""
    k = KINDS[kind]
    if "json" in k:
        return "JSON " + k["json"]
    cols = [role + (f" ({', '.join('--' + f for f in how[1:])})" if how[1:] else "") for role, how in k["columns"].items()]
    return "CSV " + ", ".join(cols) + (f"; or JSON {k['rows']}[]" if "rows" in k else "")


_CHART_BLURB = {name: k["draws"] for name, k in KINDS.items()}


def _chart_meta():
    """describe's entry for each kind."""
    out = {}
    for name, k in KINDS.items():
        csv = isinstance(k["example"], str)
        flags = " " + k["flags"] if "flags" in k else ""
        out[name] = {"draws": k["draws"], "reads": reads(name)}
        if "language" in k:
            out[name]["language"] = k["language"]
        if "most" in k:
            out[name]["at most"] = ", ".join(f"{n} {what}" for what, n in k["most"].items()) + " (--no-budget lifts it)"
        out[name]["run"] = f"diagonaldiagrams chart {name} DATA.{'csv' if csv else 'json'}{flags} -o OUT.svg"
        out[name]["example"] = k["example"]
    return out

"""Mermaid input (flowchart, stateDiagram, sequenceDiagram, erDiagram) and load_spec.

Agents already write Mermaid. This reads it into the specs the JSON route uses, so layout, audit and
repair apply unchanged. The rule for what a figure can't show: a line that carries meaning is drawn
another way (a loop is a [guard] on its messages, a note is in brackets after one) or refused with a fix; only looks are passed
over, with a warning.
"""
import json
import re
from .errors import SpecError
from ._draw import _FA_ICONS
from ._issues import _FITS

_MM_KINDS = {"flowchart": "flow", "flowchart-elk": "flow", "graph": "flow", "sequencediagram": "seq", "erdiagram": "schema",
             "statediagram": "flow", "statediagram-v2": "flow"}
_MM_OTHER = ("pie", "classdiagram", "classdiagram-v2", "gantt", "journey", "gitgraph",
             "mindmap", "timeline", "quadrantchart", "xychart", "xychart-beta", "sankey", "sankey-beta", "block", "block-beta",
             "architecture-beta", "requirementdiagram", "c4context", "c4container", "c4component", "kanban", "packet-beta",
             "radar-beta", "treemap-beta", "zenuml")
_FOCAL = ("focal", "accent", "highlight", "primary")  # class names that mean "this one matters"


class _Notes:
    """The errors and warnings a parse collects. A warning is given once, however many lines earn it."""

    def __init__(self):
        self.errors, self.warnings, self.looks = [], [], 0

    def error(self, ln, msg, fix):
        self.errors.append({"msg": f"line {ln}: {msg}", "fix": fix})

    def warn(self, msg, fix):
        if not any(w["msg"] == msg for w in self.warnings):
            self.warnings.append({"msg": msg, "fix": fix})

    def done(self, spec):
        if self.looks:
            self.warn(f"{self.looks} styling line{'s are' if self.looks > 1 else ' is'} not drawn",
                      "style the figure with --style FILE (describe style)")
        return dict(spec, budget=False), self.errors, self.warnings  # budget: the author chose its size


# ---------- the text as statements ----------

def _split(raw):
    """(front matter as {key in lower case: value}, the lines as [(number in the file, text)]), without
    the ``` fence, %% comments, %%{init}%% and accDescr {} blocks."""
    lines = str(raw).lstrip("\ufeff").replace("\r\n", "\n").split("\n")
    first = next((k for k, s in enumerate(lines) if s.strip()), 0)
    if lines[first].strip().startswith("```"):
        end = next((k for k in range(first + 1, len(lines)) if lines[k].strip().startswith("```")), len(lines))
        lines = [""] * (first + 1) + lines[first + 1:end]
        first = next((k for k, s in enumerate(lines) if s.strip()), 0)
    front = {}
    if lines[first].strip() == "---":
        for j in range(first + 1, len(lines)):
            if lines[j].strip() == "---":
                for fm in lines[first + 1:j]:
                    if fm[:1] not in (" ", "\t") and ":" in fm:
                        k, v = fm.split(":", 1)
                        front[k.strip().lower()] = re.sub(r"\s#.*$", "", v).strip().strip("\"'")
                lines[:j + 1] = [""] * (j + 1)
                break
    body = "\n".join(lines)
    if "%%{" in body or "accDescr" in body:
        body = re.sub(r"%%\{.*?\}%%|accDescr\s*\{[^}]*\}", lambda m: "\n" * m.group(0).count("\n"), body, flags=re.S)
    lines = ((k, _uncommented(s.strip())) for k, s in enumerate(body.split("\n"), 1))
    return front, [(k, s) for k, s in lines if s]


def _joined(lines):
    """A flowchart's lines, with a quoted label or an @{ ... } that runs over line breaks on one line."""
    out = []
    held = False
    for k, s in lines:
        if held:
            k, s = out[-1][0], out.pop()[1] + " " + s
        out.append((k, s))
        held = s.count('"') % 2 or re.search(r"@\{[^}]*$", s)
    return out


def _uncommented(s):
    """A line without the %% comment that ends it."""
    if "%%" not in s:
        return s
    for m in re.finditer(r"(?:^|\s)%%", s):
        if s.count('"', 0, m.start()) % 2 == 0:
            return s[:m.start()].rstrip()
    return s


def _statements(line, quotes=True):
    """A line cut at the ; that end statements: not those in quotes, in brackets, or closing an entity
    such as #35; or &amp;."""
    if ";" not in line:
        return [line]
    out, start, quoted, depth = [], 0, False, 0
    for k, ch in enumerate(line):
        if ch == '"' and quotes:
            quoted = not quoted
        elif not quoted and ch in "[({":
            depth += 1
        elif not quoted and ch in "])}":
            depth = max(0, depth - 1)
        elif ch == ";" and not quoted and not depth and not re.search(r"[#&]\w+$", line[start:k]):
            out.append(line[start:k].strip())
            start = k + 1
    return [s for s in (*out, line[start:].strip()) if s]


def _mermaid_kind(text):
    """'flow', 'seq', or 'schema' for Mermaid text we read; the Mermaid keyword for one we do not;
    None when the text is not Mermaid at all."""
    lines = _split(text)[1]
    if not lines:
        return None
    head = re.split(r"[\s;:]", lines[0][1], maxsplit=1)[0].lower()
    return _MM_KINDS.get(head) or (head if head in _MM_OTHER else None)


def _mm_text(s):
    """A Mermaid label as plain text: quotes, tags, markdown marks and entity codes read or removed."""
    s = str(s or "").strip()
    if len(s) >= 2 and s[0] == s[-1] == '"':
        s = s[1:-1].strip()
    if len(s) >= 2 and s[0] == s[-1] == "`":  # a markdown string
        s = re.sub(r"(?<![\w*_])([*_])(?=\S)(.+?)(?<=\S)\1(?![\w*_])", r"\2", re.sub(r"\*\*(.+?)\*\*", r"\1", s[1:-1], flags=re.S))
    s = re.sub(r"<br\s*/?>|\\n", " ", s, flags=re.I)
    s = re.sub(r"</?(?:b|i|u|s|em|strong|code|small|big|sub|sup|span|div|p|font|center)(?:\s[^>]*)?>", "", s, flags=re.I)
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s).replace("`", "")
    if re.search(r"[#&]\w+;", s):
        import html
        s = html.unescape(re.sub(r"#(\d+);", r"&#\1;", re.sub(r"#([A-Za-z]\w*);", r"&\1;", s)))
    return " ".join(s.split())


# ---------- flowchart ----------

# (open, close, shape, tag); longer openers first so "([" is not read as "("
_MM_SHAPES = [("(((", ")))", "oval", ""), ("([", "])", "oval", ""), ("((", "))", "oval", ""),
              ("[(", ")]", "rect", "DB"), ("[[", "]]", "rect", ""), ("{{", "}}", "rect", ""),
              ("[/", "/]", "rect", ""), ("[/", "\\]", "rect", ""), ("[\\", "\\]", "rect", ""),
              ("[\\", "/]", "rect", ""), ("[", "]", "rect", ""), ("(", ")", "rect", ""),
              ("{", "}", "diamond", ""), (">", "]", "rect", "")]
_MM_NAMED = {**dict.fromkeys(("diam", "decision", "diamond", "question"), ("diamond", "")),  # A@{shape: NAME}
             **dict.fromkeys(("stadium", "terminal", "pill", "circle", "circ", "start", "stop", "sm-circ", "small-circle",
                              "dbl-circ", "double-circle", "fr-circ", "framed-circle"), ("oval", "")),
             **dict.fromkeys(("cyl", "cylinder", "database", "db", "disk", "lin-cyl", "lined-cylinder", "das", "h-cyl",
                              "horizontal-cylinder"), ("rect", "DB"))}
_ID = re.compile(r"\w(?:[\w./]|-(?=\w))*")
_LINK = re.compile(r"([xo]|<)?(--+[-xo>]|-\.+-[xo>]?|==+[=xo>]|~~~+)")
_LINK_OPEN = re.compile(r"([xo]|<)?(--|-\.|==)\s*")
_LINK_CLOSE = {"--": re.compile(r"\s*(--+[-xo>])"), "-.": re.compile(r"\s*(\.+-[xo>]?)"), "==": re.compile(r"\s*(==+[=xo>])")}
_LINK_FIX = "join nodes with -->, ---, -.-> or ==>; a label goes in -->|label|"


def _link_at(s, i, ln, notes):
    """The link at s[i:] as (left end, body with its right end, label, where it ends), or None."""
    m = _LINK.match(s, i)
    if m:
        if m.group(2)[-1] in "xo" and re.match(r"[a-z]\w*\s*(?:--|==|\.-)", s[m.end():]):
            word = re.match(r"\w+", s[m.end() - 1:]).group(0)
            notes.error(ln, f"'--{word}' reads as a {'cross' if word[0] == 'x' else 'circle'} arrow to '{word[1:]}'",
                        f"write -->|{word}| for the label '{word}'")
            return None
        end, label = m.end(), ""
        bar = re.match(r'\s*\|\s*(?:"([^"]*)"|([^|]*))\s*\|', s[end:])
        if bar:
            end, label = end + bar.end(), bar.group(1) if bar.group(1) is not None else bar.group(2)
        return m.group(1), m.group(2), _mm_text(label), end
    m = _LINK_OPEN.match(s, i)
    if not m:
        return None
    j = m.end()
    quoted = re.match(r'"[^"]*"', s[j:])
    close = _LINK_CLOSE[m.group(2)].search(s, j + quoted.end() if quoted else j)
    if close and close.start() > j:
        return m.group(1), m.group(2) + close.group(1), _mm_text(s[j:close.start()]), close.end()
    if m.group(1) == "<" and m.group(2) == "--":  # A <-- B
        return "<", "---", "", j
    return None


def _shape_end(s, j, op, cl):
    """Where the shape opened before j closes, or -1. Quoted text may hold any bracket."""
    if s[j:].lstrip()[:1] == '"':
        q = s.find('"', s.index('"', j) + 1)
        return s.find(cl, q + 1) if q >= 0 else -1
    if len(cl) > 1 or op == ">":
        return s.find(cl, j)
    depth = 1
    for k in range(j, len(s)):
        depth += (s[k] == op) - (s[k] == cl)
        if not depth:
            return k
    return -1


def _mm_flow(lines, title, direction):
    nodes, edges, groups, stack = {}, [], {}, []
    notes, edge_ids = _Notes(), set()

    def node_at(s, i, ln):
        m = _ID.match(s, i)
        if not m:
            return None, i
        nid, i = m.group(0), m.end()
        name, shape, tag = None, None, ""
        if s.startswith("@{", i):
            k = s.find("}", i)
            k = len(s) if k < 0 else k
            at = {a.lower(): b.strip() for a, b in re.findall(r'(\w+)\s*:\s*("[^"]*"|[^,"}]+)', s[i + 2:k])}
            i = k + 1
            shape, tag = _MM_NAMED.get(at.get("shape", "").strip('"').lower(), ("rect", ""))
            name = _mm_text(at["label"]) if "label" in at else None
        else:
            opened = [x for x in _MM_SHAPES if s.startswith(x[0], i)]
            opened = [x for x in opened if len(x[0]) == len(opened[0][0])]
            ends = [(k, x) for x in opened for k in [_shape_end(s, i + len(x[0]), x[0], x[1])] if k >= 0]
            if opened and not ends:
                op, cl = opened[0][:2]
                notes.error(ln, f"'{op}' opened after '{nid}' is never closed", f"close it with '{cl}'")
                return None, len(s)
            if ends:
                k, (op, cl, shape, tag) = min(ends)
                name, i = _mm_text(s[i + len(op):k]), k + len(cl)
        n = nodes.setdefault(nid, {"id": nid, "name": nid})
        cm = re.compile(r":::(\w(?:\w|-(?=\w))*)").match(s, i)
        if cm:
            i = cm.end()
            if cm.group(1).lower() in _FOCAL:
                n["focal"] = True
        if name is not None:
            if re.search(r"[\])}]\s*(?:-->|---|-\.|==>)", name):  # the quote ran on into the lines below
                notes.error(ln, f"the quote in '{nid}' is never closed", 'end the label with " before its bracket')
                return None, len(s)
            fa = re.search(r"fa[srbl]?:fa-([\w-]+)", name)
            if fa:
                name = _mm_text(name.replace(fa.group(0), ""))
                if _FA_ICONS.get(fa.group(1)):
                    n["icon"] = _FA_ICONS[fa.group(1)]
                else:
                    notes.warn(f"no built-in icon for fa-{fa.group(1)}; drawn without one", "use one of: " + ", ".join(sorted(_FA_ICONS)))
            n["name"] = name or nid
        if shape and shape != "rect":
            n["shape"] = shape
        if tag:
            n["tag"] = tag
        if stack:
            n.setdefault("group", stack[-1])
        return nid, i

    def nodes_at(s, i, ln):
        ids = []
        while True:
            nid, i = node_at(s, i + len(s[i:]) - len(s[i:].lstrip()), ln)
            if nid is None:
                return ids, i
            ids.append(nid)
            m = re.compile(r"\s*&\s*").match(s, i)
            if not m:
                return ids, i
            i = m.end()

    def add(prev, nxt, left, body, label, eid):
        head = body[-1] if body[-1] in "xo>" and body[0] != "~" else ""
        if left and not head:
            prev, nxt = nxt, prev
        if left in ("x", "o") or head in ("x", "o"):
            notes.warn("cross and circle ends (--x, --o) are drawn as plain arrowheads", "put what the end means in the arrow's label")
        for a in prev:
            for b in nxt:
                e = {"from": a, "to": b}
                if label:
                    e["label"] = label
                if "." in body:
                    e["async"] = True
                if "=" in body:
                    e["focal"] = True
                if "~" in body:
                    e["hidden"] = True
                elif left and head:
                    e["arrow"] = "both"
                elif not left and not head:
                    e["arrow"] = "none"
                edges.append(e)

    for ln, line in lines:
        word = re.match(r"[A-Za-z]+", line)
        word = word.group(0) if word and re.match(r"\s+[^\s\-=~&.<@|:]|\s*$", line[word.end():]) else ""  # not `style --> B`
        if word == "subgraph":
            rest = line[8:].strip()
            m = re.match(r'([^\s\["]+)\s*\[\s*(.*?)\s*\]$', rest)
            name = _mm_text(m.group(2) if m else rest)
            gid = m.group(1) if m else rest.strip('"')
            gid = (gid if re.fullmatch(r"[\w./-]+", gid) else re.sub(r"\W+", "_", gid).strip("_")) or f"group{len(groups) + 1}"
            g = groups.setdefault(gid, {"id": gid, "name": name or gid})
            if stack:
                g.setdefault("parent", stack[-1])
            stack.append(gid)
        elif word == "end" and line == "end":
            if not stack:
                notes.error(ln, "'end' closes no subgraph", "remove it")
            stack[-1:] = []
        elif word == "direction":
            if stack:
                notes.warn("a subgraph's own direction is not drawn; the figure's applies to all of it", "set it once: flowchart LR")
            else:
                direction = line.split()[-1].upper()
        elif word == "class" and line.split()[-1].lower() in _FOCAL:
            for nid in re.split(r"[\s,]+", line)[1:-1]:
                nodes.setdefault(nid, {"id": nid, "name": nid})["focal"] = True
        elif word in ("classDef", "class", "style", "linkStyle", "click"):
            notes.looks += 1
        elif re.match(r"acc(Title|Descr)\s*:", line):
            pass
        elif re.match(r"[\w-]+@\{", line) and line[:line.index("@")] in edge_ids:
            notes.looks += 1  # e1@{ animate: true }
        else:
            before = len(notes.errors)
            prev, i = nodes_at(line, 0, ln)
            if not prev and len(notes.errors) == before:
                notes.error(ln, f"cannot read '{line[:40]}'", "write lines such as A[Label] --> B{Question?}")
            while prev and line[i:].strip():
                i += len(line[i:]) - len(line[i:].lstrip())
                eid = re.compile(r"([\w-]+)@(?=[xo<]?(?:--|-\.|==|~~~))").match(line, i)
                if eid:
                    edge_ids.add(eid.group(1))
                    i = eid.end()
                link = _link_at(line, i, ln, notes)
                if not link:
                    if len(notes.errors) == before:
                        notes.error(ln, f"cannot read '{line[i:i + 30]}' after '{prev[-1]}'", _LINK_FIX)
                    break
                nxt, i = nodes_at(line, link[3], ln)
                if not nxt:
                    if len(notes.errors) == before:
                        notes.error(ln, f"the arrow from '{prev[-1]}' has no target", "add the node after the arrow")
                    break
                add(prev, nxt, *link[:3], eid)
                prev = nxt
    if stack:
        notes.errors.append({"msg": f"subgraph '{groups[stack[-1]]['name']}' is never closed", "fix": "add a line with end"})
    _group_arrows(nodes, edges, groups, notes)
    if sum(1 for n in nodes.values() if n.get("focal")) > 2:  # a class on many nodes is a color, not a focus
        for n in nodes.values():
            n.pop("focal", None)
        notes.looks += 1
    spec = {"title": title, "nodes": list(nodes.values()), "edges": edges, "groups": list(groups.values())}
    if direction in ("LR", "RL"):
        spec["direction"] = "LR"
    if direction in ("RL", "BT"):
        notes.warn(f"direction {direction} is drawn {'left to right' if direction == 'RL' else 'top-down'}", f"write {'LR' if direction == 'RL' else 'TD'}")
    return notes.done(spec)


def _group_arrows(nodes, edges, groups, notes):
    """An arrow to a subgraph's id goes to the box its flow enters by, one from it leaves by the box it
    ends in; an empty subgraph is drawn as a box."""
    def inside(gid):
        kids = {g["id"] for g in groups.values() if g.get("parent") == gid}
        return [n for n in nodes if n not in groups and nodes[n].get("group") == gid] + [n for k in kids for n in inside(k)]
    members = {gid: inside(gid) for gid in groups}
    for gid in [g for g in groups if not members[g]]:
        g = groups.pop(gid)
        nodes.setdefault(gid, {"id": gid, "name": g["name"]})["name"] = g["name"]
        if g.get("parent"):
            nodes[gid]["group"] = g["parent"]
    inner = [(e["from"], e["to"]) for e in edges]
    for e in list(edges):
        for end, other in (("to", 1), ("from", 0)):
            gid = e[end]
            if gid not in groups:
                continue
            mine = members[gid]
            hit = {pair[other] for pair in inner if pair[0] in mine and pair[1] in mine}
            e[end] = next((n for n in (mine if end == "to" else mine[::-1]) if n not in hit), mine[0 if end == "to" else -1])
            notes.warn(f"an arrow {end} the subgraph '{groups[gid]['name']}' is drawn {end} its box '{nodes[e[end]]['name']}'",
                       "name the box it should join")
        if e["from"] == e["to"] and (e["from"], e["to"]) not in inner:
            edges.remove(e)
    for gid in groups:
        nodes.pop(gid, None)


# ---------- sequenceDiagram ----------

_ARROWS = ("<<-->>", "<<->>", "-->>", "->>", "--)", "-)", "--x", "-x", "-->", "->")  # -x last: "web-xapp->>db"
_BLOCKS = {"loop": "loop", "alt": "", "opt": "opt", "par": "par", "par_over": "par", "critical": "critical", "break": "break",
           "else": "else", "and": "and", "option": "option"}


def _message(line):
    """(from, arrow, to, text) of a message line, or None."""
    head, _, text = line.partition(":")
    for arrow in _ARROWS:
        a, found, b = head.partition(arrow)
        a, b = a.strip(), b.strip().lstrip("+-").strip()
        if found and a and b:
            return a, arrow, b, _mm_text(text)
    return None


def _mm_seq(lines, title):
    actors, messages, notes = {}, [], _Notes()
    blocks, box, number, waiting = [], None, None, []  # waiting: notes above the first message

    def actor(name, label=None, tag=None):
        name = _mm_text(name)
        a = actors.setdefault(name, {"id": name, "name": name})
        if label:
            a["name"] = _mm_text(label)
        if tag or (box and not a.get("tag")):
            a["tag"] = tag or box
        return name

    for ln, line in lines:
        m = re.match(r"(?:create\s+)?(participant|actor)\s+(.+?)(?:@\{(.*)\})?(?:\s+as\s+(.+))?$", line, re.I)
        if m:
            alias = re.search(r'"?alias"?\s*:\s*"([^"]*)"', m.group(3) or "")
            name, label = m.group(2), m.group(4) or (alias and alias.group(1))
            if label and name[0] == '"' and re.fullmatch(r"\w+", label):  # "Web App" as W, the PlantUML way round
                name, label = label, name
            actor(name, label, "USER" if m.group(1).lower() == "actor" else None)
            continue
        m = re.match(r"note\s+(?:left\s+of|right\s+of|over)\s+([^:]+):\s*(.*)$", line, re.I)
        if m:
            for name in m.group(1).split(","):
                actor(name)
            note = _mm_text(m.group(2))
            if messages:
                last = messages[-1]
                last["label"] = f"{last['label']} ({note})" if last["label"] else f"({note})"
            else:
                waiting.append(note)
            continue
        said = _message(line)
        word, _, rest = line.partition(" ")
        word, rest = word.lower().rstrip(":"), _mm_text(rest)
        if word in _BLOCKS and not (said and word != line.split()[0].rstrip(":")):  # "Loop worker->>DB: x" is a message
            if word in ("else", "and", "option"):
                if not blocks:
                    notes.error(ln, f"'{word}' is outside a block", "open it first: alt, par or critical")
                    continue
                blocks.pop()
            kind = _BLOCKS[word]
            blocks.append(": ".join(x for x in (kind, rest) if x) or "alt")
        elif word == "rect" and not said:
            blocks.append(None)
            notes.looks += 1
        elif word == "box" and not said:
            color = re.match(r"(?:rgba?|hsla?)\([^)]*\)\s*|transparent\b\s*", rest, re.I)
            rest = rest[color.end():] if color else rest
            if not color and rest:
                from .style.parse import NAMED
                first, _, more = rest.partition(" ")
                rest = more if first.lower() in NAMED else rest
            box = rest or " "
        elif line.lower() == "end":
            if box is not None:
                box = None
            elif blocks:
                blocks.pop()
            else:
                notes.error(ln, "'end' closes nothing", "remove it")
        elif word == "autonumber" and not said:
            first = re.match(r"\d+", rest)
            number = int(first.group(0)) if first else (None if rest == "off" else 1)
        elif word in ("title", "acctitle", "accdescr") and not said:
            title = rest or title if word == "title" else title
        elif word in ("activate", "deactivate", "destroy", "link", "links", "properties", "details") and not said:
            notes.looks += 1
        elif said:
            a, arrow, b, text = said
            guard = "".join(f"[{g}] " for g in blocks if g)
            count = f"{number}. " if number is not None else ""
            number = number + 1 if number is not None else None
            text = " ".join(x for x in (text, *(f"({w})" for w in waiting)) if x)
            waiting = []
            item = {"from": actor(a), "to": actor(b), "label": (count + guard + text).strip()}
            if "--" in arrow:
                item["reply"] = True
            if ")" in arrow:
                item["async"] = True
            if arrow in ("-x", "--x"):
                item["label"] = f"{item['label']} (lost)".strip()
            messages.append(item)
            if arrow[0] == "<":  # both ways: there and back
                messages.append({"from": item["to"], "to": item["from"], "label": "", "reply": True})
        else:
            notes.error(ln, f"cannot read '{line[:40]}'", "write lines such as A->>B: message")
    if blocks or box is not None:
        notes.errors.append({"msg": "a block is never closed", "fix": "add a line with end"})
    if waiting and not notes.errors:
        notes.errors.append({"msg": "a note has no message to stand on", "fix": "add a message, such as A->>B: hello"})
    for a in actors.values():
        if a.get("tag") == " ":
            del a["tag"]
    return notes.done({"title": title, "actors": list(actors.values()), "messages": messages})


# ---------- erDiagram ----------

_CARD = {"|o": "0..1", "o|": "0..1", "||": "1", "}o": "N", "o{": "N", "}|": "1..N", "|{": "1..N"}
_CARD_WORDS = {"zero or more": "N", "zero or many": "N", "many(0)": "N", "many(1)": "1..N", "many": "N", "0+": "N",
               "one or more": "1..N", "one or many": "1..N", "1+": "1..N", "zero or one": "0..1", "one or zero": "0..1",
               "only one": "1", "one": "1", "1": "1"}  # longer before shorter: the pattern tries them in this order
_WORDS = "|".join(re.escape(w) for w in _CARD_WORDS)
_ENTITY = r'(?:"([^"]+)"|([\w.-]*\w))'
_RELATION = re.compile(rf'{_ENTITY}\s*(?:(\|o|\|\||\}}o|\}}\|)(--|\.\.|\.-|-\.)(o\||\|\||o\{{|\|\{{)\s*'
                       rf'|\s({_WORDS})\s+(to|optionally\s+to)\s+({_WORDS})\s+){_ENTITY}\s*(?::\s*(.*))?$', re.I)
_ER_FIX = "write lines such as A ||--o{ B : places, or A { type name PK }"


def _mm_er(lines, title):
    tables, relations, notes = {}, [], _Notes()
    comments = 0

    def table(name, label=None):
        t = tables.setdefault(name, {"id": name, "name": name, "columns": []})
        if label:
            t["name"] = _mm_text(label)
        return t

    def columns(t, text, ln):
        nonlocal comments
        words = re.findall(r'"[^"]*"|,|(?:\([^)]*\)|[^\s,"(])+', text)
        while words:
            if len(words) < 2 or words[1] == "," or words[1][0] == '"':
                notes.error(ln, f"the column '{' '.join(words)[:40]}' needs a type and a name", "write them in that order: string email")
                return
            col = {"name": words[1], "type": words[0]}
            words = words[2:]
            while words and (words[0] == "," or words[0].upper() in ("PK", "FK", "UK")):
                key = words.pop(0).upper()
                if key in ("PK", "FK"):
                    col[key.lower()] = True
                elif key == "UK":
                    col["type"] += " UK"
            if words and words[0][0] == '"':
                words.pop(0)
                comments += 1
            t["columns"].append(col)

    cur = None
    for ln, line in lines:
        if cur is not None:
            body, end, line = line.partition("}") if '"' not in line else (line, "", "") if line[-1] != "}" else (line[:-1], "}", "")
            columns(cur, body, ln)
            if not end:
                continue
            cur, line = None, line.strip()
            if not line:
                continue
        m = _RELATION.match(line)
        if m:
            a, b = m.group(1) or m.group(2), m.group(9) or m.group(10)
            table(a)
            table(b)
            left, right = (_CARD.get(x) or _CARD_WORDS[y.lower()] for x, y in ((m.group(3), m.group(6)), (m.group(5), m.group(8))))
            card = "M:N" if left == right == "N" else f"{left}:{right}"
            r = {"from": a, "to": b, "label": f"{card} {_mm_text(m.group(11))}".strip()}
            if "." in (m.group(4) or "") or "optionally" in (m.group(7) or "").lower():
                r["async"] = True  # dashed: a non-identifying relation
            relations.append(r)
            continue
        if re.match(r"(direction|classDef|class|style)\s", line):
            notes.looks += line.split()[0] != "direction"
            continue
        if re.match(r"(title|accTitle|accDescr)\s*[:\s]", line):
            title = line[5:].strip(" :") if line.startswith("title") else title
            continue
        m = re.match(rf'{_ENTITY}\s*(?:\[\s*("[^"]*"|[^\]]*)\s*\])?(?::::[\w-]+)?\s*(\{{.*)?$', line)
        if not m:
            notes.error(ln, f"cannot read '{line[:40]}'", _ER_FIX)
            continue
        t = table(m.group(1) or m.group(2), m.group(3))
        if m.group(4):
            body = m.group(4)[1:]
            cur = None if body.rstrip().endswith("}") else t
            columns(t, body.rstrip()[:-1] if cur is None else body, ln)
    if cur is not None:
        notes.errors.append({"msg": f"the columns of '{cur['name']}' are never closed", "fix": "add a line with }"})
    if comments:
        notes.warn(f"{comments} column comment{'s are' if comments > 1 else ' is'} not drawn", "put what matters in the column's name or type")
    return notes.done({"title": title, "tables": list(tables.values()), "relations": relations})


# ---------- the spec ----------

def _mermaid_spec(text):
    """Mermaid text as a spec dict. Parse problems ride along in _errors and _warnings."""
    front, lines = _split(text)
    kind = _mermaid_kind(text)
    if kind not in ("flow", "seq", "schema"):
        name = lines[0][1].split()[0] if lines else "(empty)"
        return {"_kind": None, "_errors": [{"msg": f"Mermaid '{name}' is not read",
                                            "fix": "flowchart, stateDiagram, sequenceDiagram, erDiagram, mindmap, pie and journey are; describe lists the other figures"}]}
    ln, head = lines[0]
    first, *more = _statements(head)
    rest = _joined(lines[1:]) if kind == "flow" else lines[1:]
    lines = [(ln, s) for s in more] + [(k, s) for k, line in rest for s in _cut(line, kind)]
    title, words = front.get("title", ""), first.rstrip(":").split()[1:]
    direction = words[0].upper() if words and kind == "flow" else "TD"
    if first.lower().startswith("state"):
        from .mermaid_more import state
        spec, errors, warnings = state(lines, title)
    elif kind == "flow":
        spec, errors, warnings = _mm_flow(lines, title, direction)
        if direction not in ("TB", "TD", "LR", "RL", "BT") or len(words) > 1:
            errors.insert(0, {"msg": f"line {ln}: cannot read '{' '.join(words)[:40]}' after {first.split()[0]}",
                              "fix": "write only the direction there: flowchart TD, or flowchart LR"})
    elif words and kind == "schema":
        spec, errors, warnings = _mm_er([(ln, " ".join(words)), *lines], title)
    else:
        spec, errors, warnings = (_mm_seq if kind == "seq" else _mm_er)(lines, title)
    view = front.get("view", "").lower()  # view: iso, as a JSON spec's view
    if view:
        spec["view"] = view
    fit = front.get("fit", "").lower()  # where the figure goes, as a JSON spec's size.fit; Mermaid passes over it
    if fit in _FITS:
        spec["size"] = {"fit": fit}
    elif fit:
        errors.append({"msg": f"front matter fit: {fit} is not one of {', '.join(_FITS)}",
                       "fix": "fit: slide (a slide or screen), page (a document page) or column (a docs or notes column)"})
    spec["_kind"] = kind
    main, eg = {"flow": ("nodes", "A[Start] --> B[Next]"), "seq": ("messages", "A->>B: hello"),
                "schema": ("tables", "A ||--o{ B : has")}[kind]
    if not errors and not spec.get(main):
        errors = [{"msg": f"this {first.split()[0]} has no {main} yet", "fix": f"add a line such as {eg}"}]
    if errors:
        spec["_errors"] = errors
    if warnings:
        spec["_warnings"] = warnings
    return spec


def _cut(line, kind):
    """A line's statements. In a sequence, a ; that no statement follows is part of the message."""
    parts = _statements(line, quotes=kind != "seq")
    if kind != "seq" or len(parts) == 1:
        return parts
    out = [parts[0]]
    for p in parts[1:]:
        if _message(p) or re.match(r"(participant|actor|note|end|activate|deactivate|autonumber|loop|alt|else|opt|par|and)\b", p, re.I):
            out.append(p)
        else:
            out[-1] += "; " + p
    return out


def _yaml():
    """(PyYAML is installed, the module): imported only for a YAML file, as it takes 30 ms to load."""
    from ._yaml import HAS_YAML, yaml
    return HAS_YAML, yaml


def load_spec(path, kind=None):
    """The spec in a file: JSON, YAML or Mermaid. A v2 scene ("version": 2) comes back as the v1
    spec the renderer for `kind`, or for the scene's preset, draws."""
    with open(path, encoding="utf-8") as f:
        txt = f.read()
    if path.lower().endswith((".mmd", ".mermaid")) or _mermaid_kind(txt):
        return _mermaid_spec(txt)
    if path.endswith(".json"):
        spec = json.loads(txt)
    elif path.endswith((".yaml", ".yml")) and _yaml()[0]:
        spec = _yaml()[1].safe_load(txt)
    else:
        # minimal fallback: JSON in .yaml also works
        try:
            spec = json.loads(txt)
        except Exception:
            raise SpecError(f"{path}: need PyYAML for YAML (pip install pyyaml) or use JSON")
    if isinstance(spec, dict) and spec.get("version") == 2:
        from .inputs.v1 import scene_as_v1
        return scene_as_v1(spec, kind)
    return spec

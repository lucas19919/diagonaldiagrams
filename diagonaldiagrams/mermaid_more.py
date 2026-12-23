"""More of Mermaid: a stateDiagram as a flow, and the diagrams that are charts here (mindmap, pie, journey)."""
import csv
import io
import json
import re

from .errors import SpecError
from .mermaid import _FOCAL, _Notes, _group_arrows, _mm_text, _split

CHARTS = {"mindmap": "mindmap", "pie": "pie", "journey": "journey"}  # Mermaid's word -> the chart kind
_STATE = r'("[^"]+"|\[\*\]|[\w.-]+)'
_STATE_FIX = "write lines such as Idle --> Running : start, or Running : what it does"


def state(lines, title):
    """A stateDiagram as a flow spec: states are boxes, [*] a start or an end, <<choice>> a decision,
    a composite state a group."""
    nodes, edges, groups, stack, notes, said = {}, [], {}, [], _Notes(), []
    direction, open_note = "TD", None

    def at(name, start):
        scope = stack[-1] if stack else ""
        if name == "[*]":
            name, look = f"{scope}{'.' if scope else ''}{'start' if start else 'end'}", {"name": "Start" if start else "End", "shape": "oval"}
        else:
            name, look = name.strip('"'), {}
        if name not in groups:
            n = nodes.setdefault(name, {"id": name, "name": name, **look})
            if scope:
                n.setdefault("group", scope)
        return name

    for ln, line in lines:
        if open_note is not None:
            if re.fullmatch(r"end\s*note", line, re.I):
                said.append((open_note[0], " ".join(open_note[1])))
                open_note = None
            else:
                open_note[1].append(line)
            continue
        m = re.match(rf"{_STATE}\s*-->\s*{_STATE}\s*(?::\s*(.*))?$", line)
        if m:
            e = {"from": at(m.group(1), True), "to": at(m.group(2), False)}
            if m.group(3):
                e["label"] = _mm_text(m.group(3))
            edges.append(e)
            continue
        m = re.match(r'state\s+(?:"([^"]*)"\s+as\s+)?([\w.-]+)\s*(<<\w+>>|\[\[\w+\]\])?\s*(\{)?\s*$', line)
        if m:
            label, sid, mark, opens = m.groups()
            if opens:
                known = nodes.pop(sid, {})
                g = groups.setdefault(sid, {"id": sid, "name": _mm_text(label) or known.get("name", sid)})
                if stack:
                    g.setdefault("parent", stack[-1])
                stack.append(sid)
                continue
            n = nodes[at(sid, True)] if sid not in groups else groups[sid]
            if label:
                n["name"] = _mm_text(label)
            kind = (mark or "").strip("<>[]").lower()
            if kind == "choice":
                n.update(shape="diamond", name="?" if n["name"] == sid else n["name"])
            elif kind in ("fork", "join"):
                n["shape"] = "dot"
            continue
        if line == "}":
            if not stack:
                notes.error(ln, "'}' closes no state", "remove it")
            stack[-1:] = []
            continue
        m = re.match(r"note\s+(?:left|right)\s+of\s+([\w.-]+)\s*(?::\s*(.*))?$", line, re.I)
        if m:
            if m.group(2):
                said.append((m.group(1), _mm_text(m.group(2))))
            else:
                open_note = (m.group(1), [])
            continue
        if re.match(r"direction\s+(TB|TD|LR|RL|BT)$", line, re.I):
            if not stack:
                direction = line.split()[1].upper()
            continue
        if line == "--":
            notes.warn("parallel regions (--) are drawn in one frame", "give each its own state { ... }")
            continue
        m = re.match(r"class\s+([\w.,\s-]+?)\s+([\w-]+)$", line)
        if m and m.group(2).lower() in _FOCAL:
            for sid in re.split(r"[\s,]+", m.group(1)):
                nodes[at(sid, True)]["focal"] = True
            continue
        if re.match(r"(classDef|class|style|hide|scale)\s", line):
            notes.looks += 1
            continue
        if re.match(r"acc(Title|Descr)\s*:", line):
            continue
        m = re.match(r"([\w.-]+)\s*:\s*(.+)$", line)
        if m:
            sid, text = m.group(1), _mm_text(m.group(2))
            n = groups[sid] if sid in groups else nodes[at(sid, True)]
            n["sub" if n["name"] != sid and sid not in groups else "name"] = text
            continue
        if re.fullmatch(r"[\w.-]+", line):
            at(line, True)
            continue
        notes.error(ln, f"cannot read '{line[:40]}'", _STATE_FIX)
    if stack:
        notes.errors.append({"msg": f"the state '{groups[stack[-1]]['name']}' is never closed", "fix": "add a line with }"})
    if open_note is not None:
        notes.errors.append({"msg": "a note is never closed", "fix": "add a line with end note"})
    _group_arrows(nodes, edges, groups, notes)
    spec = {"title": title, "nodes": list(nodes.values()), "edges": edges, "groups": list(groups.values())}
    if direction in ("LR", "RL"):
        spec["direction"] = "LR"
    said = [(sid, text) for sid, text in said if text]
    if said:
        spec["notes"] = [{"at": sid, "text": text} for sid, text in said[:2]]
        if len(said) > 2:
            notes.warn(f"{len(said) - 2} of {len(said)} notes are not drawn", "keep the two that matter most")
    return notes.done(spec)


def chart(text, word):
    """A Mermaid mindmap, pie or journey as (the data file's text, its extension, warnings)."""
    front, lines = _split(text)
    notes = _Notes()
    title = front.get("title", "")
    head, lines = lines[0][1], lines[1:]
    if word == "pie":
        m = re.search(r"\btitle\s+(.+)$", head)
        title = m.group(1) if m else title
        rows = []
        for ln, line in lines:
            m = re.match(r'"([^"]*)"\s*:\s*([\d.]+)$', line)
            if m:
                rows.append((_mm_text(m.group(1)), m.group(2)))
            elif line.startswith("title "):
                title = line[6:].strip()
            elif not re.match(r"showData$|acc(Title|Descr)\s*:", line):
                notes.error(ln, f"cannot read '{line[:40]}'", 'write a slice as "Name" : 42')
        out = io.StringIO()
        csv.writer(out, lineterminator="\n").writerows([("cat", "val"), *rows])
        body, ext = out.getvalue(), ".csv"
    elif word == "journey":
        rows = []
        for ln, line in lines:
            m = re.match(r"(.+?)\s*:\s*(\d(?:\.\d+)?)\s*(?::\s*(.*))?$", line)
            if m:
                rows.append({"name": _mm_text(m.group(1)), "score": float(m.group(2)), **({"note": _mm_text(m.group(3))} if m.group(3) else {})})
            elif line.startswith("title "):
                title = line[6:].strip()
            elif line.startswith("section "):
                notes.warn("a journey's sections are not drawn", "put the section in the stage's name")
            else:
                notes.error(ln, f"cannot read '{line[:40]}'", "write a stage as Find a plan: 3: Customer")
        body, ext = json.dumps({"title": title, "stages": rows}), ".json"
    else:
        raw = str(text).lstrip("\ufeff").replace("\r\n", "\n").split("\n")
        rows, up = [], []  # up: (indent, id) from the center down to the last node
        for ln, line in lines:
            if line.startswith("::"):
                notes.looks += 1
                continue
            line = re.sub(r":::[\w\s-]+$", "", line).rstrip()
            m = re.match(r"[\w-]*(\(\(|\)\)|\{\{|\(-|\(|\)|\[)(.+?)(\)\)|\(\(|\}\}|-\)|\)|\(|\])$", line)
            name = _mm_text(m.group(2) if m else line)
            indent = len(raw[ln - 1].expandtabs(4)) - len(raw[ln - 1].expandtabs(4).lstrip())
            while up and up[-1][0] >= indent:
                up.pop()
            if rows and not up:
                notes.error(ln, f"'{name[:40]}' stands level with the center, and a mindmap has one", "indent it under the center")
                break
            nid = f"n{len(rows) + 1}"
            rows.append({"id": nid, "name": name, **({"parent": up[-1][1]} if up else {})})
            up.append((indent, nid))
        body, ext = json.dumps({"title": title or (rows[0]["name"] if rows else ""), "nodes": rows}), ".json"
    if not rows and not notes.errors:
        notes.error(1, f"this {word} is empty", "add a line under it")
    if notes.errors:
        raise SpecError(notes.errors[0]["msg"], notes.errors[0]["fix"])
    return body, ext, title, notes.done({})[2]

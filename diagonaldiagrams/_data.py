"""Reading numbers, dates and columns, for every figure that draws data.

A value that can't be read is an error naming its column and lines. A blank one leaves its row out, and
one warning counts the rows left out. Nothing is guessed."""
import csv
import math
import re
from .errors import SpecError

_NUMBER = re.compile(r"([-+]?)[$€£¥]?\s*([-+]?)((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?|\.\d+)(e[-+]?\d+)?\s*[%$€£¥]?", re.I)
_DATE = re.compile(r"(\d{4})(?:([-/.])(\d{1,2})(?:\2(\d{1,2})(?:[T ](\d{1,2}):(\d\d)(?::(\d\d)(?:\.\d+)?)?"
                   r"\s*(Z|[-+]\d\d:?\d\d)?)?)?)?")
_CLOCK = re.compile(r"(\d{1,2}):(\d\d)(?::(\d\d))?")


class Row(dict):
    """A CSV row that knows its line in the file, for messages."""
    line = 0


def number(v):
    """The number a cell says: 1200, 1,200, $300, 12%, (45) for -45. None when it isn't one."""
    if v is None or isinstance(v, bool):
        return None
    try:
        n = float(v)
        if "_" in str(v):
            return None
    except (TypeError, ValueError, OverflowError):
        s = str(v).strip().replace("\u2212", "-")
        bracketed = s[:1] == "(" and s[-1:] == ")"
        m = _NUMBER.fullmatch(s[1:-1].strip() if bracketed else s)
        if not m or (m[1] and m[2]) or (bracketed and (m[1] or m[2])):
            return None
        n = float(m[3].replace(",", "") + (m[4] or ""))
        if bracketed or "-" in (m[1], m[2]):
            n = -n
    return n if math.isfinite(n) else None


def date(v):
    """A date as days since year 1, with the time of day as a fraction: 2026, 2026-03, 2026-03-14,
    2026-03-14 09:30. None when it isn't one."""
    import datetime
    m = _DATE.fullmatch(str(v if v is not None else "").strip())
    if not m:
        return None
    try:
        day = datetime.date(int(m[1]), int(m[3] or 1), int(m[4] or 1)).toordinal()
        clock = datetime.time(int(m[5] or 0), int(m[6] or 0), int(m[7] or 0))
    except ValueError:
        return None
    zone = 0
    if m[8] and m[8] != "Z":
        zone = (int(m[8][1:3]) * 60 + int(m[8][-2:])) * (-1 if m[8][0] == "-" else 1)
    return day + (clock.hour * 60 + clock.minute - zone + clock.second / 60) / 1440


def clock(v):
    """A time of day, 10:05 or 10:05:30, as a fraction of a day. None when it isn't one."""
    m = _CLOCK.fullmatch(str(v if v is not None else "").strip())
    if not m or int(m[1]) > 23 or int(m[2]) > 59 or int(m[3] or 0) > 59:
        return None
    return (int(m[1]) * 60 + int(m[2]) + int(m[3] or 0) / 60) / 1440


def blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def read_csv(path):
    """A CSV's header and rows. A row with more cells than the header is an error: it is nearly always an
    unquoted comma inside a number."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rd = csv.reader(f)
            cols = [c.strip() for c in next((c for c in rd if any(x.strip() for x in c)), [])]
            rows, wide = [], []
            for cells in rd:
                if not any(c.strip() for c in cells):
                    continue
                if any(c.strip() for c in cells[len(cols):]):
                    wide.append(rd.line_num)
                row = Row(zip(cols, cells + [""] * (len(cols) - len(cells))))
                row.line = rd.line_num
                rows.append(row)
    except FileNotFoundError:
        raise SpecError(f"no file {path}", "check the path; write the CSV first") from None
    except (UnicodeDecodeError, csv.Error) as e:
        raise SpecError(f"unreadable CSV {path}: {e}", "save it as UTF-8 with a header row") from None
    if not cols:
        raise SpecError(f"{path}: no header row", "make the first line the column names")
    twice = sorted({c for c in cols if c and cols.count(c) > 1})
    if twice:
        raise SpecError(f"two columns are named {twice[0]!r}", "give each column its own name")
    if wide:
        raise SpecError(f"more cells than the header's {len(cols)} on {_lines(wide)}",
                        'quote a value that has a comma in it: "1,200"')
    if not rows:
        raise SpecError(f"{path}: no rows under the header", "add one line per value")
    return cols, rows


def _lines(where, noun="line"):
    shown = ", ".join(str(w) for w in where[:4]) + (f" and {len(where) - 4} more" if len(where) > 4 else "")
    return f"{noun}{'s' if len(where) > 1 else ''} {shown}"


def where(items):
    """Where items of read_columns are, for a message: lines of a CSV, or places in a JSON list counted from 1."""
    if all(isinstance(it["_row"], Row) for it in items):
        return _lines([it["_row"].line for it in items])
    return _lines([it["_at"] + 1 for it in items], "item")


def column(cols, given, names, flag=""):
    """The column a role reads: the one given by name, else the first header that is one of names, else None."""
    if given:
        if given not in cols:
            raise SpecError(f"no column {given!r}", f"use one of: {', '.join(cols)}")
        return given
    low = {str(c).lower(): c for c in cols}
    return next((low[n] for n in names if n in low), None)


_HOW = {"text": lambda v: str(v).strip(), "number": number, "date": date}
_SAY = {"number": ("a number", "write plain numbers such as 1200 or 1,200.5"),
        "date": ("a date", "write dates as 2026-03-14 or 2026-03"),
        "when": ("a date or a number", "use one kind for the whole column: 2026-03-14, 2026-03, or a number")}


def read_columns(rows, fields, warn):
    """One dict per row: role -> value, with the row itself under "_row" and its place under "_at".
    fields: role -> (column, how, required). how is text, number, date, or when: numbers when the whole
    column is numbers, else dates. A row with a blank required cell is left out; warn gets the count.
    Returns (items, dated), dated being the roles read as dates."""
    dated = {role for role, (_, how, _) in fields.items() if how == "date"}
    reads = {}
    for role, (col, how, _) in fields.items():
        if how == "when":
            cells = [r.get(col) for r in rows if not blank(r.get(col))]
            odd = [sum(read(c) is None for c in cells) for read in (number, date)]
            if odd[1] < odd[0]:
                dated.add(role)
            reads[role] = date if role in dated else number
        else:
            reads[role] = _HOW[how]
    out, bad, gone = [], {}, {}
    for i, row in enumerate(rows):
        item, missing = {"_row": row, "_at": i}, None
        for role, (col, how, required) in fields.items():
            raw = row.get(col) if col else None
            if blank(raw):
                if required:
                    missing = missing or col
                item[role] = "" if how == "text" else None
                continue
            item[role] = reads[role](raw)
            if item[role] is None:
                bad.setdefault((col, how), []).append(item)
        if missing:
            gone[missing] = gone.get(missing, 0) + 1
        else:
            out.append(item)
    if bad:
        say = [f"{col}: {', '.join(repr(it['_row'][col]) for it in at[:3])}{' ...' if len(at) > 3 else ''} "
               f"({where(at)}) {'are not' if len(at) > 1 else 'is not'} {_SAY[how][0]}" for (col, how), at in bad.items()]
        fixes = dict.fromkeys(_SAY[how][1] for _, how in bad)
        raise SpecError("; ".join(say), "; ".join(fixes) + ", or leave the cell blank to skip the row")
    if not out:
        raise SpecError(f"every row has a blank {' or '.join(gone)}", "fill the column in")
    if gone:
        n = sum(gone.values())
        warn.append({"msg": f"{n} of {len(rows)} rows left out: blank {' or '.join(gone)}",
                     "fix": "fill them in if they belong in the figure"})
    return out, dated


def no_repeats(items, key, what):
    """An error when two rows give the same thing twice, where the figure has room for one."""
    seen = {}
    for it in items:
        name = key(it)
        if name in seen:
            said = " / ".join(name) if isinstance(name, tuple) else name
            raise SpecError(f"{what} {said!r} is there twice ({where([seen[name], it])})",
                            "add the rows up or rename one")
        seen[name] = it


def date_ticks(lo, hi, most=7):
    """Ticks on whole hours, days, months or years between lo and hi, as (value, label)."""
    import datetime

    def day(n):
        return datetime.date.fromordinal(int(n))
    span = max(hi - lo, 1e-6)
    out = []
    if span <= 2:
        step = next(m for m in (1, 2, 5, 10, 15, 30, 60, 120, 180, 360, 720) if span * 1440 / m <= most)
        last = None
        for k in range(math.ceil(lo * 1440 / step - 1e-6), math.floor(hi * 1440 / step + 1e-6) + 1):
            mins = round(k * step)
            text = f"{mins % 1440 // 60:02d}:{mins % 60:02d}"
            if mins // 1440 != last and mins >= 1440:  # a clock without a date has no day to name
                text = f"{day(mins // 1440).day} {day(mins // 1440):%b} {text}"
            last = mins // 1440
            out.append((mins / 1440, text))
    elif span <= 14 * most:
        step = next(d for d in (1, 2, 7, 14) if span / d <= most)
        for n in range(math.ceil(lo - 1e-9), math.floor(hi) + 1, step):
            d = day(n)
            year = f" {d.year}" if not out or day(out[-1][0]).year != d.year else ""
            out.append((n, f"{d.day} {d:%b}{year}"))
    else:
        months = next((m for m in (1, 2, 3, 6) if span / (30.4 * m) <= most), None)
        years = None if months else next(y for y in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000) if span / (365.2 * y) <= most)
        step = months or years * 12
        first = day(lo).year * 12 + day(lo).month - 1
        for k in range(-(-first // step) * step, first + math.ceil(span / 28) + 2, step):
            if not 12 <= k < 9999 * 12:
                continue
            d = datetime.date(k // 12, k % 12 + 1, 1)
            if lo - 1e-9 <= d.toordinal() <= hi + 1e-9:
                out.append((d.toordinal(), f"{d:%Y}" if years else f"{d:%b %Y}"))
    return out


def say_date(n):
    """A date value as text: 2026-03-14, with the time when it has one."""
    import datetime
    mins = round(n * 1440)
    text = datetime.date.fromordinal(mins // 1440).isoformat()
    return text if mins % 1440 == 0 else f"{text} {mins % 1440 // 60:02d}:{mins % 60:02d}"

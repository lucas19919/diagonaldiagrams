"""chart math: the equation language, sampling and plotting."""
from ..errors import SpecError
from .._data import number
from .._draw import nice_ticks, tick_labels
from .._text import _text_w
from ._base import begin, cap, colors, dot, finish, fit, hit, line, load_input, path as draw, rect, scale, text


def _math_prep(src):
    """Turn a small slice of calculator and LaTeX spelling into plain tokens."""
    s = str(src).strip().replace("π", "pi").replace("τ", "tau")
    s = s.replace("\\left", "").replace("\\right", "")
    s = s.replace("\\,", "").replace("\\;", "").replace("\\!", "").replace("\\ ", "")
    s = s.replace("\\cdot", "*").replace("\\times", "*").replace("\\pi", "pi").replace("\\tau", "tau")
    while True:
        i, j = s.find("\\frac"), s.find("\\sqrt")
        if i < 0 and j < 0:
            break
        if i >= 0 and (j < 0 or i < j):
            k = i + 5
            num, k = _math_braced(s, k)
            den, k = _math_braced(s, k)
            s = s[:i] + "((" + num + ")/(" + den + "))" + s[k:]
        else:
            k = j + 5
            body, k = _math_braced(s, k)
            s = s[:j] + "(sqrt(" + body + "))" + s[k:]
    import re
    s = re.sub(r"\\([A-Za-z]+)", r"\1", s)
    return s


def _math_braced(s, i):
    if i >= len(s) or s[i] != "{":
        raise ValueError("expected { }")
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
    raise ValueError("unbalanced braces")


def _math_lex(s):
    toks, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c.isdigit() or (c == "." and i + 1 < n and s[i + 1].isdigit()):
            j = i + 1
            while j < n and (s[j].isdigit() or s[j] == "."):
                j += 1
            if j < n and s[j] in "eE":
                k = j + 1
                if k < n and s[k] in "+-":
                    k += 1
                if k < n and s[k].isdigit():
                    k += 1
                    while k < n and s[k].isdigit():
                        k += 1
                    j = k
            try:
                toks.append(("num", float(s[i:j])))
            except ValueError as exc:
                raise ValueError(f"bad number {s[i:j]}") from exc
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            toks.append(("id", s[i:j]))
            i = j
            continue
        if c in "<>" and i + 1 < n and s[i + 1] == "=":
            toks.append(("op", c + "="))
            i += 2
            continue
        if c == "*" and i + 1 < n and s[i + 1] == "*":
            toks.append(("op", "^"))
            i += 2
            continue
        if c in "+-*/^=<>(),|":
            toks.append(("op", c))
            i += 1
            continue
        raise ValueError(f"unexpected {c!r}")
    return toks


_MATH_CONST = None


_MATH_FUNCS = None


def _math_tables():
    import math
    global _MATH_CONST, _MATH_FUNCS
    if _MATH_FUNCS:
        return _MATH_CONST, _MATH_FUNCS

    def cbrt(v):
        return math.copysign(abs(v) ** (1.0 / 3.0), v)

    def sign(v):
        return float((v > 0) - (v < 0))

    def log(v, base=10):
        return math.log(v, base)

    _MATH_CONST = {"pi": math.pi, "e": math.e, "tau": math.tau}
    _MATH_FUNCS = {
        "sin": math.sin, "cos": math.cos, "tan": math.tan,
        "asin": math.asin, "acos": math.acos, "atan": math.atan, "atan2": math.atan2,
        "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
        "sqrt": math.sqrt, "cbrt": cbrt, "abs": abs, "fabs": abs,
        "arcsin": math.asin, "arccos": math.acos, "arctan": math.atan, "log": log,
        "floor": math.floor, "ceil": math.ceil, "round": lambda v: float(round(v)),
        "sign": sign, "ln": math.log, "log10": math.log10, "log2": math.log2,
        "exp": math.exp, "min": min, "max": max, "hypot": math.hypot,
    }
    return _MATH_CONST, _MATH_FUNCS


class _MathParse:
    def __init__(self, toks):
        self.toks, self.k = toks, 0
        self.bar = False  # inside |...|, where the next | closes it

    def peek(self):
        return self.toks[self.k] if self.k < len(self.toks) else None

    def pop(self):
        tok = self.peek()
        if tok is None:
            raise ValueError("unexpected end")
        self.k += 1
        return tok

    def parse(self):
        node = self.comparison()
        if self.peek() is not None:
            raise ValueError(f"unexpected {self.peek()[1]!r}")
        return node

    def comparison(self):
        left = self.add()
        tok = self.peek()
        if tok and tok[0] == "op" and tok[1] in ("=", "<", ">", "<=", ">="):
            op = self.pop()[1]
            return ("rel", op, left, self.add())
        return left

    def add(self):
        left = self.mul()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.pop()[1]
            left = ("bin", op, left, self.mul())
        return left

    def mul(self):
        # Juxtaposition binds tighter than * and /, so 1/2x is 1/(2x).
        left = self.jux()
        while self.peek() in (("op", "*"), ("op", "/")):
            op = self.pop()[1]
            left = ("bin", op, left, self.jux())
        return left

    def jux(self):
        left = self.unary()
        while self._jux():
            left = ("bin", "*", left, self.unary())
        return left

    def _jux(self):
        tok = self.peek()
        if tok is None or tok[0] == "num":
            return False
        if tok[0] == "id":
            return True
        return tok == ("op", "(") or (tok == ("op", "|") and not self.bar)

    def unary(self):
        if self.peek() in (("op", "+"), ("op", "-")):
            op = self.pop()[1]
            node = self.unary()
            return node if op == "+" else ("neg", node)
        return self.power()

    def call(self, name):
        """A function and what it is of: sin(x), sin^2 x, and sin 2x, which is sin(2x). Without brackets it
        takes the numbers and letters up to the next function or sign, so sin x cos x is a product."""
        power = None
        if self.peek() == ("op", "^") and self.k + 1 < len(self.toks) and self.toks[self.k + 1][0] == "num":
            self.pop()
            power = self.pop()
        if self.peek() == ("op", "("):
            args = self.args()
        elif self.peek() in (("op", "-"), ("op", "+")):
            args = [self.unary()]
        else:
            arg = self.power()
            while self._jux() and self.peek()[1] not in _math_tables()[1]:
                arg = ("bin", "*", arg, self.power())
            args = [arg]
        most = {"atan2": (2, 2), "hypot": (2, 9), "min": (1, 9), "max": (1, 9), "log": (1, 2)}.get(name, (1, 1))
        if not most[0] <= len(args) <= most[1]:
            raise ValueError(f"{name} takes {most[0]} value{'s' if most[0] > 1 else ''}, got {len(args)}")
        node = ("call", name, args)
        return ("bin", "^", node, power) if power else node

    def args(self):
        self.pop()
        out = [self._inside(False, self.add)]
        while self.peek() == ("op", ","):
            self.pop()
            out.append(self._inside(False, self.add))
        if self.pop() != ("op", ")"):
            raise ValueError("expected )")
        return out

    def power(self):
        base = self.primary()
        if self.peek() == ("op", "^"):
            self.pop()
            return ("bin", "^", base, self.unary())
        return base

    def primary(self):
        tok = self.pop()
        consts, funcs = _math_tables()
        if tok[0] == "id" and tok[1] in funcs:
            if self.peek() is None:
                raise ValueError(f"{tok[1]} needs an argument")
            return self.call(tok[1])
        if tok[0] == "num":
            return ("num", tok[1])
        if tok[0] == "id":
            if tok[1] in consts:
                return ("num", consts[tok[1]])
            if tok[1] in ("x", "y", "t", "u"):
                return ("var", tok[1])
            if set(tok[1]) <= {"x", "y"}:  # xy is x times y
                node = ("var", tok[1][0])
                for c in tok[1][1:]:
                    node = ("bin", "*", node, ("var", c))
                return node
            raise ValueError(f"unknown name {tok[1]}")
        if tok == ("op", "("):
            node = self._inside(False, self.comparison)
            if self.pop() != ("op", ")"):
                raise ValueError("expected )")
            return node
        if tok == ("op", "|"):
            node = self._inside(True, self.add)
            if self.pop() != ("op", "|"):
                raise ValueError("expected |")
            return ("abs", node)
        raise ValueError(f"unexpected {tok[1]!r}")

    def _inside(self, bar, read):
        was, self.bar = self.bar, bar
        node = read()
        self.bar = was
        return node


def _math_parse(src):
    return _MathParse(_math_lex(_math_prep(src))).parse()


def _math_vars(node, acc=None):
    acc = set() if acc is None else acc
    kind = node[0]
    if kind == "var":
        acc.add(node[1])
    elif kind in ("neg", "abs"):
        _math_vars(node[1], acc)
    elif kind in ("bin", "rel"):
        _math_vars(node[2], acc)
        _math_vars(node[3], acc)
    elif kind == "call":
        for arg in node[2]:
            _math_vars(arg, acc)
    return acc


def _math_value(node, env):
    """The node's value, or None where it has none: a division by 0, a root of a negative, past 1e15."""
    try:
        v = _math_eval(node, env)
    except (ValueError, ArithmeticError):
        return None
    return v if abs(v) < 1e15 else None


def _math_eval(node, env):
    kind = node[0]
    if kind == "num":
        return node[1]
    if kind == "var":
        return env[node[1]]
    if kind == "neg":
        return -_math_eval(node[1], env)
    if kind == "abs":
        return abs(_math_eval(node[1], env))
    if kind == "call":
        return float(_math_tables()[1][node[1]](*[_math_eval(a, env) for a in node[2]]))
    a, b, op = _math_eval(node[2], env), _math_eval(node[3], env), node[1]
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        return a / b
    if a < 0 and b != int(b):
        raise ValueError("a root of a negative number")
    return a ** b


def _math_const(node):
    if _math_vars(node):
        raise ValueError("bounds must be numbers")
    value = _math_value(node, {})
    if value is None:
        raise ValueError("bounds must be numbers")
    return value


def _math_peel_for(src):
    import re
    match = re.search(r"^(.*?)\s+\bfor\s+([A-Za-z])\s+in\s*\[\s*([^,\]]+?)\s*,\s*([^\]]+?)\s*\]\s*$", src.strip())
    if not match:
        return src.strip(), None, None, None
    return match.group(1).strip(), match.group(2), match.group(3).strip(), match.group(4).strip()


def _math_pair(src):
    if not src.startswith("("):
        return None
    depth, comma = 0, None
    for i, ch in enumerate(src):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                if i != len(src) - 1:
                    return None
                break
        elif ch == "," and depth == 1 and comma is None:
            comma = i
    if depth != 0 or comma is None:
        return None
    return src[1:comma].strip(), src[comma + 1:-1].strip()


def _math_compile_item(item):
    if isinstance(item, str):
        item = {"expr": item}
    if not isinstance(item, dict) or not str(item.get("expr") or "").strip():
        raise ValueError("an equation needs expr")
    original = str(item["expr"]).strip()
    try:
        body, param, lo_s, hi_s = _math_peel_for(original)
        pair = _math_pair(_math_prep(body))
        if pair:
            left, right = _math_parse(pair[0]), _math_parse(pair[1])
            if param:
                names = {param}
                t0, t1 = _math_const(_math_parse(lo_s)), _math_const(_math_parse(hi_s))
            else:
                used = _math_vars(left) | _math_vars(right)
                names = used & {"t", "u", "x"}
                t0 = float(item["tmin"]) if "tmin" in item else 0.0
                t1 = float(item["tmax"]) if "tmax" in item else (2 * _math_tables()[0]["pi"])
            if len(names) > 1 or (_math_vars(left) | _math_vars(right)) - names:
                raise ValueError("a parametric curve uses one parameter")
            name = item.get("name") or original
            if not names:
                return {"kind": "point", "x": _math_const(left), "y": _math_const(right),
                        "name": name, "expr": original, "focal": bool(item.get("focal"))}
            return {"kind": "parametric", "x": left, "y": right, "param": names.pop(),
                    "tmin": t0, "tmax": t1, "name": name, "expr": original, "focal": bool(item.get("focal"))}
        node = _math_parse(body)
        if _math_vars(node) - {"x", "y"}:
            raise ValueError("t belongs in a pair: (cos(t), sin(t))")
    except ValueError as exc:
        raise ValueError(f"cannot read {original}: {exc}") from None
    name = item.get("name") or original
    focal = bool(item.get("focal"))
    if node[0] == "rel":
        op, lhs, rhs = node[1], node[2], node[3]
        diff = ("bin", "-", lhs, rhs)
        if lhs == ("var", "y") and "y" not in _math_vars(rhs):
            kind = "explicit" if op == "=" else "ineq"
            return {"kind": kind, "var": "x", "fn": rhs, "op": op, "diff": diff,
                    "name": name, "expr": original, "focal": focal}
        if lhs == ("var", "x") and "x" not in _math_vars(rhs):
            if op != "=":
                raise ValueError(f"cannot read {original}: inequality in x is not drawn")
            return {"kind": "explicit", "var": "y", "fn": rhs, "op": op, "diff": diff,
                    "name": name, "expr": original, "focal": focal}
        if op == "=":
            return {"kind": "implicit", "diff": diff, "name": name, "expr": original, "focal": focal}
        return {"kind": "region", "diff": diff, "op": op, "name": name, "expr": original, "focal": focal}
    used = _math_vars(node)
    if "y" not in used:
        return {"kind": "explicit", "var": "x", "fn": node, "op": "=", "name": name, "expr": original, "focal": focal}
    if "x" not in used:
        return {"kind": "explicit", "var": "y", "fn": node, "op": "=", "name": name, "expr": original, "focal": focal}
    return {"kind": "implicit", "diff": node, "name": name, "expr": original, "focal": focal}


def _math_items(spec):
    if not isinstance(spec, dict):
        raise ValueError("math spec must be a JSON object")
    raw = spec.get("equations", spec.get("expr"))
    if isinstance(raw, str):
        raw = [raw]
    raw = list(raw or [])
    if not raw and not spec.get("points"):
        raise ValueError("math needs an equation")
    return raw


def math_spec(path):
    """The equations' spec, from JSON or from a text file with one equation, or one setting such as xmin=0, a line."""
    if str(path).lower().endswith(".json"):
        return load_input(path)[0]
    spec = {"equations": []}
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = [s.strip() for s in f if s.strip() and not s.lstrip().startswith("#")]
    except (OSError, UnicodeDecodeError) as e:
        raise SpecError(f"unreadable {path}: {e}", "pass a text file with one equation a line, or JSON") from None
    for s in lines:
        key, sep, val = (p.strip() for p in s.partition("="))
        if sep and key in ("xmin", "xmax", "ymin", "ymax", "samples", "title", "sub", "equal"):
            spec[key] = val.lower() in ("1", "true", "yes") if key == "equal" else val
        else:
            spec["equations"].append(s)
    return spec


def _math_call(fn, var, value):
    return _math_value(fn, {var: value})


def _math_field(node, x, y):
    return _math_value(node, {"x": x, "y": y})


def _math_jumps(fn, var, a, ya, b, yb):
    """Whether the curve breaks between a and b: halving toward the larger step closes in on a jump or a
    pole when there is one, and otherwise the step shrinks away."""
    first = abs(yb - ya)
    for _ in range(40):
        m = (a + b) / 2
        ym = _math_call(fn, var, m)
        if ym is None:
            return True
        if abs(ym - ya) > abs(yb - ym):
            b, yb = m, ym
        else:
            a, ya = m, ym
        if abs(yb - ya) < first * 0.01:
            return False
    return True


def _math_sample(fn, var, lo, hi, n, tall):
    """The curve as lines of points, broken where it has no value or jumps. tall is the window's height: a
    step under a fiftieth of it is not looked into."""
    n = max(48, min(int(n), 1600))
    pts = []
    for i in range(n):
        v = lo + (hi - lo) * i / (n - 1)
        pts.append((v, _math_call(fn, var, v)))
    fine = [pts[0]]
    for (a, ya), (b, yb) in zip(pts, pts[1:]):  # one more point where the curve bends
        m = (a + b) / 2
        ym = _math_call(fn, var, m)
        if None not in (ya, yb, ym) and abs(ym - (ya + yb) / 2) > tall / 1000:
            fine.append((m, ym))
        fine.append((b, yb))
    lines, cur = [], []
    for p in fine:
        if cur and (p[1] is None or abs(p[1] - cur[-1][1]) > tall / 50 and _math_jumps(fn, var, *cur[-1], *p)):
            lines.append(cur)
            cur = []
        if p[1] is not None:
            cur.append(p)
    lines = [ln for ln in lines + [cur] if len(ln) > 1]
    return [[(y, x) for x, y in ln] for ln in lines] if var == "y" else lines


def _math_clip_seg(x1, y1, x2, y2, xmin, xmax, ymin, ymax):
    dx, dy = x2 - x1, y2 - y1
    u1, u2 = 0.0, 1.0
    for pi, qi in ((-dx, x1 - xmin), (dx, xmax - x1), (-dy, y1 - ymin), (dy, ymax - y1)):
        if abs(pi) < 1e-15:
            if qi < 0:
                return None
            continue
        t = qi / pi
        if pi < 0:
            if t > u2:
                return None
            u1 = max(u1, t)
        else:
            if t < u1:
                return None
            u2 = min(u2, t)
    if u1 > u2:
        return None
    return (x1 + u1 * dx, y1 + u1 * dy, x1 + u2 * dx, y1 + u2 * dy)


def _math_clip_chain(pts, box):
    xmin, xmax, ymin, ymax = box
    out, cur = [], []
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        hit = _math_clip_seg(x1, y1, x2, y2, xmin, xmax, ymin, ymax)
        if not hit:
            if len(cur) > 1:
                out.append(cur)
            cur = []
            continue
        a, b = (hit[0], hit[1]), (hit[2], hit[3])
        if not cur or abs(a[0] - cur[-1][0]) > 1e-7 or abs(a[1] - cur[-1][1]) > 1e-7:
            if len(cur) > 1:
                out.append(cur)
            cur = [a, b]
        else:
            cur.append(b)
    if len(cur) > 1:
        out.append(cur)
    return out


def _math_march(diff, xmin, xmax, ymin, ymax, n=72):
    xs = [xmin + (xmax - xmin) * i / n for i in range(n + 1)]
    ys = [ymin + (ymax - ymin) * j / n for j in range(n + 1)]
    grid = [[_math_field(diff, xs[i], ys[j]) for i in range(n + 1)] for j in range(n + 1)]
    segs = []

    def cross(p, q, vp, vq):
        if vp is None or vq is None or vp == vq:
            t = 0.5
        else:
            t = vp / (vp - vq)
        t = max(0.0, min(1.0, t))
        return (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)

    for j in range(n):
        for i in range(n):
            corners = (grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])
            if any(v is None for v in corners):
                continue
            bit = (1 if corners[0] < 0 else 0) | (2 if corners[1] < 0 else 0)
            bit |= (4 if corners[2] < 0 else 0) | (8 if corners[3] < 0 else 0)
            if bit in (0, 15):
                continue
            sw, se = (xs[i], ys[j]), (xs[i + 1], ys[j])
            ne, nw = (xs[i + 1], ys[j + 1]), (xs[i], ys[j + 1])
            edge = {
                "B": cross(sw, se, corners[0], corners[1]),
                "R": cross(se, ne, corners[1], corners[2]),
                "T": cross(ne, nw, corners[2], corners[3]),
                "L": cross(nw, sw, corners[3], corners[0]),
            }
            pairs = {
                1: [("L", "B")], 2: [("B", "R")], 3: [("L", "R")], 4: [("R", "T")],
                6: [("B", "T")], 7: [("L", "T")], 8: [("T", "L")], 9: [("B", "T")],
                11: [("R", "T")], 12: [("R", "L")], 13: [("B", "R")], 14: [("L", "B")],
            }.get(bit)
            if bit in (5, 10):
                center = _math_field(diff, (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2)
                neg = center is not None and center < 0
                pairs = [("L", "B"), ("R", "T")] if (bit == 5) == neg else [("B", "R"), ("T", "L")]
                if bit == 10:
                    pairs = [("B", "L"), ("T", "R")] if neg else [("L", "T"), ("R", "B")]
            for a, b in pairs or []:
                segs.append((edge[a], edge[b]))
    return _math_stitch(segs)


def _math_stitch(segs):
    def key(pt):
        return (round(pt[0], 5), round(pt[1], 5))

    adj, edges = {}, {}
    for a, b in segs:
        edges[(key(a), key(b)) if key(a) <= key(b) else (key(b), key(a))] = (a, b)
        adj.setdefault(key(a), []).append(b)
        adj.setdefault(key(b), []).append(a)
    unused = set(edges)
    lines = []
    while unused:
        start = unused.pop()
        a, b = edges[start]
        chain = [a, b]
        for end in (0, -1):
            while True:
                tip = chain[end]
                nxt = None
                for nb in adj.get(key(tip), []):
                    mark = (key(tip), key(nb)) if key(tip) <= key(nb) else (key(nb), key(tip))
                    if mark in unused:
                        unused.remove(mark)
                        nxt = nb
                        break
                if nxt is None:
                    break
                if end == 0:
                    chain.insert(0, nxt)
                else:
                    chain.append(nxt)
        if len(chain) > 1:
            lines.append(chain)
    return lines


def _math_runs(pred, xmin, xmax, ymin, ymax, n=64):
    strips = []
    for j in range(n):
        y0 = ymin + (ymax - ymin) * j / n
        y1 = ymin + (ymax - ymin) * (j + 1) / n
        yc = (y0 + y1) / 2
        run = None
        for i in range(n + 1):
            inside = False
            if i < n:
                xc = xmin + (xmax - xmin) * (i + 0.5) / n
                inside = bool(pred(xc, yc))
            if inside and run is None:
                run = i
            if not inside and run is not None:
                strips.append((xmin + (xmax - xmin) * run / n, y0,
                               xmin + (xmax - xmin) * i / n, y1))
                run = None
    return strips


def _math_trace(curve, box, samples):
    """Sample a curve over the window into curve["lines"]."""
    xmin, xmax, ymin, ymax = box
    if curve["kind"] in ("explicit", "ineq"):
        span = (xmin, xmax, samples, ymax - ymin) if curve["var"] == "x" else (ymin, ymax, samples, xmax - xmin)
        curve["lines"] = _math_sample(curve["fn"], curve["var"], *span)
    elif curve["kind"] == "parametric":
        t0, t1 = sorted((float(curve["tmin"]), float(curve["tmax"])))
        count = max(48, min(int(samples), 1600))
        lines, cur = [], []
        for i in range(count):
            t = t0 + (t1 - t0) * i / (count - 1)
            p = _math_call(curve["x"], curve["param"], t), _math_call(curve["y"], curve["param"], t)
            if None in p:
                lines.append(cur)
                cur = []
            else:
                cur.append(p)
        curve["lines"] = [ln for ln in lines + [cur] if len(ln) > 1]


def _math_height(curves):
    """The y range the curves fill. A pole's far ends are left out: past three times the middle 96%."""
    ys = sorted(p[1] for c in curves for ln in c.get("lines", ()) for p in ln)
    if not ys:
        return None
    lo, hi = ys[0], ys[-1]
    a, b = ys[int(len(ys) * 0.02)], ys[int((len(ys) - 1) * 0.98)]
    if hi - lo > 3 * (b - a) > 0:
        lo, hi = a, b
    pad = (hi - lo) * 0.08 or 1
    return lo - pad, hi + pad


def _setting(spec, key, default=None):
    v = spec.get(key)
    if v is None:
        return default
    n = number(v)
    if n is None:
        raise SpecError(f"{key} is not a number: {v!r}", "write it as a plain number, such as -3.14")
    return n


def _c_math(opt):
    spec = opt["spec"]
    try:
        curves = [_math_compile_item(item) for item in _math_items(spec)]
    except ValueError as exc:
        raise SpecError(str(exc), "use y=f(x), (x(t), y(t)), or f(x,y)=0; describe math lists the functions") from None
    cap(opt, len(curves), "equations")
    samples = _setting(spec, "samples", 360)
    xmin, xmax = _setting(spec, "xmin", -10.0), _setting(spec, "xmax", 10.0)
    ymin, ymax = _setting(spec, "ymin"), _setting(spec, "ymax")
    if xmax <= xmin or (None not in (ymin, ymax) and ymax <= ymin):
        raise SpecError("the window is empty", "xmax must be above xmin, and ymax above ymin")
    if ymin is None or ymax is None:
        for c in curves:
            _math_trace(c, (xmin, xmax, xmin if ymin is None else ymin, xmax if ymax is None else ymax), min(samples, 180))
        lo, hi = _math_height(curves) or (xmin, xmax)
        ymin, ymax = lo if ymin is None else ymin, hi if ymax is None else ymax
        if ymax <= ymin:
            raise SpecError("no curve reaches past the y limit given", "set both ymin and ymax")
    equal = spec.get("equal", any(c["kind"] in ("implicit", "region", "parametric", "point") for c in curves))
    color = colors(opt, [c["name"] for c in curves])
    for c in curves:
        c["col"] = opt["t"]["accent"] if c["focal"] else color[c["name"]]
    f = begin(opt, 360, left=60, right=28, extra=8, key=[(c["col"], _math_label(c)) for c in curves] if len(curves) > 1 else ())
    if equal:
        xmin, xmax, ymin, ymax = _math_equal(xmin, xmax, ymin, ymax, f.pw, f.ph)
    box = (xmin, xmax, ymin, ymax)
    X, Y = scale(xmin, xmax, f.ox, f.ox + f.pw), scale(ymin, ymax, f.oy + f.ph, f.oy)
    f.parts.append(f'<clipPath id="plotclip"><rect x="{f.ox}" y="{f.oy}" width="{f.pw}" height="{f.ph}"/></clipPath>')
    taken = _math_axes(f, X, Y, box)
    tags = []
    f.parts.append('<g clip-path="url(#plotclip)">')
    for c in curves:
        c["shown"] = _math_draw(f, c, X, Y, box, samples)
        if not c["shown"]:
            opt["warn"].append({"msg": f"{_math_label(c)} has no point in the window", "fix": "move xmin, xmax, ymin or ymax"})
        elif opt["markers"] and c["kind"] != "implicit" and c["kind"] != "region":
            tags.append((max(c["shown"], key=len), _math_label(c), c["col"]))
    for i, pt in enumerate(spec.get("points") or []):
        px, py = (number(pt.get(k)) if isinstance(pt, dict) else None for k in "xy")
        if px is None or py is None:
            raise SpecError(f"points item {i + 1} has no x and y", 'write {"x": 1, "y": 2, "name": "A"}')
        if not (xmin <= px <= xmax and ymin <= py <= ymax):
            opt["warn"].append({"msg": f"point {pt.get('name') or i + 1} is outside the window", "fix": "move xmin, xmax, ymin or ymax"})
            continue
        dot(f, X(px), Y(py), 3.4, "ink", hit(f, pt.get("name")))
        if pt.get("name"):
            tags.append(([(px, py)], str(pt["name"]), "ink"))
    f.parts.append("</g>")
    for pts, name, col in tags:
        if not _math_tag(f, [(X(a), Y(b)) for a, b in pts], name, col, taken) and (col == "ink" or len(curves) == 1):
            f.cut.append(name)
    return finish(f, len(curves), "equal scale" if equal else "")


def _math_axes(f, X, Y, box):
    """Grid, frame, the axes through 0 when it is in the window, and their numbers. Returns the numbers' boxes."""
    xmin, xmax, ymin, ymax = box
    xt, yt = ([v for v in nice_ticks(a, b, 8) if a - (b - a) / 1e6 <= v <= b + (b - a) / 1e6] for a, b in ((xmin, xmax), (ymin, ymax)))
    if f.opt["grid"]:
        for v in xt:
            line(f, X(v), f.oy, X(v), f.oy + f.ph, "rule")
        for v in yt:
            line(f, f.ox, Y(v), f.ox + f.pw, Y(v), "rule")
    rect(f, f.ox, f.oy, f.pw, f.ph, "none", "ink")
    ax, ay = (0 if xmin < 0 < xmax else xmin), (0 if ymin < 0 < ymax else ymin)
    line(f, f.ox, Y(ay), f.ox + f.pw, Y(ay), "ink", 1.3)
    line(f, X(ax), f.oy, X(ax), f.oy + f.ph, "ink", 1.3)
    taken = []
    corner = ax == 0 == ay
    for v, s in zip(xt, tick_labels(xt)):
        w, x = _text_w(s, 10), X(v)
        if not (corner and v == 0) and f.ox + w / 2 <= x + w / 2 and x + w / 2 <= f.W - 4:
            text(f, x, Y(ay) + 14, s, 10, "muted", "middle")
            taken.append((x - w / 2, Y(ay) + 5, x + w / 2, Y(ay) + 16))
    for v, s in zip(yt, tick_labels(yt)):
        w, drop = _text_w(s, 10), 14 if corner and v == 0 else 3
        if ax > xmin and not f.oy + 6 < Y(v) < f.oy + f.ph - 6:  # the frame would run through it
            continue
        text(f, X(ax) - 6, Y(v) + drop, s, 10, "muted", "end")
        taken.append((X(ax) - 6 - w, Y(v) + drop - 9, X(ax) - 6, Y(v) + drop + 2))
    text(f, f.ox + f.pw - 8, Y(ay) - 6, "x", 11, "muted", "end")
    text(f, X(ax) + 8, f.oy + 14, "y", 11, "muted")
    return taken + [(f.ox + f.pw - 18, Y(ay) - 16, f.ox + f.pw - 6, Y(ay) - 3), (X(ax) + 6, f.oy + 4, X(ax) + 18, f.oy + 17)]


def _math_draw(f, c, X, Y, box, samples):
    """Draw one curve. Returns its lines inside the window, empty when none of it is there."""
    xmin, xmax, ymin, ymax = box
    kind, col = c["kind"], c["col"]

    def stroke(pts, w=1.8):
        draw(f, " ".join(("L" if i else "M") + f"{X(a):.1f},{Y(b):.1f}" for i, (a, b) in enumerate(pts)), col, w,
             extra=' stroke-linejoin="round" stroke-linecap="round"' + (' stroke-dasharray="6 4"' if c.get("op") in ("<", ">") else ""))
    if kind == "point":
        inside = xmin <= c["x"] <= xmax and ymin <= c["y"] <= ymax
        if inside:
            dot(f, X(c["x"]), Y(c["y"]), 3.4, col, c["focal"])
        return [[(c["x"], c["y"])]] if inside else []
    if kind in ("implicit", "region"):
        lines, filled = _math_march(c["diff"], *box), []
        if kind == "region":
            low, open_ = c["op"][0] == "<", len(c["op"]) == 1

            def inside(x, y):
                v = _math_field(c["diff"], x, y)
                return v is not None and (v < 0 if low else v > 0) or (v == 0 and not open_)
            filled = _math_runs(inside, *box)
            for x0, y0, x1, y1 in filled:
                rect(f, X(x0), Y(y1), X(x1) - X(x0), Y(y0) - Y(y1), col, extra=' fill-opacity="0.2"')
        for ln in lines:
            stroke(ln)
        return lines or filled
    _math_trace(c, box, samples)
    pieces = [p for ln in c["lines"] for p in _math_clip_chain(ln, box)]
    if kind == "ineq":
        edge = ymin if c["op"][0] == "<" else ymax
        for ln in c["lines"]:  # clamp to the window, so the shade reaches its edge where the curve is outside
            pts = [(a, min(max(b, ymin), ymax)) for a, b in ln]
            pts += [(ln[-1][0], edge), (ln[0][0], edge)]
            draw(f, " ".join(("L" if i else "M") + f"{X(a):.1f},{Y(b):.1f}" for i, (a, b) in enumerate(pts)) + " Z", fill=col, extra=' fill-opacity="0.16"')
    for p in pieces:
        stroke(p)
    return pieces or (c["lines"] if kind == "ineq" else [])


def _math_equal(xmin, xmax, ymin, ymax, pw, ph):
    dx, dy = xmax - xmin, ymax - ymin
    if dx <= 0 or dy <= 0 or pw <= 0 or ph <= 0:
        return xmin, xmax, ymin, ymax
    data, pix = dx / dy, pw / ph
    if abs(data - pix) <= 0.02 * pix:
        return xmin, xmax, ymin, ymax
    if data > pix:
        need = dx / pix
        mid = (ymin + ymax) / 2
        return xmin, xmax, mid - need / 2, mid + need / 2
    need = dy * pix
    mid = (xmin + xmax) / 2
    return mid - need / 2, mid + need / 2, ymin, ymax


def _math_label(curve):
    return str(curve.get("name") or curve.get("expr") or "f").replace("{", "(").replace("}", ")")


def _math_tag(f, pts, label, col, taken):
    """Write a curve's name near its end, walking back along it until the name sits clear.
    Returns whether there was room."""
    s = fit(f, label, 180, 11)
    w, spot = _text_w(s, 11), None
    for k in range(len(pts) - 1, -1, -max(1, len(pts) // 24)):
        x, y = pts[k]
        end = x > f.ox + f.pw - w - 14
        tx = x - 6 if end else x + 6
        for ty in (y - 6, y + 16):
            b = (tx - w if end else tx, ty - 9, tx if end else tx + w, ty + 3)
            if b[1] >= f.oy and b[3] <= f.oy + f.ph and b[0] >= f.ox and not any(
                    b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3] for o in taken):
                spot = spot or (tx, ty, "end" if end else "start", b)
    if spot:
        taken.append(spot[3])
        text(f, *spot[:2], s, 11, col, spot[2])
    return bool(spot)

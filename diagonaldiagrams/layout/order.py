"""The order of each layer: few crossings, groups kept whole.

A layer holds nodes, dummies (the points where a long arrow passes a layer) and, for each group that
spans the layer, a left and a right border item with the group's contents between them. Sorting is
done per level of the group tree, so a group's members stay contiguous, and sibling groups keep one
order in every layer, so frames never cross. Within a level, items sort by the barycenter of their
neighbors in the layer just fixed; a node's `lane` or `order` hint is kept as a relative order.

order() runs down and up sweeps, then transposes neighbors that cross less swapped, and keeps the
best layering seen (ties keep the earlier one, so the spec's own order wins when it is as good).
Most of a big figure's time goes here, so it works on numbered items (_Sorter), not the Layering's.
"""
from bisect import bisect_right


class Layering:
    """Items in layers, with what sorting needs to know about them.

    layers: [[item]] in order. kind: item -> "node" | "dummy" | "left" | "right" (group borders) |
    "port". owner: item -> the group it sits in (None at the top level); a border's owner is its group.
    up, down: item -> neighbor items one layer up or down (repeats allowed: one per arrow).
    hint: item -> sort key that must stay increasing among items of one level (lane, order).
    parent: group -> parent group or None. rank: group -> its place among its siblings.
    attach: port item -> the node it sits beside, where a back edge leaves or arrives: a port sorts
    with its node, on the side its neighbors pull it to.
    """
    __slots__ = ("layers", "kind", "owner", "parent", "up", "down", "hint", "rank", "layer_of", "attach")

    def __init__(self):
        self.layers, self.kind, self.owner, self.parent, self.up, self.down = [], {}, {}, {}, {}, {}
        self.hint, self.rank, self.layer_of, self.attach = {}, {}, {}, {}

    def add(self, item, layer, kind, owner=None):
        while len(self.layers) <= layer:
            self.layers.append([])
        self.layers[layer].append(item)
        self.kind[item], self.owner[item], self.layer_of[item] = kind, owner, layer
        self.up.setdefault(item, [])
        self.down.setdefault(item, [])

    def link(self, a, b):
        """An arrow segment from a (one layer up) to b."""
        self.down[a].append(b)
        self.up[b].append(a)


def order(L, start=None, iterations=24, patience=4):
    """Orders L.layers in place for few crossings. start: item -> a number each layer is first sorted
    by. Returns the crossing count."""
    s = _Sorter(L)
    if start:
        own, at = [[i] for i in range(len(s.names))], [start.get(it) for it in s.names]
        for r in range(len(s.layers)):
            s.sort(r, own, at)
    count = s.run(iterations, patience) if len(s.layers) > 1 else 0
    L.layers = [[s.names[i] for i in layer] for layer in s.layers]
    return count


def crossings(L):
    return _Sorter(L).crossings()


class _Sorter:
    """A Layering's items as numbers, so what is known of each is a list to index. at: each item's
    place in its layer, kept true by every change (put, transpose). level: the groups' items a
    transpose may swap, by group; -1 for the rest (borders, hinted items, ports and their nodes).
    held: port -> True to keep it left of its node, False right (set by flip_ports)."""

    def __init__(self, L):
        self.names = list(L.kind)
        num = {it: i for i, it in enumerate(self.names)}
        self.parent, self.rank = L.parent, L.rank
        self.kind = [L.kind[it] for it in self.names]
        self.owner = [L.owner[it] for it in self.names]
        self.layer_of = [L.layer_of[it] for it in self.names]
        self.up = [[num[x] for x in L.up[it]] for it in self.names]
        self.down = [[num[x] for x in L.down[it]] for it in self.names]
        self.hint = [L.hint.get(it) for it in self.names]
        self.attach = {num[p]: num[it] for p, it in L.attach.items()}
        self.ports = {}
        for p, it in self.attach.items():
            self.ports.setdefault(it, []).append(p)
        self.border = {(self.owner[i], self.layer_of[i], k): i for i, k in enumerate(self.kind) if k in ("left", "right")}
        self.framed = {r for _, r, _ in self.border}  # the layers a group spans
        groups = {g: k for k, g in enumerate(dict.fromkeys(self.owner))}
        self.level = [groups[self.owner[i]] if k in ("node", "dummy") and self.hint[i] is None and i not in self.ports else -1
                      for i, k in enumerate(self.kind)]
        self.held, self.calm, self.gaps = {}, {}, {}
        self.at = [0] * len(self.names)
        self.layers = [None] * len(L.layers)
        for r, layer in enumerate(L.layers):
            self.put(r, [num[it] for it in layer])

    def put(self, r, layer):
        self.layers[r] = layer
        at = self.at
        for k, i in enumerate(layer):
            at[i] = k

    def restore(self, layers):
        for r, layer in enumerate(layers):
            self.put(r, list(layer))

    def gap(self, r):
        """Crossings between layers r and r + 1: inversions among the segments, read in upper order.
        Counted again only when one of the two changed."""
        upper, lower = self.layers[r], self.layers[r + 1]
        was = self.gaps.get(r)
        if was and was[0] == upper and was[1] == lower:
            return was[2]
        at, down, seen, total = self.at, self.down, [], 0
        for u in upper:
            ends = [at[w] for w in down[u]]
            if len(ends) > 1:
                ends.sort()
            for p in ends:
                k = bisect_right(seen, p)
                total += len(seen) - k
                seen.insert(k, p)
        self.gaps[r] = (list(upper), list(lower), total)
        return total

    def crossings(self):
        return sum(self.gap(r) for r in range(len(self.layers) - 1))

    def run(self, iterations, patience):
        layers = range(len(self.layers))
        for r in layers:  # hinted items start in hint order: a start that crosses nothing skips the sweeps
            self.hint_start(r)
        best, best_c, stale = [list(x) for x in self.layers], self.crossings(), 0
        for i in range(iterations):
            if best_c == 0:
                break
            self.sweep(i % 2 == 0, 0, len(self.layers) - 1)
            for _ in range(4):
                if not any([self.transpose(r) for r in layers]):  # a list: every layer, each time
                    break
            c = self.crossings()
            if c < best_c:
                best, best_c, stale = [list(x) for x in self.layers], c, 0
            else:
                stale += 1
                if stale >= patience:
                    break
        self.restore(best)
        return self.flip_ports(best_c) if best_c and self.attach else best_c

    def sweep(self, downward, lo, hi):
        """Sorts each layer from lo to hi by the one above it, or from hi to lo by the one below."""
        if downward:
            for r in range(lo + 1, hi + 1):
                self.sort(r, self.up, self.at)
        else:
            for r in range(hi - 1, lo - 1, -1):
                self.sort(r, self.down, self.at)

    def contents(self, layer):
        """group -> its direct contents in this layer in their order, plus the top level under None:
        an item's number, or a group's left border. Ports are left out: they sort with their node."""
        kids = {None: []}
        for i in layer:
            k, g = self.kind[i], self.owner[i]
            if k == "left":
                kids.setdefault(g, [])
                kids.setdefault(self.parent.get(g), []).append(i)
            elif k != "right" and k != "port":
                kids.setdefault(g, []).append(i)
        return kids

    def bordered(self, g, r, items):
        return items if g is None else [self.border[(g, r, "left")], *items, self.border[(g, r, "right")]]

    def sort(self, r, nbrs, val):
        """Sorts layer r by the barycenter of each item's neighbors (nbrs: up or down): the mean of
        their val, which is their place."""
        layer = self.layers[r]
        if len(layer) < 2:
            return
        kids = self.contents(layer) if r in self.framed else {None: [i for i in layer if i not in self.attach]}
        self.put(r, self.level_sorted(None, r, kids, nbrs, val)[0])

    def level_sorted(self, g, r, kids, nbrs, val):
        """(ordered items of group g with its borders, barycenter sum, neighbor count, least hint)."""
        kind, hint, ports, at = self.kind, self.hint, self.ports, self.at
        entries, frames, hinted, total, count = [], 0, False, 0.0, 0
        for i in kids[g]:
            if kind[i] == "left":
                items, s, n, h = self.level_sorted(self.owner[i], r, kids, nbrs, val)
                entries.append([s / n if n else None, items, h, i])
                frames += 1
            else:
                vals, h = [val[n] for n in nbrs[i]], hint[i]
                if i in ports:
                    items, vals = self.with_ports(i, r, vals, nbrs, val)
                else:
                    items = (i,)
                s, n = float(sum(vals)), len(vals)
                entries.append([s / n if n else None, items, h, i])
            hinted = hinted or h is not None
            total += s
            count += n
        least = min((e[2] for e in entries if e[2] is not None), default=None) if hinted else None
        if len(entries) > 1:
            if frames > 1:  # sibling frames keep their rank order, which their hints could contradict
                for e in entries:
                    if kind[e[3]] == "left":
                        e[2] = None
            chains = []  # what must stay increasing: sibling frames by rank, hinted items by hint
            if frames:
                chains.append(lambda e: self.rank.get(self.owner[e[3]]) if kind[e[3]] == "left" else None)
            if hinted:
                chains.append(lambda e: e[2])
            for key in chains:  # their barycenters are made to increase, so the sort can't swap them
                last = None
                for e in sorted((e for e in entries if key(e) is not None), key=key):
                    if e[0] is None:
                        e[0] = float(at[e[3]]) if last is None else max(float(at[e[3]]), last + 1e-6)
                    if last is not None and e[0] <= last:
                        e[0] = last + 1e-6
                    last = e[0]
            out = sorted((e for e in entries if e[0] is not None), key=_first)
            if len(out) < len(entries):  # an item with no neighbors keeps its place among its level
                for k, e in enumerate(entries):
                    if e[0] is None:
                        out.insert(min(k, len(out)), e)
            for key in chains:  # and are put in order again where such an item came between
                idx = [k for k, e in enumerate(out) if key(e) is not None]
                for k, e in zip(idx, sorted((out[k] for k in idx), key=lambda e: (key(e), at[e[3]]))):
                    out[k] = e
            entries = out
        return self.bordered(g, r, [i for e in entries for i in e[1]]), total, count, least

    def with_ports(self, i, r, vals, nbrs, val):
        """A node with its ports beside it, each on the side its neighbors lie, the furthest
        outermost; and the values the node sorts by: its neighbors', or with none its ports'."""
        at, mine = self.at, sum(vals) / len(vals) if vals else None
        outer = at[i] < len(self.layers[r]) / 2.0  # a tie goes to the outside of the layer
        left, right = [], []
        for p in sorted(self.ports[i], key=at.__getitem__):
            ps = [val[n] for n in nbrs[p]]
            b = sum(ps) / len(ps) if ps else None
            if p in self.held:
                side_left = self.held[p]
            elif b is None:
                side_left = at[p] < at[i]
            elif mine is None or abs(b - mine) < 1e-9:
                side_left = outer
            else:
                side_left = b < mine
            (left if side_left else right).append((b if b is not None else at[p], self.names[p], p))
        left.sort()
        right.sort()
        return [p for *_, p in left] + [i] + [p for *_, p in right], vals or [b for b, *_ in left + right]

    def hint_start(self, r):
        """Layer r with its hinted items in hint order, frames kept whole. At each level of the frame
        tree the entries that carry a hint (an item its own, a lone frame the least of its items')
        trade places until their hints increase; the others keep theirs. Ports stay beside their nodes."""
        layer = self.layers[r]
        if all(self.hint[i] is None for i in layer):
            return
        kids, at = self.contents(layer), self.at

        def build(g):
            entries, frames = [], []
            for i in kids[g]:
                if self.kind[i] == "left":
                    frames.append(len(entries))
                    entries.append(build(self.owner[i]))
                else:
                    entries.append((sorted([i, *self.ports.get(i, ())], key=at.__getitem__), self.hint[i]))
            if len(frames) > 1:  # sibling frames keep their own order; hints place a lone frame only
                for k in frames:
                    entries[k] = (entries[k][0], None)
            idx = [k for k, (_, h) in enumerate(entries) if h is not None]
            for k, e in zip(idx, sorted((entries[k] for k in idx), key=lambda e: e[1])):
                entries[k] = e
            return (self.bordered(g, r, [i for items, _ in entries for i in items]),
                    min((h for _, h in entries if h is not None), default=None))
        self.put(r, build(None)[0])

    def transpose(self, r):
        """Swaps neighbors in layer r (same level, both free to move) when that crosses less. A layer
        that had nothing to swap has nothing still while it and the layers beside it stay as they were."""
        layer = self.layers[r]
        beside = self.layers[r - 1] if r else None, self.layers[r + 1] if r + 1 < len(self.layers) else None
        was = self.calm.get(r)
        if was and was[0] == layer and was[1] == beside:
            return False
        level, up, down, at = self.level, self.up, self.down, self.at
        improved, ends = False, None
        a = layer[0]
        for k in range(1, len(layer)):
            b = layer[k]
            if level[a] < 0 or level[a] != level[b]:
                a, ends = b, None
                continue
            if ends is None:
                ends = [at[x] for x in up[a]], [at[x] for x in down[a]]
            other = [at[x] for x in up[b]], [at[x] for x in down[b]]
            gain = 0  # crossings with a before b, less those with b before a
            for pa, pb in zip(ends, other):
                for x in pa:
                    for y in pb:
                        gain += (x > y) - (x < y)
            if gain > 0:
                layer[k - 1], layer[k] = b, a
                at[a], at[b] = k, k - 1
                improved = True
            else:
                a, ends = b, other
        if not improved:
            self.calm[r] = list(layer), tuple(x and list(x) for x in beside)
        return improved

    def flip_ports(self, best_c, most=30):
        """A port on one side of its node, with the arrow's dummies following, can cross less than the
        sweeps found: try each port on the other side, re-sweep briefly, keep what crosses less."""
        chains = {}  # an arrow's id -> its ports and dummies
        for i, it in enumerate(self.names):
            if self.kind[i] in ("port", "dummy"):
                chains.setdefault(it[1], []).append(i)
        for p in list(self.attach)[:most]:
            if best_c == 0:
                break
            mine = chains[self.names[p][1]]
            at_layers = [self.layer_of[i] for i in mine]
            lo, hi = min(at_layers), max(at_layers)
            near = range(max(0, lo - 1), min(len(self.layers) - 1, hi + 1))
            if not self.crosses(set(mine), near):  # no side can do better
                continue
            saved, was = [list(x) for x in self.layers], sum(self.gap(r) for r in near)
            r, nid = self.layer_of[p], self.attach[p]
            layer = [i for i in self.layers[r] if i != p]
            self.held[p] = self.at[p] > self.at[nid]
            layer.insert(layer.index(nid) + (not self.held[p]), p)
            self.put(r, layer)
            for i in range(4):
                self.sweep(i % 2 == 0, lo, hi)
                for _ in range(2):
                    if not any([self.transpose(r) for r in range(lo, hi + 1)]):
                        break
            c = best_c - was + sum(self.gap(r) for r in near)
            if c < best_c:
                best_c = c
            else:
                self.restore(saved)
                del self.held[p]
        return best_c

    def crosses(self, mine, gaps):
        """Whether any segment of an arrow (its ports and dummies, mine) crosses another arrow's."""
        at = self.at
        for r in gaps:
            segs = [(at[u], at[w], u in mine or w in mine) for u in self.layers[r] for w in self.down[u]]
            others = [s for s in segs if not s[2]]
            if any((a[0] - b[0]) * (a[1] - b[1]) < 0 for a in segs if a[2] for b in others):
                return True
        return False


def _first(e):
    return e[0]

"""Edge label placement.

Finds the first clear spot along an edge's route where the paper-colored label pill clears
boxes, group frames, canvas borders and already-placed labels (hard obstacles), while minimizing
crossings with other arrow segments (soft obstacles).
"""


def pill_width(text):
    return max(40, int(len(text) * 6.4 + 12))


GAP = 4  # between an arrow and its label's pill, where the label hugs its arrow (flow, arch, schema, seq)


def label_box(mx, ay, text, vertical=False, flip=False, w=None, gap=8):
    """The label's pill as (x0, y0, x1, y1), gap away from the arrow; w, when given, is its width (the
    layout knows widths, not texts)."""
    w = pill_width(text) if w is None else w
    if vertical:
        x0 = mx - gap - w if flip else mx + gap
        return (x0, ay - 9, x0 + w, ay + 7)
    y0 = ay + gap if flip else ay - gap - 16
    return (mx - w / 2, y0, mx + w / 2, y0 + 16)


def longest_segment(pts, frames=()):
    """A label's first spot: the middle of the longest stretch of the route that no frame border
    crosses, and whether that stretch runs up and down."""
    if not pts:
        return 0.0, 0.0, False
    best, mx, my, vert = -1.0, pts[0][0], pts[0][1], False
    for (px, py), (qx, qy) in zip(pts, pts[1:]):
        v = abs(qy - py) > abs(qx - px)
        a, b = (py, qy) if v else (px, qx)
        lo, hi = min(a, b), max(a, b)
        cuts = [lo, hi]
        for x0, y0, x1, y1 in frames:  # where the segment crosses a frame's border
            if v and x0 < px < x1:
                cuts += [y for y in (y0, y1) if lo < y < hi]
            elif not v and y0 < py < y1:
                cuts += [x for x in (x0, x1) if lo < x < hi]
        cuts.sort()
        for c0, c1 in zip(cuts, cuts[1:]):
            if c1 - c0 > best:
                best = c1 - c0
                m = (c0 + c1) / 2.0
                mx, my, vert = (px, m, True) if v else (m, py, False)
    return mx, my, vert


def first_spot(pts, frames=(), tooth=False):
    """A label's first spot. An arrow down a comb's lane (layered.Route.tooth) runs beside the other
    lanes until its last sideways run turns it in to its box: the middle of that run, so the label
    sits by its own line. Any other arrow, or one with no such run: longest_segment's."""
    if tooth and len(pts) >= 3:
        (px, py), (qx, qy) = pts[-3], pts[-2]
        if abs(qx - px) > abs(qy - py):
            return (px + qx) / 2.0, py, False
    return longest_segment(pts, frames)


def place_label(mx, my, vertical, text, pts, avoid, soft=(), w=None, gap=8, rivals=()):
    """The first spot along the route where the label's pill clears everything. Tries the
    default, then each segment's middle and either side of it, then the rest of each segment, on
    both sides and both orientations. If none is clear: the fewest hard obstacles (a box or a
    label), then the fewest soft ones (other arrows), then the fewest rivals: the other arrows'
    segments, which a label this near would seem to belong to.
    w: the pill's width, in place of measuring text; gap: between the arrow and the pill."""
    def spots():
        yield mx, my, vertical, False
        yield mx, my, vertical, True
        for at in (0.5, 0.3, 0.7, 0.4, 0.6, 0.16, 0.84):
            for (px, py), (qx, qy) in zip(pts or [], (pts or [])[1:]):
                seg_v = abs(qy - py) > abs(qx - px)
                for v in (seg_v, not seg_v):
                    for flip in (False, True):
                        yield px + (qx - px) * at, py + (qy - py) * at, v, flip

    def hits(b, boxes, tol=2):
        return sum(1 for a in boxes if b[0] < a[2] + tol and a[0] - tol < b[2] and b[1] < a[3] + tol and a[1] - tol < b[3])

    w = pill_width(text) if w is None else w
    far = w + 2 * gap + 20  # every spot is on the route, so its pill is within this of it
    xs, ys = [mx] + [p[0] for p in pts or ()], [my] + [p[1] for p in pts or ()]
    x0, y0, x1, y1 = min(xs) - far, min(ys) - far, max(xs) + far, max(ys) + far
    avoid, soft, rivals = ([a for a in boxes if x0 < a[2] and a[0] < x1 and y0 < a[3] and a[1] < y1] for boxes in (avoid, soft, rivals))
    best = None
    for c in spots():
        b = label_box(c[0], c[1], text, c[2], c[3], w, gap)
        blocked = hits(b, avoid)
        if best and blocked > best[0][0]:
            continue
        cost = (blocked, hits(b, soft), hits(b, rivals, gap + 2))
        if cost == (0, 0, 0):
            return c
        if best is None or cost < best[0]:
            best = (cost, c)
    return best[1]

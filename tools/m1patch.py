#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Token-preserving patcher for the compressed segments of the YI M1 firmware.

Why not simply recompress?  One published attempt recompressed the whole
.rodata stream with a generic LZSS encoder and the camera never booted again.
The unpacker is a hardware block without public documentation, so the only
streams known to work are the ones the vendor's encoder produced.  This module
therefore keeps every official token that is not touched by an edit and
re-encodes only the smallest possible window around each edit, with tokens
that stay inside the parameter space observed in the official streams:

  * match distance 3..4077 (never 1, 2 or > 4077)
  * a match never reads a slot that has not been written yet
  * a match closer than 64 bytes only with a (distance, length) pair that the
    three official streams of 3.2-cn contain (941 of 976 possible pairs do)
  * the compressed stream keeps its exact length, the group alignment at the
    end and the tail bytes, so .secinfo does not have to change

How an edit works
  1. decode, apply the edits to the raw bytes -> target
  2. every token whose output range touches a changed byte becomes "open";
     so does every later match that would copy a changed byte into a place
     where the byte must not change (found by re-simulation)
  3. open tokens are merged into windows; each window is re-encoded by an
     exact shortest-path search over literals and allowed matches
  4. the size difference is balanced exactly: the official encoder is greedy,
     so an optimal parse of a neighbouring stretch saves a few dozen bytes,
     and splitting matches takes up whatever is left over (see balance())
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m1codec as mc  # noqa: E402

MIN_D, MAX_D = 3, 4077
NEAR = 64
_NEAR_PAIRS = None


class PatchError(Exception):
    pass


def near_pairs():
    """(distance, length) pairs with distance < NEAR seen in any official
    stream.  All three are unpacked by the same hardware block."""
    global _NEAR_PAIRS
    if _NEAR_PAIRS is None:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "official", "firmware_3.2-cn.bin"), "rb") as f:
            data = f.read()
        if mc.sha256(data) != mc.OFFICIAL_SHA256:
            raise PatchError("official file has the wrong hash")
        fw = mc.Firmware(data)
        s = set()
        for n in mc.STREAMS:
            p = 0
            for t in mc.parse(fw.stream(n))[0]:
                if t < 0x10000:
                    p += 1
                    continue
                ln = mc.token_len(t)
                d = mc.token_dist(t, p)
                if d < NEAR:
                    s.add((d, ln))
                p += ln
        _NEAR_PAIRS = frozenset(s)
    return _NEAR_PAIRS


def allowed(d, ln, near):
    return MIN_D <= d <= MAX_D and 3 <= ln <= 18 and (d >= NEAR or (d, ln) in near)


class Stream:
    """One compressed segment, held as tokens plus their output positions."""

    def __init__(self, name, blob):
        self.name = name
        self.blob = bytes(blob)
        self.toks, self.tail = mc.parse(self.blob)
        if mc.serialise(self.toks, self.tail) != self.blob:
            raise PatchError("round trip failed for " + name)
        self.raw = mc.decode(self.toks)
        self.size = mc.STREAMS[name]["size"]
        self.va = mc.STREAMS[name]["va"]
        self.official = list(self.toks)
        self.overlaps = near_pairs()

    def bits(self, toks=None):
        """Stream cost in bits: literal 9, match 17."""
        return sum(9 if t < 0x10000 else 17 for t in (self.toks if toks is None else toks))


def positions(toks):
    out = [0] * (len(toks) + 1)
    p = 0
    for i, t in enumerate(toks):
        out[i] = p
        p += 1 if t < 0x10000 else (t >> 8 & 0x0F) + 3
    out[len(toks)] = p
    return out


# ------------------------------------------------------------- match finding
def candidates(target, p, end, overlaps, maxlen=18):
    """All usable matches at output position p as {length: shortest distance}.
    Matches may not run past `end`."""
    best = {}
    lim = min(maxlen, end - p)
    if lim < 3:
        return best
    lo = max(0, p - MAX_D)
    key = target[p:p + 3]
    q = target.rfind(key, lo, p - MIN_D + 3)
    while q >= 0:
        d = p - q
        n = 3
        while n < lim and target[q + n] == target[p + n]:
            n += 1
        for ln in range(n, 2, -1):
            if ln not in best and allowed(d, ln, overlaps):
                best[ln] = d
        if lim in best:
            break
        q = target.rfind(key, lo, q + 2)
    return best


def make(p, d, ln):
    return mc.make_match((mc.START + p - d) & 0xFFF, ln)


def encode_window(target, a, b, overlaps, official):
    """Cheapest token list that produces target[a:b].  Dynamic programming on
    bits.  `official` maps output positions to the vendor's tokens: whenever
    the vendor's token is as cheap as the best alternative, it stays.  Other
    matches use the shortest possible distance."""
    n = b - a
    INF = 1 << 60
    cost = [INF] * (n + 1)
    step = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        p = a + i
        c = 9 + cost[i + 1]
        s = target[p]
        t = official.get(p)
        if t is not None and t >= 0x10000:
            ln, d = mc.token_len(t), mc.token_dist(t, p)
            if i + ln <= n and all(target[p + k - d] == target[p + k] for k in range(ln)):
                v = 17 + cost[i + ln]
                if v <= c:
                    c, s = v, t
        for ln, d in candidates(target, p, b, overlaps).items():
            v = 17 + cost[i + ln]
            if v < c:
                c, s = v, make(p, d, ln)
        cost[i], step[i] = c, s
    out = []
    i = 0
    while i < n:
        t = step[i]
        out.append(t)
        i += mc.token_len(t)
    return out, cost[0]


# --------------------------------------------------------------------- patch
def patch_one(st, edits):
    """One group of nearby edits, balanced next to it.  edits: list of
    (raw_offset, new_bytes).  Returns (blob, report)."""
    target = bytearray(st.raw)
    changed = bytearray(len(target))
    for off, nb in edits:
        if off < 0 or off + len(nb) > st.size:
            raise PatchError("edit outside segment: %#x" % off)
        for k, v in enumerate(nb):
            if target[off + k] != v:
                changed[off + k] = 1
            target[off + k] = v
    target = bytes(target)
    toks = st.official
    pos = positions(toks)
    n = len(toks)

    # A token can stay if it still yields the target bytes when everything
    # before it is already the target.  Literals: same value.  Matches: the
    # source (in target) equals the destination (in target).
    first = min((o for o, _ in edits), default=0)
    keep = bytearray(b"\1") * n
    import bisect
    i0 = max(0, bisect.bisect_right(pos, first) - 1)
    last = max((o + len(b) for o, b in edits), default=0)
    # any match that starts within MAX_D+18 of the last edited byte can read it
    i1 = min(n, bisect.bisect_left(pos, last + 4096 + 18) + 1)
    for i in range(i0, i1):
        t = toks[i]
        p = pos[i]
        if t < 0x10000:
            if target[p] != t:
                keep[i] = 0
        else:
            ln = (t >> 8 & 0x0F) + 3
            d = mc.token_dist(t, p)
            if d >= ln:
                if target[p - d:p - d + ln] != target[p:p + ln]:
                    keep[i] = 0
            else:
                for k in range(ln):
                    if target[p + k - d] != target[p + k]:
                        keep[i] = 0
                        break
    opened = [i for i in range(i0, i1) if not keep[i]]
    if not opened:
        return st.blob, dict(windows=[], delta_bits=0, note="no change")

    # merge neighbours that are close together into windows
    wins = []
    for i in opened:
        if wins and i - wins[-1][1] <= 2:
            wins[-1][1] = i + 1
        else:
            wins.append([i, i + 1])

    base_bits = st.bits()
    out, rep, note = balance(st, target, toks, pos, wins)
    blob = mc.serialise(out, st.tail)
    if len(blob) != len(st.blob):
        raise PatchError("length changed: %d -> %d" % (len(st.blob), len(blob)))
    verify(st, blob, target)
    return blob, dict(windows=rep, note=note,
                      delta_bits=st.bits(out) - base_bits)


def patch(st, edits, gap=6000, verbose=False):
    """All edits.  Edits further apart than `gap` raw bytes are handled as
    separate groups, so the stream between two groups stays byte-identical to
    the official one.  Returns (blob, [report per group])."""
    edits = sorted((o, bytes(b)) for o, b in edits)
    groups = []
    for o, b in edits:
        if groups and o - (groups[-1][-1][0] + len(groups[-1][-1][1])) <= gap:
            groups[-1].append((o, b))
        else:
            groups.append([(o, b)])
    want = bytearray(st.raw)
    for o, b in edits:
        want[o:o + len(b)] = b
    cur, reports = st, []
    for g in groups:
        blob, rep = patch_one(cur, g)
        rep["edits"] = [(o, len(b)) for o, b in g]
        reports.append(rep)
        nxt = Stream.__new__(Stream)
        nxt.name, nxt.blob, nxt.size, nxt.va = st.name, blob, st.size, st.va
        nxt.toks, nxt.tail = mc.parse(blob)
        nxt.raw = mc.decode(nxt.toks)
        nxt.official = list(nxt.toks)
        nxt.overlaps = st.overlaps
        cur = nxt
        if verbose:
            print("  group at %#x (%d edits): %s" % (g[0][0], len(g), rep.get("note")))
    if len(cur.blob) != len(st.blob) or cur.tail != st.tail:
        raise PatchError("stream length or tail changed")
    verify(st, cur.blob, bytes(want))
    return cur.blob, reports


def counts(toks):
    m = sum(1 for t in toks if t >= 0x10000)
    return len(toks), m


def feasible(t, m):
    """Can x*(+1,0) + y*(+1,+1) + z*(+2,-1) give (t, m) with x, y, z >= 0 ?"""
    y, z = max(m, 0), max(-m, 0)
    x = t - y - 2 * z
    return (x, y, z) if x >= 0 else None


def balance(st, target, toks, pos, wins, chunk=400):
    """Re-encode the edit windows and, if they grew, as many extra windows as
    needed so that the stream ends at exactly the same byte and bit position.

    With T tokens and M matches a stream has T/8 + T + M bytes.  The official
    encoder is greedy, so a shortest-path encoding of an ordinary stretch saves
    100-700 bits per 1500 tokens; that pays for the edit.  Three harmless moves
    then take up the rest exactly:
      a) match(L) -> match(L-1) + literal     T+1
      b) match(L) -> match(3) + match(L-3)    T+1, M+1
      c) match(3) -> three literals           T+2, M-1
    A token count that differs by -8k together with +9k matches keeps the
    length as well (k flag bytes fewer, k body bytes more)."""
    n = len(toks)

    def encode(a, b):
        return encode_window(target, pos[a], pos[b], st.overlaps, {pos[i]: toks[i] for i in range(a, b)})

    segs = []                                     # [a, b, new tokens]
    for a, b in wins:
        e, _ = encode(a, b)
        segs.append([a, b, e])

    def totals():
        dT = dM = 0
        for a, b, e in segs:
            t0, m0 = counts(toks[a:b])
            t1, m1 = counts(e)
            dT += t1 - t0
            dM += m1 - m0
        return dT, dM

    def solve():
        dT, dM = totals()
        best = None
        for k in range(-40, 41):
            t, m = -8 * k - dT, 9 * k - dM
            f = feasible(t, m)
            if f and (best is None or sum(f) < sum(best)):
                best = f
        return best

    extra = 0
    right = segs[-1][1]
    left = segs[0][0]
    side = 0
    while True:
        plan = solve()
        if plan is not None:
            done = expand(st, target, pos, segs, plan)
            if done is not None:
                segs = done
                break
        # take another stretch next to the edits, alternating right and left
        used = sorted((a, b) for a, b, _ in segs)
        got = False
        for _ in range(4000):
            side ^= 1
            if side:
                a, b = right, min(n - 16, right + chunk)
                right = b
            else:
                a, b = max(16, left - chunk), left
                left = a
            if b - a < 16:
                if right >= n - 16 and left <= 16:
                    break
                continue
            e, c = encode(a, b)
            if st.bits(toks[a:b]) - c >= 40:
                segs.append([a, b, e])
                segs.sort(key=lambda x: x[0])
                extra += 1
                got = True
                break
        if not got:
            raise PatchError("cannot balance the stream length")
    out, rep, li = [], [], 0
    for a, b, e in segs:
        out += toks[li:a]
        rep.append((a, b, pos[a], pos[b], st.bits(toks[a:b]), st.bits(e)))
        out += e
        li = b
    out += toks[li:]
    dT, dM = len(out) - n, counts(out)[1] - counts(toks)[1]
    if (dT % 8, dT + dM + dT // 8) != (0, 0):
        raise PatchError("balance bookkeeping %d %d" % (dT, dM))
    return out, rep, "%d edit + %d balance windows, dT %+d dM %+d" % (len(wins), extra, dT, dM)


def expand(st, target, pos, segs, plan):
    """Apply the plan (x, y, z) of growing moves to the re-encoded windows."""
    x, y, z = plan
    out = []
    # balance windows and edit windows are both fine; go from the largest
    for a, b, e in segs:
        ne = []
        p = pos[a]
        for t in e:
            if t < 0x10000:
                ne.append(t)
                p += 1
                continue
            ln, d = mc.token_len(t), mc.token_dist(t, p)
            ok = lambda L: allowed(d, L, st.overlaps)
            if z and ln == 3:
                ne += list(target[p:p + 3])
                z -= 1
            elif y and ln >= 6 and ok(3) and ok(ln - 3):
                ne += [make(p, d, 3), make(p + 3, d, ln - 3)]
                y -= 1
            elif x and ln >= 4:
                # up to the whole tail of the match may become literals
                cut = min(x, ln - 3)
                while cut and not ok(ln - cut):
                    cut -= 1
                if cut:
                    ne.append(make(p, d, ln - cut))
                    ne += list(target[p + ln - cut:p + ln])
                    x -= cut
                else:
                    ne.append(t)
            else:
                ne.append(t)
            p += ln
        if p != pos[b]:
            raise PatchError("expand bookkeeping")
        out.append([a, b, ne])
    return None if (x or y or z) else out


# -------------------------------------------------------------------- verify
def verify(st, blob, target):
    """Independent checks on the finished stream."""
    toks, tail = mc.parse(blob)
    if tail != st.tail:
        raise PatchError("tail changed")
    raw = mc.decode(toks)                      # raises on unwritten slots
    if raw[:st.size] != target[:st.size] or len(raw) != len(st.raw):
        raise PatchError("decoded data differ from the target")
    p = 0
    for t in toks:
        if t >= 0x10000:
            ln = mc.token_len(t)
            d = mc.token_dist(t, p)
            if not allowed(d, ln, st.overlaps):
                raise PatchError("match (distance %d, length %d) at %#x has no precedent" % (d, ln, p))
            p += ln
        else:
            p += 1
    return True

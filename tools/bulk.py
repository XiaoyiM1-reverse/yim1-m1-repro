#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Replace a LARGE stretch (kilobytes to megabytes) of a compressed segment of the YI M1 firmware.

m1patch.py re-encodes with a shortest-path search and then looks for neighbouring stretches to balance the length.
That is right for small edits but slow and wasteful for a 100 KB block.  This module uses the budget idea instead:

  * The stream must keep its exact length, so the new block has to cost exactly as many bits as the official tokens
    of the same stretch (literal 9 bits, match 17 bits; the flag bytes are included).  Equal bits also give the same
    bit alignment, because 9*dT + 8*dM = 0 only has solutions with dT divisible by 8.
  * One pass from left to right.  As long as the new tokens have used fewer bits than the official ones up to the
    same output position, literals are written.  When they are ahead, a match is taken.  So the read position in the
    compressed stream follows the official one closely all the way (the lag is reported).  This matters because the
    boot loader starts the decompression block while the rest of the stream is still being read from flash.
  * A short stretch in a text-like place is then chosen with an exact reachability calculation, so that the sum
    comes out to the bit.

Token rules are the ones of m1patch.py: distance 3..4077, length 3..18, no unwritten slot, distance < 64 only as a
(distance, length) pair that occurs in the official streams, same tail.

  import bulk
  st = mp.Stream("rodata", fw.stream("rodata"))
  blob, report = bulk.replace(st, [(raw_offset, new_bytes), ...])
  st2 = mp.Stream("rodata", blob)          # small edits afterwards: mp.patch(st2, [...])

Limits: the new block must not be harder to compress than the official one.  replace() says how many bits are missing;
filler with a short repeated pattern (see filler()) supplies them: 18 bytes of it save 145 bits.
"""
import bisect
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import m1codec as mc                                             # noqa: E402
import m1patch as mp                                             # noqa: E402

LIT, MAT = 9, 17
MAX_RUN = 4636            # longest literal run in the official .rodata stream


def filler(n):
    """n bytes that compress well and stay inside the rules (period 64, no run of equal bytes)."""
    pat = bytes((i * 37 + 11) & 0xFF for i in range(64))
    return (pat * (n // 64 + 1))[:n]


def find(target, p, end, near, tries=24):
    """Longest usable match at p as (length, distance) or None.  Shortest distance among equal lengths."""
    lim = min(18, end - p)
    if lim < 3:
        return None
    lo = max(0, p - mp.MAX_D)
    key = target[p:p + 3]
    best = None
    q = target.rfind(key, lo, p - mp.MIN_D + 3)
    while q >= 0 and tries:
        d = p - q
        n = 3
        while n < lim and target[q + n] == target[p + n]:
            n += 1
        while n >= 3 and not mp.allowed(d, n, near):
            n -= 1
        if n >= 3 and (best is None or n > best[0]):
            best = (n, d)
            if n == lim:
                break
        tries -= 1
        q = target.rfind(key, lo, q + 2)
    return best


def still_good(target, p, t):
    """Does the official token t at output position p still produce the wanted bytes?"""
    if t < 0x10000:
        return target[p] == t
    n, d = mc.token_len(t), mc.token_dist(t, p)
    if d >= n:
        return target[p - d:p - d + n] == target[p:p + n]
    return all(target[p + k - d] == target[p + k] for k in range(n))


def zones(st, target, edits):
    """[(first token, last token + 1)] of the stretches that must be encoded again."""
    toks, pos = st.official, st.pos
    out = []
    for off, b in edits:
        lo = max(0, bisect.bisect_right(pos, off) - 1)
        hi = min(len(toks), bisect.bisect_left(pos, off + len(b) + mp.MAX_D + 18) + 1)
        bad = [i for i in range(lo, hi) if not still_good(target, pos[i], toks[i])]
        if bad:
            out.append([bad[0], bad[-1] + 1])
    out.sort()
    merged = []
    for a, b in out:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    return merged


def encode_zone(st, target, i0, i1, slack, maxrun=4000):
    """One pass over the zone.  slack: number of bits we try to stay BELOW the official consumption, used when the
    end of the zone compresses badly.  Returns (tokens, bits minus official bits, largest lead, largest lag)."""
    toks, pos, near = st.official, st.pos, st.overlaps
    p, end = pos[i0], pos[i1]
    i = i0
    used = 0                       # bits written so far
    off = 0                        # official bits up to output position p
    out = []
    run = 0
    lead = lag = 0
    while p < end:
        # official consumption at p: whole tokens before p, a match counts at its start
        while i < i1 and pos[i] < p:
            off += LIT if toks[i] < 0x10000 else MAT
            i += 1
        diff = used - off
        lead, lag = max(lead, diff), min(lag, diff)
        t = toks[i] if i < i1 and pos[i] == p else None
        if t is not None and t >= 0x10000 and p + mc.token_len(t) <= end and still_good(target, p, t):
            out.append(t)
            used += MAT
            p += mc.token_len(t)
            run = 0
            continue
        if diff > -slack or run >= maxrun:
            m = find(target, p, end, near)
            if m:
                out.append(mp.make(p, m[1], m[0]))
                used += MAT
                p += m[0]
                run = 0
                continue
        out.append(target[p])
        used += LIT
        p += 1
        run += 1
    while i < i1:
        off += LIT if toks[i] < 0x10000 else MAT
        i += 1
    return out, used - off, lead, lag


def exact(st, target, a, b, need):
    """Tokens for target[a:b] that cost exactly `need` bits, or None."""
    n = b - a
    if need < 0 or need > LIT * n:
        return None
    near = st.overlaps
    opts = [mp.candidates(target, a + k, b, near) for k in range(n)]
    reach = [0] * (n + 1)
    reach[n] = 1
    mask = (1 << (need + 1)) - 1
    for k in range(n - 1, -1, -1):
        r = reach[k + 1] << LIT
        for ln in opts[k]:
            r |= reach[k + ln] << MAT
        reach[k] = r & mask
    if not reach[0] >> need & 1:
        return None
    out, k = [], 0
    while k < n:
        best = None
        # prefer the longest match that still allows the exact sum, so the stretch ends in ordinary literals
        for ln in sorted(opts[k], reverse=True):
            if need >= MAT and reach[k + ln] >> (need - MAT) & 1:
                best = ln
                break
        if best:
            out.append(mp.make(a + k, opts[k][best], best))
            need -= MAT
            k += best
        else:
            out.append(target[a + k])
            need -= LIT
            k += 1
    assert need == 0
    return out


def settle(st, target, start, toks, diff):
    """Change a stretch of the zone so that the surplus `diff` (bits) disappears.  Savings of m matches are always
    10*m + 9*j bits, so a short stretch cannot give every sum; the stretch grows until one works."""
    pos = [start]
    for t in toks:
        pos.append(pos[-1] + mc.token_len(t))
    end = pos[-1]
    tried = 0
    for width in (600, 1500, 4000, 8000):
        step = max(width // 2, (end - start) // 150)
        cand = []
        a = start
        while a < end:
            b = min(end, a + width)
            i, j = bisect.bisect_left(pos, a), bisect.bisect_right(pos, b) - 1
            if j > i:
                own = sum(9 * mc.token_len(t) - MAT for t in toks[i:j] if t >= 0x10000)      # bits it saves now
                probe = range(a, b, max(1, (b - a) // 80))
                hits = 0
                for p in probe:
                    m = find(target, p, b, st.overlaps, tries=2)
                    hits += m[0] if m else 0
                if own + diff >= 10:                    # there must be something left to save
                    cand.append((hits / len(probe), i, j))
            if b == end:
                break
            a += step
        cand.sort(reverse=True)
        for score, i, j in cand[:25]:
            tried += 1
            have = sum(LIT if t < 0x10000 else MAT for t in toks[i:j])
            new = exact(st, target, pos[i], pos[j], have - diff)
            if new is not None:
                return toks[:i] + new + toks[j:], (pos[i], pos[j])
        if width >= end - start:
            break
    return None, None


def replace(st, edits, verbose=False):
    """edits: [(raw offset, new bytes)], any size, not overlapping.  Returns (blob, report)."""
    edits = sorted((o, bytes(b)) for o, b in edits)
    target = bytearray(st.raw)
    for o, b in edits:
        if o < 4096 or o + len(b) > st.size:
            raise mp.PatchError("edit outside the usable part of the segment: %#x" % o)
        target[o:o + len(b)] = b
    target = bytes(target)
    st.pos = mp.positions(st.official)
    toks = st.official
    out, last, rep = [], 0, []
    for i0, i1 in zones(st, target, edits):
        slack = 0
        for attempt in range(40):
            new, diff, lead, lag = encode_zone(st, target, i0, i1, slack)
            if diff <= 0:
                break
            slack = max(64, 2 * slack, slack + diff)
            if slack > 9 * (st.pos[i1] - st.pos[i0]):
                raise mp.PatchError("the new bytes at %#x..%#x compress too badly: %d bits (%d bytes) too long; "
                                    "add filler() or text" % (st.pos[i0], st.pos[i1], diff, (diff + 7) // 8))
        else:
            raise mp.PatchError("no solution")
        where = None
        if diff:
            new, where = settle(st, target, st.pos[i0], new, diff)
            if new is None:
                raise mp.PatchError("cannot reach the exact length (%d bits)" % diff)
        rep.append(dict(raw=(st.pos[i0], st.pos[i1]), tokens=(i1 - i0, len(new)),
                        matches=(mp.counts(toks[i0:i1])[1], mp.counts(new)[1]), surplus=diff, slack=slack,
                        lead_bytes=lead / 8.0, lag_bytes=lag / 8.0, settled=where))
        if verbose:
            print("  ", rep[-1])
        out += toks[last:i0] + new
        last = i1
    out += toks[last:]
    blob = mc.serialise(out, st.tail)
    if len(blob) != len(st.blob):
        raise mp.PatchError("length changed: %d -> %d" % (len(st.blob), len(blob)))
    mp.verify(st, blob, target)
    return blob, rep


def fit(st, lo, hi, data, verbose=False):
    """Put `data` at raw offset lo (its address is fixed, so it can be linked first) and as much filler behind it as the
    length needs.  Returns (blob, report, filler bytes).  The filler must end before hi."""
    n = 0
    while True:
        if lo + len(data) + n > hi:
            raise mp.PatchError("no room: %d bytes data and %d bytes filler do not fit" % (len(data), n))
        try:
            blob, rep = replace(st, [(lo, bytes(data) + filler(n))], verbose)
            return blob, rep, n
        except mp.PatchError as e:
            if "too badly" not in str(e):
                raise
            missing = int(str(e).split("badly: ")[1].split()[0])
            n += max(256, missing // 5)


# ------------------------------------------------------------------ independent check
def ring_decode(blob, size):
    """Plain ring-buffer decoder, written without m1codec: the way the hardware block is described by its registers
    (ring of 4096 bytes, first byte goes to 0xFEE).  Returns (data, input bytes used, statistics)."""
    ring, valid = bytearray(4096), bytearray(4096)
    w = 0xFEE
    out = bytearray()
    i = 0
    st = dict(matches=0, min_d=99999, max_d=0, near=set(), unwritten=0, max_literal_run=0)
    run = 0
    while len(out) < size:
        flag = blob[i]
        i += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flag & 1:
                c = blob[i]
                i += 1
                out.append(c)
                ring[w] = c
                valid[w] = 1
                w = (w + 1) & 4095
                run += 1
                if run > st["max_literal_run"]:
                    st["max_literal_run"] = run
            else:
                b0, b1 = blob[i], blob[i + 1]
                i += 2
                s = b0 + ((b1 >> 4) << 8)
                n = (b1 & 15) + 3
                d = (w - s) % 4096 or 4096
                st["matches"] += 1
                st["min_d"] = min(st["min_d"], d)
                st["max_d"] = max(st["max_d"], d)
                if d < 64:
                    st["near"].add((d, n))
                for _ in range(n):
                    if not valid[s]:
                        st["unwritten"] += 1
                    c = ring[s]
                    s = (s + 1) & 4095
                    out.append(c)
                    ring[w] = c
                    valid[w] = 1
                    w = (w + 1) & 4095
                run = 0
            flag >>= 1
    return bytes(out[:size]), i, st


def lag_curve(blob_a, blob_b, size, every=512):
    """Largest difference of the read positions of two streams at the same output position (bytes)."""
    def curve(blob):
        c, n, i, nxt = [], 0, 0, 0
        while n < size:
            flag = blob[i]
            i += 1
            for bit in range(8):
                while n >= nxt:
                    c.append(i)
                    nxt += every
                if n >= size:
                    break
                if flag >> bit & 1:
                    i += 1
                    n += 1
                else:
                    n += (blob[i + 1] & 15) + 3
                    i += 2
        return c
    a, b = curve(blob_a), curve(blob_b)
    d = [y - x for x, y in zip(a, b)]
    return min(d), max(d)

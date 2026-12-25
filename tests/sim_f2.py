#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3.2-f2 on the camera's real kernel: official start, real tasks and task switches, real photo pipeline and file system.

    sim_f2.py main | power | rapid | burst | quick | raw | error | full | views | long | all     [--file FIRMWARE.BIN] [-v]

Every story is played twice, with the firmware file under test and with the official one, and the photo files on the two
synthetic cards are compared.  What is replaced by stand-ins: sim/camera.py, listed by "sim_f2.py stubs"."""
import collections
import hashlib
import os
import struct
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
OFFICIAL = "official/firmware_3.2-cn.bin"
TEST = "build/3_live/firmware.bin"
RESULTS = "work/test/sim_f2_results.md"
UI, CAM = 0xC1401074, 0xC140116C
NEWWAY, OLDWAY = 0xC1513908, 0xC14098A0                          # pictures on their way to the card
TABLES = {"flag": (0xC15CBAEC, 0x18, 300), "mbf": (0xC15CD714, 0x34, 98), "mpl": (0xC15CFE54, 0x34, 48), "mpf": (0xC15D0884, 0x38, 99),
          "sem": (0xC15D1E6C, 0x1C, 500), "mbx": (0xC15D5D18, 0x1C, 200), "mtx": (0xC15CA5D8, 0x20, 100)}
NAMES = {0x26A64: "worker", 0x121D34: "save task", 0x120D0C: "develop", 0x121930: "encode", 0x7E294: "control", 0xDBAC: "main", 0x33658: "old writer"}


class Session:
    def __init__(self, path, card="exfat", verbose=False, prepare=None, **kw):
        from camera import Camera, SAFE, FIELDS
        from cardread import ExFatReader, Fat32Reader
        self.SAFE, self.FIELDS = SAFE, FIELDS
        self.reader = ExFatReader if card == "exfat" else Fat32Reader
        self.ours = path != OFFICIAL
        c = self.c = Camera(card=card, file=path, verbose=verbose, **kw)
        self.log = []
        self.made = 0                                            # how often our task was created
        if prepare:
            prepare(self)
        self.old = {p: f["size"] for p, f in self.reader(c.disk).tree().items()}
        if self.ours:
            t = c.sym["live_task"]

            def acre(m):
                if m.r32(m.r[0] + 8) == t:
                    self.made += 1
            c.code_hooks[0x2EAC] = acre
            self.guard()
        self.seen = set()

    # -------------------------------------------------------- nobody else may write into our memory
    def guard(self):
        c = self.c
        self.bad = collections.Counter()
        lo, hi = 0x91B860, 0x91F000

        class Page(bytearray):
            def __setitem__(s, k, v):
                if not (lo <= c.pc < hi or c.own_dma):
                    self.bad[(c.pc, s.base)] += 1
                bytearray.__setitem__(s, k, v)
        c.own_dma = False
        for base, end in ((0x1D203C00, 0x1D54E400), (self.SAFE & 0xFFFFFFF, (self.SAFE & 0xFFFFFFF) + 0x1000)):
            for p in range((base + 0xFFF) >> 12, end >> 12):
                g = Page(4096)
                g.base = p << 12
                for v in (0, 0x40000, 0xC0000):
                    c.pages[p | v] = g

    # -------------------------------------------------------- steps
    def on(self, live=True, free=None):
        c = self.c
        c.boot()
        c.settings()
        if free:
            free(self)
        c.card_in()
        c.liveview(live)

    def note(self, *a):
        self.log.append("%9.1f ms  %s" % (self.c.ms(), " ".join(str(x) for x in a)))
        if self.c.verbose:
            print(self.log[-1], flush=True)

    def half(self, ms=1000):
        self.c.gui(0x7D09C, self.c.block(0, 0, 0), note="half press")
        self.c.run(ms)

    def press(self, hold=150):
        """full press through the official function of the button, release after a while"""
        c = self.c
        c.gui(0x7D14C, c.block(0, 0, 0, 0), note="full press")
        if hold:
            c.after(hold, lambda m: m.gui(0x7D198, c.block(0, 0, 0, 0), note="release"))

    def pending(self):
        a, b = self.c.r32(NEWWAY), self.c.r32(OLDWAY)
        return (a - (a >> 31 << 32)) + (b - (b >> 31 << 32))

    def saved(self, limit=12000, begin=3000):
        """until all files are written; begin = longest time until the first exposure"""
        c = self.c
        if begin and not self.pending():
            c.run_until(lambda m: self.pending() > 0, begin)
        c.run_until(lambda m: self.pending() <= 0, limit)
        self.note("all files written")

    def state(self):
        return self.c.ring() if self.ours else {}

    def files(self):
        """photo files that were not on the card before -> {path: (length of the photo part, its sha256, index or None, whole length)}"""
        from cardread import index
        r = self.reader(self.c.disk)
        t = r.tree()
        out = {}
        self.raw = {}                                            # whole contents of the new files
        for p, f in sorted(t.items()):
            if p in self.old:
                continue
            d = r.read(f)
            x = index(d)
            n = x["photo"] if x else len(d)
            if x:
                pics = x.pop("pics")
                x["same"] = sum(any(q[3] == j[3] for q in self.c.jpgs) for j in pics)
                x["ago"] = [j[2] for j in pics]
                x["first"] = [struct.unpack_from("<I", j[3], 2)[0] for j in pics]          # number of the live view frame
            out[p] = (n, hashlib.sha256(d[:n]).hexdigest(), x, len(d), d[:4].hex(), d[n - 2:n].hex())
            self.raw[p] = d
        self.changed = [p for p in self.old if p not in t or t[p]["size"] != self.old[p]]
        self.problems = r.problems
        return out

    def objects(self):
        c = self.c
        o = {}
        for n, (base, size, num) in TABLES.items():
            d = c.read_bytes(base, size * num)
            o[n] = {}
            for i in range(num):
                w = struct.unpack_from("<%dI" % (size // 4), d, i * size)
                if w[2] == i + 1:
                    o[n][i + 1] = w
        o["task"] = {i: (ent, st) for i, ent, st, pr, t in c.tasks()}
        return o

    def result(self, **more):
        c = self.c
        live = c.sym.get("live_task")
        waits = {}
        for i, ent, st, pr, t in c.tasks():
            if ent != live:
                waits.setdefault(ent, []).append((st, tuple(c.trace(t, 4)) if st not in (8, 1) else ()))
        d = {"files": self.files(), "raw": self.raw, "changed": self.changed, "problems": self.problems, "errors": c.errors, "waits": waits,
             "stacks": {("live_task" if e == live else NAMES.get(e, "%x" % e)): v for e, v in c.stacks().items()},
             "forced": dict(c.forced), "log": self.log, "made": self.made, "ring": self.state(), "ours": self.ours, "ms": c.ms(),
             "bad": {("%x" % a, "%x" % b): n for (a, b), n in self.bad.items()} if self.ours else {}, "stop": None}
        d.update(more)
        return d


def play(job):
    """one story with one firmware file, in a process of its own"""
    name, path, kw, verbose = job
    t = time.time()
    s = None
    try:
        s = Session(path, verbose=verbose, **PREPARE.get(name, lambda **k: {})(**kw))
        d = STORY[name](s, **kw) or s.result()
    except Exception as x:
        d = {"stop": "%s: %s" % (type(x).__name__, x), "where": traceback.format_exc(limit=-3)}
        if s:
            try:
                c = s.c
                d = {**s.result(), **d, "at": "pc %x lr %x task %s stack %s" % (c.pc, c.r[14], c.who(), [hex(v) for v in c.back()])}
            except Exception as y:
                d["at"] = repr(y)
    d["real"] = time.time() - t
    return d


# ------------------------------------------------------------------ what every story checks
class Check:
    def __init__(self, title):
        self.title, self.fails, self.lines = title, [], []

    def ok(self, cond, what):
        self.lines.append(("  ok    " if cond else "  FAIL  ") + what)
        print(self.lines[-1], flush=True)
        if not cond:
            self.fails.append(what)

    def info(self, what):
        self.lines.append("        " + what)
        print(self.lines[-1], flush=True)

    def done(self, real):
        r = "RESULT %s: %s   (%d checks, %.0f s)" % (self.title, "ok" if not self.fails else "%d FAILED" % len(self.fails), sum(x.startswith(("  ok", "  FA")) for x in self.lines), real)
        print(r, flush=True)
        with open(RESULTS, "a", encoding="utf-8") as f:
            f.write("\n## %s\n%s  %s\n```\n%s\n```\n" % (self.title, time.strftime("%H:%M"), r, "\n".join(self.lines)))
        return not self.fails


DATE = __import__("re").compile(rb"\d{4}:\d\d:\d\d \d\d:\d\d:\d\d")


def same(a, b, p):
    """photo part of file p equal in both runs?  Only the clock in EXIF and maker note may differ (the runs are a little apart in time)."""
    if p not in a["files"] or p not in b["files"]:
        return False
    n = b["files"][p][0]
    x, y = a["raw"][p][:n], b["raw"][p][:n]
    if x == y:
        return True
    spots = [m.span() for m in DATE.finditer(y[:65536])]
    spots_ = [(0x156C, 0x1578)]                                  # counters in the maker note: differ between two official runs, too
    u, v = bytearray(x), bytearray(y)
    for i, j in spots:
        if not DATE.fullmatch(bytes(u[i:j])):
            return False
        u[i:j] = v[i:j] = bytes(j - i)
    for i, j in spots_:
        u[i:j] = v[i:j] = bytes(j - i)
    if p.endswith("DNG"):                                        # no sensor in the model: the first bytes of the raw area still hold the size
        w = struct.unpack_from("<I", u, 0x16D30C)[0]             # of the free work area, which is smaller by exactly the size of our ring
        if struct.unpack_from("<I", v, 0x16D30C)[0] - w == 0x1D54E400 - 0x1D203C00:
            u[0x16D30C:0x16D310] = v[0x16D30C:0x16D310]
    if u != v:
        d = [i for i in range(n) if u[i] != v[i]]
        print("        %s differs in %d bytes, first at %s" % (p, len(d), ["%x: %s / %s" % (i, u[i - 2:i + 6].hex(), v[i - 2:i + 6].hex()) for i in d[:4]]))
    return u == v


def compare(k, a, b, clips=None, made=1):
    """a = file under test, b = official; clips = expected for each photo in order of the names: True, False, None = whatever"""
    for n, d in (("test", a), ("official", b)):
        if d["stop"]:
            k.info("%s stopped: %s\n%s\n%s\n%s" % (n, d["stop"], d.get("where"), d.get("at"), "\n".join(d.get("log", [])[-8:])))
    k.ok(not a["stop"] and not b["stop"], "both runs reach the end")
    if "files" not in a or "files" not in b:
        return
    fa, fb = a["files"], b["files"]
    k.ok(list(fa) == list(fb) and len(fa) > 0, "%d new files, same names as official: %s" % (len(fa), ", ".join(p[6:] for p in fa) if list(fa) == list(fb) else (list(fa), list(fb))))
    k.ok(all(same(a, b, p) and (fa[p][2] is None) <= (fa[p][3] == fa[p][0] == fb[p][0]) for p in fa), "every photo part is byte-identical to the official file%s (%s bytes)" % (
        "" if all(p in fb and fa[p][1] == fb[p][1] for p in fa) else ", except for the clock in EXIF and maker note", "%s") % ", ".join(str(v[0]) for v in fa.values()))
    k.ok(not a["changed"] and not a["problems"], "old files untouched, card structures without a fault %s" % (a["problems"][:3] or ""))
    jp = [p for p in fa if p.upper().endswith("JPG")]
    for i, p in enumerate(jp):
        x = fa[p][2]
        want = clips[i] if clips and i < len(clips) else None
        if x:
            good = not x["problems"] and x["same"] == x["n"] and (x["n"] >= 8 or x["n"] == 0 and want is None)     # 0: recording had just begun
            k.ok(good and want is not False, "%s: %d pictures (%d .. %d ms before the shutter), all as made by the encoder, %d bytes added, raw frame %s%s" % (
                p[6:], x["n"], x["ago"][0] if x["ago"] else 0, x["ago"][-1] if x["ago"] else 0, x["behind"], "yes" if x["raw"][1] else "no", "" if good else "  %s" % x))
        else:
            k.ok(not want and fa[p][3] == fa[p][0], "%s: no pictures added" % p[6:])
    k.ok(a["made"] == made, "our task was created %d time(s)" % a["made"])
    k.ok(not a["bad"], "nobody else wrote into our memory %s" % (list(a["bad"].items())[:4] or ""))
    k.ok(a["errors"] == b["errors"] or not a["errors"], "error messages: %s (official %s)" % (a["errors"] or "none", b["errors"] or "none"))
    diff = ["%x: %s, official %s" % (e, a["waits"].get(e), b["waits"].get(e)) for e in sorted(set(a["waits"]) | set(b["waits"])) if a["waits"].get(e) != b["waits"].get(e)]
    k.ok(not diff, "all official tasks wait at the same places as in the official run %s" % (diff[:3] or ""))
    s, o = a["stacks"], b["stacks"]
    k.info("stack use, greatest: " + ", ".join("%s %d of %d%s" % (n, s[n][0], s[n][1], "" if n not in o else " (official %d)" % o[n][0]) for n in ("live_task", "save task", "worker") if n in s))
    k.ok(all(u < 0.8 * z or u <= o.get(n, (0, 0))[0] for n, (u, z) in s.items()), "no stack more than 80 %% full or fuller than in the official run (%s)" % ", ".join("%s %d %%" % (n, 100 * u // z) for n, (u, z) in sorted(s.items(), key=lambda i: -i[1][0] / i[1][1])[:3]))


# ------------------------------------------------------------------ the stories
def st_main(s, card="exfat"):
    s.on()
    s.c.run(500)
    assert not s.ours or not any(s.c.r32(s.SAFE + 4 * i) for i in range(200)), "something of ours ran before the first press"
    s.half()
    s.press()
    s.saved()
    s.c.run(600)
    return s.result()


def off(s):
    """switch-off: the official 10A304 -> 323A50 ends all tasks (323AC0..323AF0); RAM stays, .data is read again from flash"""
    c = s.c
    hit = []
    c.code_hooks[0x323AF4] = lambda m: hit.append(m.ms())
    c.gui(0x10A304)
    c.run_until(lambda m: hit, 3000)
    c.code_hooks.pop(0x323AF4)
    s.note("switched off; tasks left:", [(i, "%x" % e, st) for i, e, st, p, t in c.tasks() if st not in (8, 1)])
    s.afteroff = [(i, st) for i, e, st, p, t in c.tasks() if s.ours and e == c.sym["live_task"]]
    c.jobs.clear()
    c.gui_lr = None
    c.engines = {1: None, 2: None}
    c.lv_on = False
    c.last_task = 0
    c.painted.clear()
    for n, va, d in c.image_segs:
        if n == "data":
            c.write_bytes(va, d)
    c.dcache.clear()


def st_power(s, away=0):
    s.on()
    s.half()
    s.press()
    s.saved()
    s.c.run(400)
    r1 = s.state()
    m1 = s.made
    s.c.stacks()
    off(s)
    s.c.us0 += away * 1000
    s.on()
    s.c.run(500)
    m2 = s.made
    r2 = s.state()
    s.half()
    s.press()
    s.saved()
    s.half(700)
    s.press()
    s.saved()
    s.c.run(400)
    return s.result(m1=m1, m2=m2, r1=r1, r2=r2, afteroff=getattr(s, "afteroff", None))


CHAIN = (0x26A64, 0x11F120, 0x120D0C, 0x121930, 0x121D34)         # worker, development x 2, encoder, save task


def quiet(c):
    """all presses handled, the worker and the photo chain are back at their mailboxes"""
    if c.jobs or c.gui_lr is not None:
        return False
    ok = 0
    for i, ent, st, pr, t in c.tasks():
        if ent in CHAIN:
            if st != 2 or c.r32(t + 0x28) != 0xC09CF174:
                return False
            ok += 1
    return ok >= 1


def settle(s, limit=20000, still=200):
    """until nothing of a photo or burst is on its way any more"""
    c = s.c
    end, since = c.ms() + limit, None
    while True:
        c.run(20)
        if not quiet(c):
            since = None
        elif since is None:
            since = c.ms()
        elif c.ms() - since >= still:
            s.note("photo chain at rest", c.ring()["name"] if s.ours else "")
            return
        if c.ms() > end:
            from armemu import EmuError
            raise EmuError("the photo chain does not come to rest within %d ms: %s" % (limit, [("%x" % e, st, [hex(v) for v in c.trace(t, 4)]) for i, e, st, p, t in c.tasks() if e in CHAIN]))


def st_moments(s, ms=1000):
    s.on()
    s.half(ms)
    s.press()
    settle(s)
    return s.result(waits_at_press=s.state().get("waits"))


def st_rapid(s, gap=600, half=80):
    """a second press gap ms after the first one, then after a rest a third one"""
    s.on()
    s.half()
    s.press(100)
    s.c.run(gap)
    s.c.gui(0x7D09C, s.c.block(0, 0, 0), note="half press")
    s.c.run(half)
    s.press(100)
    settle(s)
    s.half(1500)
    r = s.state()
    s.press(100)
    settle(s)
    s.c.run(500)
    return s.result(before3=r)


def st_burst(s, mode=1, hold=1500):
    s.on()
    s.c.w8(UI + 0xBF, mode)
    s.half(700)
    s.press(hold)
    s.c.run(hold)
    settle(s)
    r1 = s.state()
    s.c.run(1000)
    r2 = s.state()
    s.c.w8(UI + 0xBF, 0)
    s.half(700)
    s.press()
    settle(s)
    s.c.run(500)
    return s.result(r1=r1, r2=r2)


def st_quick(s, together=False):
    """together: half and full press at the same moment; else a full press without any half press before"""
    s.on()
    s.c.run(300)
    if together:
        s.c.gui(0x7D09C, s.c.block(0, 0, 0), note="half press")
    s.press()
    settle(s)
    s.c.run(1200)
    r = s.state()
    s.press()                                                    # again without half press
    settle(s)
    s.c.run(1200)
    s.half(500)
    s.press()
    settle(s)
    return s.result(r=r)


def fault(s, kind, nth=1, after=0):
    """The fault begins where the finished photo file is about to be closed - with 3.2-f2 our pictures are appended there first.
    once / always: the nth sector write from there on fails / all from the nth on;  pulled: card gone 'after' ms later"""
    c = s.c
    s.armed, s.failed, s.fault, s.nw = True, 0, False, 0
    old_wr, old_rd = c.hooks[0x232A94], c.hooks[0x2329BC]

    def gone(m):
        s.fault = True
        m.w32(s.ready, 0)

    def begin(m):
        if s.armed:
            s.armed, s.t0 = False, m.ms()
            if kind != "pulled":
                s.fault = True
            elif after:
                m.after(after, gone)
            else:
                gone(m)
    c.code_hooks[c.sym["live_append_v"] if s.ours else 0x121EB4] = begin

    def wr(m):
        if s.fault:
            s.nw += 1
            if kind == "pulled" or s.nw == nth or kind == "always" and s.nw > nth:
                s.failed += 1
                s.first = getattr(s, "first", None) or "%s, %d sectors, %.0f ms after the begin" % (m.disk.what(m.r[1])[0], m.r[2], m.ms() - s.t0)
                m.r[0] = 0
                return True
        return old_wr(m)

    def rd(m):
        if s.fault and kind == "pulled":
            s.failed += 1
            m.r[0] = 0
            return True
        return old_rd(m)
    c.hooks[0x232A94], c.hooks[0x2329BC] = wr, rd


def st_error(s, kind="once", nth=1, after=0):
    import re
    s.ready = int(re.search(r"CARD_READY\s+\(?(0x[0-9A-Fa-f]+)", open("src/f2/m1fw.h", encoding="utf-8").read())[1], 16)
    s.on()
    fault(s, kind, nth, after)
    s.half()
    s.press()
    settle(s, limit=30000)
    r = s.state()
    d1 = s.files()                                               # what is on the card now
    raw1, p1 = s.raw, s.problems
    s.fault = False
    if kind == "pulled":
        s.c.w32(s.ready, 1)
    s.c.run(500)
    s.half()
    s.press()
    settle(s, limit=30000)
    return s.result(first=d1, raw1=raw1, r=r, failed=s.failed, problems1=p1, what=getattr(s, "first", None))


def st_full(s, clusters=2400, lie=False):
    """clusters of 128 KB really free on the card; lie: the camera's figure says 500 MB all the time"""
    s.on()
    if lie:
        def much(m):
            m.r[0] = 500 << 20
            return True
        s.c.replace(0xF3DCC, much, "wrong figure for the free space")
        s.c.code_hooks[0x7D650] = lambda m: m.w32(UI + 0x70, 500 << 10)
    s.half()
    s.press()
    settle(s, limit=30000)
    return s.result(kb=s.c.r32(UI + 0x70))


def fill(s, clusters):
    """exFAT: mark everything as used except the first free clusters"""
    r = s.reader(s.c.disk)
    lba, n = r.bitmap_at()
    b = bytearray(s.c.disk.read(lba, n))
    left = clusters
    for i in range(len(b)):
        for k in range(8):
            if not b[i] >> k & 1:
                if left > 0:
                    left -= 1
                else:
                    b[i] |= 1 << k
    s.c.disk.write(lba, bytes(b))


def st_views(s, what="playback"):
    c = s.c
    s.on()
    s.half(700)
    c.gui(0x7D0FC, c.block(0, 0, 0), note="half press released")
    c.run(300)
    a = s.state()
    s.note("before", a and (a["name"], a["count"]))
    if what == "playback":
        c.liveview(False)
    else:
        c.w8(0xC1401123, 1)
    c.run(400)
    b = s.state()
    c.run(1600)
    b2 = s.state()
    back = c.ms()
    if what == "playback":
        c.liveview(True)
    else:
        c.w8(0xC1401123, 0)
    c.run(300)
    d = s.state()
    s.half(700)
    s.press()
    t = c.ms()
    settle(s)
    return s.result(a=a, b=b, b2=b2, d=d, back=t - back)


def st_long(s, seconds=30, every=5):
    c = s.c
    c.jmin, c.jmax = 40000, 65000
    s.on()
    marks = []
    n = 0
    while c.ms() < seconds * 1000:
        s.half(int(every * 1000 - 2300))
        s.press()
        settle(s)
        n += 1
        marks.append((n, round(c.ms()), s.objects(), {i: (o, w) for i, (o, w) in s.objects()["task"].items()}, dict(s.state())))
    return s.result(marks=marks)


STORY = {"main": st_main, "power": st_power, "moments": st_moments, "rapid": st_rapid, "burst": st_burst, "quick": st_quick,
         "error": st_error, "full": st_full, "views": st_views, "long": st_long}
PREPARE = {"main": lambda card="exfat": {"card": card},
           "full": lambda clusters=2400, lie=False: {"prepare": lambda s: fill(s, clusters)}}


def pair(ex, name, kw, opt, official=True):
    return [ex.submit(play, (name, p, kw, opt.verbose)) for p in ((opt.file, OFFICIAL) if official else (opt.file,))]


def story_main(ex, opt):
    t = time.time()
    jobs = {c: pair(ex, "main", {"card": c}, opt) for c in ("exfat", "fat32")}
    good = True
    for c, (a, b) in jobs.items():
        k = Check("main case, card %s" % c)
        compare(k, a.result(), b.result(), clips=[True])
        good &= k.done(time.time() - t)
    return good


def story_power(ex, opt):
    t = time.time()
    a, b = [x.result() for x in pair(ex, "power", {}, opt)]
    k = Check("power off and on, RAM kept")
    if not a["stop"]:
        k.ok(a["m1"] == 1 and a["m2"] == 1, "nothing of ours starts by itself after switching on again (created %d before, %d after)" % (a["m1"], a["m2"]))
        k.info("our task after switch-off (id, state): %s; memory of the first session still there: state %s count %s" % (a["afteroff"], a["r2"].get("name"), a["r2"].get("count")))
    compare(k, a, b, clips=[True, True, True], made=2)
    return k.done(time.time() - t)


def story_moments(ex, opt):
    t = time.time()
    ms = (1000, 1005, 1011, 1017, 1026, 1041, 1043, 1044, 1045, 1046, 1047, 1048, 1049, 450)
    b = ex.submit(play, ("moments", OFFICIAL, {"ms": 1000}, False))
    jobs = [(m, ex.submit(play, ("moments", opt.file, {"ms": m}, False))) for m in ms]
    k = Check("full press at %d different moments" % len(ms))
    b = b.result()
    w = []
    for m, a in jobs:
        a = a.result()
        good = not a["stop"] and list(a["files"]) == list(b["files"]) and all(same(a, b, p) for p in b["files"]) and not a["bad"] and not a["problems"]
        x = list(a["files"].values())[0][2] if a.get("files") else None
        good = good and x and x["n"] >= 8 - 8 * (m < 600) and x["same"] == x["n"] and not x["problems"] and not a["errors"]
        w.append(a.get("waits_at_press"))
        k.ok(good, "press after %d ms: photo as official, %s pictures, last %s ms before the shutter, waited %s x 2 ms for the encoder %s" % (m, x and x["n"], x and x["ago"][-1:], a.get("waits_at_press"), a["stop"] or ""))
    k.info("presses that met a picture just being encoded: %d" % sum(1 for x in w if x))
    return k.done(time.time() - t)


def story_rapid(ex, opt):
    t = time.time()
    good = True
    jobs = {g: pair(ex, "rapid", {"gap": g}, opt) for g in (150, 700, 1300, 1700, 2100)}
    for g, (a, b) in jobs.items():
        a, b = a.result(), b.result()
        k = Check("second press %d ms after the first, third after a rest" % g)
        compare(k, a, b, clips=[True, None, True])
        if not a["stop"]:
            k.ok(a["before3"]["name"] == "REC" and a["before3"]["count"] >= 15, "recording goes on after the pair: %s, %d pictures before the third press" % (a["before3"]["name"], a["before3"]["count"]))
        good &= k.done(time.time() - t)
    return good


def story_burst(ex, opt):
    t = time.time()
    good = True
    jobs = {m: pair(ex, "burst", {"mode": m, "hold": h}, opt) for m, h in ((1, 1500), (2, 2500))}
    for m, (a, b) in jobs.items():
        a, b = a.result(), b.result()
        k = Check("burst (drive mode %d), then a single photo" % m)
        n = len(a.get("files", {}))
        compare(k, a, b, clips=[True] + [False] * (n - 2) + [True])
        if not a["stop"]:
            k.ok(a["r2"]["name"] == "REC" and a["r2"]["count"] >= 10, "recording goes on after the burst: %s, %d pictures 1 s later" % (a["r2"]["name"], a["r2"]["count"]))
        good &= k.done(time.time() - t)
    return good


def story_quick(ex, opt):
    t = time.time()
    good = True
    for tog in (False, True):
        a, b = [x.result() for x in pair(ex, "quick", {"together": tog}, opt)]
        k = Check("quick press, %s; then two more photos" % ("half and full at the same moment" if tog else "no half press at all"))
        compare(k, a, b, clips=[None if tog else False, True, True])
        if not a["stop"]:
            k.ok(a["r"]["name"] == "REC" and a["r"]["count"] >= 15, "recording runs afterwards: %s, %d pictures" % (a["r"]["name"], a["r"]["count"]))
        good &= k.done(time.time() - t)
    return good


def story_error(ex, opt):
    t = time.time()
    k = Check("card faults from the moment on at which the photo file is to be closed (3.2-f2: our pictures are appended there)")
    ref = ex.submit(play, ("main", OFFICIAL, {}, False))
    cases = [("once", n, 0) for n in (1, 2, 3, 6, 12, 20)] + [("always", n, 0) for n in (1, 4, 12)] + [("pulled", 0, m) for m in (0, 20, 60, 100)]
    jobs = [(c, pair(ex, "error", dict(kind=c[0], nth=c[1], after=c[2]), opt)) for c in cases]
    ref = ref.result()
    good = {}

    def photo(d):
        """what became of the first photo"""
        if d["stop"]:
            return "RUN STOPPED " + d["stop"][:150]
        p = list(ref["files"])[0]
        if p not in d["first"]:
            return "lost"
        return "whole" if same({"files": d["first"], "raw": d["raw1"]}, ref, p) else "damaged"
    for (kind, n, m), (a, b) in jobs:
        a, b = a.result(), b.result()
        pa, pb = photo(a), photo(b)
        name = {"once": "write no. %d fails once" % n, "always": "all writes fail from no. %d on" % n, "pulled": "card pulled %d ms later" % m}[kind]
        nxt = [d for d in (a, b) if not d["stop"] and len(d["files"]) == len(d["first"]) + 1]
        k.ok(pa == "whole" or pa == pb, "%s: first photo %s, official %s   (failed: %s; official: %s)" % (name, pa, pb, a.get("what"), b.get("what")))
        k.ok(len(nxt) == 2 and not a["errors"] and not a["bad"] and not a["problems"], "    then: next photo written (%d of 2 runs), errors %s / %s, card %s / %s" % (
            len(nxt), a.get("errors") or "none", b.get("errors") or "none", (a.get("problems1") or ["fine"])[:2], (b.get("problems1") or ["fine"])[:2]))
    return k.done(time.time() - t)


def story_full(ex, opt):
    t = time.time()
    good = True
    cases = (("300 MB free: photo without pictures", {"clusters": 2400}, False),
             ("the camera believes in 500 MB, really only 5 MB are free", {"clusters": 40, "lie": True}, None))
    jobs = [(n, c, pair(ex, "full", kw, opt)) for n, kw, c in cases]
    for n, c, (a, b) in jobs:
        a, b = a.result(), b.result()
        k = Check("card nearly full: " + n)
        if c is False:
            compare(k, a, b, clips=[False])
        elif a["stop"] or b["stop"]:
            compare(k, a, b)
        else:
            p = list(b["files"])[0] if b["files"] else None
            if not p:
                k.ok(False, "the official program writes no photo, nothing to compare")
                good &= k.done(time.time() - t)
                continue
            k.ok(p in a["files"] and same(a, b, p), "photo part is byte-identical to the official file: %s, %s bytes" % (p, a["files"].get(p, (0, 0, 0, 0))[3]))
            k.ok(not a["problems"], "card structures without a fault %s" % a["problems"][:3])
            k.info("index %s, error messages %s (official %s)" % ("complete" if a["files"].get(p, (0, 0, 0))[2] else "none", a["errors"] or "none", b["errors"] or "none"))
            k.ok(not a["changed"] and a["made"] == 1 and not a["bad"], "old files untouched, our memory untouched")
        good &= k.done(time.time() - t)
    return good


def story_views(ex, opt):
    t = time.time()
    good = True
    jobs = {w: pair(ex, "views", {"what": w}, opt) for w in ("playback", "movie")}
    for w, (a, b) in jobs.items():
        a, b = a.result(), b.result()
        k = Check("%s for 2 s and back, then a photo" % w)
        if not a["stop"]:
            k.ok(a["a"]["count"] >= 12 and a["b"]["count"] == 0 and a["b2"]["count"] == 0 and a["b2"]["good"] == a["b"]["good"], "pictures before %d, 0.4 s into it %d, 2 s into it %d" % (a["a"]["count"], a["b"]["count"], a["b2"]["count"]))
            k.ok(2 <= a["d"]["count"] <= 8, "0.3 s after coming back: %d pictures" % a["d"]["count"])
            x = [v[2] for v in a["files"].values()][0]
            k.ok(x and x["n"] and max(x["ago"]) <= a["back"], "oldest picture in the clip %s ms before the shutter, live view was back for %.0f ms" % (x and max(x["ago"]), a["back"]))
        compare(k, a, b, clips=[True])
        good &= k.done(time.time() - t)
    return good


def grown(marks):
    """objects that differ between the state after the 2nd and after the last photo (numbers only, no pointers)"""
    x, y = marks[1][2], marks[-1][2]
    out = []
    for n in x:
        if n == "task":
            if set(x[n]) != set(y[n]):
                out.append(("task", sorted(set(x[n]) ^ set(y[n]))))
            continue
        if set(x[n]) != set(y[n]):
            out.append((n, "ids", len(x[n]), len(y[n])))
        for i in set(x[n]) & set(y[n]):
            d = [(4 * j, p, q) for j, (p, q) in enumerate(zip(x[n][i], y[n][i])) if p != q and p < 0xC0000000 and q < 0xC0000000]
            if d:
                out.append((n, i, d))
    return out


def story_long(ex, opt):
    t = time.time()
    a, b = [x.result() for x in pair(ex, "long", {"seconds": opt.seconds}, opt)]
    k = Check("%d s of live view with a photo every 5 s" % opt.seconds)
    n = len(a.get("files", {}))
    compare(k, a, b, clips=[True] * n)
    if not a["stop"] and not b["stop"]:
        for nme, d in (("test", a), ("official", b)):
            m = d["marks"]
            k.info("%s: objects after photo 1 / 2 / %d: %s" % (nme, len(m), "; ".join("%s %d %d %d" % (o, len(m[0][2][o]), len(m[1][2][o]), len(m[-1][2][o])) for o in m[0][2])))
        ga, gb = grown(a["marks"]), grown(b["marks"])
        k.ok(all(len(a["marks"][1][2][o]) == len(a["marks"][-1][2][o]) for o in a["marks"][1][2]), "no kernel object more after the last photo than after the second")
        k.info("counters that differ between photo 2 and the last: %s" % (ga[:8] or "none"))
        k.info("the same in the official run: %s" % (gb[:8] or "none"))
        r = a["marks"][-1][4]
        k.info("our counters at the end: %s" % {f: r[f] for f in ("polls", "fresh", "good", "bad", "mmax", "q", "waits")})
    return k.done(time.time() - t)


def st_raw(s, fmt=2):
    """fmt: 1 = RAW only, 2 = RAW + JPG"""
    s.on()
    s.c.w8(CAM + 0x24, fmt)
    s.half()
    s.press()
    settle(s)
    s.c.run(500)
    r = s.state()
    s.half(1000)
    s.press()
    settle(s)
    s.c.run(500)
    return s.result(r=r, r2=s.state())


def story_raw(ex, opt):
    t = time.time()
    good = True
    jobs = {f: pair(ex, "raw", {"fmt": f}, opt) for f in (1, 2)}
    for f, (a, b) in jobs.items():
        a, b = a.result(), b.result()
        k = Check("two photos as %s" % ("RAW only" if f == 1 else "RAW + JPG"))
        compare(k, a, b, clips=[True, True])
        if not a["stop"]:
            dng = [p for p in a["files"] if p.endswith("DNG")]
            k.ok(len(dng) == 2 and all(a["files"][p][3] == b["files"][p][3] and a["files"][p][2] is None for p in dng), "%d DNG files, %s bytes, nothing added" % (len(dng), a["files"][dng[0]][3] if dng else 0))
            k.ok(a["r"]["name"] == "REC" and a["r2"]["name"] == "REC", "recording goes on after each: %s / %s" % (a["r"]["name"], a["r2"]["name"]))
        good &= k.done(time.time() - t)
    return good


STORY["raw"] = st_raw
STORIES = collections.OrderedDict(main=story_main, power=story_power, moments=story_moments, rapid=story_rapid, burst=story_burst, quick=story_quick, raw=story_raw,
                                  error=story_error, full=story_full, views=story_views, long=story_long)


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("story", nargs="+")
    p.add_argument("--file", default=TEST)
    p.add_argument("--seconds", type=int, default=30, help="length of the story long (camera time)")
    p.add_argument("-v", dest="verbose", action="store_true")
    opt = p.parse_args()
    from camera import from_file
    for f in (opt.file, OFFICIAL):                               # unpack once, not in every process
        sha = from_file(f)[2]
        print(f, sha[:16])
    names = list(STORIES) if opt.story == ["all"] else opt.story
    res = {}
    with ProcessPoolExecutor(int(os.environ.get("M1_POOL", 0)) or max(1, min(12, (os.cpu_count() or 4) // 2))) as ex:
        for n in names:
            print("== " + n, flush=True)
            res[n] = STORIES[n](ex, opt)
    print("ALL: " + ", ".join("%s %s" % (n, "ok" if r else "FAILED") for n, r in res.items()))
    return 0 if all(res.values()) else 1


if __name__ == "__main__":
    sys.exit(main())

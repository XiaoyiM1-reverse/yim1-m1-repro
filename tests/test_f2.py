#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests of the new parts of 3.2-f2 with the camera's own code in the emulator.

    test_f2.py live | ui CHS | ui ENG | web | play | plus      (run them at the same time)

live  recording, shutter, the camera's save tasks, file on a synthetic card (sim/live_emu.py)
ui    tap on "Photos to Phone", QR codes on the hotspot page, phone joins, stop key
web   the camera's web server from the received to the sent bytes
play  playback of a photo that our own code has extended
plus  a module file on the card is found, checked, loaded and started"""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import build_f2 as B                                              # noqa: E402

FAIL = []


def ok(cond, what):
    print(("  ok    " if cond else "  FAIL  ") + what)
    if not cond:
        FAIL.append(what)


def install(e, blob, o, only=None):
    e.write_bytes(B.AREA, blob)
    for seg, at, old, new, what in B.words(o):
        if only is None or at in only:
            assert e.read_bytes(at, 4) == old, what
            e.write_bytes(at, new)
    e.dcache.clear()


# ------------------------------------------------------------------ live
def ph(c, n):
    return b"\xff\xd8\xff\xe1" + c.rnd.randbytes(n) + b"\xff\xd9"


def dng(c, n):
    return b"II*\0" + c.rnd.randbytes(n)


def live_case(name):
    """one story per process -> [(ok, text)]"""
    import live_emu as L
    out = []

    def check(cond, what):
        out.append((bool(cond), name + ": " + what))

    def shot(c, num, n=1_000_000, **k):
        p = ph(c, n)
        c.press(**k)
        c.save(num, p)
        return c.clip(num, p)

    def done(c):
        check(not c.problems(), "nothing written elsewhere, no error message, one task, one job %s" % (c.problems()[:3] or ""))
        check(c.stack_left() > 1500, "stack of the task: %d of %d bytes never used" % (c.stack_left(), L.STACKSZ))
    if name in ("exfat", "fat32", "30 pictures a second", "HDMI"):
        c = L.Cam("fat32" if name == "fat32" else "exfat", 30 if name[0] == "3" else 60, (1440, 1080) if name == "HDMI" else (720, 480))
        c.card_rate = 20000                                       # bytes per ms: writing takes time, other tasks run meanwhile
        c.run(1000)
        check(not c.jpgs and not c.made, "nothing runs before the first half press")
        c.half()
        c.run(300)
        r = shot(c, 801)
        check(r and r["ix"][2] == 0 and len(r["data"]) - r["ix"][5] < 1536, "0.3 s of half press: no clip, only the block with measurements")
        c.run(500 if c.fps == 60 else 700)
        r = shot(c, 802)
        check(r and 8 <= len(r["frames"]) <= 13, "%d s/10 after the last file: %d pictures" % (5 if c.fps == 60 else 7, len(r["frames"])))
        first = r
        c.run(3000)
        r = shot(c, 803, 7_000_001)
        f = r["frames"]
        gaps = [x[1] - y[1] for x, y in zip(f, f[1:])]
        check(len(f) >= (36 if c.fps == 60 else 30) and f[-1][1] <= 60 and 1500 <= f[0][1] <= 2200 and max(gaps) <= 80,
              "after 3 s: %d pictures from %d to %d ms before the shutter, steps %d to %d ms" % (len(f), f[0][1], f[-1][1], min(gaps), max(gaps)))
        check(not (first["raw"] and r["raw"]) and (name == "HDMI" or first["raw"] or r["raw"]), "raw frame: stored once%s" % (", not with HDMI" if name == "HDMI" else ""))
        check(r["ix"][3:5] == c.size and r["ix"][253] < 3_600_000, "%d bytes behind the photo" % r["ix"][253])
        done(c)
    elif name == "RAW":
        c = L.Cam()
        c.half()
        c.run(2500)
        p, d = ph(c, 3_000_000), dng(c, 30_000_000)
        c.press()
        c.save(801, p, d)
        r = c.clip(801, p)
        check(c.file(801, "DNG") == d and r and len(r["frames"]) > 35, "RAW+JPG: raw file as always, picture with %d pictures" % len(r["frames"]))
        c.run(2500)
        d = dng(c, 20_000_000)
        c.press()
        c.save(802, None, d)
        check(c.file(802, "DNG") == d, "RAW alone: as always")
        c.run(2500)
        r = shot(c, 803)
        check(r and len(r["frames"]) > 35, "next JPG has its clip")
        done(c)
    elif name == "burst":
        c = L.Cam()
        c.card_rate = 15000
        c.half()
        c.run(2500)
        t = c.press(5, wait=False)
        ps = [ph(c, 2_000_000 + 1000 * k) for k in range(5)]
        c.run(700)                                                # files are written while the camera still takes pictures
        for k, p in enumerate(ps[:2]):
            c.save(801 + k, p, wait=False)
        c.run(5000, lambda: t.done)
        check(c.st("state") == L.DONE, "no recording while pictures wait")
        c.press()                                                 # pressed again while four pictures wait for the card
        again = ph(c, 1_500_000)
        for k, p in enumerate(ps[2:] + [again]):
            c.save(803 + k, p, wait=False)
        c.run(60000, lambda: not c.msgs and all(t.wake is None for t in c.tasks if t.name == "save"))
        n = [len(c.file(801 + k)) - len(p) for k, p in enumerate(ps + [again])]
        check(n[0] > 1_000_000 and not any(n[1:]), "burst of 5 and a photo right behind it: only the first one has a clip %s" % n)
        check(all(c.file(801 + k)[:len(p)] == p for k, p in enumerate(ps + [again])), "all six photos unchanged")
        c.run(2500)
        r = shot(c, 807)
        check(r and len(r["frames"]) > 35, "afterwards clips again")
        done(c)
    elif name == "pauses":
        c = L.Cam()
        c.press()
        c.save(801, ph(c, 1_000_000))
        check(len(c.made) == 1 and not c.jpgs, "full press without half press (touch shutter): task made, nothing recorded")
        res = []
        for k, ms in enumerate((200, 300, 400, 500, 1000, 1500, 2000)):
            c.run(ms)
            r = shot(c, 802 + k)
            res.append((ms, len(r["frames"]) if r else 0))
        check(res[0][1] == 0 and res[-1][1] > 34 and all(x[1] <= y[1] for x, y in zip(res, res[1:])), "pause in ms, pictures: %s" % res)
        done(c)
        c.run(1000)
        for what, on, off in (("movie", lambda: c.e.w8(0xC1401123, 1), lambda: c.e.w8(0xC1401123, 0)), ("panorama", lambda: c.e.w8(L.UI + 0xA9, 6), lambda: c.e.w8(L.UI + 0xA9, 0)),
                              ("still picture while the mode changes", lambda: c.e.w8(0xC14C8DCC, 1), lambda: c.e.w8(0xC14C8DCC, 0)), ("live view off", lambda: c.e.w8(0xC14C76D2, 0), lambda: c.e.w8(0xC14C76D2, 1)),
                              ("picture output stands still (menu, playback)", lambda: setattr(c, "lv", False), lambda: setattr(c, "lv", True))):
            c.run(500)
            on()
            c.run(20)
            n = len(c.jpgs)
            c.run(1500)
            quiet = len(c.jpgs) == n
            off()
            c.run(300)
            check(quiet and len(c.jpgs) > n, "%s: nothing recorded, goes on afterwards" % what)
        done(c)
    elif name == "card":
        c = L.Cam()
        c.half()
        c.run(2500)
        c.e.w32(L.UI + 0x70, 399 * 1024)
        r = shot(c, 801)
        check(r is None, "399 MB free: photo as always")
        c.e.w32(L.UI + 0x70, 401 * 1024)
        c.run(2500)
        r = shot(c, 802)
        check(r and len(r["frames"]) > 35, "401 MB free: clip")
        c.run(2500)
        wr, n = c.e.hooks[0x232A94], [0]
        p = ph(c, 2_000_000)

        def pulled(m):                                            # card pulled out while our pictures are written
            n[0] += m.r[2]
            if n[0] * 512 > len(p) + 300_000:
                c.e.w32(0xC14010D0, 0)
                m.r[0] = 0
                return True
            return wr(m)
        c.e.hooks[0x232A94] = pulled
        c.press()
        c.save(803, p)
        check(c.st("state") == L.DONE and n[0] * 512 < len(p) + 3_500_000, "card pulled out during our part: the save task goes on, no endless loop")
        c.e.hooks[0x232A94] = wr
    elif name == "HDR":
        c = L.Cam()
        c.half()
        c.run(2500)
        for k, second in enumerate((False, True)):
            p = ph(c, 1_500_000)
            c.press(3, hdr=True)
            c.save_hdr(801 + k, p, second)
            r = c.clip(801 + k, p)
            check(r and len(r["frames"]) > 35, "%s place that closes HDR files: %d pictures" % ("second" if second else "first", len(r["frames"])))
            c.run(2500)
        done(c)
    elif name == "detail":
        c = L.Cam()
        c.jmin, c.jmax = 60000, 110000
        c.half()
        c.run(4000)
        r = shot(c, 801)
        check(c.big > 0 and r and len(r["frames"]) > 25 and c.st("q") < 85, "very detailed scene: %d pictures were too big, quality now %d, clip with %d pictures" % (c.big, c.st("q"), len(r["frames"])))
        done(c)
    elif name == "encoder busy":
        bad = []
        c = L.Cam()
        c.enc_ms = 14
        c.half()
        for k, ms in enumerate(range(0, 60, 3)):                  # full press at every phase of the encoder
            c.run(2300 + ms)
            p = ph(c, 100_000)
            c.press(before=1)
            c.save(801 + k, p)
            try:
                r = c.clip(801 + k, p)
                if len(r["frames"]) < 30 or c.problems():
                    bad.append((ms, len(r["frames"]), c.problems()[:2]))
            except AssertionError as x:
                bad.append((ms, str(x)))
        check(not bad, "shutter at 20 different moments, encoder takes 14 ms: every picture whole and in order %s" % bad[:3])
    elif name == "off and on":
        c = L.Cam()
        c.half()
        c.run(3000)
        c.press()                                                 # switched off before the photo was written: a full, frozen ring stays in memory
        d = L.Cam(leftover=c, seed=5)
        d.t = c.t + 1500
        p = ph(d, 900_000)
        d.press()
        d.save(801, p)
        check(d.clip(801, p) is None and len(d.made) == len(d.started) == 1, "switched off and on: old pictures are not used, the task is made again")
        d.run(2500)
        r = shot(d, 802)
        check(r and len(r["frames"]) > 35, "then clips as before")
        done(d)
    return out


def live(*names):
    from concurrent.futures import ProcessPoolExecutor
    names = names or ("encoder busy", "pauses", "exfat", "fat32", "30 pictures a second", "HDMI", "RAW", "burst", "card", "HDR", "detail", "off and on")
    with ProcessPoolExecutor(int(os.environ.get("M1_POOL", 0)) or 8) as ex:
        jobs = [ex.submit(live_case, n) for n in names]
        for n, j in zip(names, jobs):
            try:
                for good, what in j.result():
                    ok(good, what)
            except Exception as x:
                ok(False, "%s: %s: %s" % (n, type(x).__name__, x))


# ------------------------------------------------------------------ ui
def ui(lang="CHS"):
    import ev as EV
    import render as R
    import qr as Q
    blob, o = B.program()
    out = os.path.join(ROOT, "work", "test", "f2_pages")
    os.makedirs(out, exist_ok=True)
    import nd1res
    rec = B.resource(bytes(nd1res.load()))
    boot0 = R.boot
    s = B.secret()
    for lang in (lang,):
        R.boot = lambda l, r=None: boot0(l, rec)
        e = EV.new(lang)
        e.max_insn = 60_000_000
        install(e, blob, o)
        CONN, WPG = 0xC09CBAC0, 0xC09CCC58
        EV.setpage(e, CONN)
        for _ in range(2):
            R.clear(e)
            e.call(e.r32(CONN + 0x41C), 0xE)
        R.shot(e).save(os.path.join(out, "connection_%s.png" % lang))

        def tap(x, y):
            log = []
            for i in (0x400D0, 0x400D1):
                l, err = EV.ev(e, i, struct.pack("<Ihhhhhh", 1, x, y, -1, -1, -1, -1), param=i)
                log += [t for t in l] + ([err] if err else [])
            return log
        name0, pass0 = e.read_bytes(0xC1434554, 33), e.read_bytes(0xC1434575, 65)
        e.w32(0xC09C1C5C, 0)
        r = tap(540, 330)
        ok(not any(t[0] == "AP_START" for t in r) and EV.cur(e) == 0x2200, lang + ": no card: nothing happens")
        e.w32(0xC09C1C5C, 1)
        r = tap(360, 47)
        ok(not any(t[0] == "AP_START" for t in r), "tap on the title: nothing")
        r = tap(540, 330)
        job = [t for t in r if t[0] == "JOB"]
        ok([t[0] for t in r if t[0] in ("AP_START", "WIFI_PAGE")] == ["AP_START", "WIFI_PAGE"] and EV.cur(e) == 0x1D00, "tap on the entry: hotspot start, page 1D00")
        b = bytes.fromhex(job[-1][3]) if job else b""
        nm, pw = b[4:].split(b"\0")[0].decode("latin1"), b[0x25:].split(b"\0")[0].decode("latin1")
        ok(nm == s["name"] and pw == s["password"], "driver gets our name and password (%s, %d characters)" % (nm, len(pw)))
        ok(e.read_bytes(0xC1434554, 33).split(b"\0")[0] != s["name"].encode(), "the camera's own name is back in its place: %r" % e.read_bytes(0xC1434554, 33).split(b"\0")[0])

        def codeat(im, n=25, x=244, y=8, px=7):
            m = [[int(sum(im.getpixel((x + 4 * px + c * px + px // 2, y + 4 * px + r * px + px // 2))) < 384) for c in range(n)] for r in range(n)]
            return Q.decode(m)
        e.w32(0xC15579DC, 1)
        R.clear(e)
        n0, sp0 = e.icount, e.r[13]
        e.call(e.r32(WPG + 0x41C), 0xF)
        im = R.shot(e)
        im.save(os.path.join(out, "hotspot_1_%s.png" % lang))
        ok(codeat(im) == "WIFI:T:WPA;S:%s;P:%s;;" % (s["name"], s["password"]), "first code joins the network (%d instructions)" % (e.icount - n0))
        log, err = EV.ev(e, 0x49, bytes([2, 3]))
        dr = [t for t in log if t[0] == "DRAWREQ"]
        fn = [int(t[1], 16) for t in dr] + [int(t[2], 16) for t in dr]
        ok(o.sym["photos_state"] in fn or e.r32(0x18624C) == o.sym["photos_state"], "phone joined: redraw goes to our function %s" % (dr,))
        e.call(e.r32(0x18624C), 2, 0)
        im = R.shot(e)
        im.save(os.path.join(out, "hotspot_2_%s.png" % lang))
        ok(codeat(im) == B.URL, "second code opens the page")
        log, _ = EV.ev(e, 0x10055)
        ok(any(t[0] == "AP_STOP" for t in log), "stop key ends the hotspot")
        for a in (0xC1434548, 0xC143454C, 0xC1434550):
            e.w32(a, 0)
        EV.ev(e, 0x49, bytes([2, 2]))
        ok(EV.cur(e) == 0x2200 and e.r32(EV.CTX + 0x180) == 0xFFFFFFFF, "back on Connection Setup")
        r = tap(540, 330)
        ok(any(t[0] == "AP_START" for t in r) and EV.cur(e) == 0x1D00, "second start works")
        e.w32(0xC09CCC4C, 0xA00)                                 # the page was not opened from our entry
        R.clear(e)
        e.call(e.r32(WPG + 0x41C), 0xF)
        ok(R.shot(e).convert("L").histogram()[254] < 20000, "hotspot started by the phone app: official page without our codes")
        for mode in (1, 3):
            e.w32(0xC15579E0, mode)
            R.clear(e)
            e.call(e.r32(WPG + 0x41C), 0xF)
            white = R.shot(e).convert("L").histogram()[254]
            ok(white < 20000, "question page %d without our codes" % mode)


# ------------------------------------------------------------------ web
def web():
    import httpemu
    blob, o = B.program()
    page = open("src/f2/page/index.html", "rb").read()
    wasm = open("src/f2/page/live.wasm", "rb").read()
    new = httpemu.HttpCam(patch=lambda c: install(c.e, blob, o, only=(0x14F5B0,)))
    old = httpemu.HttpCam()

    def split(x):
        h, _, b = (x or b"").partition(b"\r\n\r\n")
        return h.decode("latin1"), b
    for uri, want, kind in (("/", page, "text/html"), ("/live.wasm", wasm, "")):
        x, _ = new.get(uri)
        h, b = split(x)
        ok(h.startswith("HTTP/1.1 200") and b == want and "Content-Length: %d" % len(want) in h and kind in h, "%s: %d bytes, %s" % (uri, len(b), h.split("\r\n")[1:]))
    L = '/?data={"command":"GetFileList","range_start":"1","range_end":"3","filetype":"all"}'
    F = '/?data={"command":"GetFile","path":"/DCIM/603YICAM/YI000003.JPG","resulotion":"%s"}'
    enc = lambda u: u.replace('"', "%22").replace("{", "%7B").replace("}", "%7D")
    for uri, extra in ((L, ()), (enc(L), ()), (F % "Original", ()), (F % "Original", [("Range", "bytes=0-65535")]), (F % "Original", [("Range", "bytes=100-300")]),
                       (F % "Thumbnail", ()), (F % "MidThumb", ()), ('/?data={"command":"GetCameraStatus"}', ()), ("/favicon.ico", ()), ("/hotspot-detect.html", ()),
                       ("/generate_204", ()), ("/live.wasm2", ()), ("/index.html", ()), ("//", ())):
        a, b = old.get(uri, extra=extra)[0], new.get(uri, extra=extra)[0]
        ok(a == b, "same answer as the official firmware: %s %s -> %s" % (uri[:70], extra or "", (b or b"none")[9:12].decode()))
    # what the page asks for: Range on the original, total size in Content-Range
    ok(split(new.get("/?")[0])[1] == page, "an empty query gives the page as well")
    # the page again after commands, on the same connection buffers (the server keeps five sessions)
    good = 0
    for k in range(8):
        new.get(L if k % 2 else F % "Original")
        good += split(new.get("/")[0])[1] == page
    ok(good == 8, "\"/\" right after a command: %d of 8 times the page" % good)
    h, _ = split(new.get(F % "Original", extra=[("Range", "bytes=0-65535")])[0])
    ok("Content-Range" in h, "range answer names the file size: %s" % [l for l in h.split("\r\n") if "Range" in l])
    # each request takes one of 64 records, which has to be given back when the answer is out
    used = lambda: sum(new.e.r32(0xC1411168 + 0x2C * k + 0x10) != 0 for k in range(64))
    n0 = used()
    good = sum(split(new.get(u)[0])[1] == w for k in range(35) for u, w in (("/", page), ("/live.wasm", wasm)))
    ok(good == 70 and used() == n0, "70 more loads of the page: %d answered, records in use %d before, %d after" % (good, n0, used()))


# ------------------------------------------------------------------ play
def play(path="work/photos/M1.JPG"):
    import live_emu as L
    import test_photo
    test_photo.make(path)
    photo = open(path, "rb").read()
    c = L.Cam()
    c.half()
    c.run(2500)
    c.press()
    c.save(802, photo)
    r = c.clip(802, photo)
    fr, raw, d = r["frames"], r["raw"], r["data"]
    ok(len(fr) > 20 and raw is not None, "photo of %d bytes extended by our code to %d (%d pictures and the raw frame)" % (len(photo), len(d), len(fr)))
    import job as J
    import playfast
    t = os.path.join(ROOT, "work", "test", "play_%d.jpg" % os.getpid())
    with open(t, "wb") as f:
        f.write(d)

    def patch(e):
        for a, old, new, _ in playfast.patches():
            assert e.read_bytes(a, len(old)) == old
            e.write_bytes(a, new)
    src = "work/photos/M1.JPG"
    try:
        for name, fn, flag, rect in (("normal view, next picture", 0x79764, 2, None), ("normal view, first picture", 0x79764, 0, None), ("info view", 0x7A150, 0, (0, 0, 0x1C2, 0x12A))):
            r = []
            for path, p in ((src, None), (src, patch), (t, None), (t, patch)):
                j = J.Job(path, p).run(fn, 0, flag, rect)
                rd = [x for x in j.fs.log if x[0] == "read"]
                r.append((["%dx%d" % (x["w"], x["h"]) for x in j.dec], [s[8:12] for s in j.scale], j.shown, [m[1] for m in j.msg], sum(x[3] for x in rd), len(rd), j.err, j.fs.errors))
            off, fast, off2, fast2 = r
            ok(fast[0] == fast2[0] == ["1440x1080"] and off[0] == off2[0] == ["5184x3888"], "%s: small picture decoded, with and without Live data" % name)
            ok(fast[1:4] == fast2[1:4] == off[1:4] == off2[1:4] and not any(x[6] or x[7] for x in r), "   same place and size on the screen, same answer, no error")
            ok(abs(fast2[4] - fast[4]) < 20000 and fast2[5] <= fast[5] + 4, "   bytes read: official %d (Live file %d), now %d (Live file %d), %d reads" % (off[4], off2[4], fast[4], fast2[4], fast2[5]))
        def zoom(path):                                          # view, then zoom start 200 % (job 7B2DC)
            j = J.Job(path, patch).run()
            first = ["%dx%d" % (x["w"], x["h"]) for x in j.dec]
            j.dec.clear()
            a = j.e.alloc(64)
            for off, sz, v in ((0, 4, 0x1850B8), (4, 4, 0), (8, 4, 0), (12, 4, 0), (16, 4, 0x1E002D0), (20, 4, 0), (24, 2, 200), (28, 4, 0)):
                j.e.wr(a + off, sz, v)
            j.e.call(0x7B2DC, a)
            return first + ["%dx%d" % (x["w"], x["h"]) for x in j.dec]
        z = [zoom(path) for path in (src, t)]
        ok(z[0] == z[1] == ["1440x1080", "5184x3888"], "view, then zoom: the big picture is read for the zoom, with and without Live data %s" % z)
    finally:
        os.remove(t)


# ------------------------------------------------------------------ plus
PLUS, PLUSMAX = 0xC15DA000, 0xFD000                              # src/f2/m1fw.h


def module(src, sums=True, tag=0x32662D32, pad=0):
    """a module file from C source text; entry point: start()"""
    import tempfile
    import cc
    with tempfile.TemporaryDirectory() as t:
        with open(os.path.join(t, "m.c"), "w") as f:
            f.write(src)
        o = cc.build([os.path.join(t, "m.c")], PLUS + 32, B.SYM, keep=["start"])
    n = 32 + len(o.data) + pad
    w = [0x4C50314D, 1, n, PLUS, o.sym["start"], 0, tag, 0] + list(struct.unpack("<%dI" % ((n - 32) // 4), o.data + b"\x55" * pad))
    w[5] = -sum(w) & 0xFFFFFFFF if sums else 12345
    return struct.pack("<%dI" % len(w), *w)


def plus_case(job):
    """(card, file or None, clusters per piece) -> (started, instructions, writes outside the stack, memory equal to the file)"""
    kind, data, frag = job
    import live_emu                                              # DRAM at all its addresses
    import vdisk
    from fsemu import FS
    blob, o = B.program()
    fs, dirs, _ = vdisk.example_card(kind, small=True)
    if data is not None:
        cl = fs.addfile(fs.root, "M1PLUS.BIN", len(data), frag=frag)
        fs.flush([fs.root] + list(dirs.values()))
        size = fs.spc * 512
        for i, c in enumerate(cl):
            fs.d.put(fs.c2l(c), data[i * size:(i + 1) * size])
    m = FS(fs.d)
    e = m.e
    e.io_read = lambda a, sz: None
    e.code_hooks[0x22C1DC] = lambda e: e.r.__setitem__(1, 0x3D0900)       # SD host: do not wait 4 million turns for a register
    e.w32(0xC14010D0, 1)
    m.call(0x3131BC, 0x5F3B5C00, 0x200)
    m.call(0xF02CC, 0xB)
    install(e, blob, o)
    lo, hi = live_emu.HEAP
    e.write_bytes(lo + 0xC0000000, b"\x5A" * (hi - lo))
    n0, p, bad = e.icount, e.alloc(8), []

    def lw(a, sz, v, pc):
        if B.AREA <= pc < B.AREA + 0x3000 and not 0xF0000000 <= a < 0xF1000000:
            bad.append(hex(a))
    e.log_w = lw
    e.max_insn = 80_000_000
    e.call(o.sym["plus_load"], p)
    insn = e.icount - n0
    k = len(data) if data is not None and len(data) <= PLUSMAX and not len(data) & 3 and len(data) >= 64 else 0
    same = bool(k) and e.read_bytes(PLUS, k) == data
    ran = e.r32(PLUS + PLUSMAX) == 0x600D and e.r32(PLUS + PLUSMAX + 4) == ord("o")
    around = e.read_bytes(lo + 0xC0000000, PLUS - 0xC0000000 - lo) + e.read_bytes(PLUS + k, PLUSMAX - k) + e.read_bytes(PLUS + PLUSMAX + 8, hi + 0xC0000000 - PLUS - PLUSMAX - 8)
    if around != b"\x5A" * len(around):
        bad.append("memory around the module changed")
    return ran, insn, bad[:3], same


def plus():
    from concurrent.futures import ProcessPoolExecutor
    src = "volatile unsigned *const m = (void *)0x%X; static const char t[] = \"hello\"; void start(void) { m[0] = 0x600D; m[1] = t[4]; }" % (PLUS + PLUSMAX)
    good = module(src, pad=20000)
    big = module(src, pad=PLUSMAX - len(module(src)))
    assert len(big) == PLUSMAX
    b = bytearray(good)
    b[5000] ^= 1
    jobs = [("exFAT, 20 KB module", ("exfat", good, 0), 1), ("FAT32, 20 KB module", ("fat32", good, 0), 1), ("exFAT, largest module, in pieces", ("exfat", big, 1), 1),
            ("exFAT without the file", ("exfat", None, 0), 0), ("FAT32 without the file", ("fat32", None, 0), 0), ("one bit wrong", ("exfat", bytes(b), 0), 0),
            ("made for another firmware", ("exfat", module(src, tag=1), 0), 0), ("cut off", ("exfat", good[:-512], 0), 0), ("empty file", ("exfat", b"", 0), 0),
            ("20 bytes", ("exfat", good[:20], 0), 0), ("4 bytes too long", ("exfat", big + bytes(4), 0), 0), ("odd length", ("exfat", good + b"x", 0), 0)]
    with ProcessPoolExecutor(int(os.environ.get("M1_POOL", 0)) or 6) as ex:
        for (name, _, want), (run, n, bad, same) in zip(jobs, ex.map(plus_case, [j for _, j, _ in jobs])):
            ok(run == bool(want) and not bad and (same or not want), "%s: %s (%d instructions)" % (name, "loaded unchanged and started" if want else "nothing started", n))


if __name__ == "__main__":
    {"plus": plus, "play": play, "live": live, "ui": ui, "web": web}[sys.argv[1]](*sys.argv[2:])
    print("RESULT", "OK" if not FAIL else "%d FAILED" % len(FAIL))
    sys.exit(1 if FAIL else 0)

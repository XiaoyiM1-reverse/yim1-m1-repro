#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Firmware 3.2-f2: film looks (3.2-f1) + Live Photo + photos to the phone + faster playback.

    build_f2.py [OUTPUT]        default build/3_live/firmware.bin

With the environment variable M1_TEST_PASSWORD=1 the password is 23456789 instead of your own: only for comparing the result with the
reference hash.  Do not put such a file on a camera.

New code and the web page lie in .rodata 0x91B860.. (unused copy of the Wi-Fi
chip's firmware, notes/net_space.md); variables in unused .bss 0xC14C21DC..
Network name and password: private/wifi.json, made once with random digits."""
import hashlib
import json
import os
import secrets
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE]
import build_film as BF                                           # noqa: E402
import cc                                                         # noqa: E402
import labels                                                     # noqa: E402
import m1codec as mc                                              # noqa: E402
import m1patch as mp                                              # noqa: E402
import nd1res as R                                                # noqa: E402
import playfast                                                   # noqa: E402
import qr                                                         # noqa: E402
from fwsym import SYM                                             # noqa: E402

AREA, AREA_END = 0x91B860, 0x989280
RAM, RAM_SIZE = 0xC14C21DC, 4224
VERSION = b"3.2-f2\0"
URL = "http://192.168.0.10/"

TEXTS = {                                                         # in addition to the film labels
    "CHS": {289: "传照片到手机", 83: "1 等几秒再扫码，加入相机 Wi-Fi", 199: "2 再扫一次，打开照片"},
    "CHT": {289: "傳照片到手機", 83: "1 等 5 秒再掃碼，加入 Wi-Fi", 199: "2 再掃一次，打開照片"},
    "ENG": {289: "Photos to Phone", 83: "1 Wait a moment, then scan to join", 199: "2 Scan again to open the photos"},
}

# official word -> what it becomes: a branch to one of our functions, or a value
HOOKS = [
    ("text", 0x07D564, 0xEA000648, "b", "live_half_v", "end of the half press job"),
    ("text", 0x07D668, 0xEB0006B5, "bl", "live_shot", "full press job: the whole shot"),
    ("text", 0x121EB4, 0xEBFF400F, "bl", "live_append_v", "save task of the normal photos: close the file"),
    ("text", 0x0336FC, 0xEB02F9FD, "bl", "live_append", "card write task of the HDR photos: close the file"),
    ("text", 0x095654, 0xEBFFCF2E, "bl", "live_append1", "second place that closes such a file"),
    ("text", 0x08F9BC, 0x1D54E400, "=", 0x1D203C00, "end of the still work area, 3.3 MB lower"),
    ("text", 0x0908C8, 0x1D54E400, "=", 0x1D203C00, "the same, second place"),
    ("text", 0x09D55C, 0x07553900, "=", 0x07480F00, "the same, divided by 4: picture that stands on the screen while the mode changes"),
    ("text", 0x09F3AC, 0x07553900, "=", 0x07480F00, "the same: picture shown after a multiple exposure"),
    ("text", 0x0911E8, 0x07553900, "=", 0x07480F00, "the same: limit for HDR"),
    ("text", 0x17C358, 0xEB07D266, "bl", "tap_v", "Connection Setup: finger lifted"),
    ("text", 0x185E74, 0xEBFF1E15, "bl", "page_v", "hotspot page: last text"),
    ("text", 0x18624C, 0x00185880, "=", "photos_state", "hotspot page: redraw of the state text"),
    ("text", 0x17C6C8, 0x00834977, "=", 0x0083496D, "Connection Setup: Wi-Fi symbol instead of the app's QR code"),
    ("text", 0x14F5B0, 0xE5940008, "b", "http_v", "web request"),
]


def secret():
    if os.environ.get("M1_TEST_PASSWORD"):
        return {"name": "YI-M1", "password": "23456789"}
    p = os.path.join(ROOT, "private", "wifi.json")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            json.dump({"name": "YI-M1", "password": "".join(secrets.choice("23456789") for _ in range(8))}, f)
    with open(p) as f:
        return json.load(f)


def qr_words(text, level):
    m = qr.encode(text, level)
    assert qr.decode(m) == text
    n = len(m)
    return struct.pack("<%dI" % (n + 1), n, *(int("".join(map(str, r)).ljust(32, "0"), 2) for r in m)), n


def program(extra_defines=None):
    """-> (blob for AREA, symbols, listing object)"""
    s = secret()
    join = "WIFI:T:WPA;S:%s;P:%s;;" % (s["name"], s["password"])
    files = {}
    for k, n in (("web_index", "index.html"), ("web_wasm", "live.wasm")):
        with open(os.path.join(ROOT, "src", "f2", "page", n), "rb") as f:
            files[k] = f.read()
    files["qr_join"], n1 = qr_words(join, "L")
    files["qr_open"], n2 = qr_words(URL, "M")
    assert n1 == n2 == 25, (n1, n2)
    data, at, sym = b"", AREA + 0x3000, dict(SYM)                 # 12 KB for the code
    for k in ("qr_join", "qr_open", "web_wasm", "web_index"):
        if k.startswith("web"):                                   # odd address: the web server then copies with the CPU, never by DMA
            data += b"\0"                                        # from this part of the memory (notes/net_http.md)
        sym[k] = at + len(data)
        data += files[k]
        data += b"\0" * (-len(data) % 16)
    d = {"NET_NAME": '"%s"' % s["name"], "NET_PASS": '"%s"' % s["password"], "WEB_INDEX_SIZE": len(files["web_index"]), "WEB_WASM_SIZE": len(files["web_wasm"])}
    d.update(extra_defines or {})
    keep = sorted({t for *_, k, t, _ in HOOKS if isinstance(t, str)}) + ["live_step", "live_task", "live_start", "plus_load"]
    o = cc.build([os.path.join(ROOT, "src", "f2", f) for f in ("live.c", "plus.c", "net.c")], AREA, sym, ram=RAM, ram_size=RAM_SIZE, defines=d, keep=keep)
    assert len(o.data) <= 0x3000, "code too long: %d" % len(o.data)
    blob = o.data + b"\0" * (0x3000 - len(o.data)) + data
    assert AREA + len(blob) <= AREA_END, "program and page are too long: %d bytes, only %d fit" % (len(blob), AREA_END - AREA)
    return blob, o


def words(o):
    out = []
    for seg, at, old, kind, t, what in HOOKS:
        v = o.sym[t] if isinstance(t, str) else t
        if kind != "=":
            d = v - at - 8
            assert d % 4 == 0 and abs(d) < 0x2000000
            v = (0xEB000000 if kind == "bl" else 0xEA000000) | (d >> 2) & 0xFFFFFF
        out.append((seg, at, struct.pack("<I", old), struct.pack("<I", v), what))
    return out


def resource(rec):
    # Only CHS and CHT can be selected on 3.2-cn (notes/text_spec.md); ENG as a reserve.  The other nine stay official.
    lab = {k: {**BF.LABELS.get(k, BF.LABELS[None]), **v} for k, v in TEXTS.items()}
    h = hashlib.sha256(rec + repr((sorted(lab.items()), BF.STYLES)).encode())
    for n in (os.path.join(HERE, "labels.py"), os.path.join(HERE, "nd1res.py"), labels.FONT):
        with open(n, "rb") as f:
            h.update(f.read())
    p = os.path.join(cc.CACHE, "nd1_%s.bin" % h.hexdigest()[:32])   # 16 s of work, used by several tests
    if os.path.exists(p):
        with open(p, "rb") as f:
            new = f.read()
        if len(new) == len(rec) and not R.check(new):
            return new
    new = labels.apply(rec, lab, BF.STYLES)
    os.makedirs(cc.CACHE, exist_ok=True)
    with open(p + ".%d" % os.getpid(), "wb") as f:
        f.write(new)
    os.replace(p + ".%d" % os.getpid(), p)
    return new


def pack(job):
    """one segment: official stream -> stream of the same length with the edits"""
    seg, stream, blob, items = job
    st = mp.Stream(seg, stream)
    for va, old, b, what in items:
        if old and bytes(st.raw[va - st.va:va - st.va + len(old)]) != old:
            sys.exit("unexpected official bytes at %#x" % va)
    if seg == "rodata":
        import bulk
        out, rep, filler = bulk.fit(st, AREA - st.va, 0x9AFDEA - st.va, blob)
        print("rodata %#x  %d bytes of code and web page, filler %s" % (AREA, len(blob), filler))
        st = mp.Stream(seg, out)
    out, _ = mp.patch(st, [(va - st.va, b) for va, _, b, _ in items])
    assert len(out) == mc.STREAMS[seg]["clen"]
    return seg, bytes(out)


def main():
    with open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb") as f:
        raw = f.read()
    if mc.sha256(raw) != mc.OFFICIAL_SHA256:
        sys.exit("the official file has the wrong hash")
    fw = mc.Firmware(raw)
    nd1 = bytes(fw.rec("ND1").body)
    fw.rec("ND1").body[:] = resource(nd1[:R.SIZE]) + nd1[R.SIZE:]

    blob, o = program()
    edits = {"text": [(va, None, b, what) for _, va, b, what in BF.films.patches()], "rodata": []}
    for seg, va, old, new, what in BF.SMALL:
        edits[seg].append((va, bytes.fromhex(old), VERSION if va == 0x834674 else bytes.fromhex(new), what))
    for seg, va, old, new, what in words(o):
        edits[seg].append((va, old, new, what))
    edits["text"] += playfast.patches()
    main_rec = fw.rec("MAIN")
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(2) as ex:                            # the two segments do not depend on each other
        for seg, out in ex.map(pack, [(seg, bytes(fw.stream(seg)), blob, items) for seg, items in edits.items()]):
            p = mc.STREAMS[seg]
            main_rec.body[p["off"]:p["off"] + p["clen"]] = out
    for seg, items in edits.items():
        for va, _, b, what in sorted(items):
            print("%-7s %#x  %3d bytes  %s" % (seg, va, len(b), what))
    print("code %d bytes" % len(o.data))
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "3_live", "firmware.bin")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = fw.build()
    with open(path, "wb") as f:
        f.write(data)
    with open(os.path.join(os.path.dirname(os.path.abspath(path)), "program.lst"), "w", encoding="utf-8") as f:
        f.write(cc.listing(o))
    print(path, len(data), mc.sha256(data))


if __name__ == "__main__":
    main()

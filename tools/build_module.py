#!/usr/bin/env python3
"""Module for the flashed 3.2-f2: Live Photo with the 1.5 s before the shot, sound, on/off label on the screen.
Also: film looks and a place for an own LUT, date in the photo, film roll, 3:4 pictures, 2 in 1, contact sheet, effects, menu pages.
Writes build/4_module/M1PLUS.BIN (goes into the root folder of the card), its listing and its symbols.

Memory, all inside the 1 MB that the firmware reserves and never uses (0x015D7BA0..0x016D7B9F):
  015D8000  3.2-f2: state, index, stack of the recorder task (we go on using the task)
  015DA000  this file: header 32 bytes, code and constants (runs at the low view); behind them, only until entry() has moved it, the upper part
  015FF000  variables of the sound recorder
  01600200  1 s of stereo sound, written by the hardware round and round; then 6 s mono up to 016BBE00
  016BC000  upper part of this file: page and program for the phone, pictures; up to 016D3000
  016D3000  variables, 16 KB, not cached
The pictures lie in the 3.3 MB that 3.2-f2 has taken from the end of the still work area (1D203C00..1D54E3FF)."""
import json
import os
import re
import struct
import sys

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import cc
import fwsym

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"
OUT = ROOT + os.environ.get("M1_MODULE_OUT", "build/4_module/")
PLUS, VARS, VARSZ, SNDVAR, HIGH, HIGHSZ = 0xC15DA000, 0x416D3800, 0x4000, 0x015FF000, 0x016BC000, 0x17800
LOWEND = 0x015FF000                                         # the lower part may reach up to here
LOW = PLUS & 0x0FFFFFFF
SRC = [ROOT + os.environ.get("M1_MODULE", "src/module/") + f for f in ("entry.c", "clip.c", "snd.c", "label.c", "serve.c", "look.c", "stamp.c", "half.c", "two.c", "filter.c", "roll.c", "dump.c", "pages.c")]
MORE = dict(rcv_msg=0x1999A4, sem_take=0x198ECC, sem_give=0x198D44, dis_dsp=0x5118, ena_dsp=0x515C, free_kb=0xF3DB0, playing=0xFFD34,
            pcm_clock=0x400A74, pcm_port=0x400768, pcm_buffer=0x400CE0, codec_reg=0x408838, unit_busy_2=0x4015D0, record_2=0x11DA18, burst_sound_2=0x1644C,
            top_bar=0x129310, photo_tap=0x130684, unlock=0x312C, power_off_2=0x10A308, osd_begin=0x14D888, osd_end=0x14D89C, osd_request=0x56984, plane_word=0x51E28,
            store_item=0xA8D08, store_commit=0x2F8A0, loop_next=0x33BA0,
            film_lookup=0x3E6714, film_end=0x3E68A4, matrix_2=0x3E5C1C, converter=0x41464, converter_2=0x41468, reset_2=0x43714, page_body=0x169218,
            get_prop=0x15728C, button_draw=0x14AAA0, click_index=0x1694EC, tap_apply=0x16959C, thumbs_2=0x15FDC4, text_2=0x2EB74, set_prop=0x15A7E0,
            apply_prop=0x15CA80, slot_now=0x40A28, live_apply=0x81F04, show_pictures=0x7632C, date_fields=0x10F0E4, photo_jpeg=0x121388, shot_tilt=0xC078C,
            open_page=0x14930C, photo_draw=0x12A3EC, mode_drawn=0x12C8D8, touch_forget=0x14B544, plane_fill=0x14D730, colour_set=0x524A4, colour_load=0x52564, picture_packet=0x215EF0, photo_page_2=0x132DA0,
            whole_file=0x290D0, clock_now=0x109F50, file_seek=0x3155B8, scaler=0x2C9BD4, main_jpeg=0x2C94D0,
            get_block=0x1985A8, free_block=0x19873C, snd_msg=0x199874, job_state=0x11BF98, bytes_wait=0x11BC98, enc_said=0x11BE48, jpeg_request=0x2D08AC, photo_work_end=0x12200C,
            jpeg_size=0x2832E4, file_folder=0x333BC, file_new=0xF1BA4, file_part=0xF3AA0, pictures_left=0x808CC, number_used=0x339CC, card_look=0xF28CC,
            blk_read=0x312238, blk_size=0x312280)
LOOK = ["fx_record", "fx_photo", "fx_exposed", "fx_shown", "fx_watch", "known", "stolen", "finger", "count", "spent", "longest", "foreign", "calm", "sent_v", "two_take", "two_jpeg", "two_send", "two_written", "two_possible", "two_shown", "two_before", "two_tick", "two_fresh", "have", "under", "joining", "pairing", "sent", "written",
        "complete", "pend", "sheet", "sheet_start", "page_patches", "half_patches", "photo_msg", "official_msg", "filter_v", "finder_v", "review_v", "half_dev_v", "half_main_v", "choose_draw", "shoot_draw", "done_draw",
        "roll_on", "roll_begin", "roll_end", "roll_catch_up", "roll_closed", "roll_exposed", "pages_tick", "owed", "missed", "shots", "look_install", "look_patches", "look_button", "looks", "film_credit", "stamp_install", "stamp_patches", "stamp_v", "stamp_photo", "stamp_on", "stamp_shot", "stamp_shot_v",
        "dump", "dump_start", "dump_step", "dump_refused"] + ["look_%s_v" % n for n in
        "film matrix gamma conv job reset set page value last new press tap count thumbs text letter".split()]


def flashed():
    """addresses of the functions of 3.2-f2 from the listing made with the flashed file"""
    lab, cur = {}, None
    for l in open(ROOT + "build/3_live/program.lst", encoding="utf-8"):
        m = re.match(r"(\w+):\s*$", l)
        if m:
            cur = m[1]
        elif cur and re.match(r"\s+[0-9a-f]{8}\s", l):
            lab.setdefault(cur, int(l.split()[0], 16))
            cur = None
    return lab


def jump(op, at, to):
    return op << 24 | (to - at - 8) >> 2 & 0xFFFFFF


def build(extra=None):
    f2 = flashed()
    page = open(ROOT + "src/module/page/index.html", "rb").read()
    wasm = open(ROOT + "src/module/page/live.wasm", "rb").read()
    d = dict(BSS="%#xu" % VARS, BSS_SIZE="%#xu" % VARSZ, SNDVAR="%#xu" % SNDVAR, WEB_INDEX_SIZE="%du" % len(page), WEB_WASM_SIZE="%du" % len(wasm),
             F2_STEP="%#x" % f2["live_step"], OLD_STEP="0xE92D4FF0",
             OLD_HALF="%#x" % jump(0xEA, 0x7D564, f2["live_half_v"]), OLD_SHOT="%#x" % jump(0xEB, 0x7D668, f2["live_shot"]),
             OLD_CLOSE="%#x" % jump(0xEB, 0x121EB4, f2["live_append_v"]), OLD_WEB="%#x" % jump(0xEA, 0x14F5B0, f2["http_v"]), **(extra or {}))
    keep = "entry install start_soon tapped live_bar patches half_v shot_v exposure_v encoder_v closed_v next_v wanted_v burst_v bar_v tick_v tap_v web_v lvback_v off_v step start gui_tick live_bar idx clips next drawn".split() + LOOK
    high, up = b"", {}                                      # what the program finds by its name alone lies in the upper part
    for name, blob in [("web_index", page), ("web_wasm", wasm), ("dots", open(ROOT + os.environ.get("M1_MODULE", "src/module/") + "pages_dots.bin", "rb").read())]:
        up[name] = HIGH + len(high)
        high += blob + b"\0" * (-len(blob) % 4)
    assert len(high) <= HIGHSZ, "upper part too long"
    d.update(HIGH="%#xu" % HIGH, HIGH_SIZE="%du" % len(high))
    end = LOW + 0x10000
    while 1:                                                # the second time with the real end of the lower part
        o = cc.build(SRC, LOW + 32, dict(fwsym.SYM, **MORE, f2_task=f2["live_task"], f2_start=f2["live_start"], plus_low=LOW, plus_end=end, **up),
                     ram=VARS, ram_size=VARSZ, defines=d, keep=keep)
        if end == LOW + 32 + len(o.data):
            break
        end = LOW + 32 + len(o.data)
    gamma = [a for n, a in o.sym.items() if n.startswith("look_gamma") and n[-1].isdigit()]
    assert not any(a % 4 for a in gamma), "the hardware reads the gamma tables from an address divided by 4"
    body = o.data + high
    assert not len(o.data) % 4 and end <= LOWEND and o.bss[1] <= VARSZ, (hex(end), o.bss)
    assert LOW + 32 + len(body) <= HIGH, "the upper part must not lie on its own place"
    w = [0x4C50314D, 1, 32 + len(body), PLUS, o.sym["entry"] | 0xC0000000, 0, 0x32662D32, 0] + list(struct.unpack("<%dI" % (len(body) // 4), body))
    w[5] = -sum(w) & 0xFFFFFFFF
    o.patches = []
    for name in ("patches", "look_patches", "stamp_patches", "half_patches", "page_patches"):
        n = o.sym[name] - LOW - 32
        size = [z for a, z, _, m in o.map if m == name][0]
        for i in range(n, n + size, 16):
            o.patches.append(struct.unpack_from("<4I", o.data, i))
    return struct.pack("<%dI" % len(w), *w), o


def cached(extra=None):
    """build(), kept in work/cache for the same sources, builder, page and addresses of 3.2-f2: (file, object with sym, patches, bss, map, data, n, vars, varsz)"""
    import hashlib
    import pickle
    h = hashlib.sha256(repr(sorted((extra or {}).items())).encode())
    files = {os.path.join(b, n) for d in {ROOT + "src/module/", ROOT + os.environ.get("M1_MODULE", "src/module/")} for b, _, f in os.walk(d) for n in f}
    for p in sorted(files) + [ROOT + "tools/" + n for n in ("build_module.py", "cc.py", "fwsym.py")] + [ROOT + "build/3_live/program.lst"]:
        with open(p, "rb") as f:
            h.update(f.read())
    p = os.path.join(cc.CACHE, "module_%s.pkl" % h.hexdigest()[:24])
    if os.path.exists(p):
        with open(p, "rb") as f:
            return pickle.load(f)
    f, o = build(extra)
    o.n, o.vars, o.varsz = len(o.data), VARS, VARSZ
    os.makedirs(cc.CACHE, exist_ok=True)
    q = p + ".%d" % os.getpid()
    with open(q, "wb") as w:
        pickle.dump((f, o), w)
    try:
        os.replace(q, p)
    except PermissionError:                                 # another process has just written the same
        os.remove(q)
    return f, o


if __name__ == "__main__":
    data, o = build()
    os.makedirs(OUT, exist_ok=True)
    open(OUT + "M1PLUS.BIN", "wb").write(data)
    open(OUT + "module.lst", "w", encoding="utf-8", newline="\n").write(cc.listing(o))
    json.dump({k: v for k, v in o.sym.items() if k[0] != "$"}, open(OUT + "symbols.json", "w"), indent=0)
    code = sum(s for _, s in o.code)
    print("M1PLUS.BIN %d bytes: code %d, constants %d (%d free), upper part %d (%d free); variables %d of %d bytes" %
          (len(data), code, len(o.data) - code, LOWEND - LOW - 32 - len(o.data), len(data) - 32 - len(o.data), HIGHSZ - (len(data) - 32 - len(o.data)), o.bss[1], VARSZ))
    for at, old, op, to in o.patches:
        name = [n for n, v in o.sym.items() if v == to and n[0] != "$"]
        print("  %06X  %08X -> %08X  %s" % (at, old, op | (to - at - 8) >> 2 & 0xFFFFFF if op else to, "/".join(name)))

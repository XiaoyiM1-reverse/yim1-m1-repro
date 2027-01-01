#!/usr/bin/env python3
"""Build the dedicated Yi M1 MTA (互传联盟) edition of M1PLUS.BIN.

Reclaims part of the Live Photo audio buffer (0x015FF000..0x016BBFFF) so the
module has 472 KB contiguous code+rodata (LOWEND = 0x01650000) plus 432 KB
dedicated MTA scratch RAM (0x01650000..0x016BBFFF).
No reflashing of 3.2-f2 is required (PLUSMAX = 0xFD000 = 1,012 KB).

Outputs:
  build/6_mta/M1PLUS.BIN
  out/6_互传版/M1PLUS.BIN
"""
import json
import os
import re
import shutil
import struct
import sys

if not __debug__:
    raise RuntimeError("firmware integrity checks cannot be disabled with python -O")

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import cc
import fwsym

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"
OUT = ROOT + "build/6_mta/"
FINAL = ROOT + "out/6_互传版/"

PLUS = 0xC15DA000
PLUSMAX = 0xFD000
VARS, VARSZ = 0x416D3800, 0x4000
SNDVAR = 0x015FF000
HIGH, HIGHSZ = 0x016BA000, 0x19800
LOWEND = 0x01650000          # 472 KB contiguous code + constants!
MTA_RAM = 0x41650000         # 424 KB non-cached scratch RAM up to 0x416BA000
LOW = PLUS & 0x0FFFFFFF

MOD_SRC = [
    ROOT + "src/module/" + f for f in (
        "entry.c", "clip.c", "label.c", "serve.c", "look.c", "stamp.c",
        "half.c", "two.c", "filter.c", "roll.c", "dump.c", "pages.c"
    )
]
MTA_SRC = [
    ROOT + "src/mta/" + f for f in (
        "snd_stub.c", "mta_crypto.c", "mta_tls.c", "mta_proto.c",
        "mta_sock.c", "mta_wifi.c", "mta_ble.c", "mta_ui.c", "mta_dev.c"
    )
]
SRC = MOD_SRC + MTA_SRC

MORE = dict(
    rcv_msg=0x1999A4, sem_take=0x198ECC, sem_give=0x198D44, dis_dsp=0x5118, ena_dsp=0x515C,
    free_kb=0xF3DB0, playing=0xFFD34, pcm_clock=0x400A74, pcm_port=0x400768, pcm_buffer=0x400CE0,
    codec_reg=0x408838, unit_busy_2=0x4015D0, record_2=0x11DA18, burst_sound_2=0x1644C,
    top_bar=0x129310, photo_tap=0x130684, unlock=0x312C, power_off_2=0x10A308, osd_begin=0x14D888,
    osd_end=0x14D89C, osd_request=0x56984, plane_word=0x51E28, store_item=0xA8D08, store_commit=0x2F8A0,
    loop_next=0x33BA0, film_lookup=0x3E6714, film_end=0x3E68A4, matrix_2=0x3E5C1C, converter=0x41464,
    converter_2=0x41468, reset_2=0x43714, page_body=0x169218, get_prop=0x15728C, button_draw=0x14AAA0,
    click_index=0x1694EC, tap_apply=0x16959C, thumbs_2=0x15FDC4, text_2=0x2EB74, set_prop=0x15A7E0,
    apply_prop=0x15CA80, slot_now=0x40A28, live_apply=0x81F04, show_pictures=0x7632C,
    date_fields=0x10F0E4, photo_jpeg=0x121388, shot_tilt=0xC078C, open_page=0x14930C,
    photo_draw=0x12A3EC, mode_drawn=0x12C8D8, touch_forget=0x14B544, plane_fill=0x14D730,
    colour_set=0x524A4, colour_load=0x52564, picture_packet=0x215EF0, photo_page_2=0x132DA0,
    whole_file=0x290D0, clock_now=0x109F50, file_seek=0x3155B8, scaler=0x2C9BD4, main_jpeg=0x2C94D0,
    get_block=0x1985A8, free_block=0x19873C, snd_msg=0x199874, job_state=0x11BF98,
    bytes_wait=0x11BC98, enc_said=0x11BE48, jpeg_request=0x2D08AC, photo_work_end=0x12200C,
    jpeg_size=0x2832E4, file_folder=0x333BC, file_new=0xF1BA4, file_part=0xF3AA0,
    pictures_left=0x808CC, number_used=0x339CC, card_look=0xF28CC, blk_read=0x312238, blk_size=0x312280,
    usb_start=0x2FE0E8
)

LOOK = (
    "fx_record fx_photo fx_exposed fx_shown fx_watch known stolen finger count spent longest foreign "
    "calm sent_v two_take two_jpeg two_send two_written two_possible two_shown two_before two_tick "
    "two_fresh have under joining pairing sent written complete pend sheet sheet_start page_patches "
    "half_patches photo_msg official_msg filter_v finder_v review_v half_dev_v half_main_v choose_draw "
    "shoot_draw done_draw roll_on roll_begin roll_end roll_catch_up roll_closed roll_exposed pages_tick "
    "owed missed shots look_install look_patches look_button looks film_credit stamp_install "
    "stamp_patches stamp_v stamp_photo stamp_on stamp_shot stamp_shot_v dump dump_start dump_step "
    "dump_refused mta_st mta_start_scan mta_start_send mta_stop mta_step m1_ble_scan m1_ble_handshake "
    "m1_wifi_start_ap m1_wifi_stop_ap m1_wifi_state m1_tcp_listen mta_tls_accept mta_http_send_zip "
    "mta_build_p2p_info usb_mode_v dev_usb_mode dev_hdmi_live dev_http_request dev_start_uvc_live "
    "mta_log_ptr mta_log_size"
).split() + ["look_%s_v" % n for n in "film matrix gamma conv job reset set page value last new press tap count thumbs text letter".split()]


def flashed():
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


def build():
    f2 = flashed()
    page = open(ROOT + "src/module/page/index.html", "rb").read()
    wasm = open(ROOT + "src/module/page/live.wasm", "rb").read()
    d = dict(
        BSS="%#xu" % VARS,
        BSS_SIZE="%#xu" % VARSZ,
        SNDVAR="%#xu" % SNDVAR,
        MTA_RAM="%#xu" % MTA_RAM,
        HAVE_MTA="1",
        WEB_INDEX_SIZE="%du" % len(page),
        WEB_WASM_SIZE="%du" % len(wasm),
        F2_STEP="%#x" % f2["live_step"],
        OLD_STEP="0xE92D4FF0",
        OLD_HALF="%#x" % jump(0xEA, 0x7D564, f2["live_half_v"]),
        OLD_SHOT="%#x" % jump(0xEB, 0x7D668, f2["live_shot"]),
        OLD_CLOSE="%#x" % jump(0xEB, 0x121EB4, f2["live_append_v"]),
        OLD_WEB="%#x" % jump(0xEA, 0x14F5B0, f2["http_v"]),
    )
    keep = (
        "entry install start_soon tapped live_bar patches half_v shot_v exposure_v encoder_v "
        "closed_v next_v wanted_v burst_v bar_v tick_v tap_v web_v lvback_v off_v step start "
        "gui_tick live_bar idx clips next drawn"
    ).split() + LOOK

    high, up = b"", {}
    for name, blob in [
        ("web_index", page),
        ("web_wasm", wasm),
        ("dots", open(ROOT + "src/module/pages_dots.bin", "rb").read()),
    ]:
        up[name] = HIGH + len(high)
        high += blob + b"\0" * (-len(blob) % 4)
    assert len(high) <= HIGHSZ, "upper part too long"
    d.update(HIGH="%#xu" % HIGH, HIGH_SIZE="%du" % len(high))

    end = LOW + 0x20000
    while True:
        o = cc.build(
            SRC, LOW + 32,
            dict(fwsym.SYM, **MORE, f2_task=f2["live_task"], f2_start=f2["live_start"],
                 plus_low=LOW, plus_end=end, **up),
            ram=VARS, ram_size=VARSZ, defines=d, keep=keep
        )
        if end == LOW + 32 + len(o.data):
            break
        end = LOW + 32 + len(o.data)

    body = o.data + high
    assert not len(o.data) % 4, "lower part not 4-byte aligned"
    assert end <= LOWEND, f"lower part overflow: {hex(end)} > {hex(LOWEND)}"
    assert o.bss[1] <= VARSZ, f"bss overflow: {o.bss[1]} > {VARSZ}"
    assert 32 + len(body) <= PLUSMAX, f"M1PLUS.BIN exceeds PLUSMAX: {32 + len(body)} > {PLUSMAX}"
    assert LOW + 32 + len(body) <= HIGH, "upper part overlaps its destination"

    w = [0x4C50314D, 1, 32 + len(body), PLUS, o.sym["entry"] | 0xC0000000, 0, 0x32662D32, 0] + \
        list(struct.unpack("<%dI" % (len(body) // 4), body))
    w[5] = -sum(w) & 0xFFFFFFFF
    data = struct.pack("<%dI" % len(w), *w)

    os.makedirs(OUT, exist_ok=True)
    os.makedirs(FINAL, exist_ok=True)
    open(OUT + "M1PLUS.BIN", "wb").write(data)
    shutil.copy2(OUT + "M1PLUS.BIN", FINAL + "M1PLUS.BIN")
    json.dump({k: v for k, v in o.sym.items() if k[0] != "$"}, open(OUT + "symbols.json", "w"), indent=0)

    code = sum(s for _, s in o.code)
    print(f"MTA M1PLUS.BIN: {len(data)} bytes ({len(data)/1024:.1f} KB) / PLUSMAX {PLUSMAX} bytes")
    print(f"  code {code} B, consts {len(o.data)-code} B ({LOWEND - LOW - 32 - len(o.data)} B free in low area)")
    print(f"  upper {len(high)} B ({HIGHSZ - len(high)} B free), bss {o.bss[1]} / {VARSZ} B")
    print(f"  MTA scratch RAM: 0x{MTA_RAM:08X}..0x{HIGH | 0x40000000:08X} ({(HIGH | 0x40000000) - MTA_RAM} B)")
    print(f"  copied to {FINAL}M1PLUS.BIN")


if __name__ == "__main__":
    build()

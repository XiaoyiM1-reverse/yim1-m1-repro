#!/usr/bin/env python3
"""Graft USB + HDMI + Android MTA + Wi-Fi Debug onto author's new 3.2+ (3.2-f3) M1PLUS.BIN.

IMPORTANT: Author's 3.2+ M1PLUS.BIN embeds an independent "ADRP" AirDrop overlay
at file offset hdr[7] (0x58600, size 0x559E4 = 350,692 B, 32-bit sum == 0).
AirDrop (0x015F7A34) reads (hdr[2] - hdr[7]) bytes from hdr[7] and verifies
magic=="ADRP", adrp[1]==remaining, and sum==0. Therefore our extension MUST be
placed BETWEEN orig_main and orig_adrp, with hdr[7] updated to ADRP_OFF!

Memory layout inside PLUSMAX = 0xFD000 (1,036,288 B):
  0x015DA000..0x016325FF  Author's 3.2+ main module (361,984 B, 0x58600)
  0x01632600..0x0164FEFF  Our chained extension (code + rodata + 2bpp ZH font, <= 121,088 B)
                          header entry = 0xC1632604, preceded by "3-f3" at 0x01632600
  0x0164FF00..0x016A58E3  Author's untouched "ADRP" overlay (350,692 B, hdr[7]=0x75F00)
  0x416A5900..0x416A77FF  Our extension .bss
  0x416A7800..0x416AFFFF  Our MTA scratch RAM (< 0x416B0000)
  0x416B0000..0x416D1A4F  Author's upper copy (untouched!)
  0x416D3000..0x416D6FFF  Author's .bss (untouched!)

Outputs:
  build/7_32plus_mta/M1PLUS.BIN
  out/7_3.2+增强版/M1PLUS.BIN
  out/7_3.2+增强版/firmware.bin  (3.2-f3)
"""
import hashlib
import json
import os
import shutil
import struct
import sys
import zipfile

if not __debug__:
    raise RuntimeError("firmware integrity checks cannot be disabled with python -O")

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import build_mta
import cc
import fwsym

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"
ORIG_DIR = ROOT + "work/32plus_orig/"
ORIG_ZIP = ROOT + "official/小蚁M1_3.2+_安装包.zip"
ORIG_M1PLUS_SHA = "99a838893d2635713c2570c36df8e3847f59fbac1080806389069c1becc501da"
ORIG_FW_SHA = "c3fbfc8875e734e68c2e18688a6dd17ddfe3687257bf85c9c72da93ac5a2d84a"
OUT = ROOT + "build/7_32plus_mta/"
FINAL = ROOT + "out/7_3.2+增强版/"

PLUS = 0xC15DA000
PLUS_LOW = PLUS & 0x0FFFFFFF      # 0x015DA000
PLUSMAX = 0xFD000
EXT_BASE = 0x01632600             # Right after author's orig_main (0x58600)
ADRP_OFF = 0x75F00                # New file offset of untouched "ADRP" overlay (VA 0x0164FF00)
EXT_MAX = (PLUS_LOW + ADRP_OFF) - EXT_BASE   # 0x1D900 = 121,088 B
EXT_BSS = 0x416A5900              # Strictly after ADRP end (0x416A58E4)
EXT_BSS_SZ = 0x1F00               # 7,936 B (0x416A5900..0x416A77FF)
MTA_RAM = 0x416A7800              # 0x416A7800..0x416AFFFF (34 KB, strictly < 0x416B0000!)

SRC = [
    ROOT + "src/mta/" + f for f in (
        "ext32plus.c", "mta_crypto.c", "mta_tls.c", "mta_proto.c",
        "mta_sock.c", "mta_wifi.c", "mta_ble.c", "mta_ui.c", "mta_dev.c"
    )
]

SYMS = dict(
    fwsym.SYM,
    **build_mta.MORE,
    author_bar_v=0x015DA354,
    author_tick_v=0x015DA36C,
    author_tap_v=0x015DA384,
)

KEEP = (
    "ext_entry ext_begin ext_tick ext_tick_v ext_http_filter ext_web_v ext_pmsg_filter ext_pmsg_v "
    "dev_usb_mode dev_hdmi_live dev_http_request dev_start_usb_nb mta_st mta_start_scan "
    "mta_start_send mta_start_send_dev mta_set_target_file dev_apply_usb_mode "
    "ext_4004_enter ext_4004_draw ext_4004_msg ext_4004_exit ext_snd_pcm_buf usb_sel_v usb_plug_v usb_unplug_v usb_ui_v usb_1d00_v usb_pgsw_v wifi_stop_v dev_wifi_force_stop dev_wifi_sess_guard dev_keep_wifi dev_uvc_ep0_hook dev_uvc_cfgdesc_hook dev_usb_setup_hook dev_uvc_tx_hook mta_stop mta_step mta_tick mta_get_dev_label "
    "mta_log_ptr mta_log_size m1_wifi_install_cpu2_p2p_hook m1_wifi_set_p2p_enable m1_wifi_get_cpu2_p2p_status "
    "m1_ble_scan m1_ble_handshake m1_wifi_start_ap m1_wifi_stop_ap m1_wifi_state "
    "g_orig_web g_orig_pmsg"
).split()


def verify_adrp_overlay(img: bytes):
    adrp_off = struct.unpack_from("<I", img, 0x1C)[0]
    rem = len(img) - adrp_off
    assert adrp_off == ADRP_OFF, f"hdr[7] adrp_off=0x{adrp_off:x} != 0x{ADRP_OFF:x}"
    assert 0 < rem <= 0x80000, f"ADRP remaining {rem} out of range (max 0x80000)"
    assert (rem & 3) == 0, f"ADRP remaining {rem} not 4-byte aligned"
    magic, adrp_sz = struct.unpack_from("<2I", img, adrp_off)
    assert magic == 0x50524441, f"bad ADRP magic 0x{magic:08x} (expect 'ADRP')"
    assert adrp_sz == rem, f"ADRP size 0x{adrp_sz:x} != remaining 0x{rem:x}"
    asum = sum(struct.unpack_from(f"<{rem//4}I", img, adrp_off)) & 0xFFFFFFFF
    assert asum == 0, f"bad ADRP 32-bit sum 0x{asum:08x}"


def verify_32f3_image(img: bytes):
    assert len(img) <= PLUSMAX, f"size {len(img)} > PLUSMAX {PLUSMAX}"
    assert (len(img) & 3) == 0, "not 4-byte aligned"
    magic, ver, sz, load, entry, csum, tag = struct.unpack("<7I", img[:28])
    assert magic == 0x4C50314D, f"bad magic 0x{magic:08x}"
    assert ver == 1, f"bad ver {ver}"
    assert sz == len(img), f"bad size {sz} != {len(img)}"
    assert load == PLUS, f"bad load 0x{load:08x}"
    assert load + 0x20 <= entry < load + len(img), f"entry out of range 0x{entry:08x}"
    assert (entry & 3) == 0, f"entry not 4-byte aligned 0x{entry:08x}"
    assert tag == 0x32662D32, f"bad tag 0x{tag:08x} (expect '2-f2')"
    entry_off = entry - load
    pre_tag = struct.unpack("<I", img[entry_off - 4 : entry_off])[0]
    assert pre_tag == 0x33662D33, f"bad *(entry-4) 0x{pre_tag:08x} (expect '3-f3')"
    s = sum(struct.unpack(f"<{len(img)//4}I", img)) & 0xFFFFFFFF
    assert s == 0, f"bad 32-bit sum 0x{s:08x}"
    verify_adrp_overlay(img)


def ensure_orig_files():
    orig_path = ORIG_DIR + "M1PLUS.BIN"
    fw_path = ORIG_DIR + "firmware.bin"
    def valid(path, expected):
        if not os.path.exists(path):
            return False
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        if digest != expected:
            raise RuntimeError(f"cached base file has unexpected SHA-256: {path}")
        return True

    if valid(orig_path, ORIG_M1PLUS_SHA) and valid(fw_path, ORIG_FW_SHA):
        return orig_path, fw_path
    assert os.path.exists(ORIG_ZIP), f"missing {ORIG_DIR} and archive {ORIG_ZIP}"
    os.makedirs(ORIG_DIR, exist_ok=True)
    with zipfile.ZipFile(ORIG_ZIP) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            data = z.read(info)
            digest = hashlib.sha256(data).hexdigest()
            if digest == ORIG_M1PLUS_SHA and not os.path.exists(orig_path):
                with open(orig_path, "wb") as f:
                    f.write(data)
            elif digest == ORIG_FW_SHA and not os.path.exists(fw_path):
                with open(fw_path, "wb") as f:
                    f.write(data)
    if not valid(orig_path, ORIG_M1PLUS_SHA):
        raise RuntimeError(f"M1PLUS.BIN ({ORIG_M1PLUS_SHA[:12]}...) not found in {ORIG_ZIP}")
    if not valid(fw_path, ORIG_FW_SHA):
        raise RuntimeError(f"firmware.bin ({ORIG_FW_SHA[:12]}...) not found in {ORIG_ZIP}")
    print(f"Auto-extracted author 3.2+ base files from {ORIG_ZIP} -> {ORIG_DIR}")
    return orig_path, fw_path


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(FINAL, exist_ok=True)

    orig_path, fw_path = ensure_orig_files()

    orig = open(orig_path, "rb").read()
    orig_adrp_off = struct.unpack_from("<I", orig, 0x1C)[0]
    assert orig_adrp_off == 0x58600, f"unexpected orig hdr[7]=0x{orig_adrp_off:x}"
    orig_main = orig[:orig_adrp_off]
    orig_adrp = orig[orig_adrp_off:]
    assert EXT_BASE == PLUS_LOW + orig_adrp_off, "EXT_BASE must immediately follow orig_main"

    defines = dict(
        MTA_RAM="%#xu" % MTA_RAM,
        EXT32PLUS="1",
        HAVE_MTA="1",
        BSS="%#xu" % EXT_BSS,
        BSS_SIZE="%#xu" % EXT_BSS_SZ,
    )

    end = EXT_BASE + EXT_MAX
    while True:
        o = cc.build(
            SRC, EXT_BASE,
            dict(SYMS, ext_end=end),
            ram=EXT_BSS, ram_size=EXT_BSS_SZ,
            defines=defines, keep=KEEP,
        )
        if end == EXT_BASE + len(o.data):
            break
        end = EXT_BASE + len(o.data)

    ext_bin = o.data
    assert EXT_BASE + len(ext_bin) <= PLUS_LOW + ADRP_OFF, (
        f"ext end 0x{EXT_BASE+len(ext_bin):08x} > ADRP start 0x{PLUS_LOW+ADRP_OFF:08x}"
    )
    assert len(ext_bin) <= EXT_MAX, f"ext {len(ext_bin)} > {EXT_MAX}"
    assert o.bss[1] <= EXT_BSS_SZ, f".bss {o.bss[1]} > {EXT_BSS_SZ}"
    assert (PLUS_LOW + ADRP_OFF + len(orig_adrp)) <= (EXT_BSS & 0x0FFFFFFF), (
        f"ADRP end 0x{PLUS_LOW+ADRP_OFF+len(orig_adrp):08x} overlaps EXT_BSS 0x{EXT_BSS:08x}"
    )
    assert EXT_BSS + EXT_BSS_SZ <= MTA_RAM, "EXT_BSS overlaps MTA_RAM"
    assert MTA_RAM + 0x8800 <= 0x416B0000, "MTA_RAM overlaps author's 0x416B0000"

    # Verify entry symbol is right after "3-f3" tag at EXT_BASE
    entry_va = o.sym["ext_entry"]
    assert entry_va == EXT_BASE + 4, f"ext_entry=0x{entry_va:08x}, expected 0x{EXT_BASE+4:08x}"
    pre_tag = struct.unpack("<I", ext_bin[0:4])[0]
    assert pre_tag == 0x33662D33, f"first word 0x{pre_tag:08x} != '3-f3'"

    # Combine: orig_main + ext_bin + pad_to_ADRP_OFF + untouched orig_adrp
    pad_len = ADRP_OFF - orig_adrp_off - len(ext_bin)
    assert pad_len >= 0
    combined = bytearray(orig_main) + bytearray(ext_bin) + bytearray(pad_len) + bytearray(orig_adrp)
    while len(combined) & 3:
        combined.append(0)

    # Relocate author's Live Photo audio ring (originally DMA=0x01612200, MONO=0x01641200..0x016AFE00)
    # out of our extension/ADRP/BSS/RAM into the top 640 KB of clip RING (0x1D203C00..0x1D54E400):
    #   RINGSZ_NEW = 0x2A8000 (0x1D203C00..0x1D4ABC00, ~6.5 s of live view JPEGs)
    #   DMA_NEW    = 0x1D4B0000 (192,000 B = 0x2EE00, ends 0x1D4DEE00; 17 KB guard)
    #   MONO_NEW   = 0x1D4DF000 (453,632 B = 0x6EC00, ends 0x1D54DC00;  2 KB guard)
    #   MONO_NEW - DMA_NEW == 0x2F000 (unchanged, so take() offset imm needs no change!)
    snd_pcm_va = o.sym["ext_snd_pcm_buf"]
    snd_pcm_bl = 0xEB000000 | (((snd_pcm_va - 0x015E04E8 - 8) >> 2) & 0xFFFFFF)
    for va, expected, new_word, name in (
        (0x015DDA18, 0xFFCB57FF, 0xFFD57FFF, "place: -(RINGSZ+1)"),
        (0x015DEF78, 0xE3A02B2A, 0xE3A02902, "clip: mov r2, #0x8000"),
        (0x015DEF7C, 0xE382270D, 0xE382282A, "clip: orr r2, r2, #0x2a0000"),
        (0x015DF988, 0x01612200, 0x1D4B0000, "snd_yield: DMA"),
        (0x015E00C4, 0x01612200, 0x1D4B0000, "snd_step: DMA"),
        (0x015E00C8, 0xFE9EDE00, 0xE2B50000, "snd_step: -DMA"),
        (0x015E00D0, 0xFEA1CC00, 0xE2B7EE00, "snd_step: DMASZ-DMA"),
        (0x015E0298, 0x41612200, 0x5D4B0000, "take: VIEW+DMA"),
        (0x015E04E8, 0xEBB881FC, snd_pcm_bl, "prepare: bl ext_snd_pcm_buf"),
        (0x015E0538, 0x00584880, 0x0752C000, "prepare: DMA>>2"),
        (0x015E05BC, 0x41641200, 0x5D4DF000, "snd_zero: VIEW+MONO"),
        (0x015E0764, 0xE3A00C12, 0xE3A00ADF, "snd_range: mov r0, #0xdf000"),
        (0x015E076C, 0xE3800759, 0xE3800575, "snd_range: orr r0, r0, #0x1d400000"),
        (0x015E07C0, 0x016AFE01, 0x1D54DC01, "snd_range: SNDEND+1"),
    ):
        off = va - PLUS_LOW
        got = struct.unpack_from("<I", combined, off)[0]
        assert got == expected, f"{name} at 0x{va:08x}: got 0x{got:08x}, expected 0x{expected:08x}"
        struct.pack_into("<I", combined, off, new_word)
        print(f"  reloc {name:34s} (0x{va:08X}): 0x{got:08X} -> 0x{new_word:08X}")

    # Patch ALL FOUR literal-pool callback slots of author's Page 0x4004 (AirDrop swipe-up entry)
    for slot_va, expected, sym_name in (
        (0x015DC7FC, 0x015F781D, "ext_4004_enter"),
        (0x015DC7F4, 0x015F7875, "ext_4004_draw"),
        (0x015DC7F8, 0x015F78F9, "ext_4004_msg"),
        (0x015DC800, 0x015F7989, "ext_4004_exit"),
    ):
        slot_off = slot_va - PLUS_LOW
        got = struct.unpack_from("<I", combined, slot_off)[0]
        assert got == expected, f"{sym_name} slot at 0x{slot_va:08x}: got 0x{got:08x}, expected 0x{expected:08x}"
        new_fn = o.sym[sym_name]
        struct.pack_into("<I", combined, slot_off, new_fn)
        print(f"  patched {sym_name} (0x{slot_va:08X}): 0x{got:08X} -> 0x{new_fn:08X}")

    total_len = len(combined)
    new_entry = entry_va | 0xC0000000
    struct.pack_into("<I", combined, 0x08, total_len)
    struct.pack_into("<I", combined, 0x10, new_entry)
    struct.pack_into("<I", combined, 0x1C, ADRP_OFF)
    struct.pack_into("<I", combined, 0x14, 0)
    words = struct.unpack(f"<{total_len//4}I", combined)
    csum = (-sum(words)) & 0xFFFFFFFF
    struct.pack_into("<I", combined, 0x14, csum)

    img = bytes(combined)
    verify_32f3_image(img)

    out_bin = OUT + "M1PLUS.BIN"
    open(out_bin, "wb").write(img)
    json.dump({k: v for k, v in o.sym.items() if k[0] != "$"}, open(OUT + "symbols.json", "w"), indent=0)
    shutil.copy2(out_bin, FINAL + "M1PLUS.BIN")
    shutil.copy2(fw_path, FINAL + "firmware.bin")

    code = sum(s for _, s in o.code)
    print(f"3.2+ Enhanced M1PLUS.BIN: {total_len} bytes ({total_len/1024:.1f} KB) / PLUSMAX {PLUSMAX} bytes")
    print(f"  orig main  : {len(orig_main)} B (0x{PLUS_LOW:X}..0x{PLUS_LOW+len(orig_main)-1:X})")
    print(f"  ext code+ro: {len(ext_bin)} B (code {code} B, consts {len(ext_bin)-code} B) / {EXT_MAX} B ({EXT_MAX-len(ext_bin)} B free)")
    print(f"  ADRP ovl   : {len(orig_adrp)} B at off 0x{ADRP_OFF:X} (VA 0x{PLUS_LOW+ADRP_OFF:X}..0x{PLUS_LOW+ADRP_OFF+len(orig_adrp)-1:X}, hdr[7] updated & sum==0 OK)")
    print(f"  ext .bss   : {o.bss[1]} B / {EXT_BSS_SZ} B (at 0x{EXT_BSS:X})")
    print(f"  MTA RAM    : 0x{MTA_RAM:X}..0x{MTA_RAM+0x8800-1:X} (author .bss at 0x416D3000)")
    print(f"  entry      : 0x{new_entry:08X} (pre-tag '3-f3' verified, csum OK)")
    print(f"  copied to  : {FINAL}M1PLUS.BIN & firmware.bin")


if __name__ == "__main__":
    main()

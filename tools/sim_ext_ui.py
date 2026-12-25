#!/usr/bin/env python3
"""Visual render & touch hit-test simulator for src/mta/ext32plus.c (0x0B00 sub=0x32).

Parses exact 2bpp anti-aliased Chinese + ASCII font straight from
src/mta/ext_zh_font.h and matches author's exact 3-level CLUT ramps.
"""
import os
import re
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_H = os.path.join(ROOT, "src", "mta", "ext_zh_font.h")
OUT_DIR = r"C:\Users\xiaolu\.gemini\antigravity\brain\ceacb8e6-3607-403c-aa48-4186c54d3f31\scratch"
SYS_ZH = r"C:\Windows\Fonts\msyh.ttc"

SCREEN_W, SCREEN_H = 720, 480

# Exact CLUT palette indices -> approximate RGB for visual check
PALETTE = {
    0x00: (0, 0, 0),
    0x16: (34, 38, 44),     # C_BG_RIGHT
    0x30: (78, 84, 92),     # C_DIV_SUB
    0x35: (48, 56, 68),     # C_HDR_BG / grey ramp[0]
    0x57: (26, 30, 38),     # sidebar inactive
    0x97: (132, 138, 146),  # C_LINE
    0xA1: (96, 102, 112),   # grey ramp[1]
    0xB9: (96, 100, 106),   # white ramp[0]
    0xBB: (155, 160, 168),  # grey ramp[2]
    0xD0: (176, 180, 186),  # white ramp[1]
    0xD6: (245, 245, 245),  # active tab bg
    0xDB: (244, 244, 244),  # white ramp[2]
    0xE1: (116, 94, 42),    # amber ramp[0]
    0xE2: (192, 148, 46),   # amber ramp[1]
    0xE3: (255, 196, 48),   # amber ramp[2]
}

RAMP_WHITE = (0xB9, 0xD0, 0xDB)
RAMP_AMBER = (0xE1, 0xE2, 0xE3)
RAMP_GREY = (0x35, 0xA1, 0xBB)

# Exact constants from ext32plus.c
PANE_X = 176
ENTRY_PANE_W = 520
ENTRY_RIGHT = PANE_X + ENTRY_PANE_W
OPEN_PANE_W = SCREEN_W - PANE_X
OPEN_RIGHT = SCREEN_W
HDR_H = 60
ROW_H = 70
TEXT_X = 204
ENTRY_DIV_W = 492
OPEN_DIV_W = SCREEN_W - TEXT_X
BTN_X, BTN_Y, BTN_W, BTN_H = PANE_X, HDR_H + 4 * ROW_H, ENTRY_PANE_W, ROW_H
ZH_LINE_H = 26

C_BG_RIGHT = 0x16
C_HDR_BG = 0x35
C_DIV_SUB = 0x30
C_LINE = 0x97


def parse_zh_font():
    txt = open(FONT_H, "r", encoding="utf-8").read()
    gm = re.search(r"k_zh_glyphs\[\d+\]\s*=\s*\{(.*?)\};", txt, re.S)
    bm = re.search(r"k_zh_bits\[\d+\]\s*=\s*\{(.*?)\};", txt, re.S)
    assert gm and bm, "font arrays not found"
    glyphs = {}
    for m in re.finditer(
        r"\{0x([0-9A-Fa-f]+)u,\s*(\d+)u,\s*(\d+)u,\s*(\d+)u,\s*(-?\d+),\s*(\d+)u\}",
        gm.group(1),
    ):
        cp = int(m.group(1), 16)
        glyphs[cp] = (int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), int(m.group(6)))
    bits = bytes(int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]+)u", bm.group(1)))
    return glyphs, bits


class FB:
    def __init__(self):
        self.buf = bytearray(SCREEN_W * SCREEN_H)
        self.glyphs, self.bits = parse_zh_font()

    def fill_rect(self, x, y, w, h, col):
        if x < 0: w += x; x = 0
        if y < 0: h += y; y = 0
        if x + w > SCREEN_W: w = SCREEN_W - x
        if y + h > SCREEN_H: h = SCREEN_H - y
        for j in range(h):
            s = (y + j) * SCREEN_W + x
            self.buf[s : s + w] = bytes([col]) * w

    def measure_utf8(self, s):
        w = 0
        for ch in s:
            if "a" <= ch <= "z":
                ch = ch.upper()
            cp = ord(ch)
            g = self.glyphs.get(cp) or self.glyphs.get(ord("?"))
            w += g[2] if g else 8
        return w

    def draw_utf8(self, x, y_top, s, ramp, max_x):
        cx = x
        for ch in s:
            if "a" <= ch <= "z":
                ch = ch.upper()
            cp = ord(ch)
            g = self.glyphs.get(cp) or self.glyphs.get(ord("?"))
            assert g, f"Missing glyph for {ch!r} (U+{cp:04X})"
            gw, gh, adv, yoff, off = g
            if cx + adv > max_x:
                break
            if gw and gh:
                bi = 0
                for r in range(gh):
                    py = y_top + yoff + r
                    if 0 <= py < SCREEN_H:
                        for c in range(gw):
                            b = self.bits[off + (bi >> 2)]
                            v = (b >> ((bi & 3) << 1)) & 3
                            if v and 0 <= cx + c < max_x:
                                self.buf[py * SCREEN_W + cx + c] = ramp[v - 1]
                            bi += 1
                    else:
                        bi += gw
            cx += adv

    def draw_row(self, row, left, right, rramp):
        y = HDR_H + row * ROW_H
        ty = y + (ROW_H - ZH_LINE_H) // 2
        self.draw_utf8(TEXT_X, ty, left, RAMP_WHITE, OPEN_RIGHT - 24)
        if right:
            rw = self.measure_utf8(right)
            rx = OPEN_RIGHT - 24 - rw
            if rx < PANE_X + 200:
                rx = PANE_X + 200
            self.draw_utf8(rx, ty, right, rramp, OPEN_RIGHT - 16)
        self.fill_rect(TEXT_X, y + ROW_H - 2, OPEN_DIV_W, 2, C_DIV_SUB)

    def draw_settings_entry(self):
        ty = BTN_Y + (BTN_H - ZH_LINE_H) // 2
        self.fill_rect(BTN_X, BTN_Y, BTN_W, BTN_H, C_BG_RIGHT)
        self.fill_rect(BTN_X, BTN_Y, 2, BTN_H, C_LINE)
        self.draw_utf8(TEXT_X, ty, "扩展功能 (USB/HDMI/互传)", RAMP_WHITE, ENTRY_RIGHT - 34)
        self.draw_utf8(ENTRY_RIGHT - 26, ty, ">", RAMP_AMBER, ENTRY_RIGHT - 8)
        self.fill_rect(TEXT_X, BTN_Y + BTN_H - 2, ENTRY_DIV_W, 2, C_DIV_SUB)

    def draw_settings_pane(self):
        self.fill_rect(PANE_X, 0, OPEN_PANE_W, SCREEN_H, C_BG_RIGHT)
        self.fill_rect(PANE_X, 0, OPEN_PANE_W, HDR_H, C_HDR_BG)
        self.fill_rect(PANE_X, 0, 2, SCREEN_H, C_LINE)
        self.draw_utf8(TEXT_X, (HDR_H - ZH_LINE_H) // 2, "<  扩展功能", RAMP_WHITE, OPEN_RIGHT - 24)
        self.draw_row(0, "USB 模式", "U盘存储", RAMP_AMBER)
        self.draw_row(1, "HDMI 实时画面", "关闭", RAMP_AMBER)
        self.draw_row(2, "安卓互传", "扫描中 [停止]", RAMP_AMBER)
        self.draw_row(3, "1+ UXROKUCHYAN -68", "发送 >", RAMP_AMBER)
        self.draw_row(4, "附近手机 #2", "---", RAMP_GREY)
        self.draw_row(5, "< 返回", "3.2+", RAMP_WHITE)

    def to_image(self):
        img = Image.new("RGB", (SCREEN_W, SCREEN_H))
        px = img.load()
        for y in range(SCREEN_H):
            row = self.buf[y * SCREEN_W : (y + 1) * SCREEN_W]
            for x in range(SCREEN_W):
                px[x, y] = PALETTE.get(row[x], (255, 0, 255))
        return img


def paint_mock_author_bg(fb):
    fb.fill_rect(0, 0, PANE_X, 400, 0x57)
    fb.fill_rect(0, 400, PANE_X, 80, 0xD6)
    fb.fill_rect(PANE_X, 0, SCREEN_W - PANE_X, SCREEN_H, C_BG_RIGHT)
    fb.fill_rect(PANE_X, 0, ENTRY_PANE_W, HDR_H, C_HDR_BG)
    fb.fill_rect(PANE_X, 0, 2, SCREEN_H, C_LINE)
    for i in range(4):
        y = HDR_H + i * ROW_H
        fb.fill_rect(TEXT_X, y + ROW_H - 2, ENTRY_DIV_W, 2, C_DIV_SUB)


def overlay_mock_author_labels(img):
    draw = ImageDraw.Draw(img)
    f = ImageFont.truetype(SYS_ZH, 22)
    tabs = ["曝光", "对焦", "画质", "拍摄", "视频/连接", "设置"]
    for i, t in enumerate(tabs):
        col = (34, 38, 44) if i == 5 else (230, 232, 236)
        w = f.getlength(t)
        draw.text(((PANE_X - w) / 2, i * 80 + 26), t, font=f, fill=col)
    if img.getpixel((PANE_X + 60, 20)) == PALETTE[C_HDR_BG]:
        return


def sim_hit(x, y, panel_open):
    if not panel_open:
        if BTN_X <= x < BTN_X + BTN_W and BTN_Y <= y < BTN_Y + BTN_H:
            return "OPEN_PANE"
        if x < PANE_X:
            return "SIDEBAR_TAB"
        return "AUTHOR_ROW"
    if x < PANE_X:
        return "SIDEBAR_CLOSE"
    if x >= OPEN_RIGHT or y < 0 or y >= SCREEN_H:
        return "OUTSIDE"
    if y < HDR_H:
        return "CLOSE_PANE_HDR"
    row = (y - HDR_H) // ROW_H
    return ["USB", "HDMI", "MTA", "PHONE1", "PHONE2", "BACK"][row]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    f = ImageFont.truetype(SYS_ZH, 22)

    # 1. Basic Settings with Row 4 entry
    fb1 = FB()
    paint_mock_author_bg(fb1)
    snap = bytes(fb1.buf)
    fb1.draw_settings_entry()
    # Zero overlap with author rows 0..3 or left sidebar
    for y in range(SCREEN_H):
        for x in range(SCREEN_W):
            if (x < PANE_X) or (y < BTN_Y) or (y >= BTN_Y + BTN_H) or (x >= ENTRY_RIGHT):
                assert fb1.buf[y * SCREEN_W + x] == snap[y * SCREEN_W + x], f"Entry overlap at ({x},{y})"
    assert fb1.buf[(BTN_Y + BTN_H - 2) * SCREEN_W + TEXT_X + 10] == C_DIV_SUB
    im1 = fb1.to_image()
    d1 = ImageDraw.Draw(im1)
    for i, t in enumerate(["曝光", "对焦", "画质", "拍摄", "视频/连接", "设置"]):
        d1.text(((PANE_X - f.getlength(t)) / 2, i * 80 + 26), t, font=f, fill=(34, 38, 44) if i == 5 else (230, 232, 236))
    d1.text((TEXT_X, 16), "<  基础设置", font=f, fill=(244, 244, 244))
    for i, (lbl, val) in enumerate([("日期 / 时间", ">"), ("语言设置", "中文 >"), ("恢复出厂设置", ">"), ("固件信息", "3.2+ >")]):
        y = HDR_H + i * ROW_H + 20
        d1.text((TEXT_X, y), lbl, font=f, fill=(155, 160, 168))
        d1.text((ENTRY_RIGHT - 20 - f.getlength(val), y), val, font=f, fill=(255, 196, 48))
    p1 = os.path.join(OUT_DIR, "sim_basic_settings.png")
    im1.save(p1)

    # 2. Opened full-width right pane
    fb2 = FB()
    paint_mock_author_bg(fb2)
    fb2.draw_settings_pane()
    assert fb2.buf[30 * SCREEN_W + PANE_X + 4] == C_HDR_BG
    for y in range(SCREEN_H):
        for x in range(PANE_X):
            assert fb2.buf[y * SCREEN_W + x] == snap[y * SCREEN_W + x], f"Pane overflow into sidebar at ({x},{y})"
    im2 = fb2.to_image()
    d2 = ImageDraw.Draw(im2)
    for i, t in enumerate(["曝光", "对焦", "画质", "拍摄", "视频/连接", "设置"]):
        d2.text(((PANE_X - f.getlength(t)) / 2, i * 80 + 26), t, font=f, fill=(34, 38, 44) if i == 5 else (230, 232, 236))
    p2 = os.path.join(OUT_DIR, "sim_ext_pane.png")
    im2.save(p2)

    # 3. Verify hit-testing
    assert sim_hit(350, 95, False) == "AUTHOR_ROW"
    assert sim_hit(350, 305, False) == "AUTHOR_ROW"
    assert sim_hit(350, 375, False) == "OPEN_PANE"
    assert sim_hit(80, 375, False) == "SIDEBAR_TAB"
    assert sim_hit(300, 30, True) == "CLOSE_PANE_HDR"
    assert sim_hit(300, 95, True) == "USB"
    assert sim_hit(300, 165, True) == "HDMI"
    assert sim_hit(300, 235, True) == "MTA"
    assert sim_hit(300, 305, True) == "PHONE1"
    assert sim_hit(300, 375, True) == "PHONE2"
    assert sim_hit(300, 445, True) == "BACK"
    assert sim_hit(80, 200, True) == "SIDEBAR_CLOSE"

    print("SIM ZH OK:")
    print(" ", p1)
    print(" ", p2)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Letters, digits, film boxes' names and colours for our own pages (src/module/pages.c) -> src/module/pages_data.h.
Every letter of a size is stored once, 2 bits a pixel, either packed or as runs, whichever is shorter; a text is a list of letters.
Chinese: Noto Sans SC (SIL Open Font License); Latin letters and digits: Bahnschrift.  Also picks the greys from the official palette and
gives our own colours to the 19 palette numbers that the official program does not use.
build_all.py runs this program: the letters are drawn on your own PC with its Windows fonts, so they are not part of the package.
A PC without Noto Sans SC takes Microsoft YaHei; then only the Chinese letters look different.  Bahnschrift comes with every Windows 10 and 11."""
import os
import sys

sys.dont_write_bytecode = True
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = ["tools"]
from PIL import Image, ImageDraw, ImageFont
import f2image as lib

SRC = os.environ.get("M1_MODULE", "src/module/")
OUT = SRC + "pages_data.h"
BLANK = "M1_BLANK_LETTERS" in os.environ                  # build_all.py: the module once more without letters, to compare it whatever fonts a PC has
im = lib.image()
b = im.read(0x54E234, 1024)
PAL = {v: tuple(b[4 * (v - 0x14):4 * (v - 0x14) + 4]) for v in range(0x14, 0x100)}
FREE = list(range(0xDC, 0xEB)) + [0xF3, 0xFD, 0xFE, 0xFF]
S = 4                                                       # drawn four times as large, then reduced


def near(g):
    """official opaque grey next to g"""
    return min((v for v, c in PAL.items() if c[3] == 255 and max(c[:3]) - min(c[:3]) <= 2 and v not in FREE), key=lambda v: abs(PAL[v][0] - g))


BG = 26                                                     # palette number 16
mix = lambda a, c, k: tuple(round(a[i] + (c[i] - a[i]) * k) for i in range(3))
level = lambda top, bg=(BG,) * 3: [mix(bg, top, 1 / 3), mix(bg, top, 2 / 3), top]
W, AMBER, YEL, ORG, RED, BLU, PUR = (255, 255, 255), (255, 184, 28), (255, 196, 0), (255, 142, 0), (214, 20, 44), (34, 44, 146), (126, 44, 160)
OWN = [("YELLOW", YEL), ("ORANGE", ORG), ("RED", RED), ("BLUE", BLU), ("PURPLE", PUR), ("AMBER1", level(AMBER)[0]), ("AMBER2", level(AMBER)[1]), ("AMBER", AMBER),
       ("BLUE_W1", mix(BLU, W, 1 / 3)), ("BLUE_W2", mix(BLU, W, 2 / 3)), ("PURPLE_W1", mix(PUR, W, 1 / 3)), ("PURPLE_W2", mix(PUR, W, 2 / 3)),
       ("YELLOW_B1", mix(YEL, BLU, 1 / 3)), ("YELLOW_B2", mix(YEL, BLU, 2 / 3))]

F = "C:/Windows/Fonts/"


def have(*names):
    """the first of these fonts that this PC has"""
    for n in names:
        if os.path.exists(F + n):
            return F + n
    sys.exit("找不到字体 %s，应该在 %s 里" % ("、".join(names), F))


def font(kind, px):
    if kind[:2] == "zh":
        p = have("NotoSansSC-VF.ttf", "msyhbd.ttc" if kind == "zhb" else "msyh.ttc")
        f = ImageFont.truetype(p, px)
        if p.endswith("NotoSansSC-VF.ttf"):
            f.set_variation_by_axes([700 if kind == "zhb" else 500])
        return f
    f = ImageFont.truetype(have("bahnschrift.ttf"), px)
    f.set_variation_by_name({"d": "Regular", "dl": "SemiLight", "db": "Bold Condensed", "ds": "SemiBold"}[kind])
    return f


# name, size of the letters, Chinese, English
SIZES = {"S": 21, "M": 26, "L": 32, "X": 40}
TEXT = [("TAB_ROLL", "M", "胶卷", "Film"), ("TAB_TWO", "M", "2 合 1", "2 in 1"), ("TAB_LOOK", "M", "滤镜", "Filters"), ("TAB_SET", "M", "设置", "Setup"),
        ("DATE", "M", "日期", "Date"), ("FINDER", "M", "取景窗", "Finder"), ("UPRIGHT", "M", "竖幅", "3 : 4"),
        ("START", "L", "开始拍摄", "Start"), ("WIND", "M", "转动拨盘过片", "Turn the dial to wind on"), ("CANCELHINT", "S", "双击屏幕可取消", "Double tap to cancel"),
        ("DIAL", "M", "把模式拨盘转回 P A S M", "Mode dial back to P A S M"),
        ("NOCARD", "M", "请检查存储卡", "Check the memory card"), ("NOMODE", "M", "请先把模式拨盘转到 P A S M", "Turn the mode dial to P A S M"),
        ("NOJPG", "M", "请先把文件格式改成 JPG", "Set the file format to JPG first"), ("NODRIVE", "M", "请先在“连拍自拍”里选单张", "Set Drive to Single first"),
        ("NOLARGE", "M", "请先把画质设定改成 20M 或更小", "Set the picture size to 20M or less"), ("NOHDR", "M", "请先关掉高动态范围", "Turn HDR off first"), ("NOLAPSE", "M", "请先关掉延时摄影", "Turn time lapse off first"), ("NOBRACKET", "M", "请先关掉包围拍摄", "Turn bracketing off first"), ("NOMEMORY", "M", "关机再开后才能用滤镜", "Switch off and on to use filters"), ("NOFIT", "M", "卡快满了，暂时不拼", "Card nearly full, no joining"), ("NOWIFI", "M", "请先断开手机连接", "Disconnect the phone first"), ("NOREST", "M", "上一张还在存，请稍等", "Still saving the last photo"), ("NO43", "M", "竖幅要先把画幅比例改成 4:3", "3:4 needs the 4:3 aspect ratio"), ("NOROOM", "M", "存储卡满了", "The memory card is full"), ("LASTROLL", "M", "上一卷", "Last roll"),
        ("DONE", "X", "胶卷拍完了", "Roll finished"), ("LAST", "X", "上一卷胶卷", "Last roll"), ("PHOTOS", "M", "张照片已存到卡上", "photos are on the card"),
        ("OK", "M", "完成", "Done"), ("NEWROLL", "M", "再装一卷", "New roll"),
        ("SHEET", "M", "拼成一张总览图", "Make a contact sheet"), ("SHEETING", "M", "正在拼总览图", "Making the sheet"), ("SHEETOK", "M", "总览图已存到卡上", "Contact sheet saved"),
        ("SHEETBAD", "M", "没拼成，卡上找不到照片", "Photos not found"), ("SHEETFAIL", "M", "没拼成，点这里再试", "Failed, tap to try again"),
        ("MISSING", "S", "有些照片没找到，位置空着", "Some photos are missing"), ("STOP", "M", "停止", "Stop"),
        ("ASK", "L", "取消这卷胶卷？", "Cancel this roll?"), ("KEPT", "S", "已拍的照片会保留，但不能再接着拍", "Photos are kept, the roll cannot go on"),
        ("GOON", "M", "继续拍", "Keep shooting"), ("CANCEL", "M", "取消胶卷", "Cancel roll"),
        ("TWO_1", "M", "连着拍两张，自动拼成一张", "Two photos become one"), ("TWO_2", "S", "原来的两张也会保留", "Both originals are kept"),
        ("LINE", "M", "分隔线", "Line"), ("NONE", "M", "无", "None"), ("WHITE", "M", "白", "White"), ("BLACK", "M", "黑", "Black"), ("ORDER", "M", "顺序", "First"),
        ("LEFT", "M", "先拍左", "Left"), ("RIGHT", "M", "先拍右", "Right"), ("TWO_ON", "L", "打开", "Turn on"), ("TWO_OFF", "L", "关闭", "Turn off"),
        ("CHIP_1", "S", "2 合 1  第 1 张", "2 in 1:  photo 1"), ("CHIP_2", "S", "2 合 1  第 2 张", "2 in 1:  photo 2"), ("CHIP_W", "S", "2 合 1  正在拼", "2 in 1:  joining"), ("CHIP_N", "S", "2 合 1  暂停", "2 in 1:  paused"),
        ("GRAIN", "M", "颗粒", "Grain"), ("LEAK", "M", "漏光", "Light leak"), ("WEAK", "M", "弱", "Weak"), ("STRONG", "M", "强", "Strong"), ("SOME", "M", "偶尔", "Sometimes"),
        ("EVERY", "M", "每张", "Every photo"), ("HALO", "M", "光晕", "Halation"), ("OLD", "M", "过期胶片", "Expired film"), ("CORNERS", "M", "暗角", "Dark corners"),
        ("FX_NOTE", "S", "效果直接做进照片，取景时看不到，存盘会慢几秒", "Added to the saved photo; saving takes a few seconds longer"),
        ("CHIP_FX", "S", "滤镜", "Filters"),
        ("FILM_0", "S", "我的 LUT", "My LUT"), ("FILM_1", "S", "Portra 400", "Portra 400"), ("FILM_2", "S", "UltraMax 400", "UltraMax 400"), ("FILM_3", "S", "Gold 200", "Gold 200"),
        ("DUMP_BTN", "M", "备份闪存", "Back up flash"),
        ("DUMP_1", "M", "备份闪存分区和试探文件到卡上", "Save flash partitions & probe log"),
        ("DUMPING", "M", "正在备份闪存", "Backing up flash"),
        ("DUMPOK", "M", "备份已存到卡上", "Backup saved to card"),
        ("DUMPERR", "M", "备份没完成，点这里再试", "Failed, tap to try again"),
        ("DUMPSTOP", "M", "已停止，试探文件已存到卡上", "Stopped, probe log saved"),
        ("MTA_BTN", "M", "安卓互传", "MTA Share"),
        ("MTA_SCAN", "M", "正在扫描附近手机", "Scanning phones"),
        ("MTA_WIFI", "M", "热点已开 等手机连", "AP ready, waiting"),
        ("MTA_SEND", "M", "正在互传照片", "Transferring"),
        ("MTA_OK", "M", "完成 日志已存MTA.LOG", "Done, MTA.LOG saved"),
        ("MTA_ERR", "M", "结束 日志已存MTA.LOG", "Ended, MTA.LOG saved"),
        ("USB_MSC", "S", "USB:U盘", "USB:Disk"),
        ("USB_UVC", "S", "USB:UVC", "USB:UVC"),
        ("USB_DBG", "S", "USB:调试", "USB:Dbg"),
        ("HDMI_OFF", "S", "HDMI:默认", "HDMI:Off"),
        ("HDMI_ON", "S", "HDMI:取景", "HDMI:Live"),
        ("NOBAT", "M", "请先充电", "Charge first")]
KIND = {"S": ("zh", "d"), "M": ("zh", "d"), "L": ("zhb", "ds"), "X": ("zh", "d")}
KIND_BOLD = {"FILM_0", "FILM_1"}
SIDE = ["LUT", "P400", "U400", "G200"]


def runs(p):
    o, i = bytearray(), 0
    while i < len(p):
        n = 1
        while i + n < len(p) and p[i + n] == p[i] and n < 64:
            n += 1
        o.append(p[i] << 6 | n - 1)
        i += n
    return bytes(o)


def packed(p):
    p = list(p) + [0] * (-len(p) % 4)
    return bytes(p[i] | p[i + 1] << 2 | p[i + 2] << 4 | p[i + 3] << 6 for i in range(0, len(p), 4))


def shades(q):
    return [min(3, (v * 3 + 127) // 255) for v in q.tobytes()]


data, seen = bytearray(), {}


def store(q):
    """bytes of a picture, 1 = runs"""
    p = shades(q)
    a, c = runs(p), packed(p)
    k = 1 if len(a) < len(c) else 0
    v = a if k else c
    if v not in seen:
        seen[v] = len(data)
        data.extend(v)
    return seen[v], k


glyphs, index = [], {}


def glyph(c, size):
    if (c, size) in index:
        return index[c, size]
    if BLANK:
        index[c, size] = len(glyphs)
        glyphs.append((0, 0, 0, 0, 0, 0, 10))
        return len(glyphs) - 1
    px = SIZES[size]
    zh = ord(c) > 0x2E7F
    f = font(KIND[size][0 if zh else 1], px * S)
    ref = f.getbbox("国" if zh else "H")
    mid = (ref[1] + ref[3]) / 2
    x0, y0, x1, y1 = f.getbbox(c)
    adv = f.getlength(c) / S
    if c == " " or x1 <= x0 or y1 <= y0:
        g = (0, 0, 0, 0, 0, 0, round(adv))
    else:
        # box in whole pixels around the letter; places are counted from the pen and from the middle line
        a0, b0 = x0 // S, int((y0 - mid) // S)
        a1, b1 = -(-x1 // S), int(-(-(y1 - mid) // S))
        q = Image.new("L", ((a1 - a0) * S, (b1 - b0) * S), 0)
        ImageDraw.Draw(q).text((-a0 * S, -mid - b0 * S), c, font=f, fill=255)
        q = q.resize((a1 - a0, b1 - b0), Image.LANCZOS)
        at, k = store(q)
        g = (at, q.width, q.height, a0, b0, k, round(adv))
    index[c, size] = len(glyphs)
    glyphs.append(g)
    return len(glyphs) - 1


def digit(t, kind, h):
    """h pixels of ink, all digits of a set equally wide"""
    f = font(kind, h * S * 2)
    a, c = f.getbbox("0")[1], f.getbbox("0")[3]
    f = font(kind, round(h * S * 2 * h * S / (c - a)))
    a, c = f.getbbox("0")[1], f.getbbox("0")[3]
    w = max(f.getbbox(x)[2] - f.getbbox(x)[0] for x in "0123456789") + 2 * S
    x0, _, x1, _ = f.getbbox(t)
    q = Image.new("L", (w, c - a + S), 0)
    ImageDraw.Draw(q).text(((w - (x1 - x0)) // 2 - x0, -a), t, font=f, fill=255)
    return q.resize((round(w / S), h), Image.LANCZOS)


def upright(t, h):
    f = font("db", h * S * 2)
    x0, y0, x1, y1 = f.getbbox(t)
    q = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(q).text((-x0, -y0), t, font=f, fill=255)
    q = q.rotate(90, expand=True)
    c = round(h * .42)
    return q.resize((c, round(q.height * c / q.width)), Image.LANCZOS)


def cross(n):
    q = Image.new("L", (n * S, n * S), 0)
    d = ImageDraw.Draw(q)
    d.line((2 * S, 2 * S, (n - 2) * S, (n - 2) * S), 255, 3 * S)
    d.line((2 * S, (n - 2) * S, (n - 2) * S, 2 * S), 255, 3 * S)
    return q.resize((n, n), Image.LANCZOS)


pics = []


def pic(name, q):
    q = Image.new("L", (8, 8)) if BLANK else q
    at, k = store(q)
    pics.append((name, q.width, q.height, at, k))


for i in range(10):
    pic("big%d" % i, digit(str(i), "d", 132))
for i in range(10):
    pic("mid%d" % i, digit(str(i), "d", 34))
for s, h in (("side", 104), ("sidel", 136), ("sidem", 72)):
    for i, t in enumerate(SIDE):
        pic("%s%d" % (s, i), upright(t, h))
pic("close_x", cross(26))
pic("slash", digit("/", "dl", 34))

texts = []
for name, size, zh, en in TEXT:
    texts.append((name, [glyph(c, size) for c in zh], [glyph(c, size) for c in en]))
assert len(glyphs) < 512

G = dict(C_BG=0x16, C_WHITE=0xDB, C_WHITE1=near(BG + 229 // 3), C_WHITE2=near(BG + 229 * 2 // 3), C_GREY=near(150), C_GREY1=near(68), C_GREY2=near(110), C_DIM=near(104),
         C_DIM1=near(52), C_DIM2=near(78), C_PANEL=near(42), C_LINE=near(74), C_CLEAR=0x14, C_BLACK=0x57, C_SHADE=0x23)
h = ["/* made by tools/screens_data.py */",
     "struct pic { u16 at; u8 w, h, runs, unused; };",
     "struct glyph { u16 at; u8 w, h; signed char x, y; u8 runs, step; };",
     "static const struct { u8 value, r, g, b; } own_colours[] = {%s};" % ", ".join("{0x%02X, %d, %d, %d}" % ((FREE[i],) + c) for i, (n, c) in enumerate(OWN)),
     "enum { %s };" % ", ".join("C_%s = 0x%02X" % (n, FREE[i]) for i, (n, c) in enumerate(OWN)),
     "enum { %s };" % ", ".join("%s = 0x%02X" % kv for kv in G.items()),
     "enum { %s };" % ", ".join("P_%s" % p[0].upper() for p in pics),
     "static const struct pic pics[] = {%s};" % ", ".join("{%d, %d, %d, %d, 0}" % (at, w, hh, k) for _, w, hh, at, k in pics),
     "static const struct glyph glyphs[] = {%s};" % ", ".join("{%d, %d, %d, %d, %d, %d, %d}" % g for g in glyphs)]
line, starts = [], []
for name, zh, en in texts:
    starts.append((len(line), len(line) + len(zh) + 1))
    line += zh + [0xFFFF] + en + [0xFFFF]
h.append("enum { %s };" % ", ".join("T_" + t[0] for t in texts))
h.append("static const u16 letters[] = {%s};" % ",".join(map(str, line)))
h.append("static const u16 words[][2] = {%s};" % ", ".join("{%d, %d}" % s for s in starts))
h.append("extern const u8 dots[];                                  /* src/module/pages_dots.bin, lies in the upper part of the file (build_module.py) */")
open(SRC + "pages_dots.bin", "wb").write(bytes(data))
open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(h) + "\n")
print("letters %d, pictures %d, texts %d; bytes: dots %d, letters %d, texts %d" % (len(glyphs), len(pics), len(texts), len(data), 8 * len(glyphs), 2 * len(line) + 4 * len(texts)))
print({k: PAL[v] for k, v in G.items()})
width = lambda t: sum(glyphs[g][6] for g in t)
print("widths", {n: (width(z), width(e)) for n, z, e in texts})
assert len(data) < 0x10000

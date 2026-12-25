"""the camera behind the clickable window (simulator.py): the firmware's own program draws the screen and answers fingers, keys and dials.

  c = Camera('CHS')          CHS, CHT or ENG; module=False: the firmware alone, without M1PLUS.BIN
  c.touch(...), c.key(...)   what a finger or a key does; c.step() once every 50 ms or so: clock, posted messages, jobs, repeated drawing
  c.picture()                what the display shows

Real: every page, text, touch area, setting and all of our module's screens - it is the program of the firmware that runs here.
Not there: lens, sensor, picture processor, card with photos. The live picture is a painted scene (or a picture of yours), focus always succeeds,
the shutter only counts, playback finds no pictures.  For photos themselves see tests/camsim.py and tests/sim_f2.py."""
import os, sys, struct, time, io, zlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import numpy as np
from PIL import Image, ImageDraw
from pump import *
TABLE, GSLOT, UI, BLOCK = 0x61BB10, 0xC09C3038, 0xC1401074, 0xC1E00000
SETTINGS = range(0x43700, 0x46F00)                       # the worker's functions that store a setting and tell the camera about it
KEYS = dict(half=0x10030, half_up=0x10031, full=0x10032, full_up=0x10033, rec=0x10040, rec_mid=0x10041, rec_up=0x10042, play=0x10050, play_up=0x10051, q=0x10054, q_up=0x10055, play_hold=0x1005B, q_hold=0x10056)
SLOTS = ('Auto', 'P', 'A', 'S', 'M', '全景', '场景', '大师')
PAGES = {0: '取景', 0x700: '感光度', 0x701: '自动感光度上限', 0xA00: '回放', 0xA01: '视频回放', 0xB00: '菜单', 0xB01: '视频菜单', 0xC00: '对焦模式', 0xD00: '闪光', 0xE00: '测光模式', 0xF00: '文件格式', 0x1000: '连拍自拍', 0x1100: '延时摄影', 0x1200: '画幅比例',
         0x1400: '自动回放', 0x1500: '白平衡', 0x1700: '视频设置', 0x1800: '基础设置', 0x1801: '日期时间', 0x1803: '基础设置（视频）', 0x1900: '存储卡设定', 0x1A00: '色彩模式', 0x1B00: '画质设定', 0x1C00: '包围拍摄', 0x1D02: '提示', 0x1E00: '场景', 0x1F00: '固件信息',
         0x2000: '录像', 0x2100: '全景', 0x2200: '连接设置', 0x2300: '大师模板', 0x2800: '升级和恢复出厂设置', 0x2900: '构图线', 0x3100: '录音', 0x4000: '胶卷（模块）', 0x4001: '胶卷（模块）'}
PROPS = {1: '文件格式', 2: '画质', 3: '画幅比例', 5: '感光度', 6: '白平衡', 8: '文件格式', 9: '对焦模式', 0xB: '手动对焦', 0xE: '闪光', 0x10: '测光', 0x12: '曝光补偿', 0x13: '快门速度', 0x14: '光圈', 0x15: '延时', 0x19: '脸部识别', 0x1A: '触屏拍摄', 0x26: '直方图',
         0x27: '自拍', 0x64: '连拍', 0x65: 'HDR', 0x67: '场景', 0x69: '色彩模式', 0x6E: '自动回放'}
WORK = {0x7D538: '取景关', 0x7D860: '取景开', 0x7D8C0: '测光和对焦的位置', 0x7D548: '对焦', 0x7D5FC: '松开对焦', 0x76410: '读存储卡', 0x29714: '读大师模板', 0x29680: '读大师模板', 0x7D650: '拍照', 0x575D8: '换页动画', 0x58048: '换页动画', 0x57408: '滚动', 0x57558: '滚动', 0x7D528: '取景'}
FRAME = {0: (255, 255, 255), 1: (255, 255, 255), 2: (230, 60, 60), 3: (60, 210, 90)}
def scene():
    im = Image.new('RGB', (640, 480)); d = ImageDraw.Draw(im)
    for y in range(480): d.line((0, y, 640, y), (96 + y // 6, 140 + y // 8, 190 - y // 8) if y < 300 else (70, 92 - (y - 300) // 6, 58))
    d.polygon([(0, 300), (130, 170), (240, 260), (350, 120), (500, 270), (640, 200), (640, 300)], fill=(84, 104, 120)); d.ellipse((380, 60, 440, 120), fill=(250, 226, 170))
    d.rectangle((290, 260, 356, 420), fill=(150, 60, 50)); d.polygon([(280, 260), (323, 215), (366, 260)], fill=(110, 44, 40)); d.rectangle((312, 350, 336, 420), fill=(60, 40, 40))
    return im
class Camera(P):
    def __init__(self, lang='CHS', module=True, picture=None):
        super().__init__(lang, None, module); e = self.e; e.max_insn = 400_000_000
        self.t0 = time.monotonic(); self.start = self.now; self.timers = []; self.answers = []; self.repeat = None; self.next = 0; self.jpegs = []; self.frames = {}; self.flags = []
        self.events = []; self.trouble = []; self.shots = 0; self.dark = 0; self.crc = None; self.im = None; self.version = 0; self.lang = lang; self.number = 0; self.wiped = False
        im = (Image.open(picture).convert('RGB') if picture else scene()); w, h = im.size; k = min(w / 4, h / 3); im = im.crop((int(w / 2 - 2 * k), int(h / 2 - 1.5 * k), int(w / 2 + 2 * k), int(h / 2 + 1.5 * k)))
        self.scene = im.resize((720, 480), Image.LANCZOS)                              # the live picture has 720 columns for the whole width
        self.pl.update({n: 0x40000000 + 4 * e.call(0x51E28, n) for n in range(5, 9)})
        def line(m):
            """lines of one pixel: the official function jumps through a pointer that the start of the display sets"""
            x0, y0, x1, y1 = (m.r16(m.r[1] + 2 * k) for k in range(4)); a = 0x40000000 + 4 * m.r[0]; c = bytes([m.r[2] & 255])
            if max(x0, x1) >= 720 or max(y0, y1) >= 480 or (x0 != x1 and y0 != y1): return False
            if y0 == y1: m.write_bytes(a + 720 * y0 + min(x0, x1), c * (abs(x1 - x0) + 1))
            else:
                for y in range(min(y0, y1), max(y0, y1) + 1): m.write_bytes(a + 720 * y + x0, c)
            m.r[0] = 0; return True
        e.hooks[0x2131C4] = line; e.w8(0xC09B5210, 0xFF); e.call(0x5270C)               # palette as the display start loads it; from then on 18h is not drawn in letters and signs
        def r(v): return lambda m: (m.r.__setitem__(0, v), True)[1]
        def job(m): self.jobs.append((m.r[0], m.read_bytes(m.r[1], m.r[2]) if m.r[2] else b'')); self.log.append(('JOB', '%x' % m.r[0], self.jobs[-1][1][:16].hex())); m.r[0] = 1; return True
        def answer(m): self.answers.append((m.r[0], m.read_bytes(m.r[1], m.r[2]))); m.r[0] = 0; return True
        def post(m):
            d = m.read_bytes(m.r[2], m.r[3]) if m.r[2] and m.r[3] < 0x200 else b''; self.timers.append((self.now + m.r[1], m.r[0], d)); self.log.append(('POST', '%x' % m.r[0], '%x' % m.r[1])); m.r[0] = 0; return True
        def request(m): self.req.append([m.r32(m.r[0] + 4 * i) for i in range(3)]); self.log.append(('DRAW', '%x' % self.req[-1][0], '%x' % self.req[-1][1])); m.r[0] = 0; return True
        def pictures(m):
            a = m.r[0]; c, l, q = m.r8(a + 4), m.r8(a + 5), m.r32(a + 8); xy = lambda v: (v & 0xFFFF, v >> 16); at, step = xy(m.r32(a + 12)), xy(m.r32(a + 20)); self.jpegs = []
            for i in range(min(c * l, 32)):
                p, n = m.r32(q + 8 * i), m.r32(q + 8 * i + 4)
                if p and n: self.jpegs.append((at[0] + i % c * step[0], at[1] + i // c * step[1], m.read_bytes(p, n)))
            m.r[0] = 0; return True
        e.hooks[0x26C8C] = e.hooks[0x26CF0] = job; e.hooks[0x254E8] = answer; e.hooks[0x14DEFC] = post; e.hooks[0x56984] = request; e.hooks[0x7632C] = pictures
        def drawn(m):                                                                    # 'call me when the drawing is done' (0 = nobody to call)
            if m.r32(m.r[0]): self.answers.append((m.r32(m.r[0]), bytes(4)))
            return True
        e.hooks[0x581B0] = drawn
        def size(m): m.r[0] = 720 if m.r[0] == 1 else 480; return True                   # the display hardware is asked for its size
        e.hooks[0x4A138] = size
        def slide(m): self.jobs.append((0x58048, m.read_bytes(m.r[0], 16))); self.log.append(('SLIDE', self.jobs[-1][1].hex())); m.r[0] = 1; return True
        e.hooks[0x58080] = slide                                                         # a page slides in from the side: asks the display hardware first
        for a in (0x1967EC, 0x2866C, 0x28358): e.hooks[a] = r(0)
        e.hooks[0xF479C] = r(1)                                                          # settings to the flash: written
        e.hooks[0x14E6D8] = r(1); e.hooks[0x1959B4] = r(0)
        e.code_hooks[0x15EC04] = lambda m: self.shot_taken()
        def opened(m):
            self.log.append(('OPEN', '%x' % m.r[0], '%x' % m.r[1])); self.note('页面 %04X %s' % (m.r[1], PAGES.get(m.r[1], '')))
            if m.r[1] not in (0x1A00, 0x1E00, 0x2300): self.jpegs = []                   # these three pages have sample pictures
        e.code_hooks[0x14930C] = opened
        def setting(m): self.log.append(('SETPROP', '%x' % m.r[0], '%x' % m.r[1])); self.note('设置 %02X %s ＝ %d' % (m.r[0], PROPS.get(m.r[0], ''), m.r[1]))
        e.code_hooks[0x15A7E0] = setting
        # focus frames: the display hardware draws them
        e.hooks[0x28B80] = lambda m: (self.flags.append(m.r[0]), m.r.__setitem__(0, 0), True)[2]
        def one(m): h = struct.unpack('<IBBBBhhhhhh', m.read_bytes(m.r[0], 0x14)); self.frames[h[3]] = [h[1], h[2], h[7], h[8], h[9], h[10], True]; m.r[0] = 0; return True
        def shown(m):
            if m.r[1] in self.frames: self.frames[m.r[1]][6] = bool(m.r[2])
            m.r[0] = 0; return True
        e.hooks[0x21F358] = one; e.hooks[0x21F4BC] = shown; e.hooks[0x217878] = lambda m: (self.frames.clear(), m.r.__setitem__(0, 0), True)[2]
        for a in (0x21F404, 0x21F494): e.hooks[a] = r(0)
        e.hooks[0x21F2C8] = lambda m: (m.w32(m.r[0], 1), m.r.__setitem__(0, 0), True)[2]
        # official start: store of the settings (empty flash = factory settings), then the interface's part of it
        own = [e.r32(0xC1411068 + 4 * k) for k in range(0x18)]
        e.write_bytes(BLOCK, bytes(0x8F8)); e.call(0x2F980)
        for g in range(7): e.call(0xA4F2C, 0, 0x80000000 | g << 24)
        for a in (0xA92B4, 0x2E6C4, 0xFDF04): e.hooks[a] = r(0)
        e.call(0x41960, 1, 1); e.call(0x15960C); e.call(0x15D950); q = e.alloc(16); e.call(0x43710, q)
        e.w8(0xC1514787, 0); self.jobs.clear(); self.timers.clear(); self.answers.clear(); e.call(0x15DBF0, 1); self.settle()
        for i in (0x1A00, 0): self.ready_words(); e.call(0x14930C, CTX, i); self.ready_words(); self.settle()
        self.ready_words(); e.call(0x15DB34, 0x26, 0); self.settle()                                         # histogram off: nothing measures the picture here
        self.ready_words(); self.redraw(); self.settle(); self.log.clear(); self.events.clear()
    # ---- one round of what the tasks of the camera do
    def clock_on(self): self.now = self.start + int((time.monotonic() - self.t0) * 1000)
    def official(self, name, f, *a):
        e = self.e; n, e.max_insn = e.max_insn, 3_000_000                                # normal ones need less than a tenth; one that waits for hardware that is not here ends with a message after some seconds
        try: return e.call(f, *a)
        except Exception as x: self.trouble.append('%s: %s' % (name, str(x)[:120])); self.note('! %s: %s' % (name, str(x)[:80]))
        finally: e.max_insn = n
    def note(self, t): self.events.append((self.now, t)); del self.events[:-200]
    def do_jobs(self):
        n = 0
        while self.jobs and n < 100:
            f, d = self.jobs.pop(0); n += 1; e = self.e; own = [k for k, v in self.S.items() if v == f and k[0] != '$'] if self.S else []
            if f == 0x43914: self.wiped = True                                           # factory reset: the settings are cleared and the camera starts again; simulator.py does the start
            elif own or f in SETTINGS or f == 0x14B480:
                a = e.alloc(len(d) + 16); e.write_bytes(a, d + bytes(16)); self.official('job %s' % (own[0] if own else '%x' % f), f, a)
            elif f == 0x57558 and struct.unpack_from('<I', d)[0] == 0x14B870:            # the menu slides out sideways: the answer is the number of the picture that is seen now
                e.w32(0xC150ECF0, 0); e.w32(0xC150ECF4, 0); self.answers.append((0x14B870, struct.pack('<IHHB3x', 1, 0, 0, max(0, d[8] + (1 if d[14] == 2 else -1)))))
            elif f in (0x57408, 0x57558) and len(d) >= 0x10:                             # scroll driver: at once at the end; it answers part (480 lines each) and line in the part
                back, start, way = struct.unpack_from('<IHH', d); k = e.r32(e.r32(CTX + 0x184) + 0x428); o = e.r32(k + 8) + (-way if d[0xE] & 1 else way) if k else 0
                o = max(0, min(o, e.r32(k + 0x10))) if k else 0; e.w32(0xC150ECF0, 0); e.w32(0xC150ECF4, 0); self.answers.append((back, struct.pack('<IHhI', 1, start, o % 480, o // 480)))
            elif f == 0x7D5FC: self.answers.append((struct.unpack_from('<I', d, 4)[0], struct.pack('<I', 1)))        # focus: released
            elif f == 0x29680: self.answers.append((struct.unpack_from('<I', d, 12)[0], struct.pack('<III', 1, 0, 0)))      # a template's picture is loaded
            elif f == 0x58048: self.answers.append((struct.unpack_from('<I', d)[0], struct.pack('<Ihh', 1, 0 if d[10] == 3 else struct.unpack_from('<h', d, 4)[0], struct.unpack_from('<h', d, 8)[0])))      # slide: at once at the end (3 = back out)
            elif f == 0x7D548: self.timers.append((self.now + 250, 3, struct.pack('<I', 1)))        # focus: found
            else:                                                                        # work of the hardware: done, and the function that waits for it is told so
                if f == 0x7D650 and self.S: self.official('before_shot', self.S['before_shot'])          # taking a photo: our module's part before it
                back = struct.unpack_from('<I', d)[0] if len(d) >= 4 else 0
                if 0x2000 < back < 0x43F000 and not back & 3: self.answers.append((back, struct.pack('<III', 1, 500 if f == 0x7D860 else 0, 0)))       # live view on: also says how many pictures are left
                if f == 0x7D860: self.aspect(e.r8(ASPECT)); self.live_start()
                self.note('硬件 %X %s（当作已完成）' % (f, WORK.get(f, '')))
        while self.answers:
            f, d = self.answers.pop(0); n += 1; a = self.e.alloc(len(d) + 16); self.e.write_bytes(a, d + bytes(16)); self.official('answer %x' % f, f, a)
        return n
    def run(self):
        """screen task: a request with flag 1 stays and is drawn again every 165 ms until the next one"""
        q, self.req[:] = list(self.req), []
        for f, m, g in q:
            if not f: continue
            if self.page_seen != self.page(): self.page_seen = self.page(); self.frames.clear()
            self.repeat = (f, m, g) if g & 255 == 1 else None; self.next = self.now + 165
            try: self.draw(f, m, g & 255)
            except Exception as x: self.trouble.append('draw %x: %s' % (f, str(x)[:120])); self.note('! 画面 %x: %s' % (f, str(x)[:80]))
        return len(q)
    page_seen = None
    def posted(self):
        n = 0
        for t in sorted(self.timers, key=lambda t: t[0]):
            if t[0] <= self.now and t in self.timers and n < 50: self.timers.remove(t); n += 1; self.message(t[1], t[2])
        return n
    def frame_task(self):
        n = len(self.flags)
        while self.flags: f = self.flags.pop(0); self.official('frame', 0x5A8A4, {2: 1, 1: 0, 4: 3, 8: 2}.get(f, 1))
        return n
    def settle(self, k=60):
        for _ in range(k):
            if not (self.run() + self.do_jobs() + self.frame_task() + self.posted()): return
    def step(self, ms=None):
        """what happens without a finger: clock, posted messages, our module's turn in the main loop, repeated drawing"""
        if ms is None: self.clock_on()
        else: self.now += ms
        if self.S: self.official('gui_tick', self.S['gui_tick'])
        self.settle()
        if self.repeat and self.now >= self.next:
            self.next = self.now + 165
            try: self.draw(*self.repeat[:2], self.repeat[2] & 255)
            except Exception as x: self.trouble.append('draw %x: %s' % (self.repeat[0], str(x)[:120])); self.repeat = None
        if self.back_at and self.now >= self.back_at: self.back_at = 0; self.after_shot()
    # ---- fingers, keys, dials
    def message(self, i, d=b''):
        """one message for the user interface task: official 14E3BC"""
        e = self.e; m, p = e.alloc(0x40), e.alloc(max(0x40, len(d) + 16)); e.write_bytes(p, d + bytes(0x30)); e.w32(m, i); e.w32(m + 4, p); self.official('message %x' % i, 0x14E3BC, m)
    def send(self, i, d=b''): self.message(i, d); self.settle()
    def finger(self, i, x, y): self.send(i, struct.pack('<Ihhhhhh', 1, max(0, min(719, int(x))), max(0, min(479, int(y))), -1, -1, -1, -1))
    def touch(self, kind, x, y):
        """kind: down, move, up, double, hold, flick_up, flick_down, flick_left, flick_right"""
        self.finger(dict(down=D0, up=D1, double=D2, move=D3, hold=D5, flick_up=UP, flick_down=DN, flick_left=LF, flick_right=RT)[kind], x, y)
    def tap(self, x, y): self.touch('down', x, y); self.touch('up', x, y)
    def flick(self, k): 
        a = dict(left=(560, 240, 160, 240), right=(160, 240, 560, 240), up=(360, 400, 360, 100), down=(360, 100, 360, 400))[k]
        self.touch('down', *a[:2]); self.touch('move', (a[0] + a[2]) // 2, (a[1] + a[3]) // 2); self.touch('flick_' + k, *a[2:]); self.touch('up', *a[2:])
    def key(self, name): self.send(KEYS[name])
    def press(self, name):
        if name == 'rec' and self.page() == 0x2000:                                      # the camera leaves this page when the film is on the card; here nothing is recorded
            self.note('停止录像（模拟器没有真的录，直接回到取景）'); self.official('movie off', 0x15DB34, 0x2D, 0); self.settle(); return self.open(0)
        for k in dict(half=('half',), half_up=('half_up',), full=('full',), full_up=('full_up',), rec=('rec', 'rec_mid', 'rec_up'), play=('play', 'play_up'), q=('q', 'q_up'), both=('play', 'q', 'play_hold', 'q_hold', 'play_up', 'q_up'))[name]: self.key(k)
    def dial(self, d): self.send(0x200C1, struct.pack('<i', d))
    def mode(self, n): self.slot = n; self.send(0x200C0, struct.pack('<I', n))
    def shot_taken(self):
        self.shots += 1; self.dark = self.now + 250; self.back_at = self.now + 500; self.note('快门：第 %d 张（只计数，不成像）' % self.shots)
    back_at = 0
    def after_shot(self):
        """the camera's messages after a photo; with a film in the camera our module counts it"""
        self.number += 1
        if self.S and 'roll_exposed' in self.S and self.e.r32(ROLL) >> 24: self.expose(); self.closed(self.number)
        self.send(5, struct.pack('<I', 1)); self.send(5, bytes(4)); self.ready_words(); self.settle()          # 5: the exposure is over, ready for the next one
    def ready_words(self):
        e = self.e
        for a, v in ((0xC15147B4, 0), (0xC15147B8, 0), (0xC15147C0, 0), (0xC09C306C, 1), (0xC09B84E0, 1), (0xC09B7EE4, 1), (S0, 0), (S0 + 0xB0, 0), (0xC1424AFC, 500), (0xC14010D0, 1), (0xC14010C4, 80),
                     (0xC1406894, 28), (0xC1406890, 1250), (0xC150F9F0, 200)): e.w32(a, v)       # what the metering would say: F2.8, 1/125 s, ISO 200
        e.w8(0xC09B7EE4 + 5, 1); e.w32(0xC09B7EE4 + 0x18, 1); e.w8(S0 + 0x22, 0); e.w8(0xC1514787, 0)
    def redraw(self): o = self.e.r32(CTX + 0x184); self.draw(self.e.r32(o + 0x41C), self.e.r32(o + 0x444))
    def open(self, i): self.official('open', 0x14930C, CTX, i); self.settle()
    # ---- what the display shows
    def colours(self, layer):
        w = np.frombuffer(self.e.read_bytes(0xC150B9EC + 1024 * layer, 1024), '<u4').astype(np.int64); L, A, cr, cb = w >> 8 & 255, w & 255, (w >> 24 ^ 0x80) - 128, (w >> 16 & 255 ^ 0x80) - 128
        c = np.stack([np.clip(np.round(v), 0, 255) for v in (L + 1.402 * cr, L - .344 * cb - .714 * cr, L + 1.772 * cb)], 1); return c.astype(np.int32), A.astype(np.int32)[:, None]
    def layers(self):
        """bytes of the display buffers, the lowest first; a high page shows 480 lines of its body (planes 5, 6, 7) in the place of layer 4"""
        e = self.e; c = e.r32(e.r32(CTX + 0x184) + 0x428); l = []
        for n in (4, 3, 2, 1):
            k = e.r8(0xC09B2C40 + n - 1)
            if c and n == 4: y = min(e.r32(c + 8), 960); l.append((n, b''.join(e.read_bytes(self.pl[p], 720 * 480) for p in (5, 6, 7))[720 * y:720 * (y + 480)]))
            elif k <= 3: l.append((n, e.read_bytes(0x40000000 | (DISP[k] & 0x0FFFFFFF), 720 * 480)))
        return l
    def live(self): return self.page() in (0, 0x2000, 0x2100)
    def picture(self):
        """PIL picture; self.version goes up when something has changed"""
        l = self.layers(); pg = self.page(); fr = [f for f in self.frames.values() if f[6]] if self.live() else []; crc = 0
        for n, b in l: crc = zlib.crc32(b, crc)
        crc = (crc, pg, str(self.view), str(fr), self.now < self.dark, zlib.crc32(self.e.read_bytes(0xC150B9EC, 4096)), id(self.jpegs))
        if crc == self.crc: return self.im
        im = Image.new('RGB', (720, 480))
        if self.live():
            x, y, w, h, X, Y, W, H = self.view or (0, 0, 720, 480, 0, 0, 720, 480); im.paste(self.scene.crop((x, y, x + w, y + h)).resize((W, H), Image.LANCZOS), (X, Y))
            if self.now < self.dark: im = Image.new('RGB', (720, 480))
        else:
            for x, y, b in self.jpegs:
                try: im.paste(Image.open(io.BytesIO(b)).convert('RGB'), (x, y))
                except Exception: pass
        a = np.array(im).reshape(-1, 3)
        for n, b in l:
            c, t = self.colours({1: 0, 2: 1, 3: 2, 4: 3}[n]); v = np.frombuffer(b, np.uint8); k = t[:, 0][v]
            i = np.flatnonzero(k == 255); a[i] = c[v[i]]; i = np.flatnonzero((k > 0) & (k < 255)); q = k[i][:, None]; a[i] = (a[i] * (255 - q) + c[v[i]] * q) // 255
        im = Image.fromarray(a.reshape(480, 720, 3)); d = ImageDraw.Draw(im)
        for t, col, x0, y0, x1, y1, on in fr: d.rectangle((x0, y0, x1, y1), outline=FRAME.get(col, (255, 255, 255)), width=2)
        self.im, self.crc = im, crc; self.version += 1; return im

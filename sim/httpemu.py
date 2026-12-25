#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ask the YI M1 web server a question, off-line.

    python httpemu.py [options] "/?data={"command":"GetCameraStatus"}"  ["/other" ...]

The firmware's own code runs from the received bytes to the sent bytes:
  HTTP library   0x353064 (server start), 0x4164D8 (accept), 0x416B20 (state machine of all sessions)
  middle layer   0x352B60 (callback), 0x3511AC (request to message), 0x3533C4 (answer)
  network glue   0x225F8 (message 0x34), 0x23EB8 / 0x24268 / 0x2454C / 0x24958 / 0x24AC4 (workers)
  application    0x14F488 (event 0x1000F2), 0x156754 (dispatcher), 0x150FDC (JSON answer)
Replaced by Python: tasks, semaphores, mailboxes, flags, heap, sockets, clock, card access.
Nothing here talks to a network."""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from armemu import Emu, EmuError, PAGE                           # noqa: E402

M32 = 0xFFFFFFFF


class MainEmu(Emu):
    """DRAM is visible at 0x0, 0x40000000, 0x50000000.. and 0xC0000000."""

    def _page(self, p):
        g = self.pages.get(p)
        if g is not None:
            return g
        a = p << PAGE
        top = a >> 28
        if top in (0, 1):
            c = p | 0x40000000 >> PAGE
        elif top in (0xC, 0xD):
            c = p - (0x80000000 >> PAGE)
        else:
            c = p
        g = self.pages.get(c)
        if g is None:
            g = self.pages[c] = bytearray(1 << PAGE)
        self.pages[p] = g
        return g


def demo_card():
    """a card with the camera's own folder and folders of other cameras"""
    jpg = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 24 + b"\xff\xd9"
    c = {}
    for i in range(3):
        c["/DCIM/100CAM_A/IMG_%04d.JPG" % (i + 1)] = (jpg, (2025, 6, 1 + i, 9, 0, 0))
    c["/DCIM/602CAM_B/DSCF0007.JPG"] = (jpg, (2026, 1, 2, 3, 4, 6))
    for i in range(4):
        c["/DCIM/603YICAM/YI%06d.JPG" % (i + 1)] = (jpg, (2026, 12, 20, 12, i, 0))
    c["/DCIM/603YICAM/YI000004.DNG"] = (b"II*\0" + b"d" * 5000, (2026, 12, 20, 12, 3, 0))
    c["/DCIM/603YICAM/YI000005.MP4"] = (b"\0\0\0\x18ftypmp42" + b"m" * 7000, (2026, 12, 20, 13, 0, 0))
    c["/XIAOYI/INDEX.HTM"] = (b"<html>page on the card</html>", (2026, 12, 22, 0, 0, 0))
    c["/XIAOYI/INDEX.XML"] = (b"<html xmlns='http://www.w3.org/1999/xhtml'/>", (2026, 12, 22, 0, 0, 0))
    return c


class HttpCam:
    CTX = 0xC1515200              # application context of the remote commands
    NET = 0xC1434548              # network state; +8 = 2 when a client has joined
    SRV = 0xC159D1C8              # pointer to the server object

    def __init__(self, patch=None, verbose=False, net_state=2, card=None):
        self.e = e = MainEmu()
        e.max_insn = 60_000_000
        self.verbose = verbose
        self.log = []
        self.now = 1000
        self.ids = 1
        self.mbx = {}
        self.jobs = []            # work posted to the worker task: (function, bytes)
        self.events = []          # events for the main application: (id, bytes)
        self.callbacks = []       # user callbacks: (function, bytes)
        self.answers = []         # what was handed to 0x34F3F0
        self.heap = 0x60000000
        self.card = card if card is not None else demo_card()    # {"/DCIM/..": (bytes, (y, m, d, h, mi, s))}
        self.files = {}
        self.install()
        self.install_card()
        if patch:
            patch(self)
        self.start(net_state)

    # ------------------------------------------------------------ helpers
    def say(self, s):
        self.log.append(s)
        if self.verbose:
            print("   |", s)

    def ret(self, v):
        def f(e):
            e.r[0] = v & M32
            return True
        return f

    def malloc(self, n):
        a = self.heap
        self.heap += (n + 0x1F) & ~0xF
        return a

    def cstr(self, a, n=4096):
        if not a:
            return None
        b = self.e.read_bytes(a, n)
        i = b.find(b"\0")
        return b[:i if i >= 0 else n]

    # --------------------------------------------------------------- hooks
    def install(self):
        e = self.e
        H = e.hooks

        def new_id(em):
            self.ids += 1
            em.r[0] = self.ids
            return True

        for a in (0x198B9C, 0x195670, 0x2EAC):                  # create semaphore / flag / task
            H[a] = new_id
        for a in (0x198C98, 0x198D44, 0x198ECC, 0x195740, 0x1957EC, 0x195908, 0x312C, 0x3048, 0x33E0,
                  0x1967EC, 0x1997C8):                           # delete, signal, wait, start, sleep
            H[a] = self.ret(0)

        def mk_mbx(em):
            new_id(em)
            self.mbx[em.r[0]] = []
            return True

        H[0x1996FC] = mk_mbx

        def snd(em):
            self.mbx.setdefault(em.r[0], []).append(em.r[1])
            em.r[0] = 0
            return True

        H[0x199874] = snd

        def rcv(em):
            q = self.mbx.setdefault(em.r[0], [])
            if not q:
                em.r[0] = -0x32 & M32                             # time out
                return True
            em.w32(em.r[1], q.pop(0))
            em.r[0] = 0
            return True

        H[0x1999A4] = rcv

        def malloc(em):
            em.r[0] = self.malloc(em.r[0])
            return True

        H[0x42B8CC] = malloc
        H[0x42B9E8] = self.ret(0)
        H[0x42B850] = self.ret(1)

        def big(em):                                             # 0x34F554(where, id, size, &out)
            em.w32(em.r[3], self.malloc(em.r[2] + 0x1000))
            em.r[0] = 0
            return True

        H[0x34F554] = big

        def mset(em):                                            # 0x2FDE70(dst, size, value): large blocks go through DMA
            em.write_bytes(em.r[0], bytes([em.r[2] & 0xFF]) * em.r[1])
            return True

        def mcpy(em):                                            # 0x2FDE68(dst, src, size)
            em.write_bytes(em.r[0], em.read_bytes(em.r[1], em.r[2]))
            return True

        H[0x2FDE70] = mset
        H[0x2FDE68] = mcpy
        H[0x4178C8] = self.ret(1)                                # address of the listening socket
        H[0x417B4C] = self.ret(1)                                # open the listening socket

        def clock(em):
            em.r[0] = self.now
            return True

        H[0x13DDC] = clock

        def worker(em):                                          # 0x26C8C(function, data, size)
            f, p, n = em.r[:3]
            self.jobs.append((f, em.read_bytes(p, n)))
            em.r[0] = 0
            return True

        H[0x26C8C] = worker

        def event(em):                                           # 0x2547C(event, data, size)
            i, p, n = em.r[:3]
            self.events.append((i, em.read_bytes(p, n)))
            em.r[0] = 0
            return True

        H[0x2547C] = event

        def event2(em):                                          # 0x14DEFC(event, sub, data, size)
            i, _, p, n = em.r[:4]
            self.events.append((i, em.read_bytes(p, n)))
            em.r[0] = 0
            return True

        H[0x14DEFC] = event2

        def user_cb(em):                                         # 0x254E8(function, data, size)
            f, p, n = em.r[:3]
            self.callbacks.append((f, em.read_bytes(p, n)))
            em.r[0] = 0
            return True

        H[0x254E8] = user_cb

        def notify(em):                                          # 0x34F6E4(message, sub, data)
            self.notes.append((em.r[0], em.r[1], em.r[2]))
            em.r[0] = 0
            return True

        self.notes = []
        H[0x34F6E4] = notify

    # ------------------------------------------------- memory card (a dictionary)
    def install_card(self):
        e = self.e
        H = e.hooks

        def key(p):
            p = p.decode("latin1").replace("\\", "/")
            return p[2:] if p[1:2] == ":" else p

        def fopen(ptr, name):
            k = key(name)
            self.say("open %s -> %s" % (name.decode("latin1"), "ok" if k in self.card else "not found"))
            if k not in self.card:
                return 1
            n = len(self.files) + 1
            self.files[n] = [k, 0]
            e.w32(ptr, n)
            return 0

        def fid(v):
            return self.files.get(v if v < 0x10000 else e.r32(v))

        def h_open1(em):                                         # 0xF06D0(&handle, path, mode)
            em.r[0] = fopen(em.r[0], self.cstr(em.r[1]))
            return True

        def h_open2(em):                                         # 0x3148D0(drive, &{path, mode}, &file, 0, &error)
            em.r[0] = fopen(em.r[2], self.cstr(em.r32(em.r[1])))
            return True

        def h_size(em):                                          # 0x3155E8(file, &size64, &error)
            f = fid(em.r[0])
            em.w32(em.r[1], len(self.card[f[0]][0]))
            em.w32(em.r[1] + 4, 0)
            em.r[0] = 0
            return True

        def h_seek(em):                                          # 0x315430(file, low, high, whence)
            fid(em.r[0])[1] = em.r[1]
            self.say("seek %d" % em.r[1])
            em.r[0] = 0
            return True

        def h_read(em):                                          # 0x314FF4(file, buffer, size, &error)
            f = fid(em.r[0])
            d = self.card[f[0]][0][f[1]:f[1] + em.r[2]]
            em.write_bytes(em.r[1], d)
            f[1] += len(d)
            em.r[0] = 0
            return True

        H[0xF06D0] = h_open1
        H[0x3148D0] = h_open2
        H[0x3155E8] = h_size
        H[0x315430] = h_seek
        H[0x314FF4] = h_read
        for a in (0xF06D8, 0x326E98, 0x314C30):                  # close
            H[a] = self.ret(0)

        # picture database: total number, current file, directory entry, date
        pics = sorted((k for k in self.card if k.startswith("/DCIM/")), key=lambda k: (k.split("/")[2], k))
        self.pics = pics
        e.w32(0xC1409408, len(pics))
        tab = e.alloc(4 * len(pics) + 4)
        for i in range(len(pics)):
            e.w32(tab + 4 * i, i)
        e.w32(0xC09B0498, tab)

        def h_count(em):                                         # 0x7577C(&{type, count}) -> 1
            em.w32(em.r[0] + 4, len(pics))
            em.r[0] = 1
            return True

        def h_select(em):                                        # 0xF6D2C(index)
            self.cur = em.r[0]
            k = pics[self.cur].split("/")
            e.w32(0xC14093E8, self.cur)
            e.w32(0xC14093EC, sorted({p.split("/")[2] for p in pics}).index(k[2]))
            e.write_bytes(0xC14038D4, k[2].encode() + b"\0")
            y, m, d, h, mi, s = self.card[pics[self.cur]][1]
            e.w16(0x42B07000 + 2 * self.cur, (y - 1980) << 9 | m << 5 | d)
            e.w16(0x42B1B000 + 2 * self.cur, h << 11 | mi << 5 | s // 2)
            return True

        def h_entry(em):                                         # 0x2BFF0(&entry): 8.3 name
            n, x = pics[self.cur].split("/")[3].split(".")
            em.write_bytes(em.r[0], (n.ljust(8) + x.ljust(3)).encode() + b"\x20" + b"\0" * 8)
            return True

        H[0x7577C] = h_count
        H[0xF6D2C] = h_select
        H[0xF6DF0] = self.ret(0)
        H[0x2BFF0] = h_entry
        H[0xF36A8] = self.ret(1)
        H[0xF3180] = self.ret(0)
        H[0x315FC0] = self.ret(0)
        H[0x2D388] = self.ret(0)                                 # protection flag

        # reduced pictures: the decoder / encoder is replaced by a mark that shows what was asked for
        def h_find(em):                                          # 0x23118("\\DCIM\\603YICAM", "YI000001JPG") -> index or -1
            n = self.cstr(em.r[1]).decode("latin1")
            k = key(self.cstr(em.r[0])) + "/" + n[:8] + "." + n[8:11]
            em.r[0] = pics.index(k) if k in pics else M32
            return True

        def h_small(em):                                         # 0x23418(&{.., +10 buffer, +14 w, +18 h, +20 size}, kind)
            a, q = em.r[0], em.r[1]
            w, h = em.r32(a + 0x14), em.r32(a + 0x18)
            d = b"\xff\xd8 reduced picture: file %d, kind %d, %d x %d \xff\xd9" % (self.cur, q, w, h)
            em.write_bytes(0x40000000 + 4 * em.r32(a + 0x10), d)
            em.w32(a + 0x20, len(d))
            em.r[0] = 0
            return True

        def h_info(em):                                          # 0x757D8(&{index, type}) -> 1
            x = pics[em.r32(em.r[0])].split(".")[1]
            em.w32(em.r[0] + 4, {"JPG": 0, "MP4": 1, "DNG": 3}[x])
            em.r[0] = 1
            return True

        def h_dims(em):                                          # 0x75C6C(&{width, height}, index)
            em.w16(em.r[0], 5184)
            em.w16(em.r[0] + 2, 3888)
            em.r[0] = 1
            return True

        def h_len(em):                                           # 0x75C2C(&size, index)
            em.w32(em.r[0], len(self.card[pics[em.r[1]]][0]))
            em.r[0] = 1
            return True

        H[0x23118] = h_find
        H[0x23418] = h_small
        H[0x757D8] = h_info
        H[0x75C6C] = h_dims
        H[0x75C2C] = h_len
        H[0x2C044] = self.ret(0)                                 # open and parse the picture
        H[0x23010] = self.ret(0)                                 # kind of the picture: 0 = normal JPG
        H[0x7CE94] = self.ret(0)
        H[0x61168] = self.ret(0)

    # ---------------------------------------------------------- server start
    def start(self, net_state):
        e = self.e
        cfg = e.alloc(16)
        e.write_bytes(cfg, struct.pack("<4I", 0, 0x20, 0, 1))    # what 0x21D68 and 0x351404 pass on: port 0 = 80
        e.call(0x412224, 1)
        r = e.call(0x353064, cfg)
        self.srv = e.r32(self.SRV)
        if r or not self.srv:
            raise SystemExit("server start failed: %d" % r)
        self.say("server object %#x, port %d, max connections %d" %
                 (self.srv, e.r16(self.srv + 0x30008C), e.r32(self.srv + 0x300094)))
        s = e.alloc(8)
        e.write_bytes(s, b"/\0")
        p = e.alloc(8)
        e.write_bytes(p, struct.pack("<2I", s, 0))
        self.slot = e.call(0x3532C8, p)
        self.box = e.r32(0xC146F350 + 4 * self.slot)
        # object of the request task (0xC159D1C4): +0x3C = slot of the registered URI "/"
        self.req = self.malloc(0x2B4)
        e.w32(0xC159D1C4, self.req)
        e.w32(self.req + 0x3C, self.slot)
        e.w32(self.NET + 8, net_state)
        self.http = e.r32(self.srv + 0x7C)                       # the "server" of the library
        self.pool = e.r32(self.http + 0x20)                      # 2 KB transfer buffers
        self.say("library server %#x, uri slot %d, mailbox %d" % (self.http, self.slot, self.box))

    # ------------------------------------------------------------ connections
    def connect(self):
        """what 0x417CF0 does after accept(): two queues, then the library's accept callback"""
        e = self.e
        c = self.malloc(0x54)
        e.write_bytes(c, b"\0" * 0x54)
        e.w32(c, 0x100)                                          # socket number
        e.w32(c + 0x14, e.call(0x416EE8, self.pool, 0x82))
        e.w32(c + 0x18, e.call(0x416EE8, self.pool, 0x82))
        r = e.call(0x4164D8, self.http, c)
        return c if r else None

    def send(self, conn, data, seg=1460):
        """received bytes, cut into segments as the socket layer would queue them (at most 2040 a piece)"""
        e = self.e
        for i in range(0, len(data), seg):
            part = data[i:i + seg]
            for k in range(0, len(part), 0x7F8):
                b = part[k:k + 0x7F8]
                buf = e.call(0x416C24, e.r32(e.r32(conn + 0x14) + 4))
                e.w32(buf + 4, len(b))
                e.write_bytes(buf + 8, b)
                e.call(0x416FC0, e.r32(conn + 0x14), buf)

    def recv(self, conn):
        """bytes the socket layer would send; second value: the library asked to close"""
        e = self.e
        q = e.r32(conn + 0x18)
        out, closed = b"", False
        mark = e.r32(0xC146F328)
        while True:
            b = e.call(0x417028, q)
            if not b:
                break
            if e.read_bytes(b, 8) == e.read_bytes(mark, 8):
                closed = True
                e.call(0x417098, q)
                continue
            s, n = e.r32(b), e.r32(b + 4)
            out += e.read_bytes(b + 8 + s, n - s)
            e.call(0x417098, q)
        return out, closed

    # -------------------------------------------------------------- one round
    def step_library(self):
        t = self.e.alloc(4)
        self.e.call(0x416B20, self.http, t)

    def step_requests(self):
        """request task 0x3512F8: take one request from the mailbox, turn it into message 0x34"""
        while self.mbx.get(self.box):
            self.notes = []
            self.e.call(0x3511AC, self.req)
            for m, sub, data in self.notes:
                if m == 0x34:
                    self.message(data)
                else:
                    self.say("note %#x sub %d data %#x" % (m, sub, data))

    def message(self, data):
        """network task: message 0x34 -> 0x225F8 (record, event 0x1000F2)"""
        e = self.e
        m = e.alloc(0x40)
        e.w32(m + 0x28, data)
        e.call(0x225F8, m)

    def step_app(self):
        """main task: handler 0x14F488 of the network events"""
        e = self.e
        while self.events:
            i, d = self.events.pop(0)
            p = e.alloc(max(16, len(d)))
            e.write_bytes(p, d)
            m = e.alloc(16)
            e.w32(m, i)
            e.w32(m + 4, p)
            if i == 0x1000F2 and len(d) == 12:
                self.say("event %#x: id %d, handle %d, uri %r" % ((i,) + struct.unpack("<2I", d[:8]) +
                                                                  (self.cstr(struct.unpack("<I", d[8:])[0]),)))
            e.call(0x14F488, m)

    def step_worker(self):
        e = self.e
        while self.jobs:
            f, d = self.jobs.pop(0)
            p = e.alloc(0x208)
            e.write_bytes(p, d)
            self.say("worker %#x data %s" % (f, " ".join("%x" % x for x in struct.unpack("<%dI" % (len(d) // 4), d))))
            e.call(f, p)

    def step_reader(self):
        """file task 0x352DA8: fills the two 128 KB buffers of a file answer"""
        e = self.e
        q = self.mbx.get(e.r32(0xC146F35C), [])
        for _ in range(len(q)):                                  # it posts itself again while the file is not finished
            e.call(0x352C38, q.pop(0))

    def hang_up(self, conn):
        """the client closes: 0x417BEC puts the close marker into the input queue"""
        self.e.call(0x416FC0, self.e.r32(conn + 0x14), self.e.r32(0xC146F328))
        self.pump([conn], 8)

    def step_callbacks(self):
        e = self.e
        while self.callbacks:
            f, d = self.callbacks.pop(0)
            if not f:
                continue
            p = e.alloc(0x98)
            e.write_bytes(p, d)
            self.say("callback %#x data %s" % (f, " ".join("%x" % x for x in struct.unpack("<%dI" % (len(d) // 4), d))))
            e.call(f, p)

    def pump(self, conns, rounds=400):
        """run everything until nothing moves; returns {conn: (bytes, closed)}"""
        out = {c: [b"", False] for c in conns}
        idle = 0
        for _ in range(rounds):
            before = sum(len(v[0]) for v in out.values()), len(self.log)
            self.step_library()
            self.step_requests()
            self.step_app()
            self.step_worker()
            self.step_library()
            self.step_reader()
            self.step_library()
            for c in conns:
                b, z = self.recv(c)
                out[c][0] += b
                out[c][1] |= z
            self.step_callbacks()
            self.step_app()
            after = sum(len(v[0]) for v in out.values()), len(self.log)
            idle = idle + 1 if before == after else 0
            if idle > 6:
                break
        return out

    def get(self, uri, headers=None, method="GET", seg=1460, extra=(), keep=False):
        if isinstance(uri, str):
            uri = uri.encode("latin1")
        h = headers if headers is not None else [
            ("Host", "192.168.0.10"),
            ("Upgrade-Insecure-Requests", "1"),
            ("User-Agent", "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
                           "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"),
            ("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
            ("Accept-Language", "zh-CN,zh-Hans;q=0.9"),
            ("Accept-Encoding", "gzip, deflate"),
            ("Connection", "keep-alive")]
        h = list(h) + list(extra)
        req = method.encode() + b" " + uri + b" HTTP/1.1\r\n" + b"".join(
            ("%s: %s\r\n" % kv).encode() for kv in h) + b"\r\n"
        c = self.connect()
        if c is None:
            return None, True
        self.send(c, req, seg)
        b, z = self.pump([c])[c]
        if not z and not keep:
            self.hang_up(c)
        return b, z


def show(uri, ans):
    b, closed = ans
    print("GET %s" % (uri if isinstance(uri, str) else uri.decode("latin1")))
    if not b:
        print("   (no answer)%s" % ("  connection closed" if closed else "  connection stays open"))
        return
    head, _, body = b.partition(b"\r\n\r\n")
    for ln in head.split(b"\r\n"):
        print("   " + ln.decode("latin1"))
    print("   ")
    t = body[:1200]
    print("   %r%s" % (t.decode("latin1"), " ... (%d bytes)" % len(body) if len(body) > len(t) else ""))
    print("   -> %d bytes of body, %s" % (len(body), "server closes" if closed else "connection stays open"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("uri", nargs="+")
    ap.add_argument("-v", action="store_true", help="show the internal steps")
    ap.add_argument("--state", type=int, default=2, help="network state (2 = a client has joined)")
    a = ap.parse_args()
    cam = HttpCam(verbose=a.v, net_state=a.state)
    for u in a.uri:
        show(u, cam.get(u))


if __name__ == "__main__":
    main()

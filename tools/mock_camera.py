#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stand-in for the camera's web server, for testing src/f2/page/index.html on the PC.

    python tools/mock_camera.py [PORT]      default 8123

Answers "/" with the page and "/?data={...}" with the camera's commands, in the
formats found by running the camera's own code (notes/net_http.md): positions
in the list count from the newest file, the answer runs from old to new, dates
are seconds with the local time taken as UTC, Range requests work.  Pictures
are made from the sample templates inside the official firmware and have the
inner structure of an M1 file: EXIF thumbnail, MPF block, main picture,
1440 x 1080 preview at the end.  One JSON request at a time; a second one that
overlaps gets a broken answer, as on the camera."""
import calendar
import io
import json
import os
import re
import struct
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from m1img import Image as Firmware                                # noqa: E402

SPEED = float(os.environ.get("MOCK_SPEED", 2.5e6))                  # bytes per second
JSON_BUSY = threading.Lock()
STATS = {"json": 0, "overlap": 0, "bytes": 0}


def jpeg(im, q=85):
    f = io.BytesIO()
    im.save(f, "JPEG", quality=q)
    return f.getvalue()


def m1_file(im, big=(2592, 1944)):
    """a JPEG with the inner structure of the M1's own files"""
    im = im.convert("RGB")
    w, h = im.size
    s = min(w * 3, h * 4)
    im = im.crop(((w - s // 3) // 2, (h - s // 4) // 2, (w + s // 3) // 2, (h + s // 4) // 2))
    main, prev, th = jpeg(im.resize(big), 90), jpeg(im.resize((1440, 1080)), 80), jpeg(im.resize((160, 120)), 75)
    t = b"II*\0\x08\0\0\0" + struct.pack("<H", 1) + struct.pack("<HHI4s", 0x10F, 2, 3, b"YI\0\0") + struct.pack("<I", 26)
    t += struct.pack("<H", 2) + struct.pack("<HHII", 0x201, 4, 1, 0x400) + struct.pack("<HHII", 0x202, 4, 1, len(th)) + b"\0" * 4
    exif = b"Exif\0\0" + t.ljust(0x400, b"\0") + th
    exif = b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif
    body = main[2:]
    body = body[2 + struct.unpack(">H", body[2:4])[0]:] if body[:2] == b"\xff\xe0" else body
    at = 2 + len(exif) + 8                                          # file offset of the MPF header
    total = 2 + len(exif) + 4096 + len(body)
    ent = struct.pack("<IIIHH", 0x030000, total, 0, 0, 0) + struct.pack("<IIIHH", 0x010001, len(prev), total - at, 0, 0)
    m = b"II*\0\x08\0\0\0" + struct.pack("<H", 3) + struct.pack("<HHI4s", 0xB000, 7, 4, b"0100") + struct.pack("<HHII", 0xB001, 4, 1, 2)
    m += struct.pack("<HHII", 0xB002, 7, 32, 50) + b"\0" * 4 + ent
    return b"\xff\xd8" + exif + b"\xff\xe2\x0f\xfe" + (b"MPF\0" + m).ljust(4092, b"\0") + body + prev


def live_tail(photo, im, n=24, w=720, h=480):
    """what the camera appends to a photo taken in Live mode"""
    from PIL import ImageDraw
    body, x = b"\0" * (-len(photo) % 512), [0x564C314D, 1, n, w, h, len(photo), 0, 0]
    base = im.convert("RGB").resize((640 + 120, h + 80))
    for k in range(n):
        f = Image.new("RGB", (w, h))                                # 4:3 picture in the middle of the 3:2 screen
        f.paste(base.crop((5 * k, 3 * k, 5 * k + 640, 3 * k + h)), (40, 0))
        d = ImageDraw.Draw(f)
        d.ellipse((60 + 22 * k, 200, 140 + 22 * k, 280), fill=(230, 70, 40))
        j = jpeg(f, 85)
        x += [len(body), len(j), (n - 1 - k) * 66 + 20]
        body += j.ljust((len(j) + 511) & ~511, b"\0")
    x[6] = len(body)
    x += [0] * (253 - len(x)) + [len(body) + 1024, 0x564C314D, 0xD9FF0000]
    return body + struct.pack("<256I", *x)


def camera_header(j):
    """replace our EXIF segment by one the camera wrote itself (it has the maker note that carries Apple's mark)"""
    t = TEMPLATES[7]
    n = 4 + int.from_bytes(t[4:6], "big")
    p = 4 + int.from_bytes(j[4:6], "big")
    return t[:n] + j[p:]


def templates():
    seg = [(va, d) for n, va, d in Firmware().segs if n == "rodata"][0]
    u = lambda a: int.from_bytes(seg[1][a - seg[0]:a - seg[0] + 4], "little")
    return [seg[1][u(0x6E68E4 + 8 * i) - seg[0]:][:u(0x6E68E8 + 8 * i)] for i in range(9)]


TEMPLATES = templates()
PICS = [m1_file(Image.open(io.BytesIO(b))) for b in TEMPLATES]
for _i in (0, 4):                                                  # two of the nine pictures were taken in Live mode
    _p = bytearray(camera_header(PICS[_i]))
    if _i == 4:                                                    # EXIF orientation 6: camera held upright
        _t = _p.index(struct.pack("<HHI", 0x112, 3, 1))
        _p[_t + 8:_t + 10] = struct.pack("<H", 6)
    _p = bytes(_p)
    PICS[_i] = _p + live_tail(_p, Image.open(io.BytesIO(TEMPLATES[_i])))
FILES = []                                                         # oldest first, like the camera's own list
for i in range(int(os.environ.get("MOCK_FILES", 64))):
    kind = "video" if i % 17 == 5 else "raw" if i % 13 == 7 else "picture"
    ext = {"video": "MP4", "raw": "DNG", "picture": "JPG"}[kind]
    d = calendar.timegm((2026, 12, 18 + i // 14, 8 + i % 14, i * 7 % 60, 0))
    FILES.append({"path": "/DCIM/603YICAM/PC%02d%04d.%s" % (18 + i // 14, 300 + i, ext), "date": str(d), "filetype": kind, "protectStatus": False})


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def answer(self, body, ctype="application/json", code=200, extra=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        STATS["bytes"] += len(body)
        try:
            for i in range(0, len(body), 65536):
                self.wfile.write(body[i:i + 65536])
                time.sleep(len(body[i:i + 65536]) / SPEED)
        except OSError:
            self.close_connection = True

    def js(self, o):
        self.answer(json.dumps(o, separators=(",", ":")).encode())

    def do_GET(self):
        q = urllib.parse.unquote(self.path)
        if q == "/stats":
            return self.js(STATS)
        if q == "/live.wasm":
            with open(os.path.join(ROOT, "src", "f2", "page", "live.wasm"), "rb") as f:
                return self.answer(f.read(), "application/octet-stream")
        if not q.startswith("/?data="):
            with open(os.path.join(ROOT, "src", "f2", "page", "index.html"), "rb") as f:
                return self.answer(f.read(), "text/html")
        r = json.loads(q[7:])
        c = r.get("command")
        if c == "GetFile":
            k = [f["path"] for f in FILES].index(r["path"])
            b = PICS[k % 9]
            size = {"Original": 0, "MidThumb": 800, "Thumbnail": 160}.get(r.get("resulotion"))
            if size is None:
                return self.js({"code": 1501, "data": "parameter err"})
            if size:
                im = Image.open(io.BytesIO(b)).convert("RGB")
                im.thumbnail((size, size))
                time.sleep(.3)                                      # the camera has to decode the whole picture
                return self.answer(jpeg(im), "image/jpeg")
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if m:
                a, z = int(m[1]), min(int(m[2] or len(b) - 1), len(b) - 1)
                return self.answer(b[a:z + 1], "image/jpeg", 206, [("Content-Range", "bytes %d-%d/%d" % (a, z, len(b)))])
            return self.answer(b, "image/jpeg")
        STATS["json"] += 1
        if not JSON_BUSY.acquire(blocking=False):
            STATS["overlap"] += 1
            return self.answer(b'{"code":200,"da')
        try:
            time.sleep(.03)
            if c == "GetCameraStatus":
                return self.js({"code": 200, "data": {"batteryLevel": "80", "SurplusPhotoCnts": "2315", "lenVer": "1.1", "lenType": "MOCK"}})
            if c == "GetFileList":
                a, b, n = max(int(r["range_start"]), 1), int(r["range_end"]), len(FILES)
                if b < 1 or b < a:
                    return self.js({"code": 1502, "data": "get filelist err"})
                if a > n:
                    return self.js({"code": 1506, "data": "no pic anymore err"})
                return self.js({"code": 200, "data": FILES[max(n - b, 0):n - a + 1]})
            self.js({"code": 1000, "data": "http general error"})
        finally:
            JSON_BUSY.release()

    def do_POST(self):                                              # test only: take a file made by the page
        d = os.environ.get("MOCK_SAVE")
        n = os.path.basename(self.path)
        if not d or not re.fullmatch(r"[\w.]+", n):
            return self.send_error(404)
        with open(os.path.join(d, n), "wb") as f:
            f.write(self.rfile.read(int(self.headers["Content-Length"])))
        self.js({"code": 200})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8123
    print("http://localhost:%d/   %d files, %d KB a picture" % (port, len(FILES), len(PICS[0]) // 1024), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()

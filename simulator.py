"""The simulator with a window: the camera's screen in the browser, the mouse is the finger.

  python simulator.py                          3.2-f2 with the module (build/3_live and build/4_module)
  python simulator.py FIRMWARE.bin             another firmware file, for example build/1_text_test/firmware.bin (without the module)
  options   --no-module    3.2-f2 alone        --lang ENG     CHS, CHT or ENG
            --picture P    your own photo in front of the lens    --port N    --no-browser

Stop it with Ctrl+C in the window where it was started.  It listens on this computer only (127.0.0.1)."""
import argparse, http.server, io, json, os, queue, sys, threading, time, traceback, webbrowser
sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.abspath(__file__)); START = os.getcwd()
class Window:
    def __init__(self, a):
        self.a = a; self.todo = queue.Queue(); self.new = threading.Condition(); self.png = b''; self.version = 0; self.lang = a.lang; self.text = '正在开机…'; self.log = []; self.mode = 1; self.stop = False; self.cam = None
    def boot(self):
        self.text = '正在开机…'; t = time.time(); self.cam = None
        self.cam = self.Camera(self.lang, self.a.module, self.a.picture); self.text = '已开机，用了 %.1f 秒' % (time.time() - t); print(self.text, flush=True)
    def do(self, c):
        k = c.get('a'); m = self.cam
        if k == 'again': self.lang = c.get('lang') if c.get('lang') in ('CHS', 'CHT', 'ENG') else self.lang; self.boot()
        elif k == 'key': m.press(c['k'])
        elif k == 'dial': m.dial(1 if c['d'] > 0 else -1)
        elif k == 'mode': m.mode(int(c['n']) & 7)
        else: m.touch(k, float(c['x']), float(c['y']))
    def show(self):
        m = self.cam; im = m.picture(); self.mode = m.slot; self.log = [t for _, t in m.events[-80:]]
        self.text = '%s · 页面 %04X %s · 按了 %d 次快门 · %s' % (self.name, m.page(), self.PAGES.get(m.page(), ''), m.shots, self.lang)
        if im is not self.last: b = io.BytesIO(); im.save(b, 'PNG', compress_level=1); self.last = im; self.set(b.getvalue())
    last = None
    def set(self, b):
        with self.new: self.png = b; self.version += 1; self.new.notify_all()
    def work(self):
        """the camera lives in one thread; the web server's threads only hand over what was clicked"""
        while not self.stop:
            try: c = self.todo.get(timeout=.05)
            except queue.Empty: c = None
            try:
                if self.cam is None: self.boot()
                self.cam.clock_on()
                while c: self.do(c); c = self.todo.get_nowait() if not self.todo.empty() else None
                self.cam.step()
                if self.cam.wiped: self.boot(); self.cam.note('恢复出厂设置：设置回到出厂时的样子。真机上要自己关机再开机，这里已经替你重新开机')
                self.show()
            except Exception: self.log = traceback.format_exc().splitlines()[-6:]; print('\n'.join(self.log), file=sys.stderr, flush=True); time.sleep(.5)
class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = os.name != 'nt'; daemon_threads = True; window = None               # Windows would give the same port to two simulators without a word
    def handle_error(self, *a): pass                                                           # a closed page is no error
def server(port):
    class Page(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *a): pass
        def out(self, code, kind, b, **h):
            self.send_response(code); self.send_header('Content-Type', kind); self.send_header('Content-Length', str(len(b))); self.send_header('Cache-Control', 'no-store')
            for k, v in h.items(): self.send_header(k.replace('_', '-'), v)
            self.end_headers(); self.wfile.write(b)
        def ours(self): return (self.headers.get('Host') or '').split(':')[0] in ('127.0.0.1', 'localhost')
        def do_GET(self):
            p = self.path.split('?')[0]; w = self.server.window
            if not self.ours(): self.out(403, 'text/plain', b'')
            elif p == '/': self.out(200, 'text/html; charset=utf-8', open(os.path.join(ROOT, 'sim', 'window.html'), 'rb').read())
            elif p == '/frame':
                v = int(self.path.partition('v=')[2] or -1)
                with w.new:
                    if w.version == v or not w.png: w.new.wait(.4)
                    n, b = w.version, w.png
                if n == v or not b: self.out(204, 'image/png', b'')
                else: self.out(200, 'image/png', b, X_Version=str(n))
            elif p == '/shot.png': self.out(200, 'image/png', w.png)
            elif p == '/state': self.out(200, 'application/json', json.dumps(dict(text=w.text, log=w.log, mode=w.mode, lang=w.lang), ensure_ascii=False).encode())
            else: self.out(404, 'text/plain', b'')
        def do_POST(self):
            b = self.rfile.read(min(int(self.headers.get('Content-Length') or 0), 4096)); w = self.server.window
            if not self.ours() or self.path != '/do': return self.out(403, 'text/plain', b'')
            try: w.todo.put(json.loads(b)); self.out(204, 'text/plain', b'')
            except ValueError: self.out(400, 'text/plain', b'')
    return Server(('127.0.0.1', port), Page)
def main(argv=None, wait=True):
    a = argparse.ArgumentParser(description='小蚁 M1 模拟器', usage=__doc__); a.add_argument('firmware', nargs='?'); a.add_argument('--no-module', dest='module', action='store_false'); a.add_argument('--lang', default='CHS', choices=('CHS', 'CHT', 'ENG'))
    a.add_argument('--picture'); a.add_argument('--port', type=int, default=8017); a.add_argument('--no-browser', dest='browser', action='store_false'); a = a.parse_args(argv)
    usual = os.path.join(ROOT, 'build', '3_live', 'firmware.bin'); f = os.path.abspath(os.path.join(START, a.firmware)) if a.firmware else usual
    if a.picture: a.picture = os.path.abspath(os.path.join(START, a.picture))
    if not os.path.isfile(f): sys.exit('没有这个文件：%s\n先运行 python build_all.py 你的官方固件.bin' % f)
    if os.path.normcase(os.path.realpath(f)) != os.path.normcase(os.path.realpath(usual)): a.module = False; os.environ['M1_FIRMWARE'] = f          # the module needs the loader of 3.2-f2
    try: s = server(a.port)
    except OSError: sys.exit('端口 %d 已经有程序在用，多半是另一个模拟器。先到那个窗口按 Ctrl+C 结束它，或者加上 --port %d' % (a.port, a.port + 1))
    print('正在准备%s…' % ('' if a.module or not a.firmware else '：先解开这个固件，第一次大约二十秒'), flush=True)
    os.chdir(ROOT); sys.path.insert(0, os.path.join(ROOT, 'sim')); import window
    w = Window(a); w.Camera, w.PAGES = window.Camera, window.PAGES; w.name = os.path.basename(os.path.dirname(f)) + ('＋模块' if a.module else '')
    s.window = w; threading.Thread(target=w.work, daemon=True).start(); threading.Thread(target=s.serve_forever, daemon=True).start()
    u = 'http://127.0.0.1:%d/' % s.server_address[1]; print('模拟器：%s   （按 Ctrl+C 结束）' % u, flush=True)
    if a.browser: webbrowser.open(u)
    if not wait: return w, s, u
    try:
        while True: time.sleep(1)
    except KeyboardInterrupt: w.stop = True; s.shutdown()
if __name__ == '__main__': main()

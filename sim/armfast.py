"""The processor of armemu.py in C (armfast.c): same instructions, same memory, more than a hundred times as fast.  Compiled once with zig, into build/.

armemu.py takes this one by itself when there is a compiler; with M1_SLOW=1 the one written in Python stays.  Runs that log every reading,
every instruction or every call (log_r, trace_pc, calls, ro_guard) always use the one in Python.  log_w works with both, but the C program has to
know which writes are of interest: watch = dict(only=[(from, to), ...]) or dict(without=[(from, to), ...]), and pc=(from, to) for the
addresses of the writing program.  Without watch a run with log_w uses the processor in Python."""
import ctypes as C, hashlib, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
RETURNED, LIMIT, HOOK, STEP, FAILED, UNMASKED = range(6)
FAULT = C.CFUNCTYPE(C.c_size_t, C.c_uint32); IO = C.CFUNCTYPE(C.c_int64, C.c_uint32, C.c_uint32); WROTE = C.CFUNCTYPE(None, C.c_uint32, C.c_uint32, C.c_uint32)
class State(C.Structure):
    _fields_ = [('r', C.c_uint32 * 16)] + [(n, C.c_uint32) for n in ('n', 'z', 'c', 'v', 't', 'pc')] + [('icount', C.c_uint64), ('limit', C.c_uint64), ('page', C.c_void_p), ('hookpage', C.c_void_p), ('hooks', C.c_void_p),
                ('fault', FAULT), ('io', IO), ('wrote', WROTE), ('watch', C.c_void_p)] + [(n, C.c_uint32) for n in ('from_', 'to', 'io_on', 'failed', 'status', 'irq_off')]
def library():
    """compiles armfast.c when it is new; returns the loaded library"""
    sys.path.insert(0, os.path.join(ROOT, 'tools')); import cc
    src = open(os.path.join(HERE, 'armfast.c'), 'rb').read(); d = os.path.join(ROOT, 'build'); os.makedirs(d, exist_ok=True)
    win = os.name == 'nt'; name = os.path.join(d, 'armfast_%s%s' % (hashlib.sha256(src).hexdigest()[:12], '.dll' if win else '.so'))
    if not os.path.exists(name):
        with tempfile.TemporaryDirectory(dir=d) as t:
            new = os.path.join(t, 'new' + name[-4:])
            subprocess.run([cc.zig(), 'cc'] + (['-target', 'x86_64-windows-gnu'] if win else ['-fPIC']) + ['-O2', '-shared', '-s', '-fno-sanitize=undefined', '-o', new, os.path.join(HERE, 'armfast.c')], check=True)
            try: os.replace(new, name)
            except OSError: assert os.path.exists(name)   # another process was faster and already uses it
    lib = C.CDLL(name); lib.arm_run.argtypes = [C.POINTER(State), C.c_int]; lib.arm_run.restype = C.c_int; return lib
class Pages(dict):
    """page number -> bytearray, as in armemu.py; the C program gets the address of each"""
    def __init__(self, items=()):
        super().__init__(); self.table = (C.c_size_t * (1 << 20))()
        for p, g in dict(items).items(): self[p] = g
    def __setitem__(self, p, g): super().__setitem__(p, g); self.table[p] = C.addressof(C.c_char.from_buffer(g))
    def __delitem__(self, p): super().__delitem__(p); self.table[p] = 0
    def clear(self): super().clear(); C.memset(self.table, 0, C.sizeof(self.table))
    def update(self, *a, **k): [self.__setitem__(p, g) for p, g in dict(*a, **k).items()]
    def pop(self, p, *d): self.table[p] = 0; return super().pop(p, *d)
    def setdefault(self, p, g=None):
        if p not in self: self[p] = g
        return self[p]
def make(Emu, EmuError, PAGE, PMASK, MAGIC_RET):
    lib = library()
    class Fast(Emu):
        watch = None
        @property
        def pages(self): return self._pages
        @pages.setter
        def pages(self, d):
            """new memory = new processor: also when copy() has taken over all fields of another one"""
            self._pages = Pages(d); s = self._st = State(); self._hookpage = (C.c_uint8 * (1 << 20))(); self._hookset = (C.c_uint32 * 4096)(); self._hooked = self._watched = self._error = None; self._deep = 0; self._until_due = False
            s.page = C.addressof(self._pages.table); s.hookpage = C.addressof(self._hookpage); s.hooks = C.addressof(self._hookset)
            def guarded(f):
                """a Python function that is called from C: gets the registers as they are, keeps an error for later"""
                def g(*a):
                    t = self._now
                    try: self.pc = t.pc; self.icount = t.icount; self.r[:] = t.r; return f(*a)
                    except BaseException as x: self._error = x; t.failed = 1; return 0
                    finally:
                        if self._until_due: t.limit = min(t.limit, self.due)
                return g
            def fault(p):
                self._page(p); return self._pages.table[p]
            def io(a, n): v = self.io_read(a, n); return -1 if v is None else v & 0xFFFFFFFF
            def wrote(a, n, v): self.log_w(a, n, v, self.pc)
            s.fault = self._fault = FAULT(fault); s.io = self._io_c = IO(guarded(io)); s.wrote = self._wrote = WROTE(guarded(wrote))
        def _sync(self, s):
            """hooks and watched pages for the C program; both seldom change"""
            k = self.hooks.keys() | self.code_hooks.keys()
            if k != self._hooked:
                C.memset(self._hookpage, 0, 1 << 20); C.memset(self._hookset, 255, 4096 * 4); self._hooked = k; assert len(k) < 3000
                for a in k:
                    self._hookpage[a >> 12] = 1; i = (a * 2654435761 & 0xFFFFFFFF) >> 20
                    while self._hookset[i] != 0xFFFFFFFF: i = (i + 1) & 4095
                    self._hookset[i] = a
            if self.log_w is None: s.watch = None; return
            if self._watched is not self.watch:
                w = self._watched = self.watch; t = self._watchpage = (C.c_uint8 * (1 << 20))(); at = C.addressof(t); s.from_, s.to = w.get('pc', (0, 0xFFFFFFFF))
                if 'only' not in w: C.memset(at, 1, 1 << 20)
                for a, b in w.get('only', ()): C.memset(at + (a >> 12), 1, ((b - 1) >> 12) - (a >> 12) + 1)
                for a, b in w.get('without', ()):                                       # whole pages only: the rest is reported all the same
                    if (b >> 12) > (a + PMASK >> 12): C.memset(at + (a + PMASK >> 12), 0, (b >> 12) - (a + PMASK >> 12))
            s.watch = C.addressof(self._watchpage)
        def quick(self): return not (self.log_r or self.log_w and self.watch is None or self.trace_pc is not None or self.calls is not None or self.ro_guard)
        def burst(self, limit, skip, status=0):
            """the C program until something happens that Python has to do"""
            s = State.from_buffer_copy(self._st) if self._deep else self._st; r = self.r; old = getattr(self, '_now', None); self._sync(s)
            s.r[:] = r; s.n, s.z, s.c, s.v, s.t = int(self.n), int(self.z), int(self.c), int(self.v), self.t; s.icount = self.icount; s.limit = limit; s.io_on = self.io_read is not None; s.failed = 0; s.status = status
            if status: s.irq_off = self.irq_off
            self._now = s; self._deep += 1; self._until_due = status == 2
            try: k = lib.arm_run(C.byref(s), skip)
            finally: self._deep -= 1; self._now = old; self._until_due = False
            r[:] = s.r; self.n, self.z, self.c, self.v, self.t = s.n, s.z, s.c, s.v, s.t; self.icount = s.icount; self.pc = s.pc
            if status: self.irq_off = bool(s.irq_off)
            if k == FAILED: x, self._error = self._error, None; raise x
            return k
        def one(self):
            """one instruction with the processor in Python"""
            r = self.r; pc = r[15]
            if self.t: self._thumb(pc); return
            g = self.pages.get(pc >> PAGE)
            if g is None: raise EmuError("fetch from unmapped %#x (lr=%#x)" % (pc, r[14]))
            w = int.from_bytes(g[pc & PMASK:(pc & PMASK) + 4], 'little'); f = self.dcache.get((pc, w))
            if f is None: f = self.dcache[pc, w] = self._decode(w, pc)
            if f[0] != 14 and not self._cond(f[0]): r[15] = pc + 4; return
            r[15] = pc + 8
            if not f[1](): r[15] = pc + 4
        def hook(self):
            """the Python function at this address -> True: the instruction itself is still to be done"""
            pc = self.pc; r = self.r; h = self.hooks.get(pc)
            if h is not None and h(self): lr = r[14]; self.t = lr & 1; r[15] = lr & ~1; return False
            if h is not None and r[15] != pc: return False
            h = self.code_hooks.get(pc)
            if h is not None: h(self)
            return r[15] == pc
        def run(self, max_insn=None):
            if not self.quick(): return Emu.run(self, max_insn)
            lim = self.icount + (max_insn or self.max_insn); skip = 0
            while True:
                k = self.burst(lim, skip); skip = 0
                if k == RETURNED: return
                if k == LIMIT: raise EmuError("instruction limit at pc=%#x" % self.r[15])
                if k == HOOK: skip = int(self.hook())
                else: self.one()
        def go_quick(self, nested, until):
            """main loop of simcore.Core: interrupts and other tasks come when icount has reached due"""
            r = self.r; skip = 0
            while True:
                if not skip:
                    if r[15] == MAGIC_RET:
                        if nested: return
                        raise EmuError("return to nowhere")
                    if not nested and self.icount >= self.due:
                        if until is not None and until(self): return
                        self.service()
                k = self.burst(1 << 62 if nested else self.due, skip, 1 if nested else 2); skip = 0
                if k == HOOK: skip = int(self.hook())
                elif k == UNMASKED: self.due = 0
                elif k == STEP:
                    if not self.t and r[15] >> PAGE not in self.pages: self._page(r[15] >> PAGE)
                    if not self.t and not self.r32(r[15] & ~3): raise EmuError("fetch of zero at %#x (lr=%#x, task %s)" % (r[15], r[14], self.who()))
                    self.one()
    Fast.__name__ = 'Emu'; return Fast

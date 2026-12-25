"""official event handler, setter, worker job and settings store around the colour mode page (used by t_tap.py)"""
import sys, struct
import gui as G
from gui import *
BLK = 0xC1E00000; WORD = 0xC1411088
LOOKS = looks(); NL = len(LOOKS); OURS = list(range(6, 6 + NL)); ONS = {6 + i: l['word'] for i, l in enumerate(LOOKS)}; ENUM = {0: 0, 1: 0x18, 2: 0x27, 3: 0x01, 4: 0x26, **{6 + i: l['number'] for i, l in enumerate(LOOKS)}}
CELL = {0: (150, 95), 2: (360, 95), 1: (570, 95), 3: (150, 238), 4: (360, 238), 6: (570, 238), 7: (150, 381), 8: (360, 381), 9: (570, 381)}      # stored value (6.. = ours) -> middle of the button
CELL = {k: v for k, v in CELL.items() if k < 6 + NL}; ALL = [0, 2, 1, 3, 4] + OURS
def ready(e):
    """settings store with its official start, page 1A00 is the current one, everything that leaves the emulator is noted in e.log"""
    e.log = []; e.flash = None
    for a in (0x198D44, 0x198ECC, 0x198D9C): e.hooks[a] = ret(0)
    def fl(m): m.log.append('FLASH(%x,%x)' % (m.r[0], m.r[1])); m.flash = m.read_bytes(BLK, 0x8F8); m.r[0] = 1; return True
    e.hooks[0xF479C] = fl
    def noapply(m):
        if m.r[2] != 0x41464: m.r[2] = 0                                # only the colour mode's converter runs
    for a in (0x419F0, 0x41A40): e.code_hooks[a] = noapply              # the other settings are not applied to the picture hardware, which is missing here
    e.w32(CTX + 0x184, PAGE); e.w32(CTX + 0x180, 0xFFFFFFFF)
    def rec(name, n=2):
        def f(m): m.log.append((name,) + tuple(hex(m.r[k]) for k in range(n)))
        return f
    e.code_hooks[0x15A7E0] = rec('SET'); e.code_hooks[0x14930C] = rec('OPEN'); e.code_hooks[0x14977C] = rec('BACK'); e.code_hooks[0x81F04] = rec('LIVEVIEW', 1)
    def post(m): m.log.append(('POST', hex(m.r[0]), hex(m.r[1]), m.read_bytes(m.r[2], min(m.r[3], 8)).hex() if m.r[2] and m.r[3] < 64 else '')); m.r[0] = 0; return True
    e.hooks[0x14DEFC] = post
    e.reqs = []
    def req(m): m.log.append(('SCREEN', hex(m.r32(m.r[0])))); m.reqs.append((m.r32(m.r[0]), m.r32(m.r[0] + 4))); m.r[0] = 0; return True
    e.hooks[0x56984] = req
    def job(m): m.jobs.append((m.r[0], m.read_bytes(m.r[1], m.r[2]) if m.r[2] else b'')); m.log.append(('JOB', hex(m.r[0]), m.jobs[-1][1].hex())); m.r[0] = 1; return True
    e.hooks[0x26C8C] = job; e.jobs = []
    e.hooks[0x581B0] = lambda m: True; e.hooks[0x14E734] = ret(1)
def start(e, img=None):
    """settings from the flash block, as at the camera's start"""
    e.write_bytes(BLK, img or bytes(0x8F8)); e.call(0x2F980)
    for g in range(7): e.call(0xA4F2C, 0, 0x80000000 | g << 24)
    e.call(0x41960, 1, 0); e.log.clear()
def ev(e, i, x=None, y=None):
    m, q, d = e.alloc(0x40), e.alloc(0x20), e.alloc(0x40)
    if x is not None: e.write_bytes(d, struct.pack('<Ihhhhhh', 1, x, y, -1, -1, -1, -1))
    e.w32(q, i); e.w32(q + 4, d if x is not None else 0); e.w32(m + 8, i); e.w32(m + 12, q)
    e.call(0x1499CC, CTX, m); screen(e)
def screen(e):
    while e.reqs: f, a = e.reqs.pop(0); e.call(f, a)
def work(e):
    """the worker task's jobs"""
    while e.jobs:
        f, d = e.jobs.pop(0); q = e.alloc(len(d) + 16); e.write_bytes(q, d); e.call(f, q)
def state(e, s): 
    i = 8 * 0x69 + s
    return dict(copy=e.r32(COPY + 4 * i), cur=e.r32(CURR + 4 * i), packed=hex(e.r32(PACKED + 4 * 0x69)), enum=e.r32(ENUMW), word=e.r32(WORD), index=e.r32(INDEX), chosen=[e.r32(e.r32(PAGE + 8 + 4 * k) + 4) for k in range(e.r32(PAGE + 0x40C))])

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the camera's C sources as a DLL for this PC, for tests with ctypes."""
import ctypes
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cc                                                         # noqa: E402

ROOT = os.path.dirname(HERE)


def dll(name, files, extra=()):
    out = os.path.join(cc.CACHE, "dll")
    os.makedirs(out, exist_ok=True)
    n = 0
    while True:                                                   # a loaded DLL cannot be replaced
        p = os.path.join(out, "%s_%d.dll" % (name, n))
        try:
            if os.path.exists(p):
                os.remove(p)
            break
        except OSError:
            n += 1
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=os.path.join(cc.CACHE, "g"), ZIG_LOCAL_CACHE_DIR=os.path.join(cc.CACHE, "l"))
    cmd = [cc.zig(), "cc", "-target", "x86_64-windows-gnu", "-shared", "-O2", "-fno-builtin", "-fwrapv", "-DPC_TEST=1", "-Wall", "-Wextra",
           "-o", p] + list(extra) + [os.path.join(ROOT, f) for f in files]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if r.returncode or "warning" in r.stderr:
        raise SystemExit(r.stderr)
    return ctypes.CDLL(p)

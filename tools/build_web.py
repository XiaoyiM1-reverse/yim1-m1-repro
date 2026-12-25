#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compile the video part of the phone page to WebAssembly.

    build_web.py f2 | module        src/f2/web.c -> src/f2/page/live.wasm, or the same in src/module"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cc                                                         # noqa: E402

ROOT = os.path.dirname(HERE)


def wasm(v="module", out=None):
    src = os.path.join(ROOT, "src", v)
    out = out or os.path.join(src, "page", "live.wasm")
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=os.path.join(cc.CACHE, "g"), ZIG_LOCAL_CACHE_DIR=os.path.join(cc.CACHE, "l"))
    cmd = [cc.zig(), "cc", "-target", "wasm32-freestanding", "-Os", "-ffreestanding", "-nostdlib", "-fno-builtin", "-fwrapv", "-s", "-Wall", "-Wextra",
           "-Wl,--no-entry", "-Wl,--stack,65536", "-o", out] + [os.path.join(src, f) for f in ("web.c", "h264i.c", "livefile.c")]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if r.returncode or "warning" in r.stderr:
        raise SystemExit(r.stderr)
    return os.path.getsize(out)


if __name__ == "__main__":
    print("live.wasm", wasm(*sys.argv[1:2]), "bytes")

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在电脑上测试生成的文件：官方固件的程序在模拟器里真的运行，相机的硬件用替身。先运行 build_all.py。

    python run_tests.py                 主要的测试，大约几分钟
    python run_tests.py full            全部测试
    python run_tests.py only=REGEX      只跑名字符合的，例如 only=roll
    python run_tests.py list            只列出名字和命令
        jobs=N   同时跑几个（默认：处理器核心数的一半，最多 10）。有几个测试自己还会开 2 个进程，
                 所以忙的时候大约有 2N 个进程。想改这个 2，设环境变量 M1_POOL

每个测试的输出在 work/test/log/，汇总在 work/test/summary.txt。测试通过只说明程序在模拟器里正确；没有模拟到的硬件行为要到真机上才知道。"""
import os
import queue
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
J = []
LIMIT = 3600                  # 秒。一个测试超过这么久还没有结束，就停掉它，算失败


def j(name, cmd, group="full"):
    J.append((name, cmd.split(), group))


# ---- the tools themselves
j("asm", "tests/test_asm.py"); j("patch", "tests/test_patch.py", "main")
# ---- change 1 and 2: texts and colours in the firmware
j("text", "tests/test_text.py build/1_text_test/firmware.bin", "main"); j("cores", "tests/cores.py", "main"); j("film", "tests/test_film.py", "main")
# ---- change 3: 3.2-f2
j("f2_check", "tools/check_f2.py", "main")
for a in ("live", "ui CHS", "ui ENG", "web", "play", "plus"):
    j("f2_" + a.replace(" ", "_"), "tests/test_f2.py " + a, "main")
for a in ("main", "power", "rapid", "burst", "quick", "raw", "error", "full", "views"):
    j("f2_camera_" + a, "tests/sim_f2.py " + a, "main" if a in ("main", "quick") else "full")
# ---- change 4: the module.  Whole camera: Live Photo
for a in ("single", "none", "quick", "rapid", "burst", "after", "raw", "flush", "again", "off", "restart", "movie", "lapse", "timer", "review", "full", "pull", "cut"):
    j("live_" + a, "tests/camsim.py %s%s" % (a, " date=1" * (a != "none")), "main" if a in ("single", "quick", "off", "restart") else "full")
for a in ("quick", "rapid", "burst", "again", "restart", "after", "lapse", "timer", "review", "movie", "leave", "guard"):
    j("effects_" + a, "tests/cam_fx.py %s name=fx%s" % (a, a), "main" if a == "quick" else "full")
# whole camera: film roll, 2 in 1, contact sheet
for s, a, g in (("single", "", "main"), ("three", "fx=0x04", "full"), ("end", "taken=35", "main"), ("pulled", "", "full"), ("quick", "", "full"), ("off", "", "full"), ("none", "live=1", "full"),
                ("none1", "code=1 real=1 fx=0x51", "full"), ("up", "up=1 fx=0x7A stamp=1", "main"), ("raw16", "raw=2 asp=2 fx=0x15", "full"), ("sq", "asp=3 fx=0x7A", "full"), ("32", "asp=1 fx=0x7A stamp=1", "full")):
    j("roll_" + s, "tests/cam_roll.py %s name=r%s %s" % (s if s in ("single", "three", "end", "pulled", "quick", "off", "none") else "none" if s == "none1" else "single", s, a), g)
for s, a, g in (("pair", "", "main"), ("pairfx", "fx=0x7A stamp=1", "full"), ("lost", "", "full"), ("large", "late=1", "full"), ("sheet", "n=3 up=1", "main"), ("sheetnow", "n=3 after=1 flush=1", "full"), ("p32", "asp=1", "full"),
                ("p169", "asp=2 right=1", "full"), ("p11", "asp=3 line=2", "full"), ("praw", "raw=2", "full"), ("plive", "live=1", "full"), ("p8", "turn=8", "full"), ("p4", "shots=4 quick=1", "full")):
    j("two_" + s, "tests/cam_two.py %s name=t%s %s" % (s if s in ("pair", "lost", "large") else "sheet" if s.startswith("sheet") else "pair", s, a), g)
# the effects alone: same bytes on the camera's processor as on the PC
j("effects_arm", "tests/fxarm.py w=1920 h=1440 lines=64 grain=1 leak=2 hal=2 vig=2 old=2", "main")
# screens, touches, keys, dial
for l in ("CHS", "ENG", "CHT"):
    for k in range(1, 5):
        j("flow_%s_%d" % (l, k), "tests/flow.py %s %d" % (l, k), "main" if l == "CHS" else "full")
    j("filters_" + l, "tests/fxview.py " + l, "main" if l == "CHS" else "full")
    j("done_" + l, "tests/doneview.py " + l)
    j("hints_" + l, "tests/hints.py " + l)
    j("page_" + l, "tests/t_page.py " + l, "main" if l == "CHS" else "full")
for l in ("CHS", "ENG"):
    j("twoview_" + l, "tests/twoview.py " + l)
    j("pictures_" + l, "tests/pv.py " + l)
    for k, w in enumerate(("raw rawjpg 50M", "hdr burst", "bracket wbbracket", "lapse aspect")):
        j("reasons_%s_%d" % (l, k), "tests/reasons.py %s %s" % (l, w))
for k in range(4):
    j("filtertaps_%d" % k, "tests/fxview.py CHS taps part=%d n=4" % k, "full")
    j("events_%d" % k, "tests/events.py %d 4" % k)
for k in range(7):
    j("rubbish_%d" % k, "tests/rubbish.py %d" % k)
for s in ("lens", "movie", "movie2", "dial", "keys", "start"):
    j("review_" + s, "tests/review1.py " + s)
for s in ("taps", "keys", "refresh"):
    j("taps_" + s, "tests/taps2.py " + s)
for s in ("restart", "dial2", "dial3", "flag", "lvway", "ask"):
    j(s, "tests/%s.py" % s, "main" if s == "restart" else "full")
for l in ("CHS", "ENG"):
    j("swipes_" + l, "tests/swipes.py " + l)
    for k in "345q":
        j("taps3_%s_%s" % (l, k), "tests/taps3.py %s %s" % (l, k))
for k in range(4):
    j("countdown_%d" % k, "tests/countdown.py CHS %d" % k)
j("countdown_ENG", "tests/countdown.py ENG 1"); j("countleft", "tests/countleft.py CHS"); j("finger", "tests/finger.py CHS"); j("effects_small", "tests/small.py")
for s in ("taps", "swipes", "stop"):
    j("touch_" + s, "tests/realtouch.py " + s)
for s in ("reset", "wipe"):
    j("reset_" + s, "tests/reset.py " + s)
for s, a in (("hold", "hold=1 slow=2500"), ("slow", "slow=4500")):
    j("effects_second_" + s, "tests/cam_fx.py second name=fxsec%s %s" % (s, a), "full")
# photos one after the other with slow effects: every Live Photo keeps its pictures and its sound
for s, a in (("5s", "step=5000 slow=2500 n=3"), ("3s", "step=3000 slow=3300 n=3 less=1"), ("hold", "step=5000 slow=2500 hold=1 n=2")):
    j("effects_pace_" + s, "tests/pace.py pace %s name=pace%s" % (a, s), "full")
# the simulator with the window: one walk through all pages
for l in ("CHS", "ENG", "CHT"):
    j("window_" + l, "tests/window_walk.py " + l, "main" if l == "CHS" else "full")
j("window_nomodule", "tests/window_walk.py CHS nomodule")
for k in range(5):
    j("labels_%d" % k, "tests/t_labels.py %d" % k, "main" if k == 0 else "full")
j("refuse", "tests/refuse.py", "main"); j("look_registers", "tests/t_regs.py 0", "main"); j("look_safe", "tests/t_safe.py 0", "main"); j("letters_CHS", "tests/t_letter.py CHS", "main"); j("letters_CHT", "tests/t_letter.py CHT")
j("dump", "tests/test_dump.py", "full")


# results that are not "ok" and are known; every failing line must be one of these, otherwise the test counts as failed
KNOWN = {
    "f2_camera_full": (("the official program writes no photo, nothing to compare",), "卡只剩 5 MB 时官方程序自己也写不出照片，没有东西可以比较"),
    "f2_camera_error": (("all writes fail from no. 4 on: first photo lost, official whole", "card pulled 20 ms later: first photo lost, official whole", "card pulled 60 ms later: first photo lost, official whole"),
                        "3.2-f2 的已知弱点：照片还没有写完，卡就出错或被拔掉时，这一张会丢，官方固件能保住"),
    "f2_camera_raw": (("every photo part is byte-identical to the official file, except for the clock in EXIF and maker note",), "DNG 里还有一个计时数字差 2 到 3 个字节，这个比较没有把它排除"),
}


def judge(name, code, text):
    """-> (good, line for the summary); good is "known" for the results of KNOWN"""
    lines = text.splitlines()
    if name in KNOWN and "Traceback" not in text:
        wrong = [l for l in lines if re.match(r"\s*FAIL\b", l)]
        if wrong and all(any(k in l for k in KNOWN[name][0]) for l in wrong):
            return "known", KNOWN[name][1]
    bad = [l for l in lines if re.search(r"FAIL|Traceback|Error\b|ERROR STOP|NOT OK", l) and not re.search(r"0 FAIL|FAIL 0\b", l)]
    res = [l for l in lines if l.startswith("RESULT")]
    if name == "asm":                                       # words that are data are counted as different, see tests/README.md
        m = re.search(r"different[: ]+(\d+)", text)
        return bool(m) and int(m[1]) == 368, lines[-1] if lines else ""
    for l in lines:
        m = re.search(r"\bwrong (\d+)\b", l)
        if m and int(m[1]):
            bad.append(l)
    return code == 0 and not bad, (bad[0] if bad else res[-1] if res else lines[-1] if lines else "no output")[:150] if code == 0 or bad else "exit code %s: %s" % (code, lines[-1][:120] if lines else "")


def main():
    args = sys.argv[1:]
    opt = dict(a.split("=", 1) for a in args if "=" in a)
    full = "full" in args or "only" in opt
    todo = [x for x in J if (full or x[2] == "main") and re.search(opt.get("only", "."), x[0])]
    if "list" in args:
        for n, c, g in J:
            print("%-5s %-20s python %s" % (g, n, " ".join(c)))
        return 0
    if not todo:
        sys.exit("没有匹配的测试，请检查 only=REGEX")
    if not os.path.exists("build/3_live/firmware.bin") or not os.path.exists("build/4_module/M1PLUS.BIN"):
        sys.exit("先运行 build_all.py")
    n = int(opt.get("jobs", max(1, min(10, (os.cpu_count() or 4) // 2))))
    if n < 1:
        sys.exit("jobs 必须大于 0")
    os.makedirs("work/test/log", exist_ok=True)
    q, lock, t0, bad, known = queue.Queue(), threading.Lock(), time.time(), [], []
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", M1_POOL=os.environ.get("M1_POOL", "2"))
    subprocess.run([sys.executable, "-c", "import sys; sys.path[:0] = ['tools']; import build_module, f2image; build_module.cached(); f2image.segs()"], env=env, check=True)     # once, for all of them
    [q.put(x) for x in todo]
    print("%d 个测试，同时跑 %d 个" % (len(todo), n))
    out = open("work/test/summary.txt", "w", encoding="utf-8")

    def work():
        while True:
            try:
                name, cmd, _ = q.get_nowait()
            except queue.Empty:
                return
            t, log = time.time(), "work/test/log/%s.txt" % name
            with open(log, "wb") as f:
                try:
                    code = subprocess.run([sys.executable, "-u"] + cmd, stdout=f, stderr=subprocess.STDOUT, env=env, timeout=LIMIT).returncode
                except subprocess.TimeoutExpired:
                    code = "时间到了"
            ok, line = judge(name, code, open(log, encoding="utf-8", errors="replace").read())
            with lock:
                s = "%-4s %-18s %4.0f 秒  %s" % ("已知" if ok == "known" else "通过" if ok else "失败", name, time.time() - t, line)
                print(s, flush=True)
                out.write(s + "\n")
                out.flush()
                if not ok:
                    bad.append(name)
                elif ok == "known":
                    known.append(name)

    w = [threading.Thread(target=work) for _ in range(n)]
    [x.start() for x in w]
    [x.join() for x in w]
    s = "共 %d 个，失败 %d 个，已知的问题 %d 个，用时 %.0f 秒%s" % (len(todo), len(bad), len(known), time.time() - t0, "。失败的：" + " ".join(bad) if bad else "")
    print(s)
    out.write(s + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

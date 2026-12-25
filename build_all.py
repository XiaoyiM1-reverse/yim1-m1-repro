#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用你自己下载的官方固件 3.2-cn 生成全部文件。

    python build_all.py 官方固件.bin        也可以直接给官网下载的 3.2-cn.zip；运行过一次以后可以不写文件名
        --quick          跳过比较久的 boot_check（刷机前请再完整运行一次）
        --no-listing     不生成官方程序的反汇编清单
        --make-reference 只给修改这份资料的人用：把这次的结果记成参考值 reference.json

结果：out/ 里是可以放到存储卡上的文件，build/ 里是同样的文件加上清单，img/ 是解开的官方固件，listing/ 是反汇编。
它不联网，不碰相机和存储卡。"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile

START = os.getcwd()
ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
SHA = "92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4"
OFFICIAL = "official/firmware_3.2-cn.bin"
WHERE = "https://www.xiaoyi.com/weidan_download.html"
ZIP = "https://xiaoyi-publicfiles.oss-cn-shanghai.aliyuncs.com/firmware/download/3.2-cn.zip"
FONT = os.environ.get("M1_FONT", "C:/Windows/Fonts/msyhl.ttc")
sha = lambda b: hashlib.sha256(b).hexdigest()


def read(p):
    with open(p, "rb") as f:
        return f.read()


def stop(*text):
    print("\n停下了：" + "\n        ".join(text))
    sys.exit(1)


# ------------------------------------------------------------------ 1 工具齐不齐
def tools():
    if sys.version_info < (3, 12) or sys.maxsize < 1 << 40:
        stop("需要 64 位的 Python 3.12 或更新的版本（作者用的是 3.13），现在是 " + sys.version.split()[0])
    miss = []
    for module, package in (("capstone", "capstone"), ("numpy", "numpy"), ("PIL", "Pillow")):
        try:
            __import__(module)
        except ImportError:
            miss.append(package)
    if miss:
        stop("缺少 Python 组件：" + "、".join(miss), "请先运行：python -m pip install -r requirements.txt")
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import cc
    try:
        z = cc.zig()
    except cc.CcError:
        stop("没有找到 C 编译器 zig", "请先运行：python -m pip install -r requirements.txt")
    v = subprocess.run([z, "version"], capture_output=True, text=True).stdout.strip()
    if v != "0.13.0":
        stop("zig 的版本是 %s，这里需要 0.13.0（别的版本编译出来的程序不一样）" % v)
    if not os.path.exists(FONT):
        stop("找不到字体 " + FONT, "它用来画相机字库里没有的几个汉字。可以用环境变量 M1_FONT 指定另一个中文字体文件")
    import capstone
    import numpy
    import PIL
    print("Python %s，capstone %s，numpy %s，Pillow %s，zig %s" % (sys.version.split()[0], capstone.__version__, numpy.__version__, PIL.__version__, v))


# ------------------------------------------------------------------ 2 官方固件
def official(name):
    """copies the official file to its place, from a .bin or from the .zip of the maker"""
    os.makedirs("official", exist_ok=True)
    if name and not os.path.exists(name):
        stop("没有这个文件：" + name)
    for p in [name] if name else [OFFICIAL] + [os.path.join("official", n) for n in sorted(os.listdir("official"))]:
        if not os.path.isfile(p):
            continue
        for b in [read(p)] if not zipfile.is_zipfile(p) else contents(p):
            if sha(b) == SHA:
                if not os.path.exists(OFFICIAL) or sha(read(OFFICIAL)) != SHA:
                    with open(OFFICIAL, "wb") as f:
                        f.write(b)
                print("官方固件 3.2-cn 核对无误（%d 字节，SHA-256 %s…）" % (len(b), SHA[:16]))
                return
    stop("没有找到官方固件 3.2-cn。" if not name else "这个文件不是官方固件 3.2-cn，或者下载坏了。", "请从小蚁官网下载：" + WHERE, "直接下载地址：" + ZIP,
         "解压后 firmware.bin 应该是 11704832 字节，SHA-256 = " + SHA, "然后运行：python build_all.py 下载的文件")


def contents(p):
    with zipfile.ZipFile(p) as z:
        return [z.read(i) for i in z.infolist() if i.file_size == 11704832]


# ------------------------------------------------------------------ 3 各个步骤，能同时做的同时做
def steps(quick, listing):
    s = {"解开官方固件": ((), "tools/unpack.py", {}),
         "文字测试固件": (("解开官方固件",), "tools/build_text.py", {}),
         "胶片固件 3.2-f1": (("解开官方固件",), "tools/build_film.py", {}),
         "Live 图固件 3.2-f2": (("解开官方固件",), "tools/build_f2.py", {}),
         "3.2-f2 对照用": (("Live 图固件 3.2-f2",), "tools/build_f2.py work/reference/3_live/firmware.bin", {"M1_TEST_PASSWORD": "1"}),
         "滤镜数据": (("Live 图固件 3.2-f2",), "tools/look_data.py data/looks/looks.json", {}),
         "页面上的字": (("Live 图固件 3.2-f2",), "tools/screens_data.py", {}),
         "模块 M1PLUS.BIN": (("滤镜数据", "页面上的字"), "tools/build_module.py", {}),
         "救援通道测试文件": (("解开官方固件",), "tools/build_rescue_test.py", {})}
    if listing:
        s["反汇编清单"] = (("解开官方固件",), "tools/listing.py", {})
        s["启动程序的清单"] = (("解开官方固件",), "tools/ipl_listing.py", {})
    for name, p in (("文字测试固件", "build/1_text_test"), ("胶片固件 3.2-f1", "build/2_film"), ("Live 图固件 3.2-f2", "build/3_live")):
        s["检查 " + name] = ((name,), "tools/verify_fw.py %s/firmware.bin" % p, {})
        if not quick:
            s["模拟刷机和开机 " + name] = ((name,), "tools/boot_check.py %s/firmware.bin" % p, {})
    return s


def run(todo):
    """runs the steps, each as soon as the ones before it are done"""
    os.makedirs("work/log", exist_ok=True)
    n = int(os.environ.get("M1_JOBS", 0)) or max(2, min(8, (os.cpu_count() or 4) // 2))
    state, lock, bad = {}, threading.Condition(), []

    def worker():
        while True:
            with lock:
                while True:
                    ready = [k for k, (need, _, _) in todo.items() if k not in state and all(state.get(x) == "ok" for x in need)]
                    if ready or bad or all(k in state for k in todo) or "running" not in state.values():
                        break
                    lock.wait()
                if bad or not ready:
                    lock.notify_all()
                    return
                k = ready[0]
                state[k] = "running"
            need, cmd, env = todo[k]
            t = time.time()
            log = "work/log/%s.txt" % re.sub(r"[ /]+", "_", k)
            with open(log, "wb") as f:
                r = subprocess.run([sys.executable] + cmd.split(), stdout=f, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", **env)).returncode
            with lock:
                state[k] = "ok" if not r else "bad"
                print("  %-4s %5.0f 秒  %s" % ("好了" if not r else "失败", time.time() - t, k), flush=True)
                if r:
                    bad.append((k, log))
                lock.notify_all()

    w = [threading.Thread(target=worker) for _ in range(n)]
    [x.start() for x in w]
    [x.join() for x in w]
    if bad:
        k, log = bad[0]
        stop("“%s”这一步失败了，完整记录在 %s，最后几行：" % (k, log), *open(log, encoding="utf-8", errors="replace").read().strip().split("\n")[-8:])


# ------------------------------------------------------------------ 4 和参考值比较
FILES = {"文字测试固件": "build/1_text_test/firmware.bin", "胶片固件 3.2-f1": "build/2_film/firmware.bin", "Live 图固件 3.2-f2（固定的测试密码）": "work/reference/3_live/firmware.bin",
         "模块 M1PLUS.BIN": "build/4_module/M1PLUS.BIN"}


def records(b):
    import m1codec
    return {r.rid: sha(bytes(r.body)) for r in m1codec.Firmware(b).records}


def without_letters():
    """the module once more with empty letters: independent of the fonts of this PC"""
    src = "work/reference/module_src"
    shutil.rmtree(src, ignore_errors=True)
    shutil.copytree("src/module", src)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", M1_BLANK_LETTERS="1", M1_MODULE=src + "/", M1_MODULE_OUT="work/reference/4_module/")
    for cmd in (["tools/look_data.py", "data/looks/looks.json", src + "/look_data.h"], ["tools/screens_data.py"], ["tools/build_module.py"]):
        r = subprocess.run([sys.executable] + cmd, capture_output=True, text=True, encoding="utf-8", env=env)
        if r.returncode:
            stop("对照用的模块没有生成：", *r.stderr.strip().split("\n")[-6:])
    return sha(read("work/reference/4_module/M1PLUS.BIN"))


def compare(make):
    now = {}
    for k, p in FILES.items():
        b = read(p)
        now[p] = dict(sha256=sha(b), size=len(b), **({"records": records(b)} if p.endswith("firmware.bin") else {}))
    if make:
        now["build/4_module/M1PLUS.BIN"]["without_letters"] = without_letters()
        json.dump(dict(font=sha(read(FONT)), files=now), open("reference.json", "w", encoding="utf-8", newline="\n"), indent=1)
        print("reference.json 已更新")
    ref = json.load(open("reference.json", encoding="utf-8"))
    font, odd = sha(read(FONT)) == ref["font"], 0
    print("\n和参考值比较（SHA-256 的前 16 位）")
    for k, p in FILES.items():
        a, b = now[p], ref["files"][p]
        if a["sha256"] == b["sha256"]:
            t = "完全相同"
        elif p.endswith("firmware.bin") and all(a["records"][r] == b["records"][r] for r in ("MAIN", "IPL", "PTBL")) and not font:
            t = "程序部分完全相同，只有新画的汉字不同：你的 Windows 字体版本和做参考时不一样，属于正常"
        elif not p.endswith("firmware.bin") and without_letters() == b["without_letters"]:
            t = "除了画出来的字以外完全相同：你的 Windows 字体和做参考时不一样，属于正常"
        else:
            t, odd = "不同！如果你没有改过任何源码，就不要用这个文件", odd + 1
        print("  %-36s %s  %s" % (k, a["sha256"][:16], t))
    return odd


# ------------------------------------------------------------------ 5 放到存储卡上的文件
def output():
    shutil.rmtree("out", ignore_errors=True)
    for a, b in ((OFFICIAL, "3_恢复官方/firmware.bin"), (OFFICIAL, "3_恢复官方/FIRMWARE/FIRMWARE.BIN"), ("build/1_text_test/firmware.bin", "1_文字测试/firmware.bin"),
                 ("build/2_film/firmware.bin", "2_胶片模拟/firmware.bin"), ("build/3_live/firmware.bin", "4_Live图版/firmware.bin"), ("build/4_module/M1PLUS.BIN", "5_新功能文件/M1PLUS.BIN"),
                 ("data/looks/SPEKTRAFILM_LICENSE.txt", "5_新功能文件/SPEKTRAFILM_LICENSE.txt"), ("data/looks/CREDITS.txt", "5_新功能文件/CREDITS.txt"), ("data/looks/CHANGELOG.txt", "5_新功能文件/CHANGELOG.txt")):
        os.makedirs(os.path.dirname("out/" + b), exist_ok=True)
        shutil.copyfile(a, "out/" + b)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = {a for a in sys.argv[1:] if a.startswith("--")}
    if len(args) > 1 or opt - {"--quick", "--no-listing", "--make-reference"}:
        sys.exit(__doc__)
    t = time.time()
    name = os.path.abspath(os.path.join(START, args[0])) if args else None
    tools()
    official(name)
    print("开始生成，每一步的完整记录在 work/log/")
    run(steps("--quick" in opt, "--no-listing" not in opt))
    odd = compare("--make-reference" in opt)
    output()
    print("\n用时 %.0f 秒。放到存储卡上的文件在 out/，相机 Wi-Fi 的名称和密码在 private/wifi.json。" % (time.time() - t))
    if "--quick" in opt:
        print("这次跳过了模拟刷机。刷机之前请不带 --quick 再运行一次。")
    print("生成的东西请不要转发：official/、img/、listing/、build/、out/、work/，还有 src/module/ 里的 look_data.h、pages_data.h、pages_dots.bin。private/ 里有你的 Wi-Fi 密码。")
    print("刷机有风险：主程序启动不了的相机，目前没有已知的办法救回来。请先读 教程/ 里关于刷机和恢复的一章。")
    sys.exit(1 if odd else 0)


if __name__ == "__main__":
    main()

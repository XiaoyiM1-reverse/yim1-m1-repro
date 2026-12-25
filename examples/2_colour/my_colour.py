#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""例子 2：做一款自己的色彩，放进固件 3.2-f1 或 3.2-f2 里“艳丽正片”的位置。

    python examples/2_colour/my_colour.py                    生成 build/my_colour/firmware.bin（以 3.2-f1 为底子），并自动检查
    python examples/2_colour/my_colour.py f2                 以 3.2-f2 为底子，存储卡上的 M1PLUS.BIN 照样能用
    python examples/2_colour/my_colour.py show 照片.jpg       只在电脑上看大概效果，存到 work/my_colour.png（最好用相机“标准”模式拍的照片）

一款色彩 = 色相环上的几个锚点 + 一条明暗曲线，含义见 tools/films.py 开头。
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
START = os.getcwd()
os.chdir(ROOT)
sys.path[:0] = [os.path.join(ROOT, "tools")]
import build_film                                                # noqa: E402
import films                                                     # noqa: E402
import nd1res                                                    # noqa: E402

NAME = {"CHS": "暖阳", "CHT": "暖陽", None: "Warm Sun"}            # 按钮上的名字
films.LOOKS["vivid"].update(
    name="暖阳",
    # (色相角度, 明暗倍数, 鲜艳倍数, 色相转动角度)。红 109，肤色 127，橙 140，黄 171，草木 190，绿 232，青 289，天空 318，蓝 351
    hue=[(20, 1.0, .85, 2), (52, .98, .90, 3), (109, .97, 1.08, 4), (127, 1.0, 1.05, 2), (143, 1.0, 1.10, 2), (171, .99, 1.05, -3),
         (192, .95, .95, 6), (232, .94, .85, 2), (289, .95, .90, 0), (318, .90, 1.10, -4), (351, .92, .90, -2)],
    # (输入亮度, 输出亮度)，都是 0 到 1；第一个点必须是 (0, 0)，最后一个点必须是 (1, 1)
    curve=[(0, 0), (.125, .110), (.25, .238), (.5, .512), (.75, .772), (1, 1)])
OUT = "build/my_colour/firmware.bin"


def main():
    args = sys.argv[1:]
    try:
        films.record("vivid")                                    # 数字不合适时，在这里就停下来
    except ValueError as x:
        sys.exit("色彩的数字不对：%s" % x)
    if args[:1] == ["show"]:
        os.makedirs("work", exist_ok=True)
        return films.preview("work/my_colour.png", [os.path.join(START, a) if a != "chart" else a for a in args[1:]] or ["chart"])
    for code, t in NAME.items():
        build_film.LABELS[code][build_film.VIVID] = t
    base = build_film
    if args[:1] == ["f2"]:
        import build_f2 as base
    sys.argv = [sys.argv[0], OUT]
    if os.path.exists(OUT):                                      # 先删掉上一次的结果，免得中途出错以后误用旧文件
        os.remove(OUT)
    try:
        base.main()
    except nd1res.Nd1Error as x:
        sys.exit("没有生成固件：%s" % x)
    for tool in ("verify_fw.py", "boot_check.py"):
        r = subprocess.run([sys.executable, "tools/" + tool, OUT], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1"))
        print("%-14s %s" % (tool, "通过" if r.returncode == 0 else "没有通过！不要刷这个文件\n" + r.stdout[-1500:] + r.stderr[-1500:]))
        if r.returncode:
            sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""例子 3：给模块加一个自己的功能（取景界面下方显示按了多少次快门）。

    python examples/3_counter/apply.py           把 counter.c 放进 src/module/，并在六个地方各加一行或几个字
    python examples/3_counter/apply.py undo      恢复原样

加好之后：
    python tools/build_module.py                       生成 build/4_module/M1PLUS.BIN
    python examples/3_counter/test_counter.py          在模拟器里看界面，截图在 work/test/counter.png
这个脚本只是把教程里要手工加的几行自动加上，自己写功能时照着这几个位置加就行。
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
os.chdir(ROOT)

# 文件，这一行后面加，加的内容
LINES = [
    ("src/module/xh.h", "u32 div32(u32 a, u32 b);\n", "void counter_shot(void), counter_draw(void), counter_tick(void);        /* counter.c */\n"),
    ("src/module/clip.c", "    u32 k;\n    roll_quiet();\n", "    counter_shot();\n"),                       # 工作任务：每次拍照之前
    ("src/module/label.c", "        chip(PLANE, w >> 8);\n    drawn = w;\n    if (live_on())\n", None),         # 见下面
    ("src/module/label.c", "    pages_tick();\n", "    counter_tick();\n"),                                    # 主任务：取景时大约每 100 毫秒一次
    ("tools/build_module.py", '"roll.c", "pages.c"', ', "counter.c"'),                                         # 编译时带上新文件
    ("tools/build_module.py", 'LOOK = [', '"counter_shot", "counter_draw", '),                                 # 这两个函数保留名字，测试要按名字找到它们
]


def change(undo):
    for path, old, new in LINES:
        if new is None:                                                                                       # 屏幕任务：官方画完上方图标之后
            new = old.replace("    if (live_on())\n", "    counter_draw();\n    if (live_on())\n")
        else:
            new = old + new
        with open(path, encoding="utf-8") as f:
            s = f.read()
        there = s.count(new) == 1
        if there != undo:
            print("已经是这样了  ", path)
            continue
        if not undo and s.count(old) != 1:
            sys.exit("在 %s 里找不到要改的地方，这份源码和例子对不上：%r" % (path, old))
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(s.replace(new, old) if undo else s.replace(old, new))
        print("改好了        ", path)


def main():
    undo = sys.argv[1:] == ["undo"]
    if sys.argv[1:] and not undo:
        sys.exit(__doc__)
    if undo:
        change(True)
        if os.path.exists("src/module/counter.c"):
            os.remove("src/module/counter.c")
    else:
        shutil.copyfile(os.path.join(HERE, "counter.c"), "src/module/counter.c")
        change(False)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""例子 1：改菜单文字。只改字库和文字那一段（ND1），主程序一个字节都不动，所以是风险最小的改动，适合第一次练手。

    python examples/1_text/my_text.py            生成 build/my_text/firmware.bin，并自动检查

要改哪些字：看下面的 TEXTS。每条文字的编号用这个命令查：
    python tools/nd1res.py strings CHS                    全部简体中文文字和编号
    python tools/nd1res.py strings CHS --find 标准          找一条
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
sys.path[:0] = [os.path.join(ROOT, "tools")]
import labels                                                    # noqa: E402
import m1codec as mc                                             # noqa: E402
import nd1res as R                                               # noqa: E402

# 语言代码：{文字编号: 新文字}。3.2-cn 的菜单里只能选到 CHS（简体）和 CHT（繁体）
TEXTS = {
    "CHS": {100: "浓郁", 101: "老黑白"},
    "CHT": {100: "濃郁", 101: "老黑白"},
}
STYLES = [1, 2, 3]            # 按钮和标题用到的字体：1 普通大小，2 大一号（标题、列表），3 灰色（现在不能用的按钮）；相机字库里没有的字会用电脑字体画出来加进去
OUT = "build/my_text/firmware.bin"


def main():
    if os.path.exists(OUT):                                      # 先删掉上一次的结果，免得中途出错以后误用旧文件
        os.remove(OUT)
    with open("official/firmware_3.2-cn.bin", "rb") as f:
        fw = mc.Firmware(f.read())
    body = fw.rec("ND1").body
    record, rest = bytes(body[:R.SIZE]), bytes(body[R.SIZE:])
    try:
        changed = labels.apply(record, TEXTS, STYLES)
    except R.Nd1Error as x:                                      # 字库放不下，或者电脑字体里也没有这个字
        sys.exit("没有生成固件：%s" % x)
    for code, new in TEXTS.items():
        old = R.strings(record, code)
        for i, t in new.items():
            w, lack = R.measure(changed, code, t, 1)[0], R.missing(record, code, t, STYLES)
            lack = "".join(c for c in dict.fromkeys(t) if any(c in v for v in lack.values()))
            print("%s %d: %s -> %s   宽 %d 点%s%s" % (code, i, old[i], t, w, "，新画的字：%s" % lack if lack else "", "   太宽了！按钮里大约只放得下 180 点" if w > 180 else ""))
    body[:] = changed + rest
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "wb") as f:
        f.write(fw.build())
    print(OUT)
    for tool in ("verify_fw.py", "boot_check.py"):               # 文件对不对；在模拟器里刷进去再开机
        r = subprocess.run([sys.executable, "tools/" + tool, OUT], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1"))
        print("%-14s %s" % (tool, "通过" if r.returncode == 0 else "没有通过！不要刷这个文件\n" + r.stdout[-1500:] + r.stderr[-1500:]))
        if r.returncode:
            sys.exit(1)


if __name__ == "__main__":
    main()

# 许可和出处

> 本仓库（[XiaoyiM1-reverse/yim1-m1-repro](https://github.com/XiaoyiM1-reverse/yim1-m1-repro)）采用 **[MIT License](LICENSE)** 开源。以下完整保留原作者 **@李叶（小红书 `@奶狗酸奶`）** 的原始许可说明与第三方组件声明。

## MIT 许可适用范围

本仓库由 XiaoyiM1-reverse / Phiedeir 及贡献者原创、并有权以 MIT 许可发布的新增源码、脚本、测试和文档，适用根目录 `LICENSE` 中的 MIT 许可证。

其中，`src/mta/` 下自主开发的安卓互传联盟协议、密码学、TLS、BLE/Wi-Fi 适配、文件传输及相关状态机实现，以及自主开发的相关构建脚本和测试，明确允许第三方阅读、使用、复制、修改、移植和再分发，包括在其他相机固件项目中使用。再分发时须保留相应版权声明及 MIT 许可证。

本许可不改变原作者李叶尚未明确授权的原始资料、小蚁及供应商的专有固件和提取资源、第三方 LUT、字体及其他第三方组件的既有许可。包含这些内容的混合文件或构建产物，不因本仓库采用 MIT 而自动获得再分发授权。参考第三方协议实现不代表获得其源码的重新授权；实际引用的代码应遵循各自许可证。

## 原始资料与第三方许可

以下保留原作者及第三方组件的许可说明，以区分新增 MIT 源码与原始资料。

| 内容 | 作者和许可 |
|---|---|
| 自己写的程序、工具、模拟器、测试、教程、地址参考和笔记（下面没有单独列出的都算） | **作者还没有选定许可。** 在写明许可之前，默认保留所有权利：可以阅读和自己使用，转发或发布之前，请先在你得到这份资料的地方问作者 |
| `data/looks/portra400.json`、`ultramax400.json`、`gold200.json`，以及用它们生成的 `src/module/look_data.h` 和 `M1PLUS.BIN` 里的对应数据 | 由 Andrea Volpato 的 [spektrafilm](https://github.com/andreavolpato/spektrafilm) 的胶片数据计算并修改而来，许可 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans)。转发时要保留 `data/looks/` 里的 `CREDITS.txt`、`CHANGELOG.txt` 和 `SPEKTRAFILM_LICENSE.txt`，改过的版本也要用同样的许可。`look_data.h` 和 `M1PLUS.BIN` 整个文件请不要转发，因为里面还有从官方固件算出来的表 |
| `src/f2/stilltrak.h` 和 `src/module/stilltrak.h`：572 个字节的固定数据，也编译进了两个 `page/live.wasm` | 来自 sherotree 的 [gif-to-livephoto-py](https://github.com/sherotree/gif-to-livephoto-py)，MIT 许可，全文在这一页的最后 |
| `data/looks/box_*.png` | 自己画的示意图，不是产品图片。上面的短字（P400 等）用 Windows 自带的 Bahnschrift 画成图片 |

## 没有放进来的东西

- **小蚁的官方固件**，以及从里面取出来的程序、图片、字库。版权属于小蚁及其供应商。当前仓库为复现和恢复参考归档了 `official/3.2-cn.zip` 与 `official/小蚁M1_3.2+_安装包.zip`。资料里的官方内容不能据此获得 MIT 授权，`official/`、`img/`、`listing/`、`build/`、`out/`、`work/` 和 `src/module/look_data.h` 里带有官方内容，`private/` 里有你的 Wi-Fi 密码，**都请不要转发**。
- **模块页面上的字**。`build_all.py` 用你自己电脑里的字体画出 `src/module/pages_data.h` 和 `pages_dots.bin`：汉字用 Noto Sans SC（SIL Open Font License 1.1），数字和英文用 Windows 自带的 Bahnschrift。微软的字体许可不让转发字形，所以这两个文件**请不要转发**。
- 任何商业 LUT。`data/looks/my_lut.json` 是空位，内容和相机的“标准”一样。

## 用到的软件（由你自己安装，各有各的许可）

Python、[Capstone](https://www.capstone-engine.org/)（反汇编）、[Zig](https://ziglang.org/)（里面的 clang 用来编译 C）、NumPy、Pillow。

## 社区救砖实测与逆向贡献

- **饿的薛定猫**：[`rescue/小蚁M1 BOOT固件USB救砖通道与MAIN侧逆向成果.md`](rescue/小蚁M1%20BOOT固件USB救砖通道与MAIN侧逆向成果.md)、[`rescue/救砖脚本(先读指南).zip`](rescue/救砖脚本(先读指南).zip)（及解包目录 [`rescue/kit/`](rescue/kit/) 内的跨平台救砖工具、操作指南与 AI 排障提示词）。
- **ر番茄君ر**：[`rescue/YI_M1_救砖完整文档.md`](rescue/YI_M1_救砖完整文档.md)（Windows + Zadig BOOT USB 救砖完整文档与参考脚本）。

## 前人的公开工作

- [protyposis/yi-mirrorless-firmware-tools](https://github.com/protyposis/yi-mirrorless-firmware-tools)：最早公开的 M1 固件拆包工具和讨论
- [zeroa234/XIAOYI_M1](https://github.com/zeroa234/XIAOYI_M1)：其中的[变砖事故报告](https://github.com/zeroa234/XIAOYI_M1/blob/main/reports/firmware-incident-2026-10-29.md)直接影响了这里“不整段重新压缩”的做法
- [bullbin/xiaoyi_m1_re_liveview](https://github.com/bullbin/xiaoyi_m1_re_liveview)：实时取景协议的分析

小蚁、YI、Kodak、Portra、UltraMax、Gold、Ricoh、FUJIFILM 等名称是各自所有者的商标，这里只用来说明型号或色彩参考的对象，与这些公司没有关系。

## gif-to-livephoto-py 的 MIT 许可全文

```text
MIT License

Copyright (c) 2026 sherotree

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

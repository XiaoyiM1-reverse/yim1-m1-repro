# 开源许可与出处声明（MIT License）

> 本仓库（[XiaoyiM1-reverse/yim1-m1-repro](https://github.com/XiaoyiM1-reverse/yim1-m1-repro)）及其 **`3.1base`** 分支中的全部代码、工具脚本、逆向分析产物、函数地址表、构建配置与文档均遵循 **[MIT License](LICENSE)** 开源发布。本文件已做完整 MIT 合规梳理与隐私脱敏（不含任何个人本机路径、账号凭据或 Wi-Fi 密钥）。

## 1. 仓库主体许可（MIT License）

| 范围 | 许可协议 | 说明 |
|---|---|---|
| 本仓库维护与新增的全部源码、C 扩展（`src/`、`research31/*.c`）、构建/重定位/仿真脚本（`tools/`、`research31/*.py`）、逆向分析报告（`research31/reports/`、`notes/`）、地址映射表（`research31/addresses.csv`、`地址参考/`）、测试与文档 | **[MIT License](LICENSE)** | 允许自由使用、复制、修改、合并、发布、分发与二次开发；分发或修改副本时保留原版权声明与 `LICENSE` 即可。软件按“现状（AS IS）”提供，不附带任何明示或暗示担保 |
| `src/f2/stilltrak.h` 与 `src/module/stilltrak.h`（572 字节固定数据及 `page/live.wasm` 相关封装） | **MIT License** | 源自 sherotree 的 [gif-to-livephoto-py](https://github.com/sherotree/gif-to-livephoto-py)（全文见下方第 5 节） |
| 随仓库归档的固件参考包与派生实验成品（`official/3.1-cn.zip`、`official/3.2-cn.zip`、`out/9_3.1-l1/`、`dump/DUMP.zip` 等） | 仅供个人学习、复现与研究参考 | 用于保证离线构建、地址校验、仿真对照与救砖恢复的完整性；原厂商标与原始固件二进制版权归对应权利人所有，相关使用与刷机风险由使用者自行承担 |

## 2. 第三方开源与衍生数据致谢

| 项目 / 文件 | 出处与许可 | 说明 |
|---|---|---|
| `data/looks/portra400.json`、`ultramax400.json`、`gold200.json` | Andrea Volpato · [spektrafilm](https://github.com/andreavolpato/spektrafilm)（[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans)） | 胶片色彩参考数据；分发或修改该目录色彩数据时请保留 `data/looks/` 下的 `CREDITS.txt`、`CHANGELOG.txt` 与 `SPEKTRAFILM_LICENSE.txt` |
| `src/f2/stilltrak.h`、`src/module/stilltrak.h` | sherotree · [gif-to-livephoto-py](https://github.com/sherotree/gif-to-livephoto-py)（MIT License） | Live Photo 静态帧封装常量 |
| 开源工具链依赖（由用户按需本地安装） | 各自开源协议 | Python（PSF）、[Capstone](https://www.capstone-engine.org/)（BSD）、[Unicorn](https://www.unicorn-engine.org/)（GPLv2）、[Zig](https://ziglang.org/)（MIT）、NumPy（BSD）、Pillow（HPND） |

## 3. 原作者与社区贡献致谢

- **原始 `3.2` 固件逆向与教程原作者**：**@李叶（小红书 `@奶狗酸奶`）** — 本仓库在完整复现其 `3.2` 研究基线之上完成 `3.2+ 增强版（ext32plus）`、`3.2-l1` 与 `3.1base`（`3.1-l1`）的独立演进与验证。
- **社区 BOOT USB 救砖实测与逆向贡献**：
  - **饿的薛定猫**：[`rescue/小蚁M1 BOOT固件USB救砖通道与MAIN侧逆向成果.md`](rescue/小蚁M1%20BOOT固件USB救砖通道与MAIN侧逆向成果.md)、[`rescue/救砖脚本(先读指南).zip`](rescue/救砖脚本(先读指南).zip)（及 [`rescue/kit/`](rescue/kit/)）
  - **ر番茄君ر**：[`rescue/YI_M1_救砖完整文档.md`](rescue/YI_M1_救砖完整文档.md)
- **前人公开研究项目**：
  - [protyposis/yi-mirrorless-firmware-tools](https://github.com/protyposis/yi-mirrorless-firmware-tools)（M1 固件解包工具与结构分析）
  - [zeroa234/XIAOYI_M1](https://github.com/zeroa234/XIAOYI_M1)（固件结构与刷机故障复盘）
  - [bullbin/xiaoyi_m1_re_liveview](https://github.com/bullbin/xiaoyi_m1_re_liveview)（实时取景协议分析）

## 4. 商标与免责声明

- 小蚁、YI、Kodak、Portra、UltraMax、Gold、Ricoh、FUJIFILM 等名称均为各自所有者的注册商标，在本仓库中仅用于型号兼容或色彩风格说明，与上述权利人无隶属或背书关系。
- 本仓库所有内容已进行脱敏处理，不含任何私有 Wi-Fi 密码、个人设备密钥或本机绝对路径。

## 5. MIT License 全文

### 5.1 本仓库 MIT License

```text
MIT License

Copyright (c) 2026 XiaoyiM1-reverse / Phiedeir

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

### 5.2 gif-to-livephoto-py MIT License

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

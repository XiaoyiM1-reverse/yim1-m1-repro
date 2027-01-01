# AGENTS.md — 面向 AI Coding Agent 的项目说明

本文件面向所有接手 `XiaoyiM1-reverse/yim1-m1-repro` 的 AI Coding Agent（Antigravity、Claude Code、Codex、Cursor、Gemini CLI 等）。**修改代码、构建固件或执行真机 OTA 之前请先通读本文件。**

当前项目地图、文档来源层级和离线文档校验见 [`docs/current-project-guide.md`](docs/current-project-guide.md)。新增或改动文档后运行 `pwsh tools/task.ps1 verify -Only docs`，不要手工编辑生成的 `docs/TREE.md`。

---

## 1. 仓库定位与归属纪律

- **原作者**：本项目基于的小蚁 M1 固件修改资料（`教程/`、`地址参考/`、`src/f2/`、`src/module/`、`sim/`、`tests/`、`notes/` 下 40 份英文原始笔记，以及 `3.2-f1` / `3.2-f2` / `3.2+ (3.2-f3)` 基础）原作者为 **@李叶（小红书 `@奶狗酸奶`）**。
- **本仓库（[XiaoyiM1-reverse/yim1-m1-repro](https://github.com/XiaoyiM1-reverse/yim1-m1-repro)）**：采用 **MIT License** 开源。全部 commit 均来自仓库维护者的完整复现及后续二次开发，核心主体为 **`3.2+ 增强版（ext32plus）`**。
- **文档红线**：
  - 修改 `README.md`、`LICENSES.md`、`notes/README.md` 时，**严禁删除原作者的原始风险提示、许可声明与说明表述**。
  - 仓库内长期保留 `official/3.2-cn.zip`、`official/小蚁M1_3.2+_安装包.zip`、`dump/DUMP.zip`（含 `dump/PROBE.LOG`、`dump/README.md`），以及 `out/4_Live图版/firmware.bin`（`3.2-f2`）、`out/7_3.2+增强版/firmware.bin`（`3.2-f3`）与 `out/8_3.2-l1/firmware.bin`（`3.2-l1`），**严禁删除或加入 `.gitignore`**。
  - `tools/build_32plus_mta.py` 在 `work/32plus_orig/` 缺失时会自动从 `official/小蚁M1_3.2+_安装包.zip` 按 SHA-256 解压底包。

---

## 2. 快速阅读地图（开工前必读）

| 优先级 | 文件 | 用途 |
|---|---|---|
| 1 | [`notes/ext32plus_mta_uvc.md`](notes/ext32plus_mta_uvc.md) | `3.2+ 增强版` 完整技术说明：内存布局、全部静态/动态/单字补丁表、4 模式 USB/UVC、HTTP/OTA 接口 |
| 2 | [`notes/fw_32f3_vs_32f2.md`](notes/fw_32f3_vs_32f2.md) | `3.2-f3` vs `3.2-f2` 反汇编对比、`3.2-l1` 洁净室源码重编与真机验证 |
| 3 | [`notes/session_log_2026_12.md`](notes/session_log_2026_12.md) | 2026-12 全过程逆向踩坑、根因分析与真机验证记录 |
| 4 | [`src/mta/ext32plus.c`](src/mta/ext32plus.c) | `3.2+ 增强版` 核心链式扩展源码（USB/UVC/OTA/常驻 Wi-Fi/UI Hook） |
| 5 | [`tools/build_32plus_mta.py`](tools/build_32plus_mta.py) | 构建 `out/7_3.2+增强版/M1PLUS.BIN` 并自动校验 `ADRP`、`magic` 与 RAM 边界 |
| 6 | [`tools/build_l1.py`](tools/build_l1.py) | 从 `official/3.2-cn.zip` + `src/l1/loader.c` 重编 `out/8_3.2-l1/firmware.bin` |
| 7 | [`tools/m1_wifi_dbg.py`](tools/m1_wifi_dbg.py) | 相机热点无线调试与安全分片 OTA 推送工具 |
| 8 | [`地址参考/说明.md`](地址参考/说明.md) | 函数地址表（`函数地址.csv`）、内存和硬件、设置编号、界面和事件速查 |
| 9 | [`WORKFLOW.md`](WORKFLOW.md) | 协作分工、构建验证、OTA 与 GitHub 同步规范 |
| 10 | [`rescue/README.md`](rescue/README.md) | 社区实测 BOOT USB（`296b:0001`）救砖工具、事件 `0x12` 协议与安全红线 |

---

## 3. 防变砖与内存边界铁律

1. **优先改 SD 卡模块，不盲动主固件**：日常功能开发与真机调试均在 `M1PLUS.BIN` 中完成，通过 Wi-Fi OTA 迭代；**不要随意修改 `firmware.bin` 或引导区（`IPL`/`BOOT`）**。
2. **`M1PLUS.BIN` 布局硬边界（`PLUSMAX = 0xFD000`）**：
   - `0x015DA000..0x016325FF`：原作者 3.2+ 主模块（`orig_main`，勿随意破坏）。
   - `0x01632600..0x0164FEFF`：`ext32plus` 链式扩展区（`EXT_MAX = 0x1D900 = 121,088 B`，当前剩 **`5,972 B`**；入口 `0xC1632604`，入口前 4 字节 magic 必须为 `"3-f3"`）。
   - `0x0164FF00..0x016A58E3`：原版 `ADRP` 覆盖层（`ADRP_OFF = 0x75F00`，`hdr[7]` 必须与偏移一致，32-bit 校验和必须 `sum == 0`）。
   - `0x416A5900..0x416AFFFF`：扩展 `.bss`（已用 `7,744 B / 7,936 B`）+ `MTA_RAM`，**严格不得越过 `0x416B0000`**（原作者高位副本区，越界即崩溃）。
3. **Live Photo 音频环形缓冲重定位红线**：原作者原版将 PCM DMA（`0x01612200`）与 MONO 环（`0x01641200..0x016AFE00`）放在扩展/ADRP/RAM 区域内。现已通过 [`tools/build_32plus_mta.py`](tools/build_32plus_mta.py) 的 14 处构建期重定位与 [`ext_snd_pcm_buf`](src/mta/ext32plus.c) 整体迁至 `RING` 顶部 640 KB（`RINGSZ=0x2A8000` 止于 `0x1D4ABC00`，`DMA=0x1D4B0000`，`MONO=0x1D4DF000..0x1D54DC00`，含 `snd_step` 补码常量 `0x015E00C8`/`0x015E00D0`），真机录音正常；**严禁改回 `0x01612200`，也严禁遗漏补码常量（否则 `snd_step` 首周期即置 `state=9` 永久静音）**。
4. **变砖救援兜底（BOOT 完好时）**：若主固件损坏但仍能进入 `296b:0001 XACTI DSC (for BOOT)`，可使用 [`rescue/kit/救砖工具.py`](rescue/kit/救砖工具.py) 按 `doctor` → `probe` → `rehearse` → `flash --confirm-write` 刷回官方 `3.2-cn` `firmware.bin`（详见 [`rescue/README.md`](rescue/README.md)）。**严禁发送 cmd `0x66`（写 BOOT）或 cmd `0x64`（写 IPL）。**

---

## 4. 已验证的硬件约束与高危避坑清单

- **相机热点固定 IP**：**`http://192.168.0.10`**（不是 `192.168.42.1`）。
- **USB 开关必须串行化**：严禁在 HTTP 回调或中断/插拔钩子中直接同步调用 `FW_USB_OPEN` / `FW_USB_STOP`；必须写入 `g_uvc_want = 1/2/3` 交给 `dev_diag_tick()` 串行执行，且 `FW_USB_STOP(8)` 前必须 `dly_tsk(50)`。
- **OTA 与 MSC（U盘）冲突**：推送 OTA 前若相机插着 USB 且处于 MSC 模式（`usb_cur == 4`），**必须先调用 `http://192.168.0.10/usb?mode=1&open=1` 卸载 Windows 盘符**，再执行 `m1_wifi_dbg.py push`。
- **UVC 分辨率硬上限**：原厂 MJPEG 编码器宽度选择器（`0x000EEFF8..0x000EF040`）只硬编码了 `160 / 320 / 640 / 1280` 四个分支，**`1280×720 @ 30fps` 已是 MJPEG UVC 管线硬上限**，不要再反复尝试强开 1080p UVC。
- **严禁回退以下真机关键补丁**：
  - **4 条拔线防重启链路**：`0x0B1CC8`（`usb_unplug_v`）、`0x02AD98`（VBUS 断开重启）、`0x0B4C00`（USB 监控任务重启 + 5 个 watchdog timer）、`0x025C40` / `0x025C44`（拔线回调硬重启链）。
  - **触摸与 3.2+ 新界面取景防锁死**：`0x0267B0` / `0x0267DC`（解除 `0xC14C76D7` 屏蔽）、`0x150988 -> bx lr`（禁画「USB数据通讯中」）、`0x12A3F8` / `0x12AAC8`（保持正常 Live View/OSD）、`0x14E198 -> b #0x14e3b4`（跳过导致 `0xC1514787=1` 和 `tmask=0xFFFFFFFF` 的锁死分支）。
- **Wi-Fi 与 MTA / AirDrop 防撞车**：常驻 Wi-Fi 依赖 `0x1639EC` 与 `0x185F00`；打开安卓互传（MTA）或隔空投送（AirDrop）前**必须调用 `dev_wifi_force_stop()`** 关闭旧 SoftAP。
- **隔空投送（AirDrop）状态**：当前按约定暂缓修复，仅保留原版 `ADRP` 覆盖层与 `0x4004` 跳转入口，勿擅自改动。
- **工具链版本要求**：**Windows + Python 3.12+/3.13 + Zig 0.13.0**（Zig 版本不一致会导致编译产物与基线不符）。

---

## 5. 标准构建、验证、OTA 与 Git 规范

```powershell
# 1. 基线全量复现（自动识别仓库内置 official/3.2-cn.zip）
python build_all.py --quick

# 2. 构建 3.2+ 增强版 M1PLUS.BIN（自动校验 ADRP / magic / RAM 边界）
python tools/build_32plus_mta.py
# 2b. 构建 3.2-l1 洁净室源码重编底座
python tools/build_l1.py

# 3. 模拟与单元测试
python tools/emu_32plus.py
python tests/test_mta_proto.py

# 4. Wi-Fi 无线状态查看与安全 OTA（连上相机热点 http://192.168.0.10 后）
python tools/m1_wifi_dbg.py status
python tools/m1_wifi_dbg.py push out/7_3.2+增强版/M1PLUS.BIN
```

- **Git 提交检查**：执行 `git status` 确认未混入 `work/`、`build/`、`official/firmware_3.2-cn.bin`、`private/`、`out/**/firmware.bin`、`.venv/`、`*.LOG` 等中间产物。
- **分支保护**：`main` 分支已启用 Ruleset `30562694`，仅组织 Owner 可直接推送；其他协作者请走分支 + PR。

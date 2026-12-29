# 小蚁 YI M1 · `3.1base`（3.1-cn 纯 3.1 移植基线）

> [!CAUTION]
> **高危风险与地址码 Bug 重要警示（刷机与使用前必读）**
>
> 1. **本分支（`3.1base`）仍处于实验性基线阶段，可能仍存在较多未知 Bug，核心风险集中在 `3.2-cn → 3.1-cn` 地址码重定位问题！**
> 2. 作者原版 `3.2+` `M1PLUS.BIN` 主模块源自 `3.2-cn` 二进制产物，本分支通过静态控制流分析（CFG）+ 人工反汇编审计将其迁至 `3.1-cn`（目前已累计修复 **70 处** 静态重定位遗漏并核验 212 条 Hook 表与 `ADRP` 覆盖层），但由于闭源二进制中广泛存在 **间接函数指针、ARM `MOV+ORR`/`SUB`/`CMP` 立即数拼装地址、非缓存镜像地址（`0x40xxxxxx`）、`.rodata`（`>= 0x00619CE4` 整体 `+4` 偏移）以及 `.bss`/RAM（`0xC14E10C4..0xC15747C4` `-12` 偏移与局部结构体漂移）**，**极可能仍有未触发或未发现的 3.2-cn 残留地址码**。
> 3. **已知高发/易受地址码影响的功能区域**：各项 **OSD 叠层与快捷开关**、**Live 图（`LIVE`）**、**日期水印（`DATE`）**、**胶片色彩/LUT**、**固件信息页与新旧 UI 切换**、**回放上滑（AirDrop / 安卓互传）**、**机内格式化 SD 卡保活** 及各类冷门菜单组合，均可能出现显示错乱、按钮缺失、功能失效、界面卡死或相机异常重启。
> 4. **请勿用于主力拍摄设备！** 刷机风险完全由使用者自行承担。测试前强烈建议先阅读 [`rescue/`](rescue/README.md) 确认具备 **BOOT USB（`296b:0001`）救砖环境**，并提前做好全盘 NAND 备份。

> [!IMPORTANT]
> **开源协议合规声明（全量符合 MIT License）**
>
> - 本仓库（[XiaoyiM1-reverse/yim1-m1-repro](https://github.com/XiaoyiM1-reverse/yim1-m1-repro)）及本分支 **`3.1base`** 中的 **全部源码、C 语言扩展（`research31/dump31.c` 等）、Python 逆向/重定位/构建/仿真验证脚本（`research31/`）、170 份完整逆向分析报告（`research31/reports/`）、函数地址映射表（`research31/addresses.csv`）与文档说明，均严格遵循并符合 [MIT License](LICENSE)**，完整许可与第三方致谢见 [LICENSES.md](LICENSES.md)。
> - 为保证开箱复现、地址校验与对比分析的完整性，本分支 **`3.1base`** 随仓库一并分发 **原厂 `3.1-cn` 固件压缩包（[`official/3.1-cn.zip`](official/3.1-cn.zip)）**、**派生 `3.1-l1` 固件与模块两件套（[`out/9_3.1-l1/`](out/9_3.1-l1/)）** 及 **全部原始逆向分析文件（[`research31/reports/`](research31/reports/)）**。
> - 本项目基于原作者 **@李叶（小红书 `@奶狗酸奶`）** 的 `3.2` 公开研究资料复现与二次开发，原 `3.2` 说明完整保留在 [README-3.2.md](README-3.2.md)。

[3.1 函数地址表](research31/addresses.csv) · [逆向产出目录](research31/reports/) · [MIT 开源协议](LICENSE) · [许可与出处](LICENSES.md) · [3.2 主线说明](README-3.2.md) · [救砖指南](rescue/README.md) · [AI Agent 约束](AGENTS.md)

---

## 1. 本分支随附核心固件、派生二进制与逆向产出

| 路径 | 大小 | SHA-256 | 说明 |
|---|---:|---|---|
| [`official/3.1-cn.zip`](official/3.1-cn.zip) | `10,159,840 B` | `9ad49ba806894a41e94990812e1d17ed57b8355eb9d7d94801443c8bad5ef9c2` | 原厂 `3.1-cn` 固件压缩包（内置 `firmware.bin` SHA-256 `97dfa394efc91f8643c3b1a0673be2dd96590754b29080ce60d3498ebe3d15be`） |
| [`out/9_3.1-l1/firmware.bin`](out/9_3.1-l1/firmware.bin) | `11,704,832 B` | `d975ad96468bcd7e080729607ebb1d5c792a6621cef6233853f4bbce6d1146a7` | 派生 `3.1-l1` 洁净室有限重试加载器底座（【真机已启动】） |
| [`out/9_3.1-l1/M1PLUS.BIN`](out/9_3.1-l1/M1PLUS.BIN) | `833,764 B` | `5a4a153eb57935c33894c85f1df9096d487f0d3351bc31369227f44bc81cdaab` | 派生纯 `3.1-l1` 统一模块（含 70+ 处 3.1 地址修复、恢复 `0x01610B8C` 全部 11 条 `f=1` 运行时补丁、只读 `/peek` 内存直读、纯 3.1 `ADRP` 覆盖层、`dump31` 16 分区备份、追加写 `\EXTBOOT.LOG`；`sum_all == 0`、`sum_adrp == 0`） |
| [`research31/reports/`](research31/reports/) | `170` 文件（约 `3.5 MB`） | — | 全量原始逆向分析产出：含 `ram-deltas31.csv`、`map.csv`、`relocation-plan.csv`、`stock.pseudo.c`、`trial.pseudo.c`、`retry-lab/`、`unified31/` 等 |
| [`official/3.2-cn.zip`](official/3.2-cn.zip) / `out/4..8_*` | — | — | 继承自 `main` 的 3.2 对照原包与成品（**切勿与 3.1 混刷**） |

---

## 2. 当前实机与离线验证进展

| 模块 / 功能 | 当前状态 | 实测 / 验证说明与已知局限 |
|---|---|---|
| `3.1-l1` 洁净室加载器底座（`out/9_3.1-l1/firmware.bin`） | 【真机已启动】 | 有限重试加载器在 3.1-cn 真机成功引导，已完成 41 项双目录重建与任务抢占离线仿真 |
| 追加式启动诊断日志（`\EXTBOOT.LOG` + `/bootlog`） | 【真机已验证】 | 每次开机以追加模式写入 `\EXTBOOT.LOG`（不覆盖历史记录），记录 `[0A]..[0J]` 阶段状态，支持 Wi-Fi `/bootlog` 读取 |
| 16 分区只读 NAND Flash 备份（`research31/dump31.c`） | 【真机已验证】 | 支持 Wi-Fi `/dump` 与机内 `设置 → 扩展功能` 第 2 行「存储 DUMP」一键触发及实时进度；真机实测 **16/16 分区（210,696 扇区 ≈ 102.9 MB）24.6 秒完成，SD 零写错** |
| Wi-Fi 无线调试 / HTTP 状态 / 安全 OTA | 【真机已验证】 | 可通过 `http://192.168.0.10` 访问 `/status`、`/bootlog`、`/dump` 及无线 OTA 推送 `M1PLUS.BIN` |
| 非阻塞 USB（UVC / 触摸 / 拔线不重启） | 【真机初测通过】 | 3.1-cn 真机实测 UVC 切换、插线屏幕触摸及拔线均正常，仍需长时压力验证 |
| 212 条作者 Hook 表 + `ADRP` 纯 3.1 覆盖层 | 【离线全检 0 错】 | 全部 212 条 Hook 校验表与 3.1-cn `.text`/`.rodata`/`.data` 逐项匹配；`ADRP` 28 处跳板与 5 组算术基址已迁至 3.1-cn（校验和 `sum == 0`） |
| 固件信息页「切换新 UI」/ OSD / Live 图 / 格式化保活（最新 31 处地址码修复） | 【代码已编入 / 待真机回归】 | 已编入 [`out/9_3.1-l1/M1PLUS.BIN`](out/9_3.1-l1/M1PLUS.BIN)：修复 `0x00178E20 → 0x00178DE8`（固件信息页绘制）、`0x015E9244` 6 处 OSD 页面分发地址、`0x4008F9BC → 0x4008F96C` ×4（Live 图）、`"3.2-" → "3.1-"`、`0x015DC9EC`、跳板与格式化保活 7 处文件 I/O，**尚未完成全功能真机复测** |
| `DATE` 日期水印 / 滤镜 / 回放上滑 / 安卓互传 / 隔空投送 | 【存在风险 / 待验证】 | 均依赖作者主模块及跨任务状态机，**可能仍受未暴露的 3.1 地址码或数据结构差异影响** |

---

## 3. 详细已知局限与潜在地址码 Bug 清单

由于 `3.1-cn` 与 `3.2-cn` 在 `.text`（函数整体漂移约 `-8` 至 `-104` 字节不等）、`.rodata`（`0x00619CE4` 之后整体 `+4` 字节偏移）以及 `.bss`/RAM（`0xC14E10C4..0xC15747C4` 区间整体 `-12` 字节偏移，局部存在额外漂移）均存在差异，当前 `3.1base` 基线明确存在以下已知约束与潜在 Bug 风险：

1. **残留 3.2-cn 地址码风险（最主要 Bug 来源）**
   - 早期静态控制流重定位（`flow31.py` / `reloc31.py`）仅覆盖可达代码路径，对于间接调用、回调表、未直接引用字面量池、ARM `MOV+ORR`/`SUB`/`CMP` 立即数构造地址、非缓存地址 `0x40xxxxxx` 以及特殊数据表中的函数指针可能遗漏。
   - 虽然已在 [`research31/unified31.py`](research31/unified31.py) 中手工补入 **70 处** 3.1-cn 修正，但 **仍不能保证 100% 覆盖作者主模块全部运行路径与边界分支**。
2. **明确禁用或绕过的子系统**
   - **音频缓冲 Hook 保持禁用**：`0x015DFA84` 与 `0x015E053C` 固定打桩为 `bx lr`（`0xE12FFF1E`），尚未做 3.1 音频通路适配。
   - **看门狗 / RTC 初始化 `0x0160B059` 当前在 `ext_pre_author` 中绕过**：此前在地址码未修全时触发过开机花屏/卡死，目前 `ext_pre_author` 仅执行 `[0A]..[0J]` 主流程，尚未恢复调用 `0x0160B059`。
   - **扩展区代码空间已接近上限**：加入 `dump31.c` 与追加诊断日志后，`0x01632600..0x0164FEFF` 扩展区剩余空间仅约 **8 字节**，继续新增 C 功能前需先清理临时诊断或裁剪体积。
   - **隔空投送（AirDrop）暂未实机打通**：仅完成 `ADRP` 覆盖层纯 3.1 重定位与离线初始化仿真，未做真机传输回归。
3. **跨版本语义与时序风险**
   - 即使函数地址匹配，也不能绝对排除 `3.1-cn` 与 `3.2-cn` 在局部结构体字段偏移、DMA 缓存刷新时序、CPU2 协同或中断优先级上的细微差异。
   - 离线 Unicorn 仿真中的文件系统、SD 卡、任务调度与外设寄存器均由桩函数模拟，仿真通过 **不代表** 真机所有场景无故障。

---

## 4. 核心目录与代码入口

| 目的 | 入口文件 |
|---|---|
| 原厂 3.1-cn 固件与 3.1-l1 派生二进制 | [`official/3.1-cn.zip`](official/3.1-cn.zip)、[`out/9_3.1-l1/firmware.bin`](out/9_3.1-l1/firmware.bin)、[`out/9_3.1-l1/M1PLUS.BIN`](out/9_3.1-l1/M1PLUS.BIN) |
| 核对 3.1 / 3.2 原厂镜像与函数地址 | [`research31/compare.py`](research31/compare.py)、[`research31/map31.py`](research31/map31.py)、[`research31/addresses.csv`](research31/addresses.csv) |
| 完整逆向分析产出（伪代码 / 地址偏移 / 重定位计划 / 回归报告） | [`research31/reports/`](research31/reports/)（含 `ram-deltas31.csv`、`relocation-plan.csv`、`stock.pseudo.c`、`trial.pseudo.c`、`retry-lab/`、`unified31/`） |
| 3.1 加载器重建、审计与反编译对照 | [`research31/build31.py`](research31/build31.py)、[`research31/audit31.py`](research31/audit31.py)、[`research31/retry_tick31.inc`](research31/retry_tick31.inc)、[`research31/decomp_check31.py`](research31/decomp_check31.py) |
| 扩展模块源码暂存、链接与 NAND 备份 | [`research31/stage31.py`](research31/stage31.py)、[`research31/link31.py`](research31/link31.py)、[`research31/dump31.c`](research31/dump31.c) |
| 纯 3.1 `M1PLUS` 统一构建与 70 处地址修复 | [`research31/unified31.py`](research31/unified31.py)、[`research31/unified_extra31.py`](research31/unified_extra31.py)、[`research31/unified_rebuild31.py`](research31/unified_rebuild31.py) |
| `ADRP` 纯 3.1 覆盖层模型与初始化仿真 | [`research31/overlay_model31.py`](research31/overlay_model31.py)、[`research31/overlay_cache31.py`](research31/overlay_cache31.py)、[`research31/post_clock31.py`](research31/post_clock31.py) |
| 全量离线重建驱动 | [`research31/rebuild31.py`](research31/rebuild31.py) |

---

## 5. 本地离线复现与构建步骤

在 Windows PowerShell 中进入仓库根目录。推荐环境：**Python 3.13、NumPy、Capstone 5.0.7、Unicorn 2.1.4、Zig 0.13.0**（仓库已内置 [`official/3.1-cn.zip`](official/3.1-cn.zip) 与 [`official/3.2-cn.zip`](official/3.2-cn.zip)，克隆后可直接离线运行，请勿启用 `python -O`，并串行执行）：

```powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install numpy capstone==5.0.7 unicorn==2.1.4 ziglang==0.13.0

# 1. 镜像对比与函数地址匹配（默认自动读取 official/3.1-cn.zip）
& $py -B -X utf8 research31/compare.py official/3.1-cn.zip
if ($LASTEXITCODE) { throw '原厂输入校验失败' }
& $py -B -X utf8 research31/map31.py

# 2. 离线重建基线与实验环境
& $py -B -X utf8 research31/rebuild31.py official/3.1-cn.zip --model --retry-lab
```

---

## 6. 许可协议（MIT）与归属声明

本仓库（[XiaoyiM1-reverse/yim1-m1-repro](https://github.com/XiaoyiM1-reverse/yim1-m1-repro)）全部自研源码、逆向脚本、地址表与文档均按 **[MIT License](LICENSE)** 开源发布，详见 **[LICENSES.md](LICENSES.md)**：

- 允许自由使用、复制、修改、合并、发布、分发与二次开发，保留版权与 [LICENSE](LICENSE) 声明即可；
- 软件按 **“现状（AS IS）”** 提供，不附带任何明示或暗示担保（硬件刷机、地址码兼容与数据安全风险由使用者自行承担）；
- 原作者 **@李叶（小红书 `@奶狗酸奶`）** 的 `3.2` 资料说明保留于 [README-3.2.md](README-3.2.md)，社区救砖工具与第三方开源致谢详见 [LICENSES.md](LICENSES.md)。

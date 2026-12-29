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
> - 本仓库（[XiaoyiM1-reverse/yim1-m1-repro](https://github.com/XiaoyiM1-reverse/yim1-m1-repro)）及本分支 **`3.1base`** 中新增与维护的 **全部原创代码、C 语言扩展（如 `research31/dump31.c` 等）、Python 逆向/重定位/构建/仿真验证脚本（`research31/`）、函数地址映射表（`research31/addresses.csv`）及文档说明，均严格遵循并符合 [MIT License](LICENSE) 开源协议**。
> - 本分支 **`3.1base`** 新增提交 **不包含** 任何小蚁原厂 `3.1-cn` 专有固件压缩包或派生的 `3.1-l1` 固件/模块二进制成品；用户需自行准备合法获取的原厂 `3.1-cn` 固件在本地按步骤复现构建。
> - 本项目在 `3.2` 主线复现基础上演进而来：原作者 **@李叶（小红书 `@奶狗酸奶`）** 的原始资料归属声明与第三方开源组件（如 `gif-to-livephoto-py` MIT、`spektrafilm` CC BY-SA 4.0、社区救砖文档等）完整保留在 [LICENSE](LICENSE)、[LICENSES.md](LICENSES.md) 与 [README-3.2.md](README-3.2.md) 中，转发或二次开发时请一并遵守并保留对应版权与许可声明。

[3.1 函数地址表](research31/addresses.csv) · [MIT 开源协议](LICENSE) · [第三方许可清单](LICENSES.md) · [3.2 主线完整说明](README-3.2.md) · [救砖指南](rescue/README.md) · [项目协作规范](WORKFLOW.md) · [AI Agent 约束](AGENTS.md)

---

## 1. 分支定位与当前实机/离线进展

`3.1base` 以小蚁 M1（型号代码 `C59Y1`）原厂 **3.1-cn** 为底座，目标是将 `3.2-l1` 洁净室加载器与 `3.2+ 增强版（ext32plus）` 完整迁移至纯 `3.1-cn` 环境，核心源码与验证体系位于 [`research31/`](research31/)。

| 模块 / 功能 | 当前状态 | 实测 / 验证说明与已知局限 |
|---|---|---|
| `3.1-l1` 洁净室加载器底座（`firmware.bin`） | 【真机已启动】 | 有限重试加载器在 3.1-cn 真机成功引导（`d975ad96...`），已完成 41 项双目录重建与任务抢占离线仿真 |
| 追加式启动诊断日志（`\EXTBOOT.LOG` + `/bootlog`） | 【真机已验证】 | 每次开机以追加模式写入 `\EXTBOOT.LOG`（不覆盖历史记录），记录 `[0A]..[0J]` 阶段状态，支持 Wi-Fi `/bootlog` 读取 |
| 16 分区只读 NAND Flash 备份（`dump31.c`） | 【真机已验证】 | 支持 Wi-Fi `/dump` 与机内 `设置 → 扩展功能` 第 2 行「存储 DUMP」一键触发及实时进度；真机实测 **16/16 分区（210,696 扇区 ≈ 102.9 MB）24.6 秒完成，SD 零写错** |
| Wi-Fi 无线调试 / HTTP 状态 / 安全 OTA | 【真机已验证】 | 可通过 `http://192.168.0.10` 访问 `/status`、`/bootlog`、`/dump` 及无线 OTA 推送 `M1PLUS.BIN` |
| 非阻塞 USB（UVC / 触摸 / 拔线不重启） | 【真机初测通过】 | 3.1-cn 真机实测 UVC 切换、插线屏幕触摸及拔线均正常，仍需长时压力验证 |
| 212 条作者 Hook 表 + `ADRP` 纯 3.1 覆盖层 | 【离线全检 0 错】 | 全部 212 条 Hook 校验表与 3.1-cn `.text`/`.rodata`/`.data` 逐项匹配；`ADRP` 28 处跳板与 5 组算术基址已迁至 3.1-cn（校验和 `sum == 0`） |
| 固件信息页「切换新 UI」/ OSD / Live 图 / 格式化保活（最新 31 处地址码修复） | 【代码已修 / 待真机回归】 | 已修复 `0x00178E20 → 0x00178DE8`（固件信息页绘制）、`0x015E9244` 6 处 OSD 页面分发地址、`0x4008F9BC → 0x4008F96C` ×4（Live 图）、`"3.2-" → "3.1-"`、`0x015DC9EC`、跳板与格式化保活 7 处文件 I/O，**尚未完成全功能真机复测** |
| `DATE` 日期水印 / 滤镜 / 回放上滑 / 安卓互传 / 隔空投送 | 【存在风险 / 待验证】 | 均依赖作者主模块及跨任务状态机，**可能仍受未暴露的 3.1 地址码或数据结构差异影响** |

> `out/`、`official/` 以及旧教程中的预编译产物来自 **3.2 主线**，并非 `3.1base` 的 3.1 成品，切勿混刷。

---

## 2. 详细已知局限与潜在地址码 Bug 清单

由于 `3.1-cn` 与 `3.2-cn` 在 `.text`（函数整体漂移约 `-8` 至 `-104` 字节不等）、`.rodata`（`0x00619CE4` 之后整体 `+4` 字节偏移）以及 `.bss`/RAM（`0xC14E10C4..0xC15747C4` 区间整体 `-12` 字节偏移，局部存在额外漂移）均存在差异，当前 `3.1base` 基线明确存在以下已知约束与潜在 Bug 风险：

1. **残留 3.2-cn 地址码风险（最主要 Bug 来源）**
   - 早期静态控制流重定位（`flow31.py` / `reloc31.py`）仅覆盖可达代码路径，对于间接调用、回调表、未直接引用字面量池、ARM `MOV+ORR`/`SUB`/`CMP` 立即数构造地址、非缓存地址 `0x40xxxxxx` 以及特殊数据表中的函数指针可能遗漏。
   - 虽然已在 [`research31/unified31.py`](research31/unified31.py) 中手工补入 **70 处** 3.1-cn 修正（含 `.rodata +4`、非缓存 `.text`、Patch Table 期望值、OSD 页面比对、固件信息页立即数指令重构、Live 图显存基址与文件 I/O `BL`），但 **仍不能保证 100% 覆盖作者主模块全部运行路径与边界分支**。
2. **明确禁用或绕过的子系统**
   - **音频缓冲 Hook 保持禁用**：`0x015DFA84` 与 `0x015E053C` 固定打桩为 `bx lr`（`0xE12FFF1E`），尚未做 3.1 音频通路适配。
   - **看门狗 / RTC 初始化 `0x0160B059` 当前在 `ext_pre_author` 中绕过**：此前在地址码未修全时触发过开机花屏/卡死，目前 `ext_pre_author` 仅执行 `[0A]..[0J]` 主流程，尚未恢复调用 `0x0160B059`。
   - **扩展区代码空间已接近上限**：加入 `dump31.c` 与追加诊断日志后，`0x01632600..0x0164FEFF` 扩展区剩余空间仅约 **8 字节**，继续新增 C 功能前需先清理临时诊断或裁剪体积。
   - **隔空投送（AirDrop）暂未实机打通**：仅完成 `ADRP` 覆盖层纯 3.1 重定位与离线初始化仿真，未做真机传输回归。
3. **跨版本语义与时序风险**
   - 即使函数地址匹配，也不能绝对排除 `3.1-cn` 与 `3.2-cn` 在局部结构体字段偏移、DMA 缓存刷新时序、CPU2 协同或中断优先级上的细微差异。
   - 离线 Unicorn 仿真中的文件系统、SD 卡、任务调度与外设寄存器均由桩函数模拟，仿真通过 **不代表** 真机所有场景无故障。

---

## 3. 核心目录与代码入口

| 目的 | 入口文件 |
|---|---|
| 核对 3.1 / 3.2 原厂镜像与函数地址 | [`research31/compare.py`](research31/compare.py)、[`research31/map31.py`](research31/map31.py)、[`research31/addresses.csv`](research31/addresses.csv) |
| 3.1 加载器重建、审计与反编译对照 | [`research31/build31.py`](research31/build31.py)、[`research31/audit31.py`](research31/audit31.py)、[`research31/retry_tick31.inc`](research31/retry_tick31.inc)、[`research31/decomp_check31.py`](research31/decomp_check31.py) |
| 扩展模块源码暂存、链接与 NAND 备份 | [`research31/stage31.py`](research31/stage31.py)、[`research31/link31.py`](research31/link31.py)、[`research31/dump31.c`](research31/dump31.c) |
| 纯 3.1 `M1PLUS` 统一构建与 70 处地址修复 | [`research31/unified31.py`](research31/unified31.py)、[`research31/unified_extra31.py`](research31/unified_extra31.py)、[`research31/unified_rebuild31.py`](research31/unified_rebuild31.py) |
| `ADRP` 纯 3.1 覆盖层模型与初始化仿真 | [`research31/overlay_model31.py`](research31/overlay_model31.py)、[`research31/overlay_cache31.py`](research31/overlay_cache31.py)、[`research31/post_clock31.py`](research31/post_clock31.py) |
| USB / Wi-Fi / 页面生命周期回归 | [`research31/usb_retry31.py`](research31/usb_retry31.py)、[`research31/wifi_guard31.py`](research31/wifi_guard31.py)、[`research31/epoch_boot31.py`](research31/epoch_boot31.py) |
| 全量离线重建驱动 | [`research31/rebuild31.py`](research31/rebuild31.py) |

---

## 4. 本地离线复现与构建步骤

在 Windows PowerShell 中进入仓库根目录。推荐环境：**Python 3.13、NumPy、Capstone 5.0.7、Unicorn 2.1.4、Zig 0.13.0**（如需反编译对照另需 Ghidra 12.1.4 + 对应 JDK）。

1. **自行准备原厂 `3.1-cn` 压缩包**：放置到本机 `build/inputs/3.1-cn.zip`（或通过环境变量 `M1_STOCK31_ZIP` 指定路径），ZIP 内仅包含单个 `firmware.bin`。
2. **核验原厂 `firmware.bin` SHA-256**（校验 ZIP 内部文件而非 ZIP 本身）：
   - `3.1-cn`：`97dfa394efc91f8643c3b1a0673be2dd96590754b29080ce60d3498ebe3d15be`
   - `3.2-cn` 对照：`92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4`
3. **运行离线镜像比对、地址映射与重建验证**（请勿使用 `python -O`，否则会跳过关键断言；请串行运行，勿并发写入同一 `build/lab31/` 目录）：

```powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install numpy capstone==5.0.7 unicorn==2.1.4 ziglang==0.13.0
$env:M1_STOCK31_ZIP = (Resolve-Path '.\build\inputs\3.1-cn.zip').Path

# 1. 镜像对比与函数地址匹配
& $py -B -X utf8 research31/compare.py $env:M1_STOCK31_ZIP
if ($LASTEXITCODE) { throw '原厂输入校验失败' }
& $py -B -X utf8 research31/map31.py

# 2. 离线重建基线与实验环境
& $py -B -X utf8 research31/rebuild31.py $env:M1_STOCK31_ZIP --model --retry-lab
```

---

## 5. 许可协议（MIT）与归属声明

### 5.1 MIT License 全量合规说明

本仓库（[XiaoyiM1-reverse/yim1-m1-repro](https://github.com/XiaoyiM1-reverse/yim1-m1-repro)）根目录已包含完整的 **[MIT License](LICENSE)** 协议文本。本分支 `3.1base` 下由维护者与贡献者编写的所有源码、C 扩展、Python 自动化重定位/验证工具、地址表与文档均按 **MIT License** 开源发布：

- 允许自由使用、复制、修改、合并、发布、分发、再许可及商业/非商业使用；
- 唯一条件为在所有副本或主要部分中保留原版权声明与 [LICENSE](LICENSE) 许可声明；
- 软件按 **“现状（AS IS）”** 提供，不附带任何明示或暗示的担保（尤其是硬件刷机、地址码兼容与数据安全风险由使用者自行承担）。

### 5.2 原作者与第三方组件归属

- **原始 `3.2` 逆向与教程原作者**：**@李叶（小红书 `@奶狗酸奶`）**。本分支完整保留了原 3.2 说明文件 [README-3.2.md](README-3.2.md) 与 [LICENSES.md](LICENSES.md)。
- **社区救砖实测贡献**：**饿的薛定猫**、**ر番茄君ر**（见 [`rescue/`](rescue/README.md)）。
- **第三方开源致谢**：`gif-to-livephoto-py`（MIT）、`spektrafilm`（CC BY-SA 4.0）、`yi-mirrorless-firmware-tools`、`XIAOYI_M1`、`xiaoyi_m1_re_liveview`；完整出处与许可条款见 [LICENSES.md](LICENSES.md)。
- **商标声明**：小蚁、YI、Kodak、Portra、UltraMax、Gold、Ricoh、FUJIFILM 等名称归各自所有者所有，仅用于型号或色彩参考说明。

# 小蚁 M1 固件修改与 3.2+ 增强版（`ext32plus`）复现仓库

> 当前项目结构、证据边界和文档维护入口见 [`docs/current-project-guide.md`](docs/current-project-guide.md)。原作者教程和研究笔记保留其原路径与署名，教程中较早的状态说明按其历史时间语境阅读。

> **原作者与复现归属声明**
>
> - **原作者**：本项目基于的小蚁 M1 固件修改资料（教程、工具链、模拟器、`3.2-f1`、`3.2-f2` 及 `3.2+ / 3.2-f3` 基础）原作者为 **@李叶（小红书 `@奶狗酸奶`）**。
> - **复现与 Commit 归属**：本公开仓库（[XiaoyiM1-reverse/yim1-m1-repro](https://github.com/XiaoyiM1-reverse/yim1-m1-repro)）中的 **全部 commit 均来自于本人的完整复现过程及后续二次开发与真机调试增强**，其中 **最主要的提交内容即为 `3.2+ 增强版（ext32plus）`**。
> - **仓库内随附的核心归档文件**：
>   - 官方固件原包：[`official/3.2-cn.zip`](official/3.2-cn.zip)（9.90 MB，SHA-256 `7E0CDC1B9D49A087C29372C550F7E6E40F37846134C31D91506699071C8EF348`，内置 `3.2-cn/firmware.bin` SHA-256 `92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4`）
>   - 原作者 `3.2+ (3.2-f3)` 完整安装包：[`official/小蚁M1_3.2+_安装包.zip`](official/小蚁M1_3.2+_安装包.zip)（17.59 MB，SHA-256 `2ba4117687c2532f2d5337a9c6a284be1bfe64891e420b4100d6c97ccbd10024`，含原版 `3.2-f3` `firmware.bin`、`M1PLUS.BIN`、`M1Live-1.0.ipa` 等；`build_32plus_mta.py` 可自动解压构建底包）
>   - 真机 16 分区 NAND Dump 备份：[`dump/DUMP.zip`](dump/README.md)（8.11 MB，SHA-256 `8E28E3B2F360CABDC829E6468D4D41B9593105B624EDC03B12DE52C0D223AB54`，含 `dump/PROBE.LOG` 与 [`dump/README.md`](dump/README.md)，长期保留在本公开仓库中）
>   - 编译产物：`out/4_Live图版/firmware.bin`（`3.2-f2`）、`out/5_新功能文件/M1PLUS.BIN`、`out/6_互传版/M1PLUS.BIN`、`out/7_3.2+增强版/firmware.bin`（`3.2-f3`）、`out/7_3.2+增强版/M1PLUS.BIN`（**`833,764 B`**）、`out/8_3.2-l1/firmware.bin`（`3.2-l1` 洁净室源码重编等价底座，【真机】已验证）
>   - 救砖实测套件与逆向文档：[`rescue/`](rescue/README.md)（BOOT USB `296b:0001` 救援工具、逆向报告与排障指南，来自社区贡献者 **饿的薛定猫**、**ر番茄君ر**）
> - **开源协议**：本仓库采用 [MIT License](LICENSE) 开源（第三方依赖与原作者原始声明见下方「许可和感谢」与 [LICENSES.md](LICENSES.md)）。

## 本仓库主要 Commit 与核心成果：`3.2+ 增强版（ext32plus）`

在完整复现原作者 **@李叶（小红书 `@奶狗酸奶`）** 的 `3.2-f1 / 3.2-f2 / 3.2+ (3.2-f3)` 基础资料之上，本仓库绝大部分 commit（核心源码 [`src/mta/ext32plus.c`](src/mta/ext32plus.c)、构建脚本 [`tools/build_32plus_mta.py`](tools/build_32plus_mta.py)、无线调试与 OTA 工具 [`tools/m1_wifi_dbg.py`](tools/m1_wifi_dbg.py)、产物 `out/7_3.2+增强版/M1PLUS.BIN`）均围绕 **`3.2+ 增强版（ext32plus）`** 链式扩展展开：不破坏作者主模块与原版 `ADRP` 覆盖层，在真机上逐项打通了安卓互传、4 模式非阻塞 USB、UVC `YI-M1` 720p/480p、拔线不自动重启、3.2+ 新界面实时取景与触摸、常驻 Wi-Fi 和安全 OTA。

- 完整技术说明（全部补丁地址表与原理）：[`notes/ext32plus_mta_uvc.md`](notes/ext32plus_mta_uvc.md)
- `3.2-f3` vs `3.2-f2` 反汇编对比与 `3.2-l1` 源码重编方案：[`notes/fw_32f3_vs_32f2.md`](notes/fw_32f3_vs_32f2.md)
- 全过程对话、排查与逆向记录：[`notes/session_log_2026_12.md`](notes/session_log_2026_12.md)

### 1. 核心功能与验证状态

| 功能模块 | 状态 | 说明 |
|---|---|---|
| 安卓互传联盟（MTA） | 【真机】 | 一加/ColorOS、荣耀 Magic5/MagicOS 实测打通：BLE `0x038C`/`0x0000` 识别、CPU2 `0x0F` P2P Group ID + `0x1049` WPS 2.0 IE + `chanspec` 频点、实时进度 `%`、无头 SoftAP 跳过 `0x1D00`、Solinas P-256 + Shoup GHASH 提速 |
| Live 图录音（音频环重定位） | 【真机】 | 移除 `snd_step`/`snd_zero` 禁用补丁，从 `RING` 顶部划出 640 KB（`RINGSZ=0x2A8000`，`DMA=0x1D4B0000`，`MONO=0x1D4DF000..0x1D54DC00`）并完成全部 14 处重定位（含 `snd_step` 补码偏移），新拍 Live 图声音完全恢复 |
| 4 模式非阻塞 USB（MSC/UVC/PTP/Vendor） | 【真机】 | 全程不跳「USB数据通讯中」、不断 Wi-Fi、可自由操作屏幕与切页 |
| UVC `YI-M1` 双分辨率 | 【真机】 | `VID_2DBD&PID_012F`，`1280×720@30fps` 与 `640×480@30fps` 自由切换（`tx_ok=60/60`） |
| 拔线不自动重启 | 【真机】 | 封堵全部 4 条拔线/任务/VBUS 重启链，拔线后保持在线 |
| 3.2+ 新界面实时取景与全屏触摸 | 【真机】 | 跳过 `0x14E198` 锁死分支，解除 `0xC14C76D7` 触摸屏蔽与 `tmask=0xFFFFFFFF` |
| 常驻 Wi-Fi（取景/回放不断网） | 【代码/已推送】 | 全局拦截 `0x1639EC`，退出 `0x1D00` 保活，进 MTA/AirDrop 前强制关闭防撞车 |
| Wi-Fi 实时状态 + 一键关闭 | 【代码/已推送】 | `连接设置 (sub=0x48)` Row 5 与 `扩展功能` Row 5 实时显示并支持一键关 Wi-Fi |
| 同模式 USB 拔线再插热重连 | 【代码/已推送】 | 修复 `usb_cur` 残留导致漏触发 `FW_USB_OPEN` 的问题 |
| Wi-Fi 无线调试 + 安全 OTA | 【真机】 | `1024 B` 分片 + `file_job()` 21 KB 栈 + `\M1PLUS.TMP` 校验落盘，约 **26–29 秒** |
| HDMI 实时画面开关 | 【模拟/代码】 | 拦截 `0x100B0`/`0x100B1`/`0x100C0` 防止插入 HDMI 强制切回放 |
| 隔空投送（AirDrop） | 暂缓 | 仅保留原版 `ADRP` 覆盖层与 `0x4004` 跳转入口，按需求暂不修复 |

### 2. 链式扩展架构与 RAM 内存布局

`PLUSMAX = 0xFD000`（`1,036,288 B`），当前 `M1PLUS.BIN` 总长 **`833,764 B`（`814.2 KB`）**。

```text
0x015DA000..0x016325FF   361,984 B  作者 3.2+ 主模块 (orig_main)
0x01632600..0x0164FEFF   121,088 B  链式扩展模块 (EXT_MAX = 0x1D900, 已用 115,116 B, 剩余 5,972 B)
                                    入口 0xC1632604，入口前 4 字节 magic "3-f3"
0x0164FF00..0x016A58E3   350,692 B  作者原版 ADRP 覆盖层 (ADRP_OFF = 0x75F00, hdr[7] 已更新, 32-bit sum == 0)
0x416A5900..0x416A77FF     7,936 B  扩展 .bss (EXT_BSS_SZ = 0x1F00, 已用 7,744 B)
0x416A7800..0x416AFFFF    34,816 B  MTA_RAM (严格 < 0x416B0000，不碰作者高位区)
0x416B0000..0x416D1A4F              作者高位副本（未动）
0x1D203C00..0x1D4ABBFF 2,785,280 B  Live 图视频环 RING (RINGSZ = 0x2A8000, ~6.5s)
0x1D4B0000..0x1D4DEDFF   192,000 B  重定位 Live 图 PCM DMA 环 (原 0x01612200)
0x1D4DF000..0x1D54DBFF   453,632 B  重定位 Live 图 MONO 音频环 (原 0x01641200, 距上界 0x1D54E400 留 2 KB)
```

- 代码体积构成：安卓互传 + TLS/NIST P-256 约 `76 KB`；USB/UVC/OTA/HTTP 约 `16 KB`；3.2+ 设置页/回放 UI 约 `11 KB`；2bpp 微软雅黑中文字库约 `10.5 KB`。
- 瓶颈在 `0x416B0000` 之前的 RAM 缝隙，`2022588` 已将 `MTA_ZIP_BUF` 从 `16 KB` 降至 `8 KB` 腾出 **+8 KB**（当前剩 **`5,972 B`**）。

### 3. 4 模式非阻塞 USB 与 UVC 720p 硬件上限

| `dev_usb_mode` | `fwm` | 名称 | 说明 |
|---:|---:|---|---|
| `0` | `4` | MSC（U盘） | 挂载 SD 卡；激活期间暂停 `\EXT.LOG` 刷盘 |
| `1` | `8` | UVC（摄像头） | `YI-M1`，`720p/480p @ 30fps`，`dev_diag_tick()` 自动自愈编码器 |
| `2` | `5` | PTP / MTP | Windows 显示 `MTP USB 设备` |
| `3` | `13` | Vendor Bulk Debug | 调试通道，不断 Wi-Fi |

- 原厂 UVC MJPEG 编码器宽度选择器（`0x000EEFF8..0x000EF040`）只硬编码了 `160 / 320 / 640 / 1280` 四个分支，因此 **`1280×720 @ 30fps` 已是 MJPEG UVC 管线的硬上限**。

### 4. 构建、Wi-Fi 无线调试与 OTA 接口

```powershell
# 构建 3.2+ 增强版 M1PLUS.BIN（自动校验 ADRP sum==0、magic "3-f3"、RAM 边界）
python tools/build_32plus_mta.py
# 构建 3.2-l1 洁净室源码重编底座（从 official/3.2-cn.zip + src/l1/loader.c）
python tools/build_l1.py
# Wi-Fi 状态查看与安全 OTA 推送（连上相机热点 http://192.168.0.10 后）
python tools/m1_wifi_dbg.py status
python tools/m1_wifi_dbg.py push out/7_3.2+增强版/M1PLUS.BIN
```

常用 HTTP 调试接口（默认热点 `http://192.168.0.10`）：`/status`、`/extlog`、`/sdlog`、`/log`、`/radio`、`/usb?mode=<0-3>&open=1`、`/uvc`（或 `?enc=1`）、`/hdmi?on=<0|1>`、`/mta`、`/up?reset=1` / `?o=&d=` / `?commit=`。

### 5. 主要 Commit 演进里程碑

| Commit | 内容 |
|---|---|
| `3e0f9ca` | 修复 MTA 输入锁死（`0xC15149DA`）并增加实时 `%` 进度条 |
| `9b4ec58` | 4-bit Shoup GHASH 提速、`ota_active` 互斥与 UVC mode 8 |
| `ecce31b` | OTA SD 写入迁至 `file_job()` 21 KB 栈，`1024 B` 分片 |
| `c94424a` | 修复 UVC EP0 double-ACK 死锁与 Bulk TX 自动 ZLP |
| `db55cdc` | 修复 HS EP1 `0x2ED2C0` bit-`0x80` 活锁并加入 `g_uvc_streaming` 门控 |
| `fcffd8a` | 解锁 UVC `720p+480p` 双帧、改名 `YI-M1`、非阻塞 PTP/Vendor |
| `4aefbb4` | 4 模式全拦截 `0x1D01`/`0x1D02`/拔线重启、解锁 Wi-Fi 开关、UVC 编码器自愈 |
| `b0827d8` | 修复 USB 下触摸失效、取景 `0x1D02` 横幅、VBUS/任务拔线重启 |
| `7519af6` | 禁用 Live View 直绘「USB数据通讯中」（`0x150988 -> bx lr`） |
| `ec244aa` | NOP `0x025C40`/`0x025C44` 彻底切断拔线硬重启链 |
| `8641a02` | 跳过 `0x14E198` USB 锁死分支，恢复 3.2+ 新界面取景与全屏触摸 |
| `2022588` | 取景/回放常驻 Wi-Fi、实时状态与一键关、MTA/AirDrop 防撞车、同模式热重连、代码空间 +8 KB |
| `431d3b2` | 归档 `dump/DUMP.zip`、`PROBE.LOG`、`ext32plus_mta_uvc.md` 与 `session_log_2026_12.md` |
| `883cbd0` | 随仓库归档 `official/3.2-cn.zip`、重写 README 并注明原作者与复现归属 |
| `b9d26d2` | 添加 MIT License |
| `0f67343` | 新增 `3.2-l1` 洁净室源码重编底座（[`src/l1/loader.c`](src/l1/loader.c)、[`tools/build_l1.py`](tools/build_l1.py)、`out/8_3.2-l1/firmware.bin`）与 [`notes/fw_32f3_vs_32f2.md`](notes/fw_32f3_vs_32f2.md)（真机实测通过） |
| `d5392ab` | 重定位 Live 图音频环至 `0x1D4B0000`/`0x1D4DF000`（14 处补丁，真机恢复录音），并补齐荣耀 Magic5/MagicOS BLE `0x038C`/`0x0000`、CPU2 P2P Group ID + WPS 2.0 IE + `chanspec` 频点、`P2pInfo` 与 ECDH 非零密钥重试（真机互传通过） |

---

## 原作者基础资料说明与教程（@李叶 / 小红书 @奶狗酸奶）

> 双击 `教程.html` 可以在浏览器里看全部说明，有目录，命令旁边有复制按钮。逐章 Markdown 是教程内容的维护来源，HTML 适合离线浏览。当前仓库状态以本页和 [`docs/current-project-guide.md`](docs/current-project-guide.md) 为准。

固件就是相机里的程序。这个文件夹给有小蚁 M1 相机和 Windows 电脑、想弄懂或者改动相机程序的人用。会在电脑上运行命令就能开始，不需要懂相机的处理器；想自己写功能的话，要会一点 C。

做法是这样的：你从小蚁官网下载官方固件 3.2-cn，这里的工具把它解开，生成和作者一样的修改版，再在电脑上的模拟器里运行。模拟器里运行的是固件自己的程序，镜头、传感器和存储卡这些硬件用替身代替。没有相机，或者不想刷机，也可以学完大部分内容。

> **限制和风险，请先看完**
>
> - **只认一个版本**：小蚁 M1（型号代码 C59Y1）的官方固件 3.2-cn。3.1 和国际版的程序位置不一样，没有试过，不要用。
> - **刷机的风险自己承担**。主程序启动不了的相机，目前没有已知的办法救回来。
> - **在真机上验证过的只有三个固件**：文字测试、3.2-f1、3.2-f2，都是刷在作者的相机上。
> - **存储卡上的模块 M1PLUS.BIN 只在模拟器里运行过**，还没有真机上的结果。
> - **这里没有官方固件**，也没有从里面取出来的程序、图片和字库，因为版权属于小蚁和它的供应商。需要的内容都从你自己下载的文件生成，生成的东西也请不要转发。
> - 只在 Windows 11 和 Python 3.13 上测试过。Linux 和 macOS 没有试过。

> **本复现仓库补充说明**：以上引用框保留了原作者 **@李叶（小红书 `@奶狗酸奶`）** 的原始资料表述。在本公开复现仓库中，为方便完整复现与恢复参考，已随仓库一同归档了官方固件原包 [`official/3.2-cn.zip`](official/3.2-cn.zip) 与真机 16 分区 NAND Dump 备份 [`dump/DUMP.zip`](dump/README.md)，并且 `3.2+ 增强版` 的 `M1PLUS.BIN` 已在本人真机上完成验证；此外，社区实测打通的 BOOT USB（`296b:0001`）救砖工具与独立逆向文档已归档至 [`rescue/`](rescue/README.md)（只要 BOOT 分区完好即可通过 USB 刷回官方 `3.2-cn` 救活相机）。

## 能做什么

| 想做的事 | 怎么做 | 已经验证到哪一步 |
|---|---|---|
| 改菜单里的文字 | 在一个小脚本里改几行字 | 改了三个按钮名字的固件【真机】 |
| 做自己的色彩 | 写几个颜色的变化和一条明暗曲线，做进固件 | 3.2-f1 的四款胶片色彩【真机】 |
| 在固件里加自己的程序 | 用 C 写，放进固件里没有用到的地方 | 3.2-f2 的 Live 图和手机网页【真机】 |
| 不刷机加功能 | 3.2-f2 会读取存储卡上的 `M1PLUS.BIN`，新功能都放在这个文件里 | 滤镜、胶卷模式、2 合 1、印日期等【模拟】 |
| 3.2+ 增强版（MTA + UVC + 常驻 Wi-Fi + Live 图录音） | 在作者 3.2+ (`3.2-f3`) `M1PLUS.BIN` 上嫁接链式扩展 | 安卓互传（一加/荣耀 Magic5）、Live 图录音、4 模式 USB、UVC `YI-M1` 720p/480p、拔线不重启、Wi-Fi OTA【真机】 |
| 在电脑上点相机的屏幕 | 运行 `simulator.py`，鼠标就是手指 | 在电脑上用 |
| 查官方程序怎么工作 | 反汇编清单（把机器码翻译成能读的指令）、地址参考、原始笔记 | 在电脑上用 |

Live 图是带一小段动态画面的照片。3.2-f1 和 3.2-f2 是作者给这两个修改版起的名字，都从 3.2-cn 改来。

## 快速开始

1. 从 [python.org](https://www.python.org/downloads/windows/) 安装 64 位的 Python，3.12 或更新（建议 3.13），安装时勾选 **Add python.exe to PATH**。
2. 克隆本仓库后已随附官方固件 [`official/3.2-cn.zip`](official/3.2-cn.zip)（也可按原作者说明从小蚁官网 [weidan_download.html](https://www.xiaoyi.com/weidan_download.html) 下载 `3.2-cn.zip`，放在“下载”文件夹里，不用解压）。
3. 在这个文件夹的空白处点右键，选“在终端中打开”，依次运行：

```powershell
python --version
```
```powershell
python -m pip install -r requirements.txt
```
```powershell
# 仓库已内置 official/3.2-cn.zip，直接运行即可自动识别
python build_all.py --quick
# 或显式指定官方固件路径：
# python build_all.py official/3.2-cn.zip --quick
# python build_all.py $HOME/Downloads/3.2-cn.zip --quick
```
```powershell
python simulator.py
```

第三条命令大约三四分钟，最后几行应该都写着“完全相同”。第四条命令会在浏览器里打开相机的屏幕：向右滑进菜单，向左滑进色彩页，空格是快门。回到终端按 Ctrl+C 结束。

再改一次文字，看看自己的改动。第二条命令要先把新固件解开，大约二十秒以后浏览器才打开：

```powershell
python examples/1_text/my_text.py
```
```powershell
python simulator.py build/my_text/firmware.bin
```

出错时看[第 1 章](教程/01_准备.md)的 1.9 节。到这里都没有碰相机。**刷机之前一定先读[第 9 章](教程/09_测试、刷机和恢复.md)。**

## 三个练习

| 练习 | 从这里开始 | 学到什么 |
|---|---|---|
| 1 改文字 | `examples/1_text/my_text.py` | 只改文字和字库，主程序一个字节都不动，是风险最小的改动 |
| 2 改色彩 | `examples/2_colour/my_colour.py` | 做一款自己的色彩，先在电脑上看效果，再放进固件 |
| 3 加一个计数器 | `examples/3_counter/apply.py` | 给模块加一个功能，在取景画面显示按了几次快门，可以恢复原样 |

## 从哪里读起

| 你想 | 建议的顺序 |
|---|---|
| 只想试试模拟器 | 快速开始 → [第 1 章](教程/01_准备.md)的 1.10 节 |
| 改文字或色彩 | 第 1 章 → [第 4 章](教程/04_改菜单文字.md) → [第 5 章](教程/05_改色彩.md) → [第 9 章](教程/09_测试、刷机和恢复.md) |
| 自己写功能 | 第 1、2、3、4 章 → [第 6 章](教程/06_在固件里加自己的代码.md) → [第 7 章](教程/07_存储卡上的模块.md) → [第 8 章](教程/08_继续分析.md)，放到相机上之前读第 9 章 |

| 章 | 内容 |
|---|---|
| [1 准备](教程/01_准备.md) | 装工具，下载官方固件，生成全部文件，第一次打开模拟器 |
| [2 固件的结构](教程/02_固件的结构.md) | 固件文件由哪几部分组成，怎么解开，改动为什么要那么小心 |
| [3 程序怎么运行](教程/03_程序怎么运行.md) | 开机的过程，内存，同时工作的几个任务，拍一张照片和点一下屏幕经过哪里，自己的程序怎么插进去 |
| [4 改菜单文字](教程/04_改菜单文字.md) | 练习 1：找到一条文字，改掉它，补上字库里没有的字 |
| [5 改色彩](教程/05_改色彩.md) | 练习 2：相机怎么处理颜色，怎么做一款自己的色彩 |
| [6 在固件里加自己的代码](教程/06_在固件里加自己的代码.md) | 用 C 写程序，放进固件，让官方程序走到你的程序里 |
| [7 存储卡上的模块](教程/07_存储卡上的模块.md) | 练习 3：不刷机加功能，写模块时的规矩 |
| [8 继续分析](教程/08_继续分析.md) | 想改别的地方时，怎么在官方程序里找到它 |
| [9 测试、刷机和恢复](教程/09_测试、刷机和恢复.md) | 每项检查证明什么，刷机的每一步，出问题怎么办 |
| [地址参考](地址参考/说明.md) | [函数地址表](地址参考/函数地址.csv)、[内存和硬件](地址参考/内存和硬件.md)、[设置编号](地址参考/设置编号.md)、[界面和事件](地址参考/界面和事件.md) |

## 文件夹

| 位置 | 内容 |
|---|---|
| `教程.html` | 全部说明合成的一个网页，双击就能看 |
| `教程/`、`地址参考/` | 同样的说明，一章一个文件 |
| `build_all.py` | 放进官方固件，生成全部文件 |
| `simulator.py` | 能点的模拟器 |
| `run_tests.py`、`tests/` | 自动测试，见[测试说明](tests/README.md) |
| `examples/` | 三个练习 |
| `tools/` | 解包、改固件、编译、检查、分析的工具 |
| `src/f2/`、`src/module/`、`src/mta/` | 3.2-f2、模块、以及 3.2+ 增强版（MTA/USB/UVC/OTA/UI）源码 |
| `sim/` | 模拟器的各个部分 |
| `data/` | 色彩数据、函数名字表 |
| `notes/` | 分析时记下的英文原始笔记与 `3.2+ 增强版` 中文记录，见[笔记说明](notes/README.md) |
| `dump/` | 真机 16 分区 NAND Dump 备份（`DUMP.zip` + `PROBE.LOG`），长期保留在本公开仓库，见[备份说明](dump/README.md) |
| `official/3.2-cn.zip` | 随本仓库一同归档的小蚁 M1 官方固件 3.2-cn 原包 |
| `official/小蚁M1_3.2+_安装包.zip` | 原作者 `3.2+ (3.2-f3)` 完整安装包归档（`build_32plus_mta.py` 自动从中解压构建底包） |
| `out/4_Live图版/firmware.bin`、`out/7_3.2+增强版/firmware.bin` | 可直接刷机的 `3.2-f2` 与 `3.2-f3` 主固件成品 |
| `rescue/` | 社区实测 BOOT USB（`296b:0001`）救砖工具、逆向报告与排障指南，见[救砖说明](rescue/README.md) |
| `AGENTS.md` | 面向 AI Coding Agent 的项目说明：防变砖边界、内存布局、已踩硬件坑与构建/OTA/Git 规范 |
| `WORKFLOW.md` | 协作分工、构建验证、Wi-Fi OTA 与 GitHub 公开组织仓库同步规范 |
| `official/`（除 `3.2-cn.zip` 外）、`img/`、`listing/`、`build/`、`out/`、`private/`、`work/`，还有 `src/module/` 里的 `look_data.h`、`pages_data.h` 和 `pages_dots.bin` | 运行 `build_all.py` 以后才有，**不要转发**，原因见第 1 章的 1.8 节 |

## 文章里的标记

凡是说到相机的地方，后面都写着这句话有多可靠：

| 标记 | 意思 |
|---|---|
| 【真机】 | 在作者的相机上确认过 |
| 【模拟】 | 在模拟器里运行官方程序，结果是这样；真机上没有试过 |
| 【代码】 | 从程序或数据里读出来的，没有运行过 |
| 【推断】 | 根据别的事实推想的，没有证明 |

## 版本

这一份包含 2026 年 12 月 23 日的原始复现基线（`reference.json` 仍对应这一版），以及 **2026 年 12 月 26–29 日持续迭代的 `3.2+ 增强版`（提交 `d5392ab`：荣耀 Magic5/MagicOS 互传与 Live 图录音双真机验证通过）、`3.2-l1` 洁净室底座与真机 NAND Dump 归档**。本公开仓库所有 commit 均来自本人的复现与后续二次开发记录。

## 许可和感谢

本仓库采用 [MIT License](LICENSE) 开源。原作者为 **@李叶（小红书 `@奶狗酸奶`）**。作者自己写的程序和教程还没有选定许可：可以阅读和自己使用，转发或发布之前，请先在你得到这份资料的地方问作者。三款胶卷色彩的数据来自开源项目 spektrafilm，许可是 CC BY-SA 4.0，转发这些数据时要带上它的说明文件。感谢 yi-mirrorless-firmware-tools、XIAOYI_M1 和 xiaoyi_m1_re_liveview 三个项目公开的研究。地址和完整的清单在 [LICENSES.md](LICENSES.md)。

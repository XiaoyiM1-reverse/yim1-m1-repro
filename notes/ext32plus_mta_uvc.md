# 3.2+ 增强版（`ext32plus`）技术说明

> 对应当前基线提交：`d5392ab`（`out/7_3.2+增强版/M1PLUS.BIN`，`833,764 B`，SHA-256 `77fc43068439aac74b8bf7759f9b737fe29436e4a692da3ac893418d8464aeef`）。

## 1. 概览与验证状态

`3.2+ 增强版` 以链式扩展的方式嫁接在作者 **3.2+（固件 `3.2-f3`）** 的 `M1PLUS.BIN` 上，不破坏作者主模块与原版 `ADRP` 隔空投送（AirDrop）覆盖层。

| 功能模块 | 状态 | 说明 |
|---|---|---|
| 安卓互传联盟（MTA） | 【真机】 | 一加/ColorOS、荣耀 Magic5/MagicOS 实测打通：荣耀 `0x038C`/`0x0000` BLE 识别、CPU2 `0x0F` P2P Group ID + `0x1049` WPS 2.0 IE + `chanspec` 频点、`P2pInfo` 重发与 ECDH 首字节非零保护、实时进度 `%`、无头 SoftAP 跳过 `0x1D00` |
| Live 图录音（音频环重定位） | 【真机】 | 音频 DMA（`0x1D4B0000`）与 MONO 环（`0x1D4DF000..0x1D54DC00`）迁入 `RING` 顶部 640 KB，全链路 14 处重定位，新拍 Live 图正常录音 |
| 4 模式非阻塞 USB（MSC/UVC/PTP/Vendor） | 【真机】 | 全程不跳「USB数据通讯中」、不断 Wi-Fi、可自由操作屏幕与切页 |
| UVC `YI-M1` 双分辨率 | 【真机】 | `VID_2DBD&PID_012F`，`1280×720@30fps` 与 `640×480@30fps` 自由切换（`tx_ok=60/60`） |
| 拔线不自动重启 | 【真机】 | 封堵全部 4 条拔线/任务/VBUS 重启链，拔线后保持在线 |
| 3.2+ 新界面实时取景与全屏触摸 | 【真机】 | 跳过 `0x14E198` 锁死分支，解除 `0xC14C76D7` 触摸屏蔽与 `tmask=0xFFFFFFFF` |
| 常驻 Wi-Fi（取景/回放不断网） | 【代码/已推送】 | 全局拦截 `0x1639EC`，退出 `0x1D00` 保活，进 MTA/AirDrop 前强制关闭防撞车 |
| Wi-Fi 实时状态 + 一键关闭 | 【代码/已推送】 | `连接设置 (sub=0x48)` Row 5 与 `扩展功能` Row 5 实时显示并支持一键关 Wi-Fi |
| 同模式 USB 拔线再插热重连 | 【代码/已推送】 | 修复 `usb_cur` 残留导致漏触发 `FW_USB_OPEN` 的问题 |
| Wi-Fi 无线调试 + 安全 OTA | 【真机】 | `1024 B` 分片 + `file_job()` 21 KB 栈 + `\M1PLUS.TMP` 校验落盘，约 **26–29 秒** |
| HDMI 实时画面开关 | 【模拟/代码】 | 拦截 `0x100B0`/`0x100B1`/`0x100C0` 防止插入 HDMI 强制切回放 |
| 隔空投送（AirDrop） | 暂缓 | 仅保留原版 `ADRP` 覆盖层与 `0x4004` 跳转入口，按用户要求暂不修复 |

## 2. 文件与 RAM 内存布局

`PLUSMAX = 0xFD000`（`1,036,288 B`），当前 `M1PLUS.BIN` 总长 **`833,764 B`（`814.2 KB`）**。

```text
0x015DA000..0x016325FF   361,984 B  作者 3.2+ 主模块 (orig_main)
0x01632600..0x0164FEFF   121,088 B  链式扩展模块 (EXT_MAX = 0x1D900, 已用 115,116 B, 剩余 5,972 B)
                                    入口 0xC1632604，入口前 4 字节 magic "3-f3"
0x0164FF00..0x016A58E3   350,692 B  作者原版 ADRP 覆盖层 (ADRP_OFF = 0x75F00, hdr[7] 已更新, 32-bit sum == 0)
0x416A5900..0x416A77FF     7,936 B  扩展 .bss (EXT_BSS_SZ = 0x1F00, 已用 7,744 B)
0x416A7800..0x416AFFFF    34,816 B  MTA_RAM (严格 < 0x416B0000，不碰作者高位区)
  +0x0000..+0x0FFF  4 KB  MTA_LOG_BUF
  +0x1000..+0x2FFF  8 KB  MTA_ZIP_BUF (流式 ZIP 临时缓冲)
  +0x3000..+0x4BFF  7 KB  MTA_TLS_WS
  +0x4C00..+0x67FF  7 KB  MTA_TLS_DL
  +0x6800..+0x77FF  4 KB  EXT_LOG_BUF
  +0x7800..+0x87FF  4 KB  OTA_STREAM_BUF
0x416B0000..0x416D1A4F              作者高位副本（未动）
0x416D3000..0x416D6FFF              作者 .bss（未动）
0x1D203C00..0x1D4ABBFF 2,785,280 B  Live 图视频环 RING (RINGSZ = 0x2A8000, ~6.5s)
0x1D4B0000..0x1D4DEDFF   192,000 B  重定位 Live 图 PCM DMA 环 (原 0x01612200, 17 KB 前保护区)
0x1D4DF000..0x1D54DBFF   453,632 B  重定位 Live 图 MONO 音频环 (原 0x01641200, 距 0x1D54E400 留 2 KB)
```

### 代码体积构成与扩容空间

- 安卓互传 + TLS/NIST P-256 加密：约 `76 KB`
- USB / UVC / OTA / HTTP 调试服务：约 `16 KB`
- 3.2+ 设置页 / 回放双选器 UI 逻辑：约 `11 KB`
- 2bpp 微软雅黑中文字库（`ext_zh_font.h`）：约 `10.5 KB`

瓶颈不是 `PLUSMAX`（仍剩约 `202 KB`），而是 `0x416B0000` 之前的 RAM 缝隙。`2022588` 已将 `MTA_ZIP_BUF` 从 `16 KB` 降至 `8 KB`，腾出 **+8 KB**（`d5392ab` 合并荣耀 MTA 与音频重定位后当前剩 **`5,972 B`**）；后续如仍需扩容，可精简日志字符串或复用缓冲，预计可再挤出 **15–25 KB**。

## 3. 构建期与运行期补丁清单

### 3.1 构建期静态补丁（`tools/build_32plus_mta.py`）

- **Live Photo 音频缓冲重定位（14 处，恢复录音且零内存冲突）**：
  - 收缩视频环 `RINGSZ` `0x34A800 → 0x2A8000`：`0x015DDA18`（`-(RINGSZ+1)`）、`0x015DEF78`/`0x015DEF7C`（`clip` 环长立即数）；
  - 迁移 `DMA` `0x01612200 → 0x1D4B0000` 与 `MONO` `0x01641200 → 0x1D4DF000`（保持 `MONO - DMA == 0x2F000` 不变）：`0x015DF988`（`snd_yield`）、`0x015E00C4`（`snd_step: DMA`）、`0x015E00C8`（`snd_step: -DMA = 0xE2B50000`）、`0x015E00D0`（`snd_step: DMASZ-DMA = 0xE2B7EE00`）、`0x015E0298`（`take: VIEW+DMA = 0x5D4B0000`）、`0x015E04E8`（`prepare: bl ext_snd_pcm_buf` 调用原厂 `0x00400CE0`）、`0x015E0538`（`DMA>>2`）、`0x015E05BC`（`snd_zero: VIEW+MONO = 0x5D4DF000`）、`0x015E0764`/`0x015E076C`/`0x015E07C0`（`snd_range` 起始与 `SNDEND+1 = 0x1D54DC01`）。
- 页面 `0x4004` 四回调槽位（`0x015DC7FC` / `0x015DC7F4` / `0x015DC7F8` / `0x015DC800`）→ `ext_4004_enter` / `ext_4004_draw` / `ext_4004_msg` / `ext_4004_exit`。

### 3.2 运行期分支 Hook（`ext_begin()` in `src/mta/ext32plus.c`）

| 地址 | 目标函数/跳板 | 作用 |
|---|---|---|
| `0x0B1958` | `usb_sel_v` | 覆写官方 USB 模式选择字节 `0xC1401178` |
| `0x0B1C40` | `usb_plug_v` | 4 模式全拦截 USB 插入，异步置 `g_uvc_want=1` |
| `0x0B1CC8` | `usb_unplug_v` | 无条件拦截 USB 拔出，异步置 `g_uvc_want=2` |
| `0x150AAC` | `usb_ui_v` | 跳过 `0x10090`/`0x10091` UI 杀网与锁屏，支持同模式热重连 |
| `0x1862D4` | `usb_1d00_v` | 仅放行 `mode_arg==2`（Wi-Fi 页），拦截 `1/3`（USB 通讯页） |
| `0x14930C` | `usb_pgsw_v` | `page_switch` 屏蔽 `0x1D01`/`0x1D02` 及非 Wi-Fi 的 `0x1D00` |
| `0x1639EC` | `wifi_stop_v` | `dev_keep_wifi==1` 时拦截全局 Wi-Fi 关闭 |
| `0x185F00` | `dev_wifi_sess_guard` | `dev_keep_wifi==1` 时跳过 `0x1D00` 退出会话清理 |
| `0x30B958` / `0x30B988` | `dev_uvc_ep0_hook` | UVC EP0 GET/SET 修正 `dwMaxPayloadTransferSize`/`bmFramingInfo` 并记录 `g_uvc_last_frm`/`g_uvc_streaming` |
| `0x2EC26C` | `dev_usb_setup_hook` | 记录非描述符 SETUP 包 |
| `0x015DD4` | `dev_uvc_tx_hook` | UVC Bulk TX 同步发送与自动 ZLP |
| `0x2FEEA8` | `dev_uvc_cfgdesc_hook` | 动态改写 UVC 配置描述符（720p+480p 双帧、`YI-M1`） |

动态 Hook（`ensure_dynamic_hooks()`）：`0x0262F8`（`ext_tick_v`）、`0x14F5B0`（`ext_web_v`）、`0x132D9C`（`ext_pmsg_v`）、`0xC09BBFD0`（`ext_global_msg`）。

### 3.3 运行期单字补丁表（`k_wp`）

| 地址 | 原指令 | 新指令 | 作用 |
|---|---|---|---|
| `0x2ED74C` | `0x05810000` | `ARM_NOP` | 修复 UVC EP0 double-ACK 死锁 |
| `0x2ED2C0` | `0xE38010D0` | `0xE3801050` | HS EP1 丢弃 bit `0x80`（EP0 SETUP）防止活锁 |
| `0x0B4DB0` | `0x0000012E` | `0x0000012F` | 更换 PID 让 Windows 立即刷新显示 `YI-M1` |
| `0x0AAEF8` | `0xE3510001` | `0xE3510063` | 解除 USB 激活时对 Wi-Fi 开关的锁定 |
| `0x02AD98` | `0x1A00000D` | `0xEA00000D` | 跳过 VBUS 断开重启 |
| `0x0B4C00` | `0xEB01C445` | `0xEA00000C` | 跳过 USB 监控任务 `0x14000002` + `dd744(6)` 重启 |
| `0x0267B0` / `0x0267DC` | `0x01D100D0` | `0x03A00000` | 解除 `0xC14C76D7` 对触摸/输入的屏蔽 |
| `0x129138` / `0x128E38` | `0x0A000015` / `0xE3540000` | `0xEA000015` / `0xEA000005` | 禁止 Live View 写入 `0x1D02` |
| `0x150988` | `0xE92D4030` | `0xE12FFF1E` (`bx lr`) | 直接禁用「USB数据通讯中」（字符串 `0x122`）绘制 |
| `0x12A3F8` / `0x12AAC8` | `0x0AFFFF5A` / `0x0A000001` | `0xEAFFFF5A` / `0xEA000001` | 始终走正常 Live View 与 OSD 绘制 |
| `0x025C40` / `0x025C44` | `0xEB01F11F` / `0xEB020E1F` | `ARM_NOP` | 切断 `0x25B1C` 拔线回调触发的 `0x25A18 -> 0xA951C -> 0x10A05C(0)` 硬重启链 |
| `0x14E198` | `0xE3A00000` | `0xEA000085` | 跳过整个 USB 接入 UI 锁死分支（防 `0xC1514787=1` 和 `tmask=0xFFFFFFFF`） |

### 3.4 多字 UVC 描述符表补丁

- `0x85D94C..0x85D958`：将原 `320×240` 帧描述符改为 `1280×720`（`dwMaxVideoFrameBufferSize = 0x0001FC00`）。
- `0x54B188..0x54B1E0`：改为 `numFormats=2, numFrames=2`，支持 `1280×720`（帧 1）与 `640×480`（帧 2）。

## 4. 4 个非阻塞 USB 模式与 UVC 限制

| `dev_usb_mode` | `fwm` | 名称 | 说明 |
|---:|---:|---|---|
| `0` | `4` | MSC（U盘） | 挂载 SD 卡；激活期间暂停 `\EXT.LOG` 刷盘 |
| `1` | `8` | UVC（摄像头） | `YI-M1`，`720p/480p @ 30fps`，`dev_diag_tick()` 自动自愈编码器 |
| `2` | `5` | PTP / MTP | Windows 显示 `MTP USB 设备` |
| `3` | `13` | Vendor Bulk Debug | 调试通道，不断 Wi-Fi |

- **串行化**：所有 `FW_USB_OPEN` / `FW_USB_STOP` 均通过 `g_uvc_want = 1/2/3` 延迟到 `dev_diag_tick()` 执行（`FW_USB_STOP(8)` 前必 `dly_tsk(50)`），避免与 HTTP 栈并发死锁。
- **为什么 UVC 做不到 `1080p @ 24fps`**：原厂 UVC MJPEG 编码器宽度选择器（`0x000EEFF8..0x000EF040`）只硬编码了 `160 / 320 / 640 / 1280` 四个分支，**`1280×720 @ 30fps` 已是 MJPEG UVC 管线的硬上限**（`1920×1080` 仅存在于 H.264 SD 卡录像路径）。

## 5. HTTP 无线调试与 OTA 接口

相机热点默认地址：`http://192.168.0.10`（工具：`tools/m1_wifi_dbg.py`）。

| 接口 | 说明 |
|---|---|
| `GET /status` | 返回 JSON 状态（`usb`/`usb_cur`/`wifi`/`bat`/`pid`/`tab`/`sub`/`tmask`/`u414`/`wkeep`/`tx_n`/`tx_ok`/`tx_rc` 等） |
| `GET /extlog` / `GET /sdlog` | 读取内存或 SD 卡 `\EXT.LOG` 诊断日志 |
| `GET /log` | 读取 `\MTA.LOG` 互传日志 |
| `GET /radio` | 读取 `\M1RADIO.TXT` 无线日志 |
| `GET /usb?mode=<0-3>&open=1` | 切换并重开指定 USB 模式（OTA 前若处于 `usb_cur=4`，先切到 `mode=1` 卸载 U 盘） |
| `GET /uvc` / `GET /uvc?enc=1` | 切到 UVC `mode=8` 或强拉编码器 |
| `GET /hdmi?on=<0|1>` | 开关 HDMI 实时画面抑制 |
| `GET /mta` | 强制关闭常驻 Wi-Fi 并启动安卓互传 BLE 扫描 |
| `GET /up?reset=1` / `?o=&d=` / `?commit=` | 流式分片 OTA（`1024 B`），写入 `\M1PLUS.TMP` 校验和通过后原子覆写 `\M1PLUS.BIN` |

# 2026-12 对话研发与逆向全记录（`3.2+ 增强版`）

本文件记录了从 `3.2-cn/3.2-f2` 复现、真机 NAND Dump，到 `3.2+ 增强版`（提交 `4a81723` → `2022588`）全部 41 次迭代的发现、踩坑、根因与真机验证结论。

## 阶段 0：复现基线与真机 NAND Dump
- 完整复现了官方 `3.2-cn` 与 `3.2-f1/3.2-f2` 构建链。
- 采集并归档真机全部 16 个 NAND 分区备份至 [`dump/DUMP.zip`](../dump/DUMP.zip)（SHA-256 见 [`dump/README.md`](../dump/README.md)），发现 `CAMDEF` 存在 192 个坏扇区（`ok=320, bad=192`），其余 14 个分区全部校验 OK。

## 阶段 1：嫁接作者 `3.2+ (3.2-f3)` 与 `ADRP` 保护
- 发现作者 `3.2+` 的 `M1PLUS.BIN` 在文件偏移 `hdr[7]` 内嵌了独立的 `ADRP` AirDrop 覆盖层（`350,692 B`，32-bit `sum == 0`）。
- 确定布局：`orig_main` → 我们的链式扩展（`EXT_BASE=0x01632600`，入口前 `"3-f3"`）→ 平移后的 `ADRP` → `EXT_BSS` → `MTA_RAM`（严格 `< 0x416B0000`）。
- 禁用作者 `snd_step`/`snd_zero`（`0x015DFA84`/`0x015E053C`）防止 Live Photo 音频缓冲踩坏扩展内存。
- 接管 `0x4004` 四个回调槽位实现回放上滑双选器（隔空投送 / 安卓互传 / 取消），并在真实 ARM 模拟器（`tools/emu_32plus.py`）验证通过。

## 阶段 2：安卓互传联盟（MTA）一加/ColorOS 实机打通与提速
- **BLE 与 P2P 扫描一次搜到**（`cdce8cc`, `dd83757`, `dd8d09f`, `0184b8e`）：
  - 96% 主动扫描占空比 + MTA 优先淘汰槽位。
  - 在 CPU2 钩子中直接注入 `iecount=2` 的 P2P GO（`0x02+0x03+0x0D`）+ WPS 2.0 IE，解决一加/ColorOS 需要反复扫描才能搜到的问题。
- **ZIP 兼容性修复**（`5358d4e`）：Android `ZipInputStream` 拒绝 data descriptor，改为 `flags=0` + 预计算 CRC32 + 明确 `Content-Length`。
- **无头 SoftAP + 进度百分比**（`243b3e1`, `3e0f9ca`）：跳过原厂二维码页 `0x1D00`，修复 `0xC15149DA` 输入锁死，增加实时发送 `%` 进度条，发送完可直接重扫/再发/关闭。
- **加解密提速**（`aa45c64`, `9b4ec58`）：NIST P-256 Solinas `fp_mul`/`fp_inv`（快 60 倍）+ 4-bit Shoup GHASH + CRC32 nibble 查表。
- **关于 `DIRECT-` 与 `YI_M1_` 信号差异**：`DIRECT-` 走 P2P/SoftAP 与 BLE 并发时受信道调度与发射功率配置影响，属正常差异。

## 阶段 3：Wi-Fi OTA 稳定性与提速
- **踩坑**：早期分片写入直接在 HTTP 回调栈上执行 SD I/O，容易栈溢出/报错/重启。
- **根因与修复**（`b2cd3d5`, `ecce31b`, `c6dc01f`）：
  - 零栈 Base64 解码；
  - 将 SD 读写全部投递到 `file_job()` 的 21 KB 工作栈；
  - `1024 B` 分片流式写入 `\M1PLUS.TMP`，整包校验 32-bit 校验和与 `"3-f3"` 后再原子覆盖 `\M1PLUS.BIN`。
- **结果【真机】**：稳定 **26–29 秒**完成 806–814 KB 的 OTA 推送。

## 阶段 4：UVC `YI-M1` 720p/480p 双分辨率实测打通
逐一排查并修复的根因：
1. 插线/访问摄像头就关机：USB 看门狗定时器（`0xC1510E8C..0xC1510E9C`）未清零 → `dev_usb_wd_disarm()` 全清（`184e8f8`）。
2. 无画面：`VS_PROBE/COMMIT` 的 `dwMaxPayloadTransferSize=0` → Hook `0x30B958`/`0x30B988` 修正为 `0x0001FC00`（`8ba02e4`, `2cdab61`）。
3. 枚举/握手死锁：`0x2ED74C` EP0 double-ACK → NOP（`c94424a`）；`0x2ED2C0` HS EP1 含 bit `0x80` 活锁 → 改为 `0xE3801050`（`db55cdc`）。
4. 切分辨率/关流卡死：`640×480` 描述符不匹配及 `0x2EE464` 忙等 → 补齐双帧表与 `g_uvc_streaming` 门控（`0fbfcb8`）。
5. 命名与双分辨率：PID `0x012E -> 0x012F`、字符串描述符改为 `YI-M1`、补丁 `0x85D94C` 与 `0x54B188` 支持 `1280×720@30fps` 与 `640×480@30fps`（`fcffd8a`）。
6. 编码器自愈：切页停编码器后 `dev_diag_tick()` 检测 `MEM32(0xC140E8A8)==0` 自动重拉（`4aefbb4`）。
7. **重要结论**：`0x000EEFF8..0x000EF040` 只硬编码了 `160/320/640/1280` 宽度，`1280×720@30fps` 已是 MJPEG UVC 硬上限。

**【真机】实测**：Windows 识别为 `Camera / YI-M1`，连续 3 轮 `1280×720 → 640×480 → 1280×720` JPEG SOF0 抓帧全过（`tx_ok=60/60, tx_rc=0, wifi=2`）。

## 阶段 5：4 模式非阻塞 USB、清除「USB数据通讯中」与拔线不重启
- **重要教训**：尝试把 `0xC14C76D7` 清零会引发后台任务与 USB 枚举冲突（`VID_0000&PID_0002` 设备描述符请求失败 + CPU1 挂死）；恢复 `0xC14C76D7=1` 后立即稳定（`4564ee5`）。
- **并发串行化**（`b64ee3f`）：所有 `FW_USB_OPEN`/`FW_USB_STOP` 串行化到 `dev_diag_tick()`（`g_uvc_want=1/2/3`），`FW_USB_STOP(8)` 前必 `dly_tsk(50)`。
- **彻底清除「USB数据通讯中」**：
  - `acbea35` / `4aefbb4`：拦截 `0x1862D4`（`0x1D00` 非 Wi-Fi）与 `0x14930C`（`page_switch` 屏蔽 `0x1D01`/`0x1D02`）。
  - `b0827d8`：跳过 Live View `0x129138` / `0x128E38` 直接写 `0x1D02`。
  - `7519af6`：发现按 ○ 退回 Live View（`pid==0`）会绕过 `0x150A80` 直接调用 `0x00150988` 绘制字符串 `0x122`（「USB数据通讯中」），将 `0x150988` 改为 `bx lr` 并把 `0x12A3F8`/`0x12AAC8` 改为无条件分支。
- **彻底封堵 4 条拔线自动重启链**：
  1. `0x000B1CC8`（`usb_unplug_v` 无条件拦截）
  2. `0x0002AD98`（VBUS 断开检查 `0xC14C76D7==1` 重启 → `b #0x2add4`）
  3. `0x000B4C00`（USB 监控任务发 `0x14000002` + `dd744(6)` 重启 → `b #0xb4c38`）
  4. `0x00025C40` / `0x00025C44`（`0x25B1C` 拔线回调置 `0xC14E11BA=1` / `0xC14C7B3D=1` + MCU `0x0F00` 触发 `0x25A18 -> 0xA951C -> 0x10A05C(0)` 硬重启 → 双双 `NOP`）
- **恢复 3.2+ 新界面实时取景与全屏触摸**：
  - `b0827d8`：修复 `0x0267B0`/`0x0267DC` 读 `0xC14C76D7` 屏蔽输入；放行 Wi-Fi 消息 `0x49`（仅拦截 `0x4A`）。
  - `56e7b11` / `8641a02`：抓到 `/status` 中 `tmask=4294967295 (0xFFFFFFFF)`，定位到在 `0x1D00` 插 USB 会触发 `0x0014E198..0x0014E1E4`（同时置 `0xC1514787=1` 关闭作者新界面并锁死全部按键/触摸）。将 `0x14E198` 改为 `b #0x14e3b4` 并在 `ext_tick()` 加 `tmask==0xFFFFFFFF` 兜底清零后，**【真机】**确认插 USB 时触摸、切页、退回新界面取景与拔线不重启全部正常。

## 阶段 6：常驻 Wi-Fi、状态 UI、防撞车与 +8 KB 扩容（`2022588`）
- 全局拦截 `0x001639EC`（`wifi_stop_v`），从 `0x1D00` 退出后保持 `dev_keep_wifi=1`，使取景/回放均不断 Wi-Fi。
- 打开 **安卓互传**（设置/回放/HTTP `/mta`）或 **隔空投送 AirDrop** 前必定调用 `dev_wifi_force_stop()`，避免 SoftAP 撞车。
- 在「连接设置」（`sub=0x48`）底部 Row 5 与「扩展功能」Row 5 同步显示实时 Wi-Fi 状态并支持一键关闭。
- 修复 `dev_usb_ui_hook` 在 `usb_cur` 残留时漏触发 `FW_USB_OPEN` 的同模式热拔插重连问题。
- 清理未使用的 `usb_mode_v`/`dev_usb_override`/`dev_start_uvc_live`，并将 `MTA_ZIP_BUF` 从 `16 KB` 调为 `8 KB`，腾出 **+8 KB** 代码空间（当前剩余 **`7,640 B`**）。

## 阶段 7：荣耀 Magic5（MagicOS）MTA 实机打通与 Live 图录音恢复（`d5392ab`）
- **荣耀 Magic5 / MagicOS MTA 兼容修复（【真机】通过）**：
  - 结合实机 `\MTA.LOG` 与开源 MTA 项目（`nekodrop` / `MTA-rs` / `CatShare` / `HMTA`），发现荣耀 Magic5 广播 `0x3331` + `0x038C`（`brand_id=140`）与 `0x0000` 27B 扫描响应（`"荣耀Magic5"`），且 MagicOS 对 P2P GO Beacon/ProbeResp IE 与 `P2pInfo` 字段校验严格。
  - 在 `mta_ble.c`/`mta_ui.c` 支持荣耀 `0x038C` 与 `0x0000` 解析（界面显示 `HR Magic5`）并解除 `0x9954 STATUS` 110 B 日志截断（按 100 B 分段打印 `STAT[0..]`）。
  - 在 `mta_wifi.c` 重写 54 字 CPU2 Hook 与 119 B 组合 IE 模板，通过 `bcm_iovar("chanspec")` 读取真实运行信道，并补齐 `0x0F` P2P Group ID（MAC + `DIRECT-M1-YIM1`）与 `0x1049` WFA WPS 2.0 Vendor Extension。
  - 在 `mta_proto.c`/`mta_ble.c` 为 `P2pInfo` 补齐 `freq`/`name`/`count` 与基于 MAC 的 16 位小写十六进制 `id`，加入 ECDH 共享密钥首字节非零重试（最多 8 次，匹配 Android `TlsPremasterSecret` 规则）以及 SoftAP 等待期每 8 秒重发 `P2pInfo`（最多 3 次）。
  - **【真机】**荣耀 Magic5 互传验证一次通过。
- **Live 图录音恢复（【真机】通过）**：
  - 定位到增强版此前静音的直接原因：阶段 1 为防内存冲突把 `snd_step`/`snd_zero` 改成了 `bx lr`。
  - 方案：从作者 `RING`（`0x1D203C00..0x1D54E400`）顶部划出 640 KB（`RINGSZ=0x2A8000` 止于 `0x1D4ABC00`），将 `DMA` 迁至 `0x1D4B0000`、`MONO` 迁至 `0x1D4DF000..0x1D54DC00`（与原厂 `MIC CHECK` PCM DMA 同域），通过 `ext_snd_pcm_buf` 调用原厂 `0x00400CE0`。
  - **踩坑记录**：首版只替换了 11 处正地址常量，实机依然无声；全量反汇编 `snd_step` 字面量池后揪出漏改的 2 个负数补码常量 `0x015E00C8`（`-DMA`: `0xFE9EDE00 -> 0xE2B50000`）与 `0x015E00D0`（`DMASZ-DMA`: `0xFEA1CC00 -> 0xE2B7EE00`），此前导致首周期 `hw_pos - DMA > 0x2EDFF` 直接触发 `state=9` 永久禁用录音。补齐全部 14 处重定位后，在 ARM946E-S 仿真器完整跑通 6.5 秒（开机自检 + DMA/MONO 双环回绕 + `snd_range` + `snd_yield` + `snd_zero` 恢复），**【真机】**实测新拍 Live 图声音完全恢复。

## 附录：待办事项
- 按用户要求暂缓：隔空投送（AirDrop）功能修复。

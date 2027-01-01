# 小蚁M1 USB 救砖路线 — 交接包

> 新会话直接说“继续工作”即可：先读本文件，再按“下一步”执行。
> 最后更新：2026-12-25（原工作流 run `<run-id>`；本轮在 Linux 机器上补充：环境现状改为 Linux、事件 0x12 触发方式定位、真机 USB 只读通道实测打通，完整记录见 `_extract/usb_notes/event12.md`；随后汇总写路径完整升级步骤表见 `_extract/usb_notes/upgrade_plan.md`，“下一步”已指向它）

## 一句话状态

SD 卡路线（BOOT 分区 `\BOOTFIRM\FIRMWARE.BIN`）在真机上**已确认失败**，不要再重试。
现在走 BOOT 固件自带的 **USB 升级通道**（`CheckFirm(1)@0x1dcb4` → `TransFirm(1)@0x1dce8`）。
**USB 只读通道已在真机打通**（2026-12-25 实测）：向 EP1 Bulk OUT 整包发 hostcomm 帧即触发事件 `0x12` 进入会话 `0x1ddf4`；两条只读帧（cmd 4/`0x1A` 返回 `Ver-BOOTa\0`、cmd 1/`0x12` 返回 u32 1）都已收到正确应答帧，会话收尾与第二条命令重新触发也已验证（字节见下“事件 0x12 触发方式”与 `event12.md` §3）。
下一步是**写闪存路径**（mode=1 数据帧 → `CheckFirm(1)` → `TransFirm(1)`）：待用户确认不可逆风险，且需要放入官方 `firmware.bin`（3.2-cn，SHA-256 `92b3f1fd…`，见下）。写路径**尚未在真机发送过任何数据帧**。

## 环境现状

| 项 | 状态 |
|---|---|
| 相机 | **已插上，BOOT USB 模式在线**。`lsusb -d 296b:0001` → `Bus 003 Device 004: ID 296b:0001 Xacti Corporation XACTI DSC (for BOOT)`。sysfs `/sys/bus/usb/devices/3-9/`：`bConfigurationValue=1`、`speed=480`、`bNumInterfaces=1`、`bcdDevice=f8b0`；接口 `3-9:1.0` **无内核驱动**（`driver` 为空）；`ep_01` = Bulk OUT `wMaxPacketSize=0200`、`ep_82` = Bulk IN `wMaxPacketSize=0200`。**Linux 下无需绑 WinUSB / Zadig**（那是旧 Windows 机器的做法）；libusb 直接打开设备并 claim 接口 0。 |
| 本机 | Linux；工作区根目录 `<workspace>`。Python 环境在工作区根目录 `.venv`（Python 3.14.10）；`capstone`（pip 元数据 5.0.9，`capstone.__version__` 为上游常量 5.0.7）与 `pyusb 1.3.1` 已装在 `.venv` 里；pyusb 用系统 `libusb-1.0.so.0`（`usb.backend.libusb1.get_backend()` 返回 `_LibUSB`，未装 libusb-package）。 |
| 设备权限 | 本轮实测时**临时 `chmod 0666 /dev/bus/usb/003/004`**（设备节点归属 `root:root`，默认 `0664`，当前用户不在可写组；`sudo -n true` → 需要密码）。udev 规则 `usb_notes/99-xacti-296b.rules` 已写好但**尚未安装**；重插相机后权限会恢复为 `root:root 0664`，届时仍需装规则或再次 `chmod`。 |
| SD 卡 | 2GB FAT16 单主分区，卷标 `M1BOOT`，`BOOTFIRM\FIRMWARE.BIN`（官方 3.2-cn）——SD 路已失败 |
| 官方包 | 原 Windows 路径 `<downloads>\3_恢复官方\firmware.bin`，11,704,832 字节，SHA-256 `92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4`。**不要**用 `1_复制到内存卡\firmware.bin`（3.2-f3，SHA `c3fbfc88…`）。本 Linux 工作区未放官方包（故意不打包，见 README） |

### 设备权限（一条 sudo 命令，需用户自己执行；本轮未装，只临时 chmod 0666）

本轮实测时 `/dev/bus/usb/003/004` 已被 `chmod 0666` 临时放开（`ls -l` → `crw-rw-rw- 1 root root`），所以探测可以直接跑。udev 规则**尚未安装**；相机重新插拔/重新进 BOOT 模式后节点权限会回到默认值，若 `--probe` 报权限错误（退出码 5），再执行下面任一方式（装规则更持久）：

```bash
cd <workspace>
sudo install -m 0644 m1-usb-rescue-portable/_extract/usb_notes/99-xacti-296b.rules /etc/udev/rules.d/99-xacti-296b.rules && sudo udevadm control --reload-rules && sudo udevadm trigger
```

然后重插相机（或重新进 BOOT 模式）。规则内容：`SUBSYSTEM=="usb", ATTR{idVendor}=="296b", ATTR{idProduct}=="0001", MODE="0666"`。装好后 `ls -l /dev/bus/usb/003/004` 应变为 `crw-rw-rw-`。

## 文件位置（工作区 `<workspace>`）

- `_extract/dump/BOOT.BIN` — 512KB，BOOT 分区固件。**被 IPL 原样复制到地址 0 执行，所以文件偏移 == 虚拟地址**；ARM 小端。
- `_extract/disasm0.py` — 带字符串标注的递归反汇编：
  `.venv/bin/python -I m1-usb-rescue-portable/_extract/disasm0.py m1-usb-rescue-portable/_extract/dump/BOOT.BIN 0x1e090 0x1e2c0`
- `_extract/usb_notes/` — 逆向笔记：
  - `usb_desc.md`（描述符/端点；**§4.1/§6 的速度位说法已被本轮更正**，见 `event12.md` §2）
  - `hostcomm.md`（命令协议）
  - `data_path.md`（mode=1 固件数据通道）
  - `host_plan.md`（Windows 上位机方案、INF 骨架、证据索引）
  - `review_independent.md`（独立复核记录）
  - **`event12.md`** — 六视角复核：事件 0x12 触发方式、证据地址、确认/推翻项、未解决问题；**§3 已补 2026-12-25 真机实测记录**（两条只读帧字节、整包发送要求、拆包回 `0x11`、探测脚本修掉的两个 bug）
  - **`upgrade_plan.md`** — **写路径升级步骤表（本轮新增，2026-12-25）**：7 步完整字节（帧 hex/sum16/L/total）、期望应答、碰 RAM 还是闪存、abortIf、BOOT.BIN 证据地址；不可逆起点（第 6 步 `0x03` 末包）、可安全中止节点、未解决问题与需用户确认项。写发送脚本前先读它
  - **`probe_296b_linux.py`** — Linux 版只读探测脚本：`--info` 只读描述符；`--probe` 发第一条只读帧（cmd 4/`0x1A`），加 `--both` 才发第二条（cmd 1/`0x12`）。内置守门只放行 cmd 4/`0x1A` 与 cmd 1/`0x12`，拒绝 cmd 0/3/5。**本轮已修两个 bug 并在真机跑通两条只读帧**：(1) 守门误把 `frame[0]`（帧头 `0x1B`）当命令码导致任何帧都被拒，现读 `frame[4]`/`frame[5]`；(2) `send_frame` 拆成 4+4 两次写，固件回裸 `0x11`，现整帧一次 `dev.write`。详见 `event12.md` §3
  - **`99-xacti-296b.rules`** — udev 规则（已写好，**未安装**）
  - `probe_296b.py` — 原 Windows 版只读探测脚本（保留作参考）
  - `_d_*.txt` / `_r_*.txt` / `findcall.py` / `lindis.py` 是分析员的临时反汇编与脚本，可删
- `_extract/tmp/` — 本轮复核的临时脚本与输出（`xref.py`/`xref2.py`/`mmio4.py`/`reviewer_lin.py` 等），可删
- `_extract/usb_route.dwf.ts` — 原 Windows 轮工作流脚本
- 备注：原 Windows 路径为 `<old-windows-workspace>`，已不再使用。

## 确认状态

| 发现 | 独立复核 | 备注 |
|---|---|---|
| Linux 上位机链路（pyusb + 系统 libusb-1.0，`.venv`） | **真机实测通过**（2026-12-25） | 打开设备、claim 接口 0、EP1 OUT / EP2 IN 收发均通；此前权限退出码 5 的问题已用临时 `chmod 0666` 绕过（见“设备权限”） |
| **事件 0x12 触发方式** | **静态六视角 confirmed + 真机实测确认** | 唯一产生点 `0x22e3c` `0x22f08-0x22f14`；主机向 EP1 OUT 发一个 bulk 包即触发进入 `0x1ddf4`；原先“硬件语义未实测”的最大残余风险已排除。详见 `_extract/usb_notes/event12.md` §0/§1/§3 |
| **主机↔设备帧格式** | **真机实测通过**（两条只读帧） | 主机→设备 `1B 43 <u16 L LE> <payload> <u16 sum16 LE>`，总长 L+6，**必须整包一次写出**（拆包回裸 `0x11`）；设备→主机 `03 <seq> <u16 L LE> <payload> <u16 sum16 LE>`，sum16=payload 逐字节 16 位和。见下与 `event12.md` §3 |
| **会话收尾 / 多次命令** | **真机实测通过** | 读完应答后向 EP `0x01` 发 1 字节 `0x06`；下一条命令作为新的 bulk OUT 包重发即可再次触发 `0x12`（第二条帧 `1B 43 02 00 01 12 13 00` 已收到应答） |
| USB 描述符/端点 | 真机 sysfs 50 字节 raw 与固件一致（本轮再以 `lsusb` 确认 `296b:0001 XACTI DSC (for BOOT)`、High Speed、EP1 OUT `0x01` bulk 512、EP2 IN `0x82` bulk 512、`bNumEndpoints=2`、配置描述符无 EP3） | 旧“512 由 c010f074 bit6 决定”已推翻，见 `event12.md` §2 |
| HOSTCOMM 命令协议 | **只读命令实测通过**（cmd 4/`0x1A`、cmd 1/`0x12`）；写路径（cmd 0/3/5、mode=1 数据帧）**未实测** | 原复核“证据不足”，分析员自评 medium；写闪存序列仍只有静态分析 |
| mode=1 固件数据通道 | 未实测（原复核证据不足） | 分析员自评 medium；数据帧格式见下“升级包序列”，写前必须评估风险 |
| 官方包四段 SUM | **leader 已核对** | MAIN `937552776`、ND1 `299791776`、IPL `5714438`、PTBL `5181`，与头里 `SUM=` 一致；本 Linux 工作区未放官方包 |

## 协议要点（可直接照着写发送脚本）

**端点**（描述符模板 `0x34790` / `0x347bc` / `0x347c4` / `0x347cc`）
- EP1 `0x01` bulk OUT、EP2 `0x82` bulk IN。模板 `wMaxPacketSize=0x0040`(64)；运行时按 MMIO `[0x21000100]` bit6 重写：High Speed（bit6=1）→ **512**（真机 `ep_01`/`ep_82` sysfs 均 `0200`）；其他速度 → 64。（旧笔记“由 `byte[0xC010F074]` bit6 决定、bit6==0 才 512”地址错且写反，已推翻；见 `event12.md` §2）
- EP3 `0x83` interrupt IN 64B / bInterval 100ms，模板存在但**不在配置描述符里**（接口 `bNumEndpoints=2`，真机描述符无 0x83；`0x1e724-0x1e72c` 的 EP3 bInterval 分支需 `bNumEndpoints>=3`，不执行），但 `SET_CONFIGURATION(1)` 仍调 `0x2460c(1)(2)(3)` 在控制器里配置 EP3。主机不要寻址 0x83。
- VID/PID 来自 `0x1e244` 字面量 `0x0001296b`；类/子类/协议 = FF/FF/FF；字符串 `XACTI` / `XACTI DSC (for BOOT)` / `000000000000`（`0x1e23c`/`0x1e248`/`0x1e264`）；`bcdDevice` 真机 `0xf8b0`（来自未初始化栈 `[sp+0x1c]`，非固定版本号）
- 描述符回调 `0x1e798`（GET_DESCRIPTOR），控制分发 `0x22168`；type4/5 直接 stall；类请求（bmRequestType&0x60==0x20）在 BOOT 路径 stall（`c0107b0c=0`，已由 `0xfb90` 清零，不是未初始化）

**帧格式（两条只读帧已在真机实测，字节见下“事件 0x12 触发方式”与 `event12.md` §3）**
- 主机→设备命令帧（`0x1ddf4`/`0x1d7d8`，总长 `L+6`）：
  `[0]=0x1B`、`[1]=0x43`（'C'，强制校验）、`[2..3]`=u16 LE 长度 L、`[4..4+L-1]`=payload、末尾 2 字节 sum16 LE（设备读入但**不校验**，实测按 payload 逐字节 16 位和填写）
  payload：`[0]`=命令码(0..6)、`[1]`=tag/子命令、`[2..]`=数据
  **实测硬要求：整个帧必须一次 `dev.write` 写出。** 拆成「4 字节头 + L+2」两次写，固件回裸字节 `0x11`（命令错误），拿不到应答帧（静态读路径分两次读，不等于主机可以分两次写）
- 设备→主机应答帧（`0x1e290` 发送）：
  `[0]=0x03`、`[1]=seq`、`[2..3]`=u16 LE L、payload、末尾 2 字节 = payload 逐字节 16 位和（命令 5/6 时固定 `FF FF`）；实测两条只读帧 seq 均为 `00`
- 裸单字节语义：设备→主机 `0x06`=ACK、`0x15`=重试、`0x11`=命令错误（未知命令/参数；本轮拆包发送时实测收到）、`0x18`=数据/状态错误；主机→设备 `0x06`/`0x18`=结束会话（`0x1d718`；实测读完应答后必须补发 `0x06`）、`0x1B`=同一会话内续帧（会沿用旧 `buf[2..3]` 长度，风险见 `hostcomm.md` §9 疑点 2）。旧笔记里“主机→设备 `0x00`/`0xFF`=轮询”**没有固件依据，不要发**；也不要先发任何 vendor 控制请求
- **读完应答后必须补发 1 字节 `0x06` 结束会话**（`0x1d718`）；实测下一条命令要作为**新的 bulk OUT 包**重新触发一次 `0x12`（自动重发新帧可通，不要靠 1 字节 `0x1B` 续帧）

**命令表**
- `0x00` SET 参数：tag `0x20` → 写 `[0xC0107B44]`；成功回裸 `0x06`（handler `0x1d8b0` 还会把 `buf[5]` 送 `0x29e1c` 校验、`buf[6..9]` 拼成 u32）
- `0x01` GET 参数：tag `0x02`→`0xFFFFFFFF`、`0x10`→0、`0x12`→1、`0x20`→`[0xC0107B44]`、其余 `0x11`
- `0x02` / `0x05` 无操作（`0x05` 置 `[0xC01084E4]=1`）
- `0x03` 数据/子命令：`0x16` 只拷 ≤0x20 字节到栈（无持久效果）；`0x1D` 在魔数匹配时重置/追加到 `0x45545000` 缓冲
- `0x04` / `0x06` 查询：`0x1A` → 应答 `"Ver-BOOTa\0"`

**升级包序列（mode=1，完全不读文件，字节追加到 RAM `0x4554500C`）**
1. 解锁包：cmd `0x00`、tag `0x20`、u32 LE `0x0FEDBEBE`（字节 `BE BE ED 0F`）→ 写 `[0xC0107B44]`
2. 首包：`0x1B 0x43`，`[2..3]`=sl，`[4]`=cmd 3 或 5，`[5]`=子命令 `0x1D`，数据从 `packet+6` 起 `sl-2` 字节；设备回 ACK 并把期望序号 `[0xC01084E6]` 置 0
3. 续包：`[0]=0x02`、`[1]=seq`（必须等于 `[0xC01084E6]`，从 0 起每包 +1）、`[2..3]`=sl、数据从 `packet+4` 起 sl 字节；单包上限 `sl ≤ 0x8000`（32768）；追加后回 ACK
4. 末包：`[0]=0x03`、`[1]=seq`、`[2..3]`=sl、数据同上；不单独回 ACK
5. 末包处理完（sub=`0x1D` 且魔数匹配）→ 置 `[0xC01084E7]=1` → `CheckFirm(1)` → `TransFirm(1)`

**写闪存前的校验（CheckFirm(1)@0xd4e4 / TransFirmTagCheck@0xc0fc）**
- `0x12278` 必须返回 0（缓冲不能是 IPL 镜像：查 `0x49525640`、`EV9X`、`PURENAND`）
- 头以 `LENGTH=` 开头；`C59Y1` 命中且偏移 <0x40（从 `header+0xa` 起找）；机型令牌 == `C59Y1`
- 逐段 LENGTH / SUM（32 位字节和）校验
- 头里**没有** `LOADADDRESS=` → 命令 `0x69`（写 MAIN）；有则 `0x66`（写 BOOT）
- 写记录时（`FirmCombineDataTransfer@0xbe00`）：PTBL(id 0xa) 走 `0x2083` 校验 / `0x2082` 写；id 0 → `0xe284` 写；id 2 跳过；**NDATA/ND1/NDAT2/ND2/IPL 返回 1 不写**
- 写序（`0xccec`）：先写开头 12 扇区（0x1800 字节）`0xFF`，再写尾部，最后写开头；每块 ≤8 扇区并读回逐字比对

**官方 3.2-cn 包对得上**：四段偏移 `0x0 / 0x707900 / 0xB08800 / 0xB28900`，总长 `0xB29A00`；头 `LENGTH=7370752 C59Y1 VER=M1CN DVR=Ver1.42 SUM=937552776 ND1 IPL PTBL`。

## 事件 0x12 触发方式（静态复核 + 2026-12-25 真机实测确认，完整记录见 `_extract/usb_notes/event12.md`）

**结论（已实测确认）**：事件 `0x12` 不是按键/定时器/软件事件队列/控制请求产生的，而是 USB 状态轮询 `0x22e3c` 在 `0x22f08-0x22f14` 读硬件寄存器 `0x21000148` 低 8 位非零时返回的（`ldr r0,[r5,#0x28]` / `tst r0,#0xff` / `movne r0,#0x12`，r5=0x21000120；raw words `e5950028 / e31000ff / 13a00012`）。`0x21000148` 在 BOOT.BIN 中只读不写（4 个读点 `0x23c8c`/`0x23ce0`/`0x24344`/`0x24374`；字面量仅 `0x243bc`），由硬件在端点传输完成时置位；`0x23c7c`/`0x23ccc` 用同一寄存器的 bit(2*hw)/bit(2*hw+1) 轮询端点完成，EP1 默认映射 hw=0（表 `0x35654` entry1={1,0,0}）。**实测触发链**：主机往 EP1 OUT 发一个 bulk 包 → OUT 完成置位 `0x21000148` 低字节 → `0x22e3c` 在 `0x22f08-0x22f14` 返回 `0x12` → `0x1e1b8 bl 0x1ddf4` 进入 hostcomm 会话。`0x1ddf4` 全二进制唯一调用者是 `0x1e1b8`（只有事件 `0x12` 分支）。`0x1e090(3)` 唯一调用者是 `0xb61c` 的物理按键组合（combo=0x21 + data[4]&0x80 + data[5]==0x54，打印 `CALL HOSTCOMM(HST_USB)`），主机无法远程重入模式，只能在当前已枚举的会话内工作。软件事件队列 `c0107b18` 恒空（唯一能置 state=1 的 key 0x1d 在所有 `0x1ea5c` 调用点中从未传入）；0x11 无生产者；0x1f 来自 SET_FEATURE 且落到未实现的 key 3（返回 -1，无操作）；任何控制请求（标准/类/vendor 0xB0）都不写队列也不写 `0x21000148`。

**procedure（已按此在真机跑通）**
1. 只读确认配置状态：`lsusb -d 296b:0001` → `Bus 003 Device 004: ID 296b:0001 Xacti Corporation XACTI DSC (for BOOT)`；`/sys/bus/usb/devices/3-9/` 下 `bConfigurationValue=1`、`speed=480`、`bNumInterfaces=1`，接口 `3-9:1.0` 的 `driver` 为空（无内核驱动），`ep_01`=OUT Bulk `wMaxPacketSize=0200`、`ep_82`=IN Bulk `wMaxPacketSize=0200`；配置描述符 `bNumEndpoints=2`、**没有 EP3**。若设备尚未配置（或 libusb 打开时显示未配置），先下发标准控制请求 SET_CONFIGURATION(1)（libusb `set_configuration(1)`，或 `bmRequestType=00 / bRequest=09 / wValue=0001 / wIndex=0000 / wLength=0000`）：固件 `0x230f4` 的 wValue≠0 分支 `0x2314c-0x23160` 会依次调 `0x2460c(1)(2)(3)` 配置 logical EP1–3。
2. 打开设备并 claim 接口 0（无内核驱动绑定，无需 detach）。不要发 class 控制请求（BOOT 路径 `c0107b0c=0` → stall），也不要依赖 vendor 请求（仅 bRequest `0xB0` 被接受，但 `0x22258` 是 `bx lr` 空操作）。
3. 向 Bulk OUT 端点 `0x01` **整包一次写出**只读探测帧 `1B 43 02 00 04 1A 1E 00`（8 字节）。该 OUT 包完成即令硬件置位 `0x21000148` 的低字节（EP1→hw0→bit0/1）；事件循环 `0x1e1cc` 的下一轮 `0x1ea5c(3,1)` 经 `0x2247c`(key 1→`0x224d4`)→`0x2231c`(队列恒空→`0x10`)→`0x22db8`→`0x22e3c`，在 `0x22f08` `ldr r0,[r5,#0x28]`(0x21000148) / `0x22f0c` `tst r0,#0xff` / `0x22f10` `movne r0,#0x12` 返回 `0x12`；`0x1e1e0`/`0x1e1e4` 跳到 `0x1e1a8`：`0x1ea5c(3,0xe,0)`→`0x23028`→`0x24530(1,1)` 使能 EP1，随后 `0x1e1b8` `bl 0x1ddf4`（全二进制唯一调用者）；`0x1ddf4` 在 `0x1de30-0x1de3c` 从 EP1 读 4 字节头，再在 `0x1df74-0x1df80` 读余下 4 字节。**不要拆成两次 bulk 写**（实测固件回裸 `0x11`）。不要先发 `0x00`/`0xFF` 之类的轮询字节或任何 vendor 控制请求：固件没有任何“控制请求→0x12”的路径，`0x12` 仅在 `0x22f10` 由 `[0x21000148]&0xff` 产生。
4. 读 Bulk IN 端点 `0x82`：对上述探测帧**实测收到** 16 字节 `03 00 0A 00 56 65 72 2D 42 4F 4F 54 61 00 EF 02`（seq 0，len 0x000A，payload `Ver-BOOTa\0`，sum16=0x02EF）。
5. 会话收尾：向 EP `0x01` 发 1 字节 `06`（或 `18`）。裸 ACK/命令返回后 state=0 → `0x1e008` `popeq` 直接退出 `0x1ddf4`，随后 `0x1e1c8` 清 `0x21000138`；**实测**：下一条命令必须作为**新的 bulk OUT 包**重新发一次（自动再次触发 `0x12`），第二条帧 `1B 43 02 00 01 12 13 00` 这样发已收到正确应答。应答后也可发 1 字节 `0x1B` 留在同一 `0x12` 会话，但新帧长度会沿用缓冲区里旧 `buf[2..3]`，风险较高，建议退出后重发完整帧。

**bytes（两条只读帧与收尾字节均已真机实测；SET_CONFIGURATION 仅未配置时需要，未实测）**
- 可选 SET_CONFIGURATION(1)（仅未配置时需要）：`bmRequestType=00, bRequest=09, wValue=0001, wIndex=0000, wLength=0000`。
- EP `0x01` Bulk OUT 只读帧 1（cmd 4 / sub `0x1A`）：发 `1B 43 02 00 04 1A 1E 00`（8 字节，**整包一次写出**）→ 收 `03 00 0A 00 56 65 72 2D 42 4F 4F 54 61 00 EF 02`（16 字节，payload `Ver-BOOTa\0`，sum16 `0x02EF`）。
- EP `0x01` Bulk OUT 只读帧 2（cmd 1 / tag `0x12`）：发 `1B 43 02 00 01 12 13 00`（8 字节，整包一次写出）→ 收 `03 00 04 00 01 00 00 00 01 00`（10 字节，payload u32 LE = 1，sum16 `0x0001`）。
- 每条应答读完后、下一条帧之前：向 EP `0x01` 发 `06`（1 字节；亦可用 `18`）。
- 探测脚本：`.venv/bin/python -I m1-usb-rescue-portable/_extract/usb_notes/probe_296b_linux.py --probe`（默认只发第一条；`--both` 才发第二条）。两条帧均已跑通。

**关键约束**：首包必须 ≥4 字节——`0x1de5c` `cmp r0,#4; popne` 对 <4 字节及 0 长包静默退出且无应答；只读探测只限 cmd 4/sub `0x1A` 或 cmd 1/tag `0x12`，绝不把 cmd 0（写 `0x0FEDBEBE`）/cmd 3/5（数据帧→CheckFirm/TransFirm 写 flash）当探测。

**confidence**：`high`（触发链静态证据 high，且 2026-12-25 真机两条只读帧实测通过：EP1 OUT 单包即可触发 `0x12`、进入 `0x1ddf4`、应答帧格式、`0x06` 收尾、下一包重新触发全部验证；`0x21000148` 位的自动清零时机等寄存器细节不必再关心）。写路径（cmd 0/3/5、mode=1 数据帧）仍**未在真机验证**。

**probeReady**：已执行完成（只读探测通过）。下一步是写闪存路径，见下“下一步”。

## 下一步（Linux，按顺序）

只读通道已打通（2026-12-25 实测），后续只剩**写闪存路径**，按以下顺序推进。
**升级步骤的完整字节级步骤表（每步的字节、期望应答、碰 RAM 还是闪存、abortIf、证据地址；不可逆起点、可安全中止节点、未解决问题）见 `_extract/usb_notes/upgrade_plan.md`**——写发送脚本时以它为唯一准绳（其中很多细节已更正本文件较早的静态笔记，例如 cmd 5 等价于 cmd 3、解锁/首包/数据 ACK 后不要补发 `0x06`、`0x15` 只在同一帧最多重试 6 次）。
**发固件包前需要用户明确接受变砖风险 + 提供官方 `firmware.bin`（11,704,832 字节，SHA-256 `92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4`）；两者未同时满足前，不得发第 2 步（解锁帧）及之后任何帧。**

1. **确认设备权限仍可用**：本轮是临时 `chmod 0666 /dev/bus/usb/003/004` 放开的，udev 规则 `99-xacti-296b.rules` **未安装**。若重插过相机或 `--probe` 报权限错误（退出码 5），先照上“设备权限”装规则（需用户执行 sudo）或再 `chmod 0666`。重跑一条只读帧做健康检查：`.venv/bin/python -I m1-usb-rescue-portable/_extract/usb_notes/probe_296b_linux.py --probe` 应输出 `RESULT: OK`（收 `03 00 0A 00 Ver-BOOTa\0 EF 02`），说明固件仍在线且可会话（注意：写闪存路径下一步不需要改 probe 脚本的只读守门来“试写”，应先写独立的发送脚本，或经用户明确同意后再扩展）。
2. **准备官方 `firmware.bin`**：本 Linux 工作区故意未放官方包。需要从原 Windows 路径 `<downloads>\3_恢复官方\firmware.bin` 拷贝到工作区（11,704,832 字节，SHA-256 必须等于 `92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4`；**不要**用 `1_复制到内存卡\firmware.bin` 3.2-f3）。拷贝后先校验大小与 SHA-256，再解析四段（头 `LENGTH=7370752 C59Y1 VER=M1CN DVR=Ver1.42 SUM=937552776 ND1 IPL PTBL`，段偏移 `0x0 / 0x707900 / 0xB08800 / 0xB28900`，总长 `0xB29A00`）。注：`upgrade_plan.md` 记录本轮已在 `official_3.2-cn/firmware.bin` 找到并只读核对过同大小/同 SHA-256 的包，但按 README 约定官方包不放进工作区，需用户确认这就是要刷的包。
3. **用户明确确认风险后才写**：写闪存**不可逆**（见“风险”与 `upgrade_plan.md`“不可逆起点”）；**发固件包前需要用户明确接受变砖风险**（mode=1 写 MAIN、中断即砖、写后死循环不自动重启），再发任何 cmd 0 / cmd 3 / cmd 5 帧。在没有用户确认前，只做只读检查与发送脚本准备。`upgrade_plan.md` 还列出建议先做的无写盘演练（只发第 1–5 步、不发第 6 步 `0x03`），是否采用由用户决定。
4. **编写写闪存发送脚本**（尚未编写；真机至今只发过两条只读帧与 `0x06`，未发过任何写路径帧）：**以 `_extract/usb_notes/upgrade_plan.md` 的逐步表为准**；下面“升级包序列”只是概要，细节冲突时用 `upgrade_plan.md`：
   - 每条命令/首包都是一个新的 Bulk OUT 包（读完应答后发 1 字节 `0x06` 收尾，下一条重新触发 `0x12`）；首包**整包一次写出**（拆包实测回 `0x11`）。
   - 解锁帧：cmd `0x00`/tag `0x20`/u32 LE `0x0FEDBEBE`；确认 ACK 后再继续。
   - 数据帧：首包按上面“升级包序列”第 2 步（`1B 43`，`[2..3]`=sl，`[4]`=cmd 3 或 5，`[5]`=子命令 `0x1D`，数据从 `packet+6` 起 `sl-2` 字节），续包 `02 <seq> <sl> <data...>`，末包 `03 <seq> <sl> <data...>`，`sl ≤ 0x8000`；`seq` 从 0 递增，必须与设备 ACK 同步。
   - 发完末包后设备走 `CheckFirm(1)` → `TransFirm(1)`，**不会自己重启**（进死循环），需要手动断电再开机验证。
   - 建议全程用 `usbmon` 抓 bus 3（`sudo tcpdump -i usbmon3 -w ...`）留证据，并在每步失败时立即停，绝不在状态不明时重发写命令。
5. **失败处理**：任何一步回裸 `0x11`/`0x18`/`0x15` 或超时，先停下分析（检查是否整包发送、seq 是否同步、是否未先 `0x06` 收尾、是否读到了旧包），不要盲目重试写路径；写路径的静态分析仍是 medium 置信度（三份分析原复核都是“证据不足”），**不要因为只读通道通了就把写路径当成已验证**。
6. **验证**：手动断电再开机；若仍未启动，记录现象（BOOT 无屏幕输出，无法看日志），再决定是否重试或走其他路线。

（旧记录：SD 路线已失败，不再重试；任何情况下都不再走 SD 卡 `BOOTFIRM\FIRMWARE.BIN`。）

## 风险

- 写闪存**不可逆**：mode=1 写 MAIN 时先写开头 12 扇区 `0xFF`，中断即砖；`TransFirm` 写完进死循环、**不会自己重启**（SD/USB 都一样），要手动断电再开机验证。
- 写路径（cmd 0/3/5、mode=1 数据帧、CheckFirm/TransFirm 写 flash）**尚未在真机验证**：三份分析（描述符 / 协议 / 数据通道）独立复核都是“证据不足”，只读命令通过不代表写路径正确。**先得到用户明确的不可逆风险确认，且放好官方 `firmware.bin`，再考虑发写命令。**
- 帧必须整包一次写出：拆成「4 字节头 + L+2」两次写实测会回裸 `0x11`（命令错误），拿不到应答帧；写路径的每个 bulk 包都要遵守。
- 裸单字节 `0x11` = 命令错误（未知命令/参数），`0x18` = 数据/状态错误，`0x15` = 重试；收到任一错误立即停止，不要改发其他写命令。不要发 class 控制请求（stall）、不要发 vendor `0xB0`（空操作）、不要先发 `0x00`/`0xFF` 轮询字节。
- udev 规则**尚未安装**，当前是临时 `chmod 0666`；重插相机后权限恢复，需重装规则或再次 `chmod`；probe 本身用当前用户跑，不要用 sudo 跑 probe。
- 事件 0x12 触发链已实测确认（EP1 OUT 一个 bulk 包即触发），但 `0x22e3c` 在到 `0x22f08` 前会被 `[0x2100014c]` bit1/2（返回 `0x30`/`0x31`）与 `[0x21000144]` bit0（EP0 控制→`0x220f0`）抢占，枚举结束后一般空闲。
- BOOT 阶段**没有屏幕输出**；写完后要手动断电再开机验证。
- SD 路为什么失败仍无定论（可能缺真机反馈），已放弃。

## SD 路线失败记录（备查）

两张卡都试过：64GB FAT32、2GB 卡重做成 FAT16 单主分区；文件哈希正确；拔掉 USB；电源 ON + 按住 ▷ 和 ○ 装电池、保持 1–2 秒；等 1 分钟后手动断电重启。都没成功，且 BOOT 无屏幕输出、日志未接出，无法定位卡在 `MEDIA_Detect` / `init_SETUP` / `CheckFirm` / `TransFirm` 哪一步。（本轮复核确认 BOOT 找的文件名就是 8.3 名 `BOOTFIRM\FIRMWARE.BIN`，见 `event12.md`。）

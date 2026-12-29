# Windows 11 上位机最小可行方案：与 USB\VID_296B&PID_0001（FF/FF/FF，Code 28）通信

依据：`_extract/dump/BOOT.BIN`（文件偏移 == 虚拟地址，ARM 小端）+ 本次会话在主机上实际运行的只读查询命令。
未修改 BOOT.BIN；未安装任何驱动 / Python 包 / 系统设置。配套脚本骨架：`_extract/usb_notes/probe_296b.py`（仅做过语法编译，未实际运行）。

---

## 0. 结论速览

| 问题 | 结论 | 依据 |
|---|---|---|
| 用什么驱动 | **WinUSB**（in-box `winusb.sys`，USBDevice 类 `{88BAE032-5A81-49f0-BC3D-A4FF138216D6}`），通过一个引用 `winusb.inf` 的 INF 绑定到 `USB\VID_296B&PID_0001` | 设备是厂商自定义类 FF/FF/FF 且固件**没有** MS OS 描述符（BOOT.BIN 中搜不到 `MSFT`），Windows 不会自动绑 WinUSB；本机 `C:\Windows\INF\winusb.inf` 只匹配 `USB\MS_COMP_WINUSB` / `BILLBOARD` / `ADB` / `VMREDIR`，不匹配本设备 |
| 最快的落地方式 | **Zadig（libwdi）→ WinUSB**（单 exe，自动生成 INF + 自签 catalog，弹 UAC）；备选：自写 INF + 自签 catalog + `pnputil /add-driver ... /install`（需要 Windows SDK 的 `Inf2Cat`/`signtool`，本机未装） | 本机只找到 `certutil.exe`，没有 `signtool.exe`/`inf2cat.exe`（`where` 输出）；libwdi FAQ 说明其自签证书会装进 Root + Trusted Publisher |
| 用什么库 | **Python 3.12 + pyusb 1.3.1 + libusb-package 1.0.30.1**（纯用户态，自带 `libusb-1.0.dll`，无需单独装 libusb） | `python -m pip index versions pyusb` → 1.3.1；`... libusb-package` → 1.0.30.1（PyPI 可达；**未安装、未实测**） |
| 必须管理员吗 | **装驱动阶段必须**（UAC 提权：Zadig 自己弹 UAC；`pnputil` 要在"以管理员身份运行"的终端；设备管理器装驱动同样要提权）。**装好后跑 Python 探测一般不需要管理员**（WinUSB 默认安全描述符允许普通用户；本机 winusb.inf 只对 VMREDIR 额外加了限制性 Security，可反证默认是宽松的）。当前会话不是管理员（`net session` → NOT_ADMIN） | `net session` 输出 NOT_ADMIN；微软 pnputil 文档："To run PnPUtil, open a command prompt window (Run as Administrator)" |
| 端点 | **EP 0x01 OUT bulk** 发命令；**EP 0x82 IN bulk** 收应答；wMaxPacketSize 运行时可能是 64 或 512（按速度分支，以实际读到的配置描述符为准）。EP 0x83 IN interrupt 只存在于固件端点数组里，**不在**配置描述符内 | 配置描述符 `09 02 20 00 01 01 00 c0 01` + 接口 `09 04 00 00 02 ff ff ff 00` + `07 05 01 02 40 00 00` + `07 05 82 02 40 00 00`（0x347a4、0x347bc、0x347c3；0x1e634-0x1e784 只拷 bNumEndpoints=2 个端点） |
| 协议最小验证 | 只读探测：`1B 43 02 00 04 1A 1E 00` → 期望 16 字节应答 `03 00 0A 00 56 65 72 2D 42 4F 4F 54 61 00 EF 02`（`"Ver-BOOTa\0"`）；或 `1B 43 02 00 01 12 13 00` → 期望 10 字节 `03 00 04 00 01 00 00 00 01 00`；收到后发 1 字节 `06` 结束会话 | 命令分发 0x1d7d8（跳表 0x1d8a0）；cmd 4 → 0x1dd68 → 0x29e90（0x29ebc-0x29ee0 写 `"Ver-BOOTa"`）；cmd 1 → 0x1d8fc → 0x29e40（0x29e40-0x29e8c）；应答组帧 0x1d638；会话事件 0x1d718 |
| 最大风险 | 子命令 0（写魔数 `0x0FEDBEBE`）、子命令 3/5（cmd 0x1D 数据）和 0x02/0x03 数据帧会走到 **CheckFirm(1)@0xd4e4 → TransFirm(1)@0xce7c 写闪存**（0x1dcb0-0x1dce8）。没准备好完整合法固件（`LENGTH=`/`C59Y1`/`SUM=`/子记录）前**绝不要发**。探测只用 cmd 4 / cmd 1（只读） | 0x1dc68-0x1dce8；0x29ee8（0x29f04-0x29f48）；0xd700-0xd93c；0xce7c-0xd030 |

---

## 1. 当前主机实测状态（本次会话实际运行，只读）

- 系统：`cmd /c ver` → `Microsoft Windows [版本 10.0.26300.10251]`；PowerShell `Win32_OperatingSystem.Caption` → `Microsoft Windows 11 专业版`。
- 权限：`net session` 返回非 0 → **NOT_ADMIN**。
- Python：`python --version` → 3.12.10；`capstone 5.0.7`（pip list 显示 5.0.9）；pip list 中**没有** `pyusb` / `libusb1` / `pywinusb`。
- **设备其实现在在线**（与任务描述"相机现在没有连接（设备管理器里已没有该设备）"**不一致**）：
  - `powershell -NoProfile -Command "Get-PnpDevice -PresentOnly | ? InstanceId -like '*VID_296B*' | fl Status,Class,FriendlyName,InstanceId,Problem"`
    → `Status: Error`，`Class:`（空），`FriendlyName: XACTI DSC (for BOOT)`，`InstanceId: USB\VID_296B&PID_0001\000000000000`，`Problem: CM_PROB_FAILED_INSTALL`（Code 28），`Present: True`。
  - `MSYS_NO_PATHCONV=1 pnputil /enum-devices /connected /deviceid "USB\VID_296B&PID_0001" /deviceids /drivers /stack`
    → 状态 `问题`，问题代码 `28 (0x1C) [CM_PROB_FAILED_INSTALL]`，问题状态 `0xC0000490`；
    硬件 ID：`USB\VID_296B&PID_0001&REV_?8;0`、`USB\VID_296B&PID_0001`；
    兼容 ID：`USB\COMPAT_VID_296B&Class_FF&SubClass_FF&Prot_FF`、`USB\COMPAT_VID_296B&Class_FF&SubClass_FF`、`USB\COMPAT_VID_296B&Class_FF`、`USB\Class_FF&SubClass_FF&Prot_FF`、`USB\Class_FF&SubClass_FF`、`USB\Class_FF`；
    堆栈：`hrdevmon`、`ACPI`、`USBHUB3`；无 Service/DriverInfPath（未绑任何驱动）。
  - 其它属性：`Parent = USB\ROOT_HUB30\7&3898d510&0&0`，`LocationInfo = Port_#0008.Hub_#0005`，`BusReportedDeviceDesc = XACTI DSC (for BOOT)`，`InstallState = 2`。
- 说明：设备管理器里它应在"其他设备/未知设备"下（Class 为空），而不是"通用串行总线设备"或"通用串行总线控制器"；Windows 已成功读到设备描述符和 iProduct 字符串（`BusReportedDeviceDesc` 即 `XACTI DSC (for BOOT)`），说明控制传输/枚举是正常的，只差功能驱动。
- 本机驱动现状：`C:\Windows\INF\winusb.inf` 存在（UTF-16，DriverVer 10.0.26100.10248），`C:\Windows\System32\drivers\winusb.sys`、`C:\Windows\System32\winusb.dll` 存在；`winusb.inf` 的 Models 只有 `USB\MS_COMP_WINUSB`、`USB\MS_COMP_BILLBOARD`、`USB\MS_COMP_ADB`、`USB\MS_COMP_VMREDIR` 四行 → **无法直接"从列表选 WinUsb Device"自动匹配**（除非走微软文档里的手动选类流程，见 §3 方案 C）。
- 本机没有 `signtool.exe` / `inf2cat.exe`（Windows SDK 未装），只有 `certutil.exe`。
- PyPI 可达性（只查询未安装）：`python -m pip index versions pyusb` → `pyusb (1.3.1)`；`libusb-package` → `1.0.30.1`；`libusb1` → `3.4.0`。

---

## 2. 设备侧关键事实（偏移 == BOOT.BIN 文件偏移）

### 2.1 身份与枚举
- 设备描述符模板 `0x34790-0x347a1`：`12 01 00 02 FF FF FF 40 6B 29 FE FF 00 01 01 02 03 01`（模板 PID=0xFFFE，bcdDevice=0x0100）。
- 运行时覆盖：`0x1e11c-0x1e124` 把字面量 `0x1e244 = 0x0001296B` 写到 `[sp+0x18]` → VID=0x296B、PID=0x0001；`0x1e400-0x1e448` 写到 `0xc0035e2c/2e/30`；`0x1e530-0x1e558` 再补丁到运行描述符 `0xc010eea8` 的 +8/+0xa/+0xc。
- **bcdDevice 是未初始化的栈垃圾**：`0x1e090` 只写 `[sp+0x18..0x1b]`，`[sp+0x1c..0x1d]` 从未赋值，`0x1e43c-0x1e448` 把 `[r4+4]=[sp+0x1c]` 当 bcdDevice 写入。主机实测硬件 ID 为 `USB\VID_296B&PID_0001&REV_?8;0`（含字面 `?`），印证了这一点。**INF 必须匹配 `USB\VID_296B&PID_0001`，不能匹配带 REV 的完整硬件 ID**（该 REV 每次上电可能不同）。
- 字符串：`0x1e23c 'XACTI'`（iManufacturer=1）、`0x1e248 'XACTI DSC (for BOOT)'`（iProduct=2）、`0x1e264 '000000000000'`（iSerial=3）；`0x1e118-0x1e148` 写入栈结构，`0x1e400` 调 `0x1e358`/`0x1e3c4` 生成 UTF-16 字符串描述符到 `0xc01076f0/74/f8`。
- 配置/接口/端点：配置 `09 02 20 00 01 01 00 C0 01`（wTotalLength=0x20=32，1 接口，自供电，bMaxPower=1）；接口 `09 04 00 00 02 FF FF FF 00`（bInterfaceNumber=0，bNumEndpoints=2，FF/FF/FF）；端点 `07 05 01 02 40 00 00`（0x01 OUT bulk）与 `07 05 82 02 40 00 00`（0x82 IN bulk）。模板在 `0x347a4`/`0x347bc`/`0x347c3`，运行结构在 `0xc010ee80` 区（`0x1e918-0x1e9d4` 构建）。
- EP 0x83（`07 05 83 03 40 00 64`，IN interrupt 64B/100ms，`0x347ca`）被拷进端点数组 `0xc010eea0`，但 `0x1e634-0x1e784` 只按 `bNumEndpoints=2` 拷前两个，**配置描述符里没有 0x83**，主机无法用它。
- 运行时 wMaxPacketSize 由 `0x1e6fc-0x1e720` 按速度重写：`r8==1` → 0x0200(512)，`r8==0` → 0x0040(64)；`r8` 来自 `0x1e6a8-0x1e6b0`（`0x1ea5c(3,0x2e)` → `0x22bc0` 读 `[0xc010f074]` bit6）。设备挂在 `ROOT_HUB30` 上，实际是 64 还是 512 需装好驱动后用 pyusb 读配置描述符确认（本探测帧只有 8 字节，不受影响）。
- 无 MS OS 描述符：对 BOOT.BIN 全文做 `re.finditer(b'MSFT', ...)` → `[]`；因此不能靠固件声明 `WINUSB` 兼容 ID 自动装驱动。

### 2.2 模式入口（何时会枚举成 296B:0001）
- `0xb5a8` 解析 HOSTCOMM 消息：`r0 = (byte[2]<<4)|byte[3]`（`0xb5b4-0xb5bc`）；`0x11` = Power Up Event（`0xb5c0`），`0x21` = Key Event（`0xb5c8`，`0x21-0x11=0x10`）。
- 进 USB 模式：`0xb5e0`/`0xb6cc` 检查 `flags & 0x80`，`0xb604-0xb60c` 检查 `data[0]==0x54('T')` → `0xb610` 打印 `CALL HOSTCOMM(HST_USB)` → `0xb618-0xb61c` `r0=3; bl 0x1e090`。
- 另有 `no card. goto USB-mode.`（0xb7d8）/ `init err. goto USB-mode.`（0xb810）文案（`0xb658`/`0xb67c`），之后同样要求 `flags&0x80` 且 `'T'` 才进 0x1e090。
- 主机侧无法凭 USB 命令强制进入该模式；设备现在**已经**在这个模式里（见 §1），不要随意拔线/断电。

### 2.3 命令通道（与 `hostcomm.md`、`data_path.md` 一致）
- 主机→设备命令帧（总长 `L+6`）：`[0]=0x1B`，`[1]=0x43`，`[2..3]=L`（u16 LE，payload 长度），`[4..4+L-1]=payload`（`payload[0]`=命令码 cmd，`payload[1]`=参数，`payload[2..]`=数据），末尾 2 字节为 16 位和（固件读入但不校验：`0x1ddf4` 按 `L+2` 读 `buf+4`，`0x1d7d8` 只解析到 `buf+4+L-1`）。
  - 证据：`0x1ddf4` 先读 4 字节（0x1de30-0x1de3c）；`0x1e014-0x1e020` 要求 `buf[0]==0x1B`；`0x1de88-0x1de9c` `r5=(buf[2]+2)+(buf[3]<<8)`，上限 0x8002；`0x1df60-0x1df94` 读满 `r5` 并比对；`0x1d874-0x1d880` 要求 `buf[0]==0x1B && buf[1]==0x43`；`0x1d884-0x1d890` 按 `buf[4]` 查跳表 `0x1d8a0`。
- 设备→主机应答帧（`0x1d638`，总长 `L+6`）：`[0]=0x03`，`[1]=seq`（`[0xc01084e3]`，命令入口清 0、每帧 +1），`[2..3]=L`，`[4..4+L-1]=payload`，末尾 2 字节 = payload 逐字节 16 位和（cmd 5/6 时为 `FF FF`）。`0x1e290` 发送后调 `0x1d718` **等主机 1 字节事件**。
- 裸字节：设备→主机 `06`=ACK/成功、`15`=重试/失败、`11`=命令错、`18`=数据/状态错；主机→设备在应答后发 `06` 或 `18` 结束本次会话（`0x1d76c-0x1d79c`），发 `1B` 表示开始新帧（`0x1e064-0x1e088`）。会话中主机发 `00`/`FF` 打头的 4 字节 → 设备回 `15`（`0x1de64-0x1de80`）。
- 会话生命周期：`0x1e090` 事件循环在收到事件 **0x12** 时才 `bl 0x1ddf4`（`0x1e1e0-0x1e1b8`）；`0x1ddf4` 在命令返回 6 且状态字为 0 时直接返回（`0x1dfd0-0x1e010`）。**事件 0x12 的主机侧触发方式未在 BOOT.BIN 中定位**（`hostcomm.md` §9 疑点 3；本次对 0x1d000-0x26000 做 `mov rX,#0x12` 线性扫描只命中 `0x1d96c` 的 `mov r0,#0x11`，未找到 0x12 的直接发送点）→ 见 §6 验证注意。
- 只读命令：
  - cmd 4（或 6）`payload=[04 1A]` → `0x1dd68` → `0x29e90` 把 `"Ver-BOOTa\0"` 写到 `0xc01084f0`，应答帧 `03 seq 0A 00 "Ver-BOOTa\0" EF 02`（16 字节）。
  - cmd 1 `payload=[01 12]` → `0x1d8fc` → `0x29e40`：tag `0x12`→1（tag `0x10`→0，tag `0x02`→0xFFFFFFFF，tag `0x20`→`[0xc0107b44]`）→ 应答帧 `03 seq 04 00 01 00 00 00 01 00`（10 字节）。
  - 以上都不写任何状态；只有 cmd 0（tag 0x20 写魔数）、cmd 3/5（cmd 0x1D 数据）会进入固件更新路径。
- 写闪存路径（**仅供风险说明，不在本次探测范围**）：cmd 0 `payload=[00 20 BE BE ED 0F]` 写 `[0xc0107b44]=0x0FEDBEBE`（`0x29e1c`，`0x29e30-0x29e38`）；cmd 3/5 `payload=[03 1D ...]` 调 `0x29ee8` 校验魔数并重置 `[0x45545000]=0`、写指针 `0x4554500c`（`0x29f24-0x29f38`）；随后 `buf[0]=0x02`（首包，seq=0）/`0x03`（末包，seq=前面 0x02 包数）数据帧经 `0x1e204` 追加到 `0x4554500c`；末包且魔数匹配 → `[0xc01084e7]=1`（`0x1dc88-0x1dc9c`）→ `CheckFirm(1)@0xd4e4`（`0x1dcb4`）→ 通过则 `TransFirm(1)@0xce7c`（`0x1dce8`），从 `0x4554500c` 取整包写 NAND（`0xce7c-0xd030`、`0xce04`/`0xccec`）。

---

## 3. 驱动方案（三选一，推荐 A）

### 方案 A（推荐）：Zadig → WinUSB
1. 下载 Zadig（`https://zadig.akeo.ie/`，单 exe，无需安装 SDK）。
2. 以管理员运行（弹 UAC）；`Options → List All Devices`；在下拉里选 `XACTI DSC (for BOOT)`（USB ID `296B 0001`，当前驱动显示"无/Unknown"）。
3. 目标驱动选 **WinUSB**，点 **Install Driver**（或 Replace Driver）。
4. 等待完成；Zadig 会：生成一个 `USB\VID_296B&PID_0001` 的 INF（模板见 libwdi `winusb.inf.in`：`Class=USBDevice`、`Include=winusb.inf`、`Needs=WINUSB.NT`、`DeviceInterfaceGUIDs`）、生成并自签 catalog、把一次性自签证书装进 `Trusted Root` + `Trusted Publisher`、装 `oemXX.inf` 到驱动存储。
5. 验证：见 §5 的 L0/L1。
- 说明：Zadig 按 VID:PID 匹配，不受 `REV_?8;0` 垃圾 REV 影响；它生成的自签证书与 `oemXX.inf` 是系统级残留，卸载见 §7。

### 方案 B：自写 INF + 自签 catalog + pnputil（不装第三方工具，但需要 SDK）
- INF 骨架（改自微软文档示例，`https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/winusb-installation`）：

```inf
[Version]
Signature   = "$Windows NT$"
Class       = USBDevice
ClassGUID   = {88BAE032-5A81-49f0-BC3D-A4FF138216D6}
Provider    = %ManufacturerName%
CatalogFile = XactiBootWinUSB.cat
PnpLockdown = 1

[Manufacturer]
%ManufacturerName% = Standard,NTamd64

[Standard.NTamd64]
%DeviceName% = USB_Install, USB\VID_296B&PID_0001

[USB_Install]
Include = winusb.inf
Needs   = WINUSB.NT

[USB_Install.Services]
Include = winusb.inf
Needs   = WINUSB.NT.Services

[USB_Install.HW]
AddReg = Dev_AddReg

[Dev_AddReg]
HKR,,DeviceInterfaceGUIDs,0x10000,"{9f543223-cede-4fa3-b376-a25ce9a30e74}"

[Strings]
ManufacturerName = "Xacti"
DeviceName       = "XACTI DSC (for BOOT) WinUSB"
```

- 签名与安装（**需要管理员**；本机无 SDK，`Inf2Cat`/`signtool` 不可用）：
  - 装 WDK/SDK 后：`Inf2Cat /driver:<dir> /os:10_X64` → `signtool sign /fd SHA256 /a /f <pfx> /p <pwd> XactiBootWinUSB.cat`；或用 PowerShell `New-SelfSignedCertificate` 生成代码签名证书 + `certutil -addstore -f Root <cer>` + `certutil -addstore -f TrustedPublisher <cer>`，再签 catalog。
  - 安装：`pnputil /add-driver .\XactiBootWinUSB.inf /install`（管理员终端）。
- 未签名的 INF 在 64 位 Win11 会被拒（微软文档明确要求 "Create a signed catalog file for the package. This file is required to install WinUSB on Windows."）。所以没有 SDK 时建议直接走方案 A。

### 方案 C（备选，无 INF 文件）：设备管理器手动选 WinUSB
- 微软文档步骤：设备管理器 → 右键设备 → 更新驱动 → 浏览 → "让我从计算机上的可用驱动列表中选取" → 选 "通用串行总线设备" → "WinUsb Device"。仍会弹 UAC。
- 注意：本机 in-box `winusb.inf` 的 Models 里没有 FF/FF/FF 的匹配项，能否在列表里出现 "WinUsb Device" 取决于系统是否按设备类手动安装；且微软文档说明此方式**不会**自动加 DeviceInterfaceGUID（要在 `HKLM\SYSTEM\CurrentControlSet\Enum\USB\VID_296B&PID_0001\...\Device Parameters` 手写 `DeviceInterfaceGUIDs`，而且是按端口/实例的，换口要重做）。libusb/pyusb 是按 USB 设备接口枚举的，通常不需要该 GUID；若列表里没有 "WinUsb Device" 就回到方案 A。

### 不推荐 / 其它
- `libusbK` / `libusb-win32`：Zadig 也能装，但 libusb 官方文档推荐 WinUSB（"the recommended choice is WinUSB via Zadig"）。
- USBDK：libusb 1.0.22+ 的运行时后端，官方文档明确 "use of usbdk is also discouraged"。
- `pywinusb`：只支持 HID，本设备不是 HID，**不可用**。
- 完全不在 Windows 装驱动：用 Linux Live USB + pyusb（usbfs 直接访问），可作为兜底，但不属于本 Windows 方案。

---

## 4. 库与命令骨架

### 4.1 Python 环境（不需要管理员）
```bash
py -m pip install --user pyusb libusb-package
```
- `pyusb` 1.3.1（PyPI，Python>=3.9，需要 libusb 1.x 后端 DLL）；`libusb-package` 1.0.30.1 在 Windows wheel 里自带 `libusb-1.0.dll`，`libusb_package.get_libusb1_backend()` 返回 pyusb 可用的 backend。
- 备选：`libusb1` 3.4.0（自带 DLL 的纯 ctypes 封装，不用 pyusb，API 不同）。

### 4.2 设备侧枚举/绑定后的确认命令（只读）
```bash
# Git Bash 下给 pnputil 传 / 开头的参数要关掉 MSYS 路径转换
MSYS_NO_PATHCONV=1 pnputil /enum-devices /connected /deviceid "USB\VID_296B&PID_0001" /deviceids /drivers /stack
powershell -NoProfile -Command "Get-PnpDevice -InstanceId 'USB\VID_296B&PID_0001\000000000000' | fl Status,Class,FriendlyName,Problem,Service"
```
装好 WinUSB 后应看到：`Status: OK`、`Class: USBDevice`、`Problem: CM_PROB_NONE`、`Service: WinUSB`（或类似）、堆栈里出现 `WinUSB`，`/drivers` 列出 `oemXX.inf`。

### 4.3 探测脚本（见 `_extract/usb_notes/probe_296b.py`）
```bash
python -I _extract/usb_notes/probe_296b.py
```
核心流程（伪代码）：
```python
import usb.core, usb.util, libusb_package
backend = libusb_package.get_libusb1_backend()
dev = usb.core.find(idVendor=0x296B, idProduct=0x0001, backend=backend)
dev.set_configuration()            # WinUSB 可能已配置，失败可忽略
usb.util.claim_interface(dev, 0)
# 请求帧：[0]=kind, [1]=0x43/seq, [2..3]=L LE, [4..]=payload, 末尾 2 字节 sum16(payload)
frame = bytes([0x1B, 0x43]) + struct.pack('<H', len(payload)) + payload + struct.pack('<H', sum(payload) & 0xFFFF)
dev.write(0x01, frame[:4], timeout=1000)      # 4 字节头
dev.write(0x01, frame[4:], timeout=1000)      # L+2 字节（与固件两次 0x226dc 对应）
resp = bytes(dev.read(0x82, 512, timeout=1500))
# resp = [0]=0x03, [1]=seq, [2..3]=L, [4..4+L-1]=payload, 末尾 2 字节 sum16(payload)
dev.write(0x01, b'\x06', timeout=1000)        # 应答后 1 字节事件：结束会话
```
- 脚本只发 cmd 4/0x1A 和 cmd 1/0x12（只读），**不发** cmd 0 / 3 / 5。
- 也可以把整帧一次 `dev.write(0x01, frame)` 发完（USB 栈有接收环形缓冲，`0x238e0` 按 `min(maxlen,avail)` 拷贝）；分两次更贴近固件的两次读。

---

## 5. 分层验证步骤（每层通过再进下一层）

### L0 — 确认设备在 BOOT USB 模式、PnP 节点存在（现在就能做，已实测）
```bash
powershell -NoProfile -Command "Get-PnpDevice -PresentOnly | ? InstanceId -like '*VID_296B*' | fl Status,Class,FriendlyName,InstanceId,Problem"
MSYS_NO_PATHCONV=1 pnputil /enum-devices /connected /deviceid "USB\VID_296B&PID_0001" /deviceids /stack
```
- 期望（当前实测）：`XACTI DSC (for BOOT)`，`USB\VID_296B&PID_0001\000000000000`，Problem 28，硬件 ID 含 `USB\VID_296B&PID_0001`，兼容 ID 含 `USB\Class_FF&SubClass_FF&Prot_FF`。
- 如果这里看不到设备：相机已掉出 USB 模式或线松了；先解决"进入 0x1e090 模式"（见 §2.2，主机无法单独触发），不要继续。

### L1 — 绑定 WinUSB（需要管理员 / UAC）
- 方案 A：Zadig 选 `296B 0001` → WinUSB → Install Driver。
- 或方案 B：管理员终端 `pnputil /add-driver .\XactiBootWinUSB.inf /install`。
- 然后重跑 L0 命令：Problem 应变 `CM_PROB_NONE`（无 28），Class 变 `USBDevice`，`/drivers` 出现 `oemXX.inf`，`/stack` 出现 `WinUSB`。
- 失败排查：`C:\Windows\INF\setupapi.dev.log` 末尾；`pnputil /enum-devices /deviceid "USB\VID_296B&PID_0001" /problem`；Zadig 是否选错设备（本机可能有多个 USB 设备）；INF 是否写的是 `USB\VID_296B&PID_0001` 而非带 `REV_?8;0` 的硬件 ID。

### L2 — Python 打开设备并读描述符（不需要管理员）
```bash
py -m pip install --user pyusb libusb-package
python -I _extract/usb_notes/probe_296b.py --info
```
（`--info` 只做 find + 打印描述符/端点，不发任何 bulk 数据。）
- 期望：`usb.core.find(idVendor=0x296B, idProduct=0x0001)` 找到设备；iManufacturer=`XACTI`，iProduct=`XACTI DSC (for BOOT)`，iSerialNumber=`000000000000`；配置 1 个接口，端点 0x01（OUT, bulk）与 0x82（IN, bulk），wMaxPacketSize 64 或 512。
- 若 `find` 返回 None：设备没绑 WinUSB，或 libusb 枚举不到（回 L1）；若 `USBError: Access denied`：用管理员运行一次确认权限，或在 INF 的 `[USB_Install.HW]` 加 `HKR,,Security,,"D:P(A;;GA;;;SY)(A;;GA;;;BA)(A;;GA;;;WD)"` 后重装。

### L3 — 只读协议探测（不需要管理员；**未实测**）
```bash
python -I _extract/usb_notes/probe_296b.py
```
- 发 `1B 43 02 00 04 1A 1E 00` → 期望 EP 0x82 读回 16 字节 `03 00 0A 00 56 65 72 2D 42 4F 4F 54 61 00 EF 02`（payload `"Ver-BOOTa\0"`，sum=0x02EF）。
- 发 1 字节 `06` 结束会话；再试 `1B 43 02 00 01 12 13 00` → 期望 10 字节 `03 00 04 00 01 00 00 00 01 00`（payload=1）。
- 若读超时（errno 110）：**先停下，不要改发其它子命令**。可能原因：(a) 设备当前不在 0x1ddf4 会话里（事件 0x12 未到，见 §2.3 / §6）；(b) 之前发的半截帧留在端点 FIFO 里，需重插/重启相机清空；(c) 端点/包长假设有误（用 `--info` 复核）。记录为"待确认"，不要用 cmd 0/3/5 去试。

### L4 — 固件更新流程（**本次不做**，仅供确认风险边界）
- 顺序：cmd 0 写魔数 → cmd 3/5 `[03 1D ...]` 首块 → `0x02` 数据帧（seq 0,1,…）→ `0x03` 末帧 → CheckFirm(1) → TransFirm(1) 写 NAND。详见 `hostcomm.md` §7、`data_path.md` §2-3。
- 只有在有完整、校验通过的官方固件包（`LENGTH=`/`C59Y1`/`SUM=`/子记录齐全）且能接受刷写失败变砖时才执行。

---

## 6. 未验证 / 待确认（如实列出）

1. **未安装驱动、未装 pyusb、未实际通过 WinUSB 收发**：所有 L1-L4 的主机侧结果都是方案预期，不是实测。已实测的只有 §1 的只读 PnP/环境查询、PyPI 版本查询、BOOT.BIN 静态分析、脚本语法编译。
2. **事件 0x12 的主机侧触发**：`0x1ddf4` 只在 `0x1e090` 的事件循环收到 0x12 时运行（`0x1e1e0-0x1e1b8`）；`0xb5a8` 只处理 0x11/0x21；BOOT.BIN 里没找到直接 `mov #0x12` 的发送点（`hostcomm.md` §9.3 同样列为疑点）。所以 L3 的探测帧是否在"刚枚举完"就能得到应答，**未验证**。如果 L3 超时，这很可能是原因；可以尝试：发完探测帧后等待/重试、或观察相机进入 USB 模式时 PC 端工具先发了什么（正常流程里 PC 工具应该会先触发会话）。
3. **wMaxPacketSize 是 64 还是 512**：`0x1e6fc-0x1e720` 按速度分支；设备挂在 USB3 根 hub 上，实际值需 L2 读配置描述符确认。本探测帧 8 字节、应答 ≤16 字节，两者都兼容。
4. **请求帧尾部 2 字节**：固件读入但不校验（`0x1ddf4` 读 `L+2` 字节、`0x1d7d8` 只解析 `L` 字节 payload）；脚本按应答的同一算法填 `sum16(payload)`，填 `00 00` 理论上也行，但未实测。
5. **cmd 4/0x1A 应答后的 `0x15` 事件分支**（`0x1d7a0-0x1d7b0`）行为可疑（`hostcomm.md` §9.1），脚本只发 `06`，不发 `15`。
6. **任务描述与实测的出入**：任务说"相机现在没有连接"，实测设备**在线**（`Present=True`、`/connected` 能列出、`Port_#0008.Hub_#0005`）。若用户实际看到设备管理器里没有，是它挂在"其他设备"（Class 为空）下而非"USB 控制器"下；请以 §1 命令输出为准。
7. **固件模式重入**：进入 0x1e090 需要 hostcomm 事件 `flags&0x80` 且 data `'T'`（0xb604-0xb61c）；相机重启/掉电后如何再次进入，主机侧不可控。**保持当前连接，先别拔线。**

---

## 7. 风险与回滚

1. **误触发刷写 = 变砖**：cmd 0（tag 0x20 写 `0x0FEDBEBE`）、cmd 3/5（cmd 0x1D）和 0x02/0x03 数据帧会把字节追加到 `0x4554500c`，末帧且魔数匹配即 `CheckFirm(1)` → `TransFirm(1)` 写 NAND（`0x1dc68-0x1dce8`、`0xce04`、`0xccec`）。探测脚本只发 cmd 4/1；**任何情况下不要手工发送 `1B 43 06 00 00 20 BE BE ED 0F ...` 或 `1B 43 ... 03 1D ...`**，除非已准备好完整合法固件并接受失败风险。`TransFirm(1)` 中途失败/断电可能让 BOOT 分区以外的数据损坏。
2. **驱动安装的系统副作用**：Zadig/libwdi 会往 `Trusted Root` 和 `Trusted Publisher` 装一张一次性自签证书（私钥销毁、不能复用），并添加 `oemXX.inf`；这些是系统级改动，需要 UAC，建议先建还原点（libwdi FAQ 提到还原点会拖慢安装）。回滚：`pnputil /delete-driver oemXX.inf /uninstall`（管理员），再在 `certmgr.msc` 删掉 libwdi 证书；或"设备管理器 → 卸载设备 → 删除驱动程序"。
3. **非管理员会话**：当前 shell 不能装驱动；`pnputil /add-driver` 会失败。必须由用户点 UAC 运行 Zadig/管理员终端。装好后运行 Python 探测一般无需管理员。
4. **INF 匹配坑**：bcdDevice 是栈垃圾 → 硬件 ID 的 `REV_?8;0` 不稳定；INF 必须写 `USB\VID_296B&PID_0001`。用"设备管理器手动选 WinUSB"时 GUID 注册按端口/实例，换口要重做。
5. **驱动安装会重启设备**：WinUSB 绑定会让 PnP 停止/重启设备节点（总线 reset）。固件 USB 栈应能承受，但若相机在 reset 后掉出 0x1e090 模式，需重新进入该模式（主机不可控）。尽量别换 USB 口、别在装驱动前拔线。
6. **WinUSB vs 其它驱动**：WinUSB 是 in-box、微软推荐；libusbK/libusb-win32 是第三方内核驱动，USBDK 被 libusb 官方不推荐。若 WinUSB 下 bulk 传输异常，再考虑在 Zadig 里换 libusbK，但会再装一套驱动。
7. **协议细节风险**：会话需要事件 0x12（未定位触发）；每个应答帧后必须发 1 字节 `06`/`18` 或新帧头 `1B`，否则设备在 `0x1d718` 等 1 字节（最多重试 6 次后返回 `-0x10`）；探测超时后残留的半截帧可能让下一次读错位，重试前最好重插/复位相机。
8. **不修改 BOOT.BIN**：本方案完全在主机侧；不改固件、不写设备（L0-L3 全部只读）。BOOT.BIN 未被改动。

---

## 8. 证据索引（BOOT.BIN 偏移）

- 模式入口/事件：`0xb5a8-0xb6f8`（`0xb5b4-0xb5bc` 组合码；`0xb604-0xb61c` flags&0x80 + 'T' → `0x1e090(3)`；`0xb7d8`/`0xb810` 文案）。
- USB 模式主循环：`0x1e090-0x1e1fc`（`0x1e1cc-0x1e1f8` 事件循环；`0x1e1e0-0x1e1b8` 事件 0x12 → `0x1ddf4`）。
- 描述符：`0x34790`（设备模板）、`0x347a4`（接口）、`0x347bc`/`0x347c3`/`0x347ca`（EP1/EP2/EP3）、`0x3478c`（LANGID）；`0x1e118-0x1e148`（VID/PID/字符串源）、`0x1e244`（0x0001296b）、`0x1e400-0x1e4ac`（写 `0xc0035e2c/2e/30` + 字符串描述符）、`0x1e918-0x1e9d4`（RAM 结构）、`0x1e4b0-0x1e5b8`（补丁设备描述符）、`0x1e634-0x1e794`（配置描述符构建）、`0x1e798-0x1e8f0`（GET_DESCRIPTOR 回调）。
- 命令通道：`0x1ddf4-0x1e08c`（接收循环）、`0x1d7d8-0x1ddf0`（命令分发，跳表 `0x1d8a0`）、`0x1d8b0`（cmd 0）、`0x1d8fc`（cmd 1）、`0x1d954`（cmd 2/5）、`0x1d974`（cmd 3/5）、`0x1dd68`（cmd 4/6）、`0x1d638-0x1d714`（应答组帧）、`0x1d718-0x1d7d4`（等 1 字节事件）、`0x1e280-0x1e354`（收发封装）。
- 参数表：`0x29e1c-0x29e3c`（SET tag 0x20 → `[0xc0107b44]`）、`0x29e40-0x29e8c`（GET tag）、`0x29e90-0x29ee4`（`"Ver-BOOTa"`）、`0x29ee8-0x29f78`（数据子命令，`0x29f88=0x0fedbebe`，`0x29f8c=0x45545000`）。
- 数据/校验/写闪存：`0x1da84-0x1dc68`（数据循环）、`0x1e204-0x1e238`（追加）、`0x1dc68-0x1dce8`（触发 CheckFirm/TransFirm）、`0xd4e4-0xda70`（CheckFirm）、`0xce7c-0xd030`（TransFirm）、`0xce04`/`0xccec`（写 NAND）。
- 配套笔记：`_extract/usb_notes/usb_desc.md`、`hostcomm.md`、`data_path.md`。

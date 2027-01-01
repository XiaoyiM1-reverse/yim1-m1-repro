# 独立复核记录（2026-12-25）

复核对象：`_extract/dump/BOOT.BIN`（524288 字节，sha256 `1e574ebc2d58f92bdff424608bcf7e9928ecd6822ecffa9690cb6e86934f013f`，未修改）。
方法：只用 `python -I _extract/disasm0.py _extract/dump/BOOT.BIN <起> <止>` 与 `python -I` 直接读 BOOT.BIN 字节/字面量；主机侧只做只读查询。没有安装驱动、没有装 pyusb、没有实际 USB 收发。

## 1. USB 描述符（usbdesc）——不成立（有明确错误）

已核实：
- 设备模板 `0x34790`：`12 01 00 02 ff ff ff 40 6b 29 fe ff 00 01 01 02 03 01`；`0x1e958-0x1e964` 拷 0x14 字节到 `c010eea8`。
- `0x1e11c` 字面量 `0x0001296b` → `0x1e400` 写 `c0035e2c=0x296b`、`c0035e2e=0x0001`；`0x1e530-0x1e558` 写回对象 `+8/+0xa/+0xc`。
- 字符串 `0x1e23c/0x1e248/0x1e264`，UTF-16 构造 `0x1e358`，字符串描述符 `0x1e5c0`（idx0 从 `0x3478c`，idx1..7 查 `c010766c+idx*0x84`，idx>=4 为 0→失败）。
- 限定符 `0x1e968-0x1e97c` 写 `c010eebc`：`0a 06 00 02 ef 02 01 40 01 00`；配置 `c010eecc`：`09 02 20 00 01 01 00 c0 01`；其他速度配置 `c010eed8`：`09 07 20 00 01 01 00 c0 01`。
- 接口 `0x347a4` → `c010ee80`；EP1/EP2/EP3 模板 `0x347bc/0x347c4/0x347cc`；配置只含 EP1/EP2（bNumEndpoints=2，`0x1e730-0x1e770`）。
- GET_DESCRIPTOR 回调 `0x1e798` 跳表（`0x1e7d8`：type1→`0x1e7e0`，type2/7→`0x1e890`，type3→`0x1e89c`，type6→`0x1e864`，type4/5→`0x1e8b4`）；GET_STATUS `0x1e8bc` + `0x23254/0x2328c`；SET_CONFIGURATION `0x230f4`，`0x2314c-0x23160` 调 `0x2460c(1,2,3)`。

错误：
1. **bcdDevice 模板值错**：`0x34790+12 = 0x3479c` 字节为 `00 01`，小端 u16 = **0x0100**，不是摘要写的 0x0001。默认路径 `0x1e4dc-0x1e4f4` 也是 0x0100；boot 路径 `0x1e43c-0x1e448` 读 `[sp+0x1c]` 未初始化栈。
2. **运行时 wMaxPacketSize 的地址和极性都错**：
   - `0x1e634` 调 `0x1e2ec` → `0x1ea5c(3,0x2e)` → 服务 3 命令 0x2e 的处理器 `0x22614` → `0x22bc0`。
   - `0x22bc0` 读的是字 `[0x21000100]`（字面量 `0x236f0`），取 **bit6**（`lsl #0x19; lsr #0x1f`），不是 `byte[c010f074]`；`c010f074` 只在 `0x22cd0` 被当参数传给 `0x24b04`。
   - 主配置 type2：`0x1e680-0x1e68c` 令 `r8=bit6`，`0x1e708-0x1e720` 中 `r8==1 → 0x200(512)`、`r8==0 → 0x40(64)`。
   - 其他速度 type7：`0x1e6a8-0x1e6b0` 把 `r8` 取反，故 `bit6==1 → 64`、`bit6==0 → 512`。
   - 摘要写“bit6==1→0x0040，bit6==0→0x0200(512)”是 type7 的极性，套到主配置上正好反了。
3. 小偏差：配置描述符写入点应为 `0x1e980/0x1e984/0x1e9a4`（摘要写 0x1e968/0x1e970/0x1e978，值对但指令地址不对）；type7 响应是“其他速度头 9 + 接口 9 + 2 端点 14 = 32B”，不是“配置头 + 其他速度头”各 9。

## 2. HOSTCOMM 协议（proto）——不成立（0x05 命令语义写错）

已核实：
- 命令帧：`0x1ddf4` 先读 4 字节，`0x1de88-0x1dfb0` 按 `L+2` 读满；`0x1d844-0x1d868` 取 `packet[2..3]=L`；`0x1d874-0x1d880` 强制 `0x1b/0x43`；`payload=packet+4`。
- 命令跳表 `0x1d8a0`（半字偏移，基址 `0x1d8a4`）：cmd0→`0x1d8b0`，cmd1→`0x1d8fc`，cmd2→`0x1d954`，cmd3→`0x1d974`，cmd4→`0x1dd68`，**cmd5→`0x1d974`**，cmd6→`0x1dd68`。
- 应答组帧 `0x1d638`：flag、seq（`c01084e3` 入口清 0，每帧 +1）、u16 长度、payload、尾 2 字节；`c01084e4==1`（cmd5/6，`0x1d80c-0x1d828`）时尾固定 `FF FF`。
- cmd0 `0x29e1c`（tag2 成功不存，tag0x20 写 `c0107b44`）；cmd1 `0x29e40`（2→FFFFFFFF，0x10→0，0x12→1，0x20→`c0107b44`）；cmd4/6 `0x29e90`（0x1A 返回 `c01084f0` 的 `Ver-BOOTa\0`，长度 10；其他空负载）。
- 数据循环 `0x1da84-0x1dc68`：flag2 比较/自增 `c01084e6`，`0x29ee8(sub,ip=1)` 追加，回裸 0x06；flag3 `ip=2`，magic 匹配置 `c01084e5=0,c01084e7=1`，随后 `0x1dca0-0x1dce8` CheckFirm(1)→TransFirm(1)。`0x1db20` 上限字面量 `0x1e10c=0x8002`。
- 事件循环 `0x1e090/0x1e1cc-0x1e1f8`：0x11→cmd2，0x12→cmd0xE(0)+`0x1ddf4`+cmd0xE(1)，0x1F→cmd3。入口 Key Event `0xb5b4-0xb620`：组合码 `(byte2<<4)|byte3==0x21`，`byte4&0x80`，`byte5==0x54('T')` → `0x1e090(3)`。
- 更新序列的字节、ACK 0x06、0x1F/0x18 分支、0x15 重试等与代码基本吻合。

错误：
1. **cmd 0x05 不是 noop**：跳表 `0x1d8a0` 的 cmd5 半字 `0x34` → `0x1d8a4+0x34*4=0x1d974`，与 cmd3 完全相同；`0x1d954`（调用 `0x173c0` 返回 0）只属于 cmd2。cmd5 会走 `0x29ee8` 追加、回裸 0x06 并进入数据循环 `0x1da84`；它只在 `0x1d80c-0x1d828` 额外把 `c01084e4` 置 1。
2. 小偏差：数据循环首字节 0x01 不是立即返回 0x18，而是走 `0x1dd30` 重试路径（发 0x15，最多 6 次；`c01001d0==-1` 返回 -0x10；计数 >6 才返回 0x18）。末包“不单独回 ACK”只在 `c01084e7==0` 时成立；`0x1dd08` 仍会回 0x06。
3. 摘要 openQuestion 中 0x1d718 的 0x15 分支描述是准确的：`0xe1bc` 把 `r4→r0`，所以 `0x1d7a0` 传给 `0x22634` 的 `r0=r4`（应答总长），`r1=r5`；`0x22634` 对非 4 对齐 r0 返回 -3。不要误判这条。

## 3. 固件数据通道（datapath）——不成立（两处校验条件写反）

已核实：
- 文件 I/O 调用点：`0xe4c8` 仅 `0xcf4c/0xd5a8`，`0xe648` 仅 `0xcfac/0xd71c`，`0x135b8` 仅 `0xe68c`；mode1 在 TransFirm `0xcff0-0xd020` 直接取 `0x4554500c`，CheckFirm `0xd514` 跳 `0xd700`，不读文件。
- 追加 `0x1e204`（写指针 `0x45545004`，计数 `0x45545000`），唯一调用 `0x29f44`（`0x29ee8` 内；`0x29f28-0x29f38` ip=0 复位计数/写指针 `0x4554500c`）。
- 整包布局：头 `0x4554500c..0x4554510c`（0x100），主内容从 `0x4554510c` 起 LENGTH 字节（`0xc14c/0xc260/0xc4cc`），子记录从 `0x4554510c+LENGTH` 起。
- CheckFirm `0xd4e4`：`0xd92c` 调 `0x12278`；`0x12278` 查 `+0x800/+0x1000/+0x4000` 或 `+0x1ee00+0x1f0` 的 `0x49525640`，要求 `+0x1f000` 的 `0x49444840` 及 `EV9X/PURENAND`；返回 1→状态 3。头 `0x60` 备份 `0xd72c`、恢复 `0xda48`；`0xbbcc` 判打乱、`0xbaec` 解头 0x60；`LENGTH=` 7 字节比较 `0xd7b0`；`strstr(header+0xa,'C59Y1')` 且偏移 <0x40 `0xd7c8-0xd7e8`；令牌与 `C59Y1` 10 字节 memcmp `0xd8c4-0xd8d0`。
- TransFirmTagCheck `0xc0fc`：`LENGTH=`(+7) `0xc1c8`、`SUM=`(+4) `0xc210`，`0xc288-0xc29c` 从 `0x4554510c` 求和并比较；子记录表 `0x340cc` 10 项（PTBL=0xa, NPROG/NPG=0, NDATA/ND1=1, NLIPI/NPI=2, NDAT2/ND2=3, IPL=5），每名字最多 10 头。
- `0xbe00`：id0→`0xe284`，id2→跳过返回 1，id0xa→`0xdafc(0x2083)`（内部 cmd0x63）并按需 `0x2082`，其他→返回 1 不写。`0xd37c-0xd3e4` 循环调用 `0xbe00`。
- `0xce04` 经 `0x1d61c` 取 `r6=r2=LENGTH`，算 `ceil((LENGTH+0x1ff)/512)`；`0xce30-0xce58` 检查失败返回 3；`0xccec` 先 `0x1800` 字节 0xFF，再尾 `ptr+[sp+4]*512`，再头 `min([sp+4],扇区数)`；`0xcc3c` 每块≤8 扇区，读回 `0x5f506c00` 逐字比对，失败外层返回 5。
- mode1 跳过整包大小检查 `0xd0f0-0xd114`；`0xd474` 用头 LENGTH 覆盖 `[0x45545000]`。
- 官方 11.7MB 包不在工作区；`_extract/tools_pkg/小蚁M1固件修改资料/教程/02_固件的结构.md` 第 26/63-70 行确实列出该头与四个 SUM；偏移算术 `0x707900/0xB08800/0xB28900/0xB29A00` 正确；摘要明确声明未重算真实字节，这点诚实。

错误：
1. **LOADADDRESS 条件写反**：`0xc60c` 解析 `+0xc` 到 `[sl]`（`0xc614-0xc620`），`0xc634` 置状态 2，然后 `0xc63c ldr r0,[sl]; cmp #0; beq 0xc494`（`0xc640-0xc644`）。**值为 0 才继续**子记录；非 0 反而在 `0xc648-0xc658` 记 `LOADADDRESS read error %d` 并返回 -1（`0xc1b0→0xc690`）。摘要“必须非 0”相反。
2. **LoadSystemCombineContent 条件写反**：`0xbf6c` 在 `0xbfc4-0xbfd8` 取 id==2 记录首字，`cmp r0,#0x4e4c4930; beq 0xbffc`——**必须等于 0x4e4c4930** 才跳过；不等于才置 `r4=0` 并记 `[%s] IPI Value Error`（字符串 `0xc0e4`，不是摘要的 `LoadSystemCombineContent ERROR`）。摘要“不得等于”相反。
3. 小偏差：`0x139c4/0x13a84` 还有 `0xdc18/0xdf9c/0xdbec/0xdf90/0xf014` 调用点（仍在 SD 文件系统代码，不在 mode1）；`0x1dc68` 是 subcmd 比较，魔数比较在 `0x1dc80-0x1dc84`。

## 4. 上位机方案（host）——作为“未实测方案”成立，关键缺口已如实标注

已实测/核实：
- `powershell Get-PnpDevice -PresentOnly ...`：`FriendlyName=XACTI DSC (for BOOT)`，`InstanceId=USB\VID_296B&PID_0001\000000000000`，`Problem=CM_PROB_FAILED_INSTALL`（28）。
- `pnputil /enum-devices /connected ...`：硬件 ID `USB\VID_296B&PID_0001&REV_?8;0` 与 `USB\VID_296B&PID_0001`；兼容 ID 含 `USB\Class_FF&SubClass_FF&Prot_FF`；`Port_#0008.Hub_#0005`；Parent `USB\ROOT_HUB30`；堆栈 `hrdevmon/ACPI/USBHUB3`。
- `net session` 退出码 2（非管理员）；`winusb.sys/winusb.dll` 存在；`C:\Windows\INF\winusb.inf` 第 69-72 行仅 `USB\MS_COMP_WINUSB/BILLBOARD/ADB/VMREDIR`；无 `signtool`/`Inf2Cat`，有 `certutil`/`pnputil`。
- Python 3.12.10；`usb`、`libusb_package` 均未安装；`python -m pip index versions` 确认 PyPI 上 `pyusb 1.3.1`、`libusb-package 1.0.30.1`。
- BOOT.BIN 全文无 ASCII `MSFT` 也无 UTF-16LE `M\0S\0F\0T\0`；无 `MS OS`、无 `WinUSB`；大小 524288、mtime Aug 19 2016、sha256 未变。
- `python -I -m py_compile _extract/usb_notes/probe_296b.py` 通过；`build_request(0x1B,0x43,[04 1A]) = 1B 43 02 00 04 1A 1E 00`，`build_request(0x1B,0x43,[01 12]) = 1B 43 02 00 01 12 13 00`，与摘要一致；应答期望与 `0x1dd68/0x29e90`、`0x1d8fc/0x29e40`、`0x1d638` 静态吻合。
- 事件 0x12：全文件 BL 扫描，`0x1e090` 唯一调用点是 `0xb61c`（Key Event 0x21 + flags&0x80 + 'T'），`0x1ddf4` 唯一调用点是 `0x1e1b8`。摘要把“事件 0x12 主机侧触发未定位”列为未验证点，是必要的保留。

小偏差/风险：
- EP3 模板起始是 `0x347cc`，摘要写的 `0x347ca` 是 EP2 模板末尾填充；0x06 实际在 `0x1d770→0x1d78c` 处理，不是 `0x1d76c`。
- `probe_296b.py` 的 `finally` 在 `dev.read` 超时后仍会 `dev.write(EP_OUT, b'\x06')`（第 118-123、137-141 行），与摘要“读超时立即停止”不完全一致，可能留下一个孤立字节；第二次探测还需要新的 0x12 事件，脚本注释已说明可能超时。
- 未安装驱动、未装 pyusb、未实际收发；这是摘要自己声明的，不是隐瞒。方案成功率不能当作已通过。

## 结论
- usbdesc：`holds=false`（bcdDevice 模板、运行时 max packet 地址/极性有实质错误）。
- proto：`holds=false`（cmd5 被误写成 noop）。
- datapath：`holds=false`（LOADADDRESS 与 LoadSystem 两个校验条件均写反）。
- host：`holds=true`（只作为未实测方案；环境/帧格式/风险与代码一致，但事件 0x12 与端到端收发仍缺）。

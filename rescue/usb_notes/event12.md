# 事件 0x12 触发方式 — 六视角复核 + 真机只读实测记录（2026-12-25）

依据：`_extract/dump/BOOT.BIN`（文件偏移 == 虚拟地址，ARM 小端）+ 只读 `lsusb`/sysfs 实测 + 2026-12-25 真机只读帧实测（见 §3）。
**注意**：§1/§2 是原始六视角静态复核（复核当时**未发送任何 USB 请求**）；§3 是随后在真机用临时 `chmod 0666` 放开的权限跑通两条只读帧后的实测记录（**只发过 cmd 4/`0x1A` 与 cmd 1/`0x12` 两条只读帧，以及 `0x06` 收尾字节；从未发过 cmd 0/3/5 或任何写路径帧**）。未修改 `BOOT.BIN` / `disasm0.py`；`probe_296b_linux.py` 在实测中修过两个 bug（见 §3）。配套：`probe_296b_linux.py`、`99-xacti-296b.rules`（已写好，未安装）；跨文档：`HANDOFF.md`“事件 0x12 触发方式”。

## 0. 结论速览

| 项 | 结论 |
|---|---|
| 触发方式 | 主机向 Bulk OUT **EP 0x01** 发送一个 bulk 包（≥4 字节 hostcomm 帧，整包一次写出）；OUT 完成置位 USB 控制器状态寄存器 `0x21000148` 低 8 位，事件轮询 `0x22e3c` 在 `0x22f08-0x22f14` 返回 `0x12` → 进入 `0x1ddf4` 会话。**2026-12-25 真机实测确认** |
| 唯一产生点 | `0x22f08 ldr r0,[r5,#0x28]`(=0x21000148) / `0x22f0c tst r0,#0xff` / `0x22f10 movne r0,#0x12` / `0x22f14 popne`；raw words `e5950028 / e31000ff / 13a00012`（r5=lit@0x23728=0x21000120） |
| 唯一调用者 | `0x1ddf4` 仅 `0x1e1b8`；`0x1e090(3)` 仅 `0xb61c`（物理按键组合，主机无法远程重入） |
| 帧（只读探测） | 发 `1B 43 02 00 04 1A 1E 00` → 实测收 `03 00 0A 00 56 65 72 2D 42 4F 4F 54 61 00 EF 02`（payload `Ver-BOOTa\0`，sum16 `0x02EF`） |
| 备选只读帧 | 发 `1B 43 02 00 01 12 13 00` → 实测收 `03 00 04 00 01 00 00 00 01 00`（payload u32 LE = 1，sum16 `0x0001`） |
| 发送要求 | **整帧必须一次写出**；拆成「4 字节头 + L+2」两次 bulk 写，固件回裸字节 `0x11`（命令错误），拿不到应答帧 |
| 收尾 | 读完应答后向 EP 0x01 发 1 字节 `06`；下一条命令要作为**新的 Bulk OUT 包**重新发（实测会自动再触发一次 `0x12`） |
| **confidence** | **high**（静态证据 high + 真机两条只读帧实测通过；写路径仍未实测） |
| **probeReady** | 已执行完成（只读探测已通过，见 §3） |
| 设备状态 | `lsusb -d 296b:0001` → `Bus 003 Device 004: ID 296b:0001 Xacti Corporation XACTI DSC (for BOOT)`，High Speed；EP1 OUT `0x01` bulk 512、EP2 IN `0x82` bulk 512，接口 `bNumEndpoints=2`，配置描述符无 EP3。设备节点默认 `root:root 0664`，本轮用临时 `chmod 0666` 放开；udev 规则 `99-xacti-296b.rules` 已写好但未安装 |

## 1. 六视角结论（verdict 全部 confirmed）

### 1.1 事件投递

> 本节是静态复核结论；**2026-12-25 真机实测已确认整条触发链**（主机往 EP1 OUT 发一个 bulk 包即触发 `0x12` 并进入 `0x1ddf4`），实测字节与细节见 §3。原先“硬件语义未实测”的残余风险已排除。

- **0x12 唯一来源**：`0x22e3c` 的 `0x22f08-0x22f14`，条件为 `[0x21000148] & 0xff != 0`；调用链 `0x1e1d0/0x1e1d4 bl 0x1ea5c(3,1)` → `0x1ea94/0x1ea98 bl 0x2247c`（表 `0x35638` key 1 → 偏移 0x10 → `0x224d4`）→ `0x224d4 bl 0x2231c`（队列 `c0107b18` 空 → `0x10`）→ `0x224e4 bl 0x22db8` → `0x22dc0 bl 0x22e3c` → 0x12 原样返回；`0x1e1e0 subs r0,#1`/`0x1e1e4 beq 0x1e1a8` → `0x1e1b8 bl 0x1ddf4`（全二进制唯一调用者）→ `0x1e1c8` 清使能。
- **0x21000148 低 8 位** = 4 个硬件端点（hw EP0–3）每端点 2 位的传输完成状态：`0x23c8c-0x23cb0` 用 bit(2*idx) / bit(2*idx+1) 轮询；`0x23ccc` 在置位后从 `[0x210001b0+idx*4]` 取长度再调 `0x23760`；`0x24530` 在 `0x21000138`（lit@0x24930）置/清同一组位（`0x10+hw`、`2*hw+1`、`2*hw`），hw≥4 直接返回；`0x2460c` 写 `0x21000134+0x28+hw*4`（`[sl+0x74]` 块只匹配 hw 0..3；`[sl+0x78]` 对任意 hw 按 8 移位写）。映射表 `0xc010f0dc`（字面量仅 `0x243a4`）由 `0x22780` 从默认表 `0x35654` 拷入，entry1=(1,0,0) → EP1=bulk/OUT/hw0；唯一写表函数 `0x2448c` 只把 0/1 写入表项 +8。
- **0x21000148 只读不写**：字面量仅在 `0x243bc` 出现一次；4 个读点 `0x23c8c`/`0x23ce0`/`0x24344`/`0x24374` 全是 `ldr` 后 `tst`；`0x21000120` 的其它使用点也不写 `+0x28`。`0x238e0` 读 EP1 前先 `0x2387c(1)`→`0x23c7c` 轮询同一 bit0/1，所以“固件能读到的 EP1 OUT 数据”必然先满足 `0x12` 条件。
- **0x1ddf4 首读**：`0x1de30 ldr r0,[r7]`（r7=`c010004c`）、`0x1de34 bl 0x1e320`（r3=3,r2=0）、`0x1de38 mov r1,#4`、`0x1de3c bl 0x226dc` → `0x22754 bl 0x238e0`；`0x1df74-0x1df80` 再读余下 4 字节。帧解析 `0x1d7d8` 在 `0x1d874-0x1d880` 校验 `0x1B`/`0x43`，`0x1d884` 取 byte4=4 走跳表基址 `0x1d8a0`（halfword@`0x1d8a4` 第 4 项 = `0x131`，实地址 `0x1dd68`），`0x1dd68` 读 byte5=`0x1A`，`0x1de88` 算长度 4。
- **入口**：`0x1e090(3)` 唯一调用者 `0xb61c`；`0xb5b4-0xb61c` 算 combo=`byte[2]<<4|byte[3]`，`0x21` + `byte[4]&0x80` + `byte[5]==0x54` 时打印 `0xb784` `"CALL HOSTCOMM(HST_USB)"` 后 `mov r0,#3; bl 0x1e090`。`0x1e244` 字面量 `0x0001296b`（296b:0001）、`0x1e248` 字符串 `"XACTI DSC (for BOOT)"`、`0x35888` `"Ver-BOOTa"`。
- **SET_CONFIGURATION 链**：`0x22ecc-0x22ed4` 检测 `[0x21000144]&1` → `0x22ef0 bl 0x220f0` → `0x22168` → bRequest=9 → `0x230a8` 跳表（`0x230e8` 11 字节 `5a 2f ce 75 ce 22 ce ce c0 02 c2`，index 9 → `0x230f4`）→ `0x230f4` wValue≠0 分支 `0x2314c-0x23160` 依次 `mov r0,#1/#2/#3; bl 0x2460c`；`0x23140-0x23148` 置 `[0x21000104]` bit7（不是 `c0107b04`）；`0x23170 b 0x23418` → `0x23d58` status 阶段。
- **已排除**：按键/定时器（`0x22e3c` 不接触）；软件事件队列 `c0107b18`（push `0x222e4` 在 `0x222ec-0x222f0` 要求 state==1，唯一能置 state=1 的 `0x22290(0)` 只经 key `0x1d` 的 `0x225b8`，而全部 `0x1ea5c` 调用点 r1∈{0x14,0,0xe,1,3,2,0x2e}，从无 `0x1d`；`0x22290` 另一调用点 `0x22074` 是 arg=2 初始化）；`0x1ddf4` 多个调用者（无）；事件 `0x11` 本路径不可达（`0x22db8/0x22e3c` 只返回 `0x10/0x12/0x1f/0x20/0x30/0x31`，无 `0x11`）；总线复位直接投递 `0x12`（复位/挂起标志在 `0x2100014c`，`0x22e44-0x22e7c` 只清标志）。
- **证据更正**：分析员列的 `0x1ea5c` 调用点 r1 集合漏列 `0x2e`（`0x1e668 mov r1,#0x2e` → `0x1e67c bl 0x1e2ec` → `0x1e2f4 bl 0x1ea5c`），补上后仍无 `0x1d`。

### 1.2 USB 接收

- **0x12 与帧内容/长度无关**：`0x22e3c` 在 `0x22f08-0x22f14` 只测试 `[0x21000148]&0xff`，不读 `c010004c` 帧缓冲；`0x1B`/`0x43` 校验在 `0x1ddf4`/`0x1d7d8` 内部（`0x1e01c`、`0x1d874-0x1d880`），位于 `0x12` 之后。不存在“数据→事件”转换、也不存在 EP1 中断处理直接投递 0x12（IRQ 向量 0x173c→0x1dac，FIQ 0x1788；`0x21000xxx` 字面量都在 `0x236f0-0x2493c` 的轮询驱动里）。
- **接收路径**：`0x226dc`（r3=3）→ `0x22754 bl 0x238e0`；`0x238e0` 先 `0x2387c(1)` 得 hw=0 → `0x23c7c` 等 bit0/1 → `0x23ccc(1)` 读 `[0x210001b0]` 长度 → `0x23760` 启动读取。`0x226dc` 全部调用点都在 `0x1d7d8`/`0x1ddf4`/`0x1e2d4` 内；`0x1d7d8` 唯一调用点 `0x1dfb0` 在 `0x1ddf4` 内。`0x238e0` 的 `[0xc010f0b0]` 是模式字 0/1、`[+4]` 才是续读位置（证据中把 `[0xc010f0b0]` 标成 len 有误）。
- **会话生命周期**：进入 `0x1ddf4` 前 `0x1ea5c(3,0xe,0)` → `0x224fc` → `0x23028` → `0x24530(1,1)` 置 `0x21000138` bits16/0/1；返回后 `0x1ea5c(3,0xe,1)` → `0x23034` → `0x24530(1,0)` 清同三位。cmd 0（裸 `06`）等返回后 state=0 → `0x1e008 popeq` 直接退出 `0x1ddf4`，下一条命令必须作为新 Bulk OUT 包重新触发 `0x12`；cmd 3 数据循环 `0x1da84`、以及 cmd 1/4/6 应答后 `0x1d718` 收到 1 字节 `0x1B` 的续帧路径可在同一次 `0x12` 会话内继续（`0x1d76c-0x1d788` 对 `06`/`18`/`1B` 返回 -6/-0x18/-0x1b；`0x1e064-0x1e088` 放回 `buf[0]=0x1b` 并跳 `0x1e014`，新帧长度沿用旧 `buf[2..3]`，风险高）。
- **首包 ≥4 字节**：`0x1de5c cmp r0,#4; popne`；<4 字节及 0 长包静默退出且无应答。
- **证据更正**：“能改队列的只有 cmd 0x1d/0x2a”不准确——`0x22290` 只有 `0x22074`（arg=2 初始化）与 `0x225bc`（key `0x1d`）；key `0x2a` 的 `0x225e8→0x2448c` 只改端点表 `c010f0dc`、不碰 `c0107b18`。
- **已排除**：特定首字节/长度/魔数触发 0x12；中断直接投递 0x12/调用 `0x1ddf4`；事件队列投递 0x12；数据先转事件再进 `0x1ddf4`。

### 1.3 控制传输

- **没有任何控制请求写 `c0107b18` 或 `0x21000148`**：标准 `0x22168`/`0x230a8`（跳表 `0x230e8`：0 GET_STATUS→`0x23254`、1 CLEAR_FEATURE→`0x231a8`、2/4/6/7→`0x23424` stall、3 SET_FEATURE→`0x232c0`、5 SET_ADDRESS→`0x23174`、8 GET_CONFIGURATION→`0x233ec`、9 SET_CONFIGURATION→`0x230f4`、10 GET_INTERFACE→`0x233f4`）、GET_DESCRIPTOR `0x1e798`、SET_CONFIGURATION `0x230f4`、SET_INTERFACE `0x23040`、class `0x22130`（`c0107b0c=0`→`0x22120` stall）、vendor `0x2225c`（仅 bRequest `0xB0` 被接受，`0x22258` 原始字 `e12fff1e` = `bx lr` 空操作，不调 `0x23d58` status、不碰队列）均不写事件队列/状态寄存器。
- **`c0107b0c` 确为 0**：`0x1e158-0x1e180` 以 r1=3 调 `0xfb90(sp+0xc)` 按 word 清 12 字节（覆盖 `sp+0xc..sp+0x17`），随后写 `[sp+0xc]=0x1e798`、`[sp+0x10]=0x1e8bc`，`[sp+0x14]` 保持 0 → `0x22348` 写入 `c0107b0c=0`。**不是未初始化栈值**。
- **SET_FEATURE 只造出无效果的 `0x1f`**：`bRequest=3`、`bmRequestType=0`、`wValue` 低字节=2、`wIndex` 低字节=0 时 `0x23318→0x23330` 置 `c01084ee=1`；`0x22db8` 在 r4==0x10 且 `c01084e9&1==0` 且 `c01084ee!=0` 时返回 `0x1f`；`0x1e1f4` 调 `0x1ea5c(3,3)`，key 3 不在 `0x35638` 表 → `0x2261c mvn r0,#0` 返回 -1，无副作用。
- **EP3 只存在于模板**：描述符构建 `0x1e730-0x1e780` 只按接口 `bNumEndpoints` 拷贝端点（模板 `0x347a4`=2），`0x1e724-0x1e72c` 的 EP3 bInterval 分支要求 `bNumEndpoints>=3` 不执行，`*len=0x20`；但 `SET_CONFIGURATION(wValue≠0)` 在 `0x2314c-0x23160` 无条件调 `0x2460c(1)(2)(3)`，`SET_INTERFACE(wIndex≤3, 0x23048 cmp r5,#3; bhi stall)` 在 `0x23054-0x23068` 同样调三连；`0x2460c(3)` 按端点表 idx3=(type=2,dir=1,hw=2) 配 IN EP3（64B，类型码 0x23），只是不写进描述符。主机只用 EP1/EP2，不要碰 0x83。
- **0x22e3c 返回值集合**：`{0x10,0x12,0x30,0x31}`（`0x1f`/`0x20` 是 `0x22db8` 对 `0x10` 的改写）；`0x22f20 moveq r0,#1` 随即被 `0x22f2c mov r0,r4` 覆盖（无 1）。
- **已排除**：控制请求投递 0x12；事件队列注入；事件 0x11 生产者；vendor `0xB0` 入口；class 回调未初始化导致随机 `blx`；EP3 出现在配置描述符；512B 由 `c010f074` bit6 决定。

### 1.4 事件循环

- `0x22e3c` 的返回值来源：`0x22e74 mov r4,#0x10` 初值；`0x22ea4 movne r4,#0x30`（`[0x2100014c]` bit1）；`0x22ec4 mov r0,#0x31`（bit2）；`0x22f10 movne r0,#0x12`（`[0x21000148]&0xff`）；默认 `0x22f2c mov r0,r4`。它只读寄存器块 `0x21000120`（+0x24=0x21000144、+0x28=0x21000148、+0x2c=0x2100014c）与 USB 软件标志，不接触按键/电源/定时器（`0x22bd4` IRQ 处理只操作 0x21000144/0x2100014c/0x21000328 并设 RTOS 事件标志）。
- **事件循环分支**：`0x1e1cc mov r0,r4; 0x1e1d0 mov r1,#1; bl 0x1ea5c` → `0x1e1d8 subs r0,#0x11; beq 0x1e19c`（→`0x1e1c8`，r1=2）→ `0x1e1e0 subs r0,#1; beq 0x1e1a8`（0x12）→ `0x1e1e8 cmp r0,#0xd`（0x1f）→ `0x1ea5c(3,3)`；≥0x20 忽略。
- **队列恒定初始化**：`0x1e0b8 bl 0x1ea08(3)` → `0x223d8(3)` → `0x2240c bl 0x2203c` → `0x22070 mov r0,#2; 0x22074 bl 0x22290`（`0x222c0-0x222dc` 写 count=0、state=0、两槽=0x10），在进循环前执行。`0x22290` 语义：orig 0→state=1；1→state=0；2→count=0/state=0/槽=0x10。`0x222e4` 仅 state==1 入队；state=1 只来自 key `0x1d`（`0x225b8→0x225bc`），所有 `0x1ea5c` 调用点 r1 ∈ {0,1,2,3,0xe,0x14,0x2e}，无 `0x1d`。
- **证据更正**：`0x222304` 是 `cmp r1,#2`、`strlt` 在 `0x222308`；`0x22e3c` 并非“全程只读”（还写 `[r5]`=0x21000120、`[r5+0x2c]`=0x2100014c ack，经 `0x24520` 写 0x21000130，经 `0x22b28→0x22a4c` 写 `0x300b0000`/`0x30002270`），但不读帧缓冲、无长度比较；“0x11 无生产者”仅就 `0x1ea5c` 事件值而言（0x11 在别处仍作为命令返回值，如 `0x1d96c`）。
- **已排除**：按键/电源/定时器触发；事件队列投递；事件 0x11 host 触发；EP0 控制传输触发 0x12；`0x21000148` 由固件写入。

### 1.5 描述符对照

- **真机 raw 50 字节**（`/sys/bus/usb/devices/3-9/descriptors`，本轮实测）：
  `12 01 00 02 ff ff ff 40 6b 29 01 00 b0 f8 01 02 03 01 | 09 02 20 00 01 01 00 c0 01 | 09 04 00 00 02 ff ff ff 00 | 07 05 01 02 00 02 00 | 07 05 82 02 00 02 00`
- **主机可见枚举字段全部确认**：VID:PID=296b:0001、FF/FF/FF、`bMaxPacketSize0=64`、`bcdDevice=0xf8b0`、iManufacturer=1 `XACTI` / iProduct=2 `XACTI DSC (for BOOT)` / iSerial=3 `000000000000`、`bNumConfigurations=1`；单配置 `wTotalLength=0x20`、`bNumInterfaces=1`、`bConfigurationValue=1`、`bmAttributes=0xc0` 自供电、`MaxPower=2mA`；接口 0/alt0、`bNumEndpoints=2`、FF/FF/FF；EP 0x01 Bulk OUT 512、EP 0x82 Bulk IN 512、bInterval=0；**无 EP3 0x83**。注意：`lsusb -v` 因无权限打不开设备（首行 `Couldn't open device`），数据来自 sysfs，未发控制传输；设备限定符（type 6）/other-speed（type 7）/GET_STATUS/LANGID 原始字节未在本轮实测。
- **模板**：设备模板 `0x34790`=`12 01 00 02 ff ff ff 40 6b 29 fe ff 00 01 01 02 03 01`（PID 模板 0xfffe，运行时补丁）、接口 `0x347a4`=`09 04 00 00 02 ff ff ff 00`、端点 `0x347bc`=`07 05 01 02 40 00 00 00` / `07 05 82 02 40 00 00 00`（+`07 05 83 03 40 00 64 00` 只在模板，不进配置描述符）。
- **推翻 512/64 机制**：`0x22bc0`（`ldr r1,lit@0x236f0=0x21000100; ldr r0,[r1]; lsl #0x19; lsr #0x1f`）读的是 MMIO `0x21000100` bit6，不是 `byte[c010f074]`（后者字面量在 0x236ec，由 `0x229c8/0x22abc/0x22cd0/0x23524/0x237dc` 引用）。type 2 配置请求下 `0x1e68c mov r8,r0` 不取反；`0x1e708-0x1e718 cmp r8,#1; moveq r3,#0x200; movne r3,#0x40` → **bit6==1 → 512**（真机 512 ⇒ 枚举时 bit6=1）；只有非 type2（type7）走 `0x1e6a8-0x1e6b0` 反相。`0x22b9c` 把 bit6 缓存到 `byte[c01084ef]`。`usb_desc.md:115-116` 既写错地址又写反；`usb_desc.md:121-122` 的“实际发出 40 00”与真机 `00 02` 不符。
- **bcdDevice=f8b0 来自未初始化栈**：`0x1e11c` 的 `0x0001296b` 仅写 `sp+0x18..0x1b`（4 字节），字符串从 `sp+0x1e` 开始，全程无写 `sp+0x1c`；`0x1e43c-0x1e448` 读 `[r4+4]=[sp+0x1c]` 写入 `c0035e30`（字面量仅 `0x1e80c`，引用点 `0x1e43c`、`0x1e54c`），`0x1e554-0x1e558` 写入设备描述符 offset 0xc。与旧“未初始化栈”说法一致（不是模板 0x0001，也不是默认 0x0100）。
- **bInterval 0x0b/0x64 只写 EP3 槽**：`0x1e71c/0x1e720` 只写 EP1/EP2 的 wMaxPacketSize（偏移 4/0xc）；`0x1e724-0x1e72c` 仅在 `bNumEndpoints>=3` 时把 ip 写入偏移 0x16（EP3）；真机 EP1/EP2 bInterval=0。
- **已排除**：配置描述符含 EP3；`c010f074` bit6 决定 512；“512 分支改 EP1/EP2 bInterval”；bcdDevice 为模板/默认值。

### 1.6 外部资料

- **平台**：小蚁 M1 是 Xacti 代工的 **EV9x / ARM926**，不是 Ambarella/Novatek（两镜像搜 `Ambarella`/`Novatek` 0 命中）。本地字节：BOOT.BIN `0x34470` `EV9X`、`0x344a8` `PURENAND`、`0x35985` `Copyright (c) 2009-2010 Tokyo Electron Device Ltd.`、`0x36140` `PTBL LENGTH=4096  C59Y1 VER=C59Y1-70 SUM=5181`；IPL.BIN `0x10d7f` `PureNAND IPL ev9x-v1.8t.r1864 (Mimasaka)`、`0x10f68` `ARM926`、`0x11188` `BCH2K124`。
- **公开资料**：DeviceHunt 的 VID 296B 只登记 Xacti Corporation（唯一设备 296B:3917 CX-WE100），无 296B:0001；`protyposis/yi-mirrorless-firmware-tools`（M1 C59Y1、X-A10 C5932、EV9x_DevEnv）、`echeetah/yi-m1-open-firmware`（MAIN 固件同一 USB 栈 `0x2eccf4` 读 `0x21000148`，低字节非零返回 `0x12`）、`zeroa234/XIAOYI_M1`（明确“未证实可依赖的外部救砖入口”）均无 EV9x SDK/USB 升级协议；富士 X-A10 官方更新只走 SD 卡（`FWUP0012.DAT`，无 USB 步骤）。
- **模式入口不在主机侧**：IPL 按开机原因寄存器（`0x22000308`/`0x2200030c`/`0x22000314`/`0x22000310`，IPL `0x7834`、`0x7588`）选 BOOT；BOOT 内 hostcomm Key Event 消息由 `0x2622c` 从 RTOS 队列取（`0xb944`→`0xb9c8`→`0xb5a8`），不是 USB；`0x22000-0x247ff` 未见投递 Key Event 的代码。设备已枚举为 `XACTI DSC (for BOOT)` 说明入口条件已满足，主机只剩协议会话。
- **已排除**：Ambarella/Novatek；存在厂商控制请求/魔法字节唤醒 hostcomm；SD 路径失败因文件名不一致（BOOT 找的正是 8.3 名 `BOOTFIRM   `+`FIRMWAREBIN`，`0xd68c`/`0xd1ac`）；公开渠道有 EV9x 手册/USB 升级工具。
- **检索限制**：外网受限（DuckDuckGo/Brave/Mojeek/Yahoo 连接失败、Baidu 验证码、Bing RSS 对长尾词无效），有效来源仅 GitHub API、DeviceHunt、富士官网直连与两仓库 zip 快照；YI 官方固件页本轮 404。

## 2. 被推翻 / 更正的旧说法（汇总）

> 均不推翻“0x12 由 0x21000148 低字节触发”的主结论。

1. **`usb_desc.md` §4.1/§6（:115-116、:162-165）**：说 512B 由 `byte[c010f074]` bit6 决定、`bit6==0` 才 512，且“仅此一处引用该字面量”。**推翻**：`0x22bc0` 读的是 MMIO `0x21000100` bit6（lit@0x236f0）；type2 下 bit6==1 → 512（type7 反相）；`c010f074` 还被 `0x229c8/0x22abc/0x22cd0/0x23524/0x237dc` 引用。真机 512 对应 bit6=1。
2. **`usb_desc.md:121-122`**：“实际发出的配置描述符（type 2）”写 `40 00`。**推翻**：真机 raw 为 `00 02`（512）。
3. **“模板 0x347bc 与 wMaxPacketSize 0x0200 对应”**：**推翻**。模板是 `0x40`；512 是运行时按 `[0x21000100]` bit6 重写（真机 sysfs=0200）。
4. **“512 分支使 EP1/EP2 的 bInterval 变为 0x0b/0x64”**：**推翻**。`0x1e71c/0x1e720` 只写 wMaxPacketSize；ip 只写入偏移 0x16（EP3 槽），`bNumEndpoints=2` 时 `0x1e724-0x1e72c` 不执行。
5. **“bRequest 0xB0 的回调 `c0107b0c` 来自未初始化栈”/`usb_desc.md:21`“未初始化栈值”**：**推翻**。`0x1e158-0x1e180` 用 `0xfb90(sp+0xc,3)` 清零 12 字节，`c0107b0c=0`；`0x2225c→0x22258` 是 `bx lr` 空操作，与 `c0107b0c` 无关（后者只属 class 分支 `0x22130`）。
6. **“能改事件队列的只有 cmd 0x1d/0x2a”**：**更正**。key `0x2a` 的 `0x225e8→0x2448c` 只改端点表 `c010f0dc`；`c0107b18` 只被 `0x2231c/0x22290/0x222e4` 访问，`0x22290` 只有 `0x22074`(2) 与 `0x225bc`(key 0x1d) 两个调用点。
7. **“0x1ea5c 调用点 r1 集合 {0x14,0,0xe,1,3}（无 0x2e）”**：**更正**。补上 `0x2e`（`0x1e668→0x1e2ec→0x1e2f4`），仍无 `0x1d`；且 `0x1e1f4` 是条件 `bleq`，直接 BL 扫描只有 7 处，计入后共 8 处。
8. **“0x230f4 wValue≠0 分支置 `c0107b04` bit7”**：**更正**。`0x23140-0x23148` 置的是 `[0x21000104]` bit7（r5=lit@0x23740）。
9. **“0x1e19c 的 0x11 分支 / 事件 0x11 有生产者”**：**排除**。`0x22e3c` 只返回 `{0x10,0x12,0x30,0x31}`（`0x1f/0x20` 由 `0x22db8` 改写），无 0x11。
10. **“0x22f20 moveq r0,#1 是返回值之一”**：**更正**。它随即被 `0x22f2c mov r0,r4` 覆盖。
11. **“0x22e3c 全程只读”**：**措辞更正**。它写 `[r5]`(0x21000120)、`[r5+0x2c]`(0x2100014c ack)、`0x21000130`、`0x300b0000`/`0x30002270`；但仍不读帧缓冲、无长度比较。
12. **`usb_desc.md:118` 的 `0x2396c/0x23970/0x23974` 地址偏移**：分析员写成 `0x23970/74/78`（偏 4）；实际 `0x2396c mov r0,#1`、`0x23970 bl 0x2387c`、`0x23974 bl 0x23c7c`。
13. **`HANDOFF.md` 旧“主机→设备 `0x00`/`0xFF`=轮询”**：**无固件依据，不要发**。固件没有“控制请求→0x12”路径；首帧就是普通 hostcomm 帧（≥4 字节）。
14. **`hostcomm.md` §9 疑点 3“USB 事件 0x12 的主机侧触发方式未完全追踪”**：**已解决**（见本文件 §0/§1）。

## 3. 真机实测记录（2026-12-25，本轮已确认，可直接当事实用）

**范围**：只发送了 hostcomm 只读命令帧（cmd 4/`0x1A`、cmd 1/`0x12`）与收尾字节 `0x06`；**未发送 cmd 0/3/5 或任何写路径帧**，未修改 `BOOT.BIN` / `disasm0.py`。`probe_296b_linux.py` 在本轮实测过程中修了两个 bug（见 3.4）。

### 3.1 设备与权限（本轮复核）

- `lsusb -d 296b:0001` → `Bus 003 Device 004: ID 296b:0001 Xacti Corporation XACTI DSC (for BOOT)`；High Speed（sysfs `speed=480`）。
- EP1 OUT `0x01` bulk 512、EP2 IN `0x82` bulk 512；接口 `bNumEndpoints=2`；**配置描述符里没有 EP3**（与 §1.5 一致）。
- `/dev/bus/usb/003/004` 默认 `root:root 0664`，`sudo` 需要密码；本轮用 `chmod 0666` 临时放开（实测时 `ls -l` 为 `crw-rw-rw-`）。udev 规则 `99-xacti-296b.rules` 已写好但**未安装**；重插相机后需要重新装规则或再 `chmod`。

### 3.2 触发链实测确认

主机往 **EP1 OUT 发一个 bulk 包**（整帧），固件即进入 hostcomm 会话 `0x1ddf4`：
- 静态对应：OUT 完成置位 `0x21000148` 低字节 → `0x22e3c` 在 `0x22f08-0x22f14` 返回 `0x12` → `0x1e1b8 bl 0x1ddf4`（见 §1.1）。
- 本条实测把静态结论闭环：**之前记的“硬件语义未实测”这个最大残余风险已排除**（EP1 OUT 完成确实置位并触发事件 `0x12`；`0x21000138` 未门控接收；无需先发控制请求或轮询字节）。

### 3.3 帧格式与实测字节

主机→设备帧（实测确认）：
`1B 43 <u16 L LE> <payload> <u16 sum16 LE>`，总长 L+6。**必须整包一次写出**。
设备→主机应答帧（实测确认）：
`03 <seq> <u16 L LE> <payload> <u16 sum16 LE>`，sum16 = payload 逐字节 16 位和。两条实测应答 seq 均为 `00`。

两条只读帧均通过：
- **cmd 4 / sub `0x1A`**：发 `1B 43 02 00 04 1A 1E 00`（8 字节）→ 收 `03 00 0A 00 56 65 72 2D 42 4F 4F 54 61 00 EF 02`（16 字节；payload `Ver-BOOTa\0`，sum16 `0x02EF`）。
- **cmd 1 / tag `0x12`**：发 `1B 43 02 00 01 12 13 00`（8 字节）→ 收 `03 00 04 00 01 00 00 00 01 00`（10 字节；payload u32 LE = 1，sum16 `0x0001`）。

**会话收尾（实测）**：读完应答后必须向 EP 0x01 发 1 字节 `0x06`；下一条命令要作为**新的 bulk OUT 包**重新触发一次 `0x12`（第二条帧 `1B 43 02 00 01 12 13 00` 就是按这种方式发的，通）。

**裸单字节语义**（旧笔记 + 本轮印证）：`0x06`=ACK、`0x15`=重试、`0x11`=命令错误（未知命令/参数）、`0x18`=数据/状态错误。

### 3.4 两个坑与探测脚本修掉的 bug

**坑：帧必须整包发送**。拆成「4 字节头 + L+2」两次 bulk 写，固件回裸字节 `0x11`（命令错误），拿不到应答帧。静态读路径是两次读（`0x1de30-0x1de3c` 读 4 字节头 + `0x1df74-0x1df80` 读余下），但这**不表示**主机可以分两次写；实测必须在一次 `dev.write` 里写完整帧。

**`probe_296b_linux.py` 本轮修的两个 bug**：
1. **只读守门误读帧头**：旧 `assert_readonly_frame` 把 `frame[0]`（帧头 `0x1B`）当成了命令码，导致**任何帧都被拒**。现改为检查 `frame[0]==0x1B && frame[1]==0x43` 后取 `frame[4]`（命令码）/`frame[5]`（子命令/tag），仍只放行 cmd 4/`0x1A` 与 cmd 1/`0x12`，拒绝 cmd 0/3/5（见 `probe_296b_linux.py:43-62`）。
2. **`send_frame` 拆包发送**：旧实现把帧拆成 4 字节头 + 4 字节 payload 两次写，实测固件回裸 `0x11`。现改为单次 `dev.write(EP_OUT, frame)` 整包写出（见 `probe_296b_linux.py:65-69`）。

另：脚本现在默认只发第一条只读帧，加 `--both` 才发第二条（见 `probe_296b_linux.py:91, 196-198`）；内置守门仍拒绝 cmd 0/3/5。

### 3.5 实测命令与结果

本轮真机实测由执行者确认的事实（字节级）：
```text
$ lsusb -d 296b:0001
Bus 003 Device 004: ID 296b:0001 Xacti Corporation XACTI DSC (for BOOT)

发送（EP1 OUT，整包）：1b 43 02 00 04 1a 1e 00
收到（EP2 IN）：       03 00 0a 00 56 65 72 2d 42 4f 4f 54 61 00 ef 02   → Ver-BOOTa\0，sum16 0x02EF，通过
收尾（EP1 OUT）：      06

发送（EP1 OUT，整包）：1b 43 02 00 01 12 13 00
收到（EP2 IN）：       03 00 04 00 01 00 00 00 01 00                  → u32 LE = 1，sum16 0x0001，通过
收尾（EP1 OUT）：      06
```
> 注：实测时设备节点已被临时 `chmod 0666`；文档整理时（同为 2026-12-25）复核 `ls -l /dev/bus/usb/003/004` 为 `crw-rw-rw- 1 root root`、`lsusb -d 296b:0001` 仍显示上述设备，但文档整理这一轮**未重跑** `probe_296b_linux.py`（未发送任何 USB 数据）。上面 `--probe` 脚本的 `parsed` 打印格式可按 `probe_296b_linux.py:72-80, 178-184` 对照，其 `meta=(flag,seq,plen,tail,sum)` 应分别为 `(3,0,10,0x02EF,0x02EF)` 与 `(3,0,4,0x0001,0x0001)`。

### 3.6 整理本文档时的只读复核（未发 USB 数据）

```text
$ ls -l /dev/bus/usb/003/004
crw-rw-rw- 1 root root 189, 259 12月25日 19:21 /dev/bus/usb/003/004

$ lsusb -d 296b:0001
Bus 003 Device 004: ID 296b:0001 Xacti Corporation XACTI DSC (for BOOT)

$ ls -la m1-usb-rescue-portable/_extract/usb_notes/
... probe_296b_linux.py 10996 12月25日 19:21；99-xacti-296b.rules 515 12月25日 17:49；event12.md ...
```

## 4. 未解决 / 残余风险

- ~~**硬件语义未实测**（最大残余风险）~~：**已实测排除**（2026-12-25，见 §3.2）。EP1 OUT 单个 bulk 包完成即触发事件 `0x12` 并进入 `0x1ddf4`，`0x21000138` 未门控接收；每条新命令作为新 bulk OUT 包都能重新触发（包括第二条只读帧）。寄存器置位/自动清零的具体硬件行为未单独测量，但对使用方式无影响。
- **`0x21000148` 每端点 2 位中哪一位是 OUT / IN**、bit `0x10+hw` 的确切语义未确认；只确认 `0x23c7c` 任一位置位即视为该端点有完成事件，`0x24374` 等用 bit(16+hw)。不影响当前用法。
- **`0x22e3c` 抢占**：到 `0x22f08` 前会先处理 `[0x2100014c]` bit1/bit2（返回 `0x30`/`0x31`）与 `[0x21000144]` bit0（EP0 控制→`0x220f0`）；实测时未出现抢占，但若恰有控制请求会抢占本轮。
- **EP0 枚举流量是否也置位 `0x21000148` 低字节**：静态未定；实测设备已枚举状态下无影响，不影响 EP1 OUT 数据触发 `0x12`。
- **ZLP / 自动清零**：0 长 Bulk OUT 是否置位 bit0/1、`0x23ccc` 从 FIFO 读完后位是否自动清零，未单独测；实测连续多个新 bulk OUT 包（两帧 + 收尾）都正常，未发过 ZLP，**不要发 ZLP**。
- **端点映射表 `c010f0dc`**：写入函数 `0x2448c` 的 syscall 0x2a 在 BOOT.BIN 中无可达调用点，`logical EP1 → hw EP 几` 只能据默认表 `0x35654` entry1=(1,0,0) 推断为 hw0；实测触发成功与该映射一致。
- **长帧的缓冲续读**：`0x1ddf4` 对 8 字节只读首帧的两次读（4+4，经 `0x238e0` 缓冲续读）**已实测工作**；写路径数据帧（首包/续包/末包，最大 `sl ≤ 0x8000`）的续读路径与错误分支未实测，属写路径未验证部分。
- **写路径整体未验证**：cmd 0（unlock `0x0FEDBEBE`）、cmd 3/5（数据帧）、`CheckFirm(1)`/`TransFirm(1)` 写 flash 只在静态分析中，真机从未发送；三份分析原复核“证据不足”。发写命令前需用户确认不可逆风险并提供官方 `firmware.bin`。
- **`0x21000100` 寄存器归属**、其 bit6 是否在所有情况下严格等价于“当前 High Speed”未确认（只读帧与端点 512 实测一致）。
- **bcdDevice 0xf8b0 是否每次枚举稳定**未测（需复位/重新枚举）。
- **外部资料**：EV9x/ASDK-00142 搜索为死路；TED 2009-2010 版权对应的中间件无公开文档；YI 官方固件页本轮 404。

## 5. 首轮静态复核实跑命令与结果（供复核，2026-12-25 早先）

```text
$ .venv/bin/python -I m1-usb-rescue-portable/_extract/disasm0.py m1-usb-rescue-portable/_extract/dump/BOOT.BIN 0x1e090 0x1e2c0
退出码 0，77 行；首几行：01e090 push {r4, r5, lr} / 01e094 sub sp, sp, #0x198 / ... / 01e0b0 bl #0x21fbc

$ ... disasm0.py .../BOOT.BIN 0x22e3c 0x22f34
022e40 ldr r5,[pc,#0x8e0]   lit@023728=21000120
022f08 ldr r0,[r5,#0x28]
022f0c tst r0,#0xff
022f10 movne r0,#0x12
022f14 popne {r4, r5, r6, pc}
022f2c mov r0,r4（默认 0x10）

$ ... disasm0.py .../BOOT.BIN 0x1e1cc 0x1e1f8
01e1d4 bl #0x1ea5c；01e1d8 subs r0,r0,#0x11；01e1e0 subs r0,r0,#1；01e1e4 beq #0x1e1a8；
01e1b8 bl #0x1ddf4；01e1c8 bl #0x1ea5c

$ ... disasm0.py .../BOOT.BIN 0x1de30 0x1de64
01de38 mov r1,#4；01de3c bl #0x226dc；01de5c cmp r0,#4；01de60 popne

$ ... disasm0.py .../BOOT.BIN 0x230f4 0x23170
02314c mov r0,#1；023150 bl #0x2460c；023154 mov r0,#2；023158 bl #0x2460c；02315c mov r0,#3；023160 bl #0x2460c

$ ... disasm0.py .../BOOT.BIN 0xb5b0 0xb620
00b604 ldrb r0,[r4,#5]；00b608 cmp r0,#0x54；00b610 add r0,pc,#0x16c -> 00b784；00b618 mov r0,#3；00b61c bl #0x1e090

$ .venv/bin/python -I -c "…扫描字面量与 raw words…"
literal 0x21000148 -> 仅 0x243bc；0x23728=0x21000120；0x24930=0x21000138
words 0x22f08/0c/10 = e5950028 e31000ff 13a00012

$ .venv/bin/python -I -c "…BL 扫描…"
callers of 0x1ddf4: ['0x1e1b8']；0x1e090: ['0xb61c']；0x22e3c: ['0x22dc0']；0x22db8: ['0x224e4']
0x1ea5c 直接 BL: 0x1df34/0x1df68/0x1e180/0x1e1b4/0x1e1c8/0x1e1d4/0x1e2f4（+ 条件 bleq 0x1e1f4，共 8 处）

$ lsusb -d 296b:0001
Bus 003 Device 004: ID 296b:0001 Xacti Corporation XACTI DSC (for BOOT)

$ ls -l /dev/bus/usb/003/004
crw-rw-r-- 1 root root 189, 259 … /dev/bus/usb/003/004

$ sysfs 3-9：bConfigurationValue=1 speed=480 bNumInterfaces=1 bcdDevice=f8b0
接口 3-9:1.0 driver 为空；ep_01 Bulk out wMaxPacketSize=0200；ep_82 Bulk in wMaxPacketSize=0200

$ xxd /sys/bus/usb/devices/3-9/descriptors
50 字节：12 01 00 02 ff ff ff 40 6b 29 01 00 b0 f8 01 02 03 01 | 09 02 20 00 01 01 00 c0 01 |
09 04 00 00 02 ff ff ff 00 | 07 05 01 02 00 02 00 | 07 05 82 02 00 02 00

$ .venv/bin/python -I m1-usb-rescue-portable/_extract/usb_notes/probe_296b_linux.py --info
无法打开 296b:0001 设备：当前用户对 /dev/bus/usb 设备节点没有权限（[Errno 13] Access denied (insufficient permissions)）；请先按交付说明安装 udev 规则并重插相机。
退出码 5

$ sudo -n true
sudo: 需要密码（退出码 1）

$ .venv/bin/python -I -c "import capstone, usb, usb.backend.libusb1; …"
Python 3.14.10；capstone 5.0.7；pyusb 1.3.1；backend=_LibUSB(libusb-1.0.so.0)
```

首轮静态复核时未运行项：`probe_296b_linux.py --probe`（当时按约束未发帧；**后续已在 §3 实测跑通**）、`lsusb -v`（无权限打开设备，未发控制传输）、任何写入 USB/设备的操作。

> 注：上面 `ls -l /dev/bus/usb/003/004` 显示 `crw-rw-r--` 是首轮复核时的状态；之后用临时 `chmod 0666` 放开，当前为 `crw-rw-rw-`（见 §3.6）。

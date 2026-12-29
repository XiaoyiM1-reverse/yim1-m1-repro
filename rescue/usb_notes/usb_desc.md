# BOOT.BIN USB 模式描述符与枚举分析

依据：`_extract/dump/BOOT.BIN`（文件偏移 == 虚拟地址；ARM 小端）。所有结论均给出 BOOT.BIN 偏移。未修改 BOOT.BIN。

## 1. 入口与初始化 (0x1e090)

- `0x1e090` USB 模式入口：`push {r4,r5,lr}; sub sp,sp,#0x198`，参数 r0 -> r4。
- `0x1e09c-0x1e0b0`：`r0=1,r2=2,r3=0` 写入栈首 12 字节，调用 `0x21fbc(sp)`（平台/USB 服务初始化）。
- `0x1e0b4`：`0x1ea08(r4)` 探测服务号（0x1e090 参数为 3，走 `0x223d8(3)` -> `0x2203c`），返回非 0 则跳 0x1e194 退出（返回 -1）。
- `0x1e0c4-0x1e0d0`：`*(u32*)c0100050 = *(u32*)c010004c`（字面量池 0x1e108/0x1e0f4）。
- `0x1e118-0x1e148`：构造 0x60 字节描述符源结构（基址 sp+0x18）：
  - `0x1e11c ldr r0,=0x0001296b`（字面量 0x1e244 = 0x0001296b）`str r0,[sp,#0x18]` => VID=0x296B（[sp+0x18]）、PID=0x0001（[sp+0x1a]）。注意 [sp+0x1c]（bcdDevice 字段）**未被写入**，为未初始化的栈空隙（0x1e090 全程无写 sp+0x1c 的指令，字符串从 sp+0x1e 开始）。
  - `0x1e12c` strcpy(sp+0x1e, 0x1e23c) = `XACTI`（厂商串）
  - `0x1e138` strcpy(sp+0x9c, 0x1e248) = `XACTI DSC (for BOOT)`（产品串）
  - `0x1e13c/0x1e144-0x1e148` strcpy(sp+0x11a, 0x1e264) = `000000000000`（序列号串，字面量 0x00000102 作偏移）
- `0x1e150 bl 0x1e400`：把 VID/PID/bcdDevice 写到 c0035e2c/c0035e2e/c0035e30，并构造字符串描述符到 c01076f0 / c0107774 / c01077f8（见 §2）。
- `0x1e154 bl 0x1e918`：构造配置/接口/端点/设备/限定符描述符并注册到 c0107a8c（见 §3）。
- `0x1e158-0x1e180`：`0xfb90(sp+0xc, 3)`（0xfb90 为 bzero，r1=字节数，仅清零 3 字节），写 `[sp+0xc]=0x1e798`、`[sp+0x10]=0x1e8bc`（字面量 0x1e274/0x1e278），然后 `0x1e180 bl 0x1ea5c(r0=3, r1=0, r2=sp+0xc)`：经 `0x2247c` 服务 3/命令 0 -> `0x224c4` -> `0x22348` 将回调写入：
  - `c0107b14 = [sp+0xc] = 0x1e798`（GET_DESCRIPTOR 回调）
  - `c0107b28 = [sp+0x10] = 0x1e8bc`（GET_STATUS(设备) 回调）
  - `c0107b0c = [sp+0x14]`（未初始化栈值；该槽未被写入，且 c0107b0c 除注册外无其它字面量引用，属未使用回调）
- `0x1e184 bl 0x1ea34(r4)` 再次检查服务可用性；入口 `0x1e1cc-0x1e1f8` 是事件轮询循环：`bl 0x1ea5c(r4,1)` -> 服务 3 命令 1（`0x224d4` -> `0x2231c` 取事件队列，空返回 0x10）。
  - 返回 0x11（Power Up Event）-> 0x1e19c：`0x1ea5c(r4,2)`
  - 返回 0x12 -> 0x1e1a8：`0x1ea5c(r4,0xe,0)`; `bl 0x1ddf4`（USB 命令处理）; `0x1ea5c(r4,0xe,1)`
  - 返回 0x1f -> `0x1ea5c(r4,3)`（服务 3 命令 3 未在 0x35638 表中注册，返回 -1）

## 2. 0x1e400：VID/PID/bcd 写入与字符串描述符构造 (0x1e400-0x1e4ac)

- `0x1e408-0x1e414`：`*(c010ee78)=1`（标记已设置描述符）。
- `0x1e418-0x1e420`：`memset(c01076f0, 0, 0xe7)`。
- `0x1e424-0x1e438`：`*(u16*)c0035e2c = [r4+0]`(VID 0x296B)；`*(u16*)c0035e2e = [r4+2]`(PID 0x0001)。
- `0x1e43c-0x1e448`：`*(u16*)c0035e30 = [r4+4]`(bcdDevice；boot 路径 = 未初始化 [sp+0x1c])。
- `0x1e44c-0x1e460`：`0x1e358(r4+6, c01076f0)` -> 构造 string idx 1（`XACTI`），失败 r5=1。
- `0x1e464-0x1e478`：`0x1e358(r4+0x84, c0107774)` -> string idx 2（`XACTI DSC (for BOOT)`）。
- `0x1e47c-0x1e49c`：`0x1e3c4(r4+0x102, c01077f8)` -> 校验 ASCII 后 `0x1e358` 构造 string idx 3（`000000000000`）。
- `0x1e4a0-0x1e4ac`：r5>0 返回 -1，否则 0。
- 0x1e358（0x1e358-0x1e3c0）：写 `bLength = 2*len+2`、`bDescriptorType=3`，再调 `0x2a870`/`0x18b5c` 转 UTF-16LE。由此：
  - idx1 "XACTI"(5) -> `0c 03 ...` (12 字节)
  - idx2 "XACTI DSC (for BOOT)"(20) -> `2a 03 ...` (42 字节)
  - idx3 "000000000000"(12) -> `1a 03 ...` (26 字节)
- 0x1e3c4（0x1e3c4-0x1e3f8）：字符校验（字母数字），失败跳 0xe27c 返回 -1。

## 3. 0x1e918：描述符 RAM 结构构建 (c010ee80 区)

`0x1e918 push {r4,r5,lr}`，`r5 = c010ee80`（0x1e9e4 字面量），`r6 = r5+0x10 = c010ee90`，`r4 = r5+0x4c = c010eecc`。

- `0x1e92c-0x1e954`：memset 若干区域。
- `0x1e958-0x1e964`：`memcpy(c010eea8, 0x34790, 0x14)` — 设备描述符模板（20 字节，含 2 字节填充）。
- `0x1e968-0x1e978`：写设备限定符 `0a 06 00 02 ef 02 01 40 01 00` 到 c010eebc..c010eec5（`0x0200060a`@c010eebc、`0x400102ef`@c010eec0、u16 1@c010eec4）。
- `0x1e980-0x1e990`：写 `0x00200209`@c010eecc、`0xc0000101`@c010eed0、`0xc0000101`@c010eedc（字面量 r4=c010eecc 和 lr=0xc0000101）。
- `0x1e994-0x1e9a8`：`0x00200709`@c010eed8(其他速度配置头)、`c010ee80` 指针@c010eeec（接口表指针回填）、`bMaxPower=1`@c010eed4 和 @c010eee0。
- `0x1e9ac-0x1e9b4`：`memcpy(c010ee80, 0x347a4, 0xc)` — 接口描述符 9 字节 + 3 字节 0。
- `0x1e9bc`：`str r6,[r5,#0xc]!` -> `*(c010ee8c)=c010ee90`（接口条目 +0xc = 端点数组指针）。
- `0x1e9c0-0x1e9d4`：从 0x347bc 拷贝 24 字节端点描述符到 c010ee90..c010eea7。
- `0x1e9d8-0x1e9dc`：`r0 = c010eea8`（设备描述符对象），`bl 0x1e4b0`。

### 3.1 模板字节（0x34790-0x347e8）

- 0x34790 设备描述符模板（18B）：`12 01 00 02 ff ff ff 40 6b 29 fe ff 00 01 01 02 03 01`
  - bLength=0x12, bDescriptorType=1, bcdUSB=0x0200, bDeviceClass/SubClass/Protocol=FF/FF/FF, bMaxPacketSize0=0x40(64), idVendor=0x296B, idProduct=0xFFFE(模板值，运行时被补丁覆盖), bcdDevice=0x0001(模板值), iManufacturer=1, iProduct=2, iSerialNumber=3, bNumConfigurations=1
- 0x347a4 接口描述符模板（9B）：`09 04 00 00 02 ff ff ff 00`
  - bLength=9, type=4, bInterfaceNumber=0, bAlternateSetting=0, bNumEndpoints=2, class/subclass/protocol=FF/FF/FF, iInterface=0
- 0x347bc 端点模板（3×7B）：
  - `07 05 01 02 40 00 00` — bEndpointAddress=0x01(OUT EP1), bmAttributes=0x02(Bulk), wMaxPacketSize=0x0040(64), bInterval=0
  - `07 05 82 02 40 00 00` — bEndpointAddress=0x82(IN EP2), bmAttributes=0x02(Bulk), wMaxPacketSize=0x0040(64), bInterval=0
  - `07 05 83 03 40 00 64` — bEndpointAddress=0x83(IN EP3), bmAttributes=0x03(Interrupt), wMaxPacketSize=0x0040(64), bInterval=0x64(100ms)
- 0x347d4 设备限定符（10B）：`0a 06 00 02 ef 02 01 40 01 00`（代码以立即数写入，见上；与设备描述符 FF/FF/FF 不一致）
- 0x347e0 配置头模板（未直接引用字面量，代码以立即数写入）：`09 02 20 00 01 01 00 c0 01` / `09 07 20 00 01 01 00 c0 01`
- 0x3478c LANGID 描述符（4B）：`04 03 09 04` (0x0409)

### 3.2 0x1e4b0：对象注册与设备描述符补丁

- `0x1e4b8-0x1e4cc`：保存对象指针 `*(c0107a8c)=r0(c010eea8)`；`0x1e900` 返回 0,0 写入 c010ee70/c010ee74，c010ee7c=0。
- `0x1e4d0-0x1e52c`：若 `*(c010ee78)==0`（未先调用 0x1e400）则构造默认描述符源（0xfffe296b、bcdDevice=0x0100、`OEM  `、`Default Camera`、`000000000000`，0x1e81c/0x1e820/0x1e828/0x1e838）并调 0x1e400。Boot 路径已由 0x1e150 调用，故跳过。
- `0x1e530-0x1e558`：**补丁设备描述符**（描述符基址 = *(c0107a8c)=c010eea8）：
  - `[c010eea8+8] = *(u16*)c0035e2c` = VID 0x296B
  - `[c010eea8+0xa] = *(u16*)c0035e2e` = PID 0x0001
  - `[c010eea8+0xc] = *(u16*)c0035e30` = bcdDevice（来自 [sp+0x1c]，未初始化）
- `0x1e564-0x1e5b8`：遍历接口表，对每个接口的端点数组 `*(entry+0xc)` 把 `wMaxPacketSize` 固定写 0x40（`0x1e574` 写 [r1+4]、`0x1e578` 写 [r1+0xc] 即 EP1/EP2）；若端点类型 >=3 则 bInterval=0x64（`0x1e584`/`0x1e588`）。

### 3.3 运行时描述符内存布局（c010ee80 起）

- c010ee80: 接口描述符 `09 04 00 00 02 ff ff ff 00`（+填充）；c010ee8c = 端点数组指针 c010ee90
- c010ee90: EP1 `07 05 01 02 40 00 00 00`
- c010ee98: EP2 `07 05 82 02 40 00 00 00`
- c010eea0: EP3 `07 05 83 03 40 00 64 00`
- c010eea8: 设备描述符对象（18B，运行时为 `12 01 00 02 ff ff ff 40 6b 29 01 00 ?? ?? 01 02 03 01`，??=未初始化 bcdDevice）
- c010eebc: 设备限定符 `0a 06 00 02 ef 02 01 40 01 00`
- c010eec8: 指向 c010eecc（配置表条目）
- c010eecc: 配置描述符头 `09 02 20 00 01 01 00 c0 01`（wTotalLength=0x20=32, bNumInterfaces=1, bConfigurationValue=1, iConfiguration=0, bmAttributes=0xC0 自供电/无远程唤醒, bMaxPower=1=2mA）
- c010eed8: 其他速度配置头 `09 07 20 00 01 01 00 c0 01`
- c010eeec: 指向 c010ee80（接口表）
- c0107a8c: 指向 c010eea8（设备描述符对象）

## 4. 0x1e798：GET_DESCRIPTOR 回调（注册于 c0107b14）

- 由 `0x22168`（控制请求分发）在 bRequest=6（GET_DESCRIPTOR）时经 `0x221d0 blx r3` 调用，入参 `(buf=[c0107b10], &len, wValue)`。
- `0x1e798-0x1e7d4`：type=(wValue>>8)&0xff，index=wValue&0xff；置 `*(c010ee74)=1`；type 必须在 1..7，否则 0x1e8b4 返回 -1（stall）。
- 跳转表 0x1e7d8（7 字节：`01 2d 30 36 36 22 2d`，add pc,pc,r4,lsl#2 @0x1e7d4）：
  - type 1（设备）-> 0x1e7e0：从对象 c010eea8 复制 bLength(0x12=18) 字节，*len=18（`0x1e7ec ldrb r2,[r4]`）
  - type 2（配置）-> 0x1e890：`bl 0x1e634`，*len=总长
  - type 3（字符串）-> 0x1e89c：`bl 0x1e5c0(index)`
  - type 4/5（接口/端点）-> 0x1e8b4 返回 -1
  - type 6（设备限定符）-> 0x1e864：从对象+0x14 = c010eebc 复制 0x0a=10 字节，*len=10
  - type 7（其他速度配置）-> 0x1e890：`bl 0x1e634`（与 type 2 同一构建函数，wValue=0x0700 != 2 走其他速度配置头）
- 各分支成功返回 0，失败返回 -1（-1 被上层 `0x221d4` 判为 stall）。

### 4.1 0x1e634 配置描述符构建（0x1e634-0x1e794）

- 入参 r0=buf, r1=&len, r2=wValue, r3=index；`index >= bNumConfigurations(1)` 返回 -1（0x1e64c-0x1e65c）。
- `0x1e660-0x1e67c`：存 index 到 c010ee7c；r4 = 配置表条目 c010eecc；r0 = 0x1e2ec（实际是 `mov r0,#3; bl 0x1ea5c`，r1 沿用调用前的 `#0x2e`，即服务 3 命令 0x2e -> `0x22614` -> `0x22bc0`，返回 (byte[c010f074]>>6)&1，见 0x22bc0）。
- `0x1e680-0x1e6cc`：若 r6(=wValue)==2 -> 从条目 c010eecc 复制 9 字节配置头（bLength 0x09），否则从条目+0xc=c010eed8 复制 9 字节其他速度配置头。再复制接口描述符 9 字节（`0x1e6d8-0x1e6f8`，来自 c010ee80，len=[c010ee80]=9）。
- `0x1e6a8-0x1e6b0`：`r8 = (speed==1) ? 0 : 1`。
- `0x1e6fc-0x1e72c`：端点最大包长选择并写入端点数组：
  - 若 r8==1（speed!=1，即 c010f074 bit6==0）：**wMaxPacketSize=0x0200 (512)**，bInterval=0x0b
  - 若 r8==0（speed==1，即 c010f074 bit6==1）：**wMaxPacketSize=0x0040 (64)**，bInterval=0x64
  - `0x1e71c strh r3,[r2,#4]` 写 EP1；`0x1e720 strh r3,[r2,#0xc]` 写 EP2
  - `0x1e724-0x1e72c`：仅当 bNumEndpoints>=3 才写 EP3 的 bInterval；本固件 bNumEndpoints=2，不执行（EP3 保持 0x64）
- `0x1e730-0x1e780`：按 bNumEndpoints(=2) 逐个复制端点描述符（c010ee90, c010ee98）7 字节各一份。
- `0x1e784-0x1e78c`：`*len = 9 + 9 + 7*2 = 0x20 (32)`，与 wTotalLength=0x20 一致。
- 实际发出的配置描述符（type 2）：
  `09 02 20 00 01 01 00 c0 01 | 09 04 00 00 02 ff ff ff 00 | 07 05 01 02 40 00 00 00 | 07 05 82 02 40 00 00 00`
  （wMaxPacketSize 两处按上面的速度分支可能是 `40 00` 或 `00 02`；静态模板/0x1e4b0 初始值为 0x40）。
- type 7 仅首 9 字节换为 `09 07 20 00 01 01 00 c0 01`，其余相同。

### 4.2 0x1e5c0 字符串描述符处理（0x1e5c0-0x1e630）

- r0=buf, r1=&len, r2=index。先 `*len=0`。
- index==0：`0x1e5d8 memcpy(buf, 0x3478c, 4)` = `04 03 09 04`（LANGID 0x0409），*len=4。
- index 1..7：表基址 c010766c（0x1e850 字面量），步长 0x84（`r1 = r2*33*4`）；`ldrb r2,[entry]` 为 bLength，0 则失败；否则 memcpy 到 buf，*len=bLength。
  - idx1 -> c01076f0 `0c 03` + "XACTI" UTF-16LE
  - idx2 -> c0107774 `2a 03` + "XACTI DSC (for BOOT)" UTF-16LE
  - idx3 -> c01077f8 `1a 03` + "000000000000" UTF-16LE
  - idx>=4 -> 0 -> 失败。

### 4.3 0x1e8bc：第二个回调（GET_STATUS 设备）

- 代码 `0x1e8bc-0x1e8f0`：取配置条目 `*(obj+0x20)` + config_index*36 +7 的字节（bmAttributes=0xC0）；bit5(0x20)->返回值|2（远程唤醒），bit6(0x40)->返回值|1（自供电）。对 0xC0 返回 **1**。
- 由 `0x23254`（bRequest=0 GET_STATUS）分支在 bmRequestType==0x80（设备接收）时 `0x2328c blx r0` 调用，结果两字节返回 `01 00`。

## 5. 标准控制请求分发（主机枚举动作）

- `0x22168-0x22230`（由 `0x23438`/`0x234c4` 链路在控制传输事件中调用）：
  - `0x22174` 读 setup[1]=bRequest。
  - bRequest 0/1/2/3/5/8/9/10 -> 0x221fc -> `0x230a8`（标准请求处理）
  - bRequest 6（GET_DESCRIPTOR）-> 0x221b0：`0x221d0 blx r3`（回调 c0107b14 = 0x1e798），随后 `0x221dc-0x221f4` 把长度截到 `wLength`，`bl 0x23d58` 经控制端点发送数据。
  - bRequest 11（SET_INTERFACE）-> 0x22214 -> `0x23040`。
  - 其他 -> `0x22f84`（stall）。
- `0x230a8-0x23434`，bRequest 跳转表 0x230e8（11 字节：`5a 2f ce 75 ce 22 ce ce c0 02 c2`）：
  - bReq 0 GET_STATUS -> 0x23254：bmRequestType==0x80 -> 第二回调 0x1e8bc（返回 0x0001）；否则端点/接口状态（0x23298）。
  - bReq 1 CLEAR_FEATURE -> 0x231a8；bReq 3 SET_FEATURE -> 0x232c0
  - bReq 5 SET_ADDRESS -> 0x23174：用 wValue 低 7 位改地址寄存器，`bl 0x23d58(...,0)` 发 0 长度状态
  - bReq 8 GET_CONFIGURATION -> 0x233ec：返回当前配置值 1 字节
  - bReq 9 SET_CONFIGURATION -> 0x230f4：wValue(0x1) 写入当前配置；`0x23128` 写 0x81；`0x2314c/0x23158/0x23160` 依次 `bl 0x2460c(1),(2),(3)` 使能 EP1/EP2/EP3；`0x23d58(...,0)` 状态
  - bReq 10 GET_INTERFACE -> 0x233f4：wIndex 匹配则返回 alt=0
  - bReq 4/6/7 -> 0x23424 stall
- `0x22348`（回调注册）调用关系：`0x1e180 bl 0x1ea5c(3,0,&{0x1e798,0x1e8bc})` -> `0x1ea5c` -> `0x2247c` -> cmd0 处理器 `0x224c4` -> `0x22348`。

## 6. 端点与速度要点

- EP0：控制，地址 0，bMaxPacketSize0 = 0x40（64）。
- EP1 OUT 0x01：Bulk，wMaxPacketSize 静态 64；GET_DESCRIPTOR 时按 `0x22bc0` 返回（c010f074 bit6）在 64/512 间切换。
- EP2 IN 0x82：Bulk，同上 64/512；bInterval=0。
- EP3 IN 0x83：Interrupt，模板 wMaxPacketSize=0x40、bInterval=0x64(100ms)；**不出现在配置描述符中**（bNumEndpoints=2 只拷贝 EP1/EP2），但 SET_CONFIGURATION(1) 仍通过 `0x2460c(1..3)` 使能它（`0x2314c-0x23160`）。
- 0x22bc0 速度查询：`ldr r1,=[c010f074]; r0=[r1]; r0=(r0<<25)>>31` => 取 byte[c010f074] 的 bit6；仅此一处引用该字面量（0x236ec）。
- 0x347d4/0x1e918 的设备限定符写 0xef/02/01（IAD），而设备描述符/接口为 FF/FF/FF；设备限定符 class 是 0xEF。

## 7. 枚举结论（主机需要做什么）

1. 总线复位后通过默认控制管道（EP0, 64B）读设备描述符：GET_DESCRIPTOR(wValue=0x0100) -> 18 字节，VID 0x296B、PID 0x0001、bcdUSB 0x0200、class FF/FF/FF、bMaxPacketSize0 64、iManufacturer=1、iProduct=2、iSerialNumber=3、bNumConfigurations=1。
2. SET_ADDRESS。
3. GET_DESCRIPTOR 配置（wValue=0x0200，先 9 字节再按 wLength 读全 0x20 字节）：1 个接口（FF/FF/FF，bNumEndpoints=2），2 个 Bulk 端点（0x01 OUT、0x82 IN，wMaxPacketSize 64 或 512），自供电、2mA。
4. GET_DESCRIPTOR 字符串：idx0 -> `04 03 09 04`(0x0409)；idx1 -> "XACTI"；idx2 -> "XACTI DSC (for BOOT)"；idx3 -> "000000000000"。
5. 可选：GET_DESCRIPTOR 设备限定符（wValue=0x0600）-> 10 字节 `0a 06 00 02 ef 02 01 40 01 00`；GET_DESCRIPTOR 其他速度配置（wValue=0x0700）-> 同结构、type 7 头。
6. GET_STATUS(设备, bmRequestType=0x80,bRequest=0) -> `01 00`（自供电、无远程唤醒）。
7. SET_CONFIGURATION(1) 后 EP1/EP2/EP3 被使能（0x2460c(1..3)）。
8. 接口类 FF/FF/FF 无标准类驱动 -> Windows 报 Code 28；主机需先装/绑定 WinUSB/libusb 类驱动才能访问 Bulk 端点，之后按 BOOT 固件的 USB 命令协议（命令处理 0x1d900-0x1de00，事件 0x12 触发 `0x1ddf4`）通过 Bulk OUT EP1 发送、Bulk IN EP2 接收命令/数据（0x1dca0 分支：CheckFirm(1)@0xdcb4 -> TransFirm(1)@0x1dce8）。
9. 设备自描述的 bcdDevice 在 boot 路径来自未初始化栈 [sp+0x1c]（模板/默认路径为 0x0001 / 0x0100）；若主机读到的 bcdDevice 值异常，这是 BOOT.BIN 0x1e090 中 sp+0x1c 未初始化的原因（0x1e11c 的 0x0001296b 仅覆盖 sp+0x18..0x1b）。

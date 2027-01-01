# 写完 MAIN 后“红绿蓝循环 + 黑屏”的静态诊断记录（2026-12-25）

**适用对象**：小蚁 M1（XACTI DSC，VID:PID `296b:0001` 只属 BOOT 模式）在 2026-12-25 通过 BOOT USB 写完 MAIN 后能开机、但屏幕红/绿/蓝循环、随后黑屏、半按快门可唤醒的状态。
**方法**：对官方 3.2-cn 固件的解码镜像做静态反汇编/交叉引用 + 4 位独立复核（红绿蓝图案、启动流程、存储依赖、睡眠与唤醒）。**只做静态分析**：相机当时不枚举 USB，本轮未接实机、未跑仿真、没有 UART/日志通道。
**未改动**：未改 `probe_296b_linux.py`、`rehearse_no_write.py`、`flash_main.py`、`BOOT.BIN`、`MAIN.BIN`、`disasm0.py`；所有临时脚本在 `_extract/tmp/` 下（`rgb_*.py`、`zh_sleep/`、`startup/`、`storage/`、`reviewer/`、`rev_*/`）。
**配套文档**：`flash_attempt.md`（写入过程）、`README.md`（BOOT 按键与旧失败路线）、`HANDOFF.md`（协议/写序）、`event12.md`（事件 0x12）。

**本文档本轮（文档员）实际复核过的命令**（其余结论来自本轮四视角工作记录，已逐条标明来源）：

```bash
cd m1-usb-rescue-portable/_extract
../../.venv/bin/python -I tmp/base_check.py            # 节表/向量/ROM 映射
../../.venv/bin/python -I tmp/rgb_hex.py 0x52c0c0 0x40 # OSD 调色板
../../.venv/bin/python -I tmp/zh_sleep/dtext.py 0x2000 0x2040
../../.venv/bin/python -I tmp/zh_sleep/dtext.py 0x5304 0x5320
../../.venv/bin/python -I tmp/zh_sleep/dtext.py 0x23e8 0x2414
../../.venv/bin/python -I tmp/zh_sleep/dtext.py 0x33d14 0x33d44
# 用 tmp/rgb_img.py 的 read() 核对 0x5de178/0x20a38/0x20a24/0x20a10/0x83f578/0x3b120c/0x531200/0x54c34e/0x54c365 的字符串
# 读 dump/PTBL.BIN 记录 0x0c+0x18*12
```

---

## 0. 结论速览

| 项 | 结论 |
|---|---|
| 现象 | 写完 MAIN 后能开机；屏幕循环显示红/绿/蓝纯色背景、未进系统；随后屏幕变黑、电源指示灯仍亮；半按快门可唤醒；未插 SD 卡；主机侧 `lsusb` 无新设备；插 SD 卡断电重启现象不变 |
| MAIN 运行时基址 | **`0x00000000`**（解码后/执行视图）。原始打包文件在 `.secinfo` 的 `.ROM.*` 存储视图下以 **`0x10000000`** 为基（file offset + 0x10000000 = `.ROM.*` 地址） |
| MAIN 入口 | **`0x00002000`**（复位向量 0x0 处 `ldr pc,[pc,#0x18]` 取偏移 0x20 的字面量 0x00002000；恰为 `.text` 起始）。**confidence: high** |
| 图像来源 | 解码后的 3.2-cn MAIN：`.text@0x2000`、`.rodata@0x43f800`、`.data@0xc09b0000`，镜像 0-based VA（VA 与“镜像偏移”数值相同） |
| 诊断（likely） | 不是启动卡死、不是睡眠/存储故障。CPU/RTOS/显示驱动都在跑（启动链完整、面板 `INLX_30_103_LCD` 与 OSD 纯色调色板存在、能唤醒）；卡住的是 MAIN 起来后的某个“显示内容/模式”状态。最可能是残留持久化状态/模式不匹配或未完成的测试/更新状态，而不是 MAIN 核心启动链坏掉。**confidence: medium** |
| 下一步首选 | 干净 FAT32 卡根目录放官方 `FIRMWARE.BIN`（不是 `\BOOTFIRM\`），关机→插卡→开机，盯屏看是否出现 `FIRMWARE UPDATE` 文字画面 |
| 兜底 | 组合键（电源 ON，按住背面 ▷+○，装电池 1–2 秒）进 BOOT USB，`lsusb -d 296b:0001` 应出设备，再用 `flash_main.py` 重写官方 3.2-cn MAIN |

---

## 1. 现象

来源：`flash_attempt.md:41-50`（本轮写入记录）+ 用户描述。

1. 2026-12-25 通过 `usb_notes/flash_main.py --confirm-write --probe-after 240` 写 MAIN：解锁、713 个 `0x02` 续包、末包 `03 C9 00 1A` 均收到裸 `0x06`；随后设备从 USB 总线消失（`Errno 19 No such device`），`lsusb` 里不再有 `296b:0001`，`/dev/bus/usb/003/005` 消失。
2. 本次**只写 MAIN**（cmd `0x69` → PTBL area 5，base 扇区 `0x10200`，size 扇区 `0x23600`），与 BOOT（cmd `0x66` → area 4，base `0x200`）、IPL（cmd `0x64`）不重叠；这两个分区未碰。
3. 用户确认相机**能开机**（变砖时开不了机）。开机后：
   - 屏幕**循环显示红/绿/蓝纯色背景**，没有进入系统；
   - 随后**屏幕变黑，电源指示灯仍亮**；
   - **半按快门可唤醒**（黑屏只是可唤醒的息屏/关屏状态）；
   - **未插 SD 卡**；用户另实测插 SD 卡断电重启，现象不变；
   - 主机侧 `lsusb` **没有新设备**（正常工作的相机不会枚举成 `296b:0001`，那是 BOOT 模式专属；通常要在相机上选 PC/USB 模式才会枚举）。
4. 待回答的问题（当时记录在 `flash_attempt.md:49`）：红绿蓝循环是 LCD 测试图案还是启动自检卡住；黑屏是进入睡眠还是挂死。

---

## 2. MAIN 的加载基址与入口判断

### 2.1 结论

| 项 | 值 | confidence |
|---|---|---|
| 运行时/解码后镜像基址 | `0x00000000` | high |
| 入口 | `0x00002000` | high |
| 原始打包文件 `.ROM.*` 存储视图基址 | `0x10000000`（file offset + 0x10000000 = `.ROM.*` 地址） | high |

**两种“基址”不要混用**：执行视图（链接地址/向量字面量/外部资料地址）以 0 为基；若某个工具要的是“文件偏移→地址”的基址，它是 0x10000000，但那不是执行地址（见 §2.2 证据 5）。

### 2.2 依据

`dump/MAIN.BIN` 7,370,752 字节（0x707800），与 `official_3.2-cn/firmware.bin[0x100:0x100+0x707800]` 逐字节相同（`flash_attempt.md:4-5`、`README.md`；启动视角复核 `sha256sum`：fw `92b3f1fd…`、MAIN.BIN `c57a83a6…`）。

**【1】MAIN.BIN 自带节表给出运行时绝对地址**（文档员实跑 `tmp/base_check.py` 确认）

文件偏移 `0x1000` 起是 6 字段链表 `{next,name_ptr,addr,size,attr,x}`（name_ptr 为文件偏移）。关键项：

```
.vector   addr=0x00000000 size=0x44     (entry@0x1044)
.itcm     addr=0x00000080 size=0xec     (entry@0x1064)
.secinfo  addr=0x00001000 size=0x7a4    (entry@0x1084)
.syscall  addr=0x00001800 size=0xc      (entry@0x10d0)
.text     addr=0x00002000 size=0x43d438 (entry@0x10f4)
.rodata   addr=0x0043f800 size=0x570618 (entry@0x1114)
.data     addr=0xc09b0000 size=0x52e50  (entry@0x138c)
.bss      addr=0xc1400000 size=0x1bc1fc
```

`.ROM.*` 项（存储视图）：

```
.ROM.vector addr=0x10000000 size=0x44     x=0x1044
.ROM.text   addr=0x10002000 size=0x2f910c x=0x10f4
.ROM.rodata addr=0x102fb800 size=0x3eef74 x=0x1114
.ROM.data   addr=0x106ea800 size=0x1c819  x=0x138c
.ROM.prog   addr=0x10707800                (= 0x10000000 + 0x707800 文件长度)
```

逐节验证 `file[0x0:0x44] / [0x80:0x16c] / [0x1000:0x17a4] / [0x1800:0x180c] / [0x2000:0x2fb10c] / [0x2fb800:0x6ea774] / [0x6ea800:0x707019]` 与各 `.ROM.*` 的 `addr - 0x10000000` 完全对齐（`base_check.py` 的 “ROM mapping” 段输出）。→ 原始文件是 0x10000000 起的打包 ROM 视图；运行时各节链接在 0 基址。

**【2】向量表小地址是绝对地址、不需重定位**（`base_check.py` 实跑）

`0x20..0x3f` 的字面量为 `0x2000 / 0x21F8 / 0x22E0 / 0x2244 / 0x2290 / 0 / 0x5074 / 0x22DC`，全部落在 `.text` `[0x2000, 0x43f438)` 内（脚本输出全 `True`）；v0 目标 `0x2000` 恰为 `.text` 起始；v5(0x14) 是 `b .`（EAFFFFFE）保留向量。`.itcm` 0x80 处 `ldr r2,[pc,#0xc]`（e59f200c）取 0x94 字面量 0xc140000c，恰在 `.bss`（0xc1400000+0xc）内。地址表、`.itcm` 绝对字面量、向量字面量三方一致，说明按 base=0 链好、无需重定位；镜像也不存在重定位表。

**【3】文件本身是压缩的，不能把 file offset 当 VA 反汇编**

- file offset 0x2000（`.ROM.text` 起点）熵 7.40、非合法 ARM（capstone: `ldrshhs sp,[r0,#0x1f]!`）；而 BOOT.BIN 代码起点 0x1580 熵 5.77、正常 ARM（`msr cpsr_c,#0xd1; ldr sp,[pc,#0xe8]`）。
- 大小比：`.ROM.text` 0x2f910c < `.text` 0x43d438（0.70）；`.ROM.rodata` 0x3eef74 < `.rodata` 0x570618（0.72）；`.ROM.data` 0x1c819 < `.data` 0x52e50（0.34）；而 `.ROM.vector/.itcm/.secinfo/.syscall` 大小与运行时相等。
- IPL（`dump/IPL.BIN`）里确有对应解码流程：字符串 `.ROM.vector` / `.ROM.text` / `.codelimit` / `.ROM.prog` / `.ROM.data` / `Decode Error!` 在 `0x11048 / 0x11054 / 0x1106c / 0x110b0 / 0x110bc / 0x110f4`；加载函数 `0x79c0` 用 `[desc+0x14]`（即 secinfo 的 x 字段）取目标节、用目标节的 `[x+8]` 地址与 `[x+0xc]` 长度，`0x799c` 把低地址映射到 `0x40000000+` 别名，attr 的 0x20 位走 `0x107ac`（写 `0x30002210` 硬件解码引擎寄存器），并按 `record.base_sector*512 + (addr - .ROM.vector.addr)` 得到源扇区（`0x10200 + 0x10 = 0x10210` → 镜像偏移 0x2000）。
- 启动视角另用 Okumura LZSS 独立解码验证：`.ROM.text` 解出 0x43d439 bytes（比 `.text` 多 1 字节尾部 0xff 填充，按 secinfo 截断）、`.ROM.rodata` 恰好 0x570618、`.ROM.data` 解出 0x52e51（同样多 1 字节）；解码流尾部终止字节 0xff。对照 `tools/yi-mirrorless-firmware-tools-master/lzss.js` 重解有 7064 字节/2277 段差异，但在差异区 okumura 镜像无效 ARM 字 3/835、lzss.js 16/835（如 0x23b0 处 okumura=`mov r0,#0`、lzss.js 为乱码），佐证 okumura 镜像自洽。

**【4】与 PTBL/外部资料的交叉验证**

- `dump/PTBL.BIN` 记录（`0x0c + 0x18*k`）k=12：type=0x10000012、base=0x10200（字节 0x2040000）、size=0x23600（0x46c0000），与写 MAIN 时用的 area 一致（文档员实读确认：`12000010 00000000 01000000 00000000 00020100 00360200`）。
- IPL `0x111d0` 的 (id,name) 表：`0x10000012`→`FIRM`、`0x10000010`→`BOOT`（0x10000010 记录 base=0x200 size=0x400 正好是 0x80000 字节的 BOOT.BIN）。
- 外部资料地址 `0x2eccf4`、`0x42cbf8`、`0x2ec000-0x2f0000`、`0x1247b4` 全在 `.text [0x2000, 0x43f438)` 内；`tmp/reviewer/usb294.md` 的 `0xc1461854` 在 `.bss`、`0xc0a00ed0` 在 `.data`，均与本 secinfo 吻合 → 外部资料用的是解码后镜像的 0-based 地址（= 基址 0 + 偏移）。

**【5】引用约定**

解码后镜像基址=0，所以虚拟地址与“镜像偏移”数值相同，后续互相引用直接用 `0x2eccf4` 这类 0-based 地址（**不要加 0x10000000**）。但原始 MAIN.BIN 的 `.text/.rodata/.data` 是压缩的（file offset ≠ VA），需先按 `.ROM.* → x` 解包（或直接用已解出的 `.text/.rodata/.data`）；仅定位打包数据时用 `file offset + 0x10000000 = .ROM.*` 地址（这是存储视图，不是执行地址）。

### 2.3 入口的反汇编侧面确认

文档员实跑 `tmp/zh_sleep/dtext.py 0x2000 0x2040`（解码镜像）：

```
002000  msr cpsr_c, #0xd1
002004  ldr sp, [pc, #0x128]      ; lit@2134=c18140a0
002008  msr cpsr_c, #0xd2
00200c  ldr sp, [pc, #0x124]      ; lit@2138=c18150a0
002010  msr cpsr_c, #0xd3
002014  ldr sp, [pc, #0x120]      ; lit@213c=c18160a0
002018  msr cpsr_c, #0xd7
00201c  ldr sp, [pc, #0x11c]      ; lit@2140=c18170a0
002020  msr cpsr_c, #0xdb
002024  ldr sp, [pc, #0x118]      ; lit@2144=c18180a0
002028  msr cpsr_c, #0xdf
00202c  ldr sp, [pc, #0x114]      ; lit@2148=c18190a0
002030  bl #0x24c8
002034  bl #0x2420
002038  ldr r0, [pc, #0x10c]      ; lit@214c=c1400000
00203c  ldr r1, [pc, #0x10c]      ; lit@2150=c15bc1fc
```

与 BOOT 的复位入口同构（BOOT 向量 0x0 `ldr pc,lit@0x20=0x1580`，0x1580 起同样 6 组 `msr cpsr_c + ldr sp`），且 6 个字面量 `0xc18140a0/50a0/60a0/70a0/80a0/90a0` 与 secinfo 的 `.stack_irq/svc/abt/und/sys/rsv` 一致；`.bss` 清零终点 `0xc15bc1fc = 0xc1400000 + 0x1bc1fc`。

### 2.4 本节的 open questions

1. 本次没有完整还原 IPL 的解码算法/未实际解包 MAIN.BIN 的两路结果不一致处（已用仓库解码镜像绕过）；因此 `0x2000` 处复位处理函数的指令字节在写文档前尚未直接反汇编确认——由“向量表字面量 0x2000 + `.text` 起始 0x2000 + `.ROM.text` 的 x=`.text`”三方一致推出（写文档时已用 `dtext.py` 确认，见 §2.3）。
2. 题述 “PTBL area 5” 的编号与本目录 `dump/PTBL.BIN` 的记录索引不同：base=0x10200/size=0x23600 的记录在 `PTBL.BIN` 里是第 13 条（索引 12，type=0x10000012，IPL 名表称 FIRM）。base/size 完全匹配，不影响结论，但建议核对 area 编号的来源与写入 cmd `0x69` 的映射。
3. “基址”有两种视图在语境里都出现过（见 §2.1 末）。

---

## 3. 四个视角的结论与证据

> 每个视角列出：结论 → 被独立复核确认（confirmed）/ 被推翻（refuted）/ 部分未确认（unconfirmed）→ 关键证据地址 → 已排除项。地址均为解码后的 0-based VA。

### 3.0 公共前提：解码镜像

四个视角各自独立地做了解包/解码，并交叉验证一致：

- **常用解码镜像**：`decoded/cn/3.2-cn/`（`manifest.json`、`plain_at_0x00000000.bin`、`plain_at_0x00001000.bin`、`stream_at_0x00002000.bin` 4,445,245 B、`stream_at_0x002fb800.bin` 5,703,200 B、`stream_at_0x006ea800.bin` 339,543 B）。三段流与 MAIN.BIN secinfo 对应：`.text` 4,445,240、`.rodata` 5,703,200、`.data` 339,543（尾部差 3–8 字节对齐）。
- **VA 布局**：`tmp/rgb_img.py` 把三段映射成运行期镜像：`.text@0x2000`、`.rodata@0x43f800`、`.data@0xc09b0000`（已用段表核对：`plain_at_0x00001000.bin` 偏移 0xfc/0x100 给 `.text base=0x2000 size=0x43d438`，0x11c/0x120 给 `.rodata base=0x43f800 size=0x570618`，0x394/0x398 给 `.data base=0xc09b0000 size=0x52e50`）。（`tmp/MAIN.decoded.bin` 是按**固件源偏移**摆放 0x2fb800/0x6ea800 的版本，不是运行期 VA 布局，别直接拿它当 VA 用。）
- 独立解码产物：`tmp/zh_sleep/{text,rodata,data}.bin`（脚本 `decode_main.py`）、`tmp/storage/{text,rodata,data}.bin`（`tmp/storage/unlzss.py`）、`tmp/rev_storage2/`、`tmp/rev_sleep/dec.py`；各自 sha256 一致（text `4e3a5770…`、rodata `3b06a163…`、data `feb66ec8…`）。`.text WFI` 扫描的旧结论因漏 `.itcm` 被推翻，详见 §3.4。
- 文件来源核对（启动视角自跑）：`official_3.2-cn/firmware.bin` = 11,704,832 B、sha256 `92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4`；`versions/cn/3.2-cn/unpacked/firmware.bin.0.00008192` == `MAIN.BIN[0x2000:0x2fb800]`；`firmware.bin[0x100:0x100+7370752] == MAIN.BIN`。

### 3.1 红绿蓝图案视角

**结论**：显示子系统在 `0x217xxx–0x22xxxx`（LCDC MMIO `0x301907xx`，面板 `INLX_30_103_LCD`，480×720）；OSD 调色板 `0x52c0c8` 的索引 2/3/4 恰为纯红/绿/蓝（`0x21c4c0` 写 `0x30190720` 起 4 通道 + 第二 bank）。但**五路扫描（字符串、颜色常量 565/888/RGBA、ND1 359 条菜单文本、死循环、OSD 绘图 API 调用者）都没定位到「按 R→G→B 全屏切换」的代码或触发状态**。不能判定它是出厂 LCD 测试、自检还是错误码；只能确认它不是普通 UI 菜单项、也不是硬编码三色填充。

#### 确认（confirmed）

1. **解码与入口反汇编正常**：`disasm0.py tmp/MAIN.decoded.bin 0x2000 0x2040` 与 `tmp/rgb_dis.py 0x2000 0x2040` 都输出 `002000 msr cpsr_c,#0xd1` / `002004 ldr sp,[pc,#0x128] lit@002134=c18140a0`，后续 d2/d3/d7/db/df 同型序言。`dump/MAIN.BIN` 本身仍是压缩态，直接反汇编是乱码。
2. **纯色硬件通路存在**：
   - 字符串 `0x83f578 = "INLX_30_103_LCD"`；描述符 `0xc09d0638`：`+0x18=0x1e0(480)`、`+0x1c=0x2d0(720)`、`+0x24=0x83f58c(伽马表)`；getter `0x223318→[0xc09d0620]=0x2d0`、`0x223324→[0xc09d0624]=0x1e0`；`0x22367c` 把描述符字段抄到 `0xc09d06f4..0xc09d0718`。
   - 调色板（文档员实跑 `tmp/rgb_hex.py 0x52c0c0 0x40`）：

     ```
     0052c0c8: ffffffff
     0052c0cc: ff000000
     0052c0d0: ff0000ff   # 索引 2 = 纯红
     0052c0d4: ff00ff00   # 索引 3 = 纯绿
     0052c0d8: ffff0000   # 索引 4 = 纯蓝
     0052c0dc: ffff00ff
     0052c0e0: ff00ffff
     0052c0e4: ffffff00
     ```

   - 读取者 `0x59bfc`：`ldr r0,[pc,#0x728] lit@0x5a32c=0x0052c0c8`；`0x59c10 ldrb r1,[r0,r5,lsl #2]`；前方 `0x59bb8-0x59bc8` 校验 `[r4]<5`、`[r4+1]<0xb`、`[r4+2]<5`；`0x59c18` 取 alpha 后 `mov r0,r5; bl 0x21f494`。
   - 写入者 `0x21c4c0`：`cmp r0,#0xb`（12 项）；`ldr r6,[pc,#0x4c8] lit@0x21c9a4=0x0083c438`；表 `0x83c438..0x83c494` 共 24 个寄存器指针 — 组0 `[30190720,30190730,30190740,30190760]`、组1 `[30190724,30190734,30190744,30190764]`、组2 `[30190728,30190738,30190748,30190768]`，第二 bank 组0 `[30190780,30190790,301907a0,301907b0]` 等。按指令：group=index>>2、lane=(index&3)*8，`byte[0]`→组内第1寄存器(720)、`byte[2]`→第2(730)、`byte[1]`→第3(740)、`r2`(alpha)→第4(760)，并写第二 bank。所以精确说法是 `0x30190720 + 4*(k>>2)` 的 4 个通道寄存器 + 第二 bank，**不是** “`0x30190720+16*k`”（0x10 是表项步长）。
   - 调用点：`0x217c54`、`0x21f4a8`（`0x21f494` 内，校验 `r1!=0`、`r0<=0xb`）、`0x34eaf4`、`0x34ebd0` 均 `bl 0x21c4c0`。LCDC 基址 `0x30190000` 字面量见 `0x2194bc`、`0x219428`。
3. **启动链与 RTOS 主循环静态存在**：见 §3.2（入口→`0x5304`→`0x198960 inittsk`→`0x52f0`→`0x2388`→主任务 `0xdbac`→事件循环 `0x2621c`；打点表 `0xc09b049c` 索引 31–36 为 `BT_LCD_INIT_*`/`BT_TASK_LCD_INIT_*`/`BT_WAIT_LCD_INIT_*`）。所以“红绿蓝是 MAIN 跑起来后显示驱动在画”，不是系统没起来。

#### 被独立复核推翻（refuted）的旧说法

1. **“MAIN `.text` 没有 WFI、黑屏不是 CPU 深睡”** —— 只扫了 `.text`，漏了未压缩的 `.itcm`：`.itcm 0x15c` = `00 00 a0 e3 / 90 0f 07 ee / 1e ff 2f e1` = `mov r0,#0; mcr p15,0,r0,c7,c0,4; bx lr`（WFI 包装），且 `0x2400 bleq 0x15c` 在 `inittsk` 空闲循环里（`0x23f0..0x240c`）。原扫描掩码 `0xfff0ffff` 也写错（应 `0xffff0fff`，清的是 Rt 位而非 CRn 位），该“0 命中”不成立。WFI 本身只是正常空闲，不能拿它当“不是 WFI”的证据。
2. **“MAIN 里没有测试图案/色条字符串、LCD 相关只有 BT_ 打点名”** —— 实测存在：`0x3b120c 'COLORBAR_INFO='`、`0x3b121c '---COLORBAR_LEVEL(y,u,v)---'`、`0x3d1278 'SENSOR MODE=%d, EVAL PATTERN=...'`、`0x531200 'TEST MENU'`、`0x53120a 'PLAY TEST'`、`0x531214 'DARK TEST'`、`0x53121e 'TSD  TEST'`（6 个字符串指针在 `.text` 的 `0xabbd4..0xabbe8` 表）、`0x396b24 'LVDS TESTMODE'`、`0x398b00 'CMOS LVDS TEST'`、`0x3d1d1c 'ALL %d TESTS PASSED'`、`0x396540 'AFE_PHESE_TEST='`、`0x10e56c 'FLASH_TEST_MODE='`；`0x83f578 'INLX_30_103_LCD'` 被 `0xc09d0638` 引用。另外原证据 `0xe254` 是 `cmp r2,#0x5a` 不是 r0，`0x54e554` 是 `ff0000ff` 重复而非 RGBA 三连。**可保留的收窄结论**：这些串在相机/AFE/ISP/LVDS 子模块上下文，未见驱动 LCD RGB 显示的证据；ND1 359 条简体中文 UI 文本里没有 LCD/色彩测试项；镜像里没有 RGB565/RGB888 硬编码三色表；未找到 R→G→B 循环代码。
3. **“0xdbac 用 0x312c 创建子任务、因此可以排除启动初始化失败挂死”** —— `0x312c` 是启动任务（校验 id 1..500 后查任务表 `c15bc2b0+id*0x74`），`0xdbac` 内无 `0x2eac` 创建调用；`0xc09b0618`（lit@0xdc98）在解码镜像里找不到静态写入点（`.data` 初值 0xffffffff）；且静默 `b .` 不止 `0x53ac/0x2625c`，还有 `0xdbd4/0xdbf0/0x23d4/0x262a8`。只能保留：“0xdbac 存在并顺序走约 30 个 init 后调 0x2621c、这些失败分支本身不画屏”，不能用“已排除启动初始化失败挂死”的强推断。

#### 已排除（ruledOut）

- 红绿蓝来自 BOOT/IPL 阶段或缺少 SD 卡：上一轮已确认 BOOT 无屏输出；用户实测插 SD 卡断电重启现象不变；MAIN 自身有完整显示驱动与启动链。
- 来自硬编码 RGB565（0xF800/0x07E0/0x001F）或 RGB888（0x00FF0000/0x0000FF00/0x000000FF）三色表：`tmp/rgb_colorscan.py`、`rgb_pat.py` 扫描无此类三连；只有 `0x52c0c8` 的 RGBA UI 调色板和主题色表。
- 是普通 UI 菜单里的 LCD/屏幕测试项：ND1 359 条文本无“测试/屏幕测试/色彩测试/坏点/自检”。
- 死循环/卡死导致停在 RGB：全图 `b .`（`tmp/rgb_spin.py`）不在显示函数里；`0x2621c` 主循环与 `0x34fbe0` 电源状态调度静态存在，与“半按快门能唤醒”一致（推断）。
- **不能排除** 选错面板：描述符 `0xc09d0638` 的 `+0x58` 子表指针静态为 0；面板命令分发器 `0x2235b8/0x223390..`（13 路面板命令）的运行时填充来源未查清。

#### 红绿蓝视角 open questions

- 红绿蓝到底由谁产生：OSD 层用 `0x52c0c8` 调色板索引 2/3/4 经 `0x59ba4→0x21f494→0x21c4c0` 写 CLUT（回调点 `0x217c54/0x21f4a8/0x34eaf4/0x34ebd0`），还是面板/DSI 自身 test/aging 模式？四路扫描均未定位驱动代码/状态机。
- 触发条件未知：是否有 NVRAM/设置字段（如 `0xc1403d88+0x156`、`0xc150ca2c` 的 mode 1..4、升级完成标志）让 MAIN 进入该状态；其它分区（设置、资源、ND1、IPL 等）与 3.2-cn 是否匹配未分析也未回读。
- R→G→B 切换节奏（定时/延时/按键推进）对应哪个计数器/状态变量，无候选。
- 面板描述符 `+0x58` 子表静态为 0，运行时填充来源未查清。
- 本次只做静态分析：所有“运行期行为”推断只基于解码后的 3.2-cn 镜像 + 用户描述。

### 3.2 启动流程视角

**结论**：启动链完整、主线是 `0x2000 → 0x24c8/0x2420（cache/MPU）→ 0x5304 → 0x198960（T-Kernel 初始化并创建 inittsk 0x52f0）→ 0x2388 创建主任务 0xdbac（prio 0x12、stack 0x5000）→ inittsk 进入 0x23f0 WFI 空闲循环；主任务 0xdbac 顺序执行约 30 个 init 后进入 0x2621c 事件循环`。失败路径（`b .`）不画屏；LCD 初始化是任务 `0x33d14`（marker 33/34 包住 `0xf7ec/0xf848`）；`WAIT_LCD_INIT`（marker 35/36）在这份镜像里没有任何录制点。**没有找到「显示测试→等按键→进系统」的代码，也没有定位到进入红绿蓝的触发点**。

#### 确认（confirmed）

1. **启动链（高置信）**（文档员实跑 `dtext.py` 部分确认）：
   - `0x2000` 序言 → `0x2030 bl 0x24c8`（CP15 c1/c9/c0/c7）→ `0x2034 bl 0x2420`（CP15 c1/c6）→ `0x2038..0x2088` 读 `0xc1400000` 起 8 字判全 0，非 0 时以 8 字/次清零 `c1400000..c15bc1fc`；写 `0xc16d7ba0 → [0xc15cb6dc]`、`0xc18120a0 → [0xc15cb6e0]`；`0x2088 b 0x5304`。
   - `0x5304 str lr,[sp,#-4]!` / `0x5308 bl 0x5320` / `0x530c ldr r0,[pc,#8]`（lit@`0x531c = 0x43f914`）/ `0x5310 bl 0x198960` / `0x5314 mov r0,#0` / `0x5318 pop {pc}`。`0x5320` 依次 `bl 0x232c`（写 `0x30009010`，读 `0x30009000 → c1400008`）与 `bl 0x4594`（堆初始化，读 `c15cb6e0/c15cb6dc`），失败经 `0x5338 bllt 0x53ac`；`0x5340` 依次 `bl 0x1977e4`（T-Kernel 内存初始化）与 `bl 0x2360`，失败同样到 `0x53ac`（`eafffffe`）。
   - 描述符 `0x43f914` 字节：`00 00 00 00 | 01 00 00 00 | f0 52 00 00 | 1e 00 00 00 | 00 04 00 00 | 69 6e 69 74 74 73 6b 00` → `entry=0x52f0`、`prio=0x1e(30)`、`stack=0x400`、`name="inittsk"`。
   - `0x198960` 以 `cpu/tkdev/task/semaphore/eventflag/mailbox/messagebuffer/rendezvous/mutex/memorypool/fix_memorypool/cyclichandler/alarmhandler/subsystem/timer` 调 `0x19894c`；`0x198a24 bl 0x2eac`（创建）、`0x198a34 bl 0x312c`（启动）、`0x198a40 ldr r0,=0x4df4; b 0x198b30`（尾跳到 `0x4df4` 调度上下文入口，效果同 bl）。
   - `0x52f0`：`bl 0x5340`、`bl 0x5380`；`0x5380 b 0x2388`。`0x2388`：`0x23a0 ldr r2,[pc,#0x6c] lit@0x2414=0x0000dbac`；r0=0（`0x23b0`）、r1=1（`0x23ac`）、r3=0x12（`0x23a4`）、ip=0x5000（`0x23a8`）；`0x23b4 stm sp,{r0,r1,r2,r3,ip}`；`0x23bc bl 0x2eac`（tskid 存 `0xc09b0624`，失败 `0x23d4 b .`）；`0x23e0 bl 0x312c`；随后落入 `0x23f0..0x240c` 空闲循环：`bl 0x5384`（关 IRQ/FIQ 返回旧 CPSR）→ `mov r4,r0` → `bl 0x58d8`（读 `0x30010300`，`and r0,r0,#1`）→ `cmp r0,#0` → `0x2400 bleq 0x15c`（WFI）→ `mov r0,r4` → `bl 0x5394` → `b 0x23f0`，无出口。
   - 文档员实跑 `dtext.py 0x5304 0x5320`、`0x23e8 0x2414` 输出与上述一致（见 §2.3、本文 §3.4 证据）。
2. **主应用任务 0xdbac（部分确认/部分被推翻）**：
   - 可复跑：`0xdbac` 前 4 个 bl（`0xf670/0x191b54/0xf551c/0x2f5804`）之后 `0xdbc0 mov r0,#0`；`0xdbc4 bl 0xe368`（idx 0=BOOTTIME_START）；随后约 30 个 bl；`0xdc7c ldr r1,=0xc09b0618; ldr r0,[r1]; mov r1,#0; bl 0x312c; bl 0xdca0(bx lr); bl 0x2621c`（`0xdc90 bl 0x2621c`）。
   - `0x2621c` 内 `0x2627c ldr r3,[pc,#-0x6a4] lit@0x25be0=0x00025558`、`stm/bl 0x2eac`、`0x262b0 bl 0x312c` 建并启动任务 `0x25558`；循环 `0x262bc..0x26328 b 0x262bc`；`0x26324 blne 0x21484`，`0x21484 b 0x34fbe0`。另有 `0x26254 bl 0x26724; bne 0x26260`、`0x2625c b .`。
   - 推翻部分见 §3.1 “被推翻”第 3 条（`0x312c` 不是创建；`0xc09b0618` 无静态写入点；静默 `b .` 还有 `0xdbd4/0xdbf0/0x23d4/0x262a8`；BOOTTIME_START 不是首个调用）。
3. **LCD 初始化（medium）**（文档员实跑 `dtext.py 0x33d14 0x33d44` 确认）：

   ```
   033d14  str lr, [sp, #-4]!
   033d18  mov r0, #0x21            ; BT_TASK_LCD_INIT_START
   033d1c  bl #0xe368
   033d20  ldr r1, [pc, #0x220]     ; lit@33f48=c09b0ce8
   033d24  bl #0xef4ec              ; ldrb r0,[r1]; cmp r0,#1 → 选分支
   033d28  bne #0x33d34
   033d2c  bl #0xf7ec
   033d30  b #0x33d38
   033d34  bl #0xf848
   033d38  mov r0, #0x22            ; BT_TASK_LCD_INIT_END
   033d3c  bl #0xe368
   ```

   - `0xf7ec` 内：`0xf7f4 mov r0,#0x1f` / `0xf7f8 bl 0xe368`（BT_LCD_INIT_START），`0xf808 bl 0x207e1c`，尾部 `0xf83c mov r0,#0x20` / `0xf844 b 0xe368`（BT_LCD_INIT_END）；`0xf848` 分支不记 31/32，`0xf850 bl 0x207e9c`。
   - 任务归属：`0x1f8d8 ldr r7,=0x33d14; stm sp,{…,r7,sl,ip}; 0x1f8e8 bl 0x2eac; 0x1f8f0 str r0→[0xc09b0678]`（函数 `0x1f4a8` 由 `0xdeb4←0xdd54←0xdbac` 链调入）。
   - 打点表 `0xc09b049c` 起 90/91 项（`0xe204` 打印代码 `cmp r2,#0x5a` / `ldrlo r2,[r2,r1,lsl #2]`，lit@`0xe50c = 0xc09b049c`）：`idx 0=BOOTTIME_START`、31=`BT_LCD_INIT_START(0x43fdab)`、32=`BT_LCD_INIT_END`、33/34=`BT_TASK_LCD_INIT_START/END(0x440197/0x4401ae)`、35/36=`BT_WAIT_LCD_INIT_START/END(0x4401c3/0x4401da)`、37..42=卡初始化、45=`BT_THROUGH_START`、69/70=`BT_PWON_WALLPAPER_*`。
   - 扫描 48 个 `0xe368` 调用点（45 BL + 3 尾跳 B），还原索引集合 `{0,1,2,3,4,5,8,9,31,32,33,34,39,40,41,42,45,46,49,51,52,53,54,61,62,65,66,76}`（**含 54**：`0xfe994` 的 r0 来自 `0xfe990 bl 0xfefac`，`0xfefac` 置 r0=0x36 后返回；`0xfe984` 才是 53 `BT_WAIT_AUTOMOTION_STABLE_START`），**不含 35/36**。

#### 已排除（ruledOut）

- 启动早期初始化失败挂死：`0x5320/0x5340` 失败路径 `bllt 0x53ac`、`0x2621c` 的 `0x2625c` 均 `b .`，不写显示；屏幕在循环变色，说明没停在这些点。
- LCD 未初始化/显示驱动没起来：半按快门能从黑屏唤醒，且 `BT_LCD_INIT`（`0xf7ec`/`0x33d14`）与 `BT_TASK_LCD_INIT` 都在。
- “显示测试→等按键→进系统”交互：解码 text 无 RGB565/RGB888 常量字面量（0xF800/0x07E0/0x001F/0xFF0000/0x00FF00/0x0000FF/0xFFFFFF 0 命中），也无指向 `0x531200 "TEST MENU"` 的启动路径调用；marker 无 `WAIT_LCD_INIT` 录制点。
- “没插 SD 卡停在自检”：用户实测插卡重启不变；启动链在 LCD init 前不依赖 SD（`0x33d14` 的 `0xf7ec` 调用链 `0xaeb18/0xfa60/0x207e1c` 均不读卡）。

#### 启动流程 open questions

- 红绿蓝全屏纯色的绘制者未定位（解码 text 无 565/888 RGB 常量字面量，也无明显全屏填充循环）；可能是 LCD 控制器 test pattern 寄存器、ISP 测试图样，或经显示 API 下发的参数（需追 `0x207e1c/0x208d38/0x20xxxx` 显示管线）。
- `0x30010300` bit0 的寄存器语义未确认（inittsk 空闲循环轮询它并 WFI）。
- `0x2621c` 事件循环里哪个状态/事件对应“测试界面/自检”未追完（只追到循环头，含 `0x30561c、0x1959b4、0x33ba0、0x2f6f94、0x2fe888` 等调用；另 `0x26324 blne 0x21484 → b 0x34fbe0`）。
- 无动态通道验证实际走到哪个 marker：`0xe368` 只写 `.bss` 数组（`0x42b0c000/0x42b0cff0/0x42b0dfe0`），如何读出未知；`0xe204` 打印函数只在 `0xe548` 一处被 BL，调用条件未追。

### 3.3 存储依赖视角

**结论**：MAIN 里 SD 卡走完整 FAT12/16/32/exFAT 卷管理与格式化代码（含 0x55AA 引导扇区、FAT 标签），但缺卡只是普通文字状态 `'CARD OUT          '`；没找到“无卡→停在某屏”的致命分支。插卡唯一有意义的变化是 SD **根目录**有 `\FIRMWARE.BIN` —— 命中进 `FIRMWARE UPDATE` 文字画面，失败显示 `PARTITION ERR`/`FIRM UP ERR` 并原地死循环。内部 NAND 是带版本标签的数据分区，未发现“首次开机自动格式化内部 NAND”。存储相关失败/告警都是文字 + 自跳，未见全屏纯色填充（该全称否定未获独立确认，见下）。

#### 确认（confirmed）

1. **缺卡不是启动门槛（medium）**：
   - 字符串 `0x54c34e 'CARD OUT          '`，使用者 `0x1118f8 ldr r1,[pc,#0x104] lit@0x111a04=0x0054c34e; bl 0x111aac`，与 `0x111810 'USB IN'`、`0x111898 'PLEASE PWROFF'`、`0x1118d8 'LOWBAT'`、`0x111924 'AUTO POWER OFF'` 同属状态显示 switch（`0x111438-0x111420` 经 `0x30cbd8` 查半字表 `0x111444`），`CARD OUT` 分支 `0x1118f4..0x111914` 只是 strcpy 文字→`bl 0x1123ac`→`b 0x111944` 继续循环，无自跳死循环；`CARD PROTECTED`/`INIT ERR` 经 `0x110748→0x110968→0x110a10 pop pc` 也会返回。
   - 打点表 `0xc09b049c`：索引 37..42=`BT_CARD_INIT_START/END (0x4401ef/0x440202)`、`BT_TASK_CARD_INIT_START/END (0x43fbd5/0x43fdbd)`、`BT_WAIT_CARD_INIT_START/END (0x43fbed/0x43fdd3)`，与 CCD（6..11）、LENS（12..30）、LCD（31..36）同构 → 常规阶段而非错误分支。（小偏差：`u32(0xc09b0498)=0x42ce7000` 而非 `0xc09b049c`，`.text` 里找不到给 `0xc09b0498` 赋值的指令，说明 `0x169ac` 经运行时指针变量读名称表；表内容本身成立。）
2. **SD 根目录 `\FIRMWARE.BIN` 触发更新（medium）**：
   - `0x5de178 = '\\FIRMWARE.BIN'`（文档员实读确认）；getter `0x12743c ldr r0,[pc,#4] lit@0x127448=0x005de178; bx lr`；调用者 `0x43cc4`（函数 `0x43c90`）、`0x1266e4`（`0x1266c4`）、`0x1267bc`（`0x12679c`），均 `bl 0x12743c` 后 `bl 0x43bcc`（r3=2）；`0x43bcc` 把 16 字节目录项写入缓冲（`0x43c08 strblt r3,[sl,r0,lsl #4]`）并按 `0x5c/0x2f` 拆路径分量比较。
   - 更新画面函数 `0x203e4`（事件分发 `0x25d98` 在 `0x25db4` 调）：`0x20864 add r0,pc,#0x1cc → 0x20a38 'FIRMWARE    UPDATE'`、`0x2087c → 0x20a4c 'Please DO NOT turn off camera'`、`0x20894 → 0x20a74 'Please DO NOT remove SD card'`（都经 `0xc1430` 文本绘制）。
   - 失败分支：`0x2083c cmn r0,#4` 成立 → `0x20844` 取 `0x20a10 'PARTITION     ERR'` → `0x2084c b 0x2084c` 自跳；否则 `0x20850` 取 `0x20a24 'FIRM UP       ERR'` → `0x20858 b 0x20858` 自跳（另有 `0x20828 b 0x20828` BATTERY LOW 分支）。`0x208a8 bl 0x10fe64; cmp r0,#1; bne 0x2082c`。
   - **保留意见**：`0x43c90` 是通过 `0x26c8c` 注册的事件/消息处理函数（`0x41d78`），“‘有文件就自动进更新画面’的触发时机”未被静态证明；`0x1266c4` 只被 `0x11011c` 的 state=4 分支（`0x11018c`）调用，`0x11011c(4)` 由 `0x26554(0x2656c)←0x14ee30(0x14ee48)` 调；`0x203e4` 的触发也止于事件 `0x25d98←0x25fd8(0x26040)`。核心事实可复现，故确认但保留。
3. **内部 NAND 管理与 FAT 格式化（medium）**：
   - PTBL 头扫描 `0x317140 ldr r1,[pc,#0x70] lit@0x3171b8=0x0085db94 'EV9X'`、`0x317150 lit@0x3171bc=0x0085dbcc 'PURENAND'`、`0x317180 lit@0x3171c0=0x49444840`；`0x471e8` 更新/版本显示例程：`0x47314 → 0x47570 'NANDDATA VERSION'`、`0x47368 → 0x47594 'INTERNAL MEMORY VERSION'`、`0x473f4 → 0x47634 'COPY DATA'`、`0x473fc → 0x47640 'BAD FIRMWARE'`、`0x47404 → 0x47650 'BAD TEBURE MICON'`、`0x47414 → 0x47664 'BAD FONTDATA'`、`0x4741c → 0x47674 'BAD NANDDATA'`、`0x47424 → 0x47684 'BAD EXTRA DATA'`、`0x4742c → 0x47694 'ERROE LOADDATA UPDATE'`、`0x47434 → 0x476ac 'NO NAND DATA'`；只做文本绘制（`0xc1430`），无格式化调用。（`mov r5,#0x10000008` 在 `0x47440`，原证据写的 `0x47444` 差一条指令。）
   - 唯一格式化实现是 FAT 卷格式化：`0x3f8ce0`（`0x3f9074 mov r0,#0x55; strb r0,[r4,#0x1fe]`；`0x3f908c mov r0,#0xaa; strb r0,[r4,#0x1ff]`；`0x3f9008/0x3f903c/0x3f904c` 取 `0x87bf66 'FAT32   ' / 0x87bf6f 'FAT12   ' / 0x87bf78 'FAT16   '`）；分发 `0x3f934c`（`cmp r2,#3`）唯一调用点 `0x3147f8`（函数 `0x3147d8`）；`0x3147d8` 唯一调用点 `0x3f9bb4`（函数 `0x3f9b10` 内，`0x3f9ba8 mov r0,#0x16`）；`0x3f9b10` 调用点只在 `0x311df4/0x311e08/0x311e18/0x3120f0/0x312104/0x312114/0x3121c0/0x3121d4/0x3121e4`（存储 API 区）；启动链内无这些调用。

#### 未确认（unconfirmed）

- **“存储相关失败都是文字消息、红绿蓝不是 SD/NAND 初始化失败直接导致的画面”**：复核只验证了 5 个样例（`'CARD PROTECTED    ' 0x1107c0`、`'CARD CANT BE USED ' 0x110b10`、`'INIT ERR          ' 0x110b30` 都经 `0x190160 strcpy` 到 `0xc1422160` 消息缓冲；`PARTITION ERR`/`FIRM UP ERR` 走 `0xc1430` 文本），未独立证明“全镜像不存在存储错误→纯色填充路径”（`.text` 里 0x1f/0x7e0/0xf800 立即数命中 136 次、rodata/data 也有大量掩码/调色板常量）。因此该全称否定与最终推论只作低置信参考，不采纳为证据。

#### 已排除（ruledOut）

- 没插 SD 卡导致开机停在自检/报错：无致命提示/死循环分支；`CARD OUT` 只是文字状态；打点表把 CARD_INIT 当常规阶段；插卡现象不变。
- 插卡就能通过某种初始化进系统：只有根目录有 `\FIRMWARE.BIN` 才进更新画面；无该文件时有无卡一致。
- 内部 NAND 刚刷完必须格式化：启动路径无格式化/初始化调用；唯一格式化是 FAT 卷格式化（`0x3f8ce0/0x3f934c/0x3147d8/0x3f9b10`）。
- 存储初始化失败 = 全屏纯色：告警/错误是 `strcpy` 到消息缓冲或 `0xc1430` 文本，致命时原地死循环。（同上，未独立证明穷尽。）
- 插卡导致“固件更新画面（含红绿蓝）”：更新画面是文字 OSD，不是纯色；用户插卡后看到的是红绿蓝而非更新文字。

#### 存储视角 open questions

- 没能定位启动时谁调用卡初始化、无卡时返回什么：`BT_*` 打点表的写入函数没找到（只找到 `0x169ac/0x29500` 读表），无法直接证明 `WAIT_CARD_INIT` 的等待条件与超时行为。
- 未证明 `\FIRMWARE.BIN` 检查在开机时自动触发（`0x43c90` 注册为事件处理函数，触发者未追到）。
- NAND 数据区完整布局未解出：PTBL 头魔数 `0x49444840`、分区 ID `0x10000008`、记录魔数 `0x49525640` 的结构含义与“首启初始化”是否存在未证实（可能在 IPL/BOOT 里）。
- 无实机/仿真验证，也无从确认用户那张 SD 卡里是否恰有 `\FIRMWARE.BIN` 或 `DCIM` 目录。
- 旧解包 `.text/.data` 比 secinfo 多 1 字节（终止符处理），复核以 secinfo 长度为界。

### 3.4 睡眠与唤醒视角

**结论**：MAIN 具备完整的中断分发（IRQ 0x5074→`c15cb6e4` 表）、多任务框架、LCD 初始化/上下电路径（`0xf7ec`、`0x33d14`、`0x209c40↔0x207e1c/0x207e9c`）；**MAIN 整体确实含 WFI**（在未压缩的 `.itcm 0x15c`，被 `inittsk` 空闲循环 `0x2400 bleq 0x15c` 调用），但那是正常空闲，不是挂死。**没有找到主 UI 的“无操作超时→关屏/关背光”例程**（唯一引用 `'AUTO POWER OFF'(0x54c365)` 的代码属 `0x1113d4..0x1119f8` 固件升级/状态显示模块）。因此“显示测试+屏超时关屏”缺正面证据，“主循环彻底挂死”又与“半按快门能唤醒并仍显示红绿蓝”矛盾；更合理判断是 SoC/RTOS/显示仍在运行、红绿蓝是显示内容/模式问题，睡眠子系统本身正常。

#### 确认（confirmed）

1. **MAIN 可解码（高置信）**：见 §3.0；`.rodata` 精确 0x570618 MATCH；`.text/.data` 多 1 字节尾 0xff 并截断。`0x2000` 6 组 `msr+ldr sp`、`0x2038/0x203c` 清 `.bss` 范围与 secinfo 一致。
2. **中断/异常/任务/显示上下电框架（medium）**：
   - 原始向量表 `MAIN.BIN 0x00..0x3f`：`0x18 = ldr pc,[pc,#0x18]`，lit@`0x38 = 0x5074`。`0x5074`：`0x5090 bl 0x5e94`（`0x5e94: ldr r1,=0xc14de474; ldr r0,[r1]; ldr r0,[r0]; and r0,r0,#0x7f; bx lr` 返回源号）、`0x5094 stmdb sp!,{r0}`、`0x5098 bl 0x5e18`、`0x509c ldm sp!,{lr}`、`0x50a4 cmp lr,#0x1f`、`0x50ac ldr ip,[pc,#0x38]`（lit@`0x50ec = 0xc15cb6e4`）、`0x50bc ldr r3,[ip]`、`0x50c4 bx r3`。
   - 异常入口 `0x21f8/0x22e0/0x2244/0x2290` 分别置 r0=1/2/3/4 后 `bl 0x2900`（`0x2234/0x231c/0x2280/0x22cc`）；`0x2900 ldr r3,[pc,#0x18]`（lit@`0x2920 = 0xc14de40c`）、`0x2904 ldr r2,[r3,r0,lsl #2]`、`0x290c bxne r2`、`0x2910 b .`。
   - 任务框架 `0x530c ldr r0,[pc,#8]`（lit@`0x531c = 0x43f914`）→ `0x5310 bl 0x198960`（全 text 仅此一处）；`0x43f914` 描述符见 §3.2。
   - 显示两态开关 `0x209c40`：`0x209c44 cmp r0,#1` → `0x209c54 bl 0x207e1c`；`0x209c5c cmp r0,#0` → `0x209c68 bl 0x207e9c`。`0x209c74` 同样 1→`0x207f3c`、0→`0x207fdc`。`bl` 调用点统计：`0x207e1c` 仅 `0xf808` 与 `0x209c54`；`0x207e9c` 仅 `0xf850` 与 `0x209c68`；`0x209c40` 仅 `0x21f5a0`、`0x209c74` 仅 `0x21f5c0`（都在 `0x21f554` 内）；`0x21f554` 仅被 `0x5a240`（函数 `0x5a21c`）调用；`0x5a21c` 仅被 `0x28828`（函数 `0x28778`）调用，`0x28778` 登记在 `0x28db0` 初始化指针表。
   - marker 31–34 与表见 §3.2。原证据小偏差：引用的 rodata 字节串实为从 `0x43f910` 开始（偏 4 字节）；marker 查表指令在 `0xe204` 而非 `0xe368` 本体。
3. **`'AUTO POWER OFF'` 不是主界面超时息屏（medium）**：
   - `0x54c365 = 'AUTO POWER OFF    '`，在解码 text 中字面量只出现 1 次：`0x111a0c`（rodata/data 无指向 `0x54c365` 的指针表，也无 PC 相对 add/sub 算到它）；实际使用指令 `0x111924 ldr r1,[pc,#0xe0]` → lit@`0x111a0c`。
   - **更正**：该函数不是 `0x110f9c-0x11117c`（后者 `0x11117c` 已 `pop {...,pc}` 结束），而是 `0x1113d4..0x1119f8`（入口 `0x1113d4 push {...lr}`，`0x1119f8 pop`），引用 `0x54c320 'PLEASE PWROFF'`、`0x54c31c 'ERR'`、`0x54c309 'USB IN'`、`0x54c34e 'CARD OUT'`、`0x54c337 'LOWBAT'`、`0x54c365 'AUTO POWER OFF'`（代码点 `0x111898/0x1118a0/0x111810/0x1118f8/0x1118d8/0x111924`），调用者 `0x203ac` 与 `0x124f38`；同区另有 `'LENGTH='(0x110f9b8)`、`'LOADADDRESS='(0x10fa3c)`、`'SCRIPT  DAT'(0x112a70)`、`'RESPONSEDAT'/'MESSAGE DAT'/'RETRY_COUNT='`，属 USB/PC 升级与状态显示区域。
   - `0x110628 bl 0xf848`、`0x110668 bl 0xf848`、`0x1106f4 bl 0xf7ec`（原证据写“分别 bl 0xf848/0xf7ec”，前两处实为同一 `0xf848`）。
   - `0x111030 cmp r6,#0x1f4`、`0x11104c addne r6,r6,#0xa`，循环在 `0x11100c..0x111120`；原 howToVerify 说“该循环落到 `0x111184` 的 PLEASE PWROFF”不准确：`0x111184` 是前一个函数的字面量池项（`0x110ee8 ldr r1,[pc,#0x294]` 读取），不是该循环分支目标。
   - `0xf7ec` 的 bl 调用点共 8 处：`0x33d2c, 0x33df4, 0x34530, 0xb1380, 0x10d68c, 0x10d758, 0x1106f4, 0x3fc040`，逐个看均为初始化/模式切换（如 `0x10d664` 是 0..7 模式设置、`0x34518` 模式切换），未发现明确按键→点亮 LCD 路径。
   - 扫描 rodata 中 POWER/SLEEP/STANDBY/BACKLIGHT/DIM/SCREEN：仅 `'AUTO POWER OFF'`、两处 `'PLEASE PWROFF'` 与文件名 `'0NOSLEEP.SDK'/'SLEEP1.SDK'`（后两者无字面量引用）。这是有界搜索，“未找到”不等于绝对不存在。

#### 被独立复核推翻（refuted）的旧说法

- **“MAIN `.text` 没有 WFI”**：证据 `tmp/rev_sleep/verify_wfi.py` 实测 `.text` 用正确掩码 `0xffff0fff` 时 `hits []`，穷举所有 cond 的 p15 CRn=c7 指令共 16 条，无一 `c7,c0,4`；但 **`.itcm` 文件偏移 `0x15c..0x167`（secinfo `.ROM.itcm` 0x80 size 0xec → 运行地址 0x80..0x16b）** 为 `00 00 a0 e3 / 90 0f 07 ee / 1e ff 2f e1` = `mov r0,#0; mcr p15,0,r0,c7,c0,4; bx lr`（raw word@`0x160 = 0xee070f90`）。`.text` 空闲循环 `0x23f0..0x240c`：`bl 0x5384` → `mov r4,r0` → `bl 0x58d8` → `cmp r0,#0` → `0x2400 bleq 0x15c`（word `0x0bfff755`）→ `mov r0,r4` → `bl 0x5394` → `b 0x23f0`，位于启动任务链上。原掩码 `0xfff0ffff` 清了 CRn 位，而 WFI 可变的是 Rt（bits15-12），`0xee070f90 & 0xfff0ffff = 0xee000f90 ≠ 0xee070f90` 恒假；原列 p15,c7 地址 `0x2bf0/0x2c50/0x2c9c/0x2ce8/0x2d34/0x2d40` 实为 mrs/mov，真实 MCR p15,c7 在 `0x24b4,0x24b8,0x282c,0x2830,0x2a40,0x2ad8,0x2ae4,0x2af0,0x2b88,0x2bc0,0x2c20,0x2c78,0x2cc4,0x2d10,0x2d38,0x2d54`；`0x22dc`（FIQ 向量 0x1c 的目标）与 `0x2910` 也是 `b .`。**结论**：不能据“.text 无 WFI”断言“不是 CPU WFI”，也不能断言“CPU/RTOS 仍在跑只是显示门控”；WFI 本身只是正常空闲。

#### 已排除（ruledOut）

- CPU 进入 WFI 深睡导致黑屏（按原错误掩码的说法不成立；见上）。
- 红绿蓝由 BOOT 阶段画出：上一轮确认 BOOT 无屏输出；MAIN 自身有完整 LCD 初始化与显示上下电。
- `'AUTO POWER OFF'` 是主界面无操作超时息屏：仅被 `0x111a0c` 引用，属升级/状态显示模块。
- “主循环彻底挂死（连按键都无人响应）”：与“半按快门能唤醒并恢复红绿蓝”矛盾；中断向量/IRQ 分发/多任务/显示开关齐备。
- “没插 SD 卡导致停在自检”：用户实测插卡重启不变。

#### 睡眠视角 open questions

- 主 UI/主循环“无操作超时→关屏/关背光”的计时器和回调未定位（也未见背光 PWM/GPIO/PMIC 寄存器）；可能在我未识别的模块或运行时动态配置里。
- “半按快门（按键/GPIO/ADC）→ 唤醒 → 重新点亮 LCD”的具体处理路径未定位；`0xf7ec` 调用点都是初始化/模式切换。
- `0x209c40/0x209c74` 对应哪块显示设备（板载 LCD 还是其它输出）未确认，只知道它们分别接 `0x207e1c/0x207e9c` 与 `0x207f3c/0x207fdc`，并由 `0x21f554` 调用。
- 运行时处于启动流程哪一步（停在 `BT_LCD_INIT` 之后还是已到 `BT_OSD_PROC/BT_PWON_WALLPAPER`）需要动态通道才能确认；红绿蓝由哪段代码产生需与红绿蓝/启动视角合并。
- 本次只做静态分析。

---

## 4. 诊断与按优先级的排查清单

### 4.1 诊断（likely，confidence: medium）

相机不是启动卡死，也不是睡眠/存储故障：解码后的 3.2-cn MAIN 启动链（`0x2000→0x5304→0x198960 inittsk→0x52f0→0x2388→主任务 0xdbac→事件循环 0x2621c`）与 LCD 初始化（任务 `0x33d14` / `0xf7ec`）完整，面板 `INLX_30_103_LCD` 与 OSD 调色板 `0x52c0c8`（索引 2/3/4 恰为纯红/绿/蓝）都在，所以“能开机、能变色、半按快门能唤醒”正说明 CPU/RTOS/显示驱动都在跑，卡住的是 MAIN 起来后的某个“显示内容/模式”状态。红绿蓝是某个非菜单的软件/面板测试或状态画面：镜像里确有 `COLORBAR`/`TEST MENU`/`LVDS TESTMODE` 等测试串和 `0x52c0c8→0x21c4c0` 的 CLUT 纯色通路，但四路分析+独立复核都没定位到按 R→G→B 切换的触发代码；结合本次只重写了 MAIN（其它分区/设置未动，且上次写完设备从 USB 掉线、机上未回读校验），最可能是残留持久化状态/模式不匹配或未完成的测试/更新状态，而不是 MAIN 核心启动链坏掉。

### 4.2 排查清单（按优先级）

> 顺序原则：先做**非破坏、可观察**的 SD 更新检查与冷启动（1–3），再试按键探测（4），前 3 步都无效才做兜底重刷（5）。每一步都记下屏幕文字/灯/能否唤醒，便于对照；不要同时改多个变量。

**【优先级 1 · 先试这个】SD 卡根目录触发 MAIN 的更新检查**

- 准备：一张**干净的 FAT32 单分区 SD 卡（2–16GB，MBR）**；把官方 3.2-cn `firmware.bin` 改名为 **`FIRMWARE.BIN`** 放在**卡根目录**（注意：是根目录，**不是**之前失败过的 `\BOOTFIRM\` 文件夹）。
- 操作：关机 → 插卡 → 开机。
- 预期观察：若变成文字界面 `FIRMWARE UPDATE` / `Please DO NOT turn off camera` / `Please DO NOT remove SD card`，就**保持供电等它跑完**，中途不要断电、不要拔卡。
- 依据：`0x5de178 = '\\FIRMWARE.BIN'`（getter `0x12743c`，调用者 `0x43cc4/0x1266e4/0x1267bc`，目录枚举 `0x43bcc`）；更新画面 `0x203e4`（`0x20a38 'FIRMWARE    UPDATE'`、`0x20a4c`、`0x20a74`，均经 `0xc1430`）；回退/错误分支 `0x2083c→0x20844 'PARTITION     ERR'→0x2084c b .` 或 `0x20850 'FIRM UP       ERR'→0x20858 b .`。
- 与旧失败路线的区别：`README.md:61` 记录之前真机失败的是 BOOT 阶段的 `\BOOTFIRM\FIRMWARE.BIN`（BOOT 无屏幕输出）；MAIN 查的是根目录 `\FIRMWARE.BIN`，是**两条不同的检查路径**。
- **注意（未证实）**：MAIN 的更新检查是否在开机时自动触发、由谁触发，未被静态证明（`0x43c90` 是注册的事件处理函数，触发者未追到）；屏幕完全不变（仍红绿蓝）只能说明这个检查没在开机时触发或没执行到。

**【优先级 1 的变体】如果屏幕变成错误文字**

- 显示文字 `PARTITION ERR` 或 `FIRM UP ERR`：说明 MAIN 的更新流程已被触发但校验/分区失败 → 换一张小容量卡（仍 FAT32+MBR）重做一次。
- 显示文字不变（仍红绿蓝）：跳过，做优先级 2。

**【优先级 2】断电冷启动 + 长时间静置 + 确认息屏可唤醒**

- 操作：关机，取出 SD 卡，把电池取出等 **30 秒以上**，确认电源开关在 ON 后再装回满电电池开机。
- 开机后至少静置 **5 分钟**不碰任何键，观察红绿蓝是否自行结束或跳到别的画面；之后按一下半按快门确认黑屏只是可唤醒的息屏，不是死机。
- 依据：启动链/空闲循环/WFI/显示开关都存在（§3.2、§3.4）；失败路径（`0x53ac/0x2625c/0xdbd4/0xdbf0/0x23d4/0x262a8`）都是不画屏的 `b .`，与“屏幕在变色/可唤醒”不符；“主循环彻底挂死”与“半按快门能唤醒”矛盾。`0x209c40/0x209c74` 两条显示开关路径对应 `0x207e1c/0x207e9c` 与 `0x207f3c/0x207fdc`（但 `'AUTO POWER OFF' 0x54c365` 的唯一引用 `0x111a0c` 在升级/状态显示函数内，不是主界面超时息屏）。

**【优先级 3】按键探测（区分“等按键/某模式”与“纯显示测试态”）**

- 在红绿蓝画面下依次试：**全按快门、回放键、菜单/OK 键、长按电源键 3–5 秒**；每按一次等 2–3 秒看画面或电源灯是否有变化（是否进菜单、关机、切走红绿蓝）。
- 依据：启动任务/主循环静态存在；`0x2621c` 事件循环分支与 `0x21484→0x34fbe0` 电源调度存在（但具体哪个状态等待什么按键未追完）。

**【优先级 5 · 前 3 步都无效再做的兜底】重进 BOOT USB 模式并重写 MAIN**

- 进 BOOT 模式（`README.md:40`）：电源开关 ON，按住背面 **▷ 和 ○**，装入满电电池保持 **1–2 秒**再松手；主机 `lsusb -d 296b:0001` 应出现 `296b:0001 XACTI DSC (for BOOT)`。
- 能进：用现成的 `_extract/usb_notes/flash_main.py` 重新写一次官方 3.2-cn MAIN（**写前核对 `firmware.bin` 为 11,704,832 字节、sha256 `92b3f1fd…`**；用满电电池、不要打断），以排除上次写完掉线导致的 MAIN 半写。
- 进不去：说明 BOOT/IPL 判断要重来（不要继续盲试；按 `HANDOFF.md`/`event12.md` 的协议排查）。
- **写入风险（必须遵守）**：
  - 本次只写 MAIN（cmd `0x69` → PTBL area 5，base 扇区 `0x10200`，size `0x23600`），与 BOOT（cmd `0x66` → area 4，base 扇区 `0x200`）和 IPL（cmd `0x64`）不重叠（`flash_attempt.md:36-38`）。
  - 写序先写开头 12 扇区 `0xFF`（`HANDOFF.md`“升级包序列/写序”），**中断即砖**。
  - 不要用 3.2-f3（sha256 `c3fbfc88…`），只用 3.2-cn（`92b3f1fd…`）。
  - 上次写后设备从 USB 掉线（`flash_attempt.md:23-32`），主机侧无法区分写成功/半写/写后复位；机上也没有回读 MAIN 做哈希校验——所以“重刷一遍”本身也是验证 MAIN 完整性的手段（在能进 BOOT 的前提下）。

### 4.3 已可排除/不再浪费时间的假设（速查）

| 假设 | 判定 | 依据 |
|---|---|---|
| BOOT/IPL 阶段画出红绿蓝、或没插 SD 卡导致 | 排除 | BOOT 无屏输出；插卡重启不变；MAIN 有完整显示驱动 |
| 启动早期初始化失败挂死 | 排除 | `0x53ac`、`0x2625c`、`0xdbd4`、`0xdbf0`、`0x23d4`、`0x262a8` 的 `b .` 不画屏，与屏幕在变色矛盾 |
| LCD 未初始化/显示驱动没起来 | 排除 | 半按快门能唤醒；`0xf7ec`/`0x33d14`/`BT_LCD_INIT` 都在 |
| CPU 进入 WFI 深睡导致黑屏 | 原证据错误（WFI 确实存在，但属正常空闲） | `.itcm 0x15c` WFI + `0x2400 bleq 0x15c`；`.text` 0 命中是漏扫与掩码错误 |
| 主 UI 超时关屏（`AUTO POWER OFF`） | 排除 | `0x54c365` 唯一引用 `0x111a0c` 在升级/状态显示函数 `0x1113d4..0x1119f8` |
| 主循环彻底挂死（连按键都不响应） | 与现象矛盾 | 半按快门可唤醒；中断/RTOS/显示开关齐备 |
| 是普通 UI 菜单里的 LCD/屏幕测试项 | 排除 | ND1 359 条 UI 文本无测试/自检/坏点项 |
| 硬编码 RGB565/RGB888 三色表 | 排除 | 全图扫描无三连；仅 `0x52c0c8` RGBA 调色板 |
| 内部 NAND 刚刷完必须格式化 | 排除 | 启动路径无格式化调用；唯一格式化是 FAT 卷格式化（`0x3f8ce0/0x3f934c/0x3147d8/0x3f9b10`） |
| 存储错误/初始化失败 = 全屏纯色 | 未确认（仅 5 个样例为文字） | 见 §3.3 unconfirmed，不作证据 |
| 选错面板 | 不能排除 | 描述符 `+0x58` 子表静态为 0；面板命令分发 `0x2235b8` 运行时来源未查清 |

---

## 5. 还没解决的问题（合并四视角 + 诊断）

按“是否阻塞下一步动作”排序：

### 5.1 阻塞“彻底修好/解释现象”的核心缺口

1. **红绿蓝到底由谁产生**：是 OSD 层用 `0x52c0c8` 调色板索引 2/3/4 经 `0x59ba4→0x21f494→0x21c4c0` 填 CLUT（调用点 `0x217c54/0x21f4a8/0x34eaf4/0x34ebd0`），还是面板/DSI 自身 test/aging 模式（描述符 `0xc09d0638`、`0x2235b8` 的 13 路面板命令分发，`+0x58` 子表静态为 0）？四路扫描均未定位驱动代码/状态机。
2. **触发条件未知**：是否有持久化状态/标志（设置分区/NVRAM、升级完成标志、`0xc150ca2c` mode 1..4、`0xc1403d88+0x156` 等运行期 `.bss` 字段只作候选）让 MAIN 进入该状态？本次只重写 MAIN，其它分区（设置、资源、ND1、IPL 等）与 3.2-cn 是否匹配未分析也未回读。
3. **R→G→B 的切换节奏**（定时/延时/按键推进）对应哪个计数器/状态变量，本轮无任何候选。
4. **上次 MAIN 写入是否完整未验证**：写后设备从 USB 掉线（`flash_attempt.md:28-31`），主机侧无法区分写成功/半写/写后复位，机上也没有回读 MAIN 做哈希校验。
5. **MAIN 的 SD 更新（根目录 `\FIRMWARE.BIN`）是否在开机时自动触发、由谁触发**未被静态证明：`0x43c90/0x203e4` 的事件链只追到注册处理函数 `0x26c8c/0x41d78`，触发者未追到。

### 5.2 需要动态通道才能回答

6. **0x2621c 事件循环**哪个状态/事件对应“测试界面”或等待条件未追完（只追到循环头与 `0x21484→0x34fbe0`，含 `0x30561c、0x1959b4、0x33ba0、0x2f6f94、0x2fe888` 等调用）；`0x30010300` bit0 的寄存器语义未确认（inittsk 空闲循环轮询它并 WFI）。
7. **没有动态通道**：`0xe368` 只写 `.bss` 数组（`0x42b0c000` 附近 / `0x42b0cff0/0x42b0dfe0`），无法得知本次开机实际走到哪个 boot marker（31–34 LCD_INIT、65–66 OSD_PROC 是否执行）；`0xe204` 打印函数只在 `0xe548` 一处被 BL，调用条件未追；无 UART/BOOT 日志/标记读回。
8. **主 UI“无操作超时→关屏/关背光”的计时器和回调、以及“半按快门→按键/GPIO/ADC 唤醒→重开 LCD”的具体处理函数**都未定位；`0x209c40/0x209c74` 对应哪块显示设备（板载 LCD 还是其它输出）未确认。
9. **面板描述符 `0xc09d0638` 的 `+0x58` 子表静态为 0**，运行时填充来源未查清，不能完全排除选错面板/面板测试模式；`0x2235b8` 的 13 路面板命令分发细节未逐条核对。
10. **启动时谁调用卡初始化、无卡时返回什么**：`BT_*` 打点表写入函数未找到（只找到 `0x169ac/0x29500` 读表），无法证明 `WAIT_CARD_INIT` 的等待条件与超时行为。
11. **NAND 数据区完整布局**未解出：PTBL 头魔数 `0x49444840`、分区 ID `0x10000008`、记录魔数 `0x49525640` 的结构含义与“首启初始化”是否存在未证实（可能在 IPL/BOOT 里）。
12. **无实机/仿真/UART 验证**（相机目前也不枚举 USB）：所有“运行期行为”推断都只基于解码后的 3.2-cn 镜像 + 用户描述（能开机、红绿蓝循环、半按快门唤醒、插卡重启现象不变）；用户那张 SD 卡里是否恰有 `\FIRMWARE.BIN` 或 `DCIM` 目录也未知。

### 5.3 证据边界/小偏差（留给下一位复核者）

- `base` 判断沿用本轮结论（运行时 0x0、入口 0x2000、原始打包 `.ROM.*` 存储视图 0x10000000）；入口由向量表 0x20 字面量 0x2000 实测复核（文档员实跑 `base_check.py`、`dtext.py 0x2000 0x2040` 确认）。
- 解码镜像来自仓库 `decoded/cn/3.2-cn/`，与 `official_3.2-cn/firmware.bin` 及 `versions/cn/3.2-cn/unpacked/` 逐字节交叉核对；第三方 `lzss.js` 解码与 okumura 镜像有 7064 字节/2277 段差异，差异区 okumura 无效 ARM 字 3/835 vs lzss.js 16/835，故以 okumura 为准。
- 多视角指出的地址/指令偏差已合并进各节（如 `0x21c4c0` 寄存器步长、描述符字段偏移 `+0x18/+0x1c/+0x24`、`0xe254 cmp r2`、`0x54e554` 非三连、`0x111a0c` 所属函数、`0x110f9c` 循环不落到 `0x111184`、`0xf7ec` 调用点前两处同为 `0xf848`、`0x47444` 应为 `0x47440`、marker 索引补 54、`0x43f914` 描述符字节从 `0x43f910` 起算的偏差）。
- 存储视角的“全镜像不存在存储错误→纯色填充路径”是 5 样例外推，未独立证明，文中仅以 unconfirmed 记录。
- 文档员仅复核了本文档头列出的命令（`base_check.py`、`rgb_hex.py`、4 段 `dtext.py`、字符串读取、PTBL 读取）；其余地址与结论来自本轮四视角工作记录及独立复核结果，**未在写文档时逐条重跑**。

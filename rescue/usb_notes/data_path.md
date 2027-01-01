# BOOT.BIN mode=1（USB）固件数据通道分析

约定：文件偏移 == 虚拟地址；ARM 小端。所有地址均为 BOOT.BIN 偏移。反汇编用
`python -I _extract/disasm0.py _extract/dump/BOOT.BIN <起> <止>`，必要时用 capstone 线性反汇编。

## 1. 结论速览

- **mode=1 不走文件**：`0xe4c8`(IM_open) 只被 mode=0 分支 `0xcf4c`、`0xd5a8` 调用；`0xe648`(read) 只被
  `0xcfac`、`0xd71c` 调用；`0x135b8` 只被 `0xe648` 内的 `0xe68c` 调用；`0x139c4/0x13a84` 只被 SD 文件系统封装
  `0xdb30/0xdb7c`（`0xdb64/0xdb70/0xdbec/0xdf90/0xdf9c/0xf014`）调用。
- **固件字节来自 USB 接收回调，直接追加进 RAM 缓冲**：
  - 全局缓冲描述：`[0x45545000]` = 已收字节计数；`[0x45545004]` = 当前写指针；`[0x45545008]` = 结束/数据指针。
  - 追加函数 `0x1e204`：`r2=[0x45545004]`，逐字节把 `r0` 指向的 `r1` 字节写入 `[r2++]`，再
    `[0x45545004]=r2`、`[0x45545000]+=r1`（0x1e204-0x1e238）。
  - `0x1e204` 只在 `0x29f44` 被调用（`0x29ee8` 命令 0x1d 分支）。
- **先收整包，后校验**：所有字节（0x100 字节头 + 主内容 + 各子记录的头和内容）先连续写入 `0x4554500c`，
  最后一条 `packet[0]==0x03` 结束包（命令字节 `packet[5]` 必须是 0x1d）才触发
  `CheckFirm(1)@0x1dcb4` → `TransFirm(1)@0x1dce8`。设备不会单独“先要 0x60 字节头”。
  `0x60` 只是 CheckFirm 内部拷到栈上做判断/备份的字节数（0xd72c `memcpy(sp+0x30, 0x4554500c, 0x60)`，
  最后 0xda48 再写回）。
- 官方 3.2-cn 包（11,704,832 字节，0xB29A00）在内存里正好占
  `0x4554500c .. 0x4606ea0c`。

## 2. USB 包与状态机（数据如何到达）

### 2.1 两条入口函数
- `0x1ddf4`：USB 事件主循环（0x1ddf4 起，`push {r0,r1,r2,r3,r4,r5,r6,r7,sl,lr}`）。
  用 `0x1e310` 清超时，`0x226dc(buf=[0xc010004c], len)` 读 USB 数据。
  - 先读 4 字节（0x1de30-0x1de3c，`r1=4`），若 `packet[0]==0x1b` → 0x1de88 算总长
    `r5 = packet[2] + 2 + (packet[3]<<8)`（上限 0x8002，0x1dea0-0x1dead），
    把 `packet+4` 起 `r5` 字节读进 `[0xc010004c]`（0x3c 起步，再 0x40 一块），
    校验读到的字节数 == r5（0x1df90-0x1df94），然后 0x1dfa8-0x1dfb0：
    `r0=packet, r1=r5, r2=&status` → `bl 0x1d7d8`。
- `0x1d7d8`：USB 命令处理器（0x1d7d8-0x1ddf0）。
  - `packet[0]=0x1b`、`packet[1]=0x43` 才接受（0x1d844-0x1d880）。
  - `sl = packet[2] | packet[3]<<8`（0x1d844-0x1d868），`subcmd = packet[4]`，
    `r4 = packet+4`，跳表 0x1d8a0（7 项半字，基址 0x1d8a4）：
    0→0x1d8b0，1→0x1d8fc，2→0x1d954，3→0x1d974，4→0x1dd68，5→0x1d974，6→0x1dd68。
  - 子命令 3/5（0x1d974）：`r5 = packet[5]`（命令字节），数据从 `packet+6` 起，
    长度 `sl-2`。调 `0x29ee8(r0=cmd, r1=0, r2=packet+6, r3=sl-2)`（0x1d980-0x1d994）。
  - 子命令 0（0x1d8b0）：packet[5] 作 r0、`packet[6..9]` 的 32 位小端值作 r1，调
    `0x29e1c`（0x1d8d0-0x1d8d4）。

### 2.2 解锁魔数（必须先做）
- `0x29e1c(r0, r1)`：若 `r0==0x20`，把 `r1` 写入 `[0xc0107b44]`（字面量池 0x29f7c → 0xc0107b44）；
  其他值返回错误（0x29e1c-0x29e3c）。
- 即：主机先发 `1b 43 <len> 00 20 <32-bit LE 0x0FEDBEBE>`（packet[4]=0，packet[5]=0x20，
  packet[6..9]=BE BE ED 0F）。之后 `[0xc0107b44]==0x0FEDBEBE`。
- `0x29e40(0x20)` 就是读回 `[0xc0107b44]`（0x29e78-0x29e8c，字面量 0x29f7c）。

### 2.3 数据追加规则（0x29ee8）
- `r0` = 命令字节；只有 `0x16` 和 `0x1d` 被处理（0x29efc/0x29f04）。
- 命令 `0x1d`：要求 `[0xc0107b44] == 0x0FEDBEBE`（0x29f08-0x29f1c，0x29f88=0x0fedbebe）。
  - 若 `r1==0`：`[0x45545000]=0`、`[0x45545004]=0x4554500c`（0x29f24-0x29f38）。
  - 若 `r1<=2`（0/1/2 都算）：`bl 0x1e204(r2=ptr, r3=len)` 追加（0x29f3c-0x29f44）。
- 命令 `0x16`：`r1==0` 时把 `min(r3,0x20)` 字节复制到局部栈缓冲（0x29f4c-0x29f6c），不写入固件缓冲。

### 2.4 连续数据包（packet[0]==0x02/0x03）
首包（0x1b/0x43 子命令 3/5）处理完（0x1d9cc-0x1da08）后进入内层循环 0x1da84：
- `0x1daa8-0x1dab0`：`0x226dc([0xc010004c], 4)` 读 4 字节头；`packet[0]` 判断在 0x1dac4-0x1daf4：
  - 0x02 或 0x03 → 0x1db00 读剩余数据；
  - 0x1b → 返回 6（0x1dae0-0x1daec，让外层重新当命令包处理）；
  - 0x00 / 0xff → 返回 -2。
- `0x1db00`：`r6 = packet[2] + 2 + (packet[3]<<8)`，上限 0x8002（字面量 0x1e10c=0x8002）；
  从 `packet+4` 读 `r6` 字节（>0x3c 时先 0x3c 再补读），并核对实际读入 == r6（0x1dbbc-0x1dbc0）。
- `0x1dc00-0x1dc10`：`sl = packet[2] | packet[3]<<8`（**载荷长度，不含头**）；
  `0x1dbe8`：`[0xc01084e2] = packet[1]`（序号）。
- 0x02 分支（0x1dc20→0x1da0c）：
  - 要求 `[0xc01084e6] == packet[1]`（0x1da0c-0x1da20），否则错误 0x18；
  - `[0xc01084e6]++`；
  - `0x29ee8(cmd=r5, r1=1, ptr=packet+4, len=sl)` 追加 sl 字节（0x1da4c-0x1da54）；
  - `bl 0x1e280` 发 ACK（0x1da74；0x1e280→0x22634 发送），然后回到 0x1da84。
- 03 分支（0x1dc28 等）：
  - 同样检查 `packet[1] == [0xc01084e6]`（0x1dc30-0x1dc48）；
  - `[sp+0xc]=2`，`0x29ee8(cmd=r5, r1=2, ptr=packet+4, len=sl)` 追加（0x1dc4c-0x1dc64）；
  - 若 `r5==0x1d` 且 `0x29e40(0x20)==0x0FEDBEBE`：`[0xc01084e5]=0`、`[0xc01084e7]=1`（0x1dc68-0x1dc9c）；
  - 0x1dca0：若 `[0xc01084e7]!=0` → `0x1dcb4 bl 0xd4e4(1)` CheckFirm(1)；
    接着 `0xe1b0`（空壳，保留 r0），若返回值==1 → `0x22634` 收发 → `0x1dce4-0x1dce8 bl 0xce7c(1)` TransFirm(1)。
- 首包（子命令 3/5）本身：
  - 载荷 `packet+6` 起 `sl-2` 字节；0x29ee8 在 `r1=0` 时先清空计数/写指针再追加（所以首包 = 整包开头）；
  - 0x1d9e4-0x1da04 复位 `[0xc01076ec]=0`、`[0xc01084e6]=0`（期望序号 0）、`[sp+0xc]=1`，并 `0x1e310`。
  - 0x1d9cc-0x1d9e0 也发一次 ACK（0x1e280）。
- 每包大小上限：`r6<=0x8002` ⇒ `packet[2..3]`（sl）≤ 0x8000；首包载荷 ≤ 0x7FFE，续包/结束包载荷 ≤ 0x8000
  （32768）字节。每包后面 2 字节（`sl` 与 `r6` 的差）被 USB 层读入但不会被 0x1e204 追加。
  ACK：首包和每个 0x02 包后都会调 0x1e280（→0xe1b0→0x22634），0x03 结束包不单独回 ACK，直接进校验。

### 2.5 数据在内存里的最终布局（mode=1）
- 0x100 字节主头：`0x4554500c .. 0x4554510c`（0xc260、0xc14c 用 `[header+0x100]` 作终止符边界）。
- 主内容：`0x4554510c` 起 `LENGTH` 字节（`0xc260`: `add r4,r8,#0x100`；`0xc4cc`: `r7=[sl+4]+r8+0x100`）。
- 之后从 `0x4554510c + LENGTH` 起按顺序排列子记录，每个子记录 = 0x100 字节头（开头为名字，如 `ND1 `）
  + 内容；TransFirmTagCheck 在 `r7` 处找 `LENGTH=`、核对名字、算 `SUM=`，匹配后 `r7 += partlen + 0x100`
  （0xc4cc、0xc65c-0xc664）。

## 3. 校验（写闪存前）

### 3.1 CheckFirm(1) @0xd4e4（mode!=0 分支 0xd700 起）
- 0xd700-0xd708：`fp=0x45545000`，`[0x45545004]=0x4554500c`。
- 0xd70c mode!=0 → 0xd8f0；mode!=3 → 0xd904。
- 0xd92c：`0x12278(0x4554500c)` 必须返回 0。
  - `0x12278` 判“是不是 IPL/系统数据”：查 0x49525640（"@VRI"）在 `ptr+0x800/+0x1000/+0x4000`，
    或 `ptr+0x1ee00` 处 0x200 字节结构（+0x1f0==0x49525640），并要求 6 个字符串表项及
    `ptr+0x1f000` 的 0x49444840（"@HDI"）等（0x12278-0x12428）。命中则返回 1。
  - 若返回 1 → 0xd93c 置 `[0xc010a784]=3`，log `BIN is IPL Firm`（0xc36c），返回 1（走 0x64 命令路径）。
  - 标志缓存 `[0xc010a7f4]`（0x12280、0x1229c）。
- 0xd72c-0xd75c：把 0x60 字节头备份到栈；`0xbbcc(0x4554500c)` Judge_Scramble：
  - 若头 4 字节已是 `LENGTH=` → 返回 0（正常/未打乱）；
  - 否则把前 0x10 字节用 `0xbaec` 解码后看前 4 字节是否 `LENGTH=`，是则返回 1（已打乱）。
  - 0xd7a4：返回 1 时 `0xbaec(0x4554500c, 0x60)` 只解头 0x60 字节。
  - `0xbaec` = ExecDecoding：每 16 字节块做字节置换+取反（0xbaec-0xbbc8），不是自逆。
- 0xd7b0：`memcmp(header, "LENGTH=", 7) == 0`。
- 0xd7c8：`strstr(header+0xa, "C59Y1")` 必须非空，且偏移 `0 <= (命中 - header) < 0x40`（0xd7d8-0xd7e8）。
- 0xd810-0xd8d0：型号令牌核对：
  - 目标串 = 常量 0xd974 `"C59Y1"`（0xd810-0xd840 复制到 sp+0x10）；
  - 从 header 里命中的 `"C59Y1"` 开始取到空格/NUL 的令牌（最多 10 字节，0xd874-0xd8ac）到 sp+4；
  - `memcmp(sp+0x10, sp+4, 0xa) == 0`（0xd8c4-0xd8d4），不等 → log `MODEL NAME DIFFERENCE` 并失败。
- 成功：0xda48 把原始 0x60 字节写回 `0x4554500c`，返回 1（0xda68）；失败返回 -1/-2（0xd7f8/0xd8e8）。

### 3.2 TransFirm(1) @0xce7c
- 0xce84 `sl=0x45545000`；0xcefc `memset(sp+0x6c,0,3)`；0xcf08 `subs r6,r7,#1`；mode=1 走 0xcff0：
  `r6=0x4554500c`，`[sp+0x70]=r6`；`[0x45545004]=0x4554500c`（0xcffc-0xd020）。
- 0xcfd0-0xcfe8：`0xc784(0x4554500c)` MCFGetFirmSizeFromBinary → 0xd028 对齐 16 → `[sp+0x6c]`。
  - `0xc784` 对每段头做 `0xbaec` 解码后找 `LENGTH=` 并沿子记录链累加 `len+0x100`（每段对齐 16）。
    明文头被 0xbaec 解码后不再含 `LENGTH=`，于是 `0xc784` 返回 0（0xc9a4-0xc9b8）；仅对打乱包有值。
- 0xd060 `0xbbcc(0x4554500c)`；若返回 1 → 0xd0a0 `0xbaec(0x4554500c, sb)`（sb=[sp+0x6c]）。
- 0xd0ac：`0xc0fc(sp+0x14, sp+0x6c)` = TransFirmTagCheck；返回值必须为 0，否则 0xd0bc 失败返回 -1（0xd4d4-0xd4dc）。
- mode=1 在 0xd0f0-0xd108 直接跳 0xd358：**跳过** mode=0 的文件大小核对（0xd118-0xd160：0xbf34 求和 vs [sp+0x6c]）。
- 0xd37c-0xd3e4：按表 0x340cc 的 10 项依次 `bl 0xbe00(id, ptr, len)`（len>0 才调）；
  返回不为 1 → 记 `FWUP_BootFirmupNandErr`（0x3420a）。
- 0xd448：`bl 0xbf6c(sp+0x14)` LoadSystemCombineContent；返回必须为 1。
- 0xd46c-0xd478：`[0x45545008]=0x4554510c`；`[0x45545000]=LENGTH`；`[0x45545004]=0x20000 或 LOADADDRESS`。
- 0xd490：状态 `[0xc010a784]`：1→命令 0x69；2→0x66；3→0x64；否则返回 -1（0xd4d8）。
- 0xd184：`0xce04(cmd, 0x4554510c, [0x45545000]=LENGTH)`。
- 0xd2e8-0xd328：`mode==0` 时日志 `FWUP_BootFirmupEnd result=1` 当且仅当 0xce04 返回 3 或 5，否则 result=0；
  随后 0xba58(0) 发事件、延时 1000ms（0x2500c）、0x121cc、0xd350 调 0xc768 并 0xd354 死循环。

### 3.3 TransFirmTagCheck @0xc0fc
- 0xc110：初始化 `[sp+0x1c]=-1`。0xc14c 保存并清零 `[header+0x100]`，结束后恢复（0xc690、0xc694）。
- 0xc170 `0x12278(header)`：返回 1 → 0xc184 `0x12270`（返回 0x20000）→ `struct+4 = 0x20000`，
  `[0xc010a784]=3`，返回 0（IPL/系统数据路径，不查 LENGTH=/SUM=）。
- 否则：
  - 0xc1c8 `strstr(header,"LENGTH=")` → 0xc1f0 `sscanf+7,"%ld"` → `struct+4` = LENGTH。
  - 0xc210 `strstr(header,"SUM=")` → 0xc238 `sscanf+4,"%ld"` → `[sp+4]` = SUM。
  - 0xc288-0xc29c：对 `0x4554510c` 起 `LENGTH` 字节逐字节累加（32 位）；0xc2c8 `cmp fp,[sp+4]`；不等失败。
  - 0xc2f0 `strstr(header,"LOADADDRESS=")`：命中 → 0xc60c：`sscanf(ptr+0xc,"%ld")` → `struct+0`；
    `[0xc010a784]=2`；`struct+0==0` 则失败（0xc640-0xc658）；否则继续。未命中 → 0xc484：
    `[0xc010a784]=1`、`struct+0=0x20000`。
  - 0xc498-0xc684 遍历表 0x340cc 的 10 个名字（PTBL/NPROG/NPG/NDATA/ND1/NLIPI/NPI/NDAT2/ND2/IPL）：
    - `strstr(header, name)`；命中则 `r7 = struct+4 + r8 + 0x100` = `0x4554510c + LENGTH`；
    - 每个名字最多尝试 10 个头：`strstr(r7,"LENGTH=")` → 解 `r7+7` 长度 `[sp+8]`；
      临时清 `[r7+0x100]`，`memcmp(r7, name, strlen(name))`；
      - 匹配：`struct + sb*8 + 8 = r7+0x100`（指针），`+0xc = [sp+8]`（长度）；再找 `SUM=` 并对
        `r7+0x100` 起 partlen 字节求和核对（0xc564-0xc5f0）；匹配后转下一个名字。
      - 不匹配：`r7 += partlen + 0x100`（0xc65c-0xc664），继续尝试。
  - 全部通过返回 0（0xc688-0xc6ac）。

### 3.4 FirmCombineDataTransfer @0xbe00 / LoadCombineContent @0xd3a0
- 表 0x340cc（10×8，{name,id}）：PTBL=0xa、NPROG=0、NPG=0、NDATA=1、ND1=1、NLIPI=2、NPI=2、NDAT2=3、ND2=3、IPL=5。
- 0xbe00：`r0=id, r1=ptr, r2=len`：
  - id==0（NPROG/NPG）→ 0xbe80：算 `r0=0xb000-((((len-1)>>17<<17)+0x20000)>>9)`、`r1=(len>>9)+1`、
    `r2=ptr`，调 `0xe284`（NAND 写/擦类操作，0xe284-0xe2f4）；返回值非 1 则失败。
  - id==2（NLIPI/NPI）→ 0xbf08：直接返回 1（跳过）。
  - id==0xa（PTBL）→ 0xbec8：先 `0xdafc(0x63, 0x2083, &ptr, sp)`（0x12078 校验 PTBL 与已装表），
    非 0 失败；若 `[sp+0xc]==1` 再 `0xdafc(0x63, 0x2082, ptr, sp)` 写入；
  - 其他 id（1/3/5：NDATA/ND1/NDAT2/ND2/IPL）→ 0xbe5c-0xbe78 打印不支持，返回 1（不写）。
- 0xbf6c LoadSystemCombineContent：只对 len>0 且 id==2 的记录，检查其内容前 4 字节 != 0x4e4c4930
  （内存字节 `30 49 4c 4e` = "0ILN"）；否则返回 0。全部合格返回 1（0xbfa0-0xc008）。

### 3.5 最终 0xce04 写闪存路径（写前条件 + 写序）
- 0xce04：`r0=cmd, r1=ptr, r2=len`。
  - `r7 = (len + 0x1ff) >> 9`（扇区数，0xce24-0xce2c）。
  - 0xce30 `0x11c08(cmd, &sp+4)`；0xce40 `0x1bf14`（置 r1=sp, r2=sp+4）；0xce48 `0x12068(cmd, sp, sp+4)`；
    非 0 → 返回 3（0xce74）。
  - 0xce54：若 `r7 > [sp]` → 返回 3。否则 0xce64/0xce68 调 `0xccec(cmd, ptr, len)`。
  - 返回：0 = 写并回读校验成功；5 = 0xccec 失败（校验不符）；3 = 前置检查失败（0xce6c-0xce78）。
- 0xccec（0xccec-0xcdfc）：
  - 接受 cmd ∈ {0x64, 0x66, 0x69, 0x6c..0x6f}（0xcd2c-0xcd44），否则失败。
  - `memset(0x5f505400, 0xff, 0x1800)`（12 扇区缓冲，0xcd10-0xcd1c）。
  - `r6 = (len+0x1ff)>>9`；`0xdafc`→`0x12078(0x63, 0x2001, &sp+4, &sp+8)` 取 `[sp+4]`。
  - 若 `r6 > [sp+4]`：先用 `0x1b54c/0x1e34c/0x1204c` 写 12 扇区 0xFF（min([sp+4],0xc) 扇区）；
    然后从 `ptr + [sp+4]*512` 写/校验尾部 `r6-[sp+4]` 扇区（0xcdac → `0xcc3c`）；
    最后写/校验开头 `min([sp+4], r6)` 扇区（0xcdc8 → `0xcc3c`）。
  - 0xcc3c：每次最多 8 扇区（0xcc80-0xcc88），写完读回 `0x5f506c00` 与源缓冲逐字比较
    （0xccac-0xcccc，`r5<<7` 个字 = r5*512 字节）；不等返回 1。

## 4. 官方 3.2-cn 包能否通过

给定：11,704,832 字节（0xB29A00）；头为 `LENGTH=7370752 C59Y1 VER=M1CN ...`。
资料 `_extract/tools_pkg/小蚁M1固件修改资料/教程/02_固件的结构.md` 给出完整头与四段：
`LENGTH=7370752 C59Y1 VER=M1CN DVR=Ver1.42 SUM=937552776 ND1 IPL PTBL`；
ND1 从 0x707900（LENGTH=4197888 SUM=299791776）、IPL 从 0xB08800（LENGTH=131072 SUM=5714438）、
PTBL 从 0xB28900（LENGTH=4096 SUM=5181），文件总长 11704832（这些数字在本工作区算过偏移，全部吻合）。
工作区里**没有**这个 11.7MB 文件本身（`find ... -size +10M` 只有 `_extract/dump/FIRM.BIN` 74MB），
所以 SUM 无法在本会话对真实文件重算；`02_固件的结构.md` 的示例输出写着四项 SUM 都对。

逐项判断（按 BOOT.BIN 代码）：
1. `0x12278(header)`：需返回 0（不是 IPL 数据）。官方头/内容在 `+0x800/+0x1000/+0x4000` 出现 0x49525640、
   或 `+0x1ee00` 处整块 IPL 头、`+0x1f000` 处 0x49444840 的可能性极低 —— 预期 0 ✓（未对真实 payload 验证）。
2. `0xbbcc`：头以 `LENGTH=` 明文开头 → 返回 0（不打乱）✓；`0xbaec` 只对副本动作（0xc7e0/0xd7a4），不影响明文。
3. `memcmp(header,"LENGTH=",7)` ✓；`strstr(header+0xa,"C59Y1")` 命中在偏移 0xf（<0x40，≥0xa）✓；
   令牌 `C59Y1` 到空格截断 == 常量 "C59Y1"（memcmp 10 字节）✓（已按头文本算过：偏移 15，后跟空格）。
4. `LENGTH=7370752`、`SUM=937552776`（资料）且 7,370,752 字节主内容逐字节和 == SUM：按资料“对”；
   本会话**未重算真实 7.37MB 数据**（文件不在）。
5. 子记录链：`0x4554510c + 0x7078ff` → 下一头在 RAM `0x45c4c90c`；依次 ND1（`0x45c4c90c`）、
   IPL（`0x4604d80c`）、PTBL（`0x4606d90c`），名字、LENGTH、SUM 均与资料一致（名字 memcmp 与偏移已算；
   SUM 未对真实数据重算）。PTBL 头的长度 0x1000 是 8 扇区。
6. `LOADADDRESS=`：官方头没有 → 状态 1，命令 0x69（写 MAIN）✓。
7. `0xbf6c`：官方包无 NLIPI/NPI（id 2）记录 → 返回 1 ✓。
8. `0xbe00`：ND1/IPL id 为 1/5 → 直接返回 1（跳过）；PTBL id 0xa → 0x2083 校验（与已装表比较，
   官方 PTBL 不变时通过且 `[sp+0xc]!=1` 不写）→ 返回 1 ✓。
9. `0xce04(0x69, 0x4554510c, 7370752)`：ceil(7370752/512)=14396 扇区（整除）。`[sp]` 的容量若 ≥14396
   则进入 0xccec；写序：12 扇区 FF → 从扇区 [sp+4] 起的尾部 → 开头 [sp+4] 扇区；每块回读比对。
   0xce04 的容量检查在无真机/无 NAND 模拟下不能验证，但就大小而言 7.37MB 是正常 MAIN。
10. 位数一致：`0x100 + 7370752 + 0x100 + 4197888 + 0x100 + 131072 + 0x100 + 4096 = 0xB29A00` ✓
    （RAM 结束 0x4606ea0c）。mode=1 不做整包大小检查（0xd118 分支仅 mode 0/3）。

**结论**：结构上能通过 CheckFirm(1) 与 TransFirmTagCheck(1) 的全部头/型号/长度/名字/SUM 校验
（前提是真实文件的 SUM 与资料一致且 `0x12278` 未误判）；本会话实际验证了头的字符串/偏移/条件分支，
未能对 11.7MB 真实字节流重算 SUM 或实测 NAND 写入。

## 5. 证据索引（BOOT.BIN 偏移）
- USB 命令处理器 0x1d7d8-0x1ddf0；跳表 0x1d8a0；子命令处理 0x1d8b0/0x1d8fc/0x1d954/0x1d974/0x1dd68。
- 解锁写 0x29e1c（0x1d8d4 调用，字面量 0x29f7c=0xc0107b44）。
- 追加 0x1e204（仅由 0x29f44 调用）；缓冲全局 0x45545000/04/08（字面量 0x1e27c、0x29f8c、0xced4、0xd958）。
- 命令过滤 0x29ee8（0x29f04-0x29f44；0x29f88=0x0fedbebe；0x29f8c=0x45545000）。
- 流式收包 0x1da84-0x1dc68；0x29e40(0x20) 0x29e78-0x29e8c。
- CheckFirm 0xd4e4-0xda70（0xd92c 0x12278；0xd72c 头备份；0xd768 0xbbcc；0xd7b0 LENGTH=；0xd7c8 C59Y1；
  0xd810-0xd8d0 型号；0xda48 恢复）。
- Judge_Scramble 0xbbcc；ExecDecoding 0xbaec-0xbbc8；0x12278-0x1242c（IPL 识别）。
- TransFirm 0xce7c-0xd4e0；0xc784 MCFGetFirmSizeFromBinary 0xc784-0xcc38；0xbf34 0xbf34-0xbf68；
  TransFirmTagCheck 0xc0fc-0xc6ac；表 0x340cc。
- FirmCombineDataTransfer 0xbe00-0xbf30；LoadSystemCombineContent 0xbf6c-0xc00c；0xe284-0xe2f8。
- 写闪存 0xce04-0xce78；0xccec-0xcdfc；0xcc3c-0xcce8；0xdafc 0xdafc-0xdb0c；0x12078。
- 文件 I/O 只在 mode=0：0xcf10-0xcfb4、0xd51c-0xd5c0（IM_open 0xe4c8、close 0xe5e4、read 0xe648→0x135b8）。
- 日志文本：0x3420a FWUP_BootFirmupNandErr、0xd620 LoadSystemCombineContent ERROR、
  0xc6e8 sumcheck error、0xc6cc LENGTH=%d top、0xc718 BIN is BOOT Firm、0xc36c BIN is IPL Firm、
  0xd648 Firmware Write Start、0xd9bc MODEL NAME (CUR:%s / BIN:%s)、0x3425e FWUP_BootFirmupEnd。

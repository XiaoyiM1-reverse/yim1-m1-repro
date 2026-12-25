<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/colour_topdown.md -->

# The colour mode from the menu down to the picture (YI M1, firmware 3.2-cn, C59Y1)

Offline work only: listing, plus single functions run in `tools/armemu.py`. No camera was connected. Nothing here has been
seen on a real picture; "changes" always means values in registers or memory.

Marks: **[E]** run in the emulator, **[R]** read in the code or data, **[I]** inferred, **[U]** not established.

Reproduce: `PYTHONUTF8=1 python tools/colour_probe.py` (all checks, 2-3 minutes) or one of its commands
`map select still lv hooks share combine scene whatif`. Tables with all values: `notes/colour_tables.json`.

Words used below:
- **enum**: the number the imaging side uses for a colour mode (0x00, 0x18, 0x27, 0x01, 0x26).
- **id**: first argument of the configuration function 0x3D7FA0. 1 = still, 0 = live view, 3 = movie.
- **profile**: index 0..9 that picks one copy of the base tables (section 5).
- **hook**: one of four small functions that overwrite the base values for a colour mode (section 6).
- **G** = 0xC1469694, the imaging globals. **ctx** = the 0x17C-byte structure that 0x3D7FA0 works from.
- **M1, M2**: the two 3x3 matrices of the block RGBLMAT. **CEQ**: the 24-node colour equaliser. **CEQ_YGAM**: its luma curve.

## 0. Short answers

1. **Path.** Menu value 0..4 (property **0x69**, not 0x0B) -> byte table 0x52A59A -> enum at 0xC140108C -> shot structure +0x88
   (still) or IN+8 (live view, movie) -> G+0x94 (`cam_color_mode`) -> ctx+0x44 -> four hooks. [E]
2. **Nothing else in the configuration reads the mode.** Exactly four instructions read ctx+0x44: 0x3E5B6C, 0x3E5C1C, 0x3E5C8C and
   0x3E665C. [E, 345 runs over all ids and many field values; the register-side analysis found the same four]
3. **What each mode changes against Standard** (number of registers, same for still, live view and movie) [E]:

   | mode | enum | registers | M2 | YCMAT chroma rows | CUVCONT | CEQ nodes | CEQ_YGAM curve |
   |---|---|---|---|---|---|---|---|
   | Standard | 0x00 | - | base | base | base | base | off |
   | Vivid | 0x18 | 84 | own | own | own | own | S curve 0x87747E |
   | Portrait | 0x27 | 18 | base | base | base | base | brighter curve 0x8773F6 |
   | NaturalBW | 0x01 | 6 | **all zero** | base | base | base | off |
   | HContrastBW | 0x26 | 81 | **all zero** | base | base | as Vivid | as Vivid |

4. **Tables.** Only four data tables depend on the mode, all in .rodata at 0x877386-0x8774E5. One belongs to Portrait alone, three are
   shared by Vivid and HContrastBW. Everything else that is special about Vivid is a constant inside code. Standard is the
   base data in .data, one copy per profile, shared by every mode that does not overwrite it. (Section 8.)
5. **Black and white** is made by clearing M2, which feeds chroma. It is not a special path. (Section 9.)
6. **User levels.** Fields for colour level, contrast and sharpness exist and are carried along, but no menu sets them and no code of
   the configuration reads them. (Section 10.)
7. **Video.** The imaging code would apply a mode to a movie exactly as to a still, but the settings side never lets it: video and
   scene positions always run as Standard. (Section 3.1.)

## 1. Corrections to what was known at the start

| Starting note | Finding |
|---|---|
| Colour mode is property 0xB, worker 0x45188 | Property **0x69**, worker 0x44AA8, converter 0x41464 [E]. 0x0B is only the id of the name table 0xC09C2B18. Property 0x0B writes u8 [0xC1401074+0xA2], something unrelated [R] |
| 0x889F8 / IN+0x60 may carry the mode | It is the movie format. It goes to G+0x31C and ctx+0x130 and picks the profile for id 3 [E]. The mode is IN+8 |
| RGBLMAT = 0x30115000, YCMAT = 0x30115900, ... | The dumper prints a block name **before** its ranges: RGBLMAT is 0x30115100-13C, YCMAT 0x30115A00-A2C, Y_GAMMA 0x30115E00-E4C [R] |
| 0x30210E4C is the live-view Y curve | It is the shadow copy of Y_GAMMA for bank 0. That block is off in the stock firmware and its hook 0x3E5BC4 is a bare `bx lr`, so it does not depend on the mode [E, R] |

Two statements in other notes of this folder that I tested and found different:
- `notes/ui_menu.md` section 4 says scenes have no colour rendering of their own. That test left the exposure program at its default.
  In the scene position the firmware sets program 5, and then six of the nine scenes do change the curve or the gain (section 10.2). [E]
- `notes/ui_menu.md` section 2 suggests that changing 0x15A818 alone lets video use the mode. The settings check 0x15C018 puts the video
  slot back to 0 afterwards, so a second word is needed (section 3.1). [E]

## 2. Menu item, stored value, enum

| Menu text | stored value | enum | remote name |
|---|---|---|---|
| Standard | 0 | 0x00 | Standard |
| Vivid | 1 | 0x18 | Vivid |
| Portrait | 2 | 0x27 | Portrait |
| Natural B&W | 3 | 0x01 | NaturalBW |
| H contrast B&W | 4 | 0x26 | HContrastBW |
| (5 and more) | 5.. | 0x00 | - |

- Mapping run in the emulator for values 0..7. [E] The byte table **0x52A59A = 00 18 27 01 26** (.rodata) has one user, the literal word at
  0x41B80. The range check is `cmp r0,#4` at 0x41470. The next table starts at 0x52A59F, so it cannot grow in place. [R]
- Names: the status JSON 0x153B8C asks for property 0x69 and takes the text from the record at 0xC09C2B18. [R]
- Templates use another numbering, table 0xC09C3374: Auto 0, Vivid 1, Portrait 2, BW 3, HighContrastBW 4, Standard 5. Value 5 therefore
  really occurs and gives enum 0. [R]
- The enum has other values in principle. Values 0x00-0x3F were tried: only 0x01, 0x18, 0x26 and 0x27 change anything. [E]

## 3. The chain, function by function

### 3.1 Settings

| Step | Address | What it does | Mark |
|---|---|---|---|
| menu setter | 0x15A7E0(prop, value) | case 0x69: writes the value into slots 0-4 of the copy at 0xC1414E3C. Mask at 0x15A818 `mvngt r1,#0xE0` | E |
| apply | 0x15C5BC(prop, value), switch 0x6B90B8, case 0x15C880 | calls 0x428FC, which posts worker 0x44AA8 | R |
| worker | 0x44AA8 | copies the value to `current` 0xC1415EDC, then runs the converter | R |
| **converter** | **0x41464**(prop, slot) | v = current[prop*8+slot]; enum = v <= 4 ? table[v] : 0; stores u32 at **0xC140108C** (= 0xC1401074+0x18) at 0x41484 | E |
| mode dial | 0x41A78 -> 0x41960 | walks the property table 0x52AF64 (71 records {property, class, converter, load}; record 0x52B214 is the colour mode) and runs every converter for the new slot | E |
| settings check | 0x15C018 (from 0x15D670 and 0x15D7E4) | for slots 5 and 6: any value other than 0 is set back to 0. For slots with value 3 or 4: switches property 0x6B (white-balance bracketing) off if the getter reports it active | E (second part with the getter forced) |

Slots, selected by the dial byte u8 [0xC1401074+0xA9] through 0x40A28 (byte map 0x52A523): 0 Auto, 1 P, 2 A, 3 S, 4 M, 5 video,
6 scene, 7 template. [E]

**Consequence for video.** Slot 5 is left out by the setter and cleared by the settings check, so stock video and scene pictures are always
Standard. In the emulator [E]:

| Change (emulator memory only) | slots after choosing value 1 | enum in the video position |
|---|---|---|
| none | 1 1 1 1 1 0 0 0 | 0x00 |
| 0x15A818: C3E010E0 -> C3E010C0 | 1 1 1 1 1 **0** 0 0 | 0x00 |
| the same and 0x15C03C: 8A000000 -> 1A000000 | 1 1 1 1 1 **1** 0 0 | 0x18 |

With both words the live view (id 0) and movie (id 3) registers in the video position differ from Standard in the same 84 registers as a
Vivid still. The scene slot is still cleared and the template slot is left alone. How the menu behaves in the video position with a
value there was not looked at. [U]

### 3.2 Live view and movie

| Step | Address | What it does | Mark |
|---|---|---|---|
| input | 0x81DA4(id, IN) | IN+0 id, +4 colour level, **+8 enum**, +0xC adj_pic, +0x10 edge, +0x14 scene code, +0x60 movie format, +0xAC colour management | E |
| wrapper | 0x81F04(id) | calls 0x81DA4 and 0x355B38. Callers: 0x35284 0x85384 0x9BBE0 0xABE34 0xFE8A0 (id 0), 0x9E848 0x9EBE8 (id 1), 0x87F40 (id 3) | R |
| receiver | 0x355B38(IN) | fragment 0x354AD8 writes G+0x90 and **G+0x94**; then G+0x9C, A0, 50, 32C, 31C ...; builds ctx with 0x3D8A08; calls 0x3D7FA0 | E |
| second path | 0x86728 -> 0x86A7C -> 0x3544C8 | periodic exposure and white-balance parameters of the live view. Writes the same enum to G+0x94 and the exposure program to G+0x4C | R |

### 3.3 Still capture

| Step | Address | What it does | Mark |
|---|---|---|---|
| shot structure SP | 0xF6088(SP, x), at 0xF60DC-0xF60E0 | **SP+0x88 = enum**; +0x10 level, +0x14 adj_pic, +0x18 edge, +0x0C white balance, +0x40 exposure program. Called by five still sequences: 0x7DD5C 0x93620 0xC253C 0xC26CC 0xEE3AC. Sister function 0x10D0F8 | E |
| hand-over | 0x358438 -> 0x3580E4(SP) | SP+0x88 -> **G+0x94**, +0x10 -> G+0x90, +0x14 -> G+0x9C, +0x18 -> G+0xA0, +0x40 -> G+0x4C, +0x58 -> G+0x50 | E |
| acquisition | 0x357FC0 -> 0x355AEC(1) | template 0x85F334, ctx from G, 0x3D7FA0(1, ctx), shadow bank 1 | E |
| HDR (name inferred from scene code 0x31) | 0x938BC -> 0x355E44 (CEQ alone, through 0x3D8110) and 0x355DF8 (YCMAT alone, through 0x3D810C) | sets these two blocks again with the ctx of the shot (copy at 0xC14B8710). Same hooks, same mode, same register differences | E |

### 3.4 RAW to JPEG, where the still picture gets its look

| Step | Address | What it does | Mark |
|---|---|---|---|
| ctx of the shot | 0x355C40, 0x355CCC(1, ctx) | called at 0x7DDC4-0x7DDD4 and 0x93768-0x93774. Stores a ctx in the parameter block of the shot at +0x144, so the enum is at block+0x188 | E, places R |
| development | 0x11FF08 (caller 0x120E7C) | 0x11FFC0 calls 0x355C58(ctx), 0x11FFCC calls **0x355C88(1, ctx)** -> 0x3D7FA0(1, ctx) | E for the two calls |
| RAW record | 0x3D8EF0 (from 0x3563D4), 0x3D9018 (from 0x356460) | write and read the ctx in the file record; ctx+0x44 is record+0x28 | E |

Acquisition and development give the same register differences for every mode. [E] The same calls also occur at 0x9EC0C-0x9EC2C,
0xA0BBC-0xA0BDC and 0x327820. [R]
0x3D9018 is reached from 0x967B4, which looks like the in-camera RAW development, so a RAW file keeps the enum of its shot. [I]

### 3.5 Other readers of the enum at 0xC140108C

All of them only copy the value into a parameter structure or a save area; none branches on it. [R]
- 0xC0280: file information +0x240. 0xB7ED8 sets a flag at 0xC1510F08 when it is not 0, 0xB7F90 also reads it (EXIF-type data [I]).
- 0xF6A0C: record information, u16 at 0xC1403E38+0x60.
- 0xAF668: generic getter 0xAF2B0 with id 0x3F5 or 0x7D3.
- 0x2A4EC 0x41454 0x7F450 0x97E80 0x9ACA8 0x9B16C 0xA12B4 0xFBE44 0xFEFF8 0x106C5C 0x10D138, and save/restore at 0xFC570 0xFC8DC 0xFCC8C.

Writers: 0x41484 (menu), 0x96234 (restore from 0xC14109D0), 0xB05AC (start-up), 0xD0DA8 (forces 0 in one capture state,
[0xC1401074+0x7C] = 0xB), 0xFC530 0xFC760 0xFCAD0 (restore), 0x1062AC (service or host command). [R]

0x3562F8 reads M2 back from the shadow registers and stores it as a 3x3 matrix in the file information. It is metadata, and it is how the
coefficient order was confirmed. [E] The DNG colour matrices are constants in code and do not depend on the mode. [E]

## 4. Descriptor table 0xC09E1FA8

91 records of 0x34 bytes: name (0x18 bytes), +0x18 address, +0x20 size, +0x24 type. Users 0x3D23A0, 0x3D28E4 and 0x3D3018 only
dump values, so the table is a legend and not part of the processing. [R]

| index | name | address | in G |
|---|---|---|---|
| 13 | cam_exp_program | 0xC14696E0 | +0x4C |
| 14 | cam_evmode (scene code) | 0xC14696E4 | +0x50 |
| 15 | cam_scene | 0xC14696E8 | +0x54 |
| 17 | cam_wb | 0xC1469720 | +0x8C |
| 18 | cam_color_level | 0xC1469724 | +0x90 |
| 19 | **cam_color_mode** | **0xC1469728** | **+0x94** |
| 20 | cam_adj_pic | 0xC1469730 | +0x9C |
| 21 | cam_edge | 0xC1469734 | +0xA0 |
| 22 | color_management | 0xC14699C0 | +0x32C |
| 23, 24 | wb_adjustment_BA / GM_step | 0xC1469980, 0xC1469984 | +0x2EC, +0x2F0 |

ctx fields filled by 0x3D8A08 [E for the bold ones]: **+0x10 exposure program, +0x14 scene code**, +0x18 scene, +0x3C white balance,
+0x40 colour level, **+0x44 colour mode**, +0x4C adj_pic, +0x50 edge, +0x70 ISO, **+0x120 mixed flash light, +0x130 movie format,
+0x13C colour management, +0x148 bank**, +0x178 range extension.

## 5. What 0x3D7FA0 selects

- Shadow bank (0x3D8D10): 1 for ids 1, 2, 6, 7, 0xF, 0x17, otherwise 0. [E]
- Profile (0x3D613C) [E]: id 1 -> 1, or 2 when ctx+0x120 is 1. Id 3 by ctx+0x130 = 0..9 -> 6 6 5 4 6 9 8 7 6 6. All other ids -> 3.
- Enable tables 0x877E30 (row + 4*0x3D609C(id)): all colour blocks are on for ids 0, 1 and 3. Ids 0x15, 0x16 and 0x17 do not use the colour
  mode. [E]
- The functions write shadow memory (0x30210000, bank 1 at +0x30000). 0x2ADBD8 builds the list that loads the real registers 0x3011xxxx.

## 6. The four hooks

Order inside each block function: provider copies the base table -> formatter -> **hook** -> writers.

| Block | hook | size | call site | parameter block | reads the mode at |
|---|---|---|---|---|---|
| CUVCONT (block function also does APSUP) | 0x3E5B6C | 0x54 | 0x3D6D94 | sp+0xC | 0x3E5B6C |
| RGBLMAT | 0x3E5C18 | 0x74 | 0x3D751C | sp+0xC | 0x3E5C1C |
| YCMAT | 0x3E5C8C | 0x28 | 0x3D7668 | sp+4 | 0x3E5C8C |
| CEQ | 0x3E664C | 0x3D8 | 0x3D7920 | sp+4 | 0x3E665C |

Calling rules [R, call sites reached E]: `blne`, so the hook is skipped for id 0x17. r0 = id, r1 = parameter block, r2 = ctx. The return value is not
used. The code after the call uses r4 (ctx) and sp, so keep r4-r11 and sp; r0-r3, ip and lr are free. Every hook has exactly one call site.
0x3E664C leaves through `b 0x34B29C`, which is `add sp,#0x14; pop {r2,r4-r8,sb,sl,fp,pc}`.

Ways into the block functions: all four from the dispatcher. The CEQ function 0x3D77B8 is also entered from 0x355F18 (colour management
changed) and from 0x3D8110, the YCMAT function 0x3D75FC also from 0x3D810C; these last two belong to the HDR sequence of section 3.3. Every way
passes a ctx, so a replaced hook sees the mode in each case. [R, HDR also E]

## 7. What each mode writes

### 7.1 RGBLMAT, hook 0x3E5C18

Two signed 3x3 matrices, 11 bits per coefficient, 512 = 1.0, every row sums to 512. Order: **RR RG RB, GG GR GB, BB BR BG** (own channel
first; confirmed with 0x3562F8). M1 = params +0x00..+0x20 -> 0x30115100-114. M2 = params +0x24..+0x44 -> 0x30115118-12C.

| | RR | RG | RB | GG | GR | GB | BB | BR | BG |
|---|---|---|---|---|---|---|---|---|---|
| M1, all modes | 827 | -330 | 15 | 570 | -69 | 11 | 648 | 28 | -164 |
| M2 Standard, Portrait | 827 | -330 | 15 | 570 | -39 | -19 | 648 | 48 | -184 |
| M2 Vivid | 767 | -304 | 49 | 474 | 9 | 29 | 459 | 67 | -14 |
| M2 NaturalBW, HContrastBW | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

M1 feeds luma and M2 feeds chroma. [I, strong: the black-and-white modes clear only M2, the luma row of YCMAT is unchanged, and those pictures
are not black]

Registers: +0 in [10:0]; the next two in [10:0] and [26:16]; and so on for each row: 100, 104, 104h, 108, 10C, 10Ch, 110, 114, 114h.
M2 is the same at +0x18. [E]

Code: 0x3E5C24 `subs r0,#1`, **0x3E5C28 0A000003** `beq 3E5C3C` (enum 1: clear), 0x3E5C2C `subs r0,#0x17`, 0x3E5C30 `beq 3E5C50` (Vivid),
0x3E5C34 `cmp r0,#0xE`, **0x3E5C38 18BD8010** `popne {r4,pc}` (not 0x26: done), 0x3E5C3C-0x3E5C4C clear M2.

### 7.2 YCMAT, hook 0x3E5C8C

Y row (4096 = 1.0) 1225 2404 467 for all modes. Chroma rows work on colour differences, 512 = 1.0:
Cb = (Cb_R*(R-G) + Cb_B*(B-G)) / 512, Cr = (Cr_R*(R-G) + Cr_B*(B-G)) / 512. The variant for id 0x17 is BT.601 in this reading. [I, strong]

| | Cb_R | Cb_B | Cr_R | Cr_B |
|---|---|---|---|---|
| Standard, Portrait, both B&W | -90 | 360 | 320 | -42 |
| Vivid | -167 | 793 | 435 | -108 |

Params +0x10..+0x1C -> 0x30115A14 [9:0], [31:16] and 0x30115A18 [15:0], [25:16]. Cb_R and Cr_B are 10-bit signed. The real width of Cb_B and Cr_R was not
established; the largest value the firmware uses is 793. [U]

### 7.3 CUVCONT, hook 0x3E5B6C

Params +0xE4, +0xE8, +0xEC -> 0x30116704 [8:0], [20:12], [28:24]: Vivid 16, -10, 2; all others 15, -20, 2. [E] The meaning is not
established; it is a small change next to the others. The hook also writes six words that are the same for all modes.

### 7.4 CEQ nodes, hook 0x3E664C

24 nodes. Each has a source and a target for luma, chroma and hue. Hue is the angle atan2(Cr, Cb), 65536 = 360 degrees.

Target divided by source (Portrait and NaturalBW = Standard, HContrastBW = Vivid):

| node | hue | near | Standard L | Standard C | Standard hue shift | Vivid L | Vivid C | Vivid hue shift |
|---|---|---|---|---|---|---|---|---|
| 0 | 11.0 | blue-magenta | 1.000 | 1.000 | 0 | 1.000 | 1.000 | 0 |
| 1 | 43.9 | magenta | 1.000 | 1.000 | 0 | 1.000 | 1.000 | 0 |
| 2 | 74.2 | magenta-red | 1.000 | 1.000 | 0 | 1.000 | 0.879 | 0 |
| 3 | 108.1 | red | 1.000 | 1.000 | 0 | 1.000 | 0.879 | 0 |
| 4 | 127.0 | skin | 1.000 | 1.000 | 0 | 1.000 | 0.781 | 0 |
| 5 | 128.8 | skin | 1.000 | 1.000 | 0 | 1.000 | 0.781 | 0 |
| 6 | 129.7 | skin | 1.000 | 1.000 | 0 | 1.000 | 0.781 | 0 |
| 7 | 134.9 | skin | 1.000 | 1.000 | 0 | 1.000 | 0.781 | 0 |
| 8 | 142.3 | orange | 1.000 | 1.000 | 0 | 1.000 | 0.879 | 0 |
| 9 | 154.5 | orange-yellow | 1.000 | 1.000 | 0 | 1.000 | 0.977 | 0 |
| 10 | 162.4 | yellow | 1.000 | 1.000 | 0 | 1.000 | 0.977 | 0 |
| 11 | 180.9 | yellow-green | 1.000 | 1.172 | +11.4 | 1.000 | 1.172 | +11.4 |
| 12 | 190.8 | yellow-green | 1.000 | 1.172 | +11.3 | 1.000 | 1.172 | +11.3 |
| 13 | 226.5 | green | 1.000 | 1.172 | 0 | 1.000 | 1.172 | 0 |
| 14 | 281.7 | cyan | 1.000 | 1.000 | 0 | 1.000 | 1.000 | 0 |
| 15 | 306.6 | cyan-blue | 1.000 | 1.000 | 0 | 1.000 | 1.000 | 0 |
| 16 | 316.2 | sky blue | 0.820 | 1.367 | 0 | 1.000 | 1.000 | 0 |
| 17 | 316.8 | sky blue | 0.820 | 1.367 | 0 | 1.000 | 1.000 | 0 |
| 18 | 328.2 | blue | 1.000 | 1.000 | 0 | 1.000 | 1.000 | 0 |
| 19 | 329.0 | blue | 1.000 | 1.000 | 0 | 1.000 | 1.000 | 0 |
| 20 | 331.6 | blue | 0.898 | 1.074 | 0 | 1.000 | 1.000 | 0 |
| 21 | 341.5 | blue | 0.898 | 1.074 | 0 | 1.000 | 1.000 | -3.8 |
| 22 | 342.0 | blue | 0.898 | 1.074 | 0 | 1.000 | 1.000 | +2.8 |
| 23 | 356.2 | blue | 0.898 | 1.074 | 0 | 1.000 | 1.000 | -8.7 |

The values are verified. That they act as gains is inferred from section 10.3: the firmware uses 5612 with source 4096 and 1403 with
source 1024, both 1.370. Which of the first two arrays is luma and which is chroma, and how the hardware blends between nodes, is inferred. The
colour names follow from the angle.

Raw units in the parameter block: Standard source chroma 4096 (table value 1024, formatter 0x41D3A4 multiplies chroma by 4), Vivid source
chroma **1024 without that factor**.

| array | params, nodes 0-15 | registers | params, nodes 16-23 | registers |
|---|---|---|---|---|
| source L | +0x1C | 0x3011D020 | +0x1B8 | 0x3011D500 |
| source C | +0x5C | 0x3011D060 | +0x1D8 | 0x3011D520 |
| source H | +0x9C | 0x3011D0A0 | +0x1F8 | 0x3011D540 |
| target L | +0xDC | 0x3011D0E0 | +0x218 | 0x3011D560 |
| target C | +0x11C | 0x3011D120 | +0x238 | 0x3011D580 |
| target H | +0x15C | 0x3011D160 | +0x258 | 0x3011D5A0 |
| luma curve | +0x278 (34 words) | 0x3011D600-644 | | |
| overall gain | +0x4A8 | 0x3011D7F8 | | |

### 7.5 CEQ_YGAM curve, same hook

34 words: enable, y0..y15, s0..s16. Input step 256 on a 12-bit scale, slope = 128 * dy/dx, and **y[i+1] - y[i] = s[i] + s[i+1]**. The end
point is y15 + s15 + s16. An edited curve must keep that rule. [E for the values, R for the rule: it holds for every stored curve]

| input | 0 | 256 | 512 | 768 | 1024 | 1280 | 1536 | 1792 | 2048 | 2304 | 2560 | 2816 | 3072 | 3328 | 3584 | 3840 | end |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Portrait | 0 | 335 | 671 | 951 | 1217 | 1474 | 1715 | 1985 | 2257 | 2499 | 2738 | 2976 | 3202 | 3443 | 3683 | 3911 | 4104 |
| Vivid, HContrastBW | 0 | 210 | 425 | 670 | 935 | 1210 | 1488 | 1778 | 2061 | 2331 | 2605 | 2893 | 3166 | 3422 | 3693 | 3936 | 4095 |

Portrait slopes: 153 182 154 126 140 117 124 146 126 116 123 115 111 130 110 118 75.
Vivid slopes: 114 96 119 126 139 136 142 148 135, then 135 139 149 124 132 139 104 55 from code constants.
Standard and NaturalBW: block disabled. Both curves are tone curves on luma. [I: block name, and it also shapes the black-and-white mode]

## 8. Tables and who shares them

All tables are little endian. The four .rodata tables start at addresses that are 2 more than a multiple of 4; the firmware copies them with
memcpy. A tool that writes 32-bit words must not round the address down.

| Table | VA | bytes | offset in rodata.bin | used by | shared? |
|---|---|---|---|---|---|
| source hue, nodes 4-15 | 0x877386 | 0x30 | 0x437B86 | Vivid, HContrastBW | only these two |
| target hue, nodes 0-15 | 0x8773B6 | 0x40 | 0x437BB6 | Vivid, HContrastBW | only these two |
| luma curve | 0x8773F6 | 0x88 | 0x437BF6 | Portrait | **Portrait only** |
| luma curve, first 26 words | 0x87747E | 0x68 | 0x437C7E | Vivid, HContrastBW | only these two |
| mode map | 0x52A59A | 5 | 0xEAD9A | all | one byte per mode |

Neighbours that must stay: the scene gain bytes 0x877380-0x877385 just below, and the Night+Portrait curve 0x8774E6 just above.

"Only" was checked in two ways: reads recorded for all modes and ids 0, 1 and 3 [E], and a search for every 32-bit word of the image, at any
alignment, that points into the tables. Each table has one real pointer, in the literal pool 0x3E6C64-0x3E6C8C. [R]
Two further words have such a value by coincidence: 0x236558 is an instruction and 0x880303 is unaligned data.

Standard's values are the base tables in .data. Every mode reads them; a mode without an override keeps them. The copies are identical:

| profile | used for | M1 (18 bytes) | M2 (18 bytes) | YCMAT (14 bytes) | CEQ nodes (0x120 bytes) |
|---|---|---|---|---|---|
| 1 (and 0) | **still** | 0xC09E52A0 | 0xC09E52B4 | 0xC09E4850 | 0xC09E7BAC |
| 2 | still with mixed flash light | 0xC09E57C8 | 0xC09E57DC | 0xC09E4850 | 0xC09E8F10 |
| 3 | live view | 0xC09E5CFC | 0xC09E5D10 | 0xC09E4D08 | 0xC09EA274 |
| 4 (7, 9) | movie format 3 (7, 5) | 0xC09E6854 | 0xC09E6868 | 0xC09E4FC8 | 0xC09EC80C |
| 5 (8) | movie format 2 (6) | 0xC09E62A8 | 0xC09E62BC | 0xC09E4E68 | 0xC09EB540 |
| 6 | movie, other formats | 0xC09E6E00 | 0xC09E6E14 | 0xC09E5128 | 0xC09EDAD8 |

CEQ nodes: u16[6][24] in the order source L, C, H, target L, C, H.

Edits tried in the emulator [E]: 34 words at 0x8773F6 change 18 registers of Portrait and nothing else; 25 words at 0x877482 change Vivid
and HContrastBW and nothing else; M2 at 0xC09E52B4 changes only id 1, and there Standard and Portrait.

Code constants. The literal words 0x3E61C4, C8, D0, D4, D8 and 0x3E6C64-0x3E6C9C are each loaded by one instruction, the hook. Two exceptions
to keep in mind:
- **0x3E61CC (0x1DA) is also loaded at 0x3E61A0 and 0x3E64C8 by other code. Do not edit it.**
- The CEQ hook calls shared fragments 0x3E6EC8 0x3E6EF8 0x3E6F1C 0x3E6F38 0x3E6F54 0x3E6F60. Other code uses some of them. Do not edit them.

## 9. The two black-and-white modes

- Both are made by the same thing: hook 0x3E5C18 clears M2 (memset at 0x3E5C44, last word at 0x3E5C84). Chroma becomes zero before the colour
  conversion. The YCMAT chroma rows stay at their colour values, and no monochrome switch was found. [E, R]
- NaturalBW is that and nothing else: the picture is Standard's luma. HContrastBW adds Vivid's curve. It also gets Vivid's node table, which has
  nothing to act on. [E for the values]

**What a colour look in these two slots needs**
1. M2 must stop being cleared. Tried in the emulator [E]:

   | word | from | to | result |
   |---|---|---|---|
   | 0x3E5C28 | 0A000003 | 08BD8010 (`popeq {r4,pc}`) | NaturalBW gets exactly the Standard registers; the other modes do not change |
   | 0x3E5C38 | 18BD8010 | E8BD8010 (`pop {r4,pc}`) | HContrastBW keeps the base M2, so it becomes colour with Vivid's nodes and curve; the other modes do not change |

2. Their own values. Slot NaturalBW (0x01) has no curve, node, YCMAT or CUVCONT override, so without new code it can only look like Standard.
   Slot HContrastBW (0x26) shares nodes and curve with Vivid.
3. **A trap in slot 0x26.** With colour management 1 or 2 the hook writes 5612 into the target chroma of nodes 11-13 for every mode except Vivid.
   The source chroma of this slot is 1024, so greens would get a gain of 5.48. It is invisible today because chroma is zero.
4. Things outside the picture that still treat values 3 and 4 as black and white: 0x15C060 and 0x15B788 (white-balance bracketing is switched off),
   the menu texts and thumbnails, the remote names, and the picture information in the file.

## 10. What else acts on the same blocks

### 10.1 User levels

| firmware name | camera byte | shot structure | IN | G | effect on registers |
|---|---|---|---|---|---|
| cam_color_level | 0xC140117F | +0x10 | +4 | +0x90 | none |
| cam_adj_pic | 0xC140111B | +0x14 | +0xC | +0x9C | none |
| cam_edge | 0xC140117E | +0x18 | +0x10 | +0xA0 | none |

Values 0, 1, 3, 4, 8 and 13 were tried with Standard and Vivid: no register changes. [E] No code writes these bytes from a menu (two scans
of the text; only general memset and memcpy reach them). [R] They do end up in the picture information, converted to -5..+5. [E]
So there is **no user contrast, saturation or sharpness on top of the mode**, and nothing to combine.

### 10.2 Scenes: remains of a level system

At its end the CEQ hook has a contrast level (-4..+3, one curve per level) and a gain level (-2..+3, bytes at 0x877380 = 115 122 128 134 141 147,
128 = 1.0, multiplied into params+0x4A8 -> 0x3011D7F8). Only one branch sets them: exposure program 5 together with certain scene codes. The
scene position uses program 5. Mode dial, scene index, converters, shot structure and hook were run in one go [E]:

| Scene | code | luma curve | gain word |
|---|---|---|---|
| Landscape | 0x05 | level +2, 0x877746 | 128 |
| Night+Portrait | 0x08 | level -4, 0x8774E6 | 128 |
| Fireworks | 0x0A | level +3, 0x8777C2 | 128 |
| Beach, Snow | 0x0D | - | 147 |
| Sunset | 0x0F | - | 141 |
| Candle | 0x11 | - | 115 |
| Portrait 0x02, Sport 0x01 | | - | 128 |

- A scene curve **replaces** the curve of the colour mode. The gain is added to whatever the mode does. Both ignore the mode.
- In the camera a scene always runs with Standard (section 3.1), so mode and scene curves never meet today.
- The gain is most likely saturation: sunsets, beaches and snow raise it, candle light lowers it. [I] If so, **params+0x4A8 is a single word for the
  overall saturation of a look.** Only values 115-147 occur in the firmware.
- Level +1 (0x8776E2) is the same curve as Vivid's.
- Program 5 also changes 0x3011D014 from 3 to 1 (params+0x14), for every mode. Program 5 is set for scenes, for video by one converter, and in
  some states for Auto. The meaning of these bits is not established. [U]
- The curves for levels -3, -2, -1 and +1 (**0x877556-0x877745, 496 bytes**) are never read: the level register only ever holds 0, 2, 3 or -4, and all scene codes
  0x00-0x3F and 0x7F were tried. [E, R] The only pointers are the literals 0x3E6CA4-0x3E6CB0 of the branches that are never taken; other words with
  such a value are unaligned data or Thumb code of embedded firmware images. This is spare room next to the mode tables.

### 10.3 Colour management

G+0x32C = 1 or 2 writes the target chroma of CEQ nodes 11-13 (params+0x148..+0x150 -> 0x3011D14C-154): 5612 (literal 0x3E6C98), for Vivid 1403
(literal 0x3E6C9C). [E] It comes from 0x85CD4 and u8 [0xC14C7D74] and is probably sRGB / AdobeRGB. [I] It would also overwrite these three nodes of a new look.

### 10.4 ISO, white balance, flash, HDR

- No table of the colour mode is indexed by ISO, white balance, scene or bank. [E]
- ISO changes 0x30115A24 and the chroma taper C_SAT_C at 0x30117B00. The taper changes between ISO 6400 and 12800 for stills and between 1600 and 3200 for
  live view and movie (tried in steps of one stop), equally for Standard, Vivid and HContrastBW. [E] The block seems to lie after the matrices, so it should
  also reduce the strong colours of a look at those ISO values. [I]
- Mixed flash light selects profile 2, whose tables hold the same values. A change to Standard must be made there as well.
- HDR (scene code 0x31) changes four registers for id 1, the same for every mode: 0x30114804, 808, 80C and 0x30118094. [E]

## 11. Notes for the patch

**Edits of data only**

| Goal | Possible? |
|---|---|
| New tone curve for Portrait | Yes: 0x8773F6, all 34 words, no other user |
| New tone curve for Vivid | Partly: 0x87747E holds y0..y15 and s0..s8. s9..s16 are code constants. HContrastBW changes with it |
| New hues for Vivid | Partly: 0x877386 and 0x8773B6. Nodes 16-23 are code constants |
| New matrix, saturation or node chroma for Vivid | No table: constants in code, some used for several nodes |
| Colour for Portrait, NaturalBW, HContrastBW | No table: Portrait uses the shared base data |
| Another Standard | Yes, but in every profile, and it changes Portrait too |

So data edits alone cannot give each slot its own film look. The clean way is to replace the four hooks by a version that reads one record per mode, inside the room
they already occupy (0x54, 0x74, 0x28 and 0x3D8 bytes) and with the calling rules of section 6. The tables 0x877386-0x8774E5 (352 bytes) become free
when the mode part of the CEQ hook is replaced, and 0x877556-0x877745 (496 bytes) are free already.

**Traps**
1. Keep the scene part (from 0x3E68A4) and its data: 0x877380-385, 0x8774E6, 0x877746 and 0x8777C2.
   Fragment 0x3E6F60 is used only by the Vivid part and by the level +1 branch that is never taken.
2. Source chroma: 4096 in Standard, 1024 in Vivid. A record that starts from the base values must use 4096 units.
3. The colour-management tail (0x3E686C-0x3E68A0) runs after the mode part and overwrites nodes 11-13.
4. Matrix rows must sum to 512, otherwise white is no longer neutral. Coefficients must stay within -1024..1023.
5. The same hooks serve still, HDR, live view and movie. A look added there appears in all of them, except that video needs the two words of section 3.1.
6. .text is read-only for the program at run time according to `notes/isp_bottomup.md`. Everything above is about changing the image before flashing.

A patched build can be checked without a camera:
`python tools/colour_probe.py still --text F --rodata F --data F` runs the same comparison on other segment files. The fixed counts (84, 18, 6, 81) will then
report FAIL for the slots that were changed on purpose; Standard must stay as it is.

## 12. Not established

- Any effect on real pictures.
- The arithmetic of the colour equaliser: blending between nodes, the role of the source chroma, and which array is luma and which is chroma.
- The meaning of CUVCONT, of 0x3011D010 / 0x3011D014, and the true width of Cb_B and Cr_R.
- That 0x3011D7F8 is a saturation gain, and that colour management is AdobeRGB.
- Whether exposure, focus or white-balance control uses the mode through a copy of G. Half of 136 places that copy G were resolved, and none uses the mode;
  68 were not resolved.
- What the menu shows in the video position if that slot holds a mode, and whether a movie can be started with the dial on P, A, S or M.
- The capture state [0xC1401074+0x7C] = 0xB in which 0xD0DA8 forces Standard.

## 13. Files

- `tools/colour_probe.py`: the comparison. `tools/colour_fieldxref.py`: finds code that uses a field of a structure at a fixed address
  (`python tools/colour_fieldxref.py C1469694 94`).
- `notes/colour_tables.json`: 49 entries with address, size, format, values, users and sharing; `effective_values` lists all parameter words per mode.
- `notes/tmp_colour_topdown/`: work scripts, among them `scene_e2e.py`, `videoslot.py`,
  `single_block.py` (HDR sequence) and `gen_tables.py`.

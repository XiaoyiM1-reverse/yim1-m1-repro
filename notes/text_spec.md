<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/text_spec.md -->

# Text specification: colour-mode labels and version text (YI M1, firmware 3.2-cn)

Second, independent check of `nd1_format.md` and `ui_menu.md`.
Everything here comes from offline code reading and from running single firmware functions in the emulator.
Nothing has been tried on a camera.

Marks: **[V]** verified by my own work (how is said in section 9), **[I]** inferred, **[?]** not established.
All numbers are hex when they start with 0x, otherwise decimal. "Block offset" counts from the start of a language block.

## 1. The rules in short

1. Edit only strings 100, 101, 102 and 133, and 87 if "Standard" shall get a new name. **Never edit string 99**: the
   first scene ("Portrait" / 人像) uses the same text.
2. The Portrait button gets its own text by one changed instruction: 0x169290 `E3A03063` -> `E3A03085` (string 133).
3. Edit Simplified Chinese (CHS) **and** Traditional Chinese (CHT). These are the only two languages 3.2-cn offers.
   English can be edited and works technically, but nobody will see it on 3.2-cn.
4. New characters are needed in font style 1 (normal button) and style 3 (disabled button). Style 2 is optional.
5. A label may be at most **180 pixels** wide: 9 Chinese characters, or Latin text by the width table in section 5.
6. Do not let strings, tables or glyphs move into the borrowed memory of section 4. `tools/labels.py` (function `tidy`)
   does this correctly; `tools/nd1res.py` alone does not.
7. Refresh three sums, in this order: language block, record word 0x1FC, container `SUM=`.
8. Version marker: change the text at 0x834674 only. Leave 0x14FE1E, 0x61CE80 and "M1CN" at 0x61CE87 alone.

## 2. Where the labels are

| Button (screen order) | stored value | string id | CHS | CHT | ENG | id is set at |
|---|---|---|---|---|---|---|
| 1 Standard | 0 | 87 (0x57) | 标准 | 標準 | Standard | 0x16922C `mov r4,#0x57` |
| 2 Portrait | 2 | 99 (0x63) | 人像 | 人像 | Portrait | 0x169290 `mov r3,#0x63` |
| 3 Vivid | 1 | 100 (0x64) | 鲜艳 | 鮮艷 | Vivid | 0x169268 `mov r3,#0x64` |
| 4 Natural B&W | 3 | 101 (0x65) | 黑白 | 黑白 | Natural B&W | 0x1692B4 `mov r3,#0x65` |
| 5 H contrast B&W | 4 | 102 (0x66) | 高反差黑白 | 高反差黑白 | H contrast B&W | 0x1692E4 `mov r3,#0x66` |

[V] Both reports agree on every id. Pressing each button object in the emulator hands exactly this stored value of
property 0x69 to the setter 0x15A7E0.

Page 0x1A00: object 0xC09C55E0, constructor 0x169358 -> 0x169218, drawing 0x169374. Buttons are 200 x 133 pixels at
(50,29) (260,29) (470,29) (50,172) (260,172). Text starts 10 pixels right of the button's left edge; the 19-pixel glyphs
start 105 pixels below its top. [V]

**Which other screens use these strings** [V, static data flow over all 1423 matching immediates, all computed ids and all
88 index tables of the GUI code; plus the picture comparison in section 9]

| id | users |
|---|---|
| 87, 100, 101, 102 | only the colour-mode page |
| 99 | colour-mode page **and** scene page 0x1E00 (0x188DE0), first scene |
| 133 (0x85) "Filter" 滤镜 濾鏡 | no user found: free to use |
| 83 (0x53) "Filename Format" | no user found: second spare |

The property 0x69 is read for display on page 0x1A00 only. Live view reads it at 0x12EA0C/0x12EA44 as well, but only to
compare the value before and after a template was applied. [V, read]

**Languages** [V]: the tables 0x833E38, 0x83411C and 0x834E7C (12 rows of {value, string id, enabled}) enable only value 1
(CHS) and value 2 (CHT). The page builder 0x187290 creates only these two buttons, and at start 0x15DB58 resets every other
stored language to 1. Neither report mentions this.

## 3. Exact steps

### 3.1 Resource record ND1

Input: official container, ND1 body at file offset 0x707A00, length 0x400E00,
sha256 `5531485908144b6198a022d6e7733aec2aeeef54219b380839add5dbdc0760e8` (= `img/nd1.bin`).

| | CHS | CHT | ENG |
|---|---|---|---|
| language block in the record | 0x46A00, size 0xAC400 | 0xF2E00, size 0xAC200 | 0x3200, size 0x43800 |
| same place in the container | 0x74E400 | 0x7FA800 | 0x70AC00 |
| string table (entry 71) in the record | 0xF1400 | 0x19D600 | 0x43C00 |
| bytes used / available for the string table | 0x1904 / 0x1A00 | 0x1904 / 0x1A00 | 0x2C2C / 0x2E00 |
| glyph slots | 1670 | 1664 | 707 |

1. For each language: add the missing characters in styles 1 and 3, then replace the strings.
   `labels.apply(record, {"CHS": {...}, "CHT": {...}}, [1, 3])` from `tools/labels.py` does both, keeps the layout rule of
   section 4 and refreshes the block sums and the record sum.
2. Leave the other ten language blocks byte-identical: they cannot be selected. (The present build edits them too. That is
   harmless, but brings nothing.)
3. Length stays 0x400E00; the directory at record offset 0x608 stays as it is.

Label set that was checked (UTF-16 big-endian, each followed by 00 00 and zero-padded to a multiple of 4):

| id | CHS | bytes | CHT | bytes | ENG |
|---|---|---|---|---|---|
| 133 | 经典负片 | 7ECF 5178 8D1F 7247 | 經典負片 | 7D93 5178 8CA0 7247 | Classic Neg |
| 100 | 艳丽正片 | 8273 4E3D 6B63 7247 | 艷麗正片 | 8277 9E97 6B63 7247 | Vivid Slide |
| 101 | 经典正片 | 7ECF 5178 6B63 7247 | 經典正片 | 7D93 5178 6B63 7247 | Classic Slide |
| 102 | 银盐黑白 | 94F6 76D0 9ED1 767D | 銀鹽黑白 | 9280 9E7D 9ED1 767D | Silver B&W |

This is the assignment of the present film build: 101 is the fourth button (stored value 3), 102 the fifth (stored value 4).
The other way round was checked as well; the text side does not care.

New characters in this set: CHS 经典负片丽银盐, CHT 經典負片麗銀鹽. Font `C:/Windows/Fonts/msyhl.ttc` fits the official
stroke weight (bright pixels per character: official 35, new 32; `msyh.ttc` would give 68 and look bold). [V, looked at]

### 3.2 Code (.text) and version text (.rodata)

| VA | official | new | purpose |
|---|---|---|---|
| 0x169290 | `63 30 A0 E3` | `85 30 A0 E3` | Portrait button shows string 133 instead of 99 |
| 0x834678 | `63 6E` "cn" | for example `66 31` "f1" | text on the firmware page: 3.2-f1 |
| 0x6B926C (.rodata) | `5C 00 6C 00 1E 24 00 00` | `F4 92 6B 00 67 6D 00 00` | optional: sample picture of the fourth button, black and white baby -> unused colour landscape (picture 0) |

The picture table 0x6B9264 has 16 pairs (u32 address, u32 size). The colour page uses entries 4, 3, 5, 1, 2 for buttons 1 to 5.
Redirecting an entry serves both copies of that list (0x169374 and 0x15FE78) at once, and the scene page does not use entries
0 to 6. For the fifth button it would be entry 2 at 0x6B9274 (official `7A 24 6C 00 7E 36 00 00`, black and white cat).
Picture 0 (0x6B92F4, 28007 bytes) is a baseline JPEG of 200 x 133 like the others. Its size is no problem: the scene page
sends picture 8 (28088 bytes) through the same function 0x15FDC0. [V]

If .text is not to be touched (text-only test), leave out step 3.2 completely, keep string 99 as it is and rename only
100, 101 and 102.

### 3.3 Sums, in this order

1. Block sum: u32 at block+0x3FC = sum of all **bytes** of the block (0x400 + N x 0x200 bytes, N = u16 at block+6) without
   these four bytes. Wrong: this language shows no text at all.
2. Record sum: u32 at record offset 0x1FC = sum of all u32 **words** of the record without this word. Wrong: the updater
   refuses the file and wipes the start of the installed ND1 (`boot_safety.md`).
3. Container: `SUM=` in the ND1 header = sum of all bytes of the body, decimal. Same for MAIN when .text or .rodata changed.

### 3.4 Checks before a file is given to the camera

`PYTHONUTF8=1`, from the work directory:

    python tools/nd1res.py check                                     tool still rebuilds the official record exactly
    python notes/tmp_textcheck/t_builds.py  FILE                     my own reader: records, sums, strings, glyphs, borrowed memory
                                                                     (expects the labels of tools/build_film.py; other sets: table LABB)
    python notes/tmp_textcheck/t_segdiff.py FILE                     my own unpacker: every changed byte of .text .rodata .data
    python notes/tmp_textcheck/t_final.py   FILE 133 OUT.png         firmware code draws both pages (99 instead of 133 for a text-only file)

## 4. Borrowed memory: the layout rule

The loader puts a language block at RAM 0x5DE4C400. Parts of that buffer are also used by other functions. Report 1 names the
overlap, but not what follows from it for a new layout: [V, code]

| block offset | RAM | writer |
|---|---|---|
| 0x82000 .. 0x86800 | 0x5DECE400 .. 0x5DED2C00 | 0x200 bytes ND1 index sector (0x2DE4C and its callers); 0x1200 bytes cleared by the file-system functions 0xE8690, 0xE86E8, 0xEAE28, 0xEB920; 0x4800 bytes by 0x6CB58/0x6CE74 |
| 0x8A000 .. 0xAA000 | 0x5DED6400 .. 0x5DEF6400 | settings storage 0x2E708: 0x2CC bytes when saving, 0x20000 bytes when loading or initialising |
| 0xAA000 .. 0xAA2CC | 0x5DEF6400 .. 0x5DEF66CC | the same for the second settings bank |

In the official layout only glyph pixels lie in the first two parts (in CHT also entry 66, an empty table), and entries 66..71
(small tables and the strings) are the last ones in the block. So:

- **Entries 66..71 stay at their official start sectors.** The strings stay at record offset 0xF1400 (CHS), 0x19D600 (CHT).
- **No glyph record may lie in block offsets 0x82000..0x867FF or 0x8A000..0xA9FFF**; character tables, offsets and strings
  never.
- From this follows the room: strings may grow by 252 bytes in total (CHS, CHT), 468 in ENG. With the label set above 240
  bytes are left (ENG 452). Glyphs: about 22 KB left in CHS (7912 + 14336 bytes), about 7 KB in CHT. One new character needs
  about 0.3 KB in style 1, 0.3 KB in style 3 and 0.4 KB in style 2.

`tools/nd1res.py` packs everything towards the start when new glyphs do not fit. In an earlier build this put 75 strings
into the first part. Whether the writers ever run while the text is in use is **[?]**; the rule costs nothing and makes the
question irrelevant. The edited layout is even a little safer than the official one, which has glyphs there.

## 5. Limits per label

| limit | value | what happens beyond it |
|---|---|---|
| recommended width | 180 px (same 10 px margin on both sides) | |
| right edge of the button | 190 px | text runs out of the button; there is **no clipping** |
| widest official label | 200 px (Spanish "H contrast B&W") | |
| start of the neighbour's text | 210 px | both texts are drawn over each other |
| right edge of the screen (Vivid button only) | 239 px | the rest is cut off |
| characters in one line | 64 | the rest goes to a second line that starts below the button |
| Chinese characters | 9 (20 px each) | 10 characters = 200 px |
| bytes of one label | no limit of its own: 2 per character + 2, rounded up to a multiple of 4 | 9 Chinese characters = 20 bytes |
| bytes of all strings of a language | 0x1A00 (CHS, CHT), 0x2E00 (ENG) including the offset table | needs a new layout: do not |

Width = sum of (glyph width + 1). Style 1 and style 3 have the same widths. Latin widths, already with the extra pixel:

    space 5   ! 6   " 9   $ 14   % 17   & 16   ' 7   ( 8   ) 8   * 12   + 13   , 6   - 8   . 6   / 10   : 7   < 14   = 13   > 14   ? 11   @ 20
    0 12   1 9   2 13   3 13   4 13   5 12   6 12   7 13   8 13   9 13   _ 12   ` 6   | 5   ~ 15
    A 16  B 13  C 13  D 15  E 11  F 12  G 14  H 14  I 9  J 9  K 13  L 12  M 18  N 15  O 16  P 13  Q 16  R 13  S 12  T 14  U 15  V 16  W 21  X 14  Y 14  Z 13
    a 12  b 13  c 11  d 13  e 12  f 10  g 12  h 12  i 5   j 9   k 12  l 5   m 19  n 12  o 13  p 13  q 13  r 10  s 10  t 10  u 12  v 14  w 18  x 13  y 13  z 11

**Allowed characters**

- Ready in styles 1 and 3 of CHS, CHT and ENG: space, digits, A-Z, a-z and `! " $ % & ' ( ) * + , - . / : < = > ? @ _ `` ` `` | ~`.
  **Missing: `# ; [ \ ] ^ { }`.**
- Ready Chinese characters in CHS styles 1 and 3 (154):
  下中义人件例信值停偿储像光全关再准别制动助包区单卡反同向回围固图圈在地场域基处多夜大天央头始存定对小屏峰差幅平度延开式录彩影快态息感慢成手抖拍按接摄放文方无日时景晴曝机构标格模次止正步比沙沿法测滩火灯点炽烛焦焰理生画白相础移空箭线终缓置脸自色艳范落行衡补视触设识请质距辅运连速部重钮镜门闪间防阴雪音频风高鲜黑
- CHT has its own 154 characters, for example 標準鮮艷人像黑白反差高影風格.
- Any other character of the font file can be added. Not usable: U+0000 (ends the text), U+000D U+000A (line break),
  U+D800..U+DFFF (surrogates), U+FFFF (starts an inline picture).

**Smallest possible change** for a first test: use only ready characters, for example 鲜艳风格 / 黑白影像 / 高反差影像. Then
nothing moves: 3061 bytes differ in the whole record, 3053 of them inside the string table. With new characters the block is
laid out again and about 637000 bytes of the CHS block differ although only a few strings and glyphs are new. Both forms
passed all checks.

## 6. What would display wrongly

- A character without a glyph leaves a 5-pixel gap; no error, no replacement sign. [V]
- A line break or more than 64 characters puts text below the button, over the next row. [V]
- Text wider than 210 px runs into the next label. [V]
- Changing string 99 renames the first scene as well. [V]
- CHT only: the official characters 標準鮮艷 are drawn bolder than 人像黑白 and than all new characters. The official
  menu already mixes both weights. Cosmetic. [V, looked at]
- The sample pictures are fixed official photos. They do not show the new looks. [V]
- The remote-control interface keeps the official names (Standard, Vivid, Portrait, NaturalBW, HContrastBW at 0xC09C2B18), so
  the phone app will go on showing or sending those. Do not rename them: the app's reaction is [?].
- "Ver: 3.2-cn" on the USB page (0x6B7F54) and the Bluetooth answer (0x14FE1E) keep the official version. Only the firmware
  page shows the marker. [V]
- Not a text matter, but visible when a colour look sits on the fourth or fifth button: 0x15B788 and 0x15C060 still treat the
  stored values 3 and 4 as black and white and switch white-balance bracketing (property 0x6B) off while one of them is
  selected. [V, read]
- Untouched and still correct: string 348 进入色彩模式设置, string 119 彩色转黑白 (a playback function).

## 7. Version text

"3.2-cn" exists exactly four times in all segments, in ASCII; not in UTF-16, not in ipl.bin, nd1.bin or ptbl.bin. [V]

| VA | user | compared? | change it? |
|---|---|---|---|
| **0x834674** (.rodata) | firmware page 0x1F00: 0x17904C, 7 bytes copied by 0x179054/0x179058, measured and drawn at y 351, centred on x 540 | no | **yes, this one** |
| 0x6B7F54 (.rodata) | USB page: 0x1509DC, "Ver: 3.2-cn" through a printf function | no | possible, not needed |
| 0x14FE1E (.text) | Bluetooth answers 0x14FBB0 and 0x1506DC, inside "1,3.2-cn,M1CN" | no (camera side) | no, the phone app reads it |
| 0x61CE80 (.rodata) | none | no | no use; the bytes behind it are "M1CN" |

- Up to 7 visible characters: text change only. "3.2-f1" is 62 px wide (official 68). Seven characters without a final zero
  inside the copied 7 bytes were drawn correctly too, even with a dirty stack.
- Longer: also change 0x179054 `E3A02007` to `E3A020nn` (nn = characters + 1, at most 0x14). 19 characters were drawn
  correctly (226 px). Hard end: 0x834688 is in use.
- This text is not drawn from ND1 but from picture font 1 in .rodata. Digits, letters, space and `! " ' % ( ) + - . / : ? _ |`
  look right. ``# $ & * , ; < = > @ [ ] ^ { } ~`` all appear as `?`, `\` as `/`, and `` ` `` as `'`. [V, looked at; the
  widths of my drawing equal those of the firmware's function 0x14D8A8]
- **"M1CN" at 0x61CE87 and `VER=M1CN` in the headers must stay.** 0x14EE30 compares exactly these four bytes with the
  update file before an update (from 0x189ED0 and 0x151764). M1EU, m1cn and an empty field are refused.
- 0x10F84C calls a compare function that always answers 1 (0x55A8), so no version text is refused there.

## 8. What this check adds to or corrects in the two reports

1. The layout rule of section 4. "Entries may move or share sectors inside a block" (nd1_format.md) is true for the loader, but
   not safe without that rule. `nd1res.py` does not know it, `labels.py` does.
2. Only CHS and CHT can be selected on 3.2-cn (section 2). CHT must be edited together with CHS, English need not.
3. Report 1 prefers a new string id 360 for the Portrait button (0xE3A03F5A), which needs two new ids in all 12 languages.
   String 133 exists everywhere, needs no table change, and no user was found in the code or on any page: use 0xE3A03085.
4. Report 1 estimated the label limit at about 185 px. Section 5 has the measured limits; nothing is clipped at the button.
5. No claim of either report that matters for text or version was refuted.

## 9. How it was checked

All scripts are in `notes/tmp_textcheck/`; run them from the work directory with `PYTHONUTF8=1`. They read the images and
change emulator memory only. `nd1own.py` (record reader), `fwh.py` (emulator harness) and the unpacker in `t_segdiff.py` were
written for this check and do not use the tools under test.

| check | script | result |
|---|---|---|
| Rebuild of `img/nd1.bin` | `python tools/nd1res.py check`, `rebuild_own.py` | byte-identical with the tool and with my own encoder, sha256 5531485908144b61... |
| Structure, sums, strings of all 12 languages | `nd1own.py` | record sum 0x89DF8C60 and 12 block sums right, 359 strings each |
| Who uses which string id | `flow_all.py`, `idparams*.py`, `idsrc.py`, `flow_133.py` | table in section 2 |
| The same question, directly | `t_idpages.py` | texts of ids 87, 99, 100, 101, 102, 133 changed in memory, all 54 pages drawn: only 0x1A00 and 0x1E00 change (CHS with all properties at 0, 1, 2 and 5, ENG at 0) |
| Trial with all five labels, CHS and ENG (and CHT) | `trial.py` | size 0x400E00; only the edited blocks and the word at 0x1FC change; only the five strings differ; every old glyph is unchanged; 8 characters added in styles 1 and 3 in CHS and in CHT, none in ENG; five deliberate bit errors were all found |
| Trial drawn by the firmware code | `t_page.py` -> `trial_pages.png`, `labels_zoom.png` | CHS, CHT, ENG, normal and disabled: 0 pixels differ from my own composition; pictures looked at |
| Limits | `t_limits.py` -> `limits.png` | section 5 |
| Every stored value 0..4, redraw | `t_states.py` | always style 1; disabled buttons style 3 |
| Buttons -> stored value | `t_click.py`, `t_map.py` | section 2 |
| Setter, converter, stored values 5..7 | `t_store.py` | setter writes mode slots 0..4 only; converter 00 18 27 01 26, else 0; drawing the page with 5, 6 or 7 writes to address 4 |
| Version texts | `t_ver.py`, `t_verbase.py`, `t_info.py`, `t_dirty.py`, `t_verfont.py` -> `verfont.png` | section 7; no compare function receives any of the four texts |
| Region compare 0x14EE30 | `t_region.py` | M1CN passes; M1EU, m1cn, M1C, 3.2-cn and empty fail |
| Firmware's own record check 0x2E84C | `t_recsum.py` | accepts the official, trial and build records; refuses three records with one flipped bit |
| New id 360 (nd1_format.md) | `t_id360.py` | works, but see section 8 |
| The call of section 3.1, exactly as written | `t_recommended.py` -> `recommended.log` | CHS and CHT only, styles 1 and 3: all checks pass, 14 glyphs added per language, record sha256 c44137885116cd99... (with 101 and 102 the other way round) |
| Sample pictures on every path | `t_pictures.py`, `t_thumbs.py` -> `thumbs.png` | section 3.2 |
| All pages, official against edited | `t_allpages.py` -> `allpages_last.log` | see the file table below |

State of the files in `build/` when this was finished:

| file | sha256 | text check |
|---|---|---|
| `1_text_test/firmware.bin` | 0107d3d6defc4a6ea4f02ecba613452a49c122887e3b10e728a28f7fe4ea7dff | **pass.** Only ND1 differs from the official file, in it only the CHS block and the word at 0x1FC. Strings 100 鲜艳胶片, 101 黑白胶片, 102 高反差胶片. 53 of 54 pages identical, page 0x1A00 as wanted |
| `2_film/firmware.bin` | 22b43c67ba0d1701a49911b402a413d8d29e0328f29562276a18e1e044b8d769 | **pass** for text, menu, sample picture and version. ND1 as in section 3.1 (all 12 languages edited). .text differs at 0x169290 and in the film code (0x3E5B98, 0x3E5C18..0x3E5CAF, 0x3E6664..0x3E686B; not checked here), .rodata at 0x6B926C..0x6B9271 and 0x834678/79 only, .data not at all. |

The film build changed several times during this check. Older files are obsolete; one of them, sha256 14173f62..., had
22 Traditional Chinese glyphs in borrowed memory. After any new build run the four commands of section 3.4 again.

## 10. Not established

- Nothing was seen on a real camera.
- Whether the borrowed memory of section 4 is ever written while menu text is in use. A sign on the official firmware would be
  single missing characters in the Chinese menus after playback or a card change.
- The page comparison covers what the 54 page functions draw at once. Texts that appear later, after a message, are covered by
  the static search only.
- What the phone app does with changed names or versions (nothing it receives is changed by this specification).
- What lies in RAM behind the end of the CHS block (0x5DEF8800). No language block may grow beyond 0xAC400 bytes. No code or
  data constant points into the block except the addresses in section 4, 0x5DEDAD00 and 0x5DEE7600 (0xE0474, asks for a
  bitmap that does not exist, so nothing is written). An address computed at run time cannot be excluded completely.

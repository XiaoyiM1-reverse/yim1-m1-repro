<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/xh/geometry/report.md -->

# Picture geometry: 3:4 photo, mirror, square with bars, two photos in one

Marks: [E] ran in the emulator, [R] read in the disassembly, [I] inferred, [U] unknown. Addresses hexadecimal, 3.2-cn = 3.2-f2.
"+X" = place in the DRAM (CPU 40000000+X not cached, C0000000+X cached, picture hardware X >> 2).
Whole-camera simulator = official kernel, official program with 3.2-f2, card image. JPEG hardware and scaler are stand-ins there: they read and write the simulated memory
with the numbers the official driver computes, but the real chip, its speed and its behaviour are not proven by it.

## 0. Short answer

**Yes.** Nothing has to be flashed and the main picture is never copied.
- **3:4 photo**: the camera stays on the official aspect 4:3. The JPEG hardware can encode a cut-out of a larger picture (line length and start are its own parameters) [R].
  Three patched program words and 2.0 KB of C (`half.c`) give a **2912 x 3888** JPEG with right EXIF size, preview 816 x 1080, thumbnail and review picture. Single, three quick,
  burst, RAW+JPEG, repeated quality, 50 MP, 16 MP and the smallest size, with and without date: all correct in the simulator [E].
- **3:4 live view**: the official display function already makes the bars of 1:1 by cutting the live picture. One patched word and two table bytes make it show 3:4
  (window 360 x 480 at x 180). No drawing by us [E].
- A fifth official aspect "3:4" does not go through: sizes, preview and EXIF follow, but image processor cut-out, review picture and thumbnail do not [E].
- **Scaler 2C9BD4** scales, copies, mirrors and turns by 180 degrees from memory to memory, with gaps left and right; the official program itself calls it in the developer and in the
  encoder task [R]. Mirror (in place), square with border, 2-in-1, contact sheet cells: one pass each [E].

## 1. What to patch

| Address | Old word | New | Task | Does |
|---|---|---|---|---|
| **1209C8** | E31A0001 `tst sl,#1` | `bl half_dev_v` | developer 120D0C | fp = record. Mirror/bars, preview, sizes in the record. Result = flag Z as the `tst` |
| **121AD4** | 1BFFFE2B `blne 121388` | `blne` date, then `half_enc_v`, then 121388 | encoder 121930 | keeps the cut-out, shows the driver the whole line; 2-in-1 |
| **F9C6C** | EB073E17 `bl 2C94D0` | `bl half_main_v` | encoder | r2 = size block Z of the main JPEG: writes the cut-out |
| stamp.c line 302 | `MEM32(rec + 0xBFC)` | `MEM32(rec + 0xC04)` | encoder | the date needs the line length, not the width [E date34] |
| **36E8C** | EBFF9078 `bl 1B074` | `bl lv_ratio` | live view | returns 3 while 3:4 is on, else byte C09B07FF |
| 440878 (data) | 0B050110 | 0B050310 | - | byte 440879: parts of ratio number 3, width 1 -> 3 |
| 44087C (data) | 00010902 | 00040902 | - | byte 44087E: height 1 -> 4 |
| 53CAC, 53CEC, 53CF4 (optional) | E5D10060, E3A00013, E3A000CF | E3A00003, E3A00014, E3A000CE | user interface | focus field stays between x 158 and 548 [E afzone.py] |

The two data bytes are read by 1AD78 and 1ADA8 only [R]. The two data words and the three focus words only while 3:4 is on **and** the photo aspect (byte C14011CC) is 0; put them back otherwise, the official 1:1 uses the same table.
They are read through the data cache: write and drop the line as look.c does (`dcache_drop`, `icache_flush`).

### Vectors (all proven, half.c)
```
half_dev_v:  push {r0-r3,r12,lr}; mov r0,r11; and r1,r10,#1; bl half_dev; cmp r0,#0; bicne r10,r10,#1; tst r10,#1; pop {r0-r3,r12,pc}
half_enc_v:  push {r0-r3,r12,lr}; mov r0,r3; bl half_enc; pop {r0-r3,r12,lr}; b 121388
half_main_v: push {r0-r3,r12,lr}; mov r0,r2; bl half_main; pop {r0-r3,r12,lr}; b 2C94D0
```
In the module simply call `half_enc(rec)` at the end of `stamp_v` (after `stamp_photo`, before `b photo_jpeg`).

### What the code does
1. `half_dev(rec, again)`, after image processor and noise pass, before the official code makes review picture and thumbnail. Does nothing unless: mode on, [rec+4C] (JPEG wanted), [rec+118C]
   (photo from the sensor), [rec+220] = 2, line = width (not done yet), w * 3 = h * 4. cw = (h*3/4) & ~15, x = (w-cw)/2, y 0.
   20 MP: **2912 x 3888 at 1136**; 50 MP: 4576 x 6120 at 1792 of 8160; 16 MP: 2592 x 3456 at 1008 of 4608; VGA: 352 x 480 at 144 of 640 [E].
   - preview: the middle 816 columns (x 312) of the 1440 x 1080 preview are packed **in place** by one scaler pass. If `again` (bit 0 of sl, set for RAW+JPEG and after
     other passes) or if the main picture was changed: made new from the cut-out of the main picture.
   - descriptors: main rec+220 = 2912, 3888, line 5184, lines 3888, x 1136, y 0; preview rec+140 = 816, 1080, 816, 1080, 0, 0; review picture rec+D0 = 360, 480, 720, 480, 180, 0.
   - thumbnail: always 160 x 120; clear the gaps black yourself (the official code clears them only if the record had a gap at the start) and set rec+308 = 88, 120, 160, 120, 36, 0.
   - return 1 and **clear bit 0 of sl**. If it stays set, 1209D0..120A40 makes the preview again from w, h only, without x and line: garbage [E, my first version].
   After that the official code makes review picture and thumbnail from the preview and copies {address, descriptor} to rec+BF0 / +C70 / +CF0.
2. `half_enc(rec)`: line rec+C04 differs from width rec+BFC -> keeps w, h, line, lines, x, y; writes line and lines into rec+BFC / +C00, because the search for the quality
   (2D183C, called through 2C953C) knows no x and has to see the whole picture; sets `hit`. (All real quality work stays official.)
3. `half_main(Z)`: only if `hit` and Z+C = line, Z+10 = lines: Z+14 = w, Z+18 = h, Z+1C = x, Z+20 = y; puts rec+BFC / +C00 back; clears `hit`. F9C6C is also passed by DNG previews and by
   "develop RAW": `hit` keeps them official.

### Live view
```
u32 lv_ratio(void) { return half_on() && MEM8(0xC14011CC) == 0 ? 3 : MEM8(0xC09B07FF); }     /* instead of 1B074 at 36E8C */
```
After switching on or off: write the data words, then call **380EC()** (what the official setter 41F7C does after writing C09B07FF [R]; ran in the emulator, returned 0 [E]).

## 2. Live view: who makes the bars (new)

- Byte **C09B07FF** = ratio number of the displayed picture (setting 1B, setter 40E84; the photo aspect is setting 3, setter 40E54, bytes C14011CC / C14C7D62). The user interface
  sets both together (161760, 15BD1C) [R]. Numbers: 0 = 4:3, 1 = 3:2, 2 = 16:9, 3 = 1:1, 9 = 2:1. Parts: functions 1AD78(number) = width, 1ADA8(number) = height; tables: width of number n
  at 440876+n, height at 44087B+n, n 1..3.
- 3778C(1, w, h, planes) sets the planes of the live view (layout 5; byte C150B2D8 = 5, playback 4) -> 37124 -> 36E24 asks 1B074 -> 36EB0 cuts the source, 36FF0 the window -> 376E4 -> 215EF0
  (registers). Live picture in memory: **720 x 480** (9BB88 [E]). Results [E, lvratio.py]:

| Number | Part of the 720 x 480 live picture | Window on the screen |
|---|---|---|
| 0 (4:3) | 720 x 480 at 0,0 | 640 x 480 at 40,0 |
| 1 (3:2) | 720 x 426 at 0,27 | 720 x 480 |
| 2 (16:9) | 720 x 360 at 0,60 | 720 x 405 at 0,37 |
| 3 (1:1) | 540 x 480 at 90,0 | 480 x 480 at 120,0 |
| **3 with parts 3:4** | **405 x 480 at 157,0** | **360 x 480 at 180,0** (30190084 = 00027600, 301900A0 = 00CE0167, 301900A4 = 000E01E1, 301900A8 = 10000480) |

- Outside the window lies the background, as beside the 4:3 picture today [I: black]. Menus and icons are other planes and stay where they are [E: same packets].
- Scale and centre equal the 4:3 display, so a touch still means the same point of the scene; focus frames sit right [R].
- Focus field: 53BF8 limits it by the photo aspect. Left edge of the 120 x 99 field: 4:3 23..563, 1:1 113..473, with the three words 158..428 [E]. AF and exposure otherwise work as for 4:3; automatic
  AF may choose something outside the 3:4 part [I].
- Histogram (9BED8) and zebra (E42F8) ask 1B074 themselves; unhooked they stay on 4:3, zebra may then appear in the bars [R]. If this disturbs: hook 9BF28 and E4340 as well (they then use 1:1).
- The user interface page 12A3EC draws nothing that depends on the aspect [E bars.py]. The aspect icon in the menu goes on showing 4:3 [R].
- Other way, one hook only: 37788 `b 215EF0` [EA0779D8]: change packet +6C x, +68 width, +7E window x, +7A window width for plane 0 (byte +83) while C150B2D8 = 5 [E lvplane.py].

**Side finding for the Live Photo clip**: officially all 720 columns are the whole 4:3 picture, shown 640 wide. So pixels of the live picture are not square (8:9). The clip needs the pixel ratio 8:9
(`pasp`) or a shown width of 640, else it looks 12.5 % too wide; the sources contain nothing of the kind [display arithmetic E; that the content is squeezed I]. For a clip that fits a 3:4 photo:
`jpeg_part(frame, 720, 160, 0, 400, 480, dst, quality, limit)`, same pixel ratio [I, not run].

## 3. JPEG hardware

- [R] 27F5E8 (DMA set-up): line register = (C[0] + C[2] + C[11]) / 2 words, 15 bits; start = source/4 + C[11]/2 + C[12] * line. C block (13 words): 0 width, 1 height, 2 right gap,
  7 room, 11 x, 12 y. So **no packing**. If ever wanted: 2912 x 3888 packed in place = one scaler pass [E].
- [R] 2BE1C8 = main, 2BD084 = preview (may scale by itself: 2C9BD4 at 2BD4FC), 2BD888 = thumbnail. Z: +C line width, +10 lines, +14/+18 cut-out w/h (0 = whole), +1C/+20 x/y, +3C room. The header
  gets the size of the cut-out. File too long (2C08C0): repetition keeps the cut-out [E run "small": quality 92 -> 87 -> 90, always 2912 x 3888 at 1136,0].
- F9BB8(control, addresses, S, result): search F9C3C, main F9C6C, preview F9C90, thumbnail F9CE8. Callers FA020, 121284 (DNG), 121574 (photo). 121388 fills S from the record (S+8/C from +BFC/+C00, S+10/14
  from +C7C/+C80, S+18/1C thumbnail).
- Sizes: width a multiple of 16, height of 8. Otherwise the header is patched (28339C) and **playback refuses the file** (BDC58..BDC84) [R]. 2916 is therefore not possible, 2912 is.
- Own JPEG with cut-out: `jpeg_part(src, line, x, y, w, h, dst, quality, limit)` in half.c = FABF4 (src, dst, w, h, quality, 0, limit) with C[2], C[11], C[12]. Order: 250288(1,1), 2BE580(A,B,C,D,[sp] = E),
  250288(1,0). E[2] = length. FABF4 leaves the clock on after an error; `jpeg_part` does not.

**What has to agree in the file** [E, header comparison of all runs]:

| | 4:3 | 3:4 | Follows from |
|---|---|---|---|
| EXIF A002 x A003 | 5184 x 3888 | 2912 x 3888 | rec+228 / +22C (120F00) |
| JPEG header main | 5184 x 3888 | 2912 x 3888 | Z+14 / +18 |
| Preview | 1440 x 1080 | 816 x 1080 | rec+148.. |
| Thumbnail | 160 x 120 | 160 x 120 with black sides | rec+308.. |
| Maker note (13,494 bytes) | - | **identical**, also for the official 1:1: no size in it | - |
| DNG (RAW+JPEG) | - | raw data and its thumbnail identical; only EXIF A002 says 2912 (2 bytes) | - |

## 4. Official aspects, and why not a fifth

- [E] Sizes: 192D24(out {w,h}, number); AE46C(size code, aspect) -> number: 20 MP 9C 5184x3888, 10B 5184x3456, 10A 5184x2920, 10C 3888x3888; aspect >= 4 -> 640x480. Preview
  F6EF8(&w, &h, aspect), table 54B4A8: 1440x1080, 1616x1080, 1920x1080, 1080x1080. The photo set-up asks at 9279C and 92850.
- [E rec34.py] 1:1 with the numbers 2912x3888 / 816x1080: main and preview size, rooms, memory plan follow. **Not**: cut-out of the image processor (request 2BE848 words +44..+4C; 1201C4..1202A8
  takes "width = height" for aspect 3: F40 at x 288, the picture would be squeezed; needed: B70 at 470), review picture (+D8, +E8), thumbnail (+310, +320).
- Every aspect except 4:3 also runs a second noise pass 2C1FFC (1202BC..1202DC), about 24 more scaler passes. So staying on 4:3 is simpler and faster.

## 5. Scaler and other picture hardware

### 2C9BD4(request) -> 0 or -1; request 43h words, zero it first
| Word (byte) | Meaning |
|---|---|
| 0, 1 | source >> 2, target >> 2 (offsets without 40000000) |
| 2, 3 | source line (even) and lines |
| 4, 5 / 6, 7 | cut-out w, h (0 = all) / x, y |
| 8, 9 | output w, h |
| 10, 11 (+28, +2C) | right gap, left gap; target line = left + w + right |
| 12 (+30) | error bits; check it as well as the result |
| 13..17 (+34..+44) | 1 = second output in the same pass: address >> 2, w, h, gap |
| 19 (+4C) | mirror: 1 left/right, 2 top/bottom, 3 = turned by 180 |
| +75 = 1 | software version 26EA28 |
| +F0, +F4 | top gap of output 1, 2 |

- Format: 4:2:2 packed, one word = two pixels, Cb<<24 \| Y left<<16 \| Cr<<8 \| Y right; black 80008000, white 80FF80FF.
- Errors [R]: 1/2 address with bit 40000000, 100 odd line, 200 size 0, 400 one line, 800 cut-out outside, 1000 source and target overlap, 2000 enlargement in place.
- Passes [E]: one for cut-outs up to 2912 wide at 1:1, for 5184 -> 2592 or less, for 2912 -> 2592, 1296, 816, 364, 182, 90 wide, 1440 -> 5184; 5184 -> 5184 at 1:1 needs two.
- **In place** allowed: packing (same address or to the left) and mirroring one half onto the other. **DANGER** [E]: mirroring the whole cut-out onto itself is accepted without an error although the columns
  overlap; use a second memory. Gaps even (35 was silently rounded).
- Registers [E] for 2912 x 3888 at 1136 -> 816 x 1080 at +972B000: source start 3026020C = 01C2E838, target start 30250234 = 025CAC00, lines 302501EC = 438, words per line 302501F0 = 198,
  mirror 302501FC = 0 (1 / 10 / 11), then 30200100 bit 0. About 13,000 instructions per call.
- Protection: the function takes and gives its kernel semaphores itself (24E00C, 26D2F4, 2A1EAC, 2AC8FC, 2AD384, 26E870) [E]; which of them is the lock against other tasks is not established [U]. Official
  callers in the developer (194380) and encoder task (2BD4FC) show that both may call it [R].

### Others
| Function | Use |
|---|---|
| 194380(struct, result) | the same with descriptors: +0 outputs, +4 {address, desc} source, +8 target, +C desc, second from +A8. Honours x and line [E] |
| 1164A4 -> 100F0(src, dst, w, h, mode 0..3, output line) -> 2BA7B4 | rotator: block mode 0 copy, 1/2 turn 90/270, 4/7 mirror, 8/B flip, C 180. Direct only for multiples of 16 below 2000h [R] |
| 11646C(address >> 2, words, value) / 218844 | fill [R] |
| 19526C, 19533C | DMA copy {from, to, bytes} [R] |
| 2D170C(src, dst, w, h) | JPEG decoder (playback) [E, earlier notes] |

## 6. How to build the pictures

All proven in the simulator except where marked. `scale(src, line, lines, x, y, cw, ch, dst, dline, left, ow, oh, flip)` in half.c wraps 2C9BD4.
- **3:4**: section 1.
- **Mirror** (left half shown again on the right): in `half_dev`, before the preview: `scale(main, w, h, x, 0, cw/2, h, main, w, x+cw/2, cw/2, h, 1)`; preview then from the main picture.
- **Whole picture mirrored**: `flip = 1` into a second memory, then rec+1150 = new address [scaler E, chain I].
- **Square with bars** (no scaling): columns x-488..x-1 and x+2912..x+3399 white by CPU, main descriptor 3888, 3888, 5184, 3888, x 648; preview 1080x1080, review picture 480 at 120, thumbnail 120 at 20.
  Same size as the official 1:1. The date must use the inner 2912 columns and be written before the bars; with the outer square half of it lies on the white bar (pics/sheet.png).
- **Square with a border all round**: cut-out -> 2592 x 3456 at 648,216 of a white 3888 x 3888 picture in a second memory (30.2 MB) [scaler E, chain I].
- **2-in-1**: photo 1: cut-out -> 2592 x 3456, left 0, line 5184; photo 2: left 2592. Order R-L = swap the two. Line: `bar(canvas, 5184, 3456, 2592-12, 24, white)`. Then `jpeg_part(canvas, 5184, 0, 0, 5184, 3456, ...)`
  in the encoder task: 2,729,912 bytes, picture right [E]. Because `half_enc` reads address, line and x from the record, it works with a cut-out and with a whole 4:3 photo.
  Writing the third file, EXIF and the reserved memory: see notes/xh/files/report.md (its `two.c` must take line rec+C04 and x rec+C0C when 3:4 is on).
- **Contact sheet cells**: 1296x1728, 364x486, 182x243, 90x120: one pass each [E].

## 7. Memory

- 3:4, mirror, bars: **none** (state 88 bytes). Main, preview, thumbnail are used where they lie. Take every address from the record: they change from photo to photo
  (main +70B9800, +774F800, +9A2C000, with RAW also +C73D000) [E places.py].
- 2-in-1: canvas 5184 x 3456 x 2 = 222C000 bytes and up to 8 MB for the JPEG. My runs used +15000000 / +17300000, free in the traced JPEG modes only, **not** with RAW+JPEG, and FHD60 movies use it.
  **Use the plan of notes/xh/files instead** (end of the photo memory lowered to +18E00000, off for 50 MP). A canvas at +9A2C000 overlapped the second photo: the scaler refused [E].
- Never: +1BE3CC00.. and +1CE0EC00.. (sliding pages), +1D203C00.. (our clip).
- Stacks [E]: developer 8320 of 16384 (unchanged), encoder 2344 (3:4), 5732 (2-in-1), 6960 (with date), saver 3820.

## 8. Time per photo (real speeds [U], figures [I])

Assumed scaler 100..200 MP/s, JPEG at least 100 MP/s (from 5 photos of 20 MP per second).
| | Extra | Saved |
|---|---|---|
| 3:4 | 5..15 ms (preview packed), 60..110 ms with RAW+JPEG | main JPEG 44 % fewer pixels, about 85 ms; smaller file |
| Mirror | +30..60 ms, preview 60..110 ms | |
| Square with bars | 50..150 ms CPU (1.9 million words, 51 ms simulated) + preview | |
| 2-in-1 | 60..110 ms per photo, second photo +100..200 ms JPEG, then 3..5 MB to the card | |

A 3:4 photo is thus not slower than a normal one.

## 9. Dangers

1. The official photo path never uses the cut-out fields of the JPEG hardware. Reading and a stand-in agree; the chip has the last word. Test first with one photo.
2. Bit 0 of sl must be cleared (section 1), also with RAW+JPEG.
3. `half_main` must act only once per photo (`hit`), DNG and "develop RAW" pass the same place. The quality search must see the whole picture.
4. Table bytes 440879 / 44087E must go back to 1 / 1 when 3:4 is off or the user takes another aspect, otherwise the official 1:1 shows 3:4.
5. Aspect other than 4:3: `half_dev` does nothing. HDR and other multi-exposure scenes go another way (byte C140112D = 31) [R], not run [U]: switch 3:4 off there. The live view has to follow the same rule,
   else the display promises 3:4 and the file is 4:3.
6. The date needs the changed line in stamp.c, otherwise it is written with a wrong line length across the picture.
7. The scaler accepts an overlapping mirror pass and odd gaps without an error.
8. After an error of the JPEG hardware the clock must be switched off (250288(1,0)).
9. The EXIF orientation follows the tilt sensor as before: held upright, the 3:4 photo is shown lying (4:3).

## 10. Only the real camera can show

- JPEG hardware with gap and start: right picture, no colour shift, sharp edges at column 1136.
- Live view window 360 x 480 at 180, colour of the sides, whether 380EC switches it without a flicker, whether menu, playback and movie come back normally.
- Playback of 2912 x 3888 with preview 816 x 1080 (list, single view, zoom), the review picture after the shot, the thumbnail in the phone app and on the iPhone.
- Speed of the scaler in this use; direction and gaps of the mirror pass.
- Whether the live picture really is squeezed (a circle in the clip shown 720 wide).

## 11. Checks (all in the simulator)

| Run (geo.py) | Result |
|---|---|
| half34: mode 1 | 2912 x 3888, 2,379,866 bytes, against the cut-out of the 4:3 photo 86.4 dB; preview 816 x 1080, 27.2 dB against its own main picture (the packed preview shows 0.9 % more; 44 dB if made from the main picture) |
| small: room 2 MB | quality repeated twice, cut-out kept |
| raw34: RAW+JPEG | JPEG right after correction (preview garbage in the first version); DNG equal to raw43 except 2 bytes |
| burst34: 4 pictures | all right, each with its own memory |
| mirror (3), square (4), two (9) | right; 2-in-1 after moving the canvas |
| size50, size16, sizevga | all right, 1 file each, EXIF and preview fit |
| date34, date34sq: module of 3.2-f2 with date | file exact to the byte, date in the corner of the cut-out |
| lvratio.py, lvplane.py, afzone.py, bars.py | section 2 |

Not run: half.c and the live view hook together in one module; 3:4 with the filters of notes/xh/filters (they must also use line rec+C04, x rec+C0C, y rec+C10); HDR.

## 12. Files (this folder)

`half.c` code to take over. `geo.py` whole-camera test. `lvratio.py`, `lvplane.py`, `afzone.py`, `bars.py` live view. `scal.py`, `scal2.py`, `scal3.py` scaler. `sizenum.py`, `recdump.py`, `rec34.py` aspects.
`places.py`, `compare.py`, `layout.py`. `fw4/` copy of the module with the changed line of stamp.c. `pics/sheet.png` all results, `log/`, `runs/`.
```
export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 PLUS_SRC=fw4/ LOOKS=notes/f4/looks.json      # with the date: PLUS_SRC=notes/xh/geometry/fw4/
python notes/f4/run.py notes/xh/geometry/geo.py NAME mode=1          # 1 = 3:4, 3 = mirror, 4 = square, 9 = two in one (n=2); raw=2, burst=1 hold=1200, small=0x200000, size=0x10 (50 MP) 0xD 1, mod=1 on=1
python notes/xh/geometry/lvratio.py
```

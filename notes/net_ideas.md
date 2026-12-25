<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/net_ideas.md -->

# Other features that modest patches could add (YI M1, C59Y1, firmware 3.2-cn)

Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
Offline work only. Nothing here has run on the camera. All patches are meant for a build that already contains the film patch
(tools/film_code.py). "Look" = colour mode, internal numbers 0x00 Standard, 0x18 Vivid Slide, 0x27 Classic Neg, 0x01 Classic Slide,
0x26 Silver B&W.

## 1. Short answer

Best value for the least work: **looks in video, white balance shift per look, RAW developed in the camera with any look, higher video
bit rate.** Together they are 8 changed words plus 68 bytes in space the film patch left empty. The most interesting find is a
**random-noise adder in the picture hardware**, set up for every picture but switched off: a candidate for real film grain. Whether it
looks like grain can only be seen on the camera.

| # | Feature | What the user notices | Size | Work | Can it freeze the camera? | Evidence |
|---|---|---|---|---|---|---|
| 1 | Looks in video | clips get the look chosen in Auto/P/A/S/M | 2 words | small | no, picture only | E |
| 2 | White balance shift per look | warmer or cooler, greener or pinker looks, as in Fujifilm recipes | 3 words, 13 words of code and table | small | not expected; runs with every live view picture | E |
| 3 | Develop RAW with the look chosen now | shoot RAW, choose a look, playback > RAW to JPEG gives a JPEG with it; repeat with other looks | 1 word, 4 words of code | small | not expected; runs only in that job | E |
| 4 | Higher video bit rate | fewer block artefacts in Full HD, larger files | 2 words | small | recording may stop on a slow card | E, effect U |
| 5 | Film grain from the hardware | fine random texture in chosen looks | 1 word, about 8 words of code | small, plus trial builds | U, so try it in one look only | E registers, U picture |
| 6 | Natural grain: weaker noise reduction | crisper, grainier high-ISO stills in chosen looks | 1 word, 11 words of code | small, needs taste | no, picture only | E registers, I effect |
| 7 | More looks on the scene position | 3 or 4 more looks without new space, 8 in principle | code, records, texts, sample pictures | medium | no, picture only | E prototype |
| 8 | Film recipes on the template position | the 9 built-in templates become recipes: look + Kelvin + exposure + aspect | data only | small to medium | not expected | R |
| 9 | No 30-minute stop | recording goes on after 29:59 | 1 word | small | heat, 4 GB file limit: U | E for the stop |
| 10 | Contrast, highlight, shadow variants | a soft and a hard version of a look | data in the film records | small per look | no, picture only | E (film patch) |
| 11 | Date stamp like an old compact | "26 12 22" instead of "2026/12/22" | 1 word, 4 bytes | small | no | E text |

The column "freeze" is a judgement from the code, not a test [I].

## 2. Exact patch points

All official words below were compared with img/. Items 1, 2, 3, 4, 9 and 11 were put into the emulator **together** on top of the film
patch: no overlap, and no configuration register differs from the film build for still, live view and movie in all five looks
(`combined.py`). [E]

### 1. Looks in video [E]
| address | official | new |
|---|---|---|
| 0x15A818 | C3E010E0 `mvngt r1,#0xE0` | C3E010C0 (setter also writes slot 5, video) |
| 0x15C03C | 8A000000 `bhi 0x15C044` | 1A000000 `bne` (settings check clears only the scene slot) |

- Tried with all five values: slots become v v v v v v 0 0. Live view and movie registers then follow the look.
- **Menu:** the look is chosen in the photo positions and carried over. In the video position the colour page does not open; the gesture
  code 0x1363DC there knows only events 0x400D0 and 0x400D9 [R, ui_menu.md]. For a neutral clip, choose Standard first.
- The value is saved with the other slots and survives power-off [R].

### 2. White balance shift per look [E]
The camera has a complete two-axis shift, used today only by WB bracketing. `0x3CAF68(out, BA, GM)` returns gain factors:

| step | red | blue | effect |
|---|---|---|---|
| BA -1 / -2 / -3 / -7 | 1.055 / 1.110 / 1.165 / 1.385 | 0.959 / 0.918 / 0.877 / 0.713 | warmer |
| BA +1 / +2 / +3 / +7 | 0.966 / 0.932 / 0.897 / 0.760 | 1.054 / 1.107 / 1.161 / 1.376 | cooler |
| GM -1 / -2 / -7 | 0.955 / 0.909 / 0.684 | same as red | greener |
| GM +1 / +2 / +7 | 1.066 / 1.133 / 1.465 | same as red | more magenta |

Every white balance calculation takes BA and GM from G+0x2EC and G+0x2F0 through one place, 0x36EC00. Patch:

| address | official | new |
|---|---|---|
| 0x36EC00 | E59402EC `ldr r0,[r4,#0x2ec]` | EB01DC17 `bl 0x3E5C64` |
| 0x36EC0C | E59402F0 `ldr r0,[r4,#0x2f0]` | E1A00000 (nop) |
| 0x36EC14 | E58B0148 `str r0,[fp,#0x148]` | E58B1148 `str r1,[fp,#0x148]` |
| 0x3E5C64, 10 words | `bx lr` filler of the film patch | E5941094 E28F3020 E201100F E19330D1 E59402EC E59412F0 E0800243 E1A03E03 E0811E43 E12FFF1E |
| 0x3E5C90, 12 bytes | `bx lr` filler | table, index = look & 15: Standard 0, Classic Slide 1, Silver 6, Classic Neg 7, Vivid 8 |

- Table byte = BA in the high four bits, GM in the low four, both signed (-8..7). 0xF0 = BA -1; 0xE1 = BA -2, GM +1; 0x2F = BA +2, GM -1.
- At the site r4 = G, fp = parameter block; r0-r3 and lr are free. The stub uses r0, r1, r3.
- Tested: only block words +0x144 and +0x148 change. The shift reaches live view (0x355708), the gains stored with a still
  (0x35578C, 0x3CE164) and the bracketing path (0x35567C). It is applied once: three live view runs in a row give the same gains.
- Example with a test calibration: 433 / 493 (red / blue) becomes 456 / 472 with BA -1. For movies the path was only read. [R]
- The shift is also in the as-shot white balance of a RAW file. [I]
- Good first values: Classic Neg BA -1 or -2, Classic Slide BA +1, others 0.

### 3. RAW to JPEG with the look chosen now [E]
| address | official | new |
|---|---|---|
| 0x3D905C | E5912028 `ldr r2,[r1,#0x28]` | EA00330E `b 0x3E5C9C` |
| 0x3E5C9C, 4 words | `bx lr` filler | E59F2004 E5922000 EAFFCCED C140108C |

- 0x3D9018 copies the parameters stored in the RAW file into the development context; the look is the only word that changes. It has one
  caller. 0x3D9018 is a leaf without saved lr, so use `b`, not `bl`.
- Path from the menu [R]: playback toolbar item 2 (0x17E410) > 0x15F66C > 0x78968 > job 0x78848 > 0xCF0B8 > 0x965D0 > 0xBD840 >
  0x35640C > 0x3D9018.
- Tested: official develops with the stored look, patched with the one at 0xC140108C, for all 10 pairs tried.
- Limits: with the dial on scene the current look is Standard. With item 2 the old look's shift stays in the stored gains.
- It should also work for RAW files taken before the film firmware, because the record is the same. [I]

### 4. Video bit rate [E]
`0x87AE0(size)` returns the rate. Unit kbit/s by the values [I].

| format | official | patched |
|---|---|---|
| 4K 30p | 76000 | 76000 |
| 2048x1536 30p | 30000 | 30000 |
| Full HD 60p | 28000 | 49152 |
| Full HD 30p, 24p, 720 60p | 15000 | 36064 |
| 720 30p, 24p | 9000 | 9000 |
| 640x480 240p | 24000 | 24000 |

| address | official | new |
|---|---|---|
| 0x879A8 | E59F075C | E3A00C5E `mov r0,#0x5E00` (12000 is added by the next word) |
| 0x87AC4 | E59F064C | E3A00CC0 `mov r0,#0xC000` |

- Both new rates are below the 4K rate that the same encoder and card already handle.
- A 4 GB file is reached after about 16 minutes at 36 Mbit/s and 11 minutes at 49 Mbit/s (38 and 20 officially). What the recorder does at
  4 GB was not established; official 4K gets there after about 7 minutes. [U]

### 5. Film grain: the random-noise adder [E for registers, U for the picture]
- The firmware's register dump calls registers 0x30119100-0x3011913C **"FIR_TOP ADD_RND"** (name 0x26AABC). Driver 0x422C30(block, bank), default
  block 0xC09D31F4 (31 words), used for still, live view and movie, always with control word 0. [R, E]
- **Empty hook 0x3E5F08** (`bx lr`, called at 0x3D7C90): r0 = kind, r1 = block, r2 = context, look at [r2,#0x44]; r0-r3 and ip are free.
- Block words: 0 = control, bit 0 = on (the driver then also sets bit 30 of 0x30110028); 1 = 0x3FFF; 4 and 5 = two 8-bit values, 8 and 0; 6 = 11-bit
  value, 0; 7-18 = twelve 12-bit start numbers; 25-30 = limits 0x3FF / 0 for three channels. Meanings beyond the on bit: [I].
- Test patch: 0x3E5F08 E12FFF1E -> EA124592 `b 0x877558`; at 0x877558: E5920044 E3500001 112FFF1E E3A00001 E5810000 E3A00010 E5810010 E12FFF1E
  (look 0x01 in the second word: on, word 4 = 16, the 10 in E3A00010).
  Result: exactly three registers change for that look (0x30110028 bit 30, 0x30119100 = 1, 0x3011910C 8 -> 16), none for the others.
- Suggested trial: one build, three looks with levels 8, 16 and 32, Standard untouched. The live view shows the result at once.

### 6. Weaker noise reduction per look, stills [E for registers]
- 0x3D7BA4 0BFFFEDD `bleq 0x3D7720` -> 0B127E73 `bleq 0x877578` (keep the condition); at 0x877578, up to 0x8775A3: E5913044 E3530001 1AED8066 E92D4030
  E1A04001 E5945070 E1A03125 E5843070 EBED8060 E5845070 E8BD8030. For look 0x01 the block 0x30117000-0x30117080 (BLT/MLNR/YMED) sees
  ISO / 4 (context +0x70); the shift is the 1 in E1A03125 (lsr #2).
- ISO 1600 then gets the block of ISO 400, ISO 6400 that of ISO 1600. Live view and movie do not change; they take the ISO elsewhere.
- Registers 0x3011D824-844 also change. They belong to a curve block that is off (0x3011D800 bit 0 = 0) and only follow the stack layout.
- Less smoothing as the visible effect is [I]. Other noise filters stay official.
- Items 5 and 6 were also run together with items 1-4, 9 and 11 at these addresses: the changes stay inside look 0x01 (`layout.py`).

### 7. More looks on the scene position [E, prototype]
- The scene code reaches the colour hook in still and live view: context +0x10 = 5, +0x14 = Portrait 02, Landscape 05, Sport 01, Night+Portrait 08,
  Candle 11, Sunset 0F, Fireworks 0A, Beach and Snow both 0D. In Auto and template the program is 5 too, but the code is 7F.
- Prototype: 0x3E665C E5928044 -> `b STUB`, which puts a look into r8 by scene code. Scene Portrait then has exactly the colour table and curve
  of Classic Neg, Sport those of Vivid Slide; other scenes and dial positions do not change.
- For the other scenes the firmware's own scene part (0x3E68A4 to 0x3E6A20) must be skipped, or its curve or gain is laid over the look.
- Space: a look needs 89 bytes, the stub about 80. Four new looks fit into the spare bytes of section 3, or three next to items 5 and 6. Further work: texts and sample pictures 7-15.
- Limits: scenes run with automatic exposure, ISO and white balance; exposure correction is not offered (capability table [E]).
- A sixth button on the colour page is more work (checklist in ui_menu.md section 3).

### 8. Film recipes as templates [R]
- Nine templates, table 0x6E68E4 {pointer, size}. Each ends with a text of its own in a 2 KB field (length word 0x800 in front), only about 290 bytes
  used. Texts at 0x7038DC 0x723084 0x745140 0x770AE8 0x7AC18C 0x7CC9C4 0x7E95A0 0x80E2E8 0x82FE44.
- Useful keys: `"ColorMode"` (Vivid, Portrait, BW, HighContrastBW, Standard; one official template uses it), `"WBModel":"CWB","WB":"5000"` (Kelvin), `"EV"`, `"ISO"`,
  `"FNumber"`, `"ImageAspect"`. With the film patch Portrait = Classic Neg, Vivid = Vivid Slide, BW = Classic Slide, HighContrastBW = Silver.
- New sample pictures would be needed too. The web page work may re-encode these pictures to gain space: agree on it first.
- The import code was not run with changed texts. [U]

### 9. No 30-minute stop [E]
- 0x13E3B0 2BFFFF6E `blhs 0x13E170` -> E1A00000. Official stops at exactly 1800 s, patched goes on at 1800, 1801 and 3600 s.
- Behaviour at 4 GB and sensor heat are [U]. Leave it out of the first build.

### 10. Tone variants
The 17 curve slopes of each film record already set shadows, midtones and highlights (films.py, "curve"). A second set per look costs 17 bytes.
A user setting for highlight and shadow would need a new menu page: large.

### 11. Date stamp [E for the text]
- 0x14EDA0 E28D003C -> E28D003E (skips two digits of the year), 0x14F0B4 and 0x14F0B9 `/` -> space; the same at 0x14F0C4 and 0x14F0C9 for date with time.
- Colour index 2 is already orange (Y 8A, Cr B3, Cb 54; order of the two colour bytes [I]). Set at 0x14EE18 `mov r0,#2` E3A00002; 0 white, 3 yellow, 4 red.

## 3. Space used

| place | bytes | state |
|---|---|---|
| 0x3E5C64-0x3E5C8B | 40 | free after the film patch, item 2 |
| 0x3E5C8C | 4 | **must stay `bx lr`** (entry of a hook) |
| 0x3E5C90-0x3E5CAB | 28 | free after the film patch, items 2 and 3 |
| 0x3E5CAC-0x3E5CB3 | 8 | still free |
| 0x877556-0x877745 (.rodata) | 496 | curves of scene levels that are never selected (colour_topdown.md 10.2) [E, R]; items 5 and 6 use 0x877558-0x8775A3 |

.text and .rodata lie in one executable, read-only region (net_space.md). Anyone else who uses these places should say so here.

## 4. Already in the camera, no patch needed
- Interval shooting up to 23:59:59 and 9999 pictures (0x176E04, 0x14EFE4 limit 0x270F). [R]
- BULB, TIME and 1/8000 s are in the shutter list of S and M. [E, capability table]
- Shutter sound, operation sound, live view histogram, four grids, manual focus with peaking [E, page texts], Kelvin 2000-11500 [R, name table].

## 5. Not feasible, or not modest
| Wish | Reason |
|---|---|
| True AirDrop | Apple's own radio protocol and signed identities; nothing of it is in the firmware or the Wi-Fi chip's program [I] |
| 4K 60p | not among the 13 formats the firmware knows; 4K goes up to 30p [R] |
| 4K 24p | half prepared: name "4K_24" and a size record exist, but the menu masks it out, the bit-rate function returns 0 [E] and the 4K branch at 0x9C6C0 accepts only 30p-type rates [R]. May hang; not for now |
| XPan 65:24 crop | the 16:9 size sits in at least four places that must agree (0xF87A0, 0x1938E8, 0x2BF354, 0x52F62C) [R]. May hang; large |
| Zebra, level gauge | no text, page or code found by name search; new drawing code needed [R, U] |
| Own start-up picture | the resource record holds nine black 640x400 pictures, but the routine that reads one (0xB31F4) has no static caller [R]. Needs own code |
| Hidden pages | 20 of the 54 pages were checked (the ones that are not plain setting lists): all but one are opened by some code, and that one (id 0x0900) has neither constructor nor draw function [R]. Hidden is only the old service menu; it can change calibration data: leave it alone [R, I] |
| Hidden colour, sharpness, noise settings | the bytes exist, but no register follows them (cam_noize_rdct 0-5 tried here) [E] |
| Faster start | start sequence not analysed; the risk is a camera that does not start [U] |

## 6. Suggested order
1. Build with items 1, 2, 3 and 11, item 4 for people who film. Check: live view in all five looks, one still each, one clip per format, RAW to JPEG twice.
2. Trial build for grain (item 5) in up to three looks, Standard untouched. Then decide about item 6.
3. Items 7 and 8 when more looks are wanted.

## 7. Open
- What ADD_RND does to a picture, and what its level word means.
- Behaviour of the recorder at 4 GB; card speed needed for the new rates.
- Whether the camera's white balance shift looks as strong as the numbers suggest.
- Whether the REC button in the photo positions already records with the look (it was not traced).

## 8. Scripts (notes/tmp_net_ideas/, run from the work directory with PYTHONUTF8=1)
`combined.py` items 1-4, 9, 11 together | `wbshift.py`, `wbpatch.py`, `wbstill.py` item 2 | `rawdev.py` 3 | `bitrate.py`, `moviejob.py` 4 | `grain.py`, `rnd2.py`,
`rnd3.py` 5 | `mlnr.py`, `nrlook.py`, `stackart.py`, `nr_sweep.py` 6, `layout.py` 5 and 6 with all others | `scenes.py`, `scenelook.py` 7 | `reclimit.py` 9 | `stamp.py` 11 | `caps_all.py` settings
offered per dial position | `hookmap.py`, `hooks_all.py` all override hooks and the hardware block behind each (many are empty: easy places for per-look changes)

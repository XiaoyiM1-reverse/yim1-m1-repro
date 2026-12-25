<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/ui_menu.md -->

# User interface around the colour mode (firmware 3.2-cn, C59Y1)

Offline work only: listing plus emulation of single functions. No camera was connected, nothing was flashed.

Marks: **[E]** run in the emulator, **[R]** read in the code or data, **[I]** inferred, **[U]** not established.
Instruction words are given where a patch might touch them. `notes/tmp_ui/verify_notes.py` re-checks the main tables and
words against the image. Section 9 lists the scripts.

## 0. Short answers

1. The colour modes are offered by one touch page, id **0x1A00**, opened from live view by a slide (left, [I]). There is no
   entry in MENU SETTING and no live-view indicator was found. The setting is **property 0x69, not 0x0B**.
2. The page is fixed code with five buttons, not an extendable list. Nothing range-checks the stored value; an unknown value
   renders as Standard, but opening the page with a value of 5 or more **writes to address 4** (exception vectors).
3. No hidden colour effect was found. The effect code has only five live values. "Filter" is an unused text. "Color to B&W" is
   a playback edit without parameters. Scenes and templates have no colour rendering of their own.
4. "3.2-cn" exists four times. **0x834674** is the text on the firmware information page: display only, compared by nothing in
   the camera, and the right place for a marker. Leave the other three alone.
5. MENU SETTING > Firmware > hold Q and PLAYBACK > page 0x2800 > Upgrade Camera Firmware > Yes.

## 1. Mapping: screen item -> stored value -> remote name -> imaging effect

| Screen position (x,y) | String id | Text ENG / CHS | Value in property 0x69 | Remote name | Effect code UICTX+0x18 | Thumbnail |
|---|---|---|---|---|---|---|
| 1 (50,29) | 0x57 | Standard / 标准 | 0 | Standard | 0x00 | 4 |
| 2 (260,29) | 0x63 | Portrait / 人像 | **2** | Portrait | 0x27 | 3 |
| 3 (470,29) | 0x64 | Vivid / 鲜艳 | **1** | Vivid | 0x18 | 5 |
| 4 (50,172) | 0x65 | Natural B&W / 黑白 | 3 | NaturalBW | 0x01 | 1 |
| 5 (260,172) | 0x66 | H contrast B&W / 高反差黑白 | 4 | HContrastBW | 0x26 | 2 |
| (470,172) | - | empty cell | - | - | - | - |

- Screen order and value order differ: Portrait and Vivid are swapped. [E] page constructor, click map, converter, name lookup.
- The items carry a text id and a JPEG thumbnail. There is no bitmap icon id. [E]
- String 0x63 "Portrait" is also the first item of the scene page 0x1E00. The other four ids are used by this page only.
  [E for items built by page constructors]; `notes/nd1_format.md` finds the same independently and explains how to rename.

### Path of a selection
```
touch -> page 0x1A00 -> 0x15A7E0(0x69, value)      stores value in settings_copy, mode slots 0-4 (Auto,P,A,S,M)   [E]
      -> 0x134EB4(0x69) -> 0x15CA80 -> 0x15C5BC -> 0x428FC posts worker callback 0x44AA8                          [R]
worker 0x44AA8: settings_copy -> settings_current, then converter 0x41464                                         [R]
converter: effect = table 0x52A59A[value], written to UICTX+0x18 = 0xC140108C                                     [E]
0x81DA4(id, IN): IN+8 = [UICTX+0x18]                                                                              [E]
0x355B38: G+0x94 = IN+8   (G = 0xC1469694; the firmware calls this word "cam_color_mode")                         [E]
0x3D8A08: ctx+0x44 = G+0x94 -> generator 0x3D7FA0                                                                 [R]
```

### Storage
- settings_copy   0xC1414E3C + (0x69*8 + slot)*4 = **0xC1415B5C + 4*slot**
- settings_current 0xC1415EDC + (0x69*8 + slot)*4 = **0xC1416BFC + 4*slot**
- Slots: 0 Auto, 1 P, 2 A, 3 S, 4 M, 5 video, 6 scene, 7 template. GUI mode word 0xC09C3038, getter 0x15A5B8.
- Saved as a 4-bit nibble per slot in the word 0xC14110C0 (shift 28-4*slot, `and #0xf` at 0x40AD0 and 0x419BC).
  Values up to 15 survive a power cycle. [R]
- Default 0 for all slots: record 0x5DE380 = {0x69, 0, 0xFFFFFFFF}. [R]
- Worker descriptor 0x52B214 = {0x69, class 0, converter 0x41464, load 0}. [R]

### Converter 0x41464 (all of it)
```
41464 e0810180 add r0,r1,r0,lsl#3     41478 e3a02000 mov r2,#0
41468 e51f16f4 ldr r1,=0xC1415EDC     4147c 97d12000 ldrbls r2,[r1,r0]
4146c e7910100 ldr r0,[r1,r0,lsl#2]   41480 e51f0720 ldr r0,=0xC1401074
41470 e3500004 cmp r0,#4              41484 e5802018 str r2,[r0,#0x18]
41474 959f1704 ldrls r1,[0x41B80]     41488 e12fff1e bx lr
```
Literal 0x41B80 = 0x0052A59A. Table 0x52A59A = `00 18 27 01 26`. The next table starts right behind it at 0x52A59F, so it cannot
grow in place. Emulated: 5..16 and 0xFFFFFFFF give 0.

## 2. The page 0x1A00

Object 0xC09C55E0 (.data), function pointers at +0x414: message 0x1697FC, constructor 0x169358, draw 0x169374.

| Address | Function |
|---|---|
| 0x169218 | constructor body, builds five buttons with 0x14ABE0 |
| 0x169308 / 0x16930C | `mov r0,#5` (E3A00005), `str r0,[r4,#0x40C]`: item count |
| 0x169310-0x169348 | text alignment loop over the items; its limit is in the **shared** fragment 0x169958 |
| 0x169374 / 0x1693FC / 0x169464 | draw / redraw / select; each reads `items[value]` without a check |
| 0x1694EC | pressed object -> screen index (5 = none), stored in 0xC09C5A30 |
| 0x169544, 0x16959C | index -> value (0,2,1,3,4), store and apply |
| 0x1695E0 | event 0x200C0 (mode dial moved): video -> page 0x2100, scene -> 0x1E00, template -> 0x2300 |

Buttons, 0xAC bytes each, by stored value: 0xC1438F54, 0xC1439000, 0xC14390AC, 0xC1439158, 0xC1439204. The next RAM object starts at
0xC14392B0 and belongs to another page, so there is no room for a sixth button behind them.

**The item pointer array 0xC09C55E8 is all zero in the image.** The constructor fills it at run time, indexed by stored value.
Writing pointers into the data segment is not the way to add an item.

### Thumbnails
- Table 0x6B9264: 16 records {pointer, size}. All are baseline JPEG 200x133, 4:2:2 (sampling 21/11/11). [R]
- 0x15FDC0({index list, count}, 0) lays them out as a 3x3 grid from (50,29), pitch 210 x 143. A sixth entry would land in the empty
  cell by itself. The routine copies exactly 0x80 bytes of the table, so the table must stay at 16 records. [R]
- The list {4,3,5,1,2} exists **twice**: in the draw function 0x169374 and in 0x15FE78 (called from 0x14BB90, probably the picture
  used while a page slides in [I]). Both must be changed together.
- Entries 0 (0x6D67 bytes at 0x6B92F4) and 6 (0x32A bytes at 0x6CC1A9) are used by neither the colour page nor the scene page, and
  no other pointer to them was found. The scene page uses 7-15. [E, R]

### Where it can be opened
| Mode | Colour mode offered? | Evidence |
|---|---|---|
| Auto, P, A, S, M | yes, one common setting for all five | live-view handler 0x132040 opens 0x1A00; setter writes slots 0-4 [R, E] |
| Scene | no, the same gesture opens the scene page 0x1E00 | 0x132048 [R] |
| Template | no, the gesture opens page 0x2300; the template brings its own ColorMode | 0x132054 [R] |
| Video | no, live view is page 0x2100, whose gesture code 0x1363DC only knows events 0x400D0 and 0x400D9 | [R] |

- Capability table (built by 0x15960C): property 0x69 has mask 0x3F for Auto, P, A, S, M and template, 0 for video and every scene. [E]
- Slots 5 (video) and 6 (scene) are written by none of the setters tried (0x15A7E0, 0x15DB34, 0x15DD38 with slot 7), so video and
  scenes run with the default, Standard. [E for the setters, I for the conclusion]
- **The limit to slots 0-4 is one instruction: 0x15A818 `mvngt r1,#0xE0` (C3E010E0).** With C3E010C0 the setter also writes slot 5.
  [E, in emulator memory only] Whether the video picture then shows the look is [U].
- Events: 0x400D9 = slide right -> MENU SETTING (the official upgrade guide says the same), 0x400D8 = the opposite slide. [I]

## 3. What a sixth value would do

| Consumer | Value 5 or more | How known |
|---|---|---|
| Setter 0x15A7E0, validator 0x159950 | accepted; property 0x69 is exempt from the check (0..16 tried) | E |
| Saved settings | kept up to 15 | R |
| Converter 0x41464 | effect 0 = Standard | E |
| Page draw / redraw / select | item pointer is NULL: writes 1 then 0 to **address 4** (0x1693B0, 0x169424, 0x3F5B24), 0 at 0x169480 | E |
| Click map | a sixth object gives index 5 and is ignored | R |
| Status JSON 0x153B8C | name pointer NULL; firmware strlen(0) = 32, so 32 bytes from address 0 go into the text | E |
| Remote set 0x154C54 | unknown name gives 0xFFFFFFFE | E |
| B&W tests 0x15B788, 0x15C060 | only 3 and 4 count as B&W (they switch off property 0x6B, WB bracketing) | R |
| Template import | **value 5 is already in use**: every template that says "Standard" stores 5 | R |

So the status JSON problem already exists today when a "Standard" template is active.

Name tables:
- Remote: 0xC09C2B18 = {id 0x0B, count 6, pointers from 0xC09C2B20}. Entry 5 (0xC09C2B34) is NULL. Room for 80 pointers.
- Template: 0xC09C3374 = Auto 0, Vivid 1, Portrait 2, BW 3, HighContrastBW 4, Standard 5. Other tables follow directly.
  The loop limit 6 is in the shared fragment 0x31246C. Import 0x161848 drops values >= 6 (`cmp r6,#6` at 0x161850).

### Checklist for a real sixth item
1. Converter: `cmp` at 0x41470 and literal 0x41B80 -> new, longer table. Effect code below 0x40 (metadata keeps 6 bits).
2. Use value 6 or higher, or accept that "Standard" templates (5) get the new look.
3. New button object in free RAM, constructor, item count, five separate draw calls in 0x169374 and again in 0x1693FC.
4. Click map 0x1694EC, 0x169464, 0x169544, 0x16959C.
5. Thumbnail lists in 0x169374 **and** 0x15FE78 (both stack frames are exactly full).
6. Name pointer for the remote table, otherwise the status JSON contains garbage.
7. Label: string id **0x85 "Filter / 滤镜"** exists in every language and is unused (section 4).

**Do not patch these in place, other code shares them:** 0x16995C `cmp r5,#5` (also used from 0x1BC58, 0x3A2E70, 0x3A2EAC),
0x31246C, 0x17A73C, 0x11B190, 0x1698CC, 0x1698E0.

Lower-risk alternative: keep the five buttons and change what their effect codes do. That needs no change in this page; only labels
and, if wanted, thumbnails.

## 4. Other picture parameters, hidden effects

### Effect codes
All codes 0x00-0x3F were run through the whole generator 0x3D7FA0 for ids 0, 1 and 3 (about 6000 registers each). Only these differ
from Standard. [E]

| Code | Registers changed | New table reads |
|---|---|---|
| 0x01 Natural B&W | 7 | 0 |
| 0x18 Vivid | 85 | 56 |
| 0x26 High contrast B&W | 82 | 56 |
| 0x27 Portrait | 18 | 35 |

No sepia, vintage or cross-process look is hidden there. Codes of 0x40 and more were not tried. No such words exist in the image.

### Three dormant adjustments
Bytes that reach the imaging side but that no current menu offers. Names are the firmware's own (descriptor table 0xC09E1FA8):

| RAM | IN | G | Firmware name | Meaning [I] |
|---|---|---|---|---|
| 0xC140117F (CAMCTX+0x13) | +4 | +0x90 | cam_color_level | saturation |
| 0xC140111B (UICTX+0xA7) | +0xC | +0x9C | cam_adj_pic | contrast? |
| 0xC140117E (CAMCTX+0x12) | +0x10 | +0xA0 | cam_edge | sharpness |

Old menu records 0xC09B1E88/EB8/EE8 (table 0xC09B1018, 137 records of 0x30 bytes) give each 11 steps in the order 5,4,3,2,1,0,6..10.
Values 0..11 change **no** register in the generator for ids 0, 1 and 3 with Standard, and for id 1 with Vivid; a control run
confirms that the value arrives. [E] They are written into picture metadata (0x3FA760, 0x3FB0A4). They cannot be used to make looks.
Other readers (0x7F2E8) were not followed. [U]

### What the menus offer
MENU SETTING (page 0x0B00), item -> property: ISO 5, white balance 6, metering 0x10, focus 9, touch shooting 0x1A, face 0x19,
HDR 0x65, drive 0x64, time lapse 0x15, video settings 0x66, AE/WB bracketing 0x6B, file format 8, aspect 3, resolution 2, flash 0xE,
AF lamp 0xA, auto playback 0x6E, grid 0x83, stabilisation 7, plus connection, basic setup, card setup, firmware. [E]
There is no contrast, saturation, sharpness, picture noise reduction or colour space item. (Property 0x2C is audio noise reduction.)

### "Filter" and "Color to B&W"
- **Filter / 滤镜**, id 0x85: no user found. Every 0x85 in the GUI code is a coordinate or an offset. [R]
- **Color to B&W / 彩色转黑白**, id 0x77: playback edit. The toolbar 0x17EC04 selects 1 = Color to B&W, 2 = RAW to JPEG, 3 = resize
  (size table 0xC09B2E40), 5 = delete. Chain: 0x183650 -> 0x17E374 -> 0x15F650 -> 0x78630 -> job 0x78558 -> 0x78244(3, 0).
  It takes a file number only. The branch for type 2 in 0x78244 is never reached from this single caller; it calls an image routine
  (0x71E38) that other code uses too. How the job removes the colour was not traced. [R, U]

### Scenes and HDR
- Page 0x1E00, nine fixed items: Portrait, Landscape, Sport, Night+Portrait, Candle, Sunset, Fireworks, Beach, Snow. Property 0x67.
  Table 0x52A52C = `02 05 01 08 11 0F 0A 0D 0D` turns the index into the code at UICTX+0xB9 (0xC140112D).
- That byte is 0x7F without a scene, 0x3A in video, **0x31 when HDR (property 0x65) is 1**. [E]
- It is passed as IN+0x14 -> G+0x50 ("cam_evmode"). All values 0x00-0x7E were tried for id 1: only 0x31 changes the generator output. [E]
- So scenes do not have their own colours in the generator. The byte has many other readers that were not analysed. [U]
- HDR changes four registers, id 1 only, the same for all five colour modes [E]: 0x30114804 0x10001E -> 0x100001, 0x30114808 0 -> 1,
  0x3011480C 0 -> 1 (APKNEE), 0x30118094 0x40400 -> 0 (CONTRAST). A look must therefore be tested with HDR as well.

### Templates ("Template / 模版", mode 7)
JSON with ExposureMode, FNumber, ISO, metering, focus, shutter, EV, WB, aspect, ... and **ColorMode** as the only picture-style field
(example at 0x80E2E8). Reset 0x161C1C puts colour mode 0 back. No LUT or filter field. [R]

### Service screen
Labels SHARPNESS, NOISE, NOISECOLOR (0x531978...) belong to an old service screen; the code read (0xAC8D4-0xAC99C) only prints values.
No colour effect entry. [R]

## 5. Version strings

Exactly four occurrences in all unpacked segments (byte search, ASCII and UTF-16): one in .text, three in .rodata. [R]

| VA | Segment | Used by | Compared? | Advice |
|---|---|---|---|---|
| **0x834674** | .rodata | firmware page 0x1F00, literal 0x179118, `memcpy` of 7 bytes at 0x17904C-0x179058 | no | **change this one** |
| 0x6B7F54 | .rodata | USB page 0x150988, literal 0x150B34, "Ver: 3.2-cn" | no | may be changed, display only |
| 0x14FE1E | .text | inside "1,3.2-cn,M1CN" (0x14FE1C): Bluetooth reply 0x14FBB0 and, with the lens version, 0x1506DC | not in the camera; the phone app receives it | leave |
| 0x61CE80 | .rodata | **nothing** (no literal, no pointer, no base+offset access) | no | dead text |

- **0x61CE87 "M1CN" must stay.** 0x14EE30 compares 4 characters of it with VER= in the header of \FIRMWARE.BIN. Emulated: M1CN, M1CN1,
  M1CNLV pass; M1EU, m1cn and an empty field fail ("firmware not match"). Callers: update page (0x189ED0) and app command (0x151764).
- "3.2-cn" is in none of the container headers. They carry VER=M1CN DVR=Ver1.42.
- No on-camera update check against a version number was found. The text "New body firmware is available" (0x69) has no direct user.
- The Wi-Fi status code does not use any of the four strings.

### How long may the marker be?
| Variant for 0x834674 | Change | Result in the emulator |
|---|---|---|
| 6 characters | text only | "3.2-f1": 62 px |
| 7 characters | text only, overwrites the NUL | "3.2-flm": 79 px; safe because exactly 7 bytes are copied into an initialised buffer (also run with a dirty stack) |
| 15 characters | text + 0x179054 `mov r2,#0x11` (E3A02011, was E3A02007) | "3.2-cn FILM v01": 183 px, fits |

- Hard limit 19 characters + NUL: the next used address is 0x834688. The "000-00000" in between (0x83467B) has no user.
- The text is centred at x=540 on the 720 px wide page, so 360 px are available. "3.2-cn" is 68 px. Font index 1.
- USB string 0x6B7F54: hard limit 19 characters + NUL as well, because 0x6B7F68 is used as an empty string in eight places of the code.
- When this was written, no file with the marker had been tried on a camera.

## 6. Firmware page and update page

1. Live view, slide right -> MENU SETTING -> third screen -> Firmware (item 22, handler 0x1395CC) -> page **0x1F00**.
2. Hold **Q and PLAYBACK** together. Official guide; the handler 0x178D2C agrees: it keeps one flag per key (0xC1449E78/79) and opens
   page **0x2800** when the long-press event of either key arrives while both are held. Key codes 0x10 and 0x11. Which is which, and the
   hold time, are [U] and do not matter.
3. Page 0x2800 (object 0xC09CE740): Upgrade Camera Firmware (0x11B), Upgrade Lens Firmware (0x11C), Factory Reset (0x11D).
4. Yes -> region check 0x14EE30 -> worker 0x43C90 finds and checks \FIRMWARE.BIN -> 0x43E38 -> 0x43E5C -> 0x126880 starts.
   The guide says about 12 s, then the camera restarts by itself.

- Battery: 0x1268CC returns -2 below 50 when the word UICTX+0x54 is 0; 0x18943C turns that into the text "Low battery" (0x68). [R]
- No downgrade or same-version refusal in 0x10F84C: it calls 0x55A8, which is `mov r0,#1; bx lr`. Any VER text passes that step. [E]
- This path, and the app command, run inside the main application. **If a patched application does not reach the menu, this page cannot be
  used to flash back.** Recovery below that level is not part of this note.
- Factory Reset clears settings; it does not touch the firmware text. [I]
- The hidden TEST MENU was not examined. It is not needed for the marker or for flashing.

## 7. Corrections to earlier assumptions

| Was | Is |
|---|---|
| Colour mode is property 0x0B (worker 0x45188) | Property **0x69**, worker 0x44AA8, converter 0x41464. 0x0B is only the id of the name table; property 0x0B is a two-valued focus setting |
| 0x889F8 / 0xC140119D may carry the colour mode (IN+0x60) | Video format code, from properties 0x66 and 0x1C. The colour effect is IN+8 |
| 0x61CE80 is a used version string | Unused |
| A fourth version string is uncertain | It is 0x14FE1E, in .text |

## 8. Not established

- Whether an effect in slot 5 becomes visible in recorded video.
- Whether address 4 is writable on the camera (it is where a stored value of 5 or more would write).
- Effect codes 0x40 and above.
- What the phone app does with a different version text (reason to leave 0x14FE1E alone).
- Meaning and sign of the three dormant adjustments; their readers outside the generator.
- Purpose of 0x15FE78 beyond its thumbnail list (assumed: slide animation).
- The direction of the slide that opens the colour page: taken from the tutorial texts and the guide, not from the touch code.

## 9. Scripts (run from the work directory, PYTHONUTF8=1)

| Script in notes/tmp_ui/ | Shows |
|---|---|
| verify_notes.py | tables and words quoted here against the image (its "item pointers" line reports DIFF on purpose: zero in the image) |
| t_store.py, t_modes.py | converter, validator, slots written |
| t_page5.py | page functions with values 0..7 |
| t_thumb.py, t_thumb2.py | buttons, thumbnail lists, JPEG format |
| t_status5.py | name used in the status JSON per value |
| effsweep.py 1,0,3 | effect codes 0..0x3F |
| adjsweep.py ID EFFECT | dormant adjustments with control |
| t_scene_in.py ID, scenesweep.py 1, scene31.py | scene code to IN, sweep of G+0x50, HDR registers |
| t_version.py, baseoff.py | region check, Bluetooth replies; indirect users of the strings |
| t_info.py, t_info_width.py | text and width on the firmware and USB pages |
| caps.py, menuprops.py, pages.py | capability masks, menu items, all pages |

The generator scripts import the harness in notes/tmp_colour_topdown/.

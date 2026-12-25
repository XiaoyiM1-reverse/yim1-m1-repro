<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/pb_layers.md -->

# Playback: the screen (planes, buffers, sliding, small JPEG into a strip), firmware 3.2-cn, C59Y1

Offline work only: listing and emulator. No camera, no card, nothing flashed.
Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
Hardware (display, scaler, JPEG decoder) is not simulated by the emulator: [E] means "the firmware code computes and writes these values".

Addresses are hexadecimal. `+5545000` is a byte offset in DRAM: CPU 40000000+x (uncached) or C0000000+x (cached). The display, the scaler and
most picture functions want **offset >> 2** ("word address"): 0xD68400 = +35A1000.

## 0. Short answers

1. The picture is **display plane 0**, YUV 4:2:2, 2 bytes per pixel, 720x480 shown 1:1, 60 frames/s ([I], 858x525 clocks). The menus and texts are
   four other planes (1, 2, 4, 5; 8 bit palette) and are not affected by anything below. [E]
2. Plane 0 has a **line length** register (30190080) and an **x offset** register (30190084 = pixels << 10). The line may be longer than the screen, up
   to 8190 pixels. A strip "previous | current | next" can stay in RAM and **one register per frame moves it**. [E for the values, panel [I]]
3. Dragging a zoomed picture is not such a shift. Job 7B6A4 waits for a vertical blank, lets the scaler draw a part of the full 5184x3888 picture into the
   back buffer and changes the address. Every second touch message is thrown away there. [E, R]
4. Page slides and the slide after a swipe are one routine: 4 steps of 180 pixels, 16 ms waiting per step, plus a CPU copy of 691,200 bytes per step. A
   second variant (used towards live view) does it with hardware: plane 3 with changing x offset and width. [E, R]
5. JPEG from RAM: `2D170C(src, dst, w, h)`. 1440x1080 is 13 times less than the full picture (1.56 instead of 20.2 million pixels). [E]
6. A complete prototype (1448 bytes of C, `tmp_pb_layers/strip.c`) follows the finger, snaps, can be caught in mid-movement and puts everything back into
   the official state. It runs in the emulator with the firmware's own plane and buffer code. Pictures: `tmp_pb_layers/out/*.png`. [E]

## 1. Display hardware

### Planes (packet number = plane number)
| Plane | Mask bit | Content in playback | Word address | Format, line |
|---|---|---|---|---|
| **0** | 01 | **the picture** | buffer 1 D68400 or buffer 2 115CC00 | code 0: YUV 4:2:2, 360 words per 720 pixels |
| 3 | 08 | off; second picture during slides to live view | 7383B00 | as plane 0 |
| 1, 2, 4, 5 | 02 04 10 20 | menus, texts, icons | C21800, C53C00, BEF400, BBD000 | code 2: 8 bit palette, 180 words |

Black is the word 80008000 (bytes Y Cb Y Cr). [R: fill value in 649D4] All at 720x480, no scaling, LCD start position x 26, y 14. [E]

### Registers of plane 0 (plane 3: + 120; same code path) [E]
| Register | Meaning | Normal value |
|---|---|---|
| 30190070, 74, 78, 7C | start address >> 2; the firmware writes the same value into all four | D68400 or 115CC00 |
| **30190080** | line length in 32-bit words (pixels / 2) | 168 (720 pixels) |
| **30190084** | **x offset in the source, pixels << 10** | 0 |
| 30190088, 8C | y offset, lines << 10 | 0 |
| 301900A0 / A4 | position and size on the screen: x << 16 \| w-1 / y << 16 \| h+1 | 1A02CF / E01E1 |
| 301900A8 / AC | scale, 10000400 = 1:1 | 10000400 |
| 30100500 | total lines-1 << 16 \| total clocks-1 | 20C0359 = 525 x 858 |

Limits, all checked in 215EF0 (returns -83 and writes nothing): line length even and below 8192 pixels; source height + y offset < 4096; source width <= 4 x
screen width. x offset is not checked. [R, E]

### Functions
| Address | What | Arguments |
|---|---|---|
| **38050** | **flip**: programs all planes for playback (layout 4); 187 register writes, 21,600 instructions | none |
| 37950 | the same with layout and plane mask | r0 = layout (4 = playback, 5 = live view), r1 = mask (37) |
| 38014 | fill a plane packet (A0 bytes) | r0 = packet, r1 = layout, r2 = 360A8() (1 = LCD), r3 = plane mask |
| **215EF0** | packet -> registers of one plane; 5,800 instructions, 75 writes | r0 = packet |
| 376E4 | same, but also stores the packet at C150B39C | r0 = packet |
| **5C8A4** | **address-only flip** (zoom, drag): writes only 30190070 and 74 | r0 = 0 |
| 5D3B8 | word address of buffer 1, 2, 3 | r0 = number. Buffer 3 = 1551400 = +5545000 |
| 11645C / 116460 | shown buffer (C15716A0) / next buffer (C15716A3); 0 = buffer 1, 1 = buffer 2 | |
| 5B36C / 5B354 | set shown / next | r0 = 0 or 1 |
| **11650C** | **wait for the next vertical blank**, by interrupt (17), at most 1000 ms | none |
| 39284 | the same by polling every 1 ms | none |
| 21CED0(0, p) | current scan line -> p[0] | |

Packet: words 0-3 address, 58 mask (3FFFFF), halfwords **64 line length**, 66 buffer height, 68/6A source w/h, **6C/6E source x/y**, 7A/7C size and 7E/80 position on
the screen, bytes 83 plane, 84 format.

Order of an official picture change (78BA4): next = other buffer (5B354) -> scaler into it -> 5B36C(116460()) -> 38050. No wait for the blank. [R]
Two places check the scan line and wait only when the frame is nearly over (2165C4..21662C for interlaced output, 2E04E4 for live view). So the plane registers are
taken over at the vertical blank. **[I], strong**. The design below writes right after 11650C and is safe either way.

## 2. Zoomed picture [E: `../tmp_pb_show/zoomjob.py`, R]
- Touch message 400D3 -> 184F58 -> 180A70 (uses every second message, toggle byte C15579C6) -> 15FCCC -> job **7B6A4** {callback 1850B8, s16 dx, s16 dy}.
- 7B6A4 -> 7AB44: 11650C at 7ABA4, scaler 2C9BD4 from the decoded full picture (word address 1D3A400 = +74E9000), e.g. part 2900x1934 -> 720x480, into the back
  buffer, then 5C8A4. Cost per step: up to one frame of waiting + a scaler run over 5.6 million pixels at 200 % (2.5 million at 300 %).
- It works only for the picture that was decoded in full (zoom start 7B2DC reads and decodes the whole file). No use for the neighbour.

## 3. How pages slide [E: `t11_official_slide.py`, `../tmp_pb_wait/t4_slide.py`; R]
| Step | Address | |
|---|---|---|
| prepare | job 575D8 {callback, direction, kind} | kind 0: copies the shown buffer to "old" (7383B00 = +1CE0EC00); "new" is 6F8F300 = +1BE3CC00. kind 1/2: to / from live view |
| slide | job 58048 {callback, distance, x, y, direction, steps} | distance 720 with 4 steps (14BAA0, 183008), vertical 480 with 3 steps (165BA4) |
| loop | 57C30, runs in the **animation task** (1E6F0) | 16 ms per step (18D24 `mov r0,#0x10`, 52F50) |
| draw, variant A | **5782C**({x, y}, 0) | builds the frame in the back buffer from old and new and flips. 960 line copies by the CPU (191EE0), uncached |
| draw, variant B | 57A20({x, y}) | plane 3: x offset, width, position. Only kind 1. **Line longer than the visible part and x offsets of 180, 360, 540 are thus in daily use** |

Direction byte C09B2C46: 2 = new one comes from the right, x runs 0 -> 720; 3 = from the left, x runs 720 -> 0. 0/1 vertical.

## 4. The strip

- Slot = 768 pixels (picture 720 + 48 black, so that pictures do not touch), line = 3 slots = 2304 pixels = 1152 words.
- Smallest step: the register takes 1/1024 pixel; use steps of **2 pixels**, because two pixels share their colour values. Odd values are accepted by the code [E],
  their look is [U].
- **No copying when the picture changes:** position v starts at STRIP + v * 1536 (bytes). v-1, v, v+1 always lie side by side, v+3 uses the columns of v one line
  lower. Going on by one picture = v+1, only the new far slot is drawn.
- Shown: address = slot v-1, x offset = 768 - shift. Shift < 0 moves to the left (next comes in).

### Memory: official buffer 3, +5545000..+6517000 (FD2000 bytes)
Playback on the LCD touches only its first A8C00 bytes, as scratch for turned pictures (649D4). Show, next, zoom start, drag and zoom step do not touch the rest
[E: `t12_writes.py`; literal search `t7_ram.py`, R]. Other users: 4K output over HDMI, firmware update (10FE64). It also lies inside the still picture work area, so
**its content is lost when a photo is taken**: clear the state words at every entry into
playback (1845A0) and start again. Before that they are random.

| Offset | Size | Use in the prototype |
|---|---|---|
| +5545000 | A8C00 | official scratch, leave alone |
| +55F0000 | A8C00 | one finished 720x480 screen |
| +56A0000 | 80000 | file bytes of the small JPEG |
| +5720000 | 2F7600 | decoded 1440x1080, so the full decode for zoom at +74E9000 stays intact |
| +5A20000 | 1000 | state (better in a small RAM gap elsewhere) |
| +5A21000 | AF6000 | strip, 6042 positions, start in the middle |

Not usable: tails of buffers 1/2 and of "new" (6F8F300): 14D81C -> 4AF2C fills all FD2000 bytes of them with one colour when pages change. [R]

## 5. Small JPEG into the strip

| Step | Call | Pixels |
|---|---|---|
| decode | `2D170C(src, dst, 1440, 1080)`: byte offsets, result 0 = ok. File bytes must be at 40000000+src. Uses the codec service 2D08AC; sampling is read from the file, output is always 4:2:2, line = width | 1,555,200 |
| fit, black border, turn | `649D4(block)` -> 720x480 screen; M1 pictures become 640x480 with 40 black pixels left and right | 1,555,200 in |
| into the slot | `2C9BD4(block)` 1:1 | 345,600 |

- 649D4 block: words src, dst, scratch (1551400), w, h, 720, 480, turn (value of 30AB0); bytes +20 = 1 (LCD), +21 = 1 (fill black), +22 = 3 (centre); word +24 = 1. [E]
- 2C9BD4 block (43h = 67 words, zeroed): src, dst, source line, source height, part w, h, x, y, output w, h, **[A] = right gap, [B] = left gap**, [C] = error bits. Output line = w + both
  gaps. 2304 and 3600 pixels per line are accepted. [E: `t9_scaler_strip.py`]
- Black slot: 2D fill 211D94, block words 3 = address, 5 = words per line, 6 = lines, 7 = line length in words, 8 = 9 = value. [R, E]
- Faster, not recommended for the first version: 2D08AC with parameters +10 line, +18/+1C output size decodes and scales in one go straight into the slot (path 281B7C). The
  registers look right [E], but playback never uses this path [R].
- Real times are [U]. Counting: one neighbour = 208 KB from the card, 1.56 M decoded, 1.9 M scaled pixels, about a tenth of an official picture change.

## 6. Recommended design

Three places, so that nothing heavy ever runs while the finger moves:

| Where | Does |
|---|---|
| GUI task (touch messages) | only stores numbers: finger shift, finger down, target |
| animation task (1E6F0) | `strip_follow`: waits for the blank, writes one register. 9,600 instructions for a whole gesture |
| worker task | everything with scaler, decoder, card: `strip_start`, `strip_load`, `strip_leave`, `strip_blank` |

**A. After every official "picture shown"** (hook at 7989C, RAW 7B8FC; not for flag 2): `strip_start` copies the shown buffer into slot v (black neighbours), then post the loading of v+1 and v-1 as separate
worker jobs (26C8C(function, data, length)), so that the answer to the GUI is not held up.
**B. First movement** (more than about 10 pixels sideways, single picture view, not zoomed, 34048() = 0, UICTX+97 = 0): finger = dx, down = 1, start the animation task:
`1E7C8(1, packet, 1)`, packet of 90h bytes, zeroed: word 1 = function, word 2 = 57E24, words 4.. = parameters (r0 of the function points to them). 0 = started, B = still running. [E: `t13_task.py`]
**C. Task, once:** 11650C, `38014(pk, 4, 360A8(), 1)`, address = slot v-1, line 900h, x 768, `215EF0(pk)`.
**D. Every movement (400D3):** finger = x - x0. **Every blank:** 30190084 = (768 - shift) << 10. If the neighbour is not loaded, a quarter of the shift ("heavy").
**E. Release (400D1):** target = +1 / 0 / -1 from distance or speed, then down = 0. The task goes one third of the rest per frame, at least 12 pixels: 9 to 13 frames, about
0.2 s. If the finger comes back during that time it takes the picture up where it is.
**F. Standing still:** task writes slot v (new v) + x 768 in the same blank (same pixels) and tells the GUI how many pictures it moved (254E8 callback). GUI: index C144B784+1B4, picture kind
+1BC, info text (182EC4).
**G. Worker:** `strip_leave`: next = other buffer (5B354), copy slot v into it (2C9BD4), 11650C, 5B36C, 38050. Then black far slot, load the new neighbour.

### What must be right again afterwards
| For | Needed | Done by |
|---|---|---|
| **zoom, drag** | line length 168 and x offset 0. **Zoom changes only the address (5C8A4)**; on the strip, line 480h and x 768 would stay and show garbage [E] | G; safety belt: hook 7ABA4 |
| page slides, delete, info view | the shown buffer 1/2 holds the current picture (575D8 copies it, dialogs leave it on the screen) | G |
| zoom, delete, info text | the current picture is the selected file: index C14093C4, C14093E8, header data C1403E38. Loading a neighbour changes them | after loading: select again as 79788..797C4 does (7CED8, F6D2C, F6DF0, 75F78) |
| leaving playback, half-press | task must stop at once: quit = 1 before the page is left. Live view programs plane 0 completely itself (layout 5) [R] | page leave code |
| delete, thumbnails, zoom end | neighbours are wrong | hook A runs again |

[E] After G all display registers equal the official ones (only the buffer address alternates, as after every official flip) and the shown buffer equals the last strip frame.

### Plan B, without any new display setting
Per movement: direction byte C09B2C46 = 2 or 3, call `5782C({x, 0}, 0)`; "old" = current picture (7383B00), "new" = neighbour (6F8F300; two neighbours need the getter 53298 patched).
Every frame is built and flipped exactly as the official slide does it, no step G needed. Price: 691,200 bytes per frame copied by the CPU from uncached RAM, about 10 ms [I], and it
must not run in the GUI task. Take it if the strip shows a surprise on the real panel.

## 7. Patch points (screen part)
| Address | Official | Change | Purpose |
|---|---|---|---|
| 7989C | EB02B619 `bl 127108` | bl to own code: call 127108 (r0, r1 as they are), then, if word [r4+C] (flag) is 0: strip_start, post loading. r4 must survive | step A, JPEG |
| 7B8FC | EB02AE01 `bl 127108` | same for RAW (r5 = job parameters; r7 = 0 means called without a job) | step A, RAW |
| 7ABA4 | EB026E58 `bl 11650C` | bl to own code: if the strip is shown, strip_leave; then 11650C | zoom, drag always start from official registers |
| 180038, 17FEF8 | EBFFF778, EBFFF7C8 `bl 17DE20` | not reached any more on the LCD when the touch part handles the swipe | replaced by F/G |
| 183008 | E3A00004 | leave | official slide stays for other cases |
Touch side (400D0/400D3/400D1, branch 184F58 = EB00022A): see pb_touch.md.

## 8. Not established
- Picture on the real panel: takeover at the blank, behaviour of odd x offsets, whether 60 Hz is exact.
- Real milliseconds for decoder, scaler and card.
- Whether the scaler may be called from two tasks at once. The design avoids it: only the worker uses it.
- Which turn value M1 files give (30AB0). Turned pictures work through 649D4 [E, turner modelled].

## 9. Scripts (notes/tmp_pb_layers/, run from the work directory, PYTHONUTF8=1)
| Script | Shows |
|---|---|
| disp.py | emulator with register RAM; `boot()` runs the display start code F920 with the LCD driver |
| t1_planes.py 4 | packets and registers of the playback layout |
| t6_shift.py | long line and x offset: which registers change, limits |
| t2_panel.py, t3_boot.py | LCD data, display start |
| t4_scaler.py, t9_scaler_strip.py | scaler registers, output into long lines |
| t5_jpeg.py | decoder registers, decode with scaling |
| t8_draw.py | 649D4: borders and turning for several shapes |
| t11_official_slide.py | what 5782C copies |
| t12_writes.py, t7_ram.py | who touches buffer 3; memory constants |
| t13_task.py | start of an own function in the animation task |
| **strip.c, t10_strip.py** | the prototype and its test; sheets in out/ |
| fn.py, l.py | listing helpers (copies) |

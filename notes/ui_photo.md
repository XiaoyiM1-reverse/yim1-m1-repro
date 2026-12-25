<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/ui/photo/report.md -->

# photo: the official photo screen in normal shooting (page object C09B8088) - what a new look needs to know

Marks: [E] executed in the emulator, [R] read in the disassembly, [I] concluded, [U] unknown. Program 3.2-f2 (= 3.2-cn plus our words). All addresses hexadecimal. No camera was touched.

## 0. Short answer
**Complete own drawing. The official draw functions still run in front of it, but "muted". A prototype does this in the emulator: `proto/photo.c`, 5.3 KB, pictures `proto/sheet.png`.** [E]
- The word **C1417DC8** holds the planes of the running drawing request. Every official primitive asks it (56660) before it paints. If our hook writes 0 there and then calls the official function, it does everything
  except painting: it watches the card, makes the texts of F, S and EV, keeps the dial positions, the focus frame and all flags. Then we write our own mask and paint our own look. [E e13.txt: 21 functions, same events, calls and state words; e13c.txt]
- So **no official function has to be copied or replaced**. The two hooks 5A4B8 / 5A530 that the module already has change from "drop it" to "run it muted"; new are one word at 1285D4 (start of blinking) and,
  if the live picture is moved, one at 5AA6C (focus frames).
- "Official drawing with changed parts" works too (one word removes one element, table 2), but it is only the way out if memory runs short: places, letters and the two bars are constants in many functions.
- Not in the planes, therefore still visible and treated on their own: the focus frames (display hardware) and the live picture (packet hook 37788).
- The own look is cheaper than the official one: nothing new = 16,300 instructions and **no** plane copy (official 79,000 to 128,000 and 12 copies = 4.9 MB, six times a second); a new shutter time = 87,000 and 3 copies (official 526,000 and 20). [E proto/pic.txt]

## 1. How the screen is redrawn, and what passes the hooks
| Route | Passes 5A4B8 / 5A530 | Mark |
|---|---|---|
| osd_request 56984({function, planes, flag}) -> screen task 288BC -> 5A484 -> `blx r4` at 5A4B8. All of: full 12A3EC (= fn1), second full 12CB4C (+420), refresh 12AAB8 (+424), mode dial 12C8D8, battery 12BC28, Wi-Fi 12919C, drive 128B00, raster 12B500 / 12B364, countdown 12D834 / 12D890, messages 12B884, 12DA7C, 12EA9C, no card 12CA74, lens dialogs 1315B8 / 13167C, leaving 131868 | yes | [E] |
| 14B4C0({fn1, fn2, mask1, mask2, flag}): fn1 now, fn2 when fn1 is done (job 14B480) | yes, both | [R, E] |
| Repeat: a request with flag 1 stays (copy at C1417DD8); the screen task runs it again every 165 ms until another request comes. The refresh 12AAB8 is always sent this way: **this is how F, S, EV, ISO, pictures left and histogram follow the scene. There is no message "exposure has changed".** | yes | [R, E] |
| Blinking (battery empty, no card): 1285D4(k) -> 14DD5C -> 58600, drawn at 5A530 | yes, but 58600 writes 0F into C1417DC8: it ends the muting. Switch 1285D4 off (`E92D4070` -> `E12FFF1E` or a branch to our test) and blink ourselves | [E e13c] |
| Opening / closing the quick panel 12C694 / 12C83C, clearing the histogram 12C544, 130684, clearing one area 12E070: painted at once in the UI task, no request | **no**. Touches (320,200,80,80) and the metering circle on plane 1, the histogram box. Cured by an own quick page (do not let the official panel open) | [E e4] |
| Focus frame and camera frames: 128D6C / 59EE0 -> own task 28C64 -> 5A8A4 -> display registers | **no**, no plane, no palette. Hooks 5AA6C (place, size) and 5AA84 (on), colours 52C0C8 | [E e7] |
| Live picture | no, packet hook 37788 | [E] |
| Pages 1D02 / 1D03 (card), 2100 (panorama), 2000 (movie), A00 (playback), B00, 1A00.. (menus) | other page objects; their functions pass the hooks too, but are outside this part. 136A28 (panorama) lies outside the range 127000..135FFF of may_draw | [R] |

If the official drawing is only dropped (as the film roll does), no official pixel is left after any of these actions except the quick panel (6,400 pixels on plane 1) [E e4]. But then also the card watch (128E5C, 128DE0) and
the dial positions stop. The muted call keeps them; **the film roll screen should use it too** [I].

Plane fills (14D730) do not ask the mask: a muted full redraw makes the four planes transparent (F9; locked lens F8 on plane 1, no card F5 on plane 4). That is wanted: we paint on empty planes. [E e13c]

## 2. Elements: where drawn, where the value lies, how to remove one
Places x,y,w,h. Signs lie on plane 3, bars on plane 4, grid, circle and texts of warnings on plane 1. gp(p) = get_prop 15728C(p). "Remove" = first word of the function -> E12FFF1E (each tested, e5.txt).
Pictures: a1.png (normal), e2.png (9 states), e12.png (20 special states), e11_signs.png (all bitmaps with their names).

| Element | Function, old first word | Place | Value and encoding | Changes when | Mark |
|---|---|---|---|---|---|
| battery | 128714 E92D4070 | 650,442,56,38 | step s16 from 28FA8(&p): 0 full .. 4 red, 5 blinks (0631 0634 0633 0632 0630); percent word C14010C4 = 100 80 65 50 25 0; USB power 1A218() == 1 -> 0635 | event 10080 | [E] |
| pictures left | 128E5C E92D4DF0 | 536,441 | word C1424AFC, "%.4d", at most 9999; valid if s8[C09B7EEA] != 0 and s8[C1424B00] == 1 and s8[C1424B03] == 1 | refresh | [E] |
| writing sign | same | 536,441,48,38 | s8[C09B7EEA] == 0 (green 0676) | refresh | [E] |
| no card, card full | same + 128DE0 | - | card_state 14E780(): 0 none, 1 good, 2/5/6 -> page 1D02, 3/4 -> 1D03; full -> 1D02 with [C09BB248] = 2 | refresh | [R, E] |
| mode letter | 129268 E92D4030 | 662,0,44,38 | dial_mode 15A5B8() = [C09C3038]: 0 Auto 1 P 2 A 3 S 4 M 5 panorama (own page 2100) 6 scene 7 C (template) | 200C0 | [E] |
| aperture | 129B54 E92D40F3 -> 129580 | circle 20,76,72,72; text 110,99 | string C1424A2C, made by calling 129580(). f x 10: automatic word C1406894, set gp(14); 28 -> "2.8", 110 -> "11", < 12 or no lens "-.-" | refresh | [E] |
| shutter time | -> 129700 | 20,205; 110,228 | string C142496C by 129700(). Automatic word C1406890: bit 31 set = seconds x 10, clear = 1/v with v x 10 (1250 -> "125"); set: gp(13) = index into 57 codes 61A374, 48 = BULB, 4D = TIME | refresh | [E] |
| exposure compensation | -> 129880 | 20,334; 110,357 | string C14248AC by 129880(). gp(12) = index 0..1E, 0F = 0.0, one step 1/3; in M the light meter 7D36C(&v), v x 10, shown -5.0..+5.0, blinks beyond | refresh | [E] |
| which of the three is automatic | 1294F0(k) | - | k 0 F, 1 S, 2 EV: != 0 = the camera chooses; items C14249A0 F, C14248E0 S, C1424820 EV; the one on the command dial: word C09B8520 = 0 F, 1 S, 2 EV, 3 panel | - | [E] |
| ISO | 128C44 E92D4030 | 60,0,134,38 | gp(5): 0 automatic -> 7D2DC(&v) (v = 100..25600, word C150F9F0), 1..9 = 100 << (n - 1) | refresh | [E e14] |
| white balance | 128384 E92D4030 | 0,442,70,38 | gp(6): 0 automatic (0670), 1 sun (0675), 2 shade (0674), 3 cloud (0671), 4 lamp (0673), 5 Kelvin (0672) | 3A | [E] |
| metering | 129310 | 3,0,52,38 | gp(10): 0 dot 0708, 1 "( )" 0707, 2 "(o)" 0706 | 3A | [E] |
| metering circle | 12842C E92D4010 | 0: 339,219,42,42; 2: 320,200,80,80, plane 1 | same; not in Auto and scene | full | [E] |
| focus mode | 1282A0 E92D40F0 | 575,0,57,38 | gp(0B) == 1 MF; else gp(9): 0 S-AF, 1 C-AF, > 1 AF; shown only if [C15147B0] != 0 (lens can focus) | 3A, lens | [E] |
| drive, self timer | 128B00 E92D40F0 | 533,0,32,38 | gp(27): 1 = 2 s, 2 = 10 s; else gp(64): 1 burst, 0/2 single | 3A | [E] |
| countdown | 12D890 / 12D834 | 651,36,64,38 | word C1514838 = seconds left + 1, "%ds" | own timer, 1 s | [E] |
| flash | 128D24 E92D4030 | 187,0 | gp(0E): 0 automatic, 1 on, 2 nothing shown | 3A | [E] |
| format and size | 1284B4 E92D4030 | 72,442,149 or 70,38 | gp(8): 1 RAW, 2 RAW+JPG with gp(1) = 0 S 1 M 2 L, 0 JPG with gp(2) = 0 50M 2 20M 3 16M 5 8M 6 3M 7 VGA | 3A | [E] |
| bracketing, HDR, time lapse | 128884 E92D4BF0 | 431..468,0 | gp(6A) AE, gp(6B) WB, gp(65) HDR, gp(15) time lapse + count [C1514848] | 3A | [E] |
| Wi-Fi / Bluetooth | 12919C E92D4070 | 613,442,30,38 | word C14345B8: 1 -> sign 0640, 2 -> sign 0638, else nothing | event 56 | [E e14] |
| page dots | 149CF0 E92D4073 | 333/351/369,442 | constant | full | [E] |
| half transparent bars | 14B790 E92D4070 | 0,0,720,38 and 0,442,720,38, plane 4 | - | full | [E] |
| grid | 127DE0 E92D44F3 | plane 1 | word C151493C: 0 none 1 thirds 2 cross 3 diagonals 4 two lines (13CF40 reads, 13CF48 writes) | full | [E] |
| histogram | 12A024 E92D4033 -> 15E8A0 -> 5A000 | 240,354,241,51 | gp(26) == 1; data 9BED8(buffer) 188 half words; own place possible: 5A000 takes a record with place, size and colours | refresh | [E, scale U] |
| focus frame | 129EE8 -> 128D6C(kind, rec, clear) | hardware | see section 5 | events | [E] |
| quick panel button / panel | 1293A4 E92D40FF | 630,205,72,72 / 148,109,420,260 | [C1424B10] 1 = open, [C1424B14] chosen 0..5; dial 1..4 only | full, touch | [E] |
| MF buttons | 129C68 E92D4077 | 630,76 and 630,334, 72 x 72 | gp(0B) == 1 and the lens motor can move; items C1425438, C14254F8 | refresh | [E] |
| MF magnifier | 12A998 E92D44F3 | 651,36 + arrows + small map | [C1514764] 0 off, 1..5 = 2 4 6 8 10 times; map C09B8544/48/4C/50; arrows s8 C14255C8..CB | refresh | [E] |
| template guide | 1277A4 E92D4070 | plane 1/2 | dial 7 | full | [E] |
| lens locked | 12A168 | whole screen, plane 1 | [C15147B4] != 0; sign 0769, texts 120, 121 | full | [E] |
| messages | 12B884, 12DA7C, 1315B8, 13167C, 12CA74 | see e12.png | texts 218, clock [C15147EC] s, 317, 319, 278 | own requests | [E] |
| **not on this page at all** | - | - | aspect gp(3) (only as the picture rectangle [C15147D0] / [C15147D4]), film look gp(69), touch shutter gp(1A), review time, video settings, level, video hints (they are on page 2000) | - | [E e10] |

**For our own drawing call the three text functions 129580, 129700, 129880 (924, 663, 349 instructions) or, simpler, take the strings: the muted refresh has just made them.** They return 1 when the text has changed. [E e9]

## 3. Touch, keys, dial: events and official functions
The page's message function 132D9C gets every event (event number at msg+8). Our photo_msg() already stands in front of it. If [C15147B8] != 0 (time lapse runs) everything goes to 13234C, if [C15147B4] != 0 (lens locked) to 132AA8.

| Event | Official function | Does | Mark |
|---|---|---|---|
| 400D0 down | 131CD8 -> 130950 | marks item F / S / EV (12CC94(item): command dial changes it, highlight 1 s), MF buttons run the motor, frame hidden | [E] |
| 400D1 up | 131CD8 -> 130684 | button 630,205 -> 12C694 opens the panel; else inside **x 90..630, y 60..420** (test 129DD0, the same for all four aspects, e16.txt; everything outside does nothing): 1300A0(x \| y << 16) = focus point: 15DB34(19,1), 1300A0(xy) -> 15E91C(1,x,y), frame, raster 12B500, focus start 15EAB8(2,x,y); with touch shutter gp(1A) = 1 then the photo | [E] |
| 400D3 / D5 | 130BE0 | moves the magnifier window | [R] |
| swipe right (> 40 px) | 131CD8 | [C151475C] = B00, request 131868, open_page(CTX, B00) = main menu | [E] |
| swipe left | 131CD8 | 15EDE8 stops the live view, [C151475C] = 1A00 (scene 1E00, C 2300), 14DEF0(0) = menus | [E] |
| swipe up / down, double tap | 130684 | like a tap: focus at the last point (free for us) | [E] |
| y < 60, y > 420, x < 90 and x > 630 outside the items | - | dead, free for us | [E e16] |
| 10030 / 31 half press | 12F728 | 15EAB8(0,0,0) focus start / 15EB0C(0) stop; answer event 3 -> 12ED04: frame green or failed | [E] |
| 10032 full press | 12F728 | camera frames off, 15EC04(2) photo, frame off; self timer: request 12D834 + 1 s timer | [E] |
| 200C1 command dial | 131CD8 -> 12F9FC / 12FB30 | +1 = one index down (EV +0.3, longer time, larger f), set_prop + job, text changes with answer 39 | [E] |
| 200C0 mode dial | - | request 12C8D8, job 7D860 | [E] |
| 10040 REC | 12FCFC / 12FD40 | movie page 2000 | [R] |
| 10050 playback, 10054 Q | - | B00 / focus point back to the centre + raster, with MF: magnifier step | [E] |
| 62 own timer | 132478 | code at *(msg+0C)+4: end of the 1 s highlight, 5 s panel, raster off, clock | [E] |
| 39 / 3A answers of apply | 131CD8 | request refresh 12AAB8 | [E] |
| 56, 10080 | 132D9C | requests Wi-Fi 12919C, battery 12BC28 | [E] |
| 10070 / 10071, 10090, 100A0 / A1, 10021 | 132D9C | card, USB and power events [I]; must always reach 132D9C | [R] |

**Own touch zones** (all in photo_msg / own_msg at 132D9C, before the official function) [E proto/events.txt, proto/boxes.txt]:
1. Official items off: word C09B8088+40C (number of touch items) = 0 while our look is on, 6 otherwise. The unseen button of the quick panel (official 630..701 x 205..276) is asked separately: do not let a release (400D1) there through.
2. Value box F / S / EV: `12CC94(C14249A0 / C14248E0 / C1424820)`: the command dial changes it from then on. Allowed: F in A, M; S in S, M; EV in P, A, S; all in C (dial 7) as its base mode says. In P, A, S the official 1 s timer gives EV back to the normal value by itself.
   One step without the dial: hand 132D9C an event 200C1 with *(*(msg+0C)+4) = 1 or -1.
3. ISO, white balance, focus, drive, flash, metering, format: `15DB34(prop, value, x)` = store and apply; answer 3A -> refresh. One call at a time: wait for 3A (or 39). What the mode allows: 1597EC(prop, value).
4. Focus point: let the event go on to 132D9C, or call 1300A0(xy) at the release (then also `if (s8[C1424AF8] == 1) { 130220(); s8[C1424AF8] = 0; }`, as 130814 does).
   If the live picture has been moved by 40, take 40 off x in **the newest entry of the touch history (C1424624 + 16 * (number - 1), number = C142459C) and in the event itself** (*(msg+0C)+4 -> {1, x, y}). Older entries have been changed already.
   Then taps give exactly the official calls, same focus point. [E: centre, two other points]
5. Swipes right (playback) and left (menus), half press, full press, keys, dial: let them through unchanged; same requests, same pages as without our look [E]. Up and down are free.
6. Manual focus: with the official items off the two buttons are gone too. Own buttons: at the press 15E9BC(2) (upper) or 15E9BC(0) (lower) = one step of the motor; while the finger stays, 15E9BC(3) or (1) every 50 ms, as the own timer does (132688, 1326A8) [R, not tested].
Events the page need not see: return after touch_forget (14B544), as the module does already for LIVE and DATE.

## 4. The hook (replaces filter_v / may_draw for this page) [E proto/photo.c]
```c
/* 5A4B8 and 5A530 (E12FFF34 blx r4): bl paint_v;   paint_v: mov r1, r0; mov r0, r4; b photo_paint */
void photo_paint(void (*f)(u32), u32 arg)
{
    if (f outside 127000..135FFF || !look_on()) { f(arg); last = nothing; return; }
    keep = the 3 bytes at C150C9EC;  byte C150C9EC += 1;  byte C150C9EE = 0F;     /* osd_begin / osd_end inside copy nothing */
    MEM32(0xC1417DC8) = 0;  f(arg);                                               /* everything except painting */
    put the 3 bytes back;
    todo = groups whose key (texts, words, settings) has changed;  all of them if f is 12A3EC, 12CB4C or 12C8D8
    MEM32(0xC1417DC8) = 0;  if (!todo) return;                                    /* no plane is copied; the repeat request stays */
    MEM32(0xC1417DC8) = all ? 0xF : 1;
    4B5B8(1, planes);  if (all) plane_fill(1..4, transparent);  paint(todo);  4B5B8(0, planes);     /* osd_begin / osd_end for chosen planes only */
}
look_on(): our look is chosen, page object = C09B8088, and the "plain" test of pages.c ([C15147B4] == 0, byte C1514787 == 0, [C15147C0] != 2, card word C14010D0 == 1).
           If not: official warning screens (locked lens, no card) come as they are and our look starts anew afterwards.
```
- 1285D4 (`E92D4070`) -> `b blink_v`: returns at once while our look is on, else runs the push and goes on at 1285D8. Without it an empty battery or a missing card paints an official sign and writes 0F into the mask [E].
  When the look is switched off: clear bits 0, 1, 2 of C1514768 (card, number, battery "blinks already") and ask for 12A3EC, otherwise the official signs do not blink again [R 128794, 1290B4].
- osd_begin / osd_end (= 4B5B8(1 or 0, 0F)) do **not** ask the mask: without the byte trick 8 copies (3.3 MB) remain in every muted refresh [E]. C150C9EC = depth, +1 = planes to copy at the end, +2 = planes copied at the begin.
- The code runs in the screen task: no waiting, no page change, no long work there. r4 to r6 must stay (C does that).
- Exchanging only the pointers in the page object (+41C, +420, +424) is not enough: 12AEC4, 12DFD4 and other places give 12A3EC and 12AAB8 as constants to 14B4C0 [R].

### 4.1 The prototype
`proto/photo.c` (hook, change detection, value boxes, top line, film column, touch zones, frame hook) + `proto/lib.h` (helpers taken from pages.c) = **5,292 bytes** with their tables, 48 bytes of variables; built and run by `proto/proto.py`, `proto/test.py pic | events | boxes`, `proto/frames.py`.
The helpers and tables (about 2 KB [I]) are in the module already. It uses the places of notes/ui/xhalf/design.py (picture at x 80..719, boxes at 88 + 158 n, y 388). It is a proof of the method, not the final look:
the official number font (14D90C, font 7) has only digits and few letters ("F" and "EV" become dots), so the labels need our own letters (notes/ui/xhalf, set E, 1 KB). Own code for the whole photo screen with quick page: 8 to 10 KB plus letters [I].

## 5. Live picture and frames
- Hook 37788, packet C150B39C, finder() in pages.c. Every place is accepted, also odd and x < 0 (cut off). Shown size at least a quarter of the source (180 x 120 good; 178 x 134 refused with -83, then nothing is written).
  A small part can be enlarged, down to 24 x 16 source pixels. Back to normal = hand over the untouched packet. [E e6.txt; layers and bars: notes/xh/geometry]
- The official frames are measured in a 640 x 480 field and shown over the official rectangle. If the picture is moved or scaled, 5AA6C (`EB071239` bl 21F358; r0 -> +8 screen w, h; +0C x0 y0 x1 y1, s16) must move them the same way [E e7],
  for a picture moved by 40: + 36 on x0 and x1 (frame_v in photo.c; the record is fresh at every call, so nothing adds up [E proto/frames.txt]), and touch coordinates must be changed back before 132D9C sees them (section 3) [E].
- Frame kinds of 128D6C(kind, rec, clear): 0 half black corners (waiting), 1 green, 2 blue = no focus. Colours in table 52C0C8 (.rodata, stays until the battery is taken out): 0 white 1 black 2 red 3 green 4 blue 5 magenta 6 yellow 7 cyan 8 orange;
  a white frame like the X half: colour 0 in the kind table [I]. 5AA84 (`EB07128C`, bl 21F4BC) r2 = 0 hides it.

## 6. Cost and rate
| What | Instructions | Plane copies | Mark |
|---|---|---|---|
| official full redraw | 1,151,555 | 12 (4.9 MB) | [E] |
| the same muted, blinking off | 60,300 | 8 by begin / end, 0 with the byte trick | [E e13c, proto] |
| **own look, full redraw** | **545,000** | 12 | [E proto] |
| **own look, nothing new** | **16,300** | **0** | [E proto] |
| **own look, new shutter time** | **87,500** | 3 (1.2 MB) | [E proto] |
| own look, S + ISO + pictures left new | 335,000 | 3 | [E proto] |
| official refresh, nothing new | 79,000 (5,900 with fixed ISO) | 12 | [E] |
| official refresh, new shutter time | 526,000 | 20 (8.2 MB) | [E] |
| the same muted | 18,300 / 29,800 | 8 or 0 | [E e13] |
| muted battery, drive, countdown, raster | 2,800 / 2,300 / 5,200 / 6,000 | - | [E e13] |
| empty function, mask F / 1 / 0 | 328 / 187 / 140 | 4 / 1 / 0 | [E e8] |
The refresh comes every 165 ms, about 6 times a second; S and ISO can be new in every one of them while the light changes, F seldom, EV and the rest only after a touch or the dial. The own look keeps this up easily: one box = 70,000 instructions on one plane. The clock of the processor is not known [U] (200 to 400 MHz assumed in notes/xh/filters).

## 7. Which pages belong to this part
| Page | How |
|---|---|
| 0000 photo screen P A S M Auto scene C | **own page look**: own drawing over the muted official functions (proven) |
| quick panel of 0000 | own quick page (X half: swipe up); do not let 12C694 run; settings by 15DB34 |
| 2100 panorama | same method (134C5C, 136A28: widen the range to 137FFF); arrow and text own or official |
| 2000 movie | not examined here [U]; its functions 1436F0 / 13F438 use the same primitives, so muting works there too [I] |
| warnings inside 0000 (locked lens, no card, lens dialogs, time lapse clock, countdown) | conditions are in table 2; first step: leave them official (do not mute 12CA74, 1315B8, 13167C and the case [C15147B4] != 0), later own |

## 8. Dangers and what is not known
- After a battery change the official look is there until the module has loaded; then switch by a full redraw (request 12A3EC) [I]. The own palette numbers must be set again whenever the palette was loaded (colours(), proven in the module).
- C1514768 bits, see section 4. The word C09B8088+40C must be 6 again when the look is off.
- The byte trick at C150C9EC is a read-change-write without lock, as in the official code. Only the quick panel paints from the other task, and it stays closed in our look [I].
- Not known [U]: real time per redraw (clock of the processor); scale of the histogram data (9BED8, 188 half words); whether 5A000 can draw it at our place without other effects; movie page 2000; events 10021, 10090, 100A0, 100A1.
- Not tested: C dial (template guide 1277A4) and panorama 2100 with our look; touch shutter; time lapse clock 12DA7C over our look (it would be muted: include 12B884, 12DA7C, 12EA9C, 12D890 as own elements or let them paint on plane 2..4);
  the hook in the real module together with roll mode.

## Files (all in notes/ui/photo)
report.md; proto/ (photo.c, lib.h, proto.py, test.py, sheet.png, one.png, pic.txt, events.txt, boxes.txt, frames.txt); e1.txt values, e2.png states, e3_*.txt touch / keys / panel, e4_hooks.txt, e5.txt one word per element, e6.txt live picture, e7*.txt frames,
e8.txt cost, e9.txt state, e10_*.txt settings, e11_signs.png all signs, e12.png / e12.txt special states, e13.txt / e13c.txt muting, e14.txt checks, e16.txt focus field; pt.py, q.py, fix.py, fnx.py helpers; fn/ readable functions.

## 9. Working notes (kept for the details; where they differ from sections 0 to 8, those are right)

### W1 route of the full redraw 12A3EC (fn1 of the page) [R unless marked]
- 12A3EC exits if s8[C1514787] != 0. Body 12A168 needs 15EB2C() == 1 and [C15147C0] != 2.
- [C15147B4] != 0 -> "special screen": icon 0769 at (300,125) + texts 120, 121, no icons at all.
- else: bars/lines, grid 127DE0, 129310 icons of the two bars, 1293A4 quick panel button (or panel), 129B54 left column F/S/EV (only if 12A3BC, [C1424B10]), 129C68 right column (MF only), 129EE8 focus frame, 1277A4 template guide, 12A024 aid sign, osd_end, 12A0B8 (posts event 62h after 200 ms: tutorial page [I]).
- 129310: 1281E4 (moves icon records 44 45 46 49 4A 4B 4C 50 by +-22 px when MF changes), 1282A0 focus mode, 128384 WB, metering, 12842C metering circle, 1335B8: 1284B4 size/format, 128714 battery, 128884 bracketing/HDR/time lapse, 128B00 drive, 128C44 ISO, 128D24 flash, 128E5C pictures left, 12919C Wi-Fi/BT sign, 129268 mode letter, 149CF0 page dots.
### W2 encodings [R]
- prop 8 format 1 = RAW (icon 28), 2 = RAW+JPG (icon 29/2A/2B by prop 1 = 0/1/2), JPG by prop 2: 0->2C 2->2D 3->2E 5->2F 6->30 7->31.
- focus icon gate [C15147B0] != 0; prop 0B = 1 (MF) -> 35; prop 9: 0->33 1->34 >1->32.
- dial_mode 15A5B8 ([C09C3038]) 0->37 Auto 1->3A P 2->36 A 3->3C S 4->38 M 5->3B PANORAMA (not video, corrected in W11) 6->3D scene 7->39 template.
- battery 28FA8(p): s16 step 28F18() 0..5 -> 43 42 41 40 3F, 5 blinks "0630"; u8 = 1A218() != 1, 0 -> icon 3E.
- 44 = prop 6A, 45 = prop 6B bracketing, 46 = prop 65 HDR, 50 = prop 15 time lapse + remaining text.
- drive gate [C15147B0]; prop 27 self timer 1->4B 2->4C; else prop 64 0,2->49 1->4A.
- ISO prop 5: 0 = auto -> 7D2DC(&v) (word C150F9F0); 1..9 -> 100..25600.
- pictures left [C1424AFC] max 9999; card_state 0 blinks "0652"; "0676" instead of the number when s8[C09B7EEA]==0 and 15EB2C()==1.
- metering prop 10: 0->51 1->53 2->52; circle 0->55 2->54. WB prop 6: 0->56 1->57 2->5A 3->59 4->58 5->5B. Flash prop 0E: 0->5C 1->5D 2 none.
- grid 13CF40() = word C151493C (saved as prop 83): 1 thirds, 2 cross, 3 diagonals, 4 two lines; colour E2 on plane 1.
### W3 focus frames do not use planes at all: display hardware frames
- 129EE8/129EB4 -> 128D6C(1,rec,0) -> 59BA4 -> list at C14182B8 -> 28B80 -> task 28C64 -> 5A8A4 -> driver 21F2C8/21F404 (line lengths) 21F358 (colour index, position) 21F4BC (on/off) -> display registers. Colours from table 52C0C8: 0 white 1 black 2 red 3 green 4 blue 5 magenta 6 yellow 7 cyan 8 orange (255,127,0) 9 black half 10 cyan half 11 dark green.
  So the frames are neither in the plane memory nor in the palette, they do not pass 56984 and not the hooks 5A4B8/5A530.
### W4 values [R] (functions read completely)
- F: 129580 makes the string. is_auto 1294F0(0) -> measured value 7D2C8(&v) (word C1406894), else prop 14h. Unit f x 10 (35 = f/3.5). >= 100 "%d" (v/10), else "%d.%d". No lens / v < 12 or no allowed value: "-.-". Allowed values u16[] at C14253B8, index range s16 C1514780 .. C1514782.
- S: 129700. is_auto(1) -> 7D274(&kind,&v) (word C1406890: bit 31 set = whole seconds x 10 -> kind 1; bit 31 clear = 1/v, v x 10 -> kind 2; bulb -> kind 3); else prop 13h = code, table of the 57 codes 61A374, names C09B7FA4 (TIME, BULB, 60" .. 1", 1.3 .. 4000). Codes 72 (48h) = BULB, 77 (4Dh) = TIME.
- EV: 129880. is_auto(2) (M only) -> meter 7D36C(&v), v x 10, beyond +-50 it blinks; else prop 12h (codes 619D54, 31 of them, index 15 = 0.0; names C09B7F1C).
- is_auto: dial Auto/P/video/scene: F and S; A: S; S: F; M: EV; template: by prop 0Fh the same way.
- ISO: 128BBC / 7D2DC as above.
### W5 routes (R)
- 14B4C0(rec {fn1, fn2, mask1, mask2, flag}) = 56984 for fn1, then 581B0(14B480) = "call me when done" -> fn2 is requested after fn1. Both pass 5A4B8.
- Direct drawing in the UI task WITHOUT request (found with direct.py): 12C83C (panel closes: grid 127DE0 + circle 12842C), 12C694 (panel opens: clears grid, circle, histogram), 12C544 and 130684 (clear the histogram area), 12E070 (clears 1 area), 12D890 (countdown), 1278A0.
- Focus frames 128D6C/59EE0/59F48/5A718: hardware frames, own task 28C64.
### W6 refresh of changing values [R]
- Request record {function, plane mask, u8 flag}. flag 0 = once. flag 1 = REPEAT: 56984 keeps a copy at C1417DD8 and sets flag bit 2 of C140E75C; the screen task (loop 288BC..289D4) then runs 5A484(0) again and again with a wait of A5h = 165 ms between two runs, until the next request comes (a request with flag 0 clears bit 2, 28494(1)).
- 14B4C0(rec) requests fn1 once; the worker job 14B480 then requests fn2 with flag 1. So the "second" function 12AAB8 (page +424) runs about 6 times a second for as long as the photo page is there. This is how F, S, EV, ISO, pictures left, histogram follow the scene. There is NO message "exposure changed" to the page.
- Event 39h = answer of apply_prop (15CA80), 3Ah = answer of 15DB34 (set and apply), both {prop, result} at *(msg+0Ch)+4; both request 12AAB8 with flag 1.
### W7 values checked with pictures [E] (e1_values.py -> e1.txt: 60 single changes; e2_sheet.py -> e2.png: 9 painted states)
- [C15147B4] != 0 = "lens is locked (collapsed)": icon + texts 120/121 "turn the zoom ring to unlock" on plane 1 filled with E4. Nothing else is drawn then.
- s8[C09B7EEA] == 0 = the card is being written: green sign 0676 in place of the number of pictures left.
- pictures left: number LVSTATE+0Ch (C1424AFC); it is drawn only when s8[C09B7EEA] != 0 and LVSTATE+10h == 1 and LVSTATE+13h == 1.
- picture rectangle on the screen: [C15147D0] = x0 | x1 << 16, [C15147D4] = y0 | y1 << 16 (4:3 40..680; 3:2 0..720; 16:9 y 38..442; 1:1 x 120..600), set from prop 1Bh by 12D5A8 / 12B754.
- grid: [C151493C] (0 none, 1 thirds, 2 cross, 3 diagonals, 4 two lines).
- 128E5C (pictures left) and 128DE0 are also the card watch: card_state 2, 5, 6 -> page 1D02, 3, 4 -> page 1D03, card full -> page 1D02 with [C09BB248] = 2 (each writes the id to C151475C and calls 14DEF0(0)). An own drawing must keep this.
### W8 touch, keys, dial through the official dispatcher [E] (e3_touch.py touch|more|panel|keys -> e3_*.txt)
- A tap acts at RELEASE (400D1). Press (400D0) only marks: items F/S/EV (12CC94 = dial target + highlight 1 s), camera frames off, frame hidden.
- Tap anywhere in 90..630 x 60..420 (corrected, e16.txt) that is no item: SET_AND_APPLY(19,1), 15E91C(1,x,y), green hardware frame, raster 12B500 (only prop 1A = 0), 15EAB8(2,x,y) focus. x,y snapped to cells of 60 x 40. prop 1A = 1: same without raster, then photo.
- Bars (y < 60, y >= 420 / 442) are dead: ISO, mode, WB, battery do nothing.
- F and S react only when they can be set (A: F, EV; S: S, EV; M: F, S; P: EV; Auto: none). The NUMBER beside the circle (x > 92) is not part of the item: it focuses.
- Panel button only dial P A S M. Six panel items at (149..400, 110..368), 3 x 2, tap = select, dial = change; outside = close; closes after 5 s.
- swipe right -> page B00, swipe left -> leaves live view, then page 1A00 (dial 6: 1E00, dial 7: 2300). Swipe up / down and double tap = focus at the release point.
- dial +1 = one index DOWN in the table (EV +0.3, S slower, F wider), -1 = up. First set_prop + "live" job 15A5B0, then own timer messages 62h, text of the item changes with answer 39h.
- half press: 15EAB8(0,0,0); focus result event 3: ok -> own timer (100 ms), frame colour 3; failed -> frame kind 2 + 15EB0C. Full press: camera frames off, 15EC04(2), frame off. Self timer: request 12D834 + tick message 1 s.
- Q key (10054): SET_AND_APPLY(19,1), centre, raster, 2 s timer; with MF: magnifier step 15EA.. job 7D838.
### W9 hooks, frames, window, cost [E] (e4_hooks, e5_drop, e6_window, e7_frames, e7b_regs, e8_cost)
- All requests of the page pass 5A4B8. With 127000..135FFF dropped no official pixel is left after full, refresh, half press, focus, tap, Q key, countdown, shot, mode dial, battery, Wi-Fi, timers, HDR. Exception (direct painting in the UI task): opening / closing the quick panel clears (320,200,80,80) on plane 1 and paints the metering circle 0456 (339,219).
- One word per element: first word of its draw function -> E12FFF1E (bx lr) or a branch to ours: the element vanishes from full and refresh, nothing else changes (22 functions tested, e5.txt).
- Frames are not planes. ALL frames (focus frame no 1, camera frames no 5..36) pass 5AA6C "bl 21F358" (EB071239), r0 -> {.., +4 type, +5 colour, +6 number, +8 screen w, h, +0C x0, y0, x1, y1} s16; a hook there can move / scale them; 5AA84 "bl 21F4BC" (EB07128C) switches a frame on (r2 = 1). Moved frame reaches the registers 30190490/94.
- Window of the live picture: every place accepted (also odd, also x < 0); shown size >= source size / 4 (180 x 120 ok, 178 x 134 refused with -83, nothing written); enlargement of a small part accepted down to 24 x 16 source pixels.
- Cost: full redraw 1.15 M instructions + 12 plane copies (4.9 MB); refresh with nothing changed 79,000 (ISO is always painted when it is automatic; 5,900 with a fixed ISO) + 12 copies, 6 times a second; refresh with a new shutter time 526,000 + 20 copies; countdown 4,000; empty request 328 + 4 copies (mask F), 140 + 0 copies (mask 0). F, S, EV text functions 924, 663, 349 instructions.
### W10 which settings the official page shows at all [E] (e10_props.py: every property 0..90h x values 0..3; e11_signs.py; picture e11_signs.png = all bitmaps with names)
- Shown: 1 + 8 (RAW + JPG), 2 (size, only with 8 = 0), 5 ISO, 6 WB, 9 + B focus, E flash, 10 metering, 12 EV, 13 S, 14 F, 15 time lapse, 27 + 64 drive, 65 HDR, 6A / 6B bracketing; besides 26 histogram, 19 focus frame, 1B picture rectangle, word C151493C grid. NOT shown: aspect 3, film look 69, touch shutter 1A, review 6E, video 66, no electronic level exists on this page.
- prop 2: 0 50M, 2 20M, 3 16M, 5 8M, 6 3M, 7 VGA. prop 10: 0 dot + small circle, 1 "( )", 2 "(o)" + large circle.
- Text functions 129580 / 129700 / 129880 called alone (no drawing) give the right strings at C1424A2C (F), C142496C (S), C14248AC (EV), return 1 when changed, and keep the dial indexes C1514760 / C09B7EEC / C09B7EF4 right. [e9]
- A draw function that writes [C1417DC8] = 0 causes no plane copy; the repeat request stays. [e9]
### W11 checks and additions
- CORRECTION to W2: dial_mode 5 is PANORAMA (sign 0520), not video. It has its own page object 2100 (C09B8558, message 136A50, draw 134C5C, second 136A28), opened at 12DFB0 / 12AD88; it calls the same bar function 129310. The movie screen is page 2000, opened by REC (12FCFC, 12FD40). [R, E e12.png]
- Pictures of all special states: e12_extra.py -> e12.png, e12.txt (with the emulator repaired by fix.py: 18h transparent, 1 pixel lines). [E]
- **MUTE: C1417DC8 = plane mask of the running request. 56660(plane) asks it in front of every rectangle, bitmap, text, line, histogram. With 0 there the official draw functions run through and paint nothing;
  events, calls and state words stay the same (e13_mute.py, 21 functions).** Exceptions: plane_fill 14D730 -> 56900 does not ask (planes become transparent: wanted), and blink(k) 1285D4 -> 14DD5C -> 58600 writes 0F into the mask (empty battery, no card). [E]

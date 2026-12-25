<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/xh/screens/report.md -->

# screens: own screens of the module (page objects, drawing, finder window, film roll pages)

Marks: [E] ran in the emulator, [R] read in the disassembly, [I] inferred, [U] unknown.
Emulator here = the flashed program 3.2-f2 with the official dispatcher 1499CC, page switch 14930C, screen task function 5A484 and display buffers (scr.py), and the
register emulator of the display block (regdisp.py). The real screen, the display interrupt, touch hardware and task timing are not in it.

## Short answer
YES, all of it works in the emulator with compiled C code (screens.c, 33 checks in Chinese and in English, all ok).
- **Own pages can be registered.** The official page table has 10 empty places; an object of the module in place 54 opens through the official page switch. Nothing has to be borrowed. [E]
- **Swipe down on the photo screen is free**: officially it is only a tap where the finger came down. The module takes it. [E]
- **During the roll the photo page stays the current page**; its handler and draw pointers are exchanged and its own drawing is dropped by one filter word. Live view, measuring, focus and shutter stay
  official underneath an opaque plane. [E for pointers, filter, half press -> official focus job; I for the rest of the photo sequence]
- **Small live picture as a finder: yes**, any place and size, also only the middle 3:4 part of the scene (270x360). One word, about 350 more instructions per packet, no copying. [E registers; look on the real screen U]
- **Own colours: yes.** 19 of the 256 palette values are red placeholders that no official picture uses; official functions load others at run time. So film boxes in yellow, blue, purple need no JPEG. [E]
- Pictures: sheet_CHS.png, sheet_ENG.png (six screens each), out_CHS_*.png, out_ENG_*.png (single, 720x480). The landscape in the finder is a drawn stand-in for the live picture.

## 1. Pages
Page table **61BB10**: 64 words, 0..53 used, **54..63 (61BBE8..61BC0C) = 0**; every loop (14930C, 1492B8, constructors 149C44) stops or skips at 0 [E, R]. Write through 4061BBE8, then dcache_drop.
Free ids e.g. 4000, 4001 (used: 0000, 07xx..3200). Constructors run only at the start; ours is 0, that is allowed. If 149C44 runs again, our entries and pointers stay [E t12_ctor.py].

Object, 44C bytes, zero except:
| offset | meaning | photo page C09B8088 | ours |
|---|---|---|---|
| +0 | id | 0000 | 4000 / 4001 |
| +4 | address of four plane numbers | C09B7F08 | C09BD444 (shared list 1 2 3 4) |
| +40C | number of items | | 0 |
| +414 | message handler (page, msg), in the user interface task | 132D9C | start_msg / done_msg |
| +418 | constructor | 12D4C8 | 0 |
| +41C | draw(mask), in the screen task | 12A3EC | start_draw / done_draw |
| +420 | short redraw (used for some page pairs instead of +41C) | 12CB4C | same as +41C |
| +424 | second draw | 12AAB8 | 0 |
| +428 | picture list | 0 | 0 |
| +42C / +440 | leave / enter(page), may be 0 | 132D38 / 1330C8 | 0 / 0 |
| +438 | highlighted item | | FFFFFFFF |
| +444 | argument of draw = plane mask | F | F |

Functions (all only in the user interface task):
- **14930C(C09BBF58, id)** opens a page: leave(old), touch history emptied, PAGE_NOW [C09BBF58+184] = new object, for ids that are not photo/movie pages live view off (14A08C -> job 7D528 family), enter(new), draw request. Back: 14930C(C09BBF58, 0). [E, R]
- 14B544() empties the touch history. History: C142459C = number (max 32), ids C14245A0 + 4*i, coordinates (x | y << 16) C1424624 + 16*i; [0] = press, [number-1] = where the finger was lifted. [E]
- 56984({function, plane mask F, 0}) = draw request, waits for the screen task; only from the user interface task. [R, E]
- Message: msg[2] (+8) = event.

What the official dispatcher does on OUR page without any code of ours [E]: half press 10030 and Q 10054 -> back to the photo screen; PLAYBACK 10050 -> playback 0A00; REC -> movie page [R]. Good for a start page, nothing to do.
(The photo page itself is exempt from this: there all keys go to its own handler. That is why a roll must stay on page 0000 with an exchanged handler.)

How official pages open from the photo screen, and what is free [E t1_events.py]:
| input | official | in the design |
|---|---|---|
| flick right 400D9 | menu 0B00 | dead during a roll |
| flick left 400D8 | colour page 1A00 / scene 1E00 / template 2300, by mode | dead during a roll |
| **flick down 400D7, up 400D6** | nothing of their own: taken as a tap at the press point (focus point); in the bars and at the edges nothing | **down = film roll page**; up = close it |
| double tap 400D2 | as a tap | during a roll: "cancel this roll?" |
| dial 200C1 | value of the marked button (EV, F, S) | first step after a photo = wind on, later steps official |
| mode dial 200C0 | redraw 12C8D8 | passed on, its drawing is dropped |
| 10030 / 10031 / 10032 | half press / release / photo | passed on only when wound on |
| 10041, 10042 REC, 10050 PLAYBACK, 10051, 10054 Q | movie, playback, focus point | dead during a roll |
A flick or double tap is followed by a release 400D1 about 20 ms later (pb_touch.md): react to the flick only at the release. "Page ready" test that PLAYBACK and REC use officially: [C09B7EE4] == 1 (309E34) [R]; the swipe asks the same.

## 2. Drawing
Planes 1..4: 720x480, one byte a pixel, **1 = top, 4 = bottom**, below them the picture plane 0 (live view, playback, JPEG) [E order checked against the official screens]. Own screens use plane 1 alone, planes 2..4 are made transparent.
- 14D888() begin, 14D89C() end around everything drawn; the screen task then copies the planes and switches the display buffers by hardware (12 copies of 411,648 bytes a request [E]; their real time U, the same for every official redraw).
- 14D730(plane, colour) fills a plane; 14C108(plane, x, y, w, [sp] h, [sp+4] colour) rectangle; hardware, cheap. **colour = palette value - 14h** (mod 100h).
- Pixels: byte writes to 40000000 + 4 * 51E28(plane) + 720 * y + x, only between begin and end.
- Texts of the camera (14D6D0 by number, 14D90C ASCII) are usable, but the Chinese font lacks characters; the prototype brings its own words and digits as 2-bit run-length pictures. 46.8 KB for both languages, all digits and names.
- Useful palette values: 14 transparent, 16 = (26,26,26) ground, 30 panel, 97 line, CC grey, DB white, 57 black.
- **Own colours**: free values **DC..EA, F3, FD, FE, FF** (all "red, opaque" officially; none of the 1186 official bitmaps contains one [E t4_bitmaps.py]).
  524A4(plane, value, r, g, [sp] b, [sp+4] alpha) for planes 5, 4, 1, 2 (331 instructions for all four), then 52564(36h, 3): hands the tables to the display interrupt, returns 103h = will be done at the next picture [E t3_palette.py].
  Tables in memory: C150B9EC + 4*(value + 100h*table). The official loader 5270C puts the red back (start, screen changes): before every own draw compare one own value with F3 and load again if equal (function colours()). Never use own values for the ground or for texts one must be able to read.
- JPEG on the picture plane as the colour page does (7632C) stays possible on the start page, but is not needed.

Values for the screen: battery **C14010C4** (100, 80, 65, 50, 25, 0) [R]; pictures left C1424AFC [R]; card 14E780() == 1; language letters behind "LANG=" at 5DE4C833 [R, used by look.c]; official texts, ready strings:
aperture C1424A2C ("2.8", "-.-" without lens), shutter C142496C, EV C14248AC [E addresses; U whether they go on being updated while the official drawing is dropped].

## 3. Finder window
Every packet for the picture plane passes the last word of 376E4: **37788** `b 215EF0` (EA0779D8), r0 = packet. Packet: +68 source width, +6A source height, +6C source x, +6E source y, +7A/+7C shown width/height, +7E/+80 place, +83 plane (0). Live view: byte C150B2D8 = 5.
Our function changes the packet if a roll is in and the finder is on: source x 180, width 360 (= middle 3:4 part; all 426 lines), shown 270x360 at (48, 60); the driver works out the scale itself. Result 0, 167 register writes like the official one. [E t10_window_c.py, compiled code]
- Limits: source width at most 4 x shown width (180x120 ok, 160x106 refused) [E]; even line length.
- The stored copy C150B39C (A0 bytes) is made before our word, so it stays the official one: copy it, change it or not, 215EF0(copy) = window at once or whole picture back at once [E: afterwards all registers as before].
- In our plane a hole of value 14 (transparent) of the same size.
- **Picture after the photo**: 11FDB0 shows it with its own call at **11FEB0** (bl 215EF0, EB03D80E) -> during a roll our review() returns 0 instead: not shown [E]. Without this the review would appear in the hole.

## 4. Design (screens.c is the working prototype; roll logic, counting, files: other parts)
| word | old | new | task | what |
|---|---|---|---|---|
| 61BBE8, 61BBEC | 0 | our two page objects | - | start page 4000, finished page 4001 |
| C09B8088+414 | 132D9C | photo_msg | user interface | swipe down; during a roll: what may pass |
| C09B8088+41C, +420, +424 | 12A3EC, 12CB4C, 12AAB8 | roll_draw, roll_draw, 0 **only during a roll** | screen task | every official "draw this page" draws ours |
| 5A4B8 and 5A530 | E12FFF34 blx r4 | bl filter_v | screen task | drops requests with a function in 127000..135FFF while a roll is in and PAGE_NOW is the photo page; keeps r0-r3, r12 |
| 37788 | EA0779D8 | b window_v | whoever sets up the picture plane | finder window |
| 11FEB0 | EB03D80E | bl review | photo task | no review during a roll |
Not used by the present module (its words: entry.c, look.c, stamp.c). The first three are data, no cache flush needed for C09Bxxxx; the program words need dcache_drop + icache_flush.

States: IDLE -> (swipe down) page 4000 -> START: state ROLL, pointers exchanged, 14930C(0) -> photo: counter + 1, wound = 0, request roll_draw -> dial: wound = 1 -> ... -> last photo: pointers back, window_now(), page 4001 -> Done / New roll.
Double tap: state ASK, two large buttons. Its own release must not answer the question (the test found this bug: a tap counts only if the history begins with a press 400D0).
Order at the end: state first, then pointers, then window_now(), then 14930C. Afterwards the photo screen is pixel for pixel the one after any official page [E t9_control.py].

To add in the real module
1. Everything that draws or opens pages must run in the user interface task: a photo is counted in the save task, so only set a flag there and let gui_tick (262F8, every 100 ms) do request or page switch.
2. gui_tick: after an official message box on plane 1 our screen is gone until the next draw; ask for roll_draw again when it has closed. label.c: do not draw LIVE/DATE while a roll is in (add it to SHOWN).
3. The photo page's own warnings ("no card", "card full") are dropped with its drawing: show them in the hint line from 14E780() and C1424AFC; grey out 54 / 72 when fewer pictures are left.
4. After switching on the module comes only with the first half press: read the stored roll state in entry, take over the screen in the first gui_tick. Free settings words: property 5D and up.
5. With the finder: make the hole dark between exposure and live view (photo_shown()).
6. Film names, colours and order must follow look_data.h; "My LUT" box = own flat drawing without any trademark.

## 5. Screens
(a) Start 4000: four boxes with names, 36 / 54 / 72, Date, Finder, one bar START. Amber = chosen. Zones at least 122x90, START 640x124. Swipe up or x closes.
(b) Roll: box, large counter "12 /36", strip with one mark per picture (amber = taken, white = next), battery, Date; hint "Turn the dial to wind on" (amber) or "Double tap to cancel" (dark grey). With finder: 270x360 window at the left.
(c) Question: Keep shooting (amber) / Cancel roll. (d) Finished 4001: number of photos, Done, New roll.
The texts are a proposal: gen.py makes the pictures from a list (needs the fonts Noto Sans SC and Bahnschrift).

## 6. Memory and time
- Prototype: 7.8 KB code + 46.8 KB pictures (Chinese 15.3, English 14.8, digits 9.8, films 6.6) + 2.3 KB variables (two page objects of 1100 bytes; one would do).
- The present file has only about 15 KB left up to 015FE000. Free behind the sound buffer: 016BBE00..016D6FFF, 110 KB [R from the memory map in tools/build_next.py]; the prototype was tested at 016BC000. How the file gets there is open: a second file, or one long file with a gap (loader limit FD000) [I].
- Drawing in the screen task: start page 385,000, roll screen 208,000 (with finder 212,000) instructions; an official full redraw 962,000; an official request that the filter drops 352 [E t14_cost.py]. Per photo one redraw after the photo and one after winding on. No time during the exposure. Some 10,000 to 30,000 uncached byte writes, a few ms [I].
- Filter 18 to 27 instructions per request, window 70 (no roll) to 370 per packet [E].

## 7. Dangers
- A crash in the filter or in a draw function stops the whole screen (screen task). Keep both small, no waiting inside.
- The filter works by address range. A request outside 127000..135FFF is shown on top of our screen (wanted for message boxes); one inside that matters is lost (point 3).
- While a roll is in there is no menu and no playback: the way out (double tap) must always work, also with a full or missing card and in every state. Taking the battery out clears the module, not the stored state: a stored roll must not lock the camera; if anything is odd, start in IDLE.
- If the palette is loaded anew while our screen stands, the coloured parts turn red until the next draw.
- 11FDB0 is also called from 96B24: not looked at what for.
- Touch, dial and key events in the emulator are sent one by one; the real order and repeats may differ.

## 8. Only the real camera shows
How the small window looks (edges, tearing at the change, flicker when the live view returns); own colours on the real screen; whether focus and touch-free shooting work under the covered screen as usual; whether the dial event 200C1 comes once a step and in both directions;
how reliable double tap and swipe down are with a thumb; what stands on the picture plane during exposure and saving; behaviour at power saving, card removal and lens change during a roll.

## 9. Files (notes/xh/screens/)
screens.c prototype, gen.py -> screens_data.h, scr.py emulator, t1_events.py inputs, t3_palette.py, t4_bitmaps.py, t6_window.py, t8_flow.py whole way (t8_CHS.txt, t8_ENG.txt), t9_control.py, t10_window_c.py window and review, t12_ctor.py, t14_cost.py; pictures sheet_*.png, out_*.png, palette.png, official_photo_page.png.
Run: PYTHONUTF8=1 python notes/xh/screens/t8_flow.py CHS

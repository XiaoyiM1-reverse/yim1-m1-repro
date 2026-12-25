<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/ui/playback/report.md -->

# Playback, dialogs, warnings, mode dial, start / off pictures, movie screen: X half style

Marks: [E] executed in the emulator, [R] read in the code, [I] concluded, [U] unknown.
State: complete. No camera was used. "Merged" = the module + this part, built and run in the emulator.
Pictures: out/sheet_before_after.png (official beside own), out/s_m.png and out/s_n.png (merged version), out/s_q.png (movie page).

## 0. Result: ordered list, most visible first

Cost = bytes in the merged version (lower part = code and constants, upper part = letters). The sum is in the last line.

| # | screen | way | cost | state |
|---|---|---|---|---|
| 1 | Single photo in playback | OWN overlay in plane 3 after each picture: number, place in the list, battery, lock, film label, date, time, F, EV, ISO. Official: nothing at all. Swipe up / down switches it off / on | 2.5 KB + letters 3.1 KB (upper; also used by 4, 5, 6) | [E] |
| 2 | All messages, questions, text buttons (28 calls of the rounded box, 53 of the button) | RESTYLED at 6 shared functions: 14D438 box, 14C1C8 outline, 14BEE0 and 14BF38 thin lines, 14AEF0 question, 14AAA0 button. Black band between two amber lines | 1.4 KB, no letters | [E] |
| 3 | Red signs everywhere (thumbnail frame, chosen or pressed icons, F / S / EV, player bar) | RESTYLED by palette: 8E AD B7 CA CB CD CF D1 D3 D4 F7 -> amber in the same steps | 0.2 KB | [E] |
| 4 | Mode dial | OWN large sign for 0.9 s over the official redraw | 1.1 KB + 1.1 KB mode names (upper) | [E] |
| 5 | Information view (command dial +1) | OWN page in place of 17FC58, histogram and small photo stay official | 1.3 KB | [E] |
| 6 | Finished roll as a film strip, 5 x 3 per page | OWN drawing + official thumbnail job 3FC6E4 | 1.0 KB | [E] inside page 0A00 only; no touch yet |
| 7 | Thumbnails 4x3, edit buttons 17D8E0, movie player 0A01, no card / no picture 18011C, 1901, 1902, 1D03 | STAY official; they get items 2 and 3 for nothing | 0 | [E, R] |
| 8 | Movie page 2000, panorama page 2100 | STAY official for now. They have the bars, circles and icons of the official photo page, so they are what will look most foreign beside an own photo screen. The way is the same as for the photo screen (own drawing) | as the photo part, not estimated here | [R] |
| 9 | Firmware update 2800, first start 2400..2700, help 2E00..3200 | STAY official. 2800 on purpose: nothing of ours may run there | 0 | [E] for 2800 |

Sum of items 1..6: lower part **8,976** bytes, upper part **4,204**, variables 1,992. Free after that: 19,136 / 7,312. The film filters need about 12 KB of the lower part, so about 7 KB stay for the photo screen and the menus. To save: leave out the strip (-980) and the information view (-1,308). Items 2 + 3 alone cost about 1.6 KB and change most screens.

**Would look out of place beside an X half style photo screen:** the grey rounded message boxes, the red accent, the mode change without any sign, the table of the information view, and the movie and panorama pages. **Fits already:** the single photo (nothing on it) and the thumbnails (black ground, only the red frame is foreign).

## A. Playback page 0A00: facts [R unless marked]

Page object C09CC7F0: message 184AE4, draw 184700, enter 1845A0, leave 185130, planes C09BD444 (1 2 3 4).
State block PBUI = C144B784:
| offset | meaning |
|---|---|
| +8 u16 | zoom, 64h = 100 % |
| +3C / +40 | last / current thumbnail page ((count-1)/12, index/12) |
| +A8 | busy: 1 = every event except 1Eh is dropped |
| +19C | "not protected" (answer of 15F5F0) |
| +1B4 / +1B8 | index / number of pictures |
| +1BC | type 0 JPG, 1 movie, 3 RAW, 4 unknown |
| +1C4 | overlay state: 0 none, 1 buttons, 3 no pictures, 4 no card |
| +1C8 | view: 0 single, 1 information, 2 thumbnails, 4..7 zoom |
| +1CC | -1 none, 0 buttons shown, 5 question after Q |

Draw functions the page posts (request block -> 14B4C0 -> 56984 -> screen task 5A484, `blx r4` at 5A4B8 / 5A530, both hooked by our module):
| function | what it draws |
|---|---|
| 184700 | page start: clears planes; no card / no pictures through 18011C |
| 17D8E0 | buttons over the picture: two bars 720 x 80 (y 0 and y 400) in colour E6 (half transparent), up to five icons, plane 4 |
| 17D114 | removes the overlay |
| 17CEB0 | overlay of the views 0 / 1 |
| 17F08C (from 17FD0C) | information view, data collected by 17EFA8 |
| 17D4C8 | question after the Q key |
| 17EF94 | Q on a protected photo: draws NO message, only clears plane 3 [R, E]. 17EB60 card write protected (1500 ms) |
| 17DB98 | message of a failed file type job |
| 17DCF4 | unknown file type (text 315) |
| 17E2F4 / 17E364 | thumbnails |
| 18022C -> 18011C | no card / no pictures |

Events: 184AE4 drops 200C0 (mode dial) in playback; 200C1 command dial changes the view (zoom in: single -> zoom; out: thumbnails); 10054 (Q) -> 182B00 question; 10030 half press -> live view.

## B. What is on the screen (emulator pictures: out/sheet_pb1.png, out/sheet_pages.png, out/sheet_dial.png)

Colour argument + 14h = palette number. E5 = clear, E6 = dark half transparent, E8 = dark half transparent (messages), E1 = dark ground of whole pages, E4 = black, DB = white line, E2 = grey line, E3 = red frame, DD = red bar, E7 = bar of the movie player.

### Playback
- [E] Single picture (JPG, RAW): **no overlay at all**. The photo stands alone, as on the X half with the information switched off.
- [R] Movie: 17CEB0 draws the time in a black box 96x19 at (10,10), date (10,453), file name at the right, play icon 0762 at (320,200). [U] in the emulator (not requested there).
- [E] Finger held 500 ms -> 17D8E0: bars (0,0) and (0,400) 720x80 colour E6 on plane 4, icons 0742 colour to black and white, 0750 RAW to JPG (grey for a JPG), 0754 smaller, 0748 protect, 0745 delete. Pressed (red) 0743 0752 0755 0749 0746: 17E8A8, 17E8B8, 17E968, 17E978, 17E988.
- [E] Q key or bin icon -> question 17D4C8: bar (160,140) 402x135 colour E6, text 134 "delete file?" style 2 at (309,207), buttons (160,276) and (362,276) 200x65, texts 109 / 110. The touch zones are those of the buttons.
- [E] Command dial +1 -> information view: job 15F418 (450x298 picture top left), then draw function 17FC58: 11 lines name + value at the right (x 468, y 25 + 37n, style 1), histogram frame (10,312) 440x130, bottom line y 453 date, 36/36, name, size. It ends in the histogram job 15FBDC, whose answer 180CEC clears "busy".
- [E] Command dial +1 again -> thumbnails: 17E2F4, 17E364, job 15F488, then 181D4C: 4x3 pictures 160x120 in frames 164x124 (x 14 + 172 col, y 18 + 132 row), red frame E3, scroll bar (712,5) 3x470, line 181A04 at y 453.
- [E] Swipe up / down (400D6 / 400D7) does something only in the thumbnail view; in the single view both are free.
- [R] Mode dial 200C0 is ignored in playback.
- [E] No card: 18011C, ground E1, icon 0770, text 278. No pictures: icon 0771, text 197.

### Messages: one family, same form
[R] Rounded box 14D438 (fill E8, radius 6, y 150, height 180), outline 14C1C8 (DB), icon 72x72 at (325,178), text style 2, middle y 280.
| function | text | icon | callers |
|---|---|---|---|
| 147DCC | 104 battery low | 0766 | 13E130 148054 1480FC 148114 |
| 147E5C | 103 card full | 0770 | 13E10C 14811C 17D600 |
| 147FB0(plane) | 271 card write protected | 0770 | 147428 148128 17EB78 |
| 147E84 | 291 not enough room | none | 12DA14 148130 |
| 12756C | 212 processing | none | requested by the photo page |
| 1315B8 / 13167C | 317 / 319 lens switched to macro / normal | none | photo page, page requests at 131774 / 131778 |
| 12CA74 | 278 no card (whole plane E1), icon 0770 | | photo page |
Page 1D02 (draw 14805C) shows one of the first four; battery with a 3000 ms timer.

### Whole pages
[E] 1901 delete all, 1902 format, 1D03 card not readable: ground E1, icon, text lines, two buttons 359x100 at y 381. 2400 logo: picture 0001 (YI) at (250,120) on E1, 1000 ms; first page of the FIRST start only (149C74: 14E734() == 0), then 2500 language, 2600 date, 2700 QR code; a normal start opens the photo page [R, E]. Switching off draws nothing [R]. 2E00 2F00 3000 3200 first-use help. 0A01 movie player: time (10,10), bar (0,442) 720x38 colour E7, progress DD, volume 0764 / 0765 at (635,140). 2100 PANORAMA (not video) and 2000 movie page (opened with the REC key) use the bars and icons of the photo page (functions 127xxx..129xxx plus 13Exxx, 13Fxxx, 140xxx).

### Mode dial
- [E] Event 200C0 on the photo page -> 12FD58 -> 12EC14 -> complete redraw 12C8D8. There is **no large sign and no text**: only the mode letter icon at (662,0) 44x38 changes (records 37..3D: Auto 0515, P 0519, A 0511, S 0521, M, scene, template). Values at the left (F, S, EV) follow. Position 5 = panorama -> page 2100 at once (hint texts 193 / 194 in the emulator). Position template -> job 29714 first, then the same redraw.
- [R] When the camera is in another page than the photo page, 26488 / 26464 only read the event; menus have their own handling (1695E0).

### Functions that give the data of the shown picture (index -1) [R; values seen in the emulator]
name 15FB60(out20,-1); date 15FBA8(out20,-1) "2026:12:20 12:00:00"; pixels 15F920(&w,&h,-1); bytes 15FB34(); shutter text 15F738(out,-1); aperture x10 15F710(-1); EV x10 15F838(-1); ISO 15F850(-1); focal length x10 15F878(-1); mode 15F6F8(-1); RAW+JPG 15FD70(&out,4,4,-1); protection 15F5F0(index,&free); count 15F154(); type 15F174(index,&type). No star rating exists, only protection [I].

## D. What each means can do

- **Palette (cheapest):** changes every official screen at once. 11 red numbers -> amber. The menus part names 38 as one more soft edge of the red letters: add it. The movie page gets the official reds back (its REC point must be red): `amber` flag in colours(), tested there and back [E].
- **Six shared functions:** changes form and colour, not the place. Text, language, icons, touch zones and timers stay official.
  RULE for the width [E, flaw found and repaired]: the official program takes a message away with a rectangle. For small hints it is only as large as its own box (13DF84(1) on page 2000; 1315B8: 450 x 360). A full width band left 31,640 pixels on the movie page. So: height < 100 or page 2000 -> official place and size; otherwise full width. After that the planes are byte for byte equal to the official ones on the movie page (merge/left_movie.py) and in playback (proto/left.py pb, info, thumbs, misc).
  The template page 2300 clears whole planes [R], panorama clears the full width [R].
- **Another function in the place of the requested one** (hook 5A4B8 / 5A530, pick()): information view, dial sign.
- **Own drawing after the official one** (tick): overlay of the single photo.
- **Few words for a new text or picture:** not useful here. The start picture 0001 (252x233, one word in table 5DCEF0) shows only at the very first start.

## E. Playback

- Plain overlay instead of the official one: yes, items 1 and 5. The official single view has none, so nothing has to be removed. The overlay is asked for again after a question, the edit buttons, the next picture and the thumbnails [E].
- **Film name:** not in the memory of the camera while a photo is shown. One short read of the file per photo (byte 1390h; 28h..2Bh = My LUT, Portra 400, UltraMax 400, Gold 200) in the file task, once per photo [E]. In the test photos the next three bytes are 01 88 2C: possible extra check against foreign files; not built in. Numbers of the new filters (31h in one test photo) need names.
- **Official functions for the shown picture (index -1):** all in one call: 17EFA8(struct, struct, -1). Single: name 15FB60, date 15FBA8, size in pixels 15F920, bytes 15FB34, shutter 15F738, aperture 15F710, EV 15F838, ISO 15F850, focal length 15F878, mode 15F6F8, protection 15F5F0(index, &free), count 15F154, type 15F174. **No star rating exists**, only the protection [I].
- **Roll as a strip:** 3FC6E4 takes any list of picture numbers, any place, size and pitch (kind 2, columns x rows <= 100) [E]. Data for it exist: ROLL_LAST C14110A0 (folder << 16 | last photo) and roll_taken(); first index = index of the last photo - taken + 1, true only if no other photo lies between [I]. Recommended place: inside page 0A00, opened from the page of the finished roll (4001); directly on 4001 is [U].
- Time in instructions, official / own [E, prototype]: open 1,845 / 1,888 + overlay about 675,000; question 613,000 / 650,000; information view 2,941,000 / 461,000; strip 556,000..668,000 per page.

## F. Mode dial

- Turned on the photo page: 200C0 -> 12FD58 -> 12EC14 -> full redraw 12C8D8. The only sign of the change is the small icon at (662,0). In playback the event is dropped (184AE4).
- Own large sign: yes [E for all positions 0..7]. photo_msg sees 200C0 first, pick() draws the sign over 12C8D8, the tick takes it away after 900 ms, a finger or a key at once. AUTO, P, A, S, M, SCN, C large in amber, the name in white beside it. Position 5 opens page 2100: no sign there.
- During a film roll no sign (roll_on()), the roll screen stays as it is.

## G. For the one who puts the parts together

- `merge/apply.py` changes a copy of the module sources by exact text replacement and stops if a text is not there: with the newer sources of the film filters it must be run again and repaired where it stops.
- Seven more words to patch, all unused by the module: 14D438 14C1C8 14BEE0 14BF38 14AEF0 14AAA0 184AE4. The hooks 5A4B8, 5A530 and 132D9C exist already: may_draw() now returns the function to be drawn, or 0.
- The menus use the same button and box functions (14AAA0, 14D438): their pages change with item 2, too. Look at them again after the merge.
- If the photo screen becomes completely own drawing: 12756C (processing), 12DA0C (no room), 1315B8 / 13167C (lens), 12CA74 (no card), 12B884, 12D890 lie in the range 127000..135FFF that may_draw() drops. Let these pass (they get item 2), and draw the own screen again when they are gone, because their removal clears a rectangle. The dial sign must then stand over the own screen, not over 12C8D8.
- After a change of the battery the module comes with the first half press; until then everything is official [R, known].

## H. Open

- [U] Look and speed on the real screen; time of the extra file read on a real card.
- [U] What takes away "card full" / "battery low" on the movie page (13E104, 13E128, plane 4). They keep the official place and size there, so the same rectangle removes them.
- [U] The strip on page 4001; touch, dial and opening a photo from the strip are not written.
- [U] Message boxes that I did not see: 1293A4, 12B82C, 13EA64, 140D6C, 146FB4, 185C94.
- Flaw: on page 2100 the EV circle stands on the hint band when the band is wide; since the rule above the hint keeps the official width.
- Firmware update page: tested with the page number set by hand, not with the real page [E].

## I. Files

merge/ui_play.c (this part), merge/apply.py, merge/letters_m.py, merge/build_m.py -> merge/build/M1PLUS.BIN (NOT for the camera: a test build), tests merge/tm.py play | msg | dial n.. | movie | strip, merge/roll_test.py, merge/left_movie.py, merge/update_page.py, merge/cost.py. proto/ = first prototype without the module. out/ = pictures and results.

## C. More facts
- All message boxes and questions of the camera use the same two functions: rounded box **14D438**(plane, x, y, w; stack: h, radius, colour) with colour E8, and outline **14C1C8**(plane, x, y, w; stack: h, thickness, radius, colour) with colour DB. [E] list of 25 users with place and size: `boxes.py`, out/boxes_1..5.txt. Buttons in them: **14AAA0**(record), 53 callers. Record: +0C planes, +28 state (0 = can be touched / 1 = grey or pressed), +2C x, +30 y, +34 w, +38 h, +48 = 1 no text, +4C / +50 frame, +54 fill colour, +58 text object, +68 text place, +70 text style.
- Red in the whole official interface is one family of palette numbers [R, table 54E234]: 8E AD B7 CA CB CD CF D1 D3 D4 (letters and icons, D4 = 208,37,72) and F7 (E3, frames). Changing these 11 entries makes every official red amber.
- Film number of a photo: byte 1390h of the file (maker note tag 30h, +3FC) [E]. The camera reads only the tags 0..2F into memory (C14C8E4E, 32 bytes each), so the number is not in memory while a photo is shown with our quick view (`film_no.py`); it needs one own short file reading (worker task) per photo.
- A working C prototype `proto/x.c` (build + test: proto/xt.py, t1.py playback, t2.py messages and dial, t3.py how messages go away, t4.py film strip, t5.py red pixels and cost, t6.py official pictures for comparison, size.py bytes per part). Its pictures: out/x_a_*, out/x_b_* (playback), out/y_* (messages, dial), out/z_* (going away, strip). All of it ran in the emulator [E].
- Merged version: `merge/ui_play.c` (uses the letters, rectangles, colours and film boxes of pages.c) + `merge/apply.py` (puts it into a copy of the module sources) + `merge/build_m.py`. It builds. Cost against the module without it: lower part +8,760 bytes, upper part +4,204, variables +1,992 (19,352 / 7,312 bytes stay free). [E]
- Corrections to the text above: (a) dial position 5 is PANORAMA, not video (official texts 274 and 193..217; page 2100 = panorama live view). (b) 17EF94 (Q on a protected photo) draws NO message: it only clears plane 3. (c) Page 2400 with the YI sign is the first page of the first-start sequence only (149C74: 14E734() == 0 -> 2400, after 1 s 2500 language, 2600 date, 2700 QR code). A normal start opens the photo page at once. (d) Switching off draws nothing [R: AB588 -> E5140 -> 10A304 -> 323A50].
- Merged module tested in the emulator: playback (14 steps), strip (2 pages), movie page and back (reds official there, amber elsewhere), dial 0, 2, 6 and the film roll test flow.py CHS 1 (20 checks) and CHS 2 (26 checks): all ok. [E]
- Small hints: full width band leaves its ends on the movie page (31,640 px). Repaired with the official place and size, then EQUAL. [E]
- Firmware update page excluded from all hooks (0 pixels differ). Final cost 8,976 + 4,204 bytes. All tests of merge/tm.py ok; the film roll tests CHS 1 (20 checks) and CHS 2 (26 checks) and all dial positions 0..7 ok on the final build (sha a974d7fa). [E]

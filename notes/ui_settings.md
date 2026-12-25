<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/ui/props/report.md -->

# props: settings as data (official property system)

Marks: [E] executed in the emulator, [R] read in the code, [I] concluded, [U] unknown.
STATE: finished. Emulator and disassembly only; nothing here ran on a camera.
RESULT IN SHORT: every setting that matters while taking photos can be changed from an own page with one call, 15DB34(property, value), in the user interface task. The calls are ready
as C (tile.c + tile_data.h, 3200 bytes with all value and text tables, 16 bytes of variables) and were compared with a finger on the official pages: 236 runs, no difference (section 7).
Table: settings.md (to read), settings.json (complete). Recipe: section 8. Emulator tool: pr.py (class Cam).

## 1. The property system

### Numbers, slots, copies [R, E]
- A setting is a property number 01..83. Every property has eight slots, one per dial position: 0 Auto, 1 P, 2 A, 3 S, 4 M, 5 video, 6 scene, 7 template.
- GUI slot: word C09C3038. Camera side slot: 40A28() from the dial code byte UICTX+A9 (C140111D).
- settings_copy C1414E3C + 4*(8*prop + slot): what the interface shows and changes (get_prop reads this).
- settings_current C1415EDC + 4*(8*prop + slot): what the camera works with.
- packed words C1410F1C + 4*prop (class 0: eight nibbles, slot 0 in the top nibble; class 1: one word); store block C1E00000 (8F8h bytes); flash write F479C(8, C1E00000).

### Calls [R]
| address | call | does |
|---|---|---|
| 15728C | get_prop(prop) | 156DF8(prop, [C09C3038]) -> 41E78: reads settings_copy. Memory only, any task |
| 156DF8 | get(prop, slot) | the same for any slot |
| 159950 | static_ok(prop, value) | is the value allowed in this mode (table only) |
| 1597EC | may(prop, value) | is the value allowed NOW: static mask and "enabled now" mask. value -1 = "is anything allowed" (159750) |
| 15A7E0 | set_prop(prop, value) | static check, then 159BEC(prop, slotmask, value): writes settings_copy only (all slots of the mask) |
| 15CA80 | apply_prop(prop) | [C09C3050] = prop, then 15C5BC(prop, -1): posts the property's job to the worker task (26C8C) |
| **15DB34** | **prop_apply(prop, value)** | **set_prop + apply_prop. This is what the official pages call (126 callers)** |
| 15DD60 | set_apply2(prop, value) | set_prop + 15A0AC(prop, -1): second way, 52 callers, mostly movie pages |
| 15DD38 | set_slot(prop, slot, value) | 159BEC for one slot (template import) |

### The job in the worker task [R]
15C5BC builds {prop, mask, callback 15DD4C} and gives it to the property's poster -> 26C8C(worker function, message, 0Ch). The worker function (44AA8, 4404C, 43F10 ...):
1. copies settings_copy -> settings_current for all slots of the mask, sets [C150B5AC] = 1
2. 15D7E4: dependencies. May change other settings and rebuilds the "enabled now" masks (15B748)
3. converter of the property for the present slot: writes the camera's working bytes
4. packs the value into C1410F1C, store_item A8D08(1, 52AAD4[prop])
5. store_commit 2F8A0 -> flash write F479C if the sum of the block changed (refused while a picture is pending, [C14098A0] > 0)
6. callback 15DD4C posts GUI event 3A with 8 data bytes

### Mode change [R, E]
event 200C0 -> 14E260 -> 26464 (slot = data[0]) -> 15DCE0 -> 15DBF0(slot) -> job 4391C (all converters for the new slot) -> event 38. 15DDD0(flag) locks / unlocks mode changes.

### Start [R, E]
14DE5C calls 15960C (capability table C1553608), 15D950 (slot). Every start sets 65, 6A, 6B, 15 to 0, 0E slot 7 to 2, 02 value 0 to 2, and if 64 == 2 (bracketing) then 27 = 0 and 64 = 0. The function is 15D97C (from 15DBE8). Checked with start1.py -> o_start.txt [E]: HDR, both bracketings, time lapse and 50 M
fall back; the self timer, continuous shooting, RAW, manual focus, peaking, touch shooting, ISO, white balance, aspect and flash stay. If the camera is switched off with HDR on, ISO stays at 200 (HDR had set it).

### Capability table C1553608 + E8h * capslot (capslot = 156CD0(prop), 3Ch = none) [R, E]
+0 number of values, +4 + 12*column: bit mask of allowed values, +DCh: bit mask "enabled now". Column = 156DC0(slot, scene): 0..5 = dial 0..5, 6..14 = scene 0..8, 15 = template. Dump: caps1.py -> out_caps.json.

### Interface block C09C3038 [R]
+0 slot, +4 requested slot, +8 value of 15, +C of 65, +10 of 67 (scene), +14 of 0B, +18 last property, +1C busy flag.

## 2. How the official pages change a setting [E] (choice3.py -> o_a.txt .. o_e.txt, out_choice_*.json)
- **Kind A, at once on the tap**: 15DB34(prop, value), or set_prop + apply_prop. One worker job and one flash write per tap. Metering 10, format 08 + 01, aspect 03, focus 09 / 0B / 0D, drive 64 / 27 / 28, review 6E, bracketing 6A / 6B, colour 69, scene 67, time lapse 15, colour temperature 18, recording 2A 2B 2C, all arrows of the basic settings (79 7E 7F 7D 7C 04 80 26).
- **Kind B, tap = set_prop only; apply_prop once when Back is pressed** (page opens 0B00, then 15CA80(prop)): ISO 05, white balance 06, flash 0E, resolution 02, video size 66.
- Answer: event 3A {prop, 1} -> the page asks for its draw function (56984) and shows the new value. No other redraw.
- Grid is no property: word C151493C, saved by 14EA88(8, 1, &word) when the page is left (0 off, 1 thirds, 2 cross, 3 diagonals, 4 two lines).

## 3. Photo page: command dial, quick panel [E] (photo2.py, photo3.py)
- Command dial event 200C1, data[0] = +1 / -1. Page function 132D9C -> 131CD8 -> 12FB30 -> 12F9FC picks the selected item (word C09B8520: 0 F, 1 S, 2 EV, 3 quick panel): F 12D0CC, S 12CEB4, EV 12D50C, panel item function C1424B14.
- **+1 = one index down in the order table: EV -0.3, longer time, wider aperture (smaller F number); -1 the other way.** Steps leave out codes that do not exist (1/250 -> 1/200 -> 1/160). [E, R]
- **End stops are in the dial code, not in 1597EC** [R 12CEB4, 12D0CC; E]: S and M: 60 s and 1/4000 s, BULB and TIME only in M and not with time lapse; HDR: not slower than 1 s; flash on or auto: not faster than 1/125 s.
  Aperture: index from s16 C1514780 to s16 C1514782 **minus 1**; byte C09B7EEB = 0 means no lens. S, M and the template share the shutter value: code 72 set in S is accepted and lands in the slot of M as BULB.
- **Official slip with EV** [R 1327C8..1327D8, E]: when a second step comes within 100 ms, the branch jumps over the call that starts the 400 ms timer: the camera uses the new EV, but it is not written to the flash. F and S are stored. (Whether something stores it later, e.g. at switching off: [U].)
- **F (14), S (13), EV (12): two stage way that spares the flash.** Every step: set_prop. First step and then at most every 100 ms: 15A5B0(prop) = 15A0AC(prop, -1) "live" (worker 45F6C / 45EBC / 4559C): copies the value to the camera's working bytes, no packed word, no store, no flash, answer event 39. 400 ms after the last step: 15CA80(prop) = store, one flash write, answer event 3A. Timers are events 62 {number, flag} posted with 14DEFC(62, ms, data, 4).
- Modes: P: EV; A: F, EV; S: S, EV; M: F, S; Auto and scenes: nothing; template: as its mode.
- **Quick panel** (tap on the button x 560.., y 45..435 in P A S M, 12C694 opens, 12C83C closes, closes itself after 5 s): six items 0 focus, 1 ISO, 2 WB, 3 metering, 4 format, 5 drive. Every dial step = 15DB34 at once (one flash write per step), dial +1 goes backwards in the list.

## 4. Which setting blocks which [E] (block1.py -> out_block_*.json, block2.py -> out_pairs_*.json)
Raw results: o_block_P.txt, o_block_M.txt, o_pairs_P.txt, o_pairs_M.txt. Short form (P A S M):
- HDR 65=1 blocks 02=0, 05, 06, 08=1/2, 0E, 1E, 27, 64. Side effects: 05 -> 2 (ISO 200, back to 0 when HDR is replaced by bracketing or time lapse), 64 -> 0, 27 -> 0, 06 -> 0, 0E -> 2, 6A / 6B / 15 -> 0, 02=0 -> 2.
- AE bracketing 6A blocks 02=0, 27, 64; side effects 64 -> 2 (value "bracketing"), 27 -> 0, 65 / 6B / 15 -> 0.
- WB bracketing 6B blocks 02=0, 08=1/2, 27, 64; 64 -> 2; 65 / 6A / 15 -> 0. (27 stays on: official slip, so clear 27 first.)
- Time lapse 15 blocks 02=6/7, 09=1, 13=48h/4Dh, 27, 64, 6E; side effects 64 -> 0, 27 -> 0, 09=1 -> 0, 13=48h -> 0, 65 / 6A / 6B -> 0.
- RAW and RAW+JPG 08=1/2 block 02, 03, 1E, 65, 6B; side effects 02 -> 2, 03 -> 0 (1B -> 0), 1E -> 0.
- Black and white 69=3/4 blocks 6B; side effect 6B -> 0.
- Manual focus 0B=1 blocks 0A; side effects 09 -> 2, 0A -> 0, 19 -> 1, 1A -> 0. 09=0/1 or 1A=1 switch manual focus off.
- 50 M pixel 02=0 blocks 03, 28, 64=1; side effects 64 -> 0, 03 -> 0, 28 -> 1.
- Shutter BULB 48h / TIME 4Dh (M) block 0E, 1A, 27, 64; side effects 0E -> 2, 1A -> 0, 27 / 64 -> 0.
- Flash on 0E=1 in M: a shutter faster than 1/125 goes to 1/125.
- Drive 64=1 -> 27 = 0 and 27>0 -> 64 = 0. Aspect 03 -> 1B follows.

## 5. The table: settings.md, settings.json (made by make_table.py)
49 properties, the grid word and the four time lapse words. For each: number, title and value texts with their numbers in the string table (Chinese and English), values in the order of the official page, value after a reset,
dial positions that share the value (slots1.py), modes and scenes where it is allowed, what blocks it, what the worker changes along with it, camera side byte with the byte for every value (working.py), official page, kind, own function.
settings.json has in addition: all icons (grey / white / red), allowed values per mode and scene, worker function of both ways, item number of the store.
**Not in the camera**: flash compensation, electronic level (no text, page or property) [R]. **Focus area** is no property: 15E91C(1, x, y) + 15EAB8(2, x, y), fields of 60 x 40 pixels [R]. **Grid** is a word with its own store (section 2).

### Switches of the main menu [E: official tile code 1391B0 run for each; R]
The menu keeps the chosen tile in word C09B8E28. Touch shooting 1A, face detection 19, HDR 65, AF lamp 0A, movie stabiliser 07 are switched at once with 15A7E0 + 15CA80; all other tiles open their page. A tile is grey when 1597EC(prop, -1) = 0.
Two small extras: switching touch shooting or face detection on calls 15E9B8 first; switching face detection off calls 15D7B0(1) (word C15535F8 = 2), otherwise the photo screen switches it on again after a touch focus. **19 and 07 are inverted: 0 = ON.**

## 6. The engine: tile.c, tile_data.h
| function | does | official model |
|---|---|---|
| tile_set(prop, v) | any plain setting of the list in tile_data.h; refuses values that are not in the list | 0700 0D00 0E00 1200 1400 1A00 1B00 1C00 1E00 3100 1800 1801 1100 |
| tile_step(prop, +1/-1) | next / previous value that is allowed now, order of the official page | arrows of 1C00, 1800, 3100 |
| tile_switch(prop, on) | 1A 19 65 0A 07, on = 1 for all | tiles of 0B00 / 0B01 |
| tile_focus(0..3) | single, continuous, manual, manual + peaking; keeps the AF lamp and record 9 ("the user chose the focus mode himself") | 0C00 |
| tile_format(0..6) | JPG normal, fine, super fine, RAW, the same three + RAW | 0F00 |
| tile_drive(0..3) | single, continuous, self timer 2 s, 10 s | 1000 |
| tile_white(0..5, kelvin index or -1) | white balance, colour temperature 2000..11500 K | 1500 |
| tile_iso_limit(1..7) | upper limit of ISO AUTO and its second number | 0701 |
| tile_grid(0..4) | grid lines | 2900 |
| tile_label(prop, 0 title / 1 value) | number of the official text (follows the language), 0 = own text needed | - |
| dial_step(prop, data, now), dial_tick(now), dial_flush() | F, S, EV with the command dial or a slider: camera follows every 100 ms, one flash write 400 ms after the last step | 12D0CC 12CEB4 12D50C, 132774 |

All return 1 = changed, 0 = was already so (nothing is written; the official pages write the flash again), -1 = not allowed now. Size: 3200 bytes in the lower part of the module, 16 bytes of variables. Addresses it needs besides those in build_xh.py: see SYM in tile_test.py.

## 7. Proof [E] (tile_test.py, all at once: run_all.sh; results o_tile_*.txt)
Same start state, once a finger on the official page, once the own call. Compared: interface side, camera side, packed words, the whole store block without its sum, 5 ranges of camera working bytes, AF lamp word, grid word, face word, records of the second store.
| group | runs equal | |
|---|---|---|
| ISO, white balance, metering, focus, format (all rows) | 30 | |
| drive, aspect, picture size, flash, review time, grid, colour (all rows) | 33 | |
| focus from every state back, AF lamp kept off / on | 10 | |
| bracketing arrows, ISO limit | 14 | |
| basic settings: histogram, language, sounds, sleep, power off, colour space, brightness | 16 | |
| switches of both menus, on and off again | 14 | |
| dial F, S, EV in P A S M: single, quick, to both ends | 28 | + 8 EV runs that differ only in the 4 store bytes: the own call stores, the official dial does not (slip in section 3) |
| shutter dial with flash, HDR, time lapse; rest on TIME | 19 | |
| 9 scenes, recording 2A 2B 2C, time lapse on / off, self timer in a scene | 18 | |
| 3 random chains of 16 settings each (P, M, P), compared after every step, blocked tiles included | 48 | |
| date stamp 1E on the date page 1801 (P, M; clock chip answered by the test) | 6 | |
| **together** | **236** | **0 differences** |

Blocked values: 192 tries in P and M, all refused, nothing changed. Numbers that do not exist or are out of range (group range): 38 tries, all refused, nothing changed.
**1597EC alone is no protection**: it says yes to every number for 14, 80, 67 (67 also outside the scene position), and for 16, 17, 1C during time lapse; brightness 80 = 40 is then really stored [E o_slots2.txt]. tile_set and dial_set check the list.
Two bytes change on every walk through the official menu, also without touching a setting: C14010C4 (-> 2) and C1401111 (-> 1). They belong to opening the menu, not to a setting [E]; an own page over the photo screen leaves them alone [I: not needed].
The tests found mistakes in the first version of tile.c, now corrected: aperture end one step too far, BULB from S, the missing 1/125 s limit with flash, and numbers that do not exist. So do not rebuild these functions from the table alone.
Older proof with all changed memory listed (prove1.py, o_prove_a/b/c.txt): what only the official run changes are page objects, animation words and, for the aspect, the picture rectangle (next section, step 6).

## 8. Recipe: how an own tile changes a setting
1. Work in the **user interface task** only (photo_msg, pages_tick, message function of an own page). The call itself writes memory and posts a job; the worker task does the rest. [R]
2. Show: value = get_prop 15728C(prop); text = tile_label; grey if 1597EC(prop, -1) = 0; a single value is grey if 1597EC(prop, value) = 0 (only for values of the list, see section 7).
3. Tap: tile_set / tile_step / tile_switch / the special function. Never set the same value again: every store job writes the flash, even without a change [E].
4. Redraw: the answer is event **3A** {prop, 1} (live way: **39**). On 3A read **all** tiles again, because one setting changes others (HDR changes up to ten). Two calls in a row without waiting are fine, the official pages do it (format 08 + 01, focus 0B + 0D) [E].
5. Dial or slider for F, S, EV: dial_step per step, dial_tick(now_ms()) in every pages_tick (gui_tick: user interface task, after every message and at least every 100 ms [R label.c]), dial_flush() when the page is left. Swallow event 200C1 then, or the photo screen changes the value a second time. EV of the photo screen works in P A S, F in A M, S in S M.
6. After **aspect 03**: open_page 14930C(CTX, 0) when going back to the photo screen, because its picture rectangle C15147D0.. is set by the enter function only [E]. Do the same after format 08 and size 02 = 0, which can change the aspect [I].
7. After event 38 (mode dial) read everything again: P A S M share most values, Auto, scenes and the template have their own.
8. Order rules: clear the self timer (27 = 0) before white balance bracketing; manual focus always through tile_focus; 64 = 2, 09 = 2, 1B, 22, 2D are written by the worker or the functions above, never by a tile.
9. While a photo is being written ([C14098A0] > 0) the flash write is refused; the value is in the block and goes out with the next one [E]. During a movie: do not set anything [U].

## 9. What stays official, and why
| what | pages, functions | why |
|---|---|---|
| format card, delete all | 1900, 1902 (147AB4), 1901 (147728) | pictures are lost |
| reset | 1802 (17A60C, action 17A428, job 43710) | all settings and the grid are lost, our own values do not know about it |
| connection, phone | 2200 (17C598), 1D00 phone connection, 1D01 firmware by phone | Wi-Fi and Bluetooth state machine; a page left at the wrong moment leaves the radio on [I] |
| firmware | 1F00, 2800 (18A018) | writes the program flash |
| date and time | 1801, 2600, 2A00 | these pages write the clock chip, with their own logic for the digits; not tried [U]. Only the date stamp 1E of 1801 is a plain setting |
| first start, template, start picture | 2500 2600 2700, 2300, 2400 | shown once or seldom, no gain |
| movie size 66 | 1700, 0B01 | the call is the same (15A7E0 + 15CA80), but it changes sensor mode and buffers of the video system; not tried here [U] |
Language 79: only 1 and 2; any other number goes back to 1 at the next start. All texts must be drawn again after it.
An own overview page should open these with 14930C(CTX, id), so that nothing is out of reach.

## 10. Every page, from the side of the data (drawing and touch: see notes/ui/menus and notes/ui/photo)
| pages | verdict |
|---|---|
| 0B00, 0B01 menus | own page: tiles with the current values, entries for the official pages |
| 0700, 0701, 0C00, 0D00, 0E00, 0F00, 1000, 1200, 1400, 1500, 1A00, 1B00, 1C00, 1E00, 2900, 3100 (16 choice pages) | own page or simply a tile: all values and calls are ready and proven. 1A00: our films already change the colours, keep one place for both |
| 1800, 1803 basic settings | own page for all rows except date/time and reset, which open the official pages |
| 1100, 2B00, 2C00, 2D00 time lapse | own page possible, second step: 15, 16, 17, 1C are proven or known, number, interval and delay are plain words (14EFE4, 14EFB4, 14EFCC); restyle until then |
| 1700 movie size | official, restyled (section 9) |
| 1801 | official for the clock; the official date on the photo (1E) can be a tile, proven |
| 1900 1901 1902 1802 2200 1F00 2800 2600 2A00 2500 2700 2300 2400 (13 pages) | official, restyled |
| 1D00 1D01 (phone), 1D02 1D03 (message boxes of the card), 2E00 2F00 3000 3200 (hints), 0800 (factory test), 0900 (empty) | official, seldom or never seen, no settings |
| 0000 photo, 2000 / 2100 / 0A01 movie, 0A00 playback | no settings pages; not treated here |
Sum of the 54 pages: **20 can be replaced now** (2 menus, 16 choice pages, 2 basic set-up pages), 4 more in a second step (time lapse), 15 stay official and are restyled, 15 are no settings pages.
Memory: 3.2 KB of the 16 KB for all calls and tables. With the skin of notes/ui/menus (4,048 bytes, restyles 34 pages at once) 7.1 KB, so about 8.9 KB stay for drawing own pages [I].
Way to put them in: one pointer in the page table per page (61BB10 + 4 * place, notes/ui/menus/report.md section 4), so pages can be replaced one after the other.

## 11. Corrections to the parallel reports (not changed there)
notes/ui/photo/report.md:
- Event 39 is the answer of the live way only (15A0AC, 15DD60; callback 15DD7C). 15CA80 and 15DB34 both answer with 3A (callback 15DD4C). [R, E]
- Dial +1 makes EV darker (-0.3), not brighter; S and F are right there. [E, R]
- The aperture range C1514780 .. C1514782: the second number is one behind the last index. [R, E]

notes/ui/menus/report.md:
- Place 46 (object C09CEB94) has the id **2A00**, not 2600: .data has 2A00 and 14DDAC opens it with open_page(CTX, 2A00). [R]
- 1D02 is a message box of the card, not a remote control page: 128DE0 opens it with [C09BB248] = 2 when the card is full. Its other cases were not read. [R, U]

## 12. Unknown
- tile.c is not built into the module yet: all tests ran on the official program alone, without our module and its hooks. The module changes the last lines of every setting job (hook 4475C, save_job in label.c: the same two calls) [R]; to be tested together.
- Everything on the real camera: time of a job (the pages wait for event 3A anyway), how often the flash block may be written, behaviour while a movie is recorded or a photo is written.
- Whether the official program stores a quickly dialled EV later. Setting the clock (1801) was not tried.
- Meaning of the properties 6C 6D 6F 71 72 81 82 (no page uses them). Movie size 66 was not changed by an own call.
- Time lapse number, interval and delay: only in RAM, so back to 99 / 1 s / 0 after switching on [I].

## 13. Files
settings.md, settings.json, tile.c, tile_data.h, make_table.py (makes the table and tile_data.h), tile_test.py, run_all.sh, start1.py, slots1.py, slots2.py, menu1.py, jobs1.py, uses.py, pr.py (emulator), caps1.py, block1.py, block2.py, working.py, recs2.py, choice1..3.py, photo1..3.py, prove1.py; results o_*.txt, out_*.json.

<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/xh/roll/report.md -->

# Film roll mode without its screens

Marks: [E] ran in the emulator, [R] read in the disassembly, [I] inferred, [U] unknown. Two simulators: the user interface alone (t_gui, t_ways) and the whole camera without user interface (t_cam); both with the flashed file 3.2-f2.
Working prototype: `notes/xh/roll/fw4/roll.c` (2.9 KB of code, 16 bytes of variables). Nothing here has run on the real camera, and the two halves (keys and photos) were never run in one simulation.

## 0. Short answer
**Yes.** Three program words lock the photo screen, three places the module already owns count the photos, three free words of the settings store keep the roll.
1. Everything the user does on the photo screen goes through ONE function, 132D9C(page, message). Our function in front of it swallows playback, REC, menu swipe, looks swipe, all taps, the magnifier timer and the video position of the dial. 43 event sequences: without a roll exactly the official behaviour, with a roll none leaves the screen [E].
2. A photo counts where its file is closed: 121EB4 (`file_closed` in clip.c). Single, three in a row, burst, RAW+JPEG, RAW only, 50 MP: right count [E]. Card not usable: not counted [E].
3. Auto playback has TWO switches, the setting 6E (screen side) and the byte C1401134 (camera side). Both must say 0 during a roll (section 3).
4. Settings numbers 5D, 5F, 61 are free (three words). Two flash writes per roll, none per photo [E]; switching off saves the state by itself [E].
5. The shutter is refused by swallowing 10032 and its 10033; half press goes on working [E]. Lever = first click of the command dial, or REC, or finger pulled down: all three work [E].

## 1. Words to change
| word | old | new | task | what |
|---|---|---|---|---|
| **132D9C** | E92D44F0 | B page_v | user interface | first word of the photo screen's message function -> roll_event(page, msg); 1 = swallowed. Goes on at 132DA0 |
| **12E260** | EB00A409 | BL review_v | user interface | `get_prop(6E)` after a photo: answers 0 during a roll |
| **14930C** | E92D40F0 | B goto_v | user interface | net: "open page r1"; ten page numbers become 0 during a roll. Goes on at 149310 |
| 121EB4 | (module's) | file_closed: first line `roll_closed(ok)` | save task | count, list file |
| 11DA14 | (module's) | exposure: `roll_exposed()` | photo task | READY -> EXPOSED |
| 7D668 | (module's) | before_shot: first line `roll_quiet()` | worker task | review byte C1401134 = 0 |
The first three are not used by entry.c, look.c, stamp.c. Veneers: end of roll.c (all registers given back as the module does everywhere).

**Do not use the data word C09B849C (= C09B8088+414) instead of 132D9C.** It is the only pointer to the function [E, search of the whole program], but it lies in .data, which is unpacked again from the flash when the camera goes to sleep (boot_safety.md section 5), while changed program words stay. After switching off and on the lock would be gone. The same is true for the pointers +41C, +420, +424 in the design of the screens part: gui_tick has to compare them and set them again after every wake-up.

## 2. Ways out of the photo screen
Message: number at msg[2], data at *(u32*)(((u32*)msg[3])[1]). Right column: all [E] (`t_gui.py`, `t_ways.py`).
| message | official | during a roll |
|---|---|---|
| 10050 PLAYBACK | request A00 in C151475C, live view off; page A00 when event 2 comes with data 1 [E] | swallow, hint LOCKED |
| 10041 REC short, 10042 REC held | movie page 2000 at once [E] | swallow; 10041 = lever, 10042 = question "end the roll?" |
| 400D9 swipe right | menu page B00 at once [E] | swallow all of 400D0..400DB |
| 400D8 swipe left | live view off, request 1A00 (Auto, P, A) or 1E00 (scene) [E], 2300 (template) [R] | same |
| 400D0/D1 tap | focus point [E]; touch shutter, shutter sign, LIVE/DATE labels [R] | same (label.c `tapped` is not reached) |
| 400D2 double tap, 400D6 flick up, 400D7 flick down | nothing of their own; the release behind them works as a tap (focus) [E] | 400D2 = question, 400D7 = lever |
| 62 with data 2C0 (focus ring turned [I]) | magnifier page 2E00 [E], 2F00, 3200 [R] | swallow; every other data must pass (3, 5 photo, D self-timer, 44D) |
| 200C0, 29, 3D with the dial on video | page 2100 at once [E] | swallow only if slot_now() == 5. E and F open nothing [E]; held back in the prototype only as a precaution |
| 10030, 10031 half press; 10054 Q; internal 1..3E; 10070/71 card; 10080, 10090, 100A0, 100A1 plugs [I] | - | pass, same as official |
- Phone pages: only through the menu [R], so closed with it.
- Set-up page by flick down without a roll: swallow the 400D1 behind it too, or it sets a focus point.
- With 400D1 call **14B544()** (empties the touch history), otherwise an old swipe is acted on when the roll is over [E: history 0].
- Two side branches at the start of 132D9C: word C151475C+5C set = self-timer counts down -> 13234C; word +58 set (meaning U) -> 132AA8. Both lie behind our hook. Self-timer during a roll: the photo starts after the last second, pressing again stops it, as officially [E].
- Net 14930C(C09BBF58, page): A00, B00, 1A00, 1E00, 2000, 2100, 2300, 2E00, 2F00, 3200 -> 0. Any other number is allowed (dialogs, USB, our own 4000/4001). [E for A00, B00, 2000, 2100, 1D02]. It holds even if a request was already in the word: event 2 opens A00 / 1A00 officially, nothing during a roll [E].
- Not covered by the net: 149CA8 (connection pages), 14977C (back), 14DDC8 (start picture) set the page themselves [R]. The user cannot start them from the photo screen [I].
- **Hole**: after a battery change the module comes with the first half press. Until then playback and menu are open. After ordinary switching off and on the lock is there at once [I from boot_safety.md: program words and module stay, the settings words are read again].

## 3. Review after the photo (property 6E)
| who | what it does | during a roll |
|---|---|---|
| screen side, 12E070 case 1, 12E25C..12E264 | 6E = 0: straight back (12ADB0); not 0: photo stays | hook 12E260 [E: setting 2: official "photo stays", roll "back to live view", setting still 2] |
| camera side, byte **C1401134** = seconds (converter 41570, table 52A5E2: 0 1 2 3 4 6), read at 18 places, for example 961B4, 96C2C, 97A20 | not 0: does not start the live view again after the photo | 0 in before_shot [E: byte 3 without that line: no live view within 5 s; with it: back after 1407 ms, the same as with byte 0] |
| 11FDB0 shows the picture (call 11FEB0) | review picture on the picture plane | screens part |
The camera simulation has no user interface: whether the screen side alone would fetch the live view back is [U]. So set both.
The byte is only the unpacked copy. At the end write seconds[get_prop(6E)] back (`review_back`) [R of our code]. A start or a change of the dial fills it again [I], so set it before every photo, not once.
Properties 7D and 7C are switched off together with 6E by the official program only for time lapse (12DCA0, restored at 12DEF0) [R].

## 4. Counting
Save task, right after the official close; r0 == 1 = stored. Name C14093F0 = 8 + 3 characters, folder C14038D4 = 8 characters ("604YICAM") [E]. Clock set: P, month (December = C), day, number: "PC230001JPG" [E]; clock not set: "P0000001JPG" [E].
Identity = folder number << 16 | last four digits; the same as the last one = second file of RAW+JPEG. The day is not needed: a new number is the highest one in the folder + 1 [R DCF3C].
| case | result |
|---|---|
| single, with and without Live Photo; three in a row with winding | 1, 3 [E] |
| RAW + JPEG | DNG is closed first, then JPG: counted once, listed as .JPG [E] |
| RAW only; 50 MP (size code 10h) | 1 [E] |
| burst | 7 exposures, 7 counted [E]. A burst ignores lever and end of the roll -> not allowed at START |
| photo pressed through while the module is just being loaded | counted: the loader runs in the worker task before the photo job [E] |
| card not usable (C14010D0 != 1) | close reports 0: not counted, EXPOSED goes back to READY [E]. The official program takes this photo although it cannot store it (12E518) [R] -> better refuse 10032 with a hint |
| card full (C1424AF0+C == 0) | the official program refuses the press itself, state stays READY [E] |
| more photos than the roll holds | stay ordinary photos, not counted [R of our code] |
| self-timer | photo starts during a roll [E t_ways]; exposure and save way are those of a single photo [E in notes/f3/after]; not run in one piece |
| **HDR scene, panorama** | written by F9EC0, never pass 121EB4 [R] -> not allowed at START; time lapse neither |
In the simulator every press starts a new folder (604, 605, ..): the test card does that, also without our code (seen by the reader "files", too).

## 5. What must stay the same
Menu, looks page, taps and phone pages are closed, so only the **mode dial** is left: size (2), aspect (3), quality (1), format (8), drive (64) are stored per dial position.
Simplest and like the X half ("exposure mode" is chosen at START): keep the position of START, refuse the shutter in every other one (hint DIAL_MOVED) [E]. Position: **40A28()** = 0 Auto, 1 P, 2 A, 3 S, 4 M, 5 video, 6 scene, 7 template.
Look (5B, C1411088) and date (5C, C141108C) are one word for all positions. The hidden ways to change them, 154C54 (phone) and 43710 (settings reset), need pages that are closed.
START only if: 40A28() <= 4, not HDR, get_prop(15) != 1 (time lapse), get_prop(64) != 1 (burst), panorama() == 0, net_active() == 0, C14010D0 == 1. Better also: C1424AFC (pictures left) >= size of the roll.
Free during a roll, as on the X half: aperture/shutter/EV by the dial, Q, focus by half press.

## 6. Memory of the roll
### Settings words
| number | word | store item | place in the block C1E00000 | use |
|---|---|---|---|---|
| **5D** | C1411090 | 82000020 | +240 | 'R'<<24, size<<16, taken<<8, dial<<4, lever 8, state 0..3 |
| **5F** | C1411098 | 83000003 | +24C | number of the roll |
| **61** | C14110A0 | 83000005 | +254 | folder<<16, number of the photo counted last |
- Proof for these three: no pointer, no load/store with a computed address, no constant given to a property function, item number nowhere else [E `prop_free.py`]; set, commit, second start, settings reset 43710, change of the colour mode: value stays [E `notes/f3/switch/store4.py 5D/5F/61`]; 162 official setting jobs neither read nor write them (79, 7A stop early: no wireless chip here) [E `prop_jobs.py`].
- In the static search also clean: 11, 23, 24, 29, 2F, 30, 32..3C, 3F, 41..48, 4A..50, 53..58. 53..58 passed the job test, too. **Leave alone**: 1F, 20, 25, 2E, 31, 3E, 40, 49, 59, 5E, 60 (hits), 62, 63, 70, 7B (another table points at them).
- Write: change the word, store_item(1, item) = A8D08 (memory only), store_commit() = 2F8A0 (flash).
- START, end and cancel: file_job(keep_job) = 26C8C, runs in the camera's worker 26A64, commits. Per photo: only store_item. Whole camera, two rolls with 2 and 1 photos: 4 flash writes, none for a photo [E scene start].
- Switching off (DCCC -> 20AE0 -> 20B2C) commits: the block had all three words, no errors [E scene `off flash=1`, only the flash chip replaced; without `flash=1` the missing chip gives one error report].
- Settings reset keeps the words; only the full wipe 2F910 clears them = no roll.
### Number of the roll
Seconds of the start: **109F50()**, no argument (56 official callers). **Not 109EE8**: it wants the address of 12 free bytes in r0 and writes the time there (my first version had this mistake; a stand-in in the test had hidden it).
If the card already has a list with this number (clock not set or set back), take the next free one; otherwise roll_catch_up would count the photos of the old roll. [E scene start: clock stands still, the second roll gets number + 1; only clock chip and flash chip are replaced]
### List file on the card
`\ROLLS\Rxxxxxxx.TXT` (lower 28 bits of word 5F as 7 hex digits), 32 bytes a photo: `604YICAM\PC230012.JPG 12/36   \r\n`. It is what playback, the phone page and the contact sheet need.
- Save task, right behind the photo's close: file_open(h, path, 3), api_write, file_close; if the file is not there (first photo, other card): 290D0(path, data, 32), which also makes the folder [E].
- Battery taken out: the count since the last commit is lost, but `roll_catch_up` (at the end of installing) takes size / 32 of the file if that is more [E scene lost: word said 1, list 3 -> 3].
- Other card or formatted card: counting goes on, a new list starts there with the later numbers [I]. If the next photo there has exactly the folder and number of the last counted one, it is not counted (very rare).

## 7. Shutter and lever
- Refusing: swallow 10032 **and** the 10033 that belongs to it. Half press before and its release behind it pass: both jobs (7D09C, 7D0FC) are sent [E in all refused states].
- Touch shutter, shutter sign, tap focus: gone with the touches [E]. The other callers of the shot (12E4EC: 12E7EC, 12E8D4, 12F3B8, 12FF8C; 12CE20: 12DE30, 132310) all start below 132D9C [R].
- Do **not** use the official key lock C09C1C64: it kills the half press as well [R].
- Lever: 200C1 in state EXPOSED (first click winds and is swallowed, later clicks pass) [E]; 10041 [E]; 400D7 [E]. The screens part has chosen the dial: fits.
- Between press and exposure (focusing) the state is still READY: a second quick press can give a second photo [I]. It would be counted correctly.

## 8. State machine (word 5D, bits 0..1; every change between dis_dsp and ena_dsp)
```
OFF      -- START, conditions of section 5 -->  READY      words set; job: number of the roll, commit
READY    -- exposure begins (lever on) ------>  EXPOSED
EXPOSED  -- dial / REC / pulled down -------->  READY
EXPOSED  -- close reports an error ---------->  READY      not counted
READY/EXPOSED -- file closed, taken + 1 == size -->  FULL  shutter refused, hint FINISHED
FULL     -- user has seen "finished" -------->  OFF        roll_end(): word 0, review byte back, touch history empty, commit
READY/EXPOSED -- double tap or REC held, then "yes" -->  OFF   roll_end(); cancelled: photos and list stay, the roll cannot be resumed
any -- press in a wrong dial position ------->  same       refused, hint DIAL_MOVED
```
The question is no state of its own; it is forgotten when the camera is switched off. The screens read `roll_hint` (WIND 1, FINISHED 2, LOCKED 3, DIAL_MOVED 4, ASK_END 5) and `roll_hint_time`.
A photo is counted in the save task: it only changes the word; drawing and page 4001 come from gui_tick.
Not written yet: the "yes" of the question, a last line in the list ("END", "CANCELLED"), the check of the pictures left at START, refusing a press without a usable card.

## 9. Putting it into the module
1. roll.c as it is; symbols: photo_page_2=132DA0, open_page_2=149310, history_clear=14B544, whole_file=290D0, clock_now=109F50 (get_prop, slot_now, store_*, file_job exist).
2. entry.c begin(): last line roll_install(). clip.c: the three calls of section 1 (`mkfw.py` shows the exact places). In file_closed it must stand before the test for alive().
3. Never call file functions or 2F8A0 from the user interface task: they wait.
4. fw5/ was not looked at. Check that nobody else there uses the three words or the properties 5D, 5F, 61 (screens/report.md also says "free: 5D and up").

## 10. Time and memory
- Per photo in the save task, behind the photo: 5 ms for the line, 51 ms for the first one with its folder (simulated card, 25 MB/s) [E]; real card [U]. Exposure and return of the live view unchanged in the simulator (1407 ms) [E].
- Code 2868 bytes, variables 16 bytes. File with the prototype 135,236 of 147,456 bytes. **The module's variables are nearly full: 3856 of 4096 bytes** in this build.

## 11. Dangers
- roll_event runs for every message. A mistake there and the camera does not react; a stored roll would bring the lock back after a battery change at the first half press. Way out that always works: battery out, card without M1PLUS.BIN. Any odd value in word 5D must mean OFF.
- The way to end the roll must work in every state, also without a card.
- Dial on video: the camera's settings are already those of the video position although the screen stays; picture and live view then are untested.
- Words of .data changed by the screens part are official again after every switching off.
- Two tasks and the user interface change word 5D: only between dis_dsp and ena_dsp.
- USB plugged in during a roll: official pages open; what comes after unplugging was not followed.

## 12. Only the real camera shows
Real order and repeats of keys, clicks and touches; whether the live view comes back normally with the review byte 0; time for the line on a real card; dial to video and back during a roll; switching off and on, and battery change, in the middle of a roll; starting the camera with the playback key; USB cable during a roll.

## 13. Files and how to run
`export PYTHONUTF8=1`, in the project folder: `python -B notes/xh/roll/rollmod.py` (size); `... rollmod.py run notes/xh/roll/t_gui.py`; `... run notes/xh/roll/t_ways.py`; `... run notes/xh/roll/t_cam.py start|single|three|raw|rawonly|burst|end|pulled|quick|lost|off [flash=1] [live=1] [review=3] [taken=35] [code=0x10]`; `python notes/xh/roll/sweep.py`, `prop_free.py`; results in `out/`. After a change of the sources let one GUI test finish before starting another (both write the same cache).
Last results, all with the final prototype: "all ok" (scene off with `flash=1`, see section 6).
Base: fw4/ and tools/build_next.py.

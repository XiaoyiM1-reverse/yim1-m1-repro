<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/pb_touch.md -->

# Playback: the finger (touch panel -> page 0xA00), firmware 3.2-cn, C59Y1

Offline work only: listing and emulator, no camera connected, nothing flashed. Addresses are hexadecimal.
Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
Speeds and event rates depend on how often the panel reports. That rate is set inside the panel and is **not in the firmware [U]**; every [E] result with a time
was run with an assumed 8, 10 or 16 ms per report.

## 0. Short answers
1. The finger position is in RAM the whole time it is on the glass, at every panel report and without any threshold: **C1469C4E = x, C1469C50 = y** (s16, screen
   pixels 0..719 / 0..479, **-1 = lifted**), C1469C5A = number of fingers. [E]
2. The official "finger moves" message (400D3) is useless for following: it is sent only if the finger moved **more than 10 px between two reports** (more than 5 px
   after a first one). A slow drag of 300 px in one second produces none. [E]
3. The unzoomed playback page ignores 400D3 anyway (184F70). It acts at the release only, and only if the finger was still fast in the **last report interval
   (more than 10 px)**. That is why the picture "only jumps". [E]
4. New code gets everything with **four one-word patches** (all `bl` to official functions): EDC1C (every report, touch task), 183FCC (finger down), 183FC4 (release),
   184F30 (timer of "finger held"). A C prototype ran through the real driver, touch task, message queue and page code: slow drags, fast swipes, going back, second
   finger, key during the drag. Tap, double tap, long press, vertical flick, pinch, zoomed drag, grid and info view gave the **same log as the official code**. [E]
5. The official slide (job 58048) can start at any offset and can also run back, so it can do the snap after the release. [E]

## 1. From the panel to the page

| Step | Address | What | Mark |
|---|---|---|---|
| Interrupt 0x12 | ISR 323890 | sets bit 8 in flag [C1469AF0], nothing else. No polling | R |
| Driver task | 323698, **priority 9**, stack 10000 | reads 18 bytes from register 0, I2C address 1 (7 bit), bus 1 (322C44 -> 322B60); after an error it resets the panel (line 907) and starts again | E, R |
| Report format | parser 322C7C.. | 6 bytes per finger, 3 fingers sent, **2 used**: `id<<3 \| state` (1 down, 2 move, 3 up), x>>4, y>>4, `(x&15)<<4 \| (y&15)`, 2 more bytes. Looks like a Novatek NT1100x [I] | E |
| Recogniser | 322D88, 323424 -> 32321C | code per report into a ring of 10 x 16 bytes at C1469A4C, then flag [C1469AF4] bit 8 | E, R |
| Touch task | EDB8C, **priority 15**, stack 0x800 (408 bytes used [E]) | takes one report from the ring (ED0D4), turns the code into a gesture (ED57C), queues it (ED9F4), sends **one** message per turn (ED8B0 -> 253B4). Waits for the flag; after a flick or tap it sleeps 20 ms instead (ED6D4) | E |
| GUI queue | [C14E1248], 200 messages of 0x98 bytes | {u32 event, s32 count, s16 x, y, x2, y2} | E |
| GUI task | 25268, priority 20, stack 0x3400 | 14E3BC -> 14DF64, 14DD6C -> dispatcher 1499CC -> page handler `[page+414]` (`blx r2` at 149C3C) | R |

x goes right, y goes down, no scaling (720x480 set at 20458). [E]
Event id 80000F00 is special: the GUI task calls the function stored at message+94 with r0 = data (252F0). `254E8(func, data, len)` sends it; data and len must not be 0. [R, E]

### What a page receives
r0 = page object, r1 = message: `[r1+8]` = event, `[[r1+0xC]+4]` -> {s32 count, s16 x, y, x2, y2}. Official parser: 14B6A0(r0 = [r1+0xC], r1 = 16-byte buffer), missing
points are -1. [E]

| Event | Meaning | When | While the finger is down? |
|---|---|---|---|
| 400D0 | press | first report | once |
| **400D3** | moved, x y | movement since the **previous report** > 10 px in x or y, then > 5 px as long as it goes on | every such report |
| 400D5 | held | 300 ms without a 400D3 (a slow drag counts as "held") | once |
| 400DA / 400DB | two fingers closer / apart | squared distance changed by more than 25 since the previous report | every such report |
| 400D8 / 400D9 | flick left / right | at the release: movement between the **last two reports** > 10 px, larger in x | no |
| 400D6 / 400D7 | flick up / down | same, larger (or equal) in y | no |
| 400D2 | double tap | second tap: gap up to 500 ms, within 100 px, presses up to about 250 ms, no 400D3 in between | no |
| 400D1 | release | with the release; **20 ms later if a flick or double tap was sent first** | no |

All rows [E] (`thresholds.py`), the 250 ms [R]. A single tap is just 400D0 + 400D1. 400D4 is never sent. [R]
**The x, y in 400D1 are wrong after a slow drag** (example: finger lifted at 200, message says 350), because the buffer behind it stops after 20 reports. [E]

Constants in .data, read again in every turn of the touch task (ED2D8): C09B56E4 = flick 10 px | drag 10 px << 16; +4 = 300 ms; +C = 250 ms; +10, +12 = 100 px;
+14 = 500 ms; C09B56DC = base of the drag threshold (halved during a drag, ED3BC); C09B56E0 = 7FF, enabled gestures. Nobody else writes them. [R, E]

### The gesture history
Before the page sees a message, 149564 stores 400D0, D1, D2, D5 and the flicks in a list (count C142459C, up to 32 entries). 400D3/DA/DB are not stored. A horizontal
flick is stored only if it is more than **50 px** away from the press, a vertical one more than 10 px. 14B544 empties the list, 14B5B4 takes the last entry. [R, E]

## 2. What the playback page does with it (handler 184AE4, state PB = C144B784)

- **Gate:** while [PB+A8] = 1 (picture loading) every event except 0x1E is dropped at 184AF4..184B08. [E]
- 400D0 -> 184BAC -> 183F40 -> **183FCC** `bl 183B6C`: stores x, y in PB+12 / PB+14, looks for a button. If the press is inside x 0..719, **y 80..399** it empties the
  history (183F14), i.e. taps on the picture itself do nothing for a photo. The rows above and below hold the five buttons. [E]
- 400D3 -> 184F58: only if zoom [PB+8] > 100 and view [PB+1C8] is 0 or 4..7 -> 180A70. Otherwise ignored: **184F70** `bls 1850AC`. [E]
- 400D5 -> timer message 0x62 (data 0x67) after 500 ms -> **184F30** `bl 184418`: shows info and buttons if the finger is still down. [E]
- 400D6..D9 themselves do nothing in the page, they only sit in the history. [E]
- 400D1 -> **183FC4** `blne 183698`: works through the history. Flick left -> 183080(0) -> 18312C -> **next 17FFE4**; flick right -> 183080(1) -> 183120 -> **previous 17FEA8**;
  double tap -> zoom 15FC54; flick up / down -> 183240 / 183378, which act **in the thumbnail view only**. Swipe conditions in 183080: zoom <= 100, view 0 or 1, no menu,
  more than one picture. [E]
- There is no slide up or down for "delete" or "grid" in the single view. The dial changes the view. [E, R]

**Between swipe and new picture:** index changed, busy flag on, file type job (waits), job 79764 loads and decodes into a hidden buffer (6F8F300), job 575D8 copies the
shown picture (7383B00), callback 18302C -> 182FBC -> job 58048 -> 4 steps of 16 ms, callback 182F28 clears the busy flag. The old picture stands still during all of the
loading. [E, times in pb_wait.md]

**An official fault:** the press is removed from the history (183F14), so the 50 px test compares with x = 0. A swipe to the left that **ends at x <= 50 is ignored**. [E]

### Zoomed view
400D3 -> 180A70 handles **every second** message (toggle byte C15579C6), dx, dy = last handled position minus the new one, job 7B6A4 {callback 18090C, dx, dy} on the worker task. It
scales a new part of the full picture (pb_layers.md). So at most half the report rate, and only for fast movement. [E]
Below about 10 px per report the zoomed picture does not move at all, and the **release is then taken as a tap: the zoom ends and the whole picture is loaded again**. [E]

## 3. Where new code gets the finger

| Need | Take it here | Registers, task |
|---|---|---|
| finger down at x0, y0 | **183FCC** | GUI task. r0 = page, r1 = message. After 183B6C: x0 = s16 [PB+12], y0 = s16 [PB+14] |
| finger now at x, y | **EDC1C**, once per report | touch task. r0 = sample: s16 [0] x, [1] y, [2] code, **[9] fingers**; x = -1 when lifted. r0-r3, ip, lr free, r4-r11 must survive (normal C function) |
| same without a patch | read C1469C4E / C1469C50 / C1469C5A | any task, for a loop that runs once per display frame |
| released | EDC1C with x < 0 (at once), or **183FC4** (up to 20 ms later) | GUI: r0 = page, r1 = message, r2 = PB; condition NE, `pop {r0,pc}` follows |
| speed | own list of (time, x): 191BF0 = time in ms, no arguments, r0 = result | do not use the coordinates of 400D1 |

"Single picture, not zoomed": `[[C09BBF58+184]] == A00, [PB+1C4] == 0, [PB+1C8] == 0, [PB+1CC] == -1, u16 [PB+8] <= 100, [PB+A8] != 1, [PB+B4] != 1, [PB+1B8] > 1`, and y0 in 80..399.
View 1 is the info view with a small picture: leave it out. [E, R]

### Recommended flow (prototype: tmp_pb_touch/finger.c, 1424 bytes, 96 bytes RAM)
1. `finger_press` calls 183B6C, checks the conditions, remembers x0, y0, state ARMED.
2. `finger_tap` (touch task) stores the newest x, y and, if no own message is waiting, sends one with 254E8. Then it calls ECEBC. **Never more than one own message is in the
   queue**, so a slow drawing routine skips positions instead of lagging behind (tried with 40 ms per picture). [E]
3. `gui_move` (GUI task) draws at the newest position. The picture starts to move after 12 px, if x moved more than y; the 12 px are subtracted so that nothing jumps.
   More vertical than horizontal: state OFF, the official code continues undisturbed.
4. Lifted: next or previous if the picture is more than 240 px out or faster than 300 px/s in that direction, otherwise back. The limits are a proposal.
5. `finger_release`: if the picture had moved, call **14B544 first, then 183698**. The official release then finds an empty history, resets its fields and does nothing else. [E]
6. `finger_timer`: drop the timer message with data 0x67 while the picture moves, otherwise the info display appears in the middle of a slow drag. [E]
7. Second finger: glide back, then the official pinch zoom goes on. Page changed by a key: forget the drag, draw nothing. [E]

### Patch words
| Address | Official | New |
|---|---|---|
| 0EDC1C | EBFFFCA6 bl ECEBC | bl finger_tap |
| 183FCC | EBFFFEE6 bl 183B6C | bl finger_press |
| 183FC4 | 1BFFFDB3 blne 183698 | **blne** finger_release |
| 184F30 | EBFFFD38 bl 184418 | bl finger_timer (r0 = message; `[[[r0+C]+4]]` = 0x67) |
| 183120 | EBFFF360 bl 17FEA8 | optional: bl own "previous" (r0 = 182EC4) |
| 18312C | 0BFFF3AC bleq 17FFE4 | optional: bleq own "next" |

The last two catch a flick so short that the picture never began to move, otherwise it takes the slow official way. Each of these six words is the only caller of its
target, and no jump from elsewhere lands on them except the ordinary branch 183F60 -> 183FCC. [R]
If events are needed while a picture is loading: the page's message pointer **C09CCC04** (.data, 00184AE4, the only reference) receives every event before the gate. [R]

### Drawing (other part, only what the finger needs)
- `5782C(&{s16 x, 0}, 0)` paints old and new picture side by side. Direction byte C09B2C46: 2 = next, x = how far the old one has gone left; 3 = previous, x = 720 minus how far it has gone right. [E]
- pb_layers.md has the better way: one register per frame (30190084 = x << 10) over a strip previous | current | next: x = 720 - offset.
- Snap with the official slide, job 58048 {callback, u16 distance, s16 x, s16 0, u8 move, u8 0, u16 steps}: finger at -288 on to next: paint 2, move 2, x 288, distance 432;
  finger at -88 back: paint 2, **move 3**, x 88, distance 88; finger at +288 on to previous: paint 3, move 3, x 432, distance 432; back from +88: paint 3, move 2, x 632, distance 88. [E, `snap.py`]
- After the snap the page state must be brought up to date: PB+1B4 (index), PB+1BC (file type, 15F174), then 182EC4 redraws info and buttons. [R]
- Loading in the background must **not** set PB+A8, otherwise the next press is lost at the gate. [E]

## 4. Leave alone
- Recogniser and its codes; the messages 400D0 and 400D1 must still reach 183B6C and 183698 (they reset PB+12..1C and the buttons).
- Tap on a button row, double tap (needs 400D0 and 400D2 in order), long press, pinch, zoomed drag, thumbnail and info view: all pass unchanged as long as the state is OFF or ARMED. [E]
- 14B6A0, 14B544, 254E8, 126D9C are used by many others: call, do not patch.

## 5. Optional extra: zoomed picture follows slow fingers
Two data words, no code: C09B56DC 0000000A -> **00000003** and C09B56E4 000A000A -> **0003000A**. In the emulator the zoomed picture then moves at 200..1000 px/s and the zoom is no longer
lost, double tap still works with up to 3 px of tremble per report (official: more than 4). [E, `lowthr.py`] It changes the drag threshold on **all** pages (400D3 is also used
at 13543C and 177FA4), effect there [U]. Not needed for the swipe.

## 6. Not established
- Reports per second of the real panel. To measure: count calls of finger_tap between press and lift in a test build and show the number.
- Real drawing time per frame; whether the display is updated in step with the finger or tears.
- Whether the real panel trembles enough to matter for the 12 px start and the 300 px/s limit. Both should be easy to change.
- Everything here ran in an emulator without real task switching. The shared variables are single words written by one side; `pending` is written by both tasks. If a position is
  lost there, the next report repairs it; a lost "lifted" is caught by finger_release.

## 7. Scripts (notes/tmp_pb_touch/, run from the work directory with PYTHONUTF8=1)
| Script | Shows |
|---|---|
| touchsim.py [ms] | raw reports through the real driver and touch task, messages with time |
| thresholds.py, lastpos.py | all limits; RAM words with the newest position |
| pagesim.py, edge.py | events through the real page handler; swipe that ends at x <= 50 |
| finger.c, finger_test.py [report ms] [draw ms] | prototype through the whole chain, comparison with the official log |
| snap.py, misc.py | official slide with start offset; 5782C; I2C access |
| zoomdrag.py, lowthr.py, stack.py | finger speed against result; lower threshold; stack of the touch task |

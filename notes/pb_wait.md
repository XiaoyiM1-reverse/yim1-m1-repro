<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/pb_wait.md -->

# Playback: fixed waits, animations, mode changes (firmware 3.2-cn, C59Y1)

Offline work only: listing, call walks, emulation of single functions with a virtual millisecond clock. No camera, no card, nothing flashed.
Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
Real times on the camera are unknown. Counts are given; "time = count x period" is spelled out where a period is needed.

## 0. Short answers

1. **Fixed waits are not why playback is slow.** The job that shows a JPEG (0x796E0) contains no delay and no display-sync wait at all. [E]
   What it waits for is the card, the JPEG hardware and the scaler. The big costs are in pb_show.md (whole file) and pb_list.md (rescan).
2. The only fixed time per swipe is the **slide animation: 4 steps x 16 ms = 64 ms**, plus one display sync and one 1.38 MB copy. [E]
   It runs after the picture is decoded, so it is added to the loading time.
3. While a picture loads, the playback page **throws away every key and touch event** (busy flag 0xC144B784+0xA8). [E] They are not queued.
   This makes a slow load feel worse: a second swipe, PLAYBACK or a half-pressed shutter during loading does nothing.
4. PLAYBACK key to first picture: no fixed delay on the normal path. Everything is done **one after the other**: stop live view, count the
   files (rescan), read the file type, draw the page, load the picture. [E for the order]
5. Live view stop powers nothing down and moves nothing: no sensor power-off, no message to the key/power controller. [E, R]
6. Worth patching here: the slide (64 ms -> 32 ms with one word, or none at all with 6 words + 3 new words). Everything else stays.

## 1. Services

µITRON 4 style kernel. **Tick = 1 ms** [E: 0x4074 loads the timer with clock/1000; handler 0x4DB8 -> 0x41C8 adds 1 to 0xC15CA5B4].

| Address | Call | Arguments |
|---|---|---|
| 0x1967EC (veneer 0x10EEEC) | dly_tsk | r0 = ms |
| 0x1957EC / 0x195908 / 0x1959B4 / 0x195B78 | set_flg / clr_flg / twai_flg / ref_flg | id; pattern (clr: AND mask); mode (1 = OR, 0x20 = clear); r3 = &result; [sp] = timeout ms, -1 = forever, 0 = poll |
| 0x195670 | create flag | packet |
| 0x198ECC / 0x198D44 / 0x19905C / 0x198B9C | twai_sem / sig_sem / ref_sem / create | id, **r1 = count, r2 = timeout** |
| 0x1999A4 / 0x199874 / 0x199AF8 / 0x1996FC | receive / send / ref / create mailbox | id, &msg, timeout |
| 0x2EAC / 0x197480 / 0x3690 / 0x34E0 | create task / activate / ref_tsk / change priority | small number = high priority |
| 0x196704 | get system time | |
| 0x1969D0 | create cyclic handler, period ms at packet+0xC | users: 1 ms 0xEF2BC, 2 ms 0x2F5BC8, 5 ms 0xEF384 (empty), 40 ms 0x1734C, 500 ms 0xEF380 |
| 0x196E78 / 0x19701C / 0x197134 / 0x196F54 | alarm create / start / stop / delete | |
| 0x26C8C | run a function on the **worker task**, do not wait | func, data, len |
| 0x26CF0 | same, wait for the result; timeout in 0xC09B0CAC (2000 ms; count and file-type calls set 5000 ms at 0x7573C) | |
| 0x14DEFC | **GUI message, optionally delayed** | r0 = event, r1 = delay ms, r2 = data, r3 = length. Event 0x62 = timer event |
| 0x2632C | delayed-message store, 32 slots at 0xC14120D8. Served by 0x25580, which sleeps exactly until the next deadline | |
| 0x39284 | wait for a display sync (flag at 0x30192000 bit 28: set, then clear), polled every 1 ms, at most 2 x 500 ms | average 10-12 ms at 60 Hz, 18 ms at 30 Hz, max one period + 2 ms [E]. Panel rate [U] |
| 0x6C198 | r0 = 0: unmute + one display sync; r0 = 1: 33 ms + unmute + 33 ms | 31 callers |

Full task table (entry, priority, id variable): `notes/tmp_pb_wait/tasks.txt` [E]. Live view task 0xF6AA8 (id 0xC09B0628, priority 13), animation
tasks 0x1E6F0 (0xC09B0648/64C, 15), touch 0xEDB8C (0xC09B06C4, 15), picture save task 0x121D34 (0xC09B0690, 17).
**There is one worker task and it works strictly in order.** Every picture, thumbnail page, file count, live view start/stop and also every GUI
draw request (0x14B4C0 -> 0x581B0 -> job 0x58184) goes through it.

## 2. PLAYBACK key -> first picture [E for the chain, `t2_key.py`]

| # | Step | Waiting |
|---|---|---|
| 0 | Key is scanned by a separate controller, read over a serial link (0x2F5AF4). Event 0x10050 on **press**, table 0xC09B09CC | debounce is not in this firmware [U]. No long-press wait on this side [R] |
| 1 | Live view page, 0x12FC4C: remember page 0xA00 (0xC151475C), remove AF frame (0x59DE0) | until the OSD task is idle (flag 0x20) |
| 2 | Job 0x7D538 -> 0x7EE18: stop live view, section 3 | handshakes, no fixed time |
| 3 | Callback 0x15ED9C -> GUI event 2 (delay 0) -> open page 0xA00 (0x14930C) | OSD idle flags |
| 4 | Enter function 0x1845A0: **synchronous** count job 0x76410 (rescans the card, see pb_list.md) | loop 0x76438: 50 ms polls **only while a shot is still being saved**; 0 ms otherwise [E] |
| 5 | **Synchronous** file-type job 0x76598 (opens the file, reads the header) | none fixed |
| 6 | Draw request -> draw function 0x184700 -> job 0x79764 (picture, flag 0) | none fixed [E] |
| 7 | Callback 0x1850B8: busy flag off | - |

Swipe left/right [E, `t5_swipe.py`, `t4_slide.py`]:

| # | Step | Waiting |
|---|---|---|
| 1 | Touch task: samples; swipe is decided at finger release (0x322FA8, more than 10 px) | 20 ms pause after a gesture code (0xED6D4), no double-tap wait before a swipe [R] |
| 2 | 0x183080 -> 0x17FFE4 next / 0x17FEA8 previous: busy flag on, synchronous file-type job | none fixed |
| 3 | Job 0x79764 with flag 2: picture into a hidden buffer (0x6F8F300) | none fixed [E] |
| 4 | Job 0x575D8: copy the present screen, 0x54600 words = 1.38 MB | semaphore polls of 1 ms, at most 5 |
| 5 | GUI 0x18302C -> 0x182FBC -> job 0x58048 -> frame loop 0x57C30 | first step: display update flag, at most 45 ms; then **4 x 16 ms** (3 x 5 + 1 ms slices in 0x52F50) [E] |
| 6 | Callback 0x182F28: busy flag off | - |

The dial (event 0x200C1 -> 0x182604) changes the view (single picture, info view, thumbnails). It never steps to the next picture: 0x17FFE4 and
0x17FEA8 are called by the swipe only. No animation. [R] Double tap = event 0x400D2 -> 0x183878 -> 0x15FC54 ->
job 0x7B2DC (JPEG) or 0x7BACC (RAW): no fixed delay, only 2 ms polls inside the scaler driver (0x26EC18, 0x26ECD8). [R]
Gesture constants, table 0xC09B56E4 -> 0xC09DFEA4: long press 300 ms [R]; 250 ms and 500 ms, 100 px (double tap window) [I].

Back to live view (PLAYBACK 0x10050 -> 0x1828BC, or half-press 0x10030 -> 0x184E4C) [E]: two synchronous calls of job 0x4391C (from 0x15DBF0), then
jobs 0x7D528 (start), 0x7D860, 0x7D8C0. The start job only wakes the live view task and returns; the picture appears when that task has
restarted the pipeline (0xFE834 -> 0x2DC26C). Fixed there: 10 ms before a semaphore release (0x2DC890 or 0x2DCE24) and 2 ms polls for "ISP idle"
(0x2DC3A8). The long delays (100 ms at 0xDE1A4 and 0x244274, 6+3 ms at 0x3BDC98, 3+3+2x5 ms at 0x3BDDD0) belong to sensor power-on and run only if
the sensor was switched off (byte 0xC14C76D2 = 0). It stays on during playback. [E for the stop job, I for the whole stay]
A 1500 ms timer event (0x62, data 0x0C) is also posted; it does not hold up the picture. [R]

Not on these paths although in the same code: 0x36168 20 ms and 0x214428/0x214478 100 ms (change of display device, HDMI), 0x6C1F4 33 ms.
Movies: job 0x7C708 -> 0x7C3F0 has three display syncs (0x7C480, 0x7C6C4, 0x7C6F8). RAW and thumbnails have none. [R]

## 3. What the change to playback does

Order inside job 0x7D538, all serial, every step waited for [E, `t3_lvstop.py`, `t11_io.py`]:

1. 0x1E558: put the live view task to sleep.
2. 0xE3524 / 0xE3780: if the task pair 0xC09B0770/0774 (autofocus, [I]) is active: ask it to stop, 2 ms polls, limit 450 x 2 ms = 900 ms (0xE34F4).
3. 0x9A618(1): switch the display layer (0x301900C0, 0x301903F0).
4. 0x2DE6DC: wait for the ISP to finish, at most 31 x 16 ms. 0x2DBD90: stop the frame loop, i.e. wait for the running frame.
   0x2D94A0: reset ISP and sensor interface registers (blocks 0x30180, 0x30210, 0x30211, 0x30220, 0x30230, 0x30240).
5. 0x12200C -> 0x11E538: send "flush" to the picture save task and wait without limit. **Right after a shot this is the whole saving time.**
6. Lower the priority of task 0xC09B0748 from 11 to 15.

Time = 1 to 3 live view frames (33 ms each if 30 fps, [I]) + AF stop if AF is moving + rest of a running save.
Not done: no sensor power-off, no command to the key/power controller, no new display start; the display keeps running. [E, R]
Shutter and lens: no call was found in the 379 functions reachable from the job; calls through pointers were not followed. [R, rest U]

## 4. Proposals

### W1. Shorter slide (one word, low risk) [E]
0x183008, official **E3A00004** (`mov r0,#4`, number of 16 ms steps).

| Variant | Word | Slide | Saving per swipe |
|---|---|---|---|
| conservative | E3A00003 | 48 ms | 16 ms |
| bold | E3A00002 | 32 ms | 32 ms |

**Never 1:** 0x580CC refuses fewer than 2 steps, no callback comes and the busy flag stays on, playback is then dead. [E]
Not shared: 0x182FBC has one caller (0x18304C). The menu slide uses 0x14B938 and its own count.

### W2. No slide at all (small patch, medium-low risk) [E for the GUI logic, five file types, next and previous]
Shows the picture the way the first picture is shown. Saves the 64 ms, the display sync, the 1.38 MB copy and two GUI/worker round trips.

| Address | Official | New | Meaning |
|---|---|---|---|
| 0x180030 | E3A03000 | E3A02000 | next: flag 0 = draw to the normal display buffer |
| 0x180034 | E5C43006 | E5C42006 | same store, register changed |
| 0x18003C | E3A0200C | EA000035 | b 0x180118 (leave, no slide) |
| 0x17FEF4 | E3A02002 | E3A02000 | previous: flag 0 |
| 0x17FF00 | 1A000036 | EA000036 | b 0x17FFE0 (leave, no slide) |
| 0x183788 | 00182EC4 | address of W | callback literal, used only by 0x183114 |

W, three new words in free code space: `E52DE004` (str lr,[sp,#-4]!), `bl 0x182EC4`, `b 0x182F38`. 0x182EC4 redraws the info text, 0x182F38 turns the
busy flag off and returns through that lr. Both are needed: the official code turns the flag off only at the end of the slide.
Not shared: 0x17FEA8 and 0x17FFE4 have one caller each (0x183080); no jump from elsewhere lands in the changed words. [R]
Use W1 **or** W2. If the "no animation" look is not wanted, W1 bold is the answer.

### W3. Finer poll after a shot (one word, low risk, small use)
0x76450, official **E3A00032** (50 ms). Conservative E3A00014 (20 ms), bold E3A0000A (10 ms). Only has an effect when PLAYBACK is pressed while a shot is
still being saved; saves 20 ms on average, 40 ms at most. Only used by the count job.

### Ideas, not ready
- Let PLAYBACK and half-press through while busy: gate at 0x184AF4-0x184B08 (`E59A00A8`, `E350001E`, `1A000167`). They would take effect as soon as the
  current picture is done. With the official slide this would start an animation over live view, so only together with W2. Not tested. Risk medium.
- Stop live view and rescan in parallel: impossible without a second worker. The rescan itself should go (pb_list.md).

### Must stay
| Address | What | Why |
|---|---|---|
| 0x39284, 0x39290 / 0x392D4 | display sync, 31+ users through 0x6C198 | shared with shooting and movies; tearing |
| 0x6C1F0, 0x6C29C | 33 ms | shared, display switch-over |
| 0x18D2C | 16 ms frame period | shared with menu slides and 0x18754, 0x984C8 (138 callers) |
| 0xE34F0, 0xE34F8 | AF stop poll | lens task must be idle |
| 0x2DBDB0, 0x2DE71C, 0x2DC88C, 0x2DCE20 | ISP frame handshakes | hardware |
| 0x11E5C0 | wait for the save task | otherwise a shot could be lost |
| 0x3BDC98.., 0x3BDDD0.., 0xDE1A4, 0x244274 | sensor power sequence | hardware |
| 0xED6D4 | 20 ms touch pause | gesture recognition |

## 5. For the other parts
- The GUI is blocked during the count and the file-type job (limit 5000 ms, literal 0x75D0C = 5000). A count that takes longer gives "0 pictures", and the late job
  then writes its result into a stack area that is no longer valid. A reason more to keep the count short. [R]
- The header is read in the file-type job too, so an official swipe opens and parses the file one more time than pb_show.md counts. [E: job order, R: content]
- Leaving zoom or info mode with PLAYBACK shows the picture again through 0x17DE20, i.e. a full reload. [R]

## 6. Not established
Panel and live view frame rate; debounce time of the key controller; how long the live view task needs until its first frame; what a person sees as "slow"
(entering, swiping or thumbnails); whether the picture shown without slide tears on the real panel (same path as the first picture, so probably not [I]).

**How to get real times:** film the screen with a phone at 60 fps or more and count frames for (a) key press to first M1 picture, (b) one swipe, (c) the slide itself.
The slide should last about 4 frames of 16 ms; the rest of (b) is file reading and decoding.

## 7. Scripts (notes/tmp_pb_wait/, run from the work directory with PYTHONUTF8=1)
| Script | Shows |
|---|---|
| inl.py ADDR | function with the compiler's shared fragments put back in place; l.py: listing helper |
| reach.py, jobwaits.py | delays reachable from a function / from each playback job |
| waitemu.py | emulator with virtual clock and logged kernel calls |
| t1_tick_vsync.py | 1 ms tick, display sync statistics |
| t2_key.py, t5_swipe.py | GUI chain key -> picture -> back; swipe |
| t3_lvstop.py, t11_io.py, t7_lvstart.py | live view stop and start, registers touched |
| t4_slide.py | slide steps, also with W1 |
| t6_still.py 0 or 2 | picture job on a synthetic file: every kernel wait (uses notes/tmp_pb_show, read only) |
| t8_busy.py | events dropped while busy |
| t9_noslide.py, t10_lock.py, t12_kinds.py | W2: jobs, lock counter, all file types |
| tasks.py, tasks.txt | task table |

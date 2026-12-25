<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/live_capture.md -->

# Live Photo on the M1: capture sequence, designs B and C (firmware 3.2-cn, C59Y1)

Offline work only: listing and emulator. No camera was connected, nothing was flashed. Marks: **[E]** ran in the emulator, **[R]** read in code
or data, **[I]** inferred, **[S]** web source, **[U]** not established. Addresses are hexadecimal.
Neighbours: `live_frames.md` (ring buffer, design A), `live_encode.md` (clip and MOV marks), `live_format.md` (phone side).

## 0. Answer

1. **Design B is possible, and the camera already contains almost all of it.** A short press on REC in photo mode starts a movie without
   turning the mode dial, a second press ends it, and the camera returns to photo mode by itself. [E]
   So the patch only has to press REC after the photo and to end the movie after 2 seconds.
2. **A prototype runs in the emulator: two changed words and 260 bytes of code** (section 5). It uses the camera's own REC path and its own
   recording limit (1800 s, changed to 2 s for this clip only). Ordinary movies keep their limit. [E]
3. **The clip lies after the photo, with a hole of roughly 2 seconds** (likely 1.3 to 3 s) between the photo and the first movie frame. [I]
   This is an estimate from counted waits; only a stopwatch test gives the real value, and that test needs **no firmware change** (section 7).
4. The camera is busy for about 5 to 7 s per Live Photo. [I]
5. **A photo while an ordinary movie runs is not possible**, and this is not just a check in the menu code: sensor drive mode, picture pipeline
   and working memory are set up for one or the other. [R, E] Removing the check would not help.
6. **Design C** (movie only, one frame as photo) has no hole and needs the least work, but the picture is 8 megapixel, 16:9, video quality, no
   RAW, and recording starts almost a second after the button. It suits as a second mode, not as a replacement.
7. For motion **before** the shutter only design A can deliver. B and C with a normal button press cannot.

## 1. The keys

| Key code | Meaning | Photo page 0000 (handler 12FB30) | Movie page 2000 (145520) |
|---|---|---|---|
| 10030 / 10031 | half press / released | 12FDBC focus and exposure lock / 12FE60 | 145648 focus / 1456C4 |
| **10032** / 10033 | **full press** / released | 12FE88 -> 12E4EC -> 12CE20 -> **15EC04 take photo** | recording: **14405C -> 13E170 -> 15ED44 stop movie**; otherwise leaves the page |
| 10040, **10041** | REC pressed, **released** | 12FCB0: movie page **with** auto start (13D734(1)) | 14417C: start (13F860) or stop (13E170) |
| 10042 | REC held | 12FD10: movie page without auto start (13D734(0)) | 14560C: back to photo |

- All rows about REC and full press were run in the emulator (`t_keys.py`). [E] Codes 10040/41/42 as press, release, hold: [I] from the key
  memory C15149F0, which wants a press before 10041.
- So "shutter during a movie = stop" is decided in the user interface. That REC works in every photo mode is also reported by a review
  ("automatically switches into AUTO mode - irrespective of the chosen photo mode"). [S: shutterbug.com/node/525380, seen as search extract]

## 2. What happens, step by step

Tasks: the GUI task posts jobs to one worker task (26A64, queue C14E1258); the worker does them one after the other. Results come back as GUI
events (14DEFC): 1/2 live view on/off, 3/4 half press lock/released, 5 photo finished, 7/8 movie ended by itself/stopped, 12 remaining time. [R]
"Frame wait" = wait for the frame interrupt of the sensor (flag C140E624, set by interrupt routine 241754). [R]

### Photo: full press until live view is back
| Step | Function | Waits |
|---|---|---|
| job "shoot" | 15EC04 -> 7D650 -> **7F144** -> control task 7E294 (flags C140E764) | |
| wait until earlier files are written | 93570 -> 12200C | event |
| expose and read out | task F5CA4: 93570 -> 358438 -> 358EF4 (`BEF:Acq`) -> task C09B0764 (3EA128) | about 3 ms fixed, 2 frame waits, exposure, read-out, shutter travel [E, `f_expo.py`] |
| sensor back to live view | 96CB0 -> 3572BC (`FreezeClr`) | sensor mode change |
| develop, JPEG, write | tasks F5D50 / 7DDFC, end 96548 waits until the picture queue is empty | hardware, card |
| 7F144 returns, live view display on (7F250: FE834), event 5 | | |
The mechanical shutter check 3C83CC retries up to 5 times 37 ms, normally none. [R]

### REC in photo mode until the first movie frame
| Step | Function | Waits counted [E] |
|---|---|---|
| change to page 2000 | 13D734(1) -> 14930C | GUI drawing |
| photo settings put aside | 13DC3C(1): time lapse, HDR and property 6A off, format 0, ISO auto, aspect 1, properties B, 9, 2D | jobs |
| live view off, on | 15EDE8 -> 7EE18; 15ED80 -> 7ED7C | 19 ms, display |
| remaining time | 15F014 -> 7FBA0, event 12 -> 141230 -> 13F860 | |
| **start** | **15ECAC** -> 7D6B4 -> 7F27C: 2B768(0) next file number, 88D6C(0) starts task C09B0700 (88E70 -> 88564) | |
| flush the file writer | 33164 -> 12200C | card |
| prepare | 8B470 -> 8A79C -> 89FC4 | 19 ms |
| live view to movie frame rate | 88870 -> 87DA8(2) -> 9AA38 -> monitor task 9ADE8(17) | 5 + 3 frames |
| exposure (and focus?) step as with a half press | 8A0C0 -> 11B478 -> 11B200 -> 3571C0 / 3571E0 | some frames, focus time [U] |
| sensor and picture pipeline for movie | 11B334 -> **358544** (`BEF:AcqMov`), sensor mode task 395E38 | 3 ms, 4 frames |
| encoder, microphone | 8780C | 136 ms (one wait of 100 ms at 4082C0) |
| recorder | 32A618, opens the file, waits for coded frames | card, first frames |

Sum: **155 ms fixed + 12 frame waits (0.4 s at 30 fps) + exposure step + card**: about 0.8 to 1.0 s. [E for the counts, I for the sum]
The sensor mode change itself is quick (3 ms). Whole start: 0.7 million instructions, a few ms.

### Stop
15ED44 -> 7D6EC -> 7F294: 88F90(1) sets flag 1 in C140E654, 88DF8(0) waits for flag 80000000 = task ended, file closed. Then the sensor goes back to
live view (87DA8 -> 96D28), event 8 -> 14398C -> 50 ms -> live view off -> 141360 -> page 0000, and 146250 brings the photo settings back
(13DC3C(0)). [R, chain of events E] Duration [U], guess 0.5 to 1 s.

## 3. Why photo and movie exclude each other

| Shared | Photo | Movie | How known |
|---|---|---|---|
| Sensor drive mode (one at a time, 395B0C) | live view mode code 1 at 60 fps, then the still exposure | own modes: 4K30 77, 2K30 68, FHD60 6A, FHD30 6C, 720p60 70, 720p30 72 at 30 or 60 fps | E, `sensmode2.py` |
| Picture pipeline registers | 358438 -> 3580E4 | 358544 | R |
| Work memory | 44625800 .. 5D54E400 | 4554A000 up to 48F71C00 (FHD60: 5A20DC00), limit 5BCC0C00 | E, `membase.py`, stillmap.py |

- The user interface check (14405C) is the last of these obstacles, not the only one.
- The recorder as such does not mind stills: in **time lapse** the movie set-up 358544 is skipped (11B350) and task EE1D4 takes real still exposures
  (358438) while the recorder is open. [R] A photo inside an ordinary movie would need a new capture path with other memory
  addresses and would tear a hole into the movie. Not recommended.

## 4. Starting a movie without the mode dial

- **REC path** (above): complete, shows the recording display, handles a full card, returns by itself.
- **Direct call** 15ECAC / 15ED44, as the phone command does (154B88 / 154BAC: only copies the focus property 9 to 2D first). No test of the dial. [R]
- **Resolution** = the video format of the menu, property 66. It is one common setting: the setter writes all 8 mode slots, the
  getter reads the slot of the current mode. [E, `props.py`] For a Live Photo Full HD 30 (value 6) is the sensible choice.
- The mode stays the photo mode, only the settings of 13DC3C change. The colour effect UICTX+18 is handed to the movie set-up as well (FEFF8). [R]
  So the film looks may appear in the clip; whether they really do is [U].

## 5. Design B in detail: "the camera presses REC for you" (recommended)

| Place | Was | Becomes | Purpose |
|---|---|---|---|
| **131D0C** | EBFFF3FC `bl 12ED04` (events of the photo page) | `bl h1` | after event 5 note "photo done"; when the page is ready again (C09B7EE4 = 1, button released, event 4) do what the REC key does |
| **13E3A8** | E59F0150 `ldr r0,=1800` | `bl h2` | limit in seconds: 2 while the clip mark is set, else 1800 |

`h1` (after the original call): switch on? drive mode 64, time lapse 15, HDR 65, bracketing 6A and 6B, property 27, auto playback 6E all 0? 14E780() = 1?
Then exactly the REC branch 12FCDC..12FD50: 18DF4C(struct,5), struct = {12D9BC, 0, 15}, 14B4C0(struct), C151475C = 2000, 14DEF0(0), **13D734(1)**.
Everything after that is the camera's own code: start, time display, stop through **13E170**, return to the photo page.

- Prototype `t_gui.py`, 260 bytes, placed at 920000 (free room, see net_space.md), 3 bytes of RAM at C14C21DC. Tested with the firmware's own handlers:
  starts only after the button is released, does nothing when switched off, in continuous shooting or with HDR; stop at 2 s, normal movies
  still at 1800 s; stack intact. [E]
- The time display runs once per second [I], so the clip will be 2 to 3 s long. The shutter button ends it early.
- Still needed: a switch for the user (for example REC held in photo mode, 12FD10, 17 instructions that could be reused), and a mark on the pair. Photo and
  clip take their numbers from the same counter (2B768 is called at 7E364 and 7F284) [R], so the clip gets the next number. [I]

### Variant without page change (worker side)
One word at 7F250 (0B01FD77 -> `bl`) and 144 bytes: 7F27C(), wait on C140E654, 7F294(), before the shoot job returns. Runs in the emulator. [E, `t_hook.py`]
It saves only about 0.1 to 0.3 s, shows no recording display, and skips 13DC3C, so ISO, aspect and format of the photo would stay active. Also
"recording" (flag 40000000) is reported before the encoder runs, so the wait must be about 0.5 s longer than the clip. Not for the first version.

### The gap
| Part | Estimate | Certainty |
|---|---|---|
| exposure until event 5 (develop, JPEG) | 0.4 to 1.0 s | low; hardware times cannot be emulated. 5 pictures per second in continuous mode show that exposure and read-out take under 0.2 s |
| page change, live view off/on | 0.1 to 0.3 s | medium |
| rest of the file writing | 0 to 0.6 s | depends on the card |
| movie start until the first frame | 0.8 to 1.0 s | medium, more if it focuses again |
| **together** | **1.3 to 3 s, probably about 2 s** | |

### Movie first, then photo?
- Press, record 2 s, then photo: the photo comes 3 to 4 s late. No.
- Half press starts the movie, full press ends it and takes the photo: motion before the photo, but the photo comes about 1 to 2 s after the press
  (close the file, change the sensor mode, exposure step, expose). The decisive moment is missed. No.

## 6. Design C: movie only
- Works today by hand: 4K clip, one frame as still (3840 x 2160 = 8.3 megapixel). No hole, still and motion fit exactly.
- Against it: 16:9, H.264 frame instead of a 20 megapixel photo, no RAW, exposure times of video, and the first frame comes 0.8 to 1 s after the start.
- Useful form: **recording while the button is half pressed, full press marks the moment** (time from 7D3A8), stop 1.5 s later; the browser page cuts clip
  and frame. That gives motion before and after. Cost: a movie file for every half press, about 1 s before it runs, battery. About the same work as B, but new user
  interface logic. [I]

## 7. Test without any firmware change (5 minutes)
1. Video format Full HD 30, single picture, auto playback off, mode P. Show a stopwatch with hundredths on a phone and film it.
2. Shutter; as soon as live view is back, REC; after 3 s REC again.
3. Read the time in the photo and in the first movie frame. The difference minus the finger time (about 0.3 to 0.5 s) is the hole of design B.
4. Check that the camera is back in photo mode by itself, and whether the clip shows the film look.
If the hole looks too large in this test, no patch of kind B will make it much smaller, and design A should be preferred.

## 8. Risks of B
- Low for the camera: all steps are normal user actions, no start-up code is touched, the switch is off by default. [I]
- Practical: 5 to 7 s blocked per picture, one more file per photo, battery, possible jump in exposure and picture shape between photo and clip.
- A wrong event order could leave the camera in the movie page; the shutter or REC key leads back. [I]

## 9. Corrections to earlier assumptions
| Was | Is |
|---|---|
| movie start needs the movie dial position | no: REC works in photo mode, 15ECAC has no such test |
| 14A0C0 = "start movie engine" | only a shared piece of function prologue; the start is 15ECAC |
| user mode gate not found | 14405C (shutter while recording) and 12FCB0 (REC in photo mode) |
| still during a movie impossible because there are two engines | right for ordinary movies, for the reasons in section 3; time lapse does take stills with the recorder open |
| MP4_Rec_TakeMovie_Tsk 32B55C, hints 329790 ... 32EA00 | addresses of the names; functions: see live_encode.md |

## 10. Not established
Real duration of any step; whether the movie start focuses again; picture shape after "aspect 1"; behaviour when the card is almost full or the battery low; whether the film
look reaches the clip; meaning of property 6A and 27 in detail; everything on the real camera.

## 11. Scripts in notes/tmp_live_capture/ (PYTHONUTF8=1, run from the work directory)
| Script | Shows |
|---|---|
| t_gui.py | prototype of design B, 2 words + 260 bytes |
| t_hook.py | worker side variant |
| t_keys.py | keys and events of both pages |
| t_saved.py, props.py | settings put aside for a movie; slots of the video format |
| t3.py, f_count.py (t3_head.txt) | whole movie start with waits, counts per phase |
| f_still.py, f_expo.py, f_after.py | photo: exposure, shutter, return to live view |
| f_lv.py, f_sensor.py, f_page.py | live view off/on, sensor mode change |
| sensmode2.py, membase.py | sensor modes, movie memory |
| flow.py, cg.py, inl.py, frag.py, sw8.py | tools: kernel call tracer, call graph, listing with shared fragments joined, switch tables |

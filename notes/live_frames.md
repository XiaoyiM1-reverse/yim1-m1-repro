<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/live_frames.md -->

# Live Photo, design A: ring buffer of live view frames (YI M1, 3.2-cn, C59Y1)

> **Corrections (3.2-f2 as built, `tools/build_f2.py`). Where the text below says something else, this block is right.**
>
> - **8B470 is not the shutter job.** Its callers are the old key handler (1CDF8) and the movie start (8871C). A press goes: event 10030 -> job **7D548**
>   (half press, ends at 7D564 `b 7EE8C`); event 10032 -> 15EC04 -> 7D14C -> job **7D650** -> 7D668 `bl 7F144`, which returns after the last exposure.
> - **Normal photos are not written by 33658** (that one is for HDR only). The save task **121D34** writes them: create 121E3C, write 121E74, close **121EB4**
>   (r0 = 1, r7 = table with word 0 = 0 for JPG or 10000 for DNG, r11 = length). C1513908 = pictures still waiting there.
> - **The end of the still work area stands in five words**: 8F9BC, 908C8 (bytes) and 9D55C, 9F3AC, 911E8 (divided by 4, 07553900).
> - **197480 only resumes a suspended task.** A new task is started with **312C(id, 0)**.
> - The kernel's task table survives switching off; the state byte at +23 (0 = no such task) tells whether our task exists, not the entry word.
> - Before the suspend 323A50 ends all other tasks (3690 / 33E0), so nothing of ours is running when the DRAM goes to sleep.
> - Changed words now: 7D564 b live_half_v, 7D668 bl live_shot, 121EB4 bl live_append_v, 336FC bl live_append, 95654 bl live_append1, the five words above.
> - Memory now: variables C15D8000, index C15D8800, task stack C15D9000..C15D9DFF, module C15DA000..C16D6FFF (all in the unused section .heap);
>   pictures 1D203C00 + i*11800, i < 38; raw frame 1D49CC00.
> - Free space word C14010E4 = UICTX+70, in KB, written after every saved file (121EE4) and by F28CC.

Offline work only (listing and emulator). Nothing was tried on a camera.

Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
Addresses are hexadecimal. "+35A1000" is a byte offset in the 512 MB DRAM. The CPU sees it at C0000000+x (cached) and at 40000000+x (not
cached), the picture hardware uses 40000000+x or the offset divided by 4.


## 0. Answer

**Probably yes: the camera can keep the last 1.6 to 2.2 seconds before the shutter press and store them with the photo, without Wi-Fi.**
The camera side is 1,668 bytes of code, five changed branches and two changed address words. A prototype ran in the emulator from the ring
to a correct file on a synthetic card. [E] The two things only the camera can show are how the JPEG hardware behaves beside the 60 Hz live
view and whether the picture is good enough.

What it is and is not:
- Moving part: **before** the shutter only, 720x480, no sound. 48 pictures fit: 30 per second for 1.6 s or 20 per second for 2.2 s, one constant
  (PACE_MS 30 or 38). [E, `fs/t_pace.py`]
  With 4:3 photos probably only the middle 640x480 is picture. [I]
- The camera stores JPEG pictures, **not a finished Live Photo**. An iPhone wants H.264 video. The web page of the camera has to make the video
  (`live_format.md`, `frames.js`), or the camera's encoder would have to be fed (`live_encode.md`, design H, unproven).
- So design A gives the right moment in low quality. Design B (movie after the photo) gives Full HD at the wrong moment.


## 1. The live view stream of the phone app

| Question | Answer |
|---|---|
| Task | 153DC, handle C09B0654, priority 11, stack 1800 [E]. It calls EF098 -> **E6914(record)** [R] |
| Which picture | 2E2270 reads the frame addresses and the index of the newest frame from the picture hardware (302200xx, 301803E8). [R, E] No copy is made |
| Size | 9BA70 returns width and height. 800x600 exists **only** while the phone app has control (constants at 9BB10, 9BB14). [E] |
| JPEG | **FABF4(source, target, width, height, quality, 0, limit)**, hardware encoder, through the codec service (queue C09D9A6C, two hardware units, dispatcher 2C47A8). [R, E] |
| Quality and size | starts at 90; if the result is larger than F000 (61,440 bytes; 9000 up to 320 pixels width) again with 10 or 15 less, down to 10. [R] |
| Rate | the stream is set to 30 of 30 pictures per second (15D38..15D44); the sensor runs at 30 in this mode. [R, E] |
| What must run | network state (20D30), C14211C0+C8 = 1, live view on (C14C76D2). E6914 refuses without them (E5CF4, E7348). [R] |

**Without Wi-Fi:** E6914 itself cannot be used, its three parts can. 9BA70 and FABF4 were run in photo mode with no network state at all:
9BA70 gives 720x480, FABF4 sends the right request (source 435A1000, size 2D0 x 1E0, limit) and reads nothing but the six variables of the codec
service. [E, `jpeg_req.py`]

Still pictures use the same service (main picture 2BD084, small pictures 2BD888 and 2BE1C8, all through 2BE580), so our request and theirs
queue up, they do not collide. [R]


## 2. Live view of the normal photo mode

[E, `lvmap.py`, `lvmode.py`, `sensorsize.py`]

| Situation | Frame in DRAM | Sensor mode | Sensor picture | Rate |
|---|---|---|---|---|
| **photo mode, camera screen** | **720 x 480** | 8 ("MONIT 1_60") | 1744 x 788 | **60 per second** |
| photo mode, HDMI | 1440 x 1080 | 4 | 1744 x 1306 | 30 |
| phone app has control | 800 x 600 | 5 | 1744 x 788 | 30 |

Four frame slots: +35A1000, +3D8B000, +4575000, +4D5F000, step 7EA000, 2 bytes per pixel. End of the live view area +554A000.
The still work area starts at +4625800, inside the third and fourth slot. **The photo overwrites live view frames, so they must be copied out
before; the JPEG ring does that.** [E]

Larger pictures: 9BA70 decides the size for everybody (12 callers through 9BB88), so 800x600 could be forced in photo mode as the phone app does
[I], 1440x1080 needs the 30 Hz mode that is used for HDMI. Not a first step.


## 3. RAM

**The still work area** is +4625800 to **+1D54E400** (418 MB). Its end stands in five words (see the corrections at the top), among them **8F9BC** and **908C8**; all still layouts read
them (8F66C, 8F7C4, 8FAB0, 8FEEC, 903BC, 906D8, 90714, 90774, 9081C). [R] The camera already moves this end by itself: with the phone app it takes
off 60000 bytes for a preview (E5B98). [E]

Both words changed to **1D203C00** [E, `limit_test.py`]:

| | before | after |
|---|---|---|
| small pictures at the top | 1D4F9400 | 1D1AEC00 |
| room for finished JPEGs (906C8) | 321.1 MB | 317.8 MB |
| raw, YUV and JPEG start addresses | same | same |

Cost: 1 % of the buffer for continuous shooting.

**Ring: +1D203C00 to +1D54E400, 3,450,880 bytes.** Every address constant of the program that points into it, in all spellings
[R, `topuse.py`]:

| Address | User | When |
|---|---|---|
| +1D252000 | FB42C | picture editing in playback |
| +1D2AB400 | A0F14 | panorama |
| +1D3A4000, +1D4EB800, +1D4F0800, +1D51F600 | 10CCC0, 113EAC, 11485C | factory test ("DUST NG", "FOCUS NG") |

None of them runs between live view and the saving of a normal photo. The movie recorder ends at +1BCC0C00, HDR at +DFEB800. [E]

**The memory just below is not free, so the ring must not grow downwards.** +1CE0EC00 (532A0; B4000 bytes on the screen, 3F5000 with HDMI, so
up to +1D203C00) is the work picture of the page slide animation, and the live view page itself starts that animation when the finger slides
(handler 132D38 -> 131CD8 -> 14B938 -> 5755C). [R, E for the sizes] +1BE3CC00 (53298) is another such picture.
The same is true for the strip +1BCC0C00..+1D54E400 that `live_encode.md` proposes for design H.


## 4. Load

- CPU: 586 instructions per stored picture in our task and the firmware functions it calls, 268 bytes of stack; the codec service comes on top. [E]
- Memory traffic: 30 x 691,200 bytes read = 21 MB/s. The phone stream reads 30 x 960,000 = 29 MB/s and sends it over Wi-Fi as well. [I, calculated]
- JPEG time per picture is not known. The hardware must do 20 megapixels in less than 0.2 s for 5 photos per second, which would be
  about 3 ms for 720x480. [I]
- In the phone mode the sensor runs at 30, in photo mode at 60. The combination 60 Hz live view plus encoder is new. [U]


## 5. From the shutter press to the file

| Step | Address |
|---|---|
| Shutter job starts. Its first call goes to an **empty function** | **8B480** `bl E576C` (E576C = `bx lr`, only caller) [R] |
| Capture sequence | 8B068 -> 8ABDC -> F57BC (steps), task F5CA4 -> 93570 -> 357FC0 [R] |
| Live view ends | when the exposure step reprograms the sensor: 357B68, mark "BEF:Acq", 3E9994 at 357BE8. [R; the exact moment is U] |
| Develop, JPEG | task F5D50 -> 95B0C -> 95164. In a single shot it does **not** write the file, it leaves 1 in C14098A0 (pictures to write) [E, `cfgpath.py`] |
| Write | card write task **33658** (handle C09B0620, priority 14), started by 33164 [R, start and waiting partly followed]: open 2BCF8 at 33678, write F3A30 at 336BC, close F1EF8 at **336FC** [R, E] |
| Shutter job ends, again with a call to an empty function | **8B6D0** `bl E5770` [R] |

A second place writes and closes photos directly: 95634 / 95650 / 95654. It needs C140116C+16 = 1 and is probably for long exposures with noise
reduction [I]. (Other notes that quote "hook at 95654" from an early version of this file mean this place; the main one is 336FC.)

**The ring stays valid:** nothing between 8B480 and 336FC touches it once the end of the work area is lowered (section 3).
**Appending works with the camera's own functions:** a second F3A30 or 31535C(handle, data, length, error) before the close simply makes the file
longer; photo unchanged, directory entry right, exFAT and FAT32. [E, `fs/t_append.py`]


## 6. Design

### Changed words
| Address | Now | New |
|---|---|---|
| 8F9BC, 908C8 | 1D54E400 | 1D203C00 |
| 8B480 | EB0168B9 | bl live_freeze |
| 8B6D0 | EB016826 | bl live_resume |
| 336FC | EB02F9FD | bl live_append (r0 = 1 is passed on to F1EF8) |
| 95654 | bl 89314 | bl live_append1 |
| FE8B0 | `bl 9BE5C` (empty function, only caller, in FE834 "start live view") | bl live_start. **Leave out of the first test build** |

No overlap with the addresses of the film-look patch. [R]

### Ring memory (offset from +1D203C00)
| Offset | Content |
|---|---|
| 0 | state, index, sizes, list {bytes, time} for 48 pictures |
| 800 | index block that goes into the file, 400 bytes |
| 1000 | stack of the task, E00 bytes |
| 2000 | 48 slots of 11800 (71,680) bytes; ends at 34A000 of 34A800 |

### Code: `tmp_live_frames/live.c`, 1,668 bytes with constants (built with tools/cc.py)
- **live_task**, priority 13, every 10 ms: if photo mode (C1401123 = 0), live view on, no network: newest frame address from 2E2270; if it is new and
  38 ms have passed: size from 9BA70, FABF4 into the next slot, note time and length. Quality 85, less if a picture does not fit in 71,680 bytes.
  It stores only after three new frames in a row, so it writes nothing in playback or menus.
- **live_freeze**: stop, note the time, wait at most 40 ms for a running encoder job.
- **live_append**: if the queue's first file starts with FF D8 and there are at least 8 pictures: zeros up to the next sector, the pictures of the
  last 2.2 s, the index block; then the normal close. Write errors are ignored on purpose, the photo itself is complete by then.
- **live_resume**: record again as soon as no picture waits for the card.
- **live_start**: makes the task (2EAC, 197480). It looks in the kernel's task table (C15BC2B0 + 74*id, entry at +14 [E, `tcb.py`]) whether the task
  exists, because DRAM keeps old contents over switching off (suspend).

### After the photo in the file
```
photo | zeros to a multiple of 512 | picture | zeros | picture | zeros | ... | index block (1024 bytes)
index block, u32 little endian: "M1LV", 1, number, width, height, photo length, length of all pictures, 0,
             then per picture {offset from the end of the photo, bytes, ms before the shutter}; last two words: length of everything
             behind the photo, "M1LV"
```
A web page reads the last 8 bytes and has everything. The rest of the world sees a normal JPEG.

### Emulator test (`fs/t_live.py`, output `t_live.txt`) [E]
Real code: 2E2270, 9BA70, FABF4, the card write task from 33658 to its end, the whole file system. Replaced: encoder hardware, kernel calls, card.
| Case | Result |
|---|---|
| live view 60 per second, 5 s, shot (PACE_MS 38) | 44 pictures, 2160 to 10 ms before the shutter, 2.4 MB behind the photo |
| 30 and 15 per second | 45 and 34 pictures |
| next shot after 0.15 s | too few pictures: normal photo |
| next shot after 1 s | 20 pictures, 0.96 s |
| very detailed scene | quality goes down to 60, 41 pictures |
| movie mode, picture standing still | nothing stored |
| old garbage in the ring memory at the first shot | normal photo, second shot has 44 pictures |
| second close path 95654 | same result |

In every case the photo bytes were identical and our code wrote only into the ring area. Picture lengths were invented (40 to 65 KB).

### What the user would see
- On the camera: nothing. Same live view, same photo. Each file 1.8 to 3.4 MB larger, saving perhaps 0.1 to 0.35 s longer (card rate from
  `live_encode.md`). [I]
- **Playback gets a little slower**, because the camera reads the whole file for every picture (`pb_show.md`): about a third more bytes for a 7.5 MB photo.
  If the quick playback patch does not stop reading at the end of the photo, write the ring to a separate small file instead (create F07A0,
  write F0724, close F06D8, see `live_encode.md`; about 200 bytes more [I]).
- In the phone page: photos with the mark get a "Live" button; the page draws the pictures, makes the video and packs the pair.
- No black gap: the clip ends at the shutter press. The photo is its last moment. There is nothing after the shutter; the live view needs time to
  come back and the frames would show a pause. [I]
- No clip: first photo after switching on (first build), shots faster than about 0.4 s after each other, all but the first picture of a burst.


## 7. Risks and safe order

1. **Start-up.** With only the four hooks 8B480, 8B6D0, 336FC, 95654 no code of ours runs before the first shutter press. If something is wrong the menu
   update still works. Add FE8B0 (starts with the first live view) only when the rest is proven.
2. A hang during tests means battery out. A picture could be lost, the flash is not written by this code.
3. 2E2270 is used by the firmware only in phone and USB mode. If it gives no moving address in photo mode, use 215E70(0,0), the picture shown on the
   screen now; the camera uses that itself to freeze the screen (82200). [R]
4. Order of trials: (a) count new frame addresses for a second and write the numbers behind the photo; (b) one JPEG; (c) the ring.


## 8. Not established
- Everything about real timing: encoder time, stutter of the screen, length of saving, battery.
- Whether the 4:3 picture lies in the middle 640x480 of the 720x480 frame, and the exact pixel order. The encoder takes the phone frames
  from the same buffers, so the order should fit. [I]
- The time from 8B480 to the exposure, that is, how old the last picture is.
- RAW+JPEG: which file the write task writes first. The FF D8 test covers both orders. [I]
- Whether an iPhone accepts JPEG pictures as the video part, or whether Safari records the canvas properly (test kit in `live_format.md`).


## 9. Scripts in notes/tmp_live_frames/ (PYTHONUTF8=1, run from the work directory)
| Script | Shows |
|---|---|
| lvmap.py, lvmode.py, sensorsize.py | frame sizes, buffers, sensor modes |
| jpeg_req.py | the JPEG request in photo mode without network |
| stillmap.py, limit_test.py | still layout, lowered end |
| topuse.py LO HI, memconst.py | address constants and their users |
| tasks.py, tcb.py | all 54 tasks with priority and entry; kernel task table |
| cfgpath.py | what 95164 does per mode |
| live.c, live_build.py | the prototype |
| fs/t_append.py [fat32], fs/t_live.py, fs/t_pace.py | append test, whole chain, picture rate (card emulation copied from tmp_pb_card) |
| fn.py, rng.py, up.py, l.py | listing helpers |

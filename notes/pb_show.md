<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/pb_show.md -->

# Playback: showing one picture (firmware 3.2-cn, C59Y1)

Offline work only: listing plus emulation of the firmware's own jobs on synthetic pictures and a synthetic exFAT card. No camera, no real card,
nothing flashed. Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
The test pictures were made with Pillow after the structure of the camera's files (EXIF thumbnail at 0x4000, MPF block at 0x6808, second
picture 1440x1080 at the end). The JPEG hardware and the scaler were recorded, not simulated.

## 0. Short answers

1. **Every step to another picture reads the whole file and decodes the full 5184x3888 picture.** 82 card commands, 18632 sectors (9.54 MB for a
   9.48 MB file), 20.2 megapixels through the JPEG hardware, then scaled down to 640x480. [E]
2. The 1440x1080 picture at the end of every M1 file is **never used** by playback. Only the Wi-Fi preview knows it (0x76B6C). [E, R]
3. The big picture is **not** kept for zooming: zoom start reads and decodes the whole file **again** (job 0x7B2DC). So showing the small picture
   takes nothing away from zoom. [E]
4. No neighbour is read ahead, nothing is kept, going back reads everything again. No small preview is shown first. While loading, all keys
   and swipes are thrown away. [E]
5. **Proposal A** (section 5): show the 1440x1080 picture. 20 card commands and 636 sectors instead of 82 and 18632 (29 times less), 1.56 instead
   of 20.2 megapixels to decode and to scale. 88 words in code that is never used, 4 changed branches, falls back to the official way
   whenever an error is reported or anything is not as expected. [E up to the hardware]
6. Pictures of other cameras have no such second picture and stay as slow as they are (a 50 MP file is read completely). [E]
7. The thumbnail page is cheap already: 12 pictures cost 157 commands and 2212 sectors (1.13 MB), **eight times less than one full picture**. [E]
   It can be used today.
8. **For the live-photo build:** anything appended to a photo file must end with the bytes FF D9, otherwise the camera's header reader crawls
   backwards through all of it at every picture (section 3). [E]

## 1. From the swipe to the picture

| # | Where | What | Mark |
|---|---|---|---|
| 1 | GUI 0x17FFE4 next, 0x17FEA8 previous (both only from 0x183080) | new index in 0xC144B784+0x1B4 | E |
| 2 | 0x17DE20 -> 0x15F174 -> 0x757D8 -> job 0x76598 -> **0x764D4(out, index)** | GUI **waits** (limit 5 s). Picks folder and file, for a JPG calls 0x75F78: opens the file and reads the header. 5 commands, 68 sectors | E |
| 3 | 0x17DC78 switch on the type | 0 = JPG and 3 = RAW/DNG -> 0x15F3C0; 1 = movie -> 0x15F1AC; 2 -> 0x15F3EC; 4 = "Unknown file type" | R, E |
| 4 | worker job **0x79764** {callback 0x1850B8, index, **picture type 0**, flag 2} | 0x75F78 finds the header already read and returns at once | E |
| 5 | **0x796E0**(flag) = loader for picture type 0 | forget the old picture 0xC605C, then 0x7698C(file, 0, width, height, [sp] = format) | E |
| 6 | 0x7698C -> **0xF9284**(&buffer, 0 = big picture, 0, file) | opens the file **again**, reads the header **again**, then 0xF91F4: the file from byte 0 to the end in 128 KB pieces (0x5B7B4) to 0x0A58C800. 77 commands, 18564 sectors | E |
| 7 | 0x7698C -> 0x2D08AC | request to the JPEG task (queue 0xC09D9A6C), worker 0x2D091C, hardware block 0x301B0000. Output 5184x3888 YUV 4:2:2 (40 MB) at 0x074E9000 | E |
| 8 | 0x78BA4(buffer, flag, w, h) -> 0x649D4 -> 0x2C9BD4 | scaler: 5184x3888 -> 640x480 (4:3) or 720x480 (3:2). flag & 2: hidden buffer 0x53298 = word 0x6F8F300, for the slide | E |
| 9 | 0x78C74, 0x127108, 0x254E8 | rectangle, answer {1, 0} to 0x1850B8, busy flag off | E |

- Picture types in the job (word +8): 0 = big picture 0x796E0, 1 = "second picture" 0x795BC, 2 = EXIF thumbnail 0x793B4. **The GUI only ever
  sends 0**: the constant sits in 0x15F3C0, 0x15F3EC and 0x15F418. The address of each of the four view jobs occurs exactly once in the firmware, in
  the poster used by these three. So types 1 and 2 are dead code. [R, E]
- The JPEG work is done by hardware, once, without scaling: 0x301B0000 output, +4 input, +0x20 width, +0x24 height, start +0x10. The code waits for
  the interrupt for at most 2000 ms (0x2800EC). Big and small picture go exactly the same way, only width, height and line length differ. [E]
- Pictures above 25.5 megapixels are decoded at half size (test 0x76B04): 8256x6192 becomes 4128x3096. The whole file is read all the same. [E]
- The two header readings take 9 commands and 120 sectors together. They are not the problem. (pb_wait.md section 5 expects one more; it is not
  there, because the job recognises the header that the type job has read.) [E]
- The info view (0x1C8 = 1) uses job 0x7A150 with loader 0x7A0BC: same loading, smaller rectangle. Its histogram job 0x3FD1A0 uses the EXIF thumbnail. [E, R]

### Header variables (block 0xC1403E38), filled by 0x75F78
+0x5C/+0x5E width/height of the big picture, +0x58 offset of its first table, +0x14 bytes from there to the end of the file, +0x54/+0x18 offset/length
of the EXIF thumbnail, +0x6C/+0x6A its width/height, +0x41 format (0xFF = cannot be shown), +0x66 kind of file. [E]
0xC1409628/0xC140962C = offset/length of a second picture. The JPG reader of playback sets both to 0; only 0x76B6C fills them. [E]

### Services met here (the full list is in pb_wait.md) [R]
| Address | Call |
|---|---|
| 0x26C8C(function, data, length) / 0x26CF0 | run on the worker task / same and wait for the result |
| 0x254E8(callback, data, length) | answer to the GUI |
| 0x1967EC(ms) | delay |
| 0x1959B4(id, bits, mode, &result, [sp] = timeout) / 0x1957EC(id, bits) / 0x195908(id, mask) | wait for flag / set / clear |
| 0x198ECC(id, count, timeout) / 0x198D44(id, count) | wait for semaphore / release |
| 0x1960C8(id, data, length, timeout) / 0x1962CC(id, buffer, timeout) | send / receive message; the JPEG task uses these |

## 2. Zoom, read-ahead, order

- Double tap or spread: 0x15FBE0 / 0x15FC54 -> **job 0x7B2DC**. First thing it does: 0xC605C and 0x7698C(file, 0, ...) = whole file, full decode.
  77 commands, 18564 sectors. [E]
- Moving (0x7B6A4) and further zoom steps (0x7B564) work on the decoded picture in memory: 0 card commands. [E]
- They are only sent after a zoom start: 0x180A70 keeps a state word (0xC15579BC), and 0x182E94 lets "zoom out" through only above 100 %. [R]
- Read-ahead: the loader has a slot for a prepared picture (0xC14011D4, checked at 0xF92A8), but 0xC605C clears it at the start of every view. Nothing in
  playback fills it. [R]
- Small picture first: no. One request, one picture. [E]
- Keys during loading: busy flag 0xC144B784+0xA8 = 1 -> 0x184AF4..0x184B08 drops every event except 0x1E. [R; E in pb_wait.md]

## 3. Other files

| File | Commands / sectors per step | Decoded | Remark |
|---|---|---|---|
| M1 4:3, 9.48 MB | 82 / 18632 | 20.2 MP | [E] |
| other camera, 5616x3744, 3.8 MB test file | 39 / 7576 | 21.0 MP | whole file; a real 5 MB file needs about 48 commands [E, I] |
| 50 MP, 8256x6192, 4.6 MB test file | 45 / 9112 | 12.8 MP (half size) | **real 50 MP files are 10-30 MB: proportionally more** [E, I] |
| M1 without second picture | whole file | 20.2 MP | [E] |
| JPG without EXIF/DCF block, damaged JPG | 2 / 20, then error 0x14 -> type 4 "Unknown file type" | - | fast [E] |
| JPG whose sides are not multiples of 16 / 8 | thumbnail only or "cannot be shown" (0xBDC58-0xBDC84) | - | [R] |
| RAW/DNG | type job reads nothing [E]; then only the built-in JPEG, fixed 3200x2400 (0x78D5C -> 0x76A1C), length from the file | 7.7 MP | probably **faster** than a JPG [R] |
| raw files of other cameras | not in the list at all, so never shown and never loaded: 6 test files, 4 counted (`filekinds.py`) | - | [E] |
| MP4 | job 0x7C708 -> 0x7C3F0, first frame through the video decoder, three display syncs | - | bytes [U] |

### Something appended behind the picture (live photo): the last two bytes must be FF D9
The header reader looks for the end of the picture **backwards from the end of the file**, two bytes at a time, until it finds FF D9 (0x318384, read at
0x318474). It runs in both header readings, so also with proposal A (type job).

| Appended to an M1 file | Header reading, once | Mark |
|---|---|---|
| nothing | 44 reads, 0.2 million instructions | E |
| 100 KB / 200 KB without FF D9 | 1570 / 1784 reads, 27 / 54 million instructions, about 270 per byte | E |
| 3 MB without FF D9 | about 800 million instructions: seconds, perhaps beyond the 5 s limit of the type job | I |
| 3 MB, last two bytes FF D9 | 44 reads, 0.2 million instructions, as if nothing were there | E |

- Real video data contains FF D9 by chance about every 64 KB, so the delay would vary from file to file. [I] Do not rely on it.
- Cure: end the appended block with FF D9. In an MP4 a last `free` box of 10 bytes does it: `0000000A 66726565 FFD9`. [E for the camera's reader; that
  players skip a `free` box is the MP4 rule, not tried here]
- 0x76B6C finds the right second picture in all these cases. [E]
- With the marker, one swipe (`swipe_live.py`): official 105 commands, 24488 sectors (12.5 MB);
  **proposal A 20 commands, 636 sectors, the same as without the appended part**. [E]
- Zoom start still reads the whole file with the appended part. [R]

## 4. Other places

- **Thumbnail page**: 0x15F488 -> job 0x3FC35C -> 0x3FC080 per picture, 4 x 3 pictures. Reads each header and the EXIF thumbnail 160x120. 12 pictures: 157
  commands, 2212 sectors, 13 commands each, all small. Shown one by one (one answer per picture). Same cost for other cameras' files. [E]
- **Delete**: there is no page of its own; the question is drawn over the picture (0x17EC68). Afterwards 0x17DE20 loads the next picture = full load again. [R]
  The recount after deleting belongs to pb_list.md.
- **Automatic review after a shot**: does not use any of these jobs; all their posters are called from the playback page only. So it reads nothing back
  through this path. [R] Where its picture comes from was not followed. [U]

## 5. Proposal A: show the 1440x1080 picture

Idea: a hook in the two loaders, right where they "forget the old picture". It finds the second picture with the firmware's own 0x76B6C, reads only that,
marks it as "already in memory" (state byte 0xC14020AC+0x640 = 2, an official mechanism) and lets the official 0x7698C decode it. On success it returns
0x48 bytes further, behind the official loading, with r4 x r5 = 1440 x 1080. In every other case it returns normally and the official code reads the big one.

Both loaders have the same shape there, so one hook serves both: 0x796F8 + 0x48 = 0x79740 and 0x7A0D8 + 0x48 = 0x7A120, the same place in both.

| Address | Official | New | Meaning |
|---|---|---|---|
| 0x796F4 | EB013258 `bl 0xC605C` | **EBFFFF2E** `bl 0x793B4` | hook, normal view (jobs 0x79764, 0x7B7D0) |
| 0x7A0D4 | EB012FE0 `bl 0xC605C` | **EBFFFCB6** `bl 0x793B4` | hook, info view (jobs 0x7A150, 0x7B93C) |
| 0x79820 | EBFFFEE3 `bl 0x793B4` | **EBFFFFAE** `bl 0x796E0` | picture type 2 now does what type 0 does |
| 0x7B88C | EBFFF6C8 `bl 0x793B4` | **EBFFF793** `bl 0x796E0` | same |
| 0x793B4-0x795AC | thumbnail loader, 127 words, dead code | hook, 88 words; rest E12FFF1E (`bx lr`) | see below |

0x793B4 has exactly two callers, the two words changed above; no literal and no pointer leads into it. The tail 0x795B0-0x795B8 is shared with
0x79E5C and stays. [R] Hook, 84 instructions and 4 literals (old words: `patch_small.py` prints old and new for every address):

| From | Words |
|---|---|
| 0793B4 | `E92D47F0 E24DD010 EB013326 E59F713C E2470018 EB01DECA` |
| 0793CC | `E3500001 1A000049 E5968064 E5970000 EBFFF5E2 E5868064` |
| 0793E4 | `E59F111C E5919000 E591A004 E3500000 1A000040 E35A0601` |
| 0793FC | `8A00003E E59F1104 E5970000 E5911000 E7911100 E3A00020` |
| 079414 | `E3A02000 EB01E1E1 E3500001 1A000035 E1A00009 E3A01000` |
| 07942C | `EB01DF14 EB021164 E1A05100 E2855101 E1A00005 E1A0100A` |
| 079444 | `EB01E2ED E1A04000 E3A00020 EB01E2A8 E3540001 1A000027` |
| 07945C | `E1A00005 E28D1004 E3A02000 EB08279D E3700001 0A000021` |
| 079474 | `E1A03820 E1A02800 E1A02822 E312000F 03130007 1A00001B` |
| 07948C | `E59F407C E5845000 E584A320 E5843708 E5842A28 E3A00002` |
| 0794A4 | `E5C40640 E596905C E5D60041 E58D0000 E5970000 E3A01000` |
| 0794BC | `EBFFF532 E586905C E1A05000 EB0132E3 E3550001 1A000009` |
| 0794D4 | `E3A00000 E5860068 E586006C E5942A28 E5943708 E58D2010` |
| 0794EC | `E58D3014 E59D002C E2800048 E58D002C E28DD010 E8BD87F0` |
| 079504 | `C14093E8 C1409628 C09B0498 C14020AC` |

In words: `bl 0xC605C`; file must be a JPG (0xF0EF8(0xC14093D0) = 1); `0x76B6C(position in the folder)` must return 0; length at most 1 MB; open with
0xF1BA4(0x20, file, **0** = do not read the header again), seek 0xF1084, read 0xF2000 to the usual buffer (0xFD9C8() * 4 + 0x40000000), close
0xF1EF8(0x20); size from 0x2832E4 (height << 16 | width); width a multiple of 16 and height of 8 (the official test of 0xBDC5C); fill 0xC14020AC (+0 buffer,
+0x320 length, +0x640 = 2, +0x708 height, +0xA28 width); 0x7698C; put the size of the big picture back; `bl 0xC605C` again, so that nothing can take
the small picture for the big one.

Registers at entry: r4, r5 = size of the big picture, r6 = 0xC1403E38, r7 (and r10 in 0x7A0BC) belong to the caller. Changed on success: r4, r5 only.

### What was checked [E], scripts in section 8
- One swipe on the synthetic card, real exFAT code, type job + picture job: `swipe.py`

| | official | proposal A |
|---|---|---|
| M1 picture, card commands | 5 + 77 = 82 | 5 + 15 = 20 |
| sectors | 68 + 18564 = 18632 | 68 + 568 = 636 |
| decoded and scaled | 5184x3888 | 1440x1080 |
| files opened | 2 | 3 |
| other camera / 50 MP test file | 39 / 45 commands | 48 / 54 commands (9 more, 132 sectors) |

- Second picture sizes. The camera's table 0x54B4A8 (reader 0xF6EF8, called from the shooting code) has 4:3 1440x1080, 3:2 1616x1080, 16:9 1920x1080, 1:1
  1080x1080 [R; that it is this picture: I, it fits 4:3 files]. Tested with these sizes, normal, first and info view, and a portrait shot: `shapes.py`
  - 4:3, 16:9, portrait: same place and size on the screen as the official picture. [E]
  - 3:2: 718 instead of 720 pixels wide (info view 444 instead of 448). [E] The rest stays black. [I]
  - 1:1: 1080 is not a multiple of 16, so the hook leaves it to the official way: no gain, no risk. [E]
- Faults: no JPEG at the place, file cut off, wrong offset, wrong length, damaged or foreign MPF block, open error, read error, decoder error. All ten
  cases end with a picture, the nine faulty ones by the official way with the full size. `faults.py` [E]
- State afterwards: file closed, header variables as after an official view. Different are only caches, work areas and "nothing in memory" instead of
  "big file in memory". Black-and-white and resize both forget the picture first and read the big one themselves (0x785B0 [E], 0x7759C [R]).
- Stack: 2500 bytes at most, the official job needs 2708. `stack.py` [E]
- Zoom after a small view: zoom start loads the big file, moving and zoom steps work on the full 5184x3888 picture, same counts as before
  (`zoomjob.py M1.JPG x`). Thumbnail page: same counts as before. [E]
- Decoder: same way through 0x2D091C and the same register sequence; only width, height and two line-length registers differ. `codec.py` [E]

### What could go wrong
- **The JPEG hardware was not run.** If the real small picture were decoded wrongly without an error report, the hook would not notice. Zoom would still be
  right. First test: some 4:3 pictures, then 3:2 and 16:9, a portrait one, then zoom, info view, thumbnails, delete.
- The real MPF block was not seen here, only its description. If its flags are different, 0x76B6C finds nothing and all stays as slow as today (plus 9
  commands). This can be checked without the camera: copy one M1 file into notes/tmp_pb_show/jpg/ and run `mpf_locate.py NAME`; it must print "ret 0".
- Zoom start is as slow as before, and is now noticeable by comparison.
- The hook sits in code of the running system, not in the start-up path: it runs only when a picture is shown. A mistake could hang playback, not the start. [I]
- No overlap with the film patch (0x3E5B98-0x3E68A4) or with the words proposed in pb_wait.md and pb_card.md. [R]

### Variants
- **A2, optional, for other cameras' files**: if there is no second picture, take the EXIF thumbnail (offset +0x54, length +0x18). 91 words, `hook(thumb=True)`.
  Pictures of other cameras then cost 16 commands and 220 sectors instead of 39-45 and 7600-9100 [E], but show 160x120 blown up to the screen: very blurred. Zoom still
  loads the real picture. **Not recommended** unless those files have to stay on the card.
- With W2 of pb_wait.md (no slide) the view uses flag 0. Tested here, works the same. [E]

## 6. Smaller ideas

- 512 KB pieces (pb_card.md) help everything that is still read completely: zoom start and other cameras' files.
- Skip the second header reading: 0xF9320 E3A02001 -> E3A02000. Saves about 4 commands per picture, but other users of 0xF9284 rely on that reading.
  **Not recommended**; proposal A avoids it for M1 pictures anyway.
- Read ahead: not needed with proposal A, and there is only one worker task.
- Small picture first, big one later: does not make stepping faster, because the page ignores input until the last job is done.

## 7. How to turn counts into time

time = commands x t_cmd + bytes / rate + pixels / decoder rate + source pixels / scaler rate + 64 ms slide. The camera's values are unknown. [U]
With the assumptions of pb_card.md (0.3 ms, 45 or 22 MB/s): reading 240-450 ms today, 13-21 ms with proposal A. If decoder and scaler handle 100-200
megapixels per second [I], they add 200-400 ms today and 15-30 ms with A. So about **0.5-0.9 s per swipe becomes about 0.1 s**, slide included. [I]
To measure: film the screen (pb_wait.md), or read the 1 ms clock 0x196704 at 0x79764 and at 0x254E8.

## 8. Not established

- Speed of the JPEG hardware and of the scaler. The wait limit of 2000 ms says nothing about the real time.
- Whether the hardware decodes the camera's own second picture correctly (expected: written by the same hardware, same kind of request).
- The exact MPF bytes of a real M1 file.
- Length and place of the built-in JPEG in DNG files; bytes read for the first frame of a movie.
- Where the picture of the automatic review after a shot comes from.
- With an HDMI display the output is larger; not tried.

## 9. Scripts (from the work directory, PYTHONUTF8=1), in notes/tmp_pb_show/

| Script | Shows |
|---|---|
| mkjpg.py | builds the synthetic pictures in jpg/ |
| cardjob.py | whole picture jobs with the real exFAT code, commands and sectors (x_fsemu.py, x_exfat.py are copies from tmp_pb_list) |
| swipe.py, swipe.py a, swipe.py a2 | type job + picture job: official, proposal A, variant A2 |
| patch_small.py | the hook, all words old -> new |
| cmp_small.py, shapes.py, faults.py | official against A: traffic, picture shapes, damaged files |
| state_diff.py, info_writes.py, stack.py, edits.py | variables left behind, stack, black-and-white after a view (its resize line only shows that the save step refuses a call without a prepared picture) |
| gui_next.py | jobs sent by next/previous for each file type |
| zoomjob.py FILE [x] | zoom start, move, zoom step; with a second argument: with proposal A |
| filekinds.py | type job for files that are no ordinary camera JPG |
| appended.py, appended2.py, swipe_live.py | pictures with something appended (live photo) |
| grid.py | thumbnail page |
| codec.py | decoder request up to the hardware registers |
| hdr_stats.py, mpf_locate.py, locate_cost.py, tail_test.py | header reading, search for the second picture |
| job.py, emu_fs.py | the same jobs without file system code (fast) |

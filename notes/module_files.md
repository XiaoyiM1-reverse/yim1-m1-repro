<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/xh/files/report.md -->

# Earlier photos and new files: 2-in-1 and contact sheet

Marks: [E] ran in the emulator, [R] read in the disassembly, [I] inferred, [U] unknown.
"+X" = place in the DRAM: the CPU sees 40000000+X (not cached) or C0000000+X (cached), the hardware takes X, 40000000+X or X >> 2.
Whole-camera simulator = official kernel, official program with 3.2-f2, our module, a card image. Image processor, scaler and JPEG hardware are stand-ins there: they really
read and write the simulated memory, but their times and the behaviour of the real chip are not proven by it.

## 1. Short answer

**Yes, both work, without flashing.** A prototype runs in the whole-camera simulator [E]:

- **2-in-1 at the second photo**: photo 1 is saved as always and its 3:4 middle part stays in memory; after photo 2 a third file appears: 5184 x 3456, both pictures side by side,
  white line, next number, right EXIF size, small picture 1616 x 1080 and thumbnail. Both single photos are unchanged. Tested with 4:3, 3:2, RAW+JPEG, all size limits of the quality
  setting, two pairs with a contact sheet between them, and with Live Photo on (the clips stay with the right photos).
- **Contact sheet**: a job in photo mode, live view running, reads the 1440 x 1080 (1616 x 1080) picture that every M1 photo carries, decodes it, scales it into its cell, and saves
  the sheet as a normal new photo. Tested with 3 and 6 photos.
- **Room**: nothing of 10 MB or more is free all the time as shipped. But the photo's work area is 317 MB, and its end is a number in the program that is read
  again at every press. Lowering it to +18E00000 gives us **49 MB** that no photo touches [E]. It costs a quarter of the burst buffer (283 -> 212 MB for JPEG/RAW data).
  **Not with 50 MP pictures: with the lowered end no photo came within 20 s, the program waits for room [E]; as nothing frees that room, it probably waits for ever [I].** So 2-in-1 has to be off and the old end back in place at that size.
  Without any change 7.0 MB are free at +2400000 (enough for one JPEG of that size).
- **Two mistakes of the first version, corrected**: (1) the place needed for the JPEG depends on the quality setting (5, 10 or 15 MB); with "Fine" the first version wrote over
  pictures that the live view uses. (2) The 50 MP freeze above. Both are in section 9. Use only the present `two.c`, not older copies of it.
- **Safest and fastest way for 2-in-1: in photo mode, at the second photo, picture kept in memory.** From two photos in playback it is possible too, but slower (two whole files
  to read and decode) and not tested; do it later.
- The official "edit and save as new" chain of the playback can be reused in playback. In photo mode it is simpler to give the official save task one more message.

Prototype: `notes/xh/files/fw/two.c` (253 lines), one changed line in `stamp.c`, two in `entry.c`, five in `clip.c`; built by `notes/xh/files/build2.py`, run by
`notes/xh/files/two_sim.py`. It is a proof, not finished code: no switches, no order R-L, no line patterns.

## 2. Memory in photo mode

| Area | Size | Who, when | For us |
|---|---|---|---|
| +1C00000..+1DFFFFF | 2 MB | 29010 hands it out as a buffer [R], user not followed [U] | no |
| +1E00000..+1E008FF | 2 KB | start and error log, always [R]; changes with a photo [E] | no |
| +2000000..+23F4863 | 4 MB | 20 tables of 207,360 bytes and a header (2FC90, 92A44, B4F7C..B7454), always [R] | no |
| **+2400000..+2B01FFF** | **7.0 MB** | only a 4K movie (+1E00000..+35A1000) [E moviemem.py]; no address in the program points into it [R]; unchanged by a photo with live view before and after [E] | **free all the time except 4K movies.** Wi-Fi not checked [U] |
| +2B02000..+2EF3FFF | 4 MB | file lists of card and playback (names +2B7F400, order +2CE7000) [R] | no |
| +2EF4000..+353FFFF | 6.6 MB | screen planes, 720 bytes a line, and drawing lists [R] | no |
| +35A1000..+5549FFF | 31 MB | live view, 4 slots of 7EA000 [E] | no |
| +4625800..end | 317 MB | photo: raw +4625800, picture sets +70B9800 / +972B000 / +9A22800, next sets behind them (+774F800 / +9DC1000 / +A0B8800), JPEG and DNG data from +C39E800 on, rising from photo to photo [E] | only between photos, not safe |
| end | - | five numbers in the program: 8F9BC, 908C8 (bytes), 9D55C, 9F3AC, 911E8 (>> 2). Official 1D54E400, 3.2-f2 1D203C00 | **lower it** |
| +1BCEB400..+1BE3CBFF | 1.3 MB | scratch of the playback edits (FB57C, FB6BC, 646C4, 61588) [R] | no |
| +1BE3CC00.. and +1CE0EC00..+1D203BFF | 5 MB | pictures of sliding pages, also in the live view [R] | no |
| +1D203C00..+1D54E3FF | 3.3 MB | our Live Photo ring | in use |

**When the five numbers are read** [E]: 8FA8C (layout of the work area) and 906C8 (room for JPEG) run at every half press and every press; the first photo after the change already
used the new end. So the module may set them when 2-in-1 or film mode is switched on and put 1D203C00 back when it is switched off. Change them only while no photo is on its way
(tasks 120D0C, 121930, 121D34 rest; `rests()` in clip.c) and only after checking that the old value is 1D203C00.

**What moves with the end** [E, ends 1D203C00, 19200000, 18E00000, 18800000]: the record of the photo always lies at end - 40CF88 (4:3 JPEG; a few bytes lower in other modes), so the last 4 MB below the
end hold records. Nothing above the end was written, whichever end was set.

**Which sizes allow the lower end** [E]:

| Size | End 18E00000 | |
|---|---|---|
| 20 MP, all quality limits, RAW+JPEG | works | runs fin43, fin32, new32super, memraw |
| 16 MP | works | run mem16 |
| **50 MP (size code 10 in C140113D)** | **no photo within 20 s [E], probably never [I]** | run mem50; works with 1D203C00 (ref50) and with 1C800000 (mem50b), the limit between them was not looked for |
| HDR, panorama, multi exposure, movie, time lapse | not tested [U] | put the old end back there |

**Reserved area of the prototype, +18E00000..+1BCEB3FF (0x2EEB400 bytes = 49 MB)**:

| Part | Place | Room |
|---|---|---|
| canvas 5184 x 3456, 4:2:2 | +18E00000 | 0x222C000 (35.8 MB) |
| small picture 1616 x 1080 | +1B02C000 | 0x355000 |
| thumbnail 160 x 120 | +1B381000 | 0xA000 |
| JPEG: header (0x7A53 bytes used) | +1B38B000 | 0x68C00 |
| JPEG: small picture (limit 40000 or 48000, plus 24D) | +1B3F3C00 | 0x49000 |
| JPEG: thumbnail (limit 2849) | +1B43CC00 | 0x3000 |
| JPEG: main picture, last, limit cut to 8AA000 = 9.1 MB | +1B43FC00 | 0x8AB800 |

The contact sheet uses the same canvas and +1B38B000..+1BCEB3FF for its file buffer, the decoded small picture and its own JPEG.

[E] With Super Fine and RAW+JPEG, two photos, no byte of +18E00000..+1D54E3FF changed (run memraw). **Who destroys the area**: playback (+19980400, +19984C00, +19D5B400, +1AD2D400 [R]),
movies (ring up to +1BCC0C00 [E]), switching off. So a waiting first picture is lost after playback or a movie: note a few hundred words of it in the module's own variables and compare
them at photo 2; if they differ, start the pair again.

One 3:4 picture in full size (2916 x 3888, 22 MB) also fits. A canvas of 5824 x 3888 (no reduction at all; width a multiple of 16) would have to start at +184FB800 [I, not tested].

## 3. Decoding a photo with the official functions

| Function | Arguments | Result |
|---|---|---|
| **2D08AC** request to the JPEG service | r0 = 6 words, all 0; r1 = 5 words {source +X, target +X, 0,0,0}; r2 = 19 words, word 6 = width, word 7 = height of the output, rest 0; r3 = 2 words | returns when done; r3[0] = 0 ok [E] |
| 2D170C | (source +X, target +X, w, h), same with defaults taken from playback variables | 0 ok [R]; use 2D08AC in photo mode |
| 2832E4 | (address of the JPEG with 40000000, byte*, 0) | height << 16 \| width, FFFFFFFF = no JPEG [E] |
| 116C40 | (0, w, h) loads and decodes the current playback picture | playback only [R] |
| F06D0 / 1ACAC / 1AC3C | open(h[4], path, 0) / read(h, to, n), h[3] = bytes / close(h) | 0 ok [E] |
| **3155B8** seek | (h, 0, u32 result[2]) with h[1] = offset, h[2] = 0 before the call | the next read starts there [E] |

- Output: 4:2:2, one word = 2 pixels (Cb, Y left, Cr, Y right), line = width. The file must lie at 40000000+source (write through the uncached address).
- **Full size uses only the JPEG block 301B0000 (way 27FBA0). Every other size (1/2, 1/4, 1/8, part of the picture, other line length) goes through the image processor**
  (2801D8 / 281B7C: registers 3020xxxx, 3024xxxx, 3025xxxx, 3026xxxx, 3018xxxx, 301Axxxx) [E]. The live view uses that processor. **So in photo mode decode only in full size
  and reduce with the scaler 2C9BD4.** Condition for the direct way: width a multiple of 16, height a multiple of 8, output = size of the JPEG [R].
- Reduced decoding (word 4 = line length, words 0, 1 = part, words 6, 7 = output) is any size, not only 1/2, 1/4, 1/8. Playback uses it for pictures above 25.5 MP (76B04) [R].
- The service has two engines and a queue; a request from the worker task went through while the live view and the Live Photo recorder were running [E for the program, U for the chip].
- A whole 20 MP photo needs 40.3 MB decoded plus the file: does not fit into photo mode beside the canvas. The small picture (3.1 MB) does.

**The small picture in every M1 file**: the file is header (0x7A53 bytes) | main JPEG | 0x64B bytes | small JPEG. Places in the header are fixed [E, 6 files]: "MPF" at 0x680C; length of
the small JPEG at 0x6856, its offset at 0x685A, counted from 0x6810; EXIF width at 0x570, height at 0x57C (32 bit, little endian). SOI + EXIF + MPF = 0x7808 bytes.

## 4. Writing one more photo from the module

**Way A, photo mode: one more message to the save task 121D34** (this is what the prototype does) [E]. The save task makes the next number and name, the directory entry, the list entry, the
counters, the "photos left" display and the handling of a full card, and never two files at once.

1. `1985A8([C140E864], &m, -1)` gives a block of 0x2D words; clear it.
2. m[1] = 1; m[2] = time in seconds. Table 1 begins at m+C: word 0 = 0 (JPG), words 1..7 = addresses of the parts, words 8..14 = their lengths. Table 2 at m+48 stays 0.
3. m+84 = argument, m+88 = function, called in the save task when the file is on the card (memory is free again).
4. `11BC98(m+C, 0)` counts the bytes that wait; `11BF98(m, 1)`; `199874([C140E790], m)` sends. The block goes back by itself. At the end the count of waiting bytes was 0 again [E].

Inside, for every table: F1BA4(1, 0, 0) creates the file with number [C1409404]+1, F3AA0(address, length, so far) per part, F1EF8(1) closes [E].

**EXIF, small picture, thumbnail**: call the official file builder **121388** a second time with the record of the photo just finished, changed for that moment [E]:

| Place | What | For the new file |
|---|---|---|
| r0 | table to fill | m + C |
| record +BF0 / +BFC / +C00 | main picture: address, width, height | canvas, 5184, 3456 |
| record +C70 / +C7C / +C80 | small picture | ours, 1616, 1080 |
| record +CF0 | thumbnail 160 x 120, line 160 | ours, 106 lines of picture, black above and below |
| record +113C, +1140, +1144, +1148 | where header, main, small, thumbnail JPEG go | our own places from section 2 |
| record +290 (= opt+70) | size limit of the main JPEG, kept by the official quality search | lower it to 8AA000 if it is higher. Proven with 200000: 2.58 MB became 2.23 MB, second pass included [E] |
| record +304, +378 | limits of small picture (40000 / 48000) and thumbnail (2849) | leave |
| record +228, +22C | size that EXIF shows | 5184, 3456 (forgotten first: 4:3 photos then said 3888) |

**The main limit depends on the quality setting** (word C1401078 = UI+4, read at 927B0; 7FE00 -> 80090 -> 9CC54) [E]. Names of the values [I]:

| Value | Ratio | 5184 x 3888 | 5184 x 3456 |
|---|---|---|---|
| 1 and others (Normal) | 1/8 | 4CF000 = 5.0 MB | 446000 = 4.5 MB |
| 2 (Fine) | 1/4 | 99D000 = 10.1 MB | 88B000 = 9.0 MB |
| 3 (Super Fine) | 1/2.7 | E3D000 = 14.9 MB | CA8000 = 13.3 MB |
| 7 | 1/12 | 335000 = 3.4 MB | 2D9000 = 3.0 MB |

The official places lie exactly one limit apart. Never copy their distances into our area. With our cut the 2-in-1 picture has the full room of "Fine"; "Super Fine" gets less.

Put everything back afterwards (limit included); the caller releases the picture sets with the old addresses. Exposure, date, lens, orientation come from the second photo. If the picture is built for an
upright viewer, set the orientation [record+A50]+B2C to 1 for the second call [I].

**Way B, playback: the official edit chain** [R, not run]. Worker jobs are posted with 26C8C.

| Step | Function |
|---|---|
| choose a picture | F6D2C(index), F6DF0(), 75F78(index) = 1 ok; index now in C14093C4 |
| load and decode it | C605C() (forget), C14C7D4B = 1, 116C0C(0) = 0 ok, C14C7D4B = 0. File at +A58C800, picture at 5D3E4(1) << 2 = +74E9000, size in C1403E38 +5C, +5E (16 bit) |
| change it | 78244(kind, flag): size from the table C09B2E40 with the scaler, or black-and-white 71E38 (called at 783E0) |
| build the new JPEG in memory | 72BF0(5 = size, 6 = others, block) -> FCBB4; result C14011D4: +0 address, +320 length, byte +640 = 1 |
| save as a new file | 7808C(kind): new name (72068), F1BA4, F3A30(address, length), F1EF8(1), dates of the original (71FE4), F28CC, 2C338, 32E78; 1 = ok, 6 = error |
| RAW to JPEG | job 78848 -> CF0B8 -> 965D0, same end |

Correction: 9E81C does not belong to the playback. It is a special shooting mode (byte UI+D0 = C1401144, called from 9F524); it writes through FA51C -> FA3CC -> F9EC0 -> F9BB8. F9BB8 is the
common JPEG maker (quality search, main, small, thumbnail) that 121388 uses too. Nothing there is needed for us.

## 5. 2-in-1: design A, at the second photo (recommended, runs in the simulator)

**Hook**: only the word **121AD4** (photo encoder task 121930, `blne 121388`), which stamp.c already owns: after stamp_photo jump to `two_jpeg` instead of 121388. No new hook. `two_jpeg` has
the seven arguments of 121388 as a normal C function.

1. Call 121388 as always: the single photo is ready, look and date included.
2. If 2-in-1 is off, or record+118C = 0 (not a sensor photo), or the size is unusual: return.
3. Scaler 2C9BD4: 3:4 part from the middle -> 2592 x 3456 into the left or right half of the canvas (word 10 = right gap, 11 = left gap, the rest of the line of 5184). In 3:2 photos the part is
   exactly 2592 x 3456: a copy without loss. In 4:3 it is 2916 x 3888, reduced to 89 %.
4. Photo 1: remember "one half waiting", return. The photo is saved as usual.
5. Photo 2: draw the line (48 pixels, processor), scale canvas -> 1616 x 1080 -> 160 x 106, call 121388 again (section 4), send the message, put the record back, return.

States: off -> waiting for 1 -> waiting for 2 -> (file on its way) -> waiting for 1. Order R-L = the other half first. Patterns and colours of the line: other rectangles in step 5. With a 3:4 upright
mode the source is simply the whole picture.

The new file gets the number **before** photo 2, because our message goes out first. To have it behind, keep the message and send it from a hook at 121C08 (`bl 11BE48`, runs right after the photo's
own message) [I].

**Live Photo**: clip.c counts the messages of the save task. Ours must not count: in `next_came`, when m+88 is our function, set `current = ~0` and return. With this both photos kept their
clips [E]. Any other count of saved photos (roll counter) needs the same rule.

**One file at a time**: count what was sent and what `m+88` reported as written; before using the JPEG area again wait until both are equal (`out_free`, at most 5 s, in the encoder task). The
contact sheet has to count in the same way. With normal gaps between the photos the wait was 0 [E].

**Date**: stamp_photo prints it at the lower right corner of the whole 4:3 or 3:2 picture; the 3:4 cut from the middle removes it. For 2-in-1 (and for every upright 3:4 mode) it has to be
printed inside the cut part, or into the canvas after scaling. [R, seen in the crop numbers; not solved in the prototype]

**Room**: 49 MB as in section 2. Cheaper variant, not needed: keep photo 1 as JPEG in +2400000 (7 MB) and decode it at photo 2 [I].

## 6. 2-in-1: design B, from two photos in playback (later)

One job in the worker task: choose A, load and decode (section 4, way B), scale its half into a canvas; the same with B; canvas back to +74E9000, size into C1403E38 +5C/+5E and C150F3C8 (+0 w, +2 h); then
784DC(2) = build and save. EXIF then comes from B. Canvas: +D000000..+19980000 has no author in playback as far as addresses in the program show [R], to be tested. The reserved area of photo mode is
**not** free there. [R/I, nothing of this was run]

| | A: at the second photo | B: in playback |
|---|---|---|
| reads from the card | nothing | two whole files, 2 x 5..10 MB |
| decoding | none | 2 x 20 MP |
| quality | from the finished picture, compressed once | compressed twice |
| time | about 0.4-0.5 s in the encoder task, live view already back | about 2-3 s [I] |
| tested | yes [E] | no |
| can break | the free block (section 9) | playback state, lists, screen messages |

## 7. Contact sheet

**Use the small pictures, not the thumbnails.** 160 x 120 gives a sheet of 1920 x 720 for 72 photos, and with 3:4 only 90 x 120 per photo. The 1080 lines of the small picture are enough for cells up to 768 lines.

| Roll | Grid on 5184 x 3456 | 3:4 picture in the cell |
|---|---|---|
| 36 | 9 x 4 (576 x 864) | 540 x 720 |
| 54 | 9 x 6 (576 x 576) | 396 x 528 |
| 72 | 12 x 6 (432 x 576) | 396 x 528 (tested) |

Order [E]: `file_job` posts a job into the worker task. Per photo: open, read 0x7808 bytes, check "MPF", seek, read the small JPEG (up to 512 KB), close, 2832E4, 2D08AC full size, 2C9BD4 into the cell.
At the end `hw_jpeg` (FABF4) for the canvas and the save message with two parts: header of the first photo (0x7808 bytes, sizes at 0x570 / 0x57C changed) and the JPEG without its first 2 bytes. The
prototype turns the MPF segment into an unused one, so the sheet has no small picture and still shows the thumbnail of the first photo. Better for the final version: make both with
the scaler and FABF4, put the thumbnail (at most 0x2800 bytes) into its place in the header, the small JPEG as part 3, and correct length and offset at 0x6856 / 0x685A.

- Background: black needs all words 80008000, white 80FF80FF. Use the 2D fill 211D94, not the scaler (the prototype enlarges a black thumbnail, which the real scaler may refuse) and not the processor (9 million words).
- The names of the roll have to be on the card (a list file, one name per photo, written with the photo): the camera may be off between two photos. Folder C14038D4 and name C14093F0 are right at 121EB4 (`file_closed`).
- Memory: the canvas of 2-in-1. So film mode and 2-in-1 share it; the sheet destroys a waiting first half (the prototype then starts the pair again; a pair after a sheet works [E]).
- The job may stop after every photo and go on later: only the canvas has to stay.

Costs for 72 photos: 25 MB and about 700 card commands = 0.8-1.3 s, 112 MP decoding 0.6-1.1 s, scaling 0.3-2 s, encoding 0.2-0.3 s, saving 5-8 MB 0.2-0.4 s: **about 2-5 s** [I]. EXIF
thumbnails instead: 6.8 MB, about 0.5 s. In the simulator 3 photos took 0.37 s, 6 photos 0.54 s: 0.055 s per photo and 0.2 s for the end (hardware times there are assumptions).

## 8. Time per photo

| | Simulator | Remark |
|---|---|---|
| photo 1 of a pair | + 28 ms | one scaler run |
| photo 2 | + 31 ms scaler and line, + 57 ms small pictures, + 268 ms second encoding = 0.36 s | all in the encoder task; the live view is back before it starts |
| writing the third file | + 0.12-0.17 s (3-4 MB) | the real card may need 0.2-0.4 s |

Size and scaler times of the stand-ins are not measurements.

## 9. Dangers

1. **Only 4 message blocks** (pool [C140E864], count in C1513978 = 4 [E]). The encoder takes its block without waiting and calls the error stop 1F2C8(D7) if there is none [R]. Our extra block can bring the
   fifth. So: take ours only while the save task rests, and do not let the next photo begin until our function (m+88) has been called. The "pull the lever" gesture is the natural place for this.
2. Bursts, time lapse, HDR, multi exposure (scene word C1401174, read by 11BA28, value 1F is compared at 11B3E8; special mode byte C1401144) [R] must switch the pair off; the prototype does not check this.
3. **50 MP with the lowered end: no photo within 20 s, for the user a frozen camera** (section 2) [E]. The prototype sets the end always and has this fault. The final module must check size code 10 at every half press,
   put 1D203C00 back and switch 2-in-1 off, or block the size menu. The same for every mode that was not tested.
   Do not touch the five numbers while a photo is on its way.
4. Playback, movie, power off destroy the canvas: check the noted words before use.
5. Never decode with scaling while the live view runs (section 3).
6. **JPEG room and quality setting**: fixed places and the cut limit of section 2 are necessary. With the official distances and "Fine" the small picture and the thumbnail went to +1C188C00 and
   +1C1C8C00, into the pictures of sliding pages (+1BE3CC00..), and the simulator still said "ok" (run old43fine) [E]. `two_sim.py` now reports a fault if any part leaves our area.
7. The record is changed for the second call: put it back on every way out, also on errors.
8. Card nearly full: each pair needs 5-10 MB more than the camera's own count says. Check free_bytes (F3DCC) first.
9. Stack: encoder task 5,676 of 16,384 bytes used, worker 6,256 of 21,504, save task 3,820 of 16,384 [E].
10. Module variables: 3,880 of 4,096 bytes used with the prototype. The next feature needs a bigger variable area.

## 10. Only the real camera can show

- whether +18E00000..+1BCEB3FF really stays untouched (screen, Wi-Fi, focus hardware are not in the simulator): write a pattern, take photos, open the menu, compare
- speed of scaler, second encoding, card; whether the live view stutters during the 0.4 s
- whether the JPEG block decodes while the live view runs, and whether its clock is on in photo mode (2D091C switches it on itself with 250288(1, 1) [R])
- whether the scaler takes 2916 x 3888 -> 2592 x 3456 with a gap of 2592 (accepted lines so far: up to 3600 pixels [E, notes/pb_layers.md])
- how the camera's playback and the phone show the third file and a sheet without small picture
- in the simulator every press starts a new folder (604YICAM, 605YICAM, ..), also without our code: a property of the test card, but look at the numbers once

## 11. Files

| File | What |
|---|---|
| `fw/two.c` | prototype: `two_jpeg`, `sheet_job`, `two_install` |
| `fw/stamp.c`, `fw/entry.c`, `fw/clip.c` | copies of the sources in fw4/ with the small changes named above |
| `build2.py` | builds the module with two.c (copy of tools/build_next.py in memory) |
| `two_sim.py` | `python notes/xh/files/two_sim.py NAME asp=0 raw=0 live=0 shots=2 sheet=1` ; `memtest=1` compares the memory |
| `quality.py` | size limits for every quality value, calculated by the official functions |
| `limit.py` | who stores a given value in the simulated camera (used to find the limit) |
| `decode_ways.py` | which hardware a decoding size uses |
| `memlits.txt` | all addresses of the program that point into the picture memory |
| `runs/fin43*`, `fin32*` | **final version**: pair, contact sheet, pair; fin32 with Super Fine and Live Photo |
| `runs/new32super*`, `newcap*`, `mem16*` | Super Fine with RAW+JPEG (before the room of the small JPEG was raised from 48000 to 49000), forced small limit, 16 MP |
| `runs/memraw*`, `endA*`, `endB*`, `mem43*` | memory compared before and after photos, with different ends |
| `runs/mem50*`, `ref50*`, `mem50b*` | the 50 MP fault and its counter tests |
| `runs/old43fine*`, `old43q3*` | first version, shows the JPEG overflow |
| `runs/two*`, `sheet43*`, `final43*`, `four43*`, `raw32*`, `live43*`, `last32*` | earlier versions, same way of working, end 19200000 |
| `runs/view_final.png`, `view_two.jpg`, `view_sheet.jpg` | pictures to look at |

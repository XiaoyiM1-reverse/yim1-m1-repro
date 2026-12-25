<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/f4/date/report.md -->

# Date on the photo - report (folder notes/f4/date/)

Marks: [E] ran (simulator or emulator), [R] read in code or data, [I] inferred, [U] not established.
"+X" = place in DRAM (CPU 40000000+X uncached, C0000000+X cached, 0+X cached/executable). Hardware gets 40000000+X or X>>2.

## 0. The way of a photo (official program, 3.2-cn addresses)

- Three tasks behind each other: developer 120D0C (id C09B0688, mailbox C140E814, prio 13/14) -> encoder 121930 (C09B068C, mailbox C140E818,
  prio 15) -> saver 121D34 (C09B0690, queue C140E790, prio 16). Mails: 1999A4 = rcv_msg(box,&msg,timeout), 199874 = snd_msg(box,msg). [R]
- Mail: +4 state, +8 type (0xC = end, 0x12/0x13 = other jobs, else photo), +0xC = photo record. [R]
- Developer: 120E7C -> 11FF08(record) = the whole development, then 120EF0 `bl 199874` = mail to the encoder, only after 11FF08 has returned. [R]
- 11FF08: 11F748 (black borders by DMA), 1204A4 `bl 2BE848` = image processor for the whole still, afterwards 194380 = scaler 2C9BD4
  (makes the review picture 640x480 and the thumbnail 160x120 out of the 1440x1080 preview), 11FDB0 = shows the review picture. [R] [E]
- Encoder: 121AA8 `bl 121120` (DNG header + its embedded pictures) if record+54; then 121AD4 `blne 121388` (JPEG file) if record+4C with
  r3 = record, [sp] = record+BF0 (address block), [sp+4] = record+220 (size block). 121388 -> F9BB8 -> codec service. [R] [E]
- Order in the default photo [E] (trace1_single.txt): quality search 2C95A8 (kind 3, reads the main picture), then 2BE1C8 = MAIN picture 5184x3888,
  2BD084 = preview 1440x1080, 2BD888 = thumbnail 160x120.
- Main and preview may be encoded several times from the same source (when too long: lower quality), so the source must stay as it is until the end. [R]

## Default photo, 4:3 largest, JPEG fine, simulator (trace1_single.txt) [E]

| picture | YUV source | size | bytes a line | JPEG target |
|---|---|---|---|---|
| main | +70B9800 | 5184x3888 | 10368 (= 2 bytes a pixel, line = width) | +C3FF400 |
| preview | +972B000 | 1440x1080 | 2880 | +C8CE400 |
| thumbnail | +9A22800 | 160x120 | 320 | +C90E400 |

main ends exactly where the preview begins (70B9800 + 5184*3888*2 = 972B000).
Record fields: +BF0 main {address; +C w; +10 h}, +C70 the same for the preview, +CF0 the same for the thumbnail, +D70 for the DNG preview,
+A50 = pointer to the shot information.

## 1a. Order of the samples - IMPORTANT: not "Y Cb Y Cr" as older notes say

[R] The official program has a software version of its scaler (26EA28, reached from 2C9BD4 when request byte +75 = 1). It reads and writes the same
packed 4:2:2 memory as the hardware scaler. One 32-bit word = two pixels:

    bits 31..24 = Cb,  23..16 = Y of the LEFT (even) pixel,  15..8 = Cr,  7..0 = Y of the RIGHT (odd) pixel
    = bytes in memory (little endian):  [0] Y right, [1] Cr, [2] Y left, [3] Cb

- which Y is left: 26EE04..26EE78: for an even x the left sample is `ip<<8>>24` (bits 23..16) and its right neighbour `ip & FF`; for an odd x the left sample
  is `ip & FF` and the neighbour bits 23..16 of the NEXT word.
- which chroma is which: 26F060..26F1F8 is the matrix BT.709 -> BT.601 (constants 0.10156, 0.19607, 0.98987, -0.1105, -0.0725, 0.98338). The known
  matrix is Y += 0.1016 Cb + 0.1961 Cr. The factor 0.10156 is applied to the byte of bits 31..24 (= Cb), 0.19607 to bits 15..8 (= Cr). No doubt possible.
- second, independent place: 12D04 converts R,G,B into {Y, Cr^80, Cb^80}; 4B098 packs that as Cb<<24 | Y<<16 | Cr<<8 | Y and 4AF2C fills a 1920x1080x2 picture with it.
- the 8-bit format is the same way round (first pixel in bits 31..24).
- Range: 12D04 (77R+150G+29B)/256 and YCMAT (1225+2404+467 = 4096) = full range 0..255, black = 80008000 (11F6B0, 649D4). [R]
- [E] order_test.py runs the official software scaler (26EA28) in tools/armemu.py: a luma ramp doubled in width only rises smoothly with "left pixel = bits 23..16";
  one-colour tests show the 709->601 matrix acting on bits 31..24 as Cb and on 15..8 as Cr (conversion 2: Cb 228 -> Cb 226, Cr 120, Y 100+9.8*... ; Cr 228 -> Cr 226, Cb 116, Y 109).

## 2. Is the picture finished when the encoder gets its mail? - YES, by everything the code shows

Way of the proof [R]:
1. 2BE848 (called at 1204A4 inside the developer task) is synchronous. Its still path 2BF110 `bl 2CD05C` loops over picture blocks with two pipelines (front 278D1C/27A8AC,
   rear = the one that writes the YUV output, 2794A8). The end of each block is taken by 279F64 (semaphore C09D9964) and 279FCC (semaphore C09D9968); the loop is left (2CDC48-2CDC58)
   only when "all front blocks done" (sp+2) AND "all rear blocks done" (sp+3). The other variant ([C1598AF0+206] != 1; 2CEF78.., 2CFBC0..2D00C8) ends the same way.
   The strip variant 2C0AB8 waits as well (24E04C start, 24E338 wait for C09D9964, later parts for C09D9968).
2. The semaphores are given by the interrupt routine of the image processor (247Bxx..247F48; 2AD880 reads, 2AD8E8 clears the pending bits): source 8 = register 3020010C bit 0 =
   "sequencer block 30200100 has ended" -> C09D9964, C09D9968 (and 994C, 9950, 9954, 996C). The sequencer is given the list of the DMA channels in use by 27C01C -> 2AC86C.
3. After the loop the makers read the picture themselves with the processor: if the debug byte C1596075 is set (26D028), 26CA9C writes "R2YO" (= main picture, address from request +C) and
   "R2YF" (= preview) to a file: at that point (inside 2BE848, before it returns) the picture is regarded as complete.
4. 1204A4 returns, then scaler (reads the preview), review picture, 120EF0 mail to the encoder. The JPEG hardware then reads the main picture with no further wait of any kind for the image processor.
What code cannot show [I]: that "sequencer ended" includes the very last write burst reaching the DRAM. But the official program itself relies on it microseconds later (scaler) and the mail comes
~28 ms later in the simulator (scaler + screen in between), so a date drawn in the encoder task is as safe as the official JPEG encoding itself.
=> The encoder does NOT follow the image processor in strips. Safe moment: from the mail to the encoder on, before 121388 is called.
5. JPEG hardware set-up [R]: 2C4448 -> queue C09D9A6C -> 2C4984 -> 2BE604 -> 2D06D0 -> 27F5E8 (DMA: source B[1], target B[0], line = (C[0] + C[2] + C[11]) / 2 words, top lines C[12], start address
   = source + C[11]/2 words + C[12] lines), started at once by 27FA50, then only "wait for the end". There is no register or field that couples it to the image processor.
   (C[6] = "split": the picture may come in two pieces; it is 0 for photos.) Formats A[0]/A[1]: 0 or 8 = 4:2:2 packed, 16 = 4:2:0. Photos use 0/0 = 4:2:2. Two pictures can run at once (two engines).

## 1b. Sizes and aspects the menu offers [E: sizes.py runs 7FE28 in the emulator; allowed values from the capability table, notes/tmp_net_ideas/caps_all.py]

Property 2 (resolution) allows the values 0, 2, 3, 5, 6, 7 = size codes 10, 0E, 0D, 06, 04, 01 (byte UI+C9 = C140113D; table 52A535). Property 3 (aspect) allows 0..3 = 4:3, 16:9, 3:2, 1:1
(table 52A53D = 00 02 01 03: code 0 = 4:3, 1 = 3:2, 2 = 16:9, 3 = 1:1, stored in C14011CC and C14C7D62). Property 8 (format) 0..2, property 1 (quality) 0..3.

| size code | 4:3 | 3:2 | 16:9 | 1:1 |
|---|---|---|---|---|
| 10 (50 MP) | 8160x6120 | 8160x5440 | 8160x4592 | 6112x6112 |
| 0E (20 MP) | 5184x3888 | 5184x3456 | 5184x2920 | 3888x3888 |
| 0D (16 MP) | 4608x3456 | 4608x3072 | 4608x2592 | 3456x3456 |
| 06 (8 MP) | 3200x2400 | 3216x2144 | 3200x1800 | 2400x2400 |
| 04 (3 MP) | 1920x1440 | 1920x1280 | 1920x1080 | 1440x1440 |
| 01 (VGA) | 640x480 | 624x416 | 640x360 | 480x480 |

## 1c. Where the finished pictures stand, per size/aspect/format [E: trace2.py, one simulated photo each; T = record+BF0/+C70/+CF0 always gives exactly the source the JPEG hardware reads]

All: 4:2:2 packed, 2 bytes a pixel, line = width x 2, no gaps, no top lines, read through 40000000+X. JPEG photo, single:
| size, aspect | main (address, w x h) | preview | thumbnail (always 160x120) |
|---|---|---|---|
| 0E 4:3 | +70B9800 5184x3888 | +972B000 1440x1080 | +9A22800 |
| 0E 3:2 | +70B9800 5184x3456 | +972B000 1616x1080 | +9A7F800 |
| 0E 16:9 | +70B9800 5184x2920 | +972B000 1920x1080 | +9B1F800 |
| 0E 1:1 | +70B9800 3888x3888 | +972B000 1080x1080 | +9965000 |
| 0D (16 MP) | +70B9800 4608x3456 / 4608x3072 / 4608x2592 / 3456x3456 | as 0E | as 0E |
| 06 (8 MP) | +70B9800 3200x2400 / 3216x2144 / 3200x1800 / 2400x2400 | as 0E | as 0E |
| 04 (3 MP) | +70B9800 1920x1440 / 1920x1280 / 1920x1080 / 1440x1440 | +972B000 640x480 / 640x424 / 640x360 / 480x480 | +97C1000 / 97AF800 / 979B800 / 979B800 |
| 01 (VGA) | +70B9800 640x480 / 624x416 / 640x360 / 480x480 | as 04 | as 04 |
| 10 (50 MP) 4:3 | +DAFC000 8160x6120 (image processor makes 5184x3888 at +13A3C600, the scaler enlarges it) | +160AE000 1440x1080 | +163A5800 |
| 10 16:9 | +C334000 8160x4592 | +1311E000 1920x1080 | +13512800 |
| 10 1:1 | +C2FC000 6112x6112 | +130AE000 1080x1080 | +132E8000 |
Other aspects than 4:3 (and RAW+JPEG): after 2BE848 a second pass 2C1FFC works over the main picture in place (scaler, 8 and 4 pixel wide seams), then preview, thumbnail and review picture are made
from it by the scaler. All of that runs in the developer task BEFORE the mail (120EF0) to the encoder.
RAW+JPEG (CAM+24 = 2): the encoder first does 121120 (DNG part: embedded pictures 3200x2400 at +9A2C000 and 160x120 at +C09D800, own memory), then 121AD4 with main +70B9800, preview +972B000, thumbnail +9A22800.
RAW only (CAM+24 = 1): 121388 is not called at all; DNG pictures from +972B000 (3200x2400) and +BD9C800.
Burst: two sets of memory in turn: main +70B9800 / +9A2C000 (JPEG) or +70B9800 / +C0A7000 (RAW+JPEG), preview +972B000 / +C09D800 or +972B000 / +E718800. The next image processor job starts
1.6 ms after the mail into the OTHER set; the third photo reuses the first set only after the mail of the second.

## 1d. Thumbnail, scaler, simulator limits (continued notes)
- [R][E] The thumbnail is made by the scaler hardware 2C9BD4 as SECOND output of the pass that makes the 640x480 review picture (+1DEFC400), out of the
  1440x1080 preview (sizes 04 and 01: out of the main picture). It is NOT taken from the live view, so it needs its own date.
  Scaler structure: +0 src>>2, +4 dst>>2, +8/+C source w/h, +10/+14 crop w/h, +18/+1C crop x/y, +20/+24 output w/h, +28 right gap, +2C left gap [I],
  +34 = 1 second output on, +38 its address>>2, +3C w, +40 h, +44 gap; +76/+77 format (0 = packed 4:2:2).
  Picture inside the 160x120 frame: 4:3 160x120, 3:2 160x106, 16:9 160x90, 1:1 120x120 with a gap of 20 pixels each side.
- [E] simulator limits: size 10 with aspect 3:2 (8160x5440) and HDR never reach the exposure (cause not established); RAW+JPEG 16:9 is stopped by the
  85 s real-time limit when the LIVE recorder is running.
- [R] Caution: 2BE1C8 = MAIN picture, 2BD084 = preview, 2BD888 = thumbnail.

## 4a. Who makes a photo record (callers of 11EE84 = fills the record that the encoder gets) [R]
| caller | function | job |
|---|---|---|
| 7E0A8 | 7DDFC | normal photo: single, burst, self-timer, interval |
| 93534 | 93518 <- EE3D4 | time lapse (record+11D0 = 1) |
| 9365C | 93570 <- F5D0C (task F5CA0) | older one-picture way; for UI+B9 = 31h (HDR) it leaves before the normal pipeline (9362C -> 93694) |
| 96708 | 965D0 <- CF160 <- 7891C | RAW development in playback ("RAW to JPEG") |
| 9C9B0 | 9C578 | live view start, only if C20E8()==1, call-back 11DD74 |
| C2BEC | C2874 <- 8B128 | old continuous way (UI+AC = 3, 9, 0A) |
- [R] The JPEG file builder F9BB8 has 3 callers: FA020 (F9EC0: HDR / panorama / playback edits, through FA3CC and FA51C), 121284 (DNG preview pictures,
  inside 121120) and 121574 (inside 121388 = the photo's JPEG). 121388 has ONE caller: 121AD4 in the photo encoder task.
- [R] HDR and panorama files are written by F9EC0 (95B0C <- F5DE0 in task F5D50 = HDR and the older ways; A0854 = panorama, 9E81C = edits), i.e. NOT by 121388.

## 3. Date, time and orientation of THIS photo
- [R] record+A50 = pointer to the information of this shot ("info"). A task of its own (11F590, id C09B0684, started by 11F614 out of the photo set-up 92AA8)
  writes at the exposure: **[info+0] = time in seconds since 1 January 1970 (local clock)** (11F5E8: 1491FC = read the clock, 109EE8 = to seconds) and
  **[info+B2C] = EXIF orientation 1, 3, 6 or 8** (C078C at 11F5F0 -> C07EC: 821E4(1,0)). Then it sets flag 2000h of [C140E71C].
- [R] 821E4: returns 1 when the setting "turn pictures" is off ([C140116C+22] != 1), else 95DB8(0) = table 52FAF0 = {1,3,6,8} [ C140116C+23 ]; the index was
  written a moment earlier in the same function (C07AC: 95DB8(1) reads the two position lines 2/0 and 2/1 through 125EBC -> 3, 6, 8 or 1).
- [R] The normal photo job waits for flag 2000h (7DDAC: 11F660) BEFORE it completes the record and before the developer gets its message: at 121AD4 both values are always there.
- [R] EXIF: 120F00 (called from 121388 -> 12274C for the JPEG, and at 121358 for the DNG) does 10F0E4([info+0], out+144) and copies the 12 bytes to out+150 and out+1C (three EXIF times),
  and [out+18] = [info+B2C] (orientation). So the EXIF values come from exactly these two words, in the same call that encodes the picture.
- [R] 10F0E4(seconds, u16 out[6]) = {year, month, day, hour, minute, second}; -1 gives zeros. It has no side effects and can be called by the module.
- [E] trace3.py (4 runs in the simulated camera): the orientation read at 121AD4 from [[record+A50]+B2C] is 6 / 8 / 1 and the EXIF tag 112h of the finished file on the card is the same number;
  with the setting "turn pictures" off it is 1 in both. The clock word is -1 in the simulator (clock not set) and the EXIF times are "0000:00:00 00:00:00": the stamp has to print nothing then.

## 2b. Burst: what protects a picture while it is being encoded [R]
- A set of picture memory (main + preview + thumbnail) is taken by the photo manager (task 11F120, queue C140E800) out of the mailbox C140E820 (11F298) and noted in record+114C.
  The set goes back into the mailbox only by the call-back record+11B4 = 11DFA8, which the ENCODER task calls at 121B0C-121B18, after 121388 has returned.
  11EFEC lets the next photo go to the developer only if the record has a set or [C151396C] (number of free sets) is not 0 (else it waits for flag 80h of [C140E72C]).
  => Two sets, a proper interlock. The time of the drawing can never make the image processor overwrite the picture that is being encoded; it only makes the chain longer by itself.

## 4b. Which of these jobs reach 121AD4 with "JPEG wanted" [R]
- Time lapse: the set-up 9647C writes P+910 = 0 -> record+4C = 0 -> 121388 is not called: no date, nothing to do.
- RAW development in playback (965D0): record+4C = 1, it DOES reach 121AD4. Mark: record+118C. 11D4D0 clears the new record (477h words), and only the jobs that expose the sensor write
  record+118C afterwards (929F4 at 92A28 for normal photo / time lapse / older one-picture way, C2C1C for the older continuous way). In the RAW development it stays 0.
  Condition in the stamp: record+118C != 0. [E] normal photo: +118C = +AE8 = 4D3F7838.
- HDR and panorama never reach 121388 (own file writer F9EC0).

## 6. The switch: official settings word 5C = C141108C is free
Same tests as for 5A and 5B (fw3/look.c, notes/f3/switch):
- [E] unused1.py: the only place in the firmware that names C141108C is the official store entry C09B3F5C {C141108C, 0, -1, 80000000, C141A010, 2}; the property has no descriptor
  (52AF64: 71 entries, 5C is not among them); caps_all.py: no slot in the capability table; ids1.py: no constant id 5C given to any of the 16 getters / setters.
- [E] store item 52AAD4[5C] = **8200001F** (this constant exists only in that table).
- [E] store4.py 5C (official code): setting it changes exactly five words (C14159BC copy, C1416A5C current, C141108C packed, C141A00C shadow, C1E0023C block); 2F8A0 commits;
  second and third start bring C141108C back; settings reset (43710, AD608) and a colour mode change leave it alone.
- Factory state is 0 = not "DATE" = off. Value 45544144h ("DATE") = on. The menu has to do what look.c does: write the word, A8D08(1, 8200001F), then commit 2F8A0().

## 7. The program (stamp.c, stamp_data.h made by digits.py) [E: draw_test.py = stamp_photo() of the built module in the function emulator]

Files: stamp.c, stamp_data.h; digits.py makes stamp_data.h (own digits, nothing copied from anybody); plus.py = build of the module with it (copy of fw3 in fw/, additions to build_plus.py made in memory);
yuv.py = pictures <-> words of the camera; draw_test.py = one call, count, crops.
- Hook: 121AD4 `blne 121388` (1BFFFE2B) -> `blne stamp_v`; stamp_v saves r0-r3, r12, lr, calls stamp_photo(r3 = record), gives all back, jumps to 121388. Two stack arguments stay where they are.
- stamp_photo(): word C141108C == "DATE", record+118C != 0, info = [record+A50]; date by the official 10F0E4([info]); nothing if the clock is not set; orientation [info+B2C]; then the three pictures of the
  record (+BF0, +C70, +CF0), each checked: format words 2 and 0, sizes 96..8191, inside the still work area.
- Shape: distance maps of three bars and the apostrophe (1190 bytes), put together once per photo into a map of the whole line on the stack (136 x 32 bytes); every pixel pair (big pictures) or pixel (short side
  below 2212) looks up its distance there, 128 values of light (512 bytes). Digits 21 points high, 1 point = 79/65536 of the short side = 2.53 %; right edge 50 points = 6.0 %, lower edge 44 points = 5.3 %.
  One digit months and days: place of the ten stays empty ('27  1  5).
- Light: brightness + 54 % of what is missing to white (never lower), colour drawn to Cb 63 / Cr 217 (dark) ... Cb 84 / Cr 146 (white), glow 5 points wide.
- Size: about 4.5 KB code + constants, no variables. Stack: see 5.

## 8. Whole camera (cam.py + check.py) [E]

What is real: the flashed 3.2-f2, its kernel, the module file loaded from the simulated card, the official development, encoder and save tasks, EXIF, file on the card.
What stands in: image processor = writes a photograph (pictures that are part of the camera's program, enlarged) into the two places and sizes the official request names, packed as proven in 1a; scaler and memory copy =
really scale and copy what the requests say; JPEG hardware = PIL encodes w x h x 2 bytes at the source address when the official program starts it. Clock and tilt sensor: fixed answers (109EE8, 125EBC).
- Switch off: file bit-identical to the file of the module without stamp.c (sha 7b001566145f1c50 both, 4,506,191 bytes); stamp_photo 15 instructions.
- 20 MP 4:3, orientation 1, 3, 6, 8: dates upright and complete in main, preview, thumbnail; decoded files against the same photo without date: 0 pixels differ outside the JPEG blocks of the box; EXIF equal.
- Time in the running system (150 instructions/us assumed by the simulator): 14.6 ms (1, 3), 17.6 ms (6, 8). Encoder stack: 6,960 of 16,384 bytes (2,344 without date).
- CORRECTION. An earlier line here said the simulator could not follow the official repetition of a preview that is too long. Wrong: my JPEG stand-in reported it as a hardware error (word +C = 1), 2BE580 then returns -1 and the photo fails.
  The driver (2D0824) gives the length at +8 and +C = 0; 2BD084 compares length with room at 2BD7B0 and goes back to 2BD66C with quality -10 / -5 / -1, at most 21 times. [R] Stand-in corrected; before that it lowered the quality by itself.
  The matrix below was therefore taken again with the corrected stand-in (first pass: x10 failed the comparison of its preview, because the date had made the 640x480 preview longer than its room and the quality differed).
- The date is drawn once per photo: the repetition is inside 121388; 121AD4 is its only call; the encoder's queue C140E818 has one sender of photos, 120EF0 (all other users: create, delete, wait). [R]
- MATRIX (matrix.py, corrected stand-in; 31 photos, each with and without date, 62 runs, all RESULT ok): sizes 0E 0D 06 04 01 x 4:3 3:2 16:9 1:1, size 10 x 4:3 16:9 1:1, orientations 1/3/6/8 mixed, 5 test photographs;
  RAW+JPEG at 0E in the four aspects. Decoded files compared with the same photo without date: 92 of 93 pictures (main, preview, thumbnail) have 0 differing pixels outside the JPEG blocks of the box, EXIF equal, all 4 DNG files bit-identical.
  - The 93rd picture (c3, preview 1080x1080) is NOT comparable: with the date it was 90 % -> too long for its room, and the official program took quality 80 instead of 90. In memory only the box had changed. This is a real effect, not one of
    the simulator: a preview (or a small main picture) that is just below its room without date can lose one quality step with it. How often: [U]; the date adds 0.8..1.2 KB to a preview (room 256 KB), 0.7..4.7 KB to a main picture.
  - Size code 10 with 3:2 (8160x5440): not tested in the whole camera, the simulator never reaches the exposure there (also without module; cause not established). Only the drawing function would be the same.
- The run without module file gives the same bytes as with module and switch off, followed by 1,399,217 zero bytes (the official saver's padding; the module's saver leaves it out, not related to the date).
- RAW+JPEG: five JPEG jobs instead of three: 121AA8 `bl 121120` encodes the pictures inside the DNG BEFORE 121AD4, so they have no date.
- WRITES (writes.py, function emulator, every single write logged and tied to the running print() call): [E]
  - all 24 sizes x aspects (8160x5440 too) x orientations 1/3/6/8 = 96 runs: every write is on the stack or in the picture being printed; changed pixels only in the box: 5.3 % (right) and 4.8 % (below) from the edges, 14.8 % of the short side long.
    Groups of 16 pixels are written back, so beside the light up to 15 pixels are rewritten UNCHANGED (in the thumbnail also across the line end); harmless as long as nobody else writes the picture at that time.
  - 800 records, 7 of 10 damaged at random (address, size, orientation, date, form): no write outside the named picture or the work area, no crash, at most 1.96 million instructions; all 222 undamaged ones got the date in all three pictures.
  - Limits: last possible address of the work area accepted, 4 bytes further refused. Widths that are not a multiple of 4 are refused (the camera has none). Years 2000..2099 are drawn.
  - (First version of this test was worthless: only 2 of 125 records drew anything, and it tied writes to pictures by address although pictures could overlap. Both corrected.)
- SWITCH / CLOCK: word 0, 1, 0x65746164 ("date" in small letters) -> no date, file bit-identical in all three (sha 8725f356d8e74ef0). Clock not set -> no date (EXIF time is zeros then), 78 instructions. [E]
- BURST (hold 1100 ms, 4 photos, 20 MP, LIVE off): exposures at 0 / 702 / 968 / 1235 ms with and without date; every file is finished 13..18 ms later (14, 14, 13, 18), it does not add up. Both memory sets (+70B9800, +9A2C000) get
  their date, 12 of 12 pictures 0 pixels outside the box. The JPEG and image processor times behind this are assumptions of the simulator. [E]
- LIVE PHOTO with date: 45 of 45 clip pictures and their times identical to the clip without date (so no date in them); the sound is the same recording cut 256 samples = 5.3 ms later, and the start mark in the index moves by the same 5 ms.
  Photo part: 0 pixels outside the box. [E]

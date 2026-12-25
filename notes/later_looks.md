<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/f4/menu/report.md -->

# menu: three more looks on the colour mode page, DATE switch on the photo screen

Marks: [E] ran in the emulator or simulator, [R] read in code or data, [I] inferred, [U] not established.
Sources: copies of fw3/ in `fw/`. `python tools/build_plus.py` as a program writes build/4_plus: never used here; only build() is imported (section Build).

## Facts read first
- [E] Fonts of the flashed 3.2-f2 (tool nd1res.missing): CHS and CHT, styles 1 and 3 have 全 卡, space, digits, Latin; **missing: 炮 塔 能 金**. Styles 2/4 miss 炮 塔 金, styles 5-7 all of them.
  ENG/JPN/KOR have no Chinese letters, but all Latin letters and digits in styles 1-4. So 炮 塔 能 金 have to be drawn by us.
- [R] The names of our looks appear on page 1A00 only; a button's text is style 1 (14AAE4 makes 3 of it when the button is disabled). Only styles 1 and 3 matter.
- [R] Picture function 15FDC0({list, n}): copies table 6B9264 (16 entries of {address, size}) to its stack, result array of 18 words = 9 pictures, request {15FDAC, 3 columns, 3 rows, list, 001D0032, 00A200FA, 008F00D2, arg}
  to 7632C (copies up to 32 entries to C1418B44, job 760E4). Colour page (n = 5) uses entries 1-5, scene page 7-15; free are only 0 and 6. Five + four looks = 9 = exactly the 3 x 3 grid (third row y = 315).
- [R] Text: 4853C walks UTF-16 text for drawing and for the width; a letter that is not found in the table of the style ends at 487AC (mov r0,#0) -> 487B0 bl 2EB40 (glyph base + offset); r12 = code of the letter there.
- [E] The module built from the unchanged copy: 74,536 bytes, look_gamma aligned, variables 3272 of 4096 (pictures of the recorder 1536, idx 1024, clips 304, look_button 172).
- [E] All 12 languages of the resource have every letter of "My LUT Portra 400 UltraMax 400 Gold 200" in styles 1 and 3. Drawn letters (msyhl.ttc) are byte for byte the same for CHS and CHT: one record per letter and style, 19x19, 228..316 bytes.
- [R] 1697D4 (address 833738 beside the button's number) is only a copy of 20 bytes: nothing official indexes a table with the number of the pressed button.

## Build (state of the work)
- `looks_test.json` = list of looks for the tests (one set of numbers, for the three new ones with small marks); `python notes/f4/menu/look_data.py LIST.json` writes `fw/look_data.h`; `python notes/f4/menu/build_plus.py` = copy of the build tool, writes only `notes/f4/menu/out/`.
- fw/look.c is general: table `looks[]` + `look_by_number[8]` + `look_letters[]` in the header; the source knows no single look. 20 changed words (the two data words 6B9294/6B9298 are not needed any more; new: 0487AC = own letters; 169770 now look_count_v).
- [E] Builds: 129,524 bytes with four looks (limit 147,456 = 015DA000..015FDFFF), variables 3772 of 4096.
- [E] t_page.py CHS, CHT, ENG: 11 states each, 0 wrong: nine cells, names, pictures, frame at the chosen one, unknown word = Standard, nothing outside our four cells differs from the camera without the module. Pictures test/page_*.png.
- [E] t_regs.py: official set-up 3D7FA0, 25 kinds, 8 states of the picture's data for kinds 0, 1, 3: 530 runs, 0 wrong. For each of our four numbers = the 97 register values computed on the PC from the list + the look's own gamma table, nothing else
  differs from Standard, same order of writes, r1 behind the gamma hook as official; official numbers and every other number of 24..3F (tried: 0, 18, 27, 1, 26, 2, 24, 25, 29..3F without ours, FFFFFFFF) write exactly what they write without the module.
  Without the module 28, 29, 2A, 2B write exactly what 0 = Standard writes.
- [R] Target hues below 0 or above 65535 are nothing new: the official records have -1680 (vivid, node 0) and 66891 (chrome, node 23).
- [E] t_tap.py 0: every way from one of the nine modes to another in the five dial positions: 405 changes, 1215 checks, 0 wrong (stored value, number, own word, same steps as an official button, one flash commit).
- [E] t_tap.py 2: frames for all 81 pairs of (chosen, touched), 82 checks; other touch messages beside and on the buttons, a finger that slides away from ours: 18 checks; 0 wrong.
- [E] t_tap.py 3 for each of the four looks: dial slots 0-4 = the look's number, 5-7 = as official; start without the module = Standard, look back as soon as the module comes; start with the module still in memory; both resets clear the word and stay cleared; a word that no look has = Standard; setter used by the phone: 4 x 22 checks, 0 wrong.
- [E] t_page.py in all 12 languages: 0 wrong.
- [E] t_safe.py 0: one old word different = nothing changes (20 of 20); second look_install changes nothing; 1: registers behind the hooks as with the present look.c (r12 = old stack address differs by 4 at the get_prop places, flags); 2: 501 text numbers answered as without the module, 1F0-1F3 ours, scene page unchanged.
- [E] t_ram.py: after the same steps with and without the module only these differ: 20 words, 5 words of the button list, module, 4 buttons, stack rests, screen, and the memory of the JPEG job (its last picture is ours).
- [E] t_jpeg.py: our four sample pictures: same segments and frame header as the official ones, same 763 register writes in the official job.
- [E] t_letter.py CHS, CHT: 103 checks each, 0 wrong: texts without our letters give the same records, registers r3-r11, sp and pixels in the styles 1-7 (also missing letters and a letter above FFFF); our six letters come in styles 1 and 3 only. Picture test/letters_CHS.png.
  The stand-in letter of the present version (反 in the text block redirected) is not needed any more: nothing is written into the text block.

## Whole camera with its real kernel (test/lookcam.py, module with four looks)

- [E] on 0..3: look chosen before the battery was out: half press loads the module, 20 words changed, number 28/29/2A/2B written by our converter, live view set up with it about 1 ms after the
  installation, photo developed with it (set-up kind 1), clip and sound as before, then another of our looks chosen by setter + applier: number changes, word changes. All checks ok.
- [E] the four outputs are the same line by line (all times in ms, file sizes, stacks) except for the number itself.
- [E] choose 1, choose 3, offf (another mode: nothing refreshed), quickon 2 (shutter button pressed through at once): all ok.
- [E] The photo files of the four looks differ in the first 400,000 bytes in one byte only, 0x1390 in the maker note = 28, 29, 2A, 2B (Standard writes 31 there).

## Numbers 29, 2A, 2B

- [E] The official set-up 3D7FA0 writes for 28, 29, 2A and 2B in all kinds exactly what it writes for Standard (t_regs, "without the module").
- [R] Every reader of C140108C copies only (list notes/colour_topdown.md 3.5, scanned again with s_refs.py: 17 readers, 3 writers). Two places look at the copy in the file data (+240): B7ED8 "is it 0"
  and B7FF4 "is it 1 or 2"; both treat 28..2B alike.
- [R] The smallest field on the way is the settings word of the live picture data at 3FB0C4: G+94 shifted left by 26 = six bits. 28..2B fit (limit 3F). The RAW record keeps 32 bits (3D8F38, 3D905C).

# The DATE switch

## Place: x 224..317 of the top bar (folder bar/)

- [E] bar/sweep.py one: full redraws 12A3EC (dial positions 0..7) and 12C8D8 (0, 1, 4): every RAM word they read (about 200 without the page objects) gets 13 to 22 other values, one at a time:
  15,003 redraws.  Beyond x 224 nothing is drawn or cleared above line 60, except by an ISO number of ten digits (2147483647); the widest real ones, ISO25600 and ISO51200, end at x 176 (bar/iso.py;
  102400, which the camera does not have, would end at 188), the area cleared for them at 196;
  flash symbol: drawn 194..216, cleared 184..224.
- [E] bar/sweep.py rnd: random combinations of 2..16 words (all redraws, also the partial ones 12CB4C 12AAB8 12EA9C 12B500 12A754 12CA74): the only elements beyond x 224 came from changing the words that
  hold width and height of the screen (C09D0628, C09D062C) and the ten digit ISO number.  Repeated with these words left alone and new seeds (parts 10-17, 2,520 random states): on plane 3 (icons and labels)
  nothing beyond x 224.  With C151493C = 2 or 3 the redraw clears plane 1 over the whole screen; bar/plane1.py draws it for real: planes 1 and 2 are transparent (F9) in the whole bar in every state, so nothing covers
  the labels.
- [E] bar/drawers.py: ALL 960 functions of the interface code (126000-18B000, 3FC000-3FE000, 54000-5F000) that can reach a drawing function and whose address is used as a pointer (requests, timers,
  call-backs; list from the call graph, bar/roots.py), each run with the photo screen open: 58 write into x 224..317, y 0..59; all of them belong to other pages (movie 1348D4-134C5C, 1436F0-144DF8, menus, playback,
  start pages) or are dialogs that cover the middle of the screen, LIVE included.  None of the functions of the photo page (126000-1346xx).
- [E, R] Wi-Fi / Bluetooth symbol (12919C, state 163D60 = 1, 2): bottom bar, (612,442).  Battery, picture size, quality, number of photos, exposure values: bottom bar.
- Functions that stopped in drawers.py at the instruction limit or at something the emulator lacks (126F90 1272DC 12756C 129924 12B884 12CA74 12D5E8 12DA0C 12ED44 12FB78 1315B8 13167C 131868 ...): seen only up to that point;
  12CA74 is covered by the random sweep, the full redraws that contain the others by the sweeps above. [U] for the rest of these functions.
- Shape: compared on the real page (shape/bars.png, shape/zoom.png): word DATE in LIVE's letters, the same smaller, a calendar sign 26x26 (shape/mkdate.py).  Taken: the word, 62 pixels from x 226 on,
  grey with a slash when off.  The sign is readable too, but has to be explained; its generator and header stay in shape/.
- fw/label.c, fw/mod.h (DATE_SWITCH, DATE_ON, date_on()), one line in look_reset (settings reset switches the date off).  +392 bytes against the module with four looks (129,524 -> 129,916 with the
  newer clip.c, snd.c, entry.c included).
- Rule: grey with HDR and with RAW files only (byte C1401190 = 1), because no date is printed then (notes/f4/date/report.md); taps are ignored there, the word stays as it is.
- [E] test/show.py (flashed 3.2-f2 in the screen emulator, official screen task 5A484, display buffers): 32 checks ok: both labels, all combinations, green LIVE with DATE on and off, HDR, RAW, other values of
  the word = off, screens without icons, both full redraws; every request has the mask F; nothing outside x 226..398, y 0..37 changes on the display.
- [E] test/ltap.py 0..3: 490 taps in a grid over the whole screen, flashed program without and with the module side by side: 54 points toggle DATE (x 204..284, y < 60), 66 toggle LIVE (x 285..424, y < 60, as
  before), 370 give exactly the official reaction.  Without the module the program does nothing at all at the 120 points.
- [E] test/ltap.py 4: 19 gestures (drift, hold, double tap, slide from one label to the other, over the border, swipes in all directions, pressed outside and lifted inside): a label changes only if the finger
  comes down and is lifted in the same zone; swipes do what they did.  5: 64 checks: dial positions 0..7, touch shutter, manual focus, burst, timer, magnifier, HDR, RAW, screens without icons.
- Zone DATE: x 204..284, y 0..59 = about 7 x 5 mm (word 226..287); LIVE's zone 285..424 is unchanged.  To the left of DATE a miss does nothing, to the right it hits LIVE (middle of the word: 29 pixels = 2.6 mm away).

### Property 5C = the word of the date switch: free, proved a second time (test/t_date.py, results test/o_date_*.txt) [E]
- static: in the whole flashed program (3 views, also unaligned) one single pointer to the word C141108C, the current values or the copy of 5C: the entry of the store table C09B3F5C (item 8200001F, copy C141A010).
  Two more matches (91F52C, 91F6BB) are byte code of the phone program live.wasm (91E941..922B46).  8200001F stands once (52AAD4[5C]).  5C is not among the 71 descriptors: no default, no unpacking, no converter.
  No load or store with an address computed from a literal hits the words; the constant 5C goes to no property function.
- jobs: 162 official setting jobs (all properties with a descriptor, values 0, 1, 2): nothing reads or writes the words of 5C, LIVE's and the looks' words stay (three properties, 79 7A 80, wait for the wireless chip and
  were stopped there).
- start: 94,080 writes of the official start steps are the same with DATE set and not, except the word itself and its copy C141A00C.
- store: tap -> word 45544144 -> one flash write F479C(8, C1E00000); in the stored block only word 23C and the check sum change; switched on again: on; with module missing: the word stays, nothing looks at it.  All three words
  (LIVE off, look, date) live side by side.  While a photo is still being stored (C14098A0) the commit does nothing and the next official commit takes the word along.
- Settings reset 43710 and full wipe 2F910 with the module: date off, look Standard, LIVE as it was (as in the present version: it is not cleared).  Without the module the reset leaves all three words.

## Merged version fw4/ + tools/build_next.py (131,880 bytes), tested with the tests of this part   [E]
(NEXT=1 in front of a test takes fw4/ and tools/build_next.py, read only; results test/n1_* .. n6_*; batch.sh runs several at once.  fw4/look.c = look.c of this part except for the name DATE_WORD, fw4/look_data.h = the output
of the generator for the final list, fw4/label.c = another version: calendar sign + word DATE at x 224..312, zones 221..314 and 315..424.)
- Final numbers of the films (notes/f4/films2/*.json, list looks.json here = notes/f4/looks.json): t_page CHS, CHT, ENG 0 wrong; t_letter CHS, CHT 0 wrong; t_jpeg 0 wrong; t_regs 338 runs with our numbers and the
  other kinds 0 wrong (97 registers each, gamma tables at 0xC15DFD6C, C15E4188, C15E7D7C, C15EB8EC, all on multiples of 4); t_tap 0 all 45 changes between the nine buttons 0 wrong; t_tap 3 for every look 0 wrong;
  t_safe 0/1/2 as before; t_ram: only expected memory.
- Whole camera, real kernel: lookcam on 0..3 (choose the next look afterwards), again 1 (switched off and on), quickon 3, quickon 2 + date, choose 2, offf 3 (Live Photo off), on 1 + date: all ok, clip there when expected.
- Labels: show.py 32 checks, ltap 0..5 = 573 checks, t_date reset 5 checks: all ok.
- Later states of fw4/ (corrected UltraMax, licence notice film_credit, new clip.c and stamp.c; 132,092 bytes, 15,364 free, variables 3,840 of 4,096):
  t_regs 0:1 1:1, t_tap 3 8, t_tap 2 (nine start values and e: slides), t_jpeg, t_page CHS, show, ltap 0 2 4, lookcam on 2 + date, on 3 + date, again 3, t_tap 0 42-44: all ok (test/n8_*, n9_*).  [E]
- The four numbers in the whole camera (n5_lookcam_py_on_*): photo files of 6,552,576 bytes identical (sha256) except byte 1390 = 28 / 29 / 2A / 2B (maker note); 19,346,773 / 797 / 821 / 813 instructions, same virtual time:
  the official program takes the same way for all of them.  [E]  (The simulated image processor does not compute colours.)
- File format byte C1401190 = 1 is RAW only: the official bar shows 50M / RAW / RAW+JPG-S for property 8 = 0 / 1 / 2 (bar/format.png), the simulator writes DNG only / DNG + JPG.  [E]

# Final state

- fw/ = complete sources; from this part: look.c, look_data.h (made from looks.json = notes/f4/looks.json), label.c, mod.h; the rest = fw3/ through sync.py.  125,536 bytes without the date printing, variables 3,772.  test/m1_*, m2_* : show 32,
  ltap 4 5 = 83, t_tap 3 7, t_regs 0:1, t_page CHS CHT ENG, t_date store 11, lookcam on 1 2 3: all ok.
- fw4/label.c and the label.c of this part do the same thing.  fw4 has the better places for a finger: sign + word 224..312, both zones about 90-110 pixels wide around their labels; the other one (word only) keeps LIVE's zone 285..424 and has 81 pixels
  for DATE with its right border 28 pixels from the middle of the word.  fw4 also draws nothing while the new photo is shown (photo_shown), so it was kept.
- Pictures: page_CHS.png, page_CHT.png, page_ENG.png (Portra 400 chosen), photo_screen_fw4.png (merged labels: both on / both off), photo_screen.png (word only), test/labels.png, test/labels_next.png.

## Open points
1. [U] Real colours of the looks, real display, how well a finger hits the two labels: only the camera shows it.
2. [E] English and the other nine languages with Latin names: "Portra 400" and "UltraMax 400" run over the film box drawing (page_ENG.png); readable, Chinese is free of it.  Cure if wanted: draw the box further right or smaller (tools/film_boxes.py).
3. [E] A movie started with the red button from P/A/S/M/Auto uses the look (the official looks do the same); in the movie position of the dial and in scenes it is Standard.
4. [E] Settings reset with the module: look Standard, date off, LIVE as it was.  Without the module (file removed) the three words stay in the store and nobody looks at them; if the user then changes the colour mode and
   puts the file back, the old look word is still there [I].
5. [R] A new module file on the card while the old one is still in memory: the old hooks stay, battery out once (as before).
6. [U] Panorama was not examined; the photo screen seems to have none.
7. Variables: 3,840 of 4,096 bytes used in fw4/.  The next addition needs SNDVAR 015FF000 -> 015FFF00 or similar [I].

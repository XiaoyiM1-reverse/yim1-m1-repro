<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Later all looks were joined into one page, see later_looks.md -->

# load: an own look ("我的 LUT" / "My LUT") as a sixth button of the camera's colour mode page, added by the module at run time

Marks: [E] ran in the emulator or simulator, or computed; [R] read in code or data; [I] inferred; [U] unknown. Nothing here has run on the real camera.
fw3/look.c (with the task lock) is the same source as look.c here; the tests below ran with that lock.

## 0. Result

- An additional look, nothing is replaced: button in the free cell (470,172) of page 1A00. Pictures: page_CHS_01.png, page_CHT_01.png, page_ENG_01.png, names.png. [E]
- The official setting (property 69) stays 0 = Standard; an own word (property 5B, C1411088 = "LOK1" 314B4F4C) says that Standard means this look. Without the module the camera shows Standard. [E]
- Number of the imaging side: 28. It changes nothing in the official program and fits into the six bits of the file data. [E, R]
- 21 words change, all or none; no flashing. Data: the json of cube2look.py, variant B (24 hues, 17 slopes, chroma matrix, own gamma tables). Variant A (record only) = other header, see 6.

## 1. From the menu to the registers

1. Tap: 169728 -> 16959C -> setter 15A7E0(69, value) -> 159BEC writes slots 0-4 of the settings copy (Auto P A S M) -> 134EB4/15CA80/15C5BC/428FC -> job 44AA8 in the worker task. [R, E]
2. Job: copy -> current settings, converter 41464(69, slot): byte [52A59A + value] -> word C140108C; then packed word, store (A8D08), one flash commit (2F8A0). [R, E]
3. Live view: 81F04(0) -> 81DA4 copies C140108C into the parameter block -> 355B38 -> set-up 3D7FA0(kind 0). Photo: the same set-up with kind 1 in task 120D0C. [R; order and kinds E in the simulator]
4. Records of our looks: vivid 3E6748..3E67A0, negative 3E67A1..3E67F9, chrome 3E67FA..3E6852 (89 bytes each), silver 3E6853..3E6863 (17 bytes), end of the area 3E686B. Read with ldrb/ldrsb
   relative to the program counter = low cached view, every time the set-up runs, live view and photo alike; nothing is copied. Changed bytes take effect at the next change of the mode or the
   next photo. [R] Whoever changes them in place drops first..last byte of the low view, e.g. dcache_drop(3E6748, 3E67A0). There is no room for a fourth colour record in place. [R]
5. The new look needs no place there: its data lie in the module, three hooks in the set-up put them in when the mode is 28.
6. Gamma: the table is read by the hardware itself. The loader reads the module through the uncached view, so the memory holds the data. Pointer form 0xC0...; 4 byte alignment is what the official tables have. [R]

## 2. Slots

| stored value | button at | name | number | carries |
|---|---|---|---|---|
| 0 | (50,29) | 标准 / Standard | 00 | official |
| 2 | (260,29) | 经典负片 / Classic Neg | 27 | ours |
| 1 | (470,29) | 艳丽正片 / Vivid Slide | 18 | ours |
| 3 | (50,172) | 经典正片 / Classic Slide | 01 | ours |
| 4 | (260,172) | 银盐黑白 / Silver B&W | 26 | ours |
| - | (470,172) | free cell -> **我的 LUT / My LUT** | **28** | new, nothing lost |

The page opens only with the dial on Auto P A S M; movie and scenes keep Standard, templates bring their own mode: the new look behaves like the other four. [R, E]
Why the stored value is not 5: without the module the official page writes to address 4 for values of 5 and more. [E, notes/ui_menu.md]

## 3. Name

- Text by number: 2EB70 -> table [C150B298] in the text block at 5DE4C400 (uncached view), UTF-16 high byte first, zero at the end. Read from RAM at every drawing; the block comes from the flash
  at every start and change of language. [R, E]
- New text: own number 1F0 (camera: 0..359), our hook in 2EB70 answers it, no entry of the block changes. Limit: about 180 pixels in the button. [R] Chosen by the letters behind "LANG=" (5DE4C833).
- Letters: the common letters and the English name are in the font; a letter X of the Chinese name of that time was in none of its styles. The name uses the letter 反, which the font has and no text of the camera shows; in styles 1 and 3
  its record is redirected to an own drawing of X, again at every request, because the block may have been loaded anew. [E]
- Other places: strings 57, 64, 65, 66, 85 are used by this page only; no status bar, information page or playback text names the mode. [R] The photo file carries the number: against a photo with
  "Classic Neg" the first 200,000 bytes differ in one byte (maker note, 28 instead of 27). [E]
- The phone sees "Standard"; a mode set from the phone turns our look off. [R / E for the setter]

## 4. Live view at once after loading

look_install() ends with: own word set, dial 0..4, setting 0 -> converter 41464, then 81F04(0) if [C14C76D2] = 1. Official precedent: the half press job itself calls 81F04(0) in the same worker task. [R]
Simulator with the real kernel: look_install runs in task 26A64, the refresh comes back, the live view is set up with mode 28 about 1 ms after the installation, half press, photo, clip and sound go on normally;
worker stack 4496 of 21504 bytes (2248 without the refresh). If another mode is chosen, nothing is refreshed. [E]

## 5. Switching off and on, battery, reset

- Off and on (memory kept): words of the program and the module stay; .data comes from the flash again, .bss is cleared, settings are loaded from the store. The constructor hook makes the button again and the
  converter gives 28 from the first start step on; the file is read again at the half press, look_install finds its words changed and does nothing. Photo afterwards with mode 28. [E in the simulator; that the
  real camera keeps the memory: known from 3.2-f2]
- Battery out with the look chosen: the camera starts with Standard (page: 标准 framed) until the first half press loads the module, then the look is there at once. [E]
- Settings reset 43710 and full wipe 2F910: Standard, also after the next start. [E]
- Corner case: Standard tapped while the module is not loaded leaves our word set, so the look is back after loading. Any tap with the module loaded clears it. [I]

## 6. Linking

1. fw3/: look.c, look_data.h. entry.c: call look_install() after install(). It must run after the variables were cleared and in the worker task (81F04 waits, so not with task switches off).
2. tools/build_plus.py: look.c in SRC; symbols of build_look.ADD in MORE; store_item, dis_dsp, ena_dsp are there already.
3. Size: 19 KB constants (8 KB gamma, 9 KB sample picture), 1.6 KB code, 188 bytes of variables. Module with the look: 74,512 bytes.
4. Other numbers: python notes/tmp_lut/load/look_data.py [B|A|lut] writes look_data.h. Variant A leaves out LOOK_CHROMA and LOOK_GAMMA, and with them the hooks 3E5C18 and 3E6D9C; ready in variant_a/look_data.h.

TRAP: hooks inside 3D7FA0 must not touch the stack. The official set-up fills register 3011801C from words below its stack pointer that an earlier call has left (normally 8, 8). My first version with push/pop
changed it in every mode. The three picture hooks use registers only. [E]

## 7. Changed words (dcache_drop(address, address + 3) for each, icache_flush once at the end)

| address | old word | new word | leads to | what |
|---|---|---|---|---|
| 3E6668 | EB000029 | EB47CECE | look_film_v | equaliser and luma curve of the picture set-up |
| 3E5C18 | E5920044 | EA47D18C | look_matrix_v | matrices of the picture set-up |
| 3E6D9C | E7910104 | EB47CD37 | look_gamma_v | pointer to the gamma table |
| 041464 | E0810180 | EA56638E | look_conv_v | converter setting -> number of the imaging side |
| 044AD0 | EBFFF263 | EB5655FE | look_job_v | setting job in the worker task: store our word too |
| 043710 | E92D44F7 | EA565AF2 | look_reset_v | settings reset |
| 15A80C | E1A01004 | EB51FEB8 | look_set_v | setter of the colour mode |
| 16936C | EBFFFFA9 | EB51C3E6 | look_page_v | page constructor: sixth button |
| 1693A0 | EBFFB7B9 | EB51C3DF | look_value_v | draw: which button is chosen |
| 169410 | EBFFB79D | EB51C3C3 | look_value_v | redraw: which button is chosen |
| 16946C | EBFFB786 | EB51C3AC | look_value_v | touch: which button was chosen |
| 1693E0 | EBFF85AE | EB51C3D5 | look_last_v | draw: last button, then ours |
| 16944C | EBFF8593 | EB51C3BA | look_last_v | redraw: last button, then ours |
| 1694C4 | E1A00005 | EB51C3A3 | look_new_v | touch: button number 6 |
| 1697C8 | EBFFFF47 | EB51C2E8 | look_press_v | touch: button object -> number |
| 169728 | EBFFFF9B | EB51C317 | look_tap_v | tap: number -> setting |
| 169770 | EB000075 | EB51C30A | look_six_v | flick: loop over the buttons 5 -> 6 |
| 15FDC0 | E92D4030 | EA51E979 | look_thumbs_v | sample pictures: six instead of five |
| 02EB70 | E59FC860 | EA56AE12 | look_text_v | text number -> text (1F0 = ours) |
| 6B9294 | 006CC1A9 | 015DFEC0 | look_jpeg | sample picture 6: address |
| 6B9298 | 0000032A | 000023D9 | 9177 bytes | sample picture 6: length |

The new words depend on where the linker puts look.c; the old words do not. Data words besides: button list of the page C09C55FC (0 -> button), number of buttons C09C59EC (5 -> 6), while the name is drawn the
two offsets of the letter 反 in the text block. Our word C1411088 when the look is chosen.

## 8. Tests (all [E], scripts here, results o_*.txt, run_all.sh runs them again)

| test | result |
|---|---|
| t_regs.py: official set-up 3D7FA0, 25 kinds, several states | variant B 401 runs, 0 wrong: mode 28 = the 97 register values computed on the PC + own gamma table, nothing else differs from Standard; other modes write exactly what they write without the module. Variant A: 401 runs, 0 wrong, 90 registers |
| t_page.py: page in CHS, CHT, ENG | sixth button with name, picture and frame; outside the new cell no pixel differs for the values 0..4 |
| t_tap.py 0, 1: 5 dial positions x 6 x 6 changes | 540 checks, 0 wrong (setting, number, own word, steps, one flash commit) |
| t_tap.py 2, 3: frames, other touch messages, dial, starts, resets, setter | 46 + 21 checks, 0 wrong |
| t_safe.py 0: one old word different | nothing changes, 21 of 21; second call changes nothing |
| t_safe.py 1: registers behind the changed places | r0-r11, sp as without the module; r12 differs by 4 where it holds an old stack address, flags differ where nothing reads them |
| t_safe.py 2: 366 text numbers, scene page | all as before |
| t_ram.py: whole memory after the same steps | only the changed words, module, button, the sixth button's drawing and its picture differ; the settings walker writes the same list (compared up to the point where the emulator stops for missing hardware) |
| t_jpeg.py: sample picture | same segments and frame header as the official ones; same register steps in the official job |
| lookcam.py on / offf / again / choose / neg / quickon: flashed file, real kernel, combined module | all ok; quickon = shutter button pressed straight through while the module is loading (5 and 60 ms after the half press): the very first photo is developed with mode 28 already |

The simulator's worker task waits for the user interface after one change of a setting, with and without the module (choose0): only one change per run was possible there.

look_data.h was replaced later by other numbers of the same form. Checked again with that header:
header = json, curve ends at 4095, both gamma tables rise all the way to 8190, 401 runs of the official set-up, 0 wrong. [E]
The page, tap, restart and simulator tests above ran with older numbers; those parts do not depend on the numbers.

## 9. Risks

- Own gamma table and chroma matrix of a colour mode: the hardware has not seen them yet. Way back: variant_a/look_data.h (only blocks that already run on the camera).
- Another version of M1PLUS.BIN on the card without taking the battery out: the old hooks point into the new file. 2EB70 is used for every text, so this would show at once (crash until the battery is out).
  Rule for the user: new file -> battery out for a moment. Better: a table of jumps at a fixed place at the start of the module, so that the hooks stay right for every version.
- The sample picture is the first one with standard Huffman tables on this page (the official ones have optimised ones). Way back: 6B9294/6B9298 = 006C76F4/0000299E (picture of Standard).

## 10. Not established

- Look of the colours on the real camera; whether its Standard resembles the Standard the LUT was made for. [U]
- Real time of the refresh right after loading (the simulator says about 1 ms of program time without the hardware's waiting). [U]
- Colour page open at the moment of loading: judged harmless from the code, not run. [I]
- Phone app: only the setter was run, not the whole connection. [R]

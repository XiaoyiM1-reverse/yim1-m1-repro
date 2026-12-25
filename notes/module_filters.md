<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/xh/filters/report.md -->

# Pixel effects in the finished picture

Marks: [E] ran in the emulator, [R] read in the disassembly, [I] inferred, [U] unknown. Addresses hexadecimal, program 3.2-cn. Pictures: notes/xh/filters/pics/ (final.jpg, s2.jpg, g2_phone.png), whole camera: sim/e2e3mp_PC220001.JPG.

## 0. Short answer
- **Yes: grain, light leak, halation, expired film, vignette and soft glow all work at the full 20 MP, in one pass, by the CPU, at hook 121AD4 before the date.** The engine is written: **fx.c** (8.9 KB code, 296 KB work memory),
  glue **fx_hook.c**. The camera build and the PC build give the same bytes in every counted run. [E]
- Whole simulated camera, 3 MP photo with leak + grain + vignette, then the date, then the official JPEG: file correct, look at sim/e2e3mp_PC220001.JPG. [E]
- **Time for 20 MP, estimate [I]: grain about 1.2 s (0.8 to 1.6), everything together about 2.5 s (1.6 to 3.3).** Counted: 140 and 404 million instructions [E]. The CPU clock is not written anywhere in the program [R], so seconds are an estimate.
- **The official program tolerates it:** 2 s of pure CPU time per photo in the encoder task: single photo, three quick photos, burst of five: all files whole, no error; single photo also with 6 s. [E] Costs: the next photos wait in the queue, and playback / menu /
  switching off wait until the photo is stored (2.6 s instead of 0.55 s right after a photo). [E]
- Two things have to be changed around it: a pause every 8 ms (`dly_tsk(1)`), and a flag for the Live recorder, otherwise a second photo soon after the first has no clip (section 4).
- **Grain without any CPU time may be possible:** the picture processor has its own noise generator, switched off, with an EMPTY hook function in front of it (section 3). Switching on is proven [E]; what its strength fields mean needs one test series on the real camera [U].

## 1. Real speed
| Question | Finding |
|---|---|
| core | like ARM946E-S: protection unit, separate caches, 4 ways, 32-byte lines [R]; size is read at run time from CP15 c0,c0,1 by 2B90.. [R], value [U] (I plan for 8 KB) |
| clock | **not in the program**: neither the main program nor the boot loader sets it, register 30009000 is only read (2348 -> C1400008) [R]; probably the chip's own start code does [I]. No constant or delay loop that gives the clock away found (searched) |
| **how to read it on the camera** | 2838 measures the delay loop 150 (`subs; bne`) against timer 2 (12 MHz) at start-up: **[C140000C] = 16 x turns per microsecond + 15** [R]. With 4 cycles a turn [I]: **MHz = ([C140000C] - 15) / 4** |
| write buffer | on only for regions 1 and 4 (c2 = c3 = 12h): writes through 40000000+X are NOT buffered [R]. So always `stm` of 8 words, never single words |
| picture memory | DDR3-1026, 32 bit, about 4.1 GB/s for the hardware [R, boot block @HDI]; the CPU sees a small part of it |
| fast memory in the core | 2 blocks, DTCM at 28000000, cleared at start (24C8), no user found [R]; size [U]. Possible place for table + buffer (4.6 KB) later |

One pass over 5184 x 3888 (40 MB read + 40 MB written, 2.5 million bursts of 32 bytes): 0.35 to 0.65 s for the memory alone [I: 140 to 260 ns a burst]. Then 1.25 cycles per instruction [I] at 200 to 400 MHz [I]. The simulator's 150 instructions per
microsecond is near the lower end of this range.

| 20 MP photo (main + preview + thumbnail) | instructions [E] | per pixel of the main picture | estimate [I], 250 MHz (400 to 200) |
|---|---|---|---|
| grain (any strength, small or large) | 140 to 145 M | 6.1 | **1.2 s** (0.8 to 1.6) |
| light leak (only where the light is) | 122 M | 5.2 | 1.1 s (0.7 to 1.5) |
| vignette or soft glow (whole picture) | about 230 M | 10.2 | 1.6 s (1.1 to 2.1) |
| halation, worst case (picture full of windows) | 292 M | 12.1 | 1.9 s (1.3 to 2.5) |
| expired film (curve, fog, colour, grain) | 190 M | 8.5 | 1.4 s (0.9 to 1.8) |
| expired film + leak | 275 M | 12.2 | 1.9 s (1.2 to 2.4) |
| grain + leak + halation + vignette | 404 M | 16.6 | **2.5 s** (1.6 to 3.3) |

Other sizes with everything on: 16 MP x 0.8; 8 MP 200 M = 1.2 s; 3 MP 76 M = 0.5 s [E for the counts]. 50 MP: grain about 2.8 s, everything about 6 s [I]: leave the effects off there, or grain and leak only.
Affordable at full size: all six above. Only from a small picture: everything that needs a blur (halation, glow); the engine takes the blur from the 1440x1080 preview and spreads it over the big picture as a soft map. A real blur of the 20 MP picture itself
(soft focus, miniature) is NOT for the CPU: use the scaler 2C9BD4 (down and up again).

## 2. The engine (fx.c)
`fx_photo(work, set, main, view, thumb, tw, th)`; set = {grain 0/1/2, size 0 small 1 large, leak 0/1/2, hal 0/1/2, vig 0/1/2, glow 0/1/2, old 0/1/2, seed}. Order inside: map -> main -> preview -> thumbnail (averaged out of the finished preview, so it always fits).
1. `spots`: bright places (Y > 214) of the preview, 1 value per 4x4 pixels, three running means = glow; the same once more 4 times coarser for the wide part. Mostly white pictures get less (`power`).
2. `leak_make / leak_at`: seed chooses edge, depth, brightest place, unevenness; colours by table: dark red - orange - warm yellow. Different for every photo, same for main and preview.
3. `row`: every 16 pixels (8 in small pictures) one corner {gain and add for Y, gain and add for Cb and Cr}; linear in between, packed two values in a word, half steps so that nothing carries over.
4. `light` (assembler): applies the map; cells without light are skipped. `grain2 / grain1 / old2` (assembler): table [16 noise values][256 brightness], so grain is strong in dark middle tones, weak in white and black, and never overflows; the same table holds the curve of
   the old film. Noise tile 128 x 256, smoothed, another random part for every 256 pixels and 64 lines.
5. Work order: blocks of 256 x 16 pixels, 8 words in by `ldm`, everything in the cache, 8 words out by `stm`; the picture is touched exactly once (every word read once and written once [E]).

The table in section 1 for leak, halation and vignette alone was counted just before the last change (loops put into blocks of 256 x 16 for the cache, 2 to 6 % fewer instructions, same bytes: same.py). The 3 MP photo of the whole camera is from that version too; the final one
ran in the whole camera with a 640x480 photo (sim/e2e_vga.txt). [E]

Checked: 8 shapes (20 MP 4:3, 16:9, 1:1; 8 MP 3:2; 3 MP; 624x416; 480x480; 50 MP 16:9) x 3 settings: nothing written outside pictures and work memory, thumbnail bars stay black (same.py, PC build of the same source). Stack of the engine 536 bytes [E]; encoder task in the whole
camera 6,928 of 16,384 [E]. More filters of the X half are only other numbers in the same tables: high-key, low-key, dynamic tone, retro = `tone`; toy camera = vignette + curve; pop colour = `cgain` above 256 (add a limit). Not built.

**JPEG size** (PIL, quality 92, 20 MP): plain 4.2 MB, grain weak small 5.6, strong small 6.7, large 4.8 / 5.5 MB. Room of the main picture in the simulated camera 4CF000 = 5.0 MB [E]. **When too long, the official program lowers the quality and encodes again (2BD7B0) [R, E]:**
strong small grain will often cost one or two quality steps and 0.1 to 0.3 s. Large grain looks more like film and costs less: make it the default.

## 3. Hardware
**Noise generator ADD_RND, registers 30119100..3C, enable = bit 30 of 30110028 (shadow 302115C4 / 30210024 + bank offset).**
- Still set-up 3D7FA0 -> 3D7A5C: 3D7C70 row 877E30+654 = 1 for stills -> 22F394 fills 31 words (defaults C09D31F4) -> **3D7C90 `blne 3E5F08` (word 1B00389C), an empty function (`bx lr`), only caller; r0 = kind (1 = still), r1 = settings, r2 = ctx (ISO at +70)** ->
  422C30(settings, bank) writes the registers. [R]
- Proven (noise_hw.py): the hook is called twice per still (acquisition and development) with kind 1; writing word 0 = 1 there sets 30119100 bit 0 and 30110028 bit 30; words 19..24 arrive in 30119128..130. [E]
- Settings: [0] on, [1] = 3FFF, [2] [3] = 0, [4] = 8, [5] [6] = 0, [7..18] twelve 12-bit numbers (start values? [I]), [19..24] = 0 (strengths? [I]), [25..30] = 3FF,0 three times (upper and lower limits? [I]). It would be one pixel fine and the same at all brightnesses [I].
- Test on the camera: grey wall, one photo each: all off; [0]=1; [0]=1 with [19..24] = 8; = 40; = 100; then [4] = 4 and 0. No danger for the memory: only noise registers. [I]
| Other block | State |
|---|---|
| YSHD_C 30116400..40 (brightness shading after development) | only cleared at boot, never used, fields [U]. Vignette without CPU possible later |
| SHADING1/2 30113500, 30113700 (lens correction, RAW) | used by the lens data; I would not touch it |
| MLNR, CENH-NR (noise reduction) | off in the still set-up of the emulator (ISO word 0). Natural grain by less noise reduction: values depend on ISO [U] |
| DITHER, FOCALZM, PRIVACY_MASK, HDR 3011F000 | all 0 for stills [E]; HDR has its own 256-entry curve (27D1F4) [R] |
| engine 30041000 (211D94) | fills areas only [R]. **No engine that blends two pictures found** (HDR and panorama not fully traced) [U]. For double exposure use the CPU: about 5 instructions per pixel [I] |

## 4. How long may the encoder task take?
| Simulated [E] (sim/*.txt, slow.py: busy loop instead of the effect) | Result |
|---|---|
| single, 2 s and 6 s | file whole, Live clip whole (45 pictures); live view is back 1.4 s after the exposure as always |
| burst of 5, 2 s each | exposures at 0, 0.87, 1.13, 1.40, 1.67 s, the same as without effect; 5 files whole; last one stored after 13.1 s (without effect 4.2 s); live view back after 9.1 s (3.8 s) |
| three photos, 0.3 s after each live view | all whole; **photos 2 and 3 have no clip** |
| photo, then at once the finish message 33164 (playback, menu, switching off) | waits 2.56 s (without effect 0.55 s), then goes on; nothing lost |
| the same with `dly_tsk(1)` after every 8 ms of work | 2 s become 2.5 s in the simulator; files are stored sooner, because the save task (priority 16) gets its turn |
- Why nothing is overwritten: two sets of picture memory with a lock (taken 11F298, given back 121B0C..18 after 121388); the photo manager waits when both are in use. [R, E]
- No time limit for the encoder found; no watchdog in the program (notes/boot_safety.md). [R] Whether another chip cuts the power some seconds after the switch is turned: [U].
- **Live recorder:** clip.c line 271 stores nothing while the encoder task is not resting. Add `volatile u32 calm;` and write `if ((!rests(ENCODER) && !calm) || OLD_WAY)`. The effect sets calm = 1 at its start; at its end calm = 0, THEN calls photo_encoder() (waits for a
  picture in work, at most 100 ms), then 121388. Same order as the existing lock. Test copy: fw4x/clip.c, result below.

  Result with the flag (sim/rapid_calm.txt, three photos 0.3 s after each live view, effect 2 s) [E]: photo 1 has 45 clip pictures, photo 2 has 25 (from -1469 ms, one hole of 0.4 s while the JPEG hardware wrote photo 1), photo 3 has 10 (from -449 ms). Without the
  flag photos 2 and 3 had none. The JPEG hardware was never used by both at the same time. (The run prints one FAIL: that is the check "no hole longer than 120 ms", see the hole just named.)

## 5. Design for the module
| Word | Now | New |
|---|---|---|
| 121AD4 | `bl stamp_v` (date) | same stub; stamp_v calls **fx_record(r0 = record, settings)** first, then stamp_photo, then 121388 |
| clip.c 271 | see section 4 | flag `calm` |
| 3D7C90 (only for the test of the hardware noise) | 1B00389C | `blne` own function: only for r0 = 1 |

- fx_record (fx_hook.c): record +BF0 main, +C70 preview, +CF0 thumbnail {address, 2, 0, w, h}, +118C not 0; same range check as the date. RAW+JPEG: works on the JPEG only, the pictures inside the DNG are made earlier. RAW developed in playback (+118C = 0): left alone.
- Pause: `#define FX_PAUSE()` in fx.c, comes every 256 x 16 pixels (0.2 to 0.5 ms [I]): `if (now_ms() - t >= 8) { dly_tsk(1); t = now_ms(); }`. Empty in my tests of fx.c; the pattern itself was simulated with slow.py polite=1. Preparing map and noise
  (at most about 25 M instructions, 0.15 s) has no pause yet.
- **Work memory 296 KB: C1B40000..C1B88283**, inside the unused C1B32900..C1BFFFFF (841,472 bytes, notes/net_space.md 6 [R]). The memory below C1B32900 is overwritten at switch-off, this part is not [R]; used in e2e.py without harm [E]. NOT in the module's own 1 MB: 015DA000 + 132 KB + sound memory leave too little. One common
  list with the other parts is needed. Use the cached address; the pictures through 40000000+X as the date does (no cache cleaning needed).
- Code 8.9 KB: the module file has 15.5 KB left before its variables at 015FE000 [R build_next.py]. If other parts need that, move VARS.
- Settings: two free words are needed (grain 2 bits + size 1, leak 2, halation 2, old 2, vignette 2, glow 2). seed = seconds of the photo (info +0) + a counter, so that a burst has different leaks.
- Offer few choices: Grain off / weak / strong (large), Light leak off / some / every photo, Halation off / on, Expired film off / on. "Some" = about every fourth photo, and the first of a roll, as with real film.
- On the screen: the review picture is made earlier and does not show the effect [R]; playback shows it, since it reads the file.
- First version on the camera: measure and store: [C140000C], 30009000, CP15 c0 c0 1 and 2, and now_ms() around fx_record (words 223, 228, 229 and 242..252 of the index of a clip are not used by clip.c).

## 6. Dangers
1. Real CPU slower than thought: the photo is late, not lost. Emergency exit: when half of the picture is not done after 4 s, do not stop in the middle (visible edge): finish, but switch the effect off for the next photos.
2. Burst: 5 photos keep the camera busy for 13 s. Better: in burst (byte C1401133 = 1) only grain, or nothing.
3. JPEG gets longer: quality steps (section 2).
4. The picture must be finished before 121388; it may be encoded several times from the same memory. [R]
5. Wrong table index = coloured lines. It happened in my first version for small pictures and was seen only in the whole-camera photo; repaired, checked on all shapes.
6. Date must come after the effects, otherwise it gets grain and glow.

## 7. Only the real camera can show
CPU clock, cache size and so the real seconds; look of the grain with the camera's own noise and sharpening and after its JPEG hardware; how strongly real highlights reach Y > 214 with our four looks (threshold of the halation); the hardware noise; whether 10 s of work after a burst disturb the
battery display or automatic switching off.

## 8. Files (notes/xh/filters/)
fx.c engine; fx_hook.c glue; look.py, sheet.py pictures on the PC; count.py instructions in the function emulator; same.py shapes and borders; e2e.py whole camera with the engine; slow.py whole camera with a busy encoder; noise_hw.py hardware noise; jpegsize.py; blocks.py, still_regs.py registers;
fw4x/ copy of the module sources with the flag `calm`; sim/ logs; pics/ pictures.

<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/f4/films2/report.md -->

# Three film looks for the YI M1: Portra 400, UltraMax 400, Gold 200
Marks: [E] ran, [R] read in code or data, [I] inferred, [U] not established. Work folder of this report: notes/f4/films2/.

## Result in short (all parts done)
| | Portra 400 | UltraMax 400 | Gold 200 |
|---|---|---|---|
| look | soft, muted colours, lifted black (12), grey-green foliage, neutral to slightly warm | most contrast, cool (b* -2.3), cyan sky, fresh greens, strong reds | warm over the whole picture (b* +4.6), olive foliage, weaker blues, golden skin |
| camera against target, 13 photos, mean CIEDE2000 (Standard against target) | 1.01 (2.36) | 2.11 (3.85) | 1.31 (4.26) |
| skin, class mean | 1.15 | 2.02 | 1.28 |
| distance to Standard / My LUT | 2.6 / 4.7 | 3.0 / 2.9 | 3.8 / 4.4 |

Between each other: Portra-UltraMax 3.6, Portra-Gold 3.0, UltraMax-Gold 3.7.
Files: portra400 / ultramax400 / gold200 .json (camera numbers, in the form of tools/cube2look.py, variant B, plus "black" = first point of the luma curve and "film_model" = my settings) and .cube (targets, 33 steps);
thumb_*.jpg; sheet_portra400 / ultramax400 / gold200 / all .png; compare_films.png; CREDITS.txt, CHANGELOG.txt, SPEKTRAFILM_LICENSE.txt (unchanged copy).
Programs: film.py (film model), target.py (settings LOOKS, way from Standard to the target), fit.py, check.py, sheets.py, make.py (writes json, cube, thumb), regs/ (data header and register test), work/ (proofs, trial fits in work/old/).

## Part 1 - own film model (film.py)  [done]
- film.py = own numpy program, 6 steps (scene-linear sRGB -> D55/CAT16 -> spectrum table -> 3 layers with window -> couplers + density curves -> dyes of the negative ->
  3400 K + KG3 + neutral M/Y filters -> Portra Endura (3x3 error functions) -> D50 -> CAT02 -> sRGB, soft pull-in in CAM16-UCS). Steps learned from code_to_read/ [R], numbers from the profiles [R].
- Proof 1 [E] (work/proof.py): the gr3 json files hold `target_chart` = output of the ORIGINAL program (LUT made with spektrafilm 0.3.4) for the 24 patches of the ColorChecker. film.py against it:
  Portra CIEDE2000 mean 0.28 / max 0.70, Gold 0.31 / 0.69, UltraMax 0.31 / 0.62; largest difference of a channel 2.2 of 255, mean 0.56. So film.py IS the same colour model, within rounding.
- Proof 2 [E]: mid grey 0.184 -> 117.5 (the model's normal: 0.184 -> 118). Grey ramp -6..+5 stops, R G B:
  Portra  -3: 19.5 22.1 22.3 | -1: 70.9 71.5 70.7 | 0: 117.5 117.4 117.5 | +1: 164.0 166.5 168.0 | +2: 200.4 201.9 202.5 | +3: 213.9 214.6 213.8 | +5: 218.7 218.5 216.7
  UltraMax -3: 20.9 23.5 23.4 | -1: 71.1 71.9 71.2 | +1: 163.6 165.1 165.4 | +2: 198.6 200.0 200.2 | Gold -1: 69.4 70.2 68.1 | +1: 164.8 166.4 167.2 | +2: 200.1 201.3 200.9
  neutral within about 2 units from -1 to +5 stops (up to 4 at +1 stop Portra), shadows a touch green-blue (paper black).
  Paper white of the model = 218 (base of the paper), not 255; paper black = 13..17.

## Part 2 - what the camera sees  [done]
- [E] (work/std_scene.py, std_scene2.py) Mid grey 0.184 (sRGB 118) sits at 0.0591 of full scale of the camera RGB (index 121 of the gamma table): 4.08 stops under full scale, 3.78 stops under the first full entry of the table.
- [E] IMPORTANT for the way back to the scene: matrix A of the camera is NOT the way to true sRGB. Test with the 24 patches of the ColorChecker through the model of Standard:
  with matrix A as "truth" Standard would show 1.5..2 times the chroma of the real patches; with the camera's own measured matrix (ColorMatrix2 of its raw files, D65, constants in code 0xB8D8C) Standard shows
  1.23 times the chroma and a mean hue error of 4.3 degrees = what an ordinary camera does. So scene-linear sRGB = camera RGB x inverse of ColorMatrix2:
  R 1.767 -0.678 -0.089 / G -0.231 1.752 -0.521 / B 0.025 -0.426 1.401 (rows sum to 1). An own LUT does not need this step (it works on finished pictures).
- target.py = Standard picture -> camera RGB -> scene -> film.py -> print with paper white = picture white, mid grey fixed. [E] The film's grey scale is then almost the one of Standard from -1 stop upwards
  (Standard / pure Portra: -1 70/69, 0 119/119, +1 175/174, +2 219/221, +3 241/246), only the shadows are deeper (-3 stops: 21 / 12) when the black of the paper is set to 0.
- [E] The three PURE film prints are too much alike for three buttons: 33 real scene colours, mean CIEDE2000 Portra-UltraMax 1.7, Portra-Gold 1.4, UltraMax-Gold 1.2 (each about 4 from Standard).
  Reason [R]: spektrafilm uses the same coupler matrix and the same paper for all of them. So I set the free knobs of the model per film (LOOKS in target.py, also written into the .json files under "film_model"),
  in the direction the three films are described (notes/f4/films/report.md). THIS IS MY CHOICE, not a number of spektrafilm:

  | | Portra 400 | UltraMax 400 | Gold 200 |
  |---|---|---|---|
  | exposure of the negative | +1 stop | 0 | 0 |
  | strength of the couplers (colour) | .86 | 1.18 | 1.02 |
  | hardness of the print | .88 | 1.28 | 1.06 |
  | black of the picture (0..255) / flat foot | 12 / 60, .4 | 3 / 40, .6 | 6 / 45, .45 |
  | print filters against neutral (M, Y) | -.1, -.6 (greys b* +.7) | +.7, +2.8 (greys b* -2.3) | -.9, -4.0 (greys b* +4.6) |
  | turns by hue | greens keep a tenth of the film's turn to yellow | sky 7 degrees to cyan, greens 7 degrees away from yellow, reds/blues stronger and darker | blues 3 degrees to cyan and weaker, foliage olive |

- SOFTENED against the pure film model, because it would be unpleasant every day: (1) greens: the model turns grass from hue 121 to 102..111 (straw); now 114 Portra, 121 UltraMax, 106 Gold in the camera; (2) paper white = white of the picture
  (the model's paper base is 218, its black 13..17); (3) from +1 stop on no grey is brighter than Standard and no channel is above the highest one of Standard, so nothing runs into white earlier; (4) very strong colours are pulled in to .94 of the edge of sRGB;
  (5) brightness of mid grey as in Standard (118..119), so the metering stays right.
  MADE STRONGER than the pure model, so that three buttons differ: contrast and coolness of UltraMax, warmth of Gold, softness and lifted black of Portra.

## Part 3 - fit  [done]
- fit.py (Levenberg-Marquardt, 115 numbers, samples = linear camera RGB of skin/pale/sky/leaf/red/warm/blue/other/dark/neon/grey + pixels of 14 pictures), check.py (greys, noise, clipping, hue steps, skins, distance between looks).
- [E] First fits (work/a_*, b_*): fresh samples CIEDE2000 mean skin .9-1.5, pale .8-1.4, grey .25-.6. Faults found by check.py, to be corrected:
  bright warm colours and skin reach 254 about .2 stops earlier than in Standard; mid grey 116..118 instead of 119; shadows of UltraMax lighter than wanted (17 for 13.7);
  UltraMax too close to Standard (2.1) and to the camera's own look "vivid" (2.2); its hue order turns back by .28 degrees at one place.
- [E] Second round (work/c_*): target got a flat foot (quieter deep shadows), a limit so that no channel is at its end before Standard has one there, UltraMax set harder and cooler (grade 1.28, filters .7 M 2.8 Y, sky turned to cyan);
  fit got bright samples (+1..+3.6 stops), a penalty for channels at 255 before Standard, flat luma factor from red over skin to yellow (nodes 74-155 degrees; before that skin noise in lightness was 2.4 times Standard), more weight on greys.
  Distance between looks (mean CIEDE2000, weighted samples): Portra/UltraMax/Gold to Standard 2.6/2.9/3.6, to My LUT 4.7/2.9/4.3, to vivid 4.1/2.6/3.8, to negative 3.2/3.1/3.5, to chrome 2.8/3.1/3.6; Portra-UltraMax 3.7, Portra-Gold 3.1, UltraMax-Gold 3.6
  (for comparison Standard-vivid 2.2, Standard-negative 2.3, Standard-My LUT 3.6).
- [E] Third round (work/f7_*, twice as many samples, seed 7) = the numbers that are delivered unless noted later. Settings of the three looks: LOOKS in target.py. Portra: colours .86, filters -.1 M -.6 Y (greys b* +.7), greens keep only a tenth of the
  film's turn to yellow; UltraMax: grade 1.28, filters +.7 M +2.8 Y (greys b* -2.3), sky turned 7 degrees to cyan, greens 7 degrees away from yellow; Gold: filters -.9 M -4 Y (greys b* +4.6).
- [E] make.py work/f7_ wrote portra400/ultramax400/gold200 .json, .cube (33 steps) and thumb_*.jpg (official sample pictures 10, 12, 15 through the camera numbers).

### Results of the delivered numbers (f7), all [E] with the camera model, nothing measured on the camera
Fit against target on fresh samples, CIEDE2000: Standard without look / mean of the fit / 95 % (worst of the four versions of the luma factor's fade):

| class | Portra 400 | UltraMax 400 | Gold 200 |
|---|---|---|---|
| skin | 2.25 / 1.15 / 1.82 | 3.93 / 2.02 / 3.41 | 4.29 / 1.28 / 2.06 |
| pale | 1.64 / .85 / 1.67 | 2.51 / 2.38 / 5.41 | 2.67 / 1.23 / 2.13 |
| sky | 3.6 / 1.92 / 2.97 | 5.81 / 4.08 / 7.36 | 3.62 / 1.79 / 2.83 |
| leaf | 6.52 / 1.41 / 2.79 | 4.82 / 2.26 / 4.83 | 7.19 / 1.84 / 4.19 |
| red | 6.21 / 1.45 / 3.06 | 5.92 / 3.29 / 6.38 | 5.44 / 2.37 / 4.53 |
| warm | 3.22 / 1.65 / 3.29 | 4.39 / 3.79 / 7.26 | 4.17 / 2.24 / 4.03 |
| blue | 4.4 / 2.9 / 5.36 | 7.78 / 5.75 / 12.13 | 4.74 / 2.74 / 4.72 |
| other | 4.86 / 2.24 / 4.05 | 7.41 / 4.46 / 9.63 | 4.87 / 2.49 / 4.62 |
| dark | 1.91 / .65 / 2.1 | 2.77 / .49 / 1.43 | 2.64 / .27 / .98 |
| neon | 8.28 / 3.85 / 9.65 | 9.9 / 8.21 / 18.63 | 8.78 / 5.21 / 11.82 |
| bright | 4.07 / 2.2 / 6.91 | 5.32 / 4.69 / 13.59 | 5.92 / 2.86 / 7.77 |
| picture | 2.23 / 1.08 / 2.36 | 3.84 / 2.18 / 5.24 | 4.21 / 1.37 / 2.9 |
| grey | 1.0 / .2 / .59 | 2.58 / .73 / 1.47 | 2.69 / .5 / 1.23 |

- Greys, G of 255 at -8..+4 stops: Standard 1 2 3 6 11 22 40 70 119 175 219 241 255;
  Portra 12 12 13 13 16 22 40 74 119 171 214 240 255 (b* +.7); UltraMax 3 3 4 4 6 12 27 61 118 184 221 241 255 (a* -.2 b* -2.3); Gold 6 6 6 7 9 14 31 67 117 175 216 240 255 (a* +.8 b* +4.6).
  Never falls. 254 is reached 3.75-3.77 stops over mid grey (as Standard), 250 at 3.62 / 3.59 / 3.62 (Standard 3.60). First point of the luma curve ("black") 193 / 48 / 96 of 4096.
- Distance between looks (mean CIEDE2000 of weighted samples): Standard to My LUT 3.7, vivid 2.2, negative 2.3, chrome 3.1, Portra 2.6, UltraMax 3.0, Gold 3.8; My LUT to P/U/G 4.7/2.9/4.4; vivid 4.0/2.7/4.0;
  negative 3.1/3.1/3.7; chrome 2.9/3.2/3.8; Portra-UltraMax 3.6, Portra-Gold 3.0, UltraMax-Gold 3.7. In coloured classes 4..8 from Standard.
- Steps in hue: largest CIEDE2000 step between hues half a degree apart at chroma 10/25/45: Portra .20/.40/.67, UltraMax .45/.60/.93, Gold .20/.41/.71 (Standard .97/1.64/2.35, My LUT .85/1.94/2.72). No hue turns back
  (UltraMax -.04 degrees in bright cyan and -.01 in dark green, both at chroma 45; Standard itself -.16, My LUT -.22).
- Highlights, first channel at 254 against Standard, class means: skin -.01/+.22/+.18 stops, pale +.03/+.16/+.10, sky +.13/+.97/+.48, leaf +.32/+.24/+.50, red +.51/+1.01/+1.20 (+ = later). Greys, skin and pale colours are not earlier by more than .05 stop (exception: 2 of 250 skin samples with UltraMax).
  Strongly saturated colours can be earlier. The hard count (work/clip_real.py, 250 colours a class): share that stands at 254 while Standard's highest channel is still under 235:
  Portra warm 1.6 %, others at most .4; Gold at most .4 %; UltraMax blue 10.0 %, cyan/teal ("other") 8.4 %, leaf 1.6 %, rest at most .4; My LUT blue 24.4 %, warm 7.6 %, leaf 2.8 %.
  On the 13 photos (work/clip_pictures.py) every look has FEWER full pixels than Standard: Standard 3.81 %, Portra 3.80, UltraMax 3.76, Gold 3.71 (My LUT 3.91); 2/3 stop brighter 5.01, 4.87, 4.54, 4.37 (My LUT 5.04).
  Newly full (Standard under 245) only in the picture with the hot lamps: UltraMax .28 %, My LUT 1.03 %.
- Noise, times Standard (lightness/colour), grey of Standard value 8, 15, 22, 30, 40, 118 and skin: My LUT .48/.41 .40/.35 .40/.36 .57/.52 .84/.75 1.19/1.17 .84/1.63; Portra .44/.29 .56/.36 .67/.43 .83/.51 .94/.58 .86/.65 .95/.83;
  UltraMax .32/.22 .34/.24 .39/.29 .62/.46 .93/.69 1.21/1.05 1.30/1.07; Gold .27/.13 .35/.17 .47/.24 .78/.41 .99/.57 .98/.79 1.20/1.02.
  Against My LUT in the shadows (Standard value 8..40): colour noise at or under My LUT, only Portra a little over it at 22 (.43 against .36). Lightness noise: under My LUT at 8 in all three; UltraMax like My LUT up to 22 and a little over at 30-40;
  Gold over My LUT from 22 on; Portra over My LUT from 15 on. Everything from 8 to 40 is under Standard. My LUT is so quiet there because it crushes the shadows (Standard 40 -> 25).
- Skins, L C h: light: Standard 75/13.7/49, P 73/14.2/53, U 77/14.1/45, G 75/19.9/59; east asian 67/22.8/56, P 66/23.0/59, U 69/24.6/54, G 67/30.7/63; medium 50/35.4/52, P 50/33.2/54, U 49/40.3/52, G 50/44.4/57;
  dark 28/31.8/42, P 28/26.1/47, U 24/31.8/42, G 26/34.9/46.
- No neon: pixels of the 14 pictures with Standard chroma > 70 (mean 81): My LUT 89, Portra 68, UltraMax 79, Gold 81.
- [E] work/cubes.py: the three .cube files read back with tools/lut.py: greys rise everywhere, white stays white (Gold blue 254.1), 0 -> 12 / 3 / 6, mid grey 118 -> 118.8 118.1 116.8 / 114.2 118.2 123.4 / 123.0 117.3 109.9;
  33 steps against the exact target on 6000 picture pixels: CIEDE2000 mean .12-.18, 95 % .39-.55, max 2.2.

## Part 4 - pictures  [done]
- [E] sheet_portra400.png, sheet_ultramax400.png, sheet_gold200.png (Standard | target | camera, 10 photos + 4 charts), sheet_all.png (Standard, vivid, negative, chrome, My LUT, three films), compare_films.png made with sheets.py "" and looked at:
  skin natural in all three, the three looks can be told apart at a glance (Portra soft and muted with lifted black, UltraMax clear and cool with cyan sky and fresh green, Gold warm with olive green), no steps in the wheel, less than Standard has at blue-violet.
  Seen differences to the targets: UltraMax reds more orange than the target (target is a deeper crimson), UltraMax sky less dark than the target; the thin diagonal lines in the sky of one picture stand in the TARGET column
  (8-bit steps of the JPEG blown up by the way back through Standard); in the camera columns they are only just visible in crops without scaling.

## Part 5 - do the numbers reach the registers?  [done]
- [E] regs/films_data.py (everything in regs/NAME/): the unchanged generator notes/tmp_lut/load/look_data.py takes all three jsons (limits of the records, rising gamma tables, black 193/48/96) and writes look_data.h.
- [E] regs/t_regs.py (copy of notes/tmp_lut/load/t_regs.py with my folders, 8 processes): official set-up function 3D7FA0 in the emulator, 401 runs per film, 0 wrong for Portra, UltraMax and Gold: 97 registers as computed
  (first point of the luma curve included: 3011D5C0 = 1 | black << 16), all other modes as without the module. Outputs: regs/o_*.txt. This proves the way of the numbers, not what the hardware does with a first point above 0 [U].
- [E] work/from_registers.py: second way from the numbers to the picture: values read back from the generated look_data.h (whole numbers, order of the words as the module writes them), pushed through a second, independent model
  (notes/tmp_lut/fit_check/mymodel.py) against the model with the .json: 8000 picture pixels, 8000 random camera colours, 400 greys: CIEDE2000 at most .015, at most .16 of 255. So the files hold what the sheets show, as far as the model of the blocks is right.
- [E] The menu's generator (notes/f4/menu/look_data.py with notes/f4/looks.json, called without writing) takes the three files: black 193/48/96, curve ends 4095, gamma tables rise and end at 8190.
  BUT its preview pictures leave out `black` (model notes/tmp_lut/fit/sheet.look_of): Portra's preview 12 units too dark on average (dark parts 11 instead of 23), Gold 6, UltraMax 3.
  Cure: add  "cube": "notes/f4/films2/NAME.cube"  to the entries in looks.json, or take thumb_NAME.jpg. [R] Later looks.json used own drawings ("image") for the three buttons, then this does not matter;
  fw4/look_data.h of that time holds exactly the delivered slopes and blacks.

## Part 6 - check of every picture  [done]
- [E] 13 pictures, all pixels, CIEDE2000 camera against target (Standard without look against target): Portra 1.01 (2.36), UltraMax 2.11 (3.85), Gold 1.31 (4.26). Outputs work/s_*.txt.
- [E] Pale blues, the fault of a first try with another LUT: not here. Chroma of the light sky of one picture (15 % of it): Standard 20.8; Portra target 20.4 camera 18.6; UltraMax 24.1 / 22.4; Gold 17.1 / 16.0; blue channel above 250: Standard 2 %, looks 1 / 3 / 0 %.
  White cloth, white in the shade: chroma at or under Standard for Portra and Gold, at most 1.7 above for UltraMax.
- [E] Largest coherent misses: UltraMax sky lighter than the target (143 195 244 for 122 174 227, 5.6), UltraMax reds more orange (226 71 32 for 209 73 48, 4.7), Gold red (228 76 24 for 210 78 38, 3.8); Portra nothing above 2.2.
- [E] Crops without scaling (work/close1.png, close2.png: sky, dark plants, dark rooms, faces; Standard | My LUT | films) looked at: faces natural, no steps, shadows without coloured specks. Very faint streaks in the sky come from the
  8-bit source picture and the way back through Standard; the camera starts from raw data.

## Open points
1. [U] Everything is computed with the model of the colour blocks, nothing is measured on the camera. Not established: order of the blocks, how the brightness factor of a hue fades towards grey (the fit holds for four versions of it), real noise.
   Test: one scene with skin, foliage, sky and a grey card from the same place in Standard and in the three looks, then compare with the .cube files (measure.py of notes/tmp_lut/fit).
2. [U] First point of the luma curve above 0 (193 / 48 / 96 of 4096): never used by the official program. The registers get it right [E]; if the hardware ignored it, only the darkest sixteenth of the brightness would be deeper, because the other points are absolute [I].
3. [E] One rule is not fully met: "not more noise in the shadows than My LUT". Lightness noise, times Standard, at Standard values 15 / 22 / 30 / 40: My LUT .40 .40 .57 .84, Portra .56 .67 .83 .94, Gold .35 .47 .78 .99, UltraMax .34 .39 .62 .93.
   My LUT crushes the shadows, these looks leave them open. All stay under Standard; colour noise is at or under My LUT (Portra at 22: .43 against .36).
4. [E] Highlights: on the photos every look has fewer full pixels than Standard. Only single, strongly saturated colours fill a channel earlier: UltraMax 8-10 % of the saturated blues and cyans (chroma 32-55), Portra and Gold under 2 % of any class; My LUT has 24 % of the blues.
5. [E] UltraMax follows its target least (sky lighter, reds more orange, blue class 5.8). The picture is pleasant, but it is the look that differs most from its .cube.
6. The differences between the three looks are partly my settings (table in part 2), because the film model alone puts them only 1.2-1.7 CIEDE2000 apart.

## Short texts for the guide (what the numbers and pictures show)
- 炮塔 400: 颜色淡、反差柔和，暗部带一点灰不死黑，草地偏灰绿，肤色自然
- 全能 400: 反差最大，整体偏冷，天空偏青，草地鲜绿，红色浓
- 金 200: 整体偏暖偏黄，草地变橄榄绿，蓝色变淡，肤色更暖

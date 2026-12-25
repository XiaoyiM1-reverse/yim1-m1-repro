<!-- part of the raw research notes, shortened: the values of a commercial LUT that served as the example are left out. See README.md in this folder. -->

# A 3D LUT (.cube) with the colour blocks of the YI M1

Marks: [E] ran in the emulator or computed, [R] read in code or data, [I] inferred, [U] unknown. Nothing here was measured on a photo of the camera.
Colour differences are CIEDE2000; 1 is just visible side by side, 2-3 is seen only in direct comparison. They hold for the model of the camera, not for the camera.

The camera has no 3D LUT. It has 24 hue nodes, a luma curve, matrices and a gamma table. tools/cube2look.py looks for the values of these blocks that come closest to a LUT:

- **A = the record of film_code.py, 89 bytes, nothing else** (24 hue nodes, 17 slopes). Uses only what already runs on the real camera. The example LUT: mean difference 2.5 on pictures (Standard untouched: 4.8).
- **B = record + 9 numbers for the chroma matrix + own gamma table.** Closer (1.8), but an own gamma table for one mode has never run on the camera.

## 1. How far the model can be trusted

| statement | mark |
|---|---|
| The equaliser is the last colour stage (register names: MAT_TOP, GAM_TOP with YCMAT and GAMMA, PST_TOP, YMED_TOP, CONTRAST, ZOOM, CEQ, YUV_PACK). So a look made of record A works on the finished Standard picture and does not depend on anything before it | R names, I order |
| Hue = atan2(Cr, Cb) of the JPEG values, 65536 = 360 degrees; luma 4096 = 1.0, chroma 16384 = 1.0 (the table of the gamut limit is the edge of sRGB in these units) | E |
| Factor = target / origin; 1.0 is 512 for luma and 4096 for chroma. Standard: L 0.82 / C 1.37 at 316 degrees, L 0.90 / C 1.07 from 332 to 356, C 1.17 from 181 to 227 and turn +11.4 at 181 and 191 | E values, I use as a factor |
| Linear blend between the nodes. Support: the official one-colour effect (423058) draws an edge of 1 degree with two nodes | I |
| The luma factor must fade towards grey, else Standard itself would make noise in greys. How fast: | U |
| Order of luma factor and curve | U, no effect (below) |
| JPEG of the camera in full-range sRGB | I |

Corrected in tools/colour_model.py against tools/lut.py: looks are held relative to Standard (this was the main fault: smoothness pulled towards 1.0 instead of Standard),
gamut limit instead of cutting R, G, B, curve as in the record (starts at 0, ends at 4095), turn limited to the byte, both matrices, fade as a parameter.
Check: an identity LUT gives back the official Standard table exactly and slopes 128. [E]

How much the unknown details matter (natural pictures, one LUT as example): A 2.41-2.50, B 1.70-1.81, whichever of 4 fades, 2 orders, 2 blends and 2 limits is true. [E]
What stays open for every LUT: whether the YI's Standard is like the Standard of the camera for which the LUT was made; nothing in the firmware tells that. [U]

## 2. Blocks that could be set per mode

| block | how | gain for the example LUT (mean CIEDE2000 on pictures / greys; A alone gives 2.5 / 2.7) | state |
|---|---|---|---|
| chroma matrix (RGBLMAT B) | 9 words at the hook of 3D751C | 2.25 / 1.25: the bluish greys | data path used by official Vivid and by our silver look |
| luma matrix (RGBLMAT A) | same hook | on top of B 0.06: not worth it | used by our silver look |
| own gamma table | pointer in 3E6D58, 4 KB (8 KB with the table for the highlight range) | 2.14 / 2.65; with the chroma matrix 1.8 / 1.2 | the official program switches between two tables the same way; not tried by us |
| YCMAT | 4 words | none: a linear map of the chroma plane is a factor and a turn per hue, the nodes do that already | |
| overall gain 3011D7F8 | 1 word | none, same as all chroma factors | |
| C_SAT_C (chroma gain curve, official above ISO 10636) | 17 points | 2.3 if it depends on luma, 2.2 if on chroma | which one: U |
| CUVCONT, second curve 3011D800, knee and coring words | | | meaning U, not used |

Limits kept by the fit: chroma factor at most 1.56 (Standard has 1.37), luma factor 0.88-1.11, small steps between neighbouring nodes, so no banding. Strong colours that hit the
edge of sRGB get a higher weight, so that strong reds keep some drawing. A turn of a node ends at the end of the byte (+-22.3 degrees). [E]

## 4. Putting it in

**A, module:** write the 89 bytes to 0x40000000 + address of a slot, then dcache_drop(address, address + 88). Slots in 3.2-f2 [E]: 3E6748 (mode 18, vivid),
3E67A1 (27, negative), 3E67FA (01, chrome). The program reads the record at every set-up 3D7FA0 with that mode. 
**A, flash:** in tools/films.py patches() use the record from the json of cube2look.py in place of one `record(k)`.

**B:** the same, plus the matrix and an own gamma table. The module does all this for its own looks: src/module/look.c (look_film_v, look_matrix_v, look_gamma_v), numbers from tools/look_data.py.

**Trap for every hook inside 3D7FA0:** the official set-up builds register 3011801C (contrast block, normally 808) from stack words that an earlier function has left below.
The first hooks with push/pop changed it in every mode. The hooks in look.c do not touch the stack. [E]

Checked with tests/t_regs.py: all registers as computed on the PC, the other modes unchanged, no other register differs from Standard (B: only 30116010, the official copy of a matrix word).
The emulator shows what the program writes to the colour hardware, not what the hardware makes of it.

## 5. Other LUTs

    python tools/cube2look.py FILE.cube data/looks/my_lut.json [--front] [--pictures A.jpg ...]     A in 10 s, B (--front) in about 1 minute
    python tools/lut_sheet.py data/looks/my_lut.json FILE.cube OUT.png A.jpg B.jpg C.jpg            comparison picture
    python tools/look_data.py data/looks/looks.json                                                 numbers for the module
    python tools/build_module.py                                                                    new M1PLUS.BIN
    python tests/t_regs.py 0                                                                        registers in the emulator

For LUTs made for finished pictures only, not for log. A LUT that tints shadows and highlights differently comes out neutral with A.

## 7. Not established

- No picture of the real camera was available: every difference above is a value of the model. [U]
- How the luma factor fades towards grey, how the hardware blends between nodes, input of C_SAT_C, meaning of CUVCONT, of the second curve 3011D800 and of the knee words. [U]
- Only the registers written by the set-up 3D7FA0 were compared. Whether something outside it depends on the colour mode was not checked. [U]
- Record B without its two hooks gives wrong contrast: its luma curve is made for the own gamma table. Never write record B alone. [E, from the slopes]

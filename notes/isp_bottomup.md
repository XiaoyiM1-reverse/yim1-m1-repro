<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/isp_bottomup.md -->

# Image pipeline from the registers up: where tone and colour come from

YI M1 firmware 3.2-cn, unpacked main program. Offline work only: static analysis plus single functions run in `tools/armemu.py`. No camera was connected, so nothing here has been seen on real pictures.

"Verified" means read in the code or data and confirmed by running the firmware's own function in the emulator (or by the method named). Everything marked "inferred" is a conclusion without such a test.

Reproduce: `PYTHONUTF8=1 python tools/isp_probe.py --json --plot` (42 checks, about 30 s). All values: `notes/isp_tables.json`. Plot: `notes/isp_tone_curves.png`.

## 1. Answers

1. **Main gamma.** One curve for all channels, 2,048 entries of u16, 11-bit index, 13-bit output (full scale 8190). It is stored as is in .data and the hardware fetches it by DMA from SDRAM. Neither registers nor the SBUS port carry it. Two tables exist, chosen by an index: `0xC09EF75C` (normal) and `0xC09F075C` (still exposed one stop under). The colour mode never changes it.
2. **Matrices.** Two 3x3 matrices per configuration (RGBLMAT A and B, 512 = 1.0), one RGB to YCbCr matrix (YCMAT) and one YCbCr to RGB matrix (RGBMAT_PL, 128 = 1.0). None depends on the illuminant, the white balance or the colour space (each input was varied on its own). Matrix B and YCMAT are replaced for Vivid, and matrix B is set to zero for both black-and-white modes.
3. **Hue and saturation stage.** Yes: the colour equaliser CEQ. It has 24 hue nodes, each with an origin and a target for luma, chroma and hue, plus a 17-point luma curve, an overall gain and a limit at the sRGB gamut edge (16 nodes). No 3D table stage was found.
4. **Where the colour mode acts.** Exactly four instructions in the whole configuration read it: `0x3E5C1C` (matrix B), `0x3E5C8C` (YCMAT), `0x3E665C` (CEQ and luma curve) and `0x3E5B6C` (three edge or chroma words). Any number other than 0x01, 0x18, 0x26 and 0x27 gives exactly the Standard registers (all values 0..0xFF and three larger ones tried for still, live view and movie).
5. **Still, live view and movie** use separate copies of the tables, but the copies hold the same values and pass through the same override functions. A look added there therefore reaches all three (verified at register level).

## 2. Memory rules a patch depends on

- The start-up code (`0x2420`) programs a protection unit (CP15 c6 regions). There is no MMU and no address translation. The last set-up is: 0x00000000-0x0FFFFFFF cached and **read-only**; 0x40000000 and 0x80000000 (1 GB each) uncached; 0xC0000000 (1 GB) cached, read and write; the first 4 KB read-only. A store to .text or .rodata through its low address will fault. (Read from the code. The encoding is that of an ARM946E-S type core, not an ARM926EJ-S.)
- 0x0xxxxxxx, 0x40xxxxxx and 0xC0xxxxxx are the same SDRAM. Evidence: the firmware converts pointers for DMA by subtracting 0xC0000000 or 0x40000000 (64 places use the same pair of instructions, for example `0x2AD0AC`), and .data at 0xC09B0000 continues exactly where .rodata ends (0x9AFE18). Inferred, strong.
- The gamma loader does not convert its pointer. It stores `pointer >> 2`, and the register keeps 29 bits, so the DMA gets 0x409EF75C for 0xC09EF75C. Give a new table the 0xC0... form of its address, as the stock tables have. Four-byte alignment is enough, because the stock tables are not aligned any better.
- A table that is part of the image needs no cache handling, because it is loaded the same way as the stock tables. A table computed at run time would need a data-cache clean before the DMA reads it. Both points are inferred.

## 3. Control flow

`0x3D7FA0(kind, ctx)` writes the whole configuration. It finds the column of the enable table (`0x3D609C`), then calls seven functions listed at `0xC09E388C`. Each block follows the same steps:

    provider[index](kind, u8 *flag, data *, ctx)   copies a table, says whether to use it
    formatter(flag, data, struct)                  makes one word per register field
    fill function                                  puts in the default when flag is not 1
    override(kind, struct, ctx)                    colour mode, scene program, ISO; skipped for kind 0x17
    writer(struct, bank)                           writes shadow RAM

The drivers write shadow RAM at 0x3021xxxx (bank 1 is +0x30000), never the hardware registers. `0x2ADBD8(bank)` builds the list that loads the hardware registers 0x3011xxxx from it. So 0x3011xxxx and 0x3021xxxx are the same blocks, not a still and a live version.

- **bank** = `0x3D8D10(kind)`: bank 1 for kinds 1, 2, 6, 7, 0xF, 0x17, otherwise bank 0.
- **table index** = `0x3D613C(kind, ctx)`, used by every provider table: still = 1, or 2 when u8 ctx+0x120 (flag_mix_acq) is 1. Movie by ctx+0x130: 2 gives 5, 3 gives 4, 5 gives 9, 6 gives 8, 7 gives 7, anything else 6. Every other kind = 3.

All call sites of `0x3D7FA0` (the kind was read at each call; "movie" and "live" rest on the debug tags AFT:AcqMov and AFT:SetMonit in those functions):

| call site | inside | kind | note |
|---|---|---|---|
| 0x355B28 | 0x355AEC | 0x1 | still capture path 0x3580E4 |
| 0x3E9B6C | 0x3E9A4C | 0x1 | still |
| 0x356A60 | 0x35696C | 0x0 | live |
| 0x3573DC | 0x3572BC | 0x0 | live; gamma index 0 loaded again at 0x3573F0 |
| 0x358A50 | 0x35894C | 0x0 | live, debug tag AFT:SetMonit; gamma index 0 loaded again at 0x358A98 |
| 0x35A8CC | 0x35A84C | 0x0 | live |
| 0x36F390 | 0x36F324 | 0x0 | live |
| 0x392270 | 0x3921D8 | 0x0 | live |
| 0x3D9228 | 0x3D91DC | 0x0 | live |
| 0x358724 | 0x358544 | 0x3 | movie, debug tag AFT:AcqMov |
| 0x358750 | 0x358544 | 0x3 | movie, debug tag AFT:AcqMov |
| 0x3D8E0C | 0x3D8D9C | 0x15 | no tone or colour block enabled |
| 0x3D8E2C | 0x3D8D9C | 0x16 | no tone or colour block enabled |
| 0x355BE0 | 0x355B38 | variable | kind from the caller (imaging input structure) |
| 0x355C2C | 0x355BEC | variable | kind from the caller |
| 0x355CC0 | 0x355C88 | variable | kind from the caller |
| 0x3CF550 | 0x3CF3C4 | variable | kind from the caller; gamma index 0 loaded before it at 0x3CF544 |
| 0x3D816C | 0x3D815C | variable | kind from the caller |

Single blocks can also be applied again on their own: `0x355D38` CONTRAST, `0x355DB0` GAMDEC, `0x355DF8` YCMAT, `0x355E44` CEQ, and `0x355EF0` CEQ after a change of color_management. They call the same block functions and overrides, and YCMAT and CEQ then get the same values as from the full configuration (tested). `0x356104` and `0x356154` only redo noise filters and C_SAT_C.

Useful ctx fields: +0x10 cam_exp_program, +0x14 cam_evmode, +0x18 cam_scene, +0x3C cam_wb, +0x40 cam_color_level, **+0x44 cam_color_mode**, +0x4C cam_adj_pic, +0x50 cam_edge, +0x70 ISO, +0x120 flag_mix_acq, +0x130 movie table selector, +0x13C color_management, +0x148 bank, +0x178 = 10 for the one-stop extended range. `0x3D8A08` fills it from the parameter block at 0xC1469694 (cam_color_mode is 0xC1469728).

Colour mode chain: setting 0..4 of property 0xB -> `0x41464` with the byte map `0x52A59A` = 00 18 27 01 26 -> u32 0xC140108C -> parameter block +0x94 -> ctx+0x44. Standard 0x00, Vivid 0x18, Portrait 0x27, NaturalBW 0x01, HContrastBW 0x26.

## 4. Blocks and drivers

The register dumper prints a block name **before** its ranges, so a list made from its output is easily shifted by one block. Pairs checked by running the dumper `0x268360`; register to shadow map checked by running `0x3D9294`; field positions checked by setting each struct word to 1 and to all ones.

| block | registers | shadow, bank 0 | formatter | writer | content |
|---|---|---|---|---|---|
| IGAMMA | 0x30115000-3C | 0x30210C54 | none | 0x41C770 control, 0x41C7E4 curve | 3 control words, 27 curve values, two per register. Always the default |
| RGBLMAT | 0x30115100-134, 13C | 0x30210C94 | 0x41C8A4 (A), 0x41CA14 (B) | 0x41C980, 0x41CADC, 0x41CB70, 0x41C964 | two 3x3 matrices, signed 11-bit fields, 512 = 1.0 |
| PSTIGAM | 0x30115200-234 | 0x30210CD4 | none | 0x41CBA0 | 27 curve values. Always the default |
| GAMDEC | 0x30115804-808, 820-834 | 0x30210D0C | 0x41CE90 | 0x41CF50, 0x41CED0 | 4 bytes, 64 0 64 0 |
| GAM_BAS | 0x30115900-984 | 0x30210D48 | none | 0x41CFCC | 2-bit select in 0x30110024 bits 12-13 (1) and 64 values, all 0. Always the default |
| YCMAT | 0x30115A00-A24, A2C | 0x30210DD0 | 0x41D1A4 | 0x41D258, 0x41D210, 0x41D2C4, 0x41D2FC | RGB to YCbCr |
| GAMMA TABLE | 0x30115B00-B10 | 0x30210E00 | - | only cleared, 0x22DC84 | table port by its name; no code writes anything but 0, so its fields are unknown |
| SBUS GAMMA | 0x30115B14-B24, B2C | 0x30210E10 | - | only cleared, 0x22DCAC | port enables, saved and restored by 0x26137C / 0x261A04 |
| RGBMAT_PL | 0x30115B80-BA0 | 0x30210E24 | none | 0x41D318 | 9 words, signed 9-bit, 128 = 1.0 |
| GAMINT | 0x30115BB0 | 0x30210E48 | none | 0x41D378 | w0, w1<<8, w2<<16 = 10, 19, 3 |
| Y_GAMMA | 0x30115E00-E44, E4C | 0x30210E4C | 0x41E7D4 | 0x41EF2C, 0x41EF10 | 17-point luma curve, off in the stock firmware |
| YUVHMF | 0x30116000-14, 1C | 0x30210E9C | 0x41FB28 | 0x41FBAC, 0x41FBD4 | 0x30116010 receives a copy of B[1] |
| APSUP | 0x30116500-54C | 0x30210EFC | 0x41F5D0, 0x41FC3C | 0x41F710, 0x41F848, 0x41FF0C, 0x41FF90 | also writes 0x30116704 |
| CUVCONT | 0x30116700-714 | 0x30210FA8 | 0x420378 | 0x4203A8, 0x4203E4 | |
| CSUP | 0x30116800-824 | 0x30210FC8 | 0x4200D4, 0x4201AC | 0x420090, 0x420150, 0x42016C, 0x420220 | chroma suppression, 100 100 100 0 0 0 and 850 890 920 1026 4 0 |
| CKNEE | 0x30116A00-A1C | 0x30211000 | 0x420260 | 0x4202CC, 0x420324 | chroma knee, provider flag 0 |
| C_SAT_C | 0x30117B00-B5C | 0x3021116C | 0x420D0C | 0x4215E0, 0x421618 | chroma gain curve, 1024 = 1.0; its override 0x3E5F0C keeps it flat below ISO 10636 |
| CONTRAST | 0x30118000- | 0x302111D4 | 0x421780 | 0x421EFC, 0x422070 | follows Y_GAMMA: registers 0x30118094-A0 and B4-C0 change when that curve is on |
| CEQ, CEQ_ORG, CEQ_TGT, CEQ24 | 0x3011D000-1BC, 500-5BC | 0x30211D10, D28, EC8 | 0x41D3A4 | 0x41DAAC, 0x41D944 | colour equaliser, 24 nodes |
| CEQ_KNEE, CORING, OFFSET, COMPATI, CORING2 | 0x3011D64C-6FC | 0x30211FD0 | none | 0x41D944, 0x41DAAC | fixed values in code, the same in every mode |
| CEQ_CLIP | 0x3011D014, 700-7F8 | 0x30212070 | 0x423058 | 0x422FAC, 0x423E78 | limit at the gamut edge, 16 nodes; overall gain in 0x3011D7F8, 128 = 1.0 |
| CEQ_YGAM | 0x3011D600-644 | 0x30211F88 | 0x41DFCC | 0x41E6E8 | 17-point luma curve |
| no name | 0x3011D800-848 | 0x3021216C | 0x4240C4 | 0x4247F8 | second 17-point curve, off |

Exact fields and structures are in appendices A and B.

Completeness: the writers above are called only by the boot-time defaults (functions between 0x22DA24 and 0x22E67C) and by the block functions under `0x3D7FA0` or their single-block entries. The one exception is C_SAT_C, which `0x3D849C` and `0x3D8650` also rewrite together with the noise filters. Other code that names these shadow addresses only saves, clears or restores enable bits (0x260758 and neighbours), copies whole banks (0x2A12B0) or reads them (0x2AB3F4, 0x4268D0). Checked through call and literal references; a computed address could escape this.

## 5. Main gamma

- Pointer table `0x877DC8` (.rodata) = {0xC09EF75C, 0xC09F075C}, only user `0x3E6D98`, literal word at 0x3E6DC4. Each table has 4,096 bytes.
- Path: override `0x3E5CE4` sets the index -> loader `0x3E6D58(kind, s16 *index, ctx)` -> `0x22F7A0` stores mode 1 and six pointers per bank in .bss 0xC1573F7C -> `0x22F824` -> `0x2B1C30` writes the DMA registers: pointers 0x30200094-A8, mode 0x30200034 bits 6:4, enables 0x30200080 and 0x30200050; bank 1 at +0x100. Only pointer 0 is ever set. Index -2 would skip the load.
- Index 1 needs kind 1 and ctx+0x178 = 10. That value comes from `0x85C80(use, setting)`: 10 when the setting is 3 and use is 0, 1, 3 or 5, otherwise 0. Its four callers pass the u32 at 0xC1401124. The same 10 lowers the ISO by one stop: `0x3599D4` calls `0x35D254`, which works in tenths of a stop (400 becomes 200). Table 1 is table 0 one stop later in the shadows and midtones (T1[2i] = T0[i] within 2 for i < 646) with a softer shoulder.
- Whether the hardware could take separate R, G and B tables is **not established**. There are six pointers and a mode field, but this firmware only ever uses one pointer with mode 1.

| index | table 0 | % of full scale | table 1 | % of full scale |
|---|---|---|---|---|
| 0 | 1 | 0.0 | 0 | 0.0 |
| 1 | 51 | 0.6 | 26 | 0.3 |
| 16 | 726 | 8.9 | 384 | 4.7 |
| 32 | 1330 | 16.2 | 726 | 8.9 |
| 64 | 2364 | 28.9 | 1330 | 16.2 |
| 128 | 3962 | 48.4 | 2364 | 28.9 |
| 256 | 5754 | 70.3 | 3962 | 48.4 |
| 512 | 7098 | 86.7 | 5754 | 70.3 |
| 1024 | 7778 | 95.0 | 7098 | 86.7 |
| 1536 | 8082 | 98.7 | 7698 | 94.0 |
| 2047 | 8190 | 100.0 | 8190 | 100.0 |

Both tables pass: they never decrease and reach full scale (index 1662 and 1919). Table 0 starts at 1, not 0. Which light level an index stands for was not established.

## 6. Matrices

Rows are stored own channel first: R (R,G,B), **G (G,R,B)**, B (B,R,G). Checked with marker values through the firmware's own repacking function `0x3562F8`. Below, in normal R, G, B column order (rows R / G / B):

- A, all modes: 1.615 -0.645 0.029 / -0.135 1.113 0.021 / 0.055 -0.320 1.266
- B, Standard and Portrait: 1.615 -0.645 0.029 / -0.076 1.113 -0.037 / 0.094 -0.359 1.266
- B, Vivid (code constants at 0x3E5C50): 1.498 -0.594 0.096 / 0.018 0.926 0.057 / 0.131 -0.027 0.896
- B, NaturalBW and HContrastBW: all zero

Raw values: A [827, -330, 15, 570, -69, 11, 648, 28, -164], B [827, -330, 15, 570, -39, -19, 648, 48, -184], Vivid B [767, -304, 49, 474, 9, 29, 459, 67, -14]. All rows sum to 512, so white stays white. Matrix A probably feeds the luma path and B the chroma path: the black-and-white modes clear only B (inferred, strong).

Register packing for A (B is the same at +0x18): 0x30115100 [10:0]; 0x30115104 [10:0], [26:16]; 0x30115108 [10:0]; 0x3011510C [10:0], [26:16]; 0x30115110 [10:0]; 0x30115114 [10:0], [26:16].

**YCMAT** has seven values: YR YG YB (4096 = 1.0) in 0x30115A00/A04/A08, c3 and c4 in 0x30115A14 [9:0] and [25:16], c5 and c6 in 0x30115A18 [9:0] and [25:16].

    Y  = (YR*R + YG*G + YB*B) / 4096
    Cb = 0.5 * (c4*(B-G) + c3*(R-G)) / 256
    Cr = 0.5 * (c5*(R-G) + c6*(B-G)) / 256

The formula is inferred: with the default values it gives the JPEG matrix to within 0.001. c4 and c5 must be unsigned 10-bit values, because Vivid uses 793; c3 and c6 are negative numbers.

| set | raw values | note |
|---|---|---|
| default `0xC09D302C` | [1224, 2403, 469, -86, 256, 256, -42] | JPEG / BT.601, passes; used for kind 0x17 |
| Standard, Portrait, both BW | [1225, 2404, 467, -90, 360, 320, -42] | main Cb term 1.41 times, main Cr term 1.25 times JPEG |
| Vivid (code, override 0x3E5C8C) | [1225, 2404, 467, -167, 793, 435, -108] | main Cb term 3.10 times, main Cr term 1.70 times JPEG |

RGBMAT_PL `0xC09D3060` = [128, 0, 179, 128, -44, -91, 128, 227, 0]: the exact inverse, YCbCr to RGB (passes).

DNG colour matrices are constants in code (0xB8CF0, 0xB8D8C), not pipeline values. ColorMatrix1 1.0702 -0.3867 -0.0044 / -0.4003 1.2850 0.4350 / -0.0384 0.0962 0.8216; ColorMatrix2 0.7158 -0.1911 -0.0606 / -0.3603 1.0669 0.2530 / -0.0659 0.1236 0.5530. The camera to sRGB matrix derived from ColorMatrix2 agrees with the R and B rows of matrix A to within 0.15, which supports the reading of RGBLMAT as camera RGB to sRGB.

Addresses of all copies (values are identical in every copy):

| table index | matrix A | matrix B | YC matrix | CEQ (0x120 bytes) | CEQ_YGAM points (.bss) | Y_GAMMA points (.bss) |
|---|---|---|---|---|---|---|
| 0, 1 (still) | 0xC09E52A0 | 0xC09E52B4 | 0xC09E4850 | 0xC09E7BAC | 0xC15A3A40 | 0xC15A3A64 |
| 2 (still, mix flag) | 0xC09E57C8 | 0xC09E57DC | 0xC09E4850 | 0xC09E8F10 | 0xC15A41A4 | 0xC15A41C8 |
| 3 (live view, others) | 0xC09E5CFC | 0xC09E5D10 | 0xC09E4D08 | 0xC09EA274 | 0xC15A48FC | 0xC15A4920 |
| 5, 8 (movie) | 0xC09E62A8 | 0xC09E62BC | 0xC09E4E68 | 0xC09EB540 | 0xC15A4FDC | 0xC15A5000 |
| 4, 7, 9 (movie) | 0xC09E6854 | 0xC09E6868 | 0xC09E4FC8 | 0xC09EC80C | 0xC15A56BC | 0xC15A56E0 |
| 6 (movie, default) | 0xC09E6E00 | 0xC09E6E14 | 0xC09E5128 | 0xC09EDAD8 | 0xC15A5D9C | 0xC15A5DC0 |

## 7. Colour equaliser

The table is u16[6][24]: origin luma, chroma, hue, then target luma, chroma, hue. `0x41D3A4` shifts the chroma arrays left by 2. Hue is atan2(Cr, Cb) with 65536 = 360 degrees. That is verified: `0x423058` converts degrees with (deg << 16) / 360, and the 60-entry luma table at 0xC0A00AB8 follows the luma of saturated sRGB colours on this axis (correlation 0.997). That the first array is luma and the second chroma is inferred from the gamut table below, which has the same order and passes a numeric test.

Ratios are target divided by origin. The colour names use the JPEG matrix:

| node | hue (deg) | nearest primary | Standard: hue shift | chroma ratio | luma ratio | Vivid: hue shift | chroma ratio |
|---|---|---|---|---|---|---|---|
| 0 | 11.0 | blue to magenta | 0.0 | 1.000 | 1.000 | 0.0 | 1.000 |
| 1 | 43.9 | magenta | 0.0 | 1.000 | 1.000 | 0.0 | 1.000 |
| 2 | 74.2 | magenta to red | 0.0 | 1.000 | 1.000 | 0.0 | 0.879 |
| 3 | 108.1 | red | 0.0 | 1.000 | 1.000 | 0.0 | 0.879 |
| 4 | 127.0 | red to yellow | 0.0 | 1.000 | 1.000 | 0.0 | 0.781 |
| 5 | 128.8 | red to yellow | 0.0 | 1.000 | 1.000 | 0.0 | 0.781 |
| 6 | 129.7 | red to yellow | 0.0 | 1.000 | 1.000 | 0.0 | 0.781 |
| 7 | 134.9 | red to yellow | 0.0 | 1.000 | 1.000 | 0.0 | 0.781 |
| 8 | 142.3 | red to yellow | 0.0 | 1.000 | 1.000 | 0.0 | 0.879 |
| 9 | 154.5 | red to yellow | 0.0 | 1.000 | 1.000 | 0.0 | 0.977 |
| 10 | 162.4 | yellow | 0.0 | 1.000 | 1.000 | 0.0 | 0.977 |
| 11 | 180.9 | yellow | 11.4 | 1.172 | 1.000 | 11.4 | 1.172 |
| 12 | 190.8 | green to yellow | 11.3 | 1.172 | 1.000 | 11.3 | 1.172 |
| 13 | 226.5 | green | 0.0 | 1.172 | 1.000 | 0.0 | 1.172 |
| 14 | 281.7 | cyan | 0.0 | 1.000 | 1.000 | 0.0 | 1.000 |
| 15 | 306.6 | blue to cyan | 0.0 | 1.000 | 1.000 | 0.0 | 1.000 |
| 16 | 316.2 | blue to cyan | 0.0 | 1.367 | 0.820 | 0.0 | 1.000 |
| 17 | 316.8 | blue to cyan | 0.0 | 1.367 | 0.820 | 0.0 | 1.000 |
| 18 | 328.2 | blue to cyan | 0.0 | 1.000 | 1.000 | 0.0 | 1.000 |
| 19 | 329.0 | blue to cyan | 0.0 | 1.000 | 1.000 | 0.0 | 1.000 |
| 20 | 331.6 | blue to cyan | 0.0 | 1.074 | 0.898 | 0.0 | 1.000 |
| 21 | 341.5 | blue | 0.0 | 1.074 | 0.898 | -3.8 | 1.000 |
| 22 | 342.0 | blue | 0.0 | 1.074 | 0.898 | 2.8 | 1.000 |
| 23 | 356.2 | blue | 0.0 | 1.074 | 0.898 | -8.7 | 1.000 |

Registers: nodes 0-15 at 0x3011D020 (origin luma), 060 (chroma), 0A0 (hue), 0E0, 120, 160 (targets); nodes 16-23 at 0x3011D500, 520, 540, 560, 580, 5A0. Struct offsets: +0x1C, 5C, 9C, DC, 11C, 15C and +0x1B8, 1D8, 1F8, 218, 238, 258; luma curve at +0x278; overall gain at +0x4A8.

Vivid uses chroma origin 0x400 for all nodes and Standard uses 0x1000 (register units, probably 0.0625 and 0.25 on the 16384 = 1.0 scale). How the hardware uses the origin chroma is not established, so keep the origin of whichever set you start from and change the targets.

**Hue angles move with the YC matrix.** If the equaliser works on the output of YCMAT, as the register order suggests, saturated colours arrive at these angles, so choose nodes with the matrix of the look:

| colour | JPEG matrix: hue, chroma | Standard matrix | Vivid matrix |
|---|---|---|---|
| red | 108.6 deg, 0.53 | 105.7 deg, 0.65 | 111.0 deg, 0.91 |
| yellow | 170.7 deg, 0.51 | 173.3 deg, 0.71 | 172.2 deg, 1.56 |
| green | 231.5 deg, 0.53 | 225.8 deg, 0.76 | 207.6 deg, 1.38 |
| cyan | 288.6 deg, 0.53 | 285.7 deg, 0.65 | 291.0 deg, 0.91 |
| blue | 350.7 deg, 0.51 | 353.3 deg, 0.71 | 352.2 deg, 1.56 |
| magenta | 51.5 deg, 0.53 | 45.8 deg, 0.76 | 27.6 deg, 1.38 |

**Gamut limit.** `0x423058` builds 16 nodes (luma 4096 = 1.0, chroma 16384 = 1.0, hue) from an 8-byte record. Byte 0 is a preset number; every provider uses preset 0. Compared with the most saturated sRGB colours at the same hue, preset 0 is the edge of sRGB, with red held at 91 % chroma. That it limits the output is inferred from the register block name CEQ_CLIP. Presets 1 and 2 are wider and unused.

| node | hue (deg) | luma | chroma | luma against sRGB edge | chroma against sRGB edge |
|---|---|---|---|---|---|
| 0 | 10.9 | 0.213 | 0.450 | 0.996 | 0.996 |
| 1 | 33.0 | 0.312 | 0.461 | 0.996 | 0.996 |
| 2 | 51.6 | 0.411 | 0.532 | 0.996 | 0.996 |
| 3 | 69.7 | 0.374 | 0.466 | 0.996 | 0.980 |
| 4 | 90.2 | 0.336 | 0.471 | 0.996 | 0.996 |
| 5 | 108.6 | 0.298 | 0.481 | 0.996 | 0.911 |
| 6 | 127.8 | 0.493 | 0.454 | 0.996 | 0.996 |
| 7 | 150.4 | 0.688 | 0.439 | 0.996 | 0.981 |
| 8 | 170.8 | 0.883 | 0.505 | 0.996 | 0.996 |
| 9 | 202.1 | 0.731 | 0.445 | 0.992 | 0.992 |
| 10 | 231.6 | 0.585 | 0.532 | 0.996 | 0.996 |
| 11 | 249.7 | 0.623 | 0.467 | 0.996 | 0.982 |
| 12 | 270.2 | 0.660 | 0.474 | 0.996 | 1.002 |
| 13 | 288.6 | 0.698 | 0.526 | 0.996 | 0.996 |
| 14 | 319.0 | 0.408 | 0.443 | 1.002 | 1.001 |
| 15 | 350.8 | 0.114 | 0.505 | 0.996 | 0.996 |

HContrastBW runs the same code as Vivid, so a change to the Vivid equaliser or curve also changes HContrastBW.

Inferred room: after each base table there are ten more byte-identical copies. No reader was found in 602 emulated configurations, and no pointer or literal refers to them.

| after table index | first copy | end (exclusive) | bytes |
|---|---|---|---|
| 1 | 0xC09E7D64 | 0xC09E88A4 | 2880 |
| 2 | 0xC09E90C8 | 0xC09E9C08 | 2880 |
| 3 | 0xC09EA394 | 0xC09EAED4 | 2880 |
| 5 | 0xC09EB660 | 0xC09EC1A0 | 2880 |
| 4 | 0xC09EC92C | 0xC09ED46C | 2880 |
| 6 | 0xC09EDBF8 | 0xC09EE738 | 2880 |

One gap holds 2,880 bytes, so a 4,096-byte gamma table does not fit.

## 8. 17-point luma curves

Three blocks share one format: Y_GAMMA, CEQ_YGAM and the unnamed one at 0x3011D800. Points sit at input 0, 256, ... 4096 and the output is 12-bit. A struct or register set holds 34 words: enable, y0..y15, slopes t0..t16 (128 = 1.0). Two values share one register, and y15 and t16 stand alone.

What the formatters compute from 17 points p0..p16 (exact on 54 test curves for each of the three, including steps, random and falling points):

    t0 = (p1 - p0 + 1) >> 1        ti = (p[i+1] - p[i-1] + 2) >> 2        every t limited to 0..1023
    y0 = p0                        y[i+1] = min(4095, y[i] + t[i] + t[i+1])
    t16 = p16 + 1 - y15 - t15, limited to 0..1023

**With flag 0 the formatters write only the enable word (0).** In Standard and NaturalBW the other 33 words of CEQ_YGAM are leftover stack contents, which is harmless while the curve is off. Code that switches a curve on inside the CEQ override must therefore write all 34 words (tested by filling the stack with garbage: only these 18 registers change, and only in these two modes).

So a falling piece becomes flat, and the curve passes close to the given points, not exactly through them. A raised black (p0 > 0) and a lowered white (p16 < 4095) are accepted. `curve_format()` in the probe does this calculation. All stored curves obey y[i+1] - y[i] = t[i] + t[i+1], which means the slope changes linearly inside a segment.

| curve | table (.rodata) | used by | y0..y15 | slopes t0..t16 | end value |
|---|---|---|---|---|---|
| vivid | 0x87747E, 0x68 bytes | cam_color_mode 0x18 or 0x26 | 0 210 425 670 935 1210 1488 1778 2061 2331 2605 2893 3166 3422 3693 3936 | 114 96 119 126 139 136 142 148 135 135 139 149 124 132 139 104 55 | 4095 |
| portrait | 0x8773F6, 0x88 bytes | cam_color_mode 0x27 | 0 335 671 951 1217 1474 1715 1985 2257 2499 2738 2976 3202 3443 3683 3911 | 153 182 154 126 140 117 124 146 126 116 123 115 111 130 110 118 75 | 4104 |
| level -4 | 0x8774E6, 0x70 bytes | program 5, evmode 8 | 0 311 562 794 1022 1264 1508 1760 2004 2223 2444 2670 2900 3151 3432 3733 | 181 130 121 111 117 125 119 133 111 108 113 113 117 134 147 154 209 | 4096 |
| level -3 | 0x877556, 0x84 bytes | present in the hook but no evmode selects it | 0 346 691 982 1219 1438 1621 1811 2011 2217 2426 2633 2846 3089 3379 3706 | 179 167 178 113 124 95 88 102 98 108 101 106 107 136 154 173 220 | 4099 |
| level -2 | 0x8775DA, 0x84 bytes | present in the hook but no evmode selects it | 0 311 632 911 1155 1392 1591 1802 2024 2251 2474 2687 2914 3172 3448 3744 | 161 150 171 108 136 101 98 113 109 118 105 108 119 139 137 159 193 | 4096 |
| level -1 | 0x87765E, 0x84 bytes | present in the hook but no evmode selects it | 0 283 566 829 1087 1341 1565 1794 2037 2279 2513 2750 2995 3246 3514 3800 | 143 140 143 120 138 116 108 121 122 120 114 123 122 129 139 147 148 | 4095 |
| level +1 | 0x8776E2, 0x64 bytes | present in the hook but no evmode selects it | 0 210 425 670 935 1210 1488 1778 2061 2331 2605 2893 3166 3422 3693 3936 | 114 96 119 126 139 136 142 148 135 135 139 149 124 132 139 104 55 | 4095 |
| level +2 | 0x877746, 0x7C bytes | program 5, evmode 5 | 0 167 358 584 849 1149 1443 1761 2073 2359 2652 2964 3260 3530 3811 4031 | 91 76 115 111 154 146 148 170 142 144 149 163 133 137 144 76 0 | 4107 |
| level +3 | 0x8777C2, 0x84 bytes | program 5, evmode 10 | 0 68 266 519 796 1099 1409 1752 2102 2450 2818 3170 3477 3747 3971 4079 | 0 68 130 123 154 149 161 182 168 180 188 164 143 127 97 11 5 | 4095 |

Level -4 to +3 is a contrast scale and the bytes at 0x877380 (115 122 128 134 141 147, 128 = 1.0, level -2 to +3) are a gain scale. The override uses them only when cam_exp_program is 5: evmode 5 gives +2, 8 gives -4, 10 gives +3, 13, 15 and 17 give gain +3, +2 and -2. Which modes of the dial these numbers mean was not established here.

## 9. What each colour mode changes against Standard

| mode | number | registers changed | changes |
|---|---|---|---|
| Vivid | 0x18 | 85 | matrix B, YCMAT c3..c6, equaliser, luma curve, 0x30116704, 0x30116010 |
| Portrait | 0x27 | 18 | luma curve only |
| NaturalBW | 0x01 | 7 | matrix B = 0, 0x30116010 = 0 |
| HContrastBW | 0x26 | 82 | matrix B = 0, 0x30116010 = 0, Vivid equaliser and luma curve |

The counts are the same for still, live view and movie. They include the luma curve registers, whose contents are undefined in Standard and NaturalBW because the curve is off there. The three APSUP words that end up in 0x30116704 are 16, -10, 2 for Vivid and 15, -20, 2 otherwise.

## 10. Other inputs

- **ISO**: selects 0x30115A24 for stills (2, 4, 5, 8), the noise and sharpness tables, and C_SAT_C from ISO 10636. It does not change the gamma, matrices, equaliser or luma curves.
- **Multi-shot mixing** (flag_mix_acq, possibly HDR by its name): selects table index 2 for stills. Those tables hold the same colour values as index 1.
- **White balance, colour temperature, cam_scene, cam_color_level, cam_adj_pic, cam_edge**: never read inside `0x3D7FA0` (read trace over 11 kinds). White balance gains belong to the front end (0x30113480), which was not traced.
- **color_management** (ctx+0x13C = 1 or 2, set by `0x85CD4`): changes only the target chroma of equaliser nodes 11-13, to 5612 (1.37) instead of 4800 (1.17), and to 1403 in Vivid. It is probably the AdobeRGB setting (inferred). No matrix changes.
- Fields were varied one at a time. Combinations were not tested.

## 11. Patch points

| block | call site | stock function | arguments | what the stock function does |
|---|---|---|---|---|
| RGBLMAT | 0x3D751C | 0x3E5C18 | r0 kind, r1 struct (matrix A at +0, matrix B at +0x24, 9 u32 each), r2 ctx | Vivid: matrix B from code constants; 0x01 and 0x26: matrix B = 0 |
| YCMAT | 0x3D7668 | 0x3E5C8C | r0 kind, r1 struct (YR YG YB at +0, c3..c6 at +0x10), r2 ctx | Vivid: c3..c6 = -167, 793, 435, -108 |
| CEQ | 0x3D7920 | 0x3E664C | r0 kind, r1 struct (0x534 bytes, see ceq_words), r2 ctx | Vivid, HContrastBW, Portrait, colour management, program 5 |
| Y_GAMMA | 0x3D742C | 0x3E52A8 | r0 kind, r1 u8 flag*, r2 u16 points[17]*, r3 ctx | turns the curve off for kind 0x17, otherwise nothing |
| GAMMA_INDEX | 0x3D76FC | 0x3E5CE4 | r0 kind, r1 s16 index*, r3 ctx | index 1 for kind 1 with ctx+0x178 = 10 |
| GAMMA_LOADER | 0x3D7B60 | 0x3E6D58 | r0 kind, r1 s16 index*, r2 ctx | loads pointer table entry [index] |
| APSUP | 0x3D6D94 | 0x3E5B6C | r0 kind, r1 struct, r2 ctx | three words differ for Vivid |

A replacement at any of these call sites may overwrite r0-r3, ip, lr and the flags like a normal C function (tested by filling them with garbage after each return).

| word at | holds | use |
|---|---|---|
| 0x41B80 | 0x52A59A | colour mode map; the range check is cmp r0,#4 at 0x41470 |
| 0x3E6DC4 | 0x877DC8 | gamma pointer table |
| 0x3E6C64 | 0x8773F6 | Portrait luma curve |
| 0x3E6C68 | 0x87747E | Vivid luma curve |
| 0x3E6CBC | 0x877382 | gain level 0 |

1. **New mode number.** The map at 0x52A59A has exactly five bytes, and the next table starts at 0x52A59F, so it cannot grow in place. The limit is `cmp r0,#4` at 0x41470. Inside this pipeline a new number simply gives Standard. Keep it below 0x40: `0x3FB0C4` stores only the low six bits in a data record, so 0x58 would be recorded as 0x18. Other readers of the number that a register sweep found only copy it (0x2A4EC, 0x81DE4, 0x868EC, 0x97E80, 0x9ACA8, 0x9B16C, 0xA12B4, 0xAF668, 0xC0280, 0xF60DC, 0xF6A0C, 0xFEFF8, 0x106C5C, 0x10D138, 0x36E980). What the code behind those copies does with an unknown number was not traced.
2. **Luma curve for a look: two stages to choose from.**
   - CEQ_YGAM, written in the CEQ override `0x3E664C` at struct +0x278. The stock looks Vivid, Portrait and HContrastBW already use this stage, so the hardware is known to work with it. Write all 34 words in the formatted form (`curve_format()` gives them).
   - Y_GAMMA, through `0x3E52A8`. This is simpler in code: it receives the flag and the 17 plain points before the formatter, and the stock function does nothing except for kind 0x17. But the stock firmware never switches this stage on, so its effect on a picture is unproven. Eight CONTRAST registers also change with it.
   Both were tested in the emulator only, at register level.
3. **Colour for a look.** Matrix B through `0x3E5C18`, YCMAT through `0x3E5C8C`, equaliser through `0x3E664C`. The first two have only a few words each.
4. **Main gamma for a look: a trap.** After the full configuration, live view loads index 0 again through `0x3D7714` (call sites 0x3573F0 and 0x358A98). A choice made in the selector `0x3E5CE4` is therefore undone in live view. A choice made in the loader `0x3E6D58` survives, because it also gets ctx in r2 (both tested in the emulator). The loader must still honour index 1 for the one-stop range.
5. **Changing Standard itself** means changing every copy: index 1 and 2 for stills, 3 for live view, 4, 5 and 6 for movie.
6. **Data-only change of a curve.** The Portrait table 0x8773F6 is complete (34 words). The Vivid table is not: its last eight slopes are constants in code.
7. In exposure program 5 the override replaces the CEQ luma curve for evmodes 5, 8 and 10 after the colour mode was applied. A curve placed in Y_GAMMA is not affected.

## 12. Checks

| check | result | detail |
|---|---|---|
| pointer table 0x877DC8 holds the two gamma tables | pass |  |
| gamma table 0 never decreases and ends at full scale | pass | 0xC09EF75C: 1 .. 8190, full scale from index 1662 |
| gamma table 1 never decreases and ends at full scale | pass | 0xC09F075C: 0 .. 8190, full scale from index 1919 |
| table 1 is table 0 one stop later (T1[2i] = T0[i], i < 646) | pass | largest difference 2 of 8190 |
| selector 0x3E5CE4 picks table 1 only for kind 1 with ctx+0x178 = 10 | pass |  |
| loader 0x3E6D58 hands over one pointer (slot 0 of 6) and mode 1 | pass |  |
| setting 0..4 -> cam_color_mode | pass | Standard=0x00 Vivid=0x18 Portrait=0x27 NaturalBW=0x01 HContrastBW=0x26 |
| table index: still 1 (2 with mix flag), kind 3 by ctx+0x130, all others 3 | pass |  |
| bank 1 kinds | pass | 0x1 0x2 0x6 0x7 0xf 0x17 |
| RGBLMAT, YCMAT and CEQ providers copy exactly the listed tables for all 10 indices | pass |  |
| all copies of matrix A and B are equal, every row sums to 512 (1.0) | pass |  |
| all copies of the YC matrix are equal, Y row sums to 4096 (1.0) | pass |  |
| all copies of the CEQ table are equal, origin hues increase | pass |  |
| default YC matrix is BT.601 / JPEG | pass | largest coefficient error 0.0008 |
| RGBMAT_PL default is the inverse (YCbCr to RGB, 128 = 1.0) | pass | largest coefficient error 0.0036 |
| Y_GAMMA default is a straight line with slope 1.0 | pass | first word (enable) 0 |
| IGAMMA and PSTIGAM defaults never decrease | pass |  |
| RGBLMAT default is the identity matrix (512 = 1.0) twice | pass |  |
| CEQ_YGAM formatter 0x41DFCC equals curve_format() | pass | 54 curves (rising, random, steps, falling), 0 differ |
| Y_GAMMA formatter 0x41E7D4 equals curve_format() | pass | 54 curves (rising, random, steps, falling), 0 differ |
| CURVE_D800 formatter 0x4240C4 equals curve_format() | pass | 54 curves (rising, random, steps, falling), 0 differ |
| matrix A is the same in every mode | pass |  |
| matrix B: Vivid rows sum to 1.0, both BW modes are all zero, Portrait = Standard | pass |  |
| HContrastBW uses the Vivid equaliser and curve | pass |  |
| all stored luma curves are on, rise from 0 and end at full scale | pass | end values: Vivid 4095, Portrait 4104, level -4 4096, level -3 4099, level -2 4096, level -1 4095, level +1 4095, level +2 4107, level +3 4095 |
| contrast level +1 is the Vivid curve | pass |  |
| gain table 0x877380 | pass | {-2: 115, -1: 122, 0: 128, 1: 134, 2: 141, 3: 147} |
| registers equal the hook results for kinds 1, 0, 3, 0xC, 0xF and all modes | pass | 25 runs |
| the main gamma pointer is table 0 in every one of these runs | pass |  |
| still with ctx+0x178 = 10 selects table 1 | pass |  |
| garbage on the stack changes only the idle luma curve words (curve off); everything else is defined data | pass | idle and undefined in NaturalBW, Standard |
| with flag 0 the three curve formatters write only the enable word (0) | pass |  |
| the single-block re-apply functions 0x3D810C (YCMAT) and 0x3D8110 (CEQ) give the same values as the full configuration | pass |  |
| emulator only: flag 1 plus 17 points in the .bss variable reach the curve registers | pass |  |
| emulator only: a replacement of 0x3E52A8 sets a Y curve for one colour mode, for kinds 1, 0 and 3 | pass |  |
| live view: the extra load of index 0 (0x3D7714) undoes a choice made in the selector but not one made in the loader | pass | emulator only |
| literal-pool words of the patch points hold the expected addresses | pass | 0x41B80 0x3E6DC4 0x3E6C64 0x3E6C68 0x3E6CBC |
| a replacement of any override function may overwrite r0-r3, ip, lr and the flags | pass | 7 call sites, kinds 1, 0, 3 |
| gamut limit preset 0 is the edge of sRGB (luma 4096 = 1.0, chroma 16384 = 1.0) | pass | luma within 1%, chroma within 2% except red 0.91 |
| all six providers of the gamut limit use preset 0 | pass |  |
| camera to sRGB from ColorMatrix2 resembles matrix A (R and B rows) | pass | largest difference 0.15 |
| each CEQ base table is followed by 10 byte-identical copies | pass | index 1: 0xC09E7D64..0xC09E88A4; index 2: 0xC09E90C8..0xC09E9C08; index 3: 0xC09EA394..0xC09EAED4; index 5: 0xC09EB660..0xC09EC1A0; index 4: 0xC09EC92C..0xC09ED46C; index 6: 0xC09EDBF8..0xC09EE738 |

## 13. Not established

- Separate gamma tables for R, G and B (six DMA pointers, mode field).
- The light level that a gamma index stands for, and the x positions of the 27 IGAMMA / PSTIGAM values (the PSTIGAM default looks like a straight line if x = [4096, 4608, 5120, 5632, 6144, 7168, 8192] at the top end; IGAMMA would then compress the top half).
- The exact arithmetic of the equaliser: interpolation between nodes and the use of the origin luma and chroma.
- The processing order. RGBLMAT, main gamma, YCMAT, equaliser is assumed from the register order.
- The meaning of YCMAT registers 0x30115A10, A1C, A20, A24, of RGBLMAT 0x30115130/134 and of the GAM_BAS select.
- 0x3011D7F8 as overall chroma gain (value path verified, meaning inferred).
- Where cam_color_level, cam_adj_pic and cam_edge act.
- The setting behind 0xC1401124 = 3 (one-stop extended range).
- That color_management is the AdobeRGB setting.
- Two ramps of 2,049 points at 0x858434 and 0x859436 (.rodata), user not found. The straight 2,048-entry table at 0xC09D3274 has no literal user.
- What other code does with an unknown colour mode number after copying it (EXIF, remote control, menus).
- Any effect on real images. A display or HDMI stage after this pipeline was not examined.

## 14. Corrections to earlier assumptions

- Register block names belong to the ranges that follow them: IGAMMA is 0x30115000, RGBLMAT 0x30115100, PSTIGAM 0x30115200, GAMDEC 0x30115804, YCMAT 0x30115A00, RGBMAT_PL 0x30115B80, GAMINT 0x30115BB0, Y_GAMMA 0x30115E00.
- 0x3021xxxx is shadow RAM for the same registers, not a separate live-view pipeline. The curve at 0x30210E4C is Y_GAMMA for stills, live view and movie.
- `0x3D613C` returns the table index for all blocks, not only for the Y curve.
- The CPU set-up is for a protection unit, not an MMU.

## 15. Files

- `tools/isp_probe.py`: decoding, emulation, checks, JSON, plot.
- `notes/isp_tables.json`: 75 tables with address, segment, file offset, format, selection, values, driver and register; also the provider tables, enable table, override points and call sites.
- `notes/isp_tone_curves.png`: the two gamma tables, the luma curves by mode and the contrast levels.
- `notes/tmp_isp/jsoncheck.py`: compares the JSON with the raw segment files (no address problems).
- `notes/tmp_isp/`: working scripts and raw outputs (`fieldmap.txt` struct word to register bits, `regblocks.txt` dumper names, `shadowmap.txt` register to shadow map, `sweep_*.txt` input sweeps).

## Appendix A. Register fields

Measured by running each writer with one struct word set at a time. "+0x4+8*i [31:16]" means struct offset 4 + 8*i goes to bits 31 to 16. A field that reaches bit 31 or a whole register means that the writer does not mask the value; the hardware field may be narrower. Bank 1 is written at shadow +0x30000.

| block | writer | register | struct offset and register bits |
|---|---|---|---|
| IGAMMA | 0x41C770 | 0x30115000 | +0x0 [31:0], +0x4 [31:16] |
| IGAMMA | 0x41C770 | 0x30115004 | +0x8 [31:0] |
| IGAMMA | 0x41C7E4 | 0x30115008-02C | +0x0+8*i [31:0], +0x4+8*i [31:16] (i = 0..9) |
| IGAMMA | 0x41C7E4 | 0x30115030 | +0x50 [31:0] |
| IGAMMA | 0x41C7E4 | 0x30115034-03C | +0x54+8*i [31:0], +0x58+8*i [31:16] (i = 0..2) |
| RGBLMAT | 0x41C980 | 0x30115100 | +0x0 [10:0] |
| RGBLMAT | 0x41C980 | 0x30115104 | +0x4 [10:0], +0x8 [26:16] |
| RGBLMAT | 0x41C980 | 0x30115108 | +0xC [10:0] |
| RGBLMAT | 0x41C980 | 0x3011510C | +0x10 [10:0], +0x14 [26:16] |
| RGBLMAT | 0x41C980 | 0x30115110 | +0x18 [10:0] |
| RGBLMAT | 0x41C980 | 0x30115114 | +0x1C [10:0], +0x20 [26:16] |
| RGBLMAT | 0x41CADC | 0x30115118 | +0x24 [10:0] |
| RGBLMAT | 0x41CADC | 0x3011511C | +0x28 [10:0], +0x2C [26:16] |
| RGBLMAT | 0x41CADC | 0x30115120 | +0x30 [10:0] |
| RGBLMAT | 0x41CADC | 0x30115124 | +0x34 [10:0], +0x38 [26:16] |
| RGBLMAT | 0x41CADC | 0x30115128 | +0x3C [10:0] |
| RGBLMAT | 0x41CADC | 0x3011512C | +0x40 [10:0], +0x44 [26:16] |
| RGBLMAT | 0x41CB70 | 0x30115130 | +0x48 [31:0], +0x4C [31:16] |
| RGBLMAT | 0x41CB70 | 0x30115134 | +0x50 [31:0] |
| PSTIGAM | 0x41CBA0 | 0x30115200-224 | +0x0+8*i [31:0], +0x4+8*i [31:16] (i = 0..9) |
| PSTIGAM | 0x41CBA0 | 0x30115228 | +0x50 [31:0] |
| PSTIGAM | 0x41CBA0 | 0x3011522C-234 | +0x54+8*i [31:0], +0x58+8*i [31:16] (i = 0..2) |
| GAMDEC | 0x41CF50 | 0x30115804-808 | +0x0+8*i [31:0] (i = 0..1) |
| GAMDEC | 0x41CED0 | 0x30115820-834 | +0x10+8*i [31:0], +0x14+8*i [31:16] (i = 0..5) |
| GAM_BAS | 0x41CFCC | 0x30110024 | +0x0 [31:12] |
| GAM_BAS | 0x41CFCC | 0x30115900-918 | +0x4+8*i [31:0], +0x8+8*i [31:16] (i = 0..6) |
| GAM_BAS | 0x41CFCC | 0x3011591C | +0x3C [31:0] |
| GAM_BAS | 0x41CFCC | 0x30115920-93C | +0x40+8*i [31:0], +0x44+8*i [31:16] (i = 0..7) |
| GAM_BAS | 0x41CFCC | 0x30115940 | +0x80 [31:0] |
| GAM_BAS | 0x41CFCC | 0x30115944-95C | +0x84+8*i [31:0], +0x88+8*i [31:16] (i = 0..6) |
| GAM_BAS | 0x41CFCC | 0x30115960 | +0xBC [31:0] |
| GAM_BAS | 0x41CFCC | 0x30115964-980 | +0xC0+8*i [31:0], +0xC4+8*i [31:16] (i = 0..7) |
| GAM_BAS | 0x41CFCC | 0x30115984 | +0x100 [31:0] |
| YCMAT | 0x41D258 | 0x30115A00-A08 | +0x0+4*i [31:0] (i = 0..2) |
| YCMAT | 0x41D258 | 0x30115A14 | +0x10 [9:0], +0x14 [31:16] |
| YCMAT | 0x41D258 | 0x30115A18 | +0x18 [31:0], +0x1C [25:16] |
| YCMAT | 0x41D210 | 0x30115A10 | +0xC [31:0] |
| YCMAT | 0x41D210 | 0x30115A1C-A20 | +0x20+8*i [31:0], +0x24+8*i [31:16] (i = 0..1) |
| YCMAT | 0x41D2C4 | 0x30115A0C | +0x0 [31:0] |
| YCMAT | 0x41D2FC | 0x30115A24 | +0x0 [31:0] |
| RGBMAT_PL | 0x41D318 | 0x30115B80-BA0 | +0x0+4*i [31:0] (i = 0..8) |
| GAMINT | 0x41D378 | 0x30115BB0 | +0x0 [31:0], +0x4 [31:8], +0x8 [31:16] |
| Y_GAMMA | 0x41EF2C | 0x30115E00-E1C | +0x0+8*i [31:0], +0x4+8*i [31:16] (i = 0..7) |
| Y_GAMMA | 0x41EF2C | 0x30115E20 | +0x40 [31:0] |
| Y_GAMMA | 0x41EF2C | 0x30115E24-E40 | +0x44+8*i [31:0], +0x48+8*i [31:16] (i = 0..7) |
| Y_GAMMA | 0x41EF2C | 0x30115E44 | +0x84 [31:0] |
| YUVHMF | 0x41FBAC | 0x30116014 | +0x8 [31:0], +0xC [31:16] |
| YUVHMF | 0x41FBD4 | 0x30110024 | +0x0 [25] |
| YUVHMF | 0x41FBD4 | 0x3011600C-010 | +0x0+4*i [31:0] (i = 0..1) |
| CUVCONT | 0x4203A8 | 0x30116800 | +0xC [9:0], +0x10 [25:16] |
| CUVCONT | 0x4203E4 | 0x30116714 | +0x0 [9:0], +0x4 [25:16] |
| CSUP 1 | 0x42016C | 0x30116804-80C | +0x0+8*i [31:0], +0x4+8*i [31:16] (i = 0..2) |
| CSUP 2 | 0x420220 | 0x30116810-818 | +0x0+8*i [31:0], +0x4+8*i [31:16] (i = 0..2) |
| CKNEE | 0x4202CC | 0x30116A04 | +0x8 [31:0], +0xC [31:16] |
| CKNEE | 0x4202CC | 0x30116A0C | +0x18 [31:0], +0x1C [31:16] |
| CKNEE | 0x4202CC | 0x30116A14 | +0x28 [31:0], +0x2C [31:16] |
| CKNEE | 0x4202CC | 0x30116A1C | +0x38 [31:0], +0x3C [31:16] |
| CKNEE | 0x420324 | 0x30116A00 | +0x0 [31:0], +0x4 [31:16] |
| CKNEE | 0x420324 | 0x30116A08 | +0x10 [31:0], +0x14 [31:16] |
| CKNEE | 0x420324 | 0x30116A10 | +0x20 [31:0], +0x24 [31:16] |
| CKNEE | 0x420324 | 0x30116A18 | +0x30 [31:0], +0x34 [31:16] |
| CEQ | 0x41DAAC | 0x30110024 | +0x8 [20] |
| CEQ | 0x41DAAC | 0x3011D010 | +0x8 [31:0], +0xC [31:8], +0x10 [31:16] |
| CEQ | 0x41DAAC | 0x3011D020-1AC | +0x1C+4*i [31:0] (i = 0..99) |
| CEQ | 0x41DAAC | 0x3011D1BC | +0x1B4 [31:0] |
| CEQ | 0x41DAAC | 0x3011D500-5BC | +0x1B8+4*i [31:0] (i = 0..47) |
| CEQ | 0x41D944 | 0x3011D1B4-1B8 | +0x1AC+4*i [31:0] (i = 0..1) |
| CEQ_CLIP | 0x422FAC | 0x3011D014 | +0x18 [31:8] |
| CEQ_CLIP | 0x422FAC | 0x3011D7C0 | +0x464 [31:0], +0x468 [31:16] |
| CEQ_CLIP | 0x422FAC | 0x3011D7C4 | +0x46C [31:0] |
| CEQ_CLIP | 0x422FAC | 0x3011D7CC | +0x47C [31:0], +0x480 [31:16], +0x484 [31:20], +0x488 [31:24] |
| CEQ_CLIP | 0x422FAC | 0x3011D7D0-7D8 | +0x48C+4*i [31:0] (i = 0..2) |
| CEQ_CLIP | 0x422FAC | 0x3011D7E0-7E8 | +0x498+4*i [31:0] (i = 0..2) |
| CEQ_CLIP | 0x422FAC | 0x3011D7F4-7F8 | +0x4A4+4*i [31:0] (i = 0..1) |
| CEQ_CLIP | 0x423E78 | 0x30110028 | +0x14 [20] |
| CEQ_CLIP | 0x423E78 | 0x3011D014 | +0x14 [31:0] |
| CEQ_CLIP | 0x423E78 | 0x3011D700-7BC | +0x3A4+4*i [31:0] (i = 0..47) |
| CEQ_CLIP | 0x423E78 | 0x3011D7C8 | +0x470 [31:0], +0x474 [31:8], +0x478 [31:16] |
| CEQ_YGAM | 0x41E6E8 | 0x3011D600-61C | +0x278+8*i [31:0], +0x27C+8*i [31:16] (i = 0..7) |
| CEQ_YGAM | 0x41E6E8 | 0x3011D620 | +0x2B8 [31:0] |
| CEQ_YGAM | 0x41E6E8 | 0x3011D624-640 | +0x2BC+8*i [31:0], +0x2C0+8*i [31:16] (i = 0..7) |
| CEQ_YGAM | 0x41E6E8 | 0x3011D644 | +0x2FC [31:0] |
| 0x3011D800 | 0x4247F8 | 0x3011D800-81C | +0x4AC+8*i [31:0], +0x4B0+8*i [31:16] (i = 0..7) |
| 0x3011D800 | 0x4247F8 | 0x3011D820 | +0x4EC [31:0] |
| 0x3011D800 | 0x4247F8 | 0x3011D824-840 | +0x4F0+8*i [31:0], +0x4F4+8*i [31:16] (i = 0..7) |
| 0x3011D800 | 0x4247F8 | 0x3011D844 | +0x530 [31:0] |
| C_SAT_C | 0x4215E0 | 0x30117B50 | +0x8C [31:0], +0x90 [31:16] |
| C_SAT_C | 0x4215E0 | 0x30117B54 | +0x94 [31:0] |
| C_SAT_C | 0x421618 | 0x30117B00 | +0x0 [31:0] |
| C_SAT_C | 0x421618 | 0x30117B04-B20 | +0x4+8*i [31:0], +0x8+8*i [31:16] (i = 0..7) |
| C_SAT_C | 0x421618 | 0x30117B24 | +0x44 [31:0] |
| C_SAT_C | 0x421618 | 0x30117B28-B44 | +0x48+8*i [31:0], +0x4C+8*i [31:16] (i = 0..7) |
| C_SAT_C | 0x421618 | 0x30117B48 | +0x88 [31:0] |

## Appendix B. Structures the writers take

All members are u32. Offsets were measured as above.

    struct rgblmat (0x58 bytes, stack of 0x3D748C)
      +0x00 A[9]    R: R G B, G: G R B, B: B R G; signed 11 bits, 512 = 1.0
      +0x24 B[9]    same layout
      +0x48 +0x4C   0x30115130 low and high half; +0x50 0x30115134; default 0, meaning unknown
      +0x54         0x3011513C bit 0 (read back by 0x4268D0; the writers clear the register)

    struct ycmat (stack of 0x3D75FC)
      +0x00 YR, YG, YB     4096 = 1.0
      +0x0C                0x30115A10, always 0
      +0x10 c3 (10-bit two's complement), c4, c5, c6 (10-bit two's complement); 256 = 1.0, halved
      +0x20 .. +0x2C       0x30115A1C and A20, always 0

    struct ceq (0x534 bytes, stack of 0x3D77B8 at sp+4)
      +0x008  enable (0x30110024 bit 20 and 0x3011D010)
      +0x014  enable of the limit and gain part (0x30110028 bit 20 and 0x3011D014), +0x018 its second byte
      +0x01C  origin luma[16], +0x05C origin chroma[16], +0x09C origin hue[16]        nodes 0..15
      +0x0DC  target luma[16], +0x11C target chroma[16], +0x15C target hue[16]
      +0x1AC  +0x1B0 +0x1B4   three limits, 0x3FFF 0x3FFF 0xFFFF
      +0x1B8  origin luma[8], +0x1D8 origin chroma[8], +0x1F8 origin hue[8]            nodes 16..23
      +0x218  target luma[8], +0x238 target chroma[8], +0x258 target hue[8]
      +0x278  luma curve: enable, y[16], slope[17]                                     CEQ_YGAM
      +0x3A4  gamut limit luma[16], +0x3E4 chroma[16], +0x424 hue[16]
      +0x4A4  0x3011D7F4 (128), +0x4A8 overall gain 0x3011D7F8 (128 = 1.0)
      +0x4AC  second curve: enable, y[16], slope[17]                                   0x3011D800

    struct curve (Y_GAMMA, 34 words): enable, y[16], slope[17]
    curve input (provider data and 0x3E52A8): u16 p[17], 12-bit, at inputs 0, 256, ... 4096

Chroma is in register units inside struct ceq (table value times 4).

<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/nd1_format.md -->

# ND1 resource record (img/nd1.bin): fonts and menu text

Firmware 3.2-cn, C59Y1. Addresses in .text/.rodata/.data are VAs, "file" means an offset in
img/nd1.bin (0x400E00 bytes). [V] = verified, the way is given in section 11. [I] = inferred.

## 0. What the patch engineer needs

- The colour-mode labels are plain text from the string table of the selected language, drawn in
  style 1 (19 px, white) or style 3 (same glyphs in grey) when the button is disabled. [V]
- Ids: 87 Standard, 100 Vivid, 101 Natural B&W, 102 H contrast B&W are used only by the colour-mode page.
  **99 Portrait is shared with the scene page.** To rename only the colour mode, give it an id of its own:
  add a string (tool: `addstr`) and change the one instruction at **0x169290** from `mov r3,#0x63`
  (0xE3A03063) to the new id. Ids that are multiples of 4 fit one MOV: 0x168 = 0xE3A03F5A. [V, emulator]
- Most characters needed for film names are missing in the Chinese font (section 9) and must be added in
  styles 1 **and** 3. The font has no unused glyph and only 28 free bytes, so the block has to be laid out
  again; the tool does that by itself and stays inside the same block size (178176 bytes become free).
- After any edit three sums must be right: language block, record, and `SUM=` of the container (section 6).
  tools/nd1res.py refreshes the first two; the container code (tools/m1codec.py, with_sum) does the third.
- A label should stay below about 185 px (button 200 px, text starts at +10, nothing clips it). [I]
  Width = sum of (glyph width + 1). Widest official labels: 200 px (Spanish 102), 181 (Italian), 177 (German).

## 1. Record header [V]

All numbers little endian, sector = 0x200 bytes. The record is written to NAND sector 0xB000
(byte 0x1600000 = `OFFSET=` in the container). Sector numbers in the headers are biased by 0x20:
**file offset = (start - 0x20) * 0x200**, NAND sector = 0xAFE0 + start.

Ten header sectors, file 0x000, 0x200 ... 0x1200:

| offset | type | meaning |
|---|---|---|
| +0 | u32 | header 0: 0x99993031 (31 30 99 99), others 0 |
| +4 | u16 | first sector of the object (biased) |
| +6 | u16 | number of sectors |
| +8 | u32 pairs | header 3: (start sector, sector count) of 12 languages; others: (byte size, start sector inside the object) |
| +0x1FC | u32 | header 0 only: checksum of the record |

| header | start, count | file | content |
|---|---|---|---|
| 0, 1, 2 | 0x2A, 0x2F, 0x34; 5 each | 0x1400, 0x1E00, 0x2800 | JPEG 640x400, 0x8EC bytes, plain black |
| 3 | 0x39, 0x1FD0 | 0x3200-0x3FD200 | languages (fonts and strings) |
| 4-9 | 0x2009 + 5n, 5 each | 0x3FD200, 0x3FDC00, 0x3FE600, 0x3FF000, 0x3FFA00, 0x400400 | JPEG, plain black |

The objects follow each other without gaps and end exactly at 0x400E00: there is no slack outside the
language blocks.

Language directory: file 0x608, 12 pairs (u32 start sector relative to file 0x3200, u32 sectors).

| # | LANG | block, file | size | glyphs | strings |
|---|---|---|---|---|---|
| 0 | ENG | 0x003200 | 0x43800 | 707 | own |
| 1 | CHS | 0x046A00 | 0xAC400 | 1670 | own |
| 2 | CHT | 0x0F2E00 | 0xAC200 | 1664 | own |
| 3 | JPN | 0x19F000 | 0x43000 | 701 | same as ENG |
| 4 | KOR | 0x1E2000 | 0x43000 | 701 | same as ENG |
| 5 | FRA | 0x225000 | 0x43E00 | 707 | own |
| 6 | DEU | 0x268E00 | 0x43A00 | 707 | own |
| 7 | ESP | 0x2AC800 | 0x43E00 | 707 | own |
| 8 | RUS | 0x2F0600 | 0x43000 | 701 | same as ENG |
| 9 | PTG | 0x333600 | 0x43000 | 701 | same as ENG |
| 10 | IND | 0x376600 | 0x43000 | 701 | same as ENG |
| 11 | ITA | 0x3B9600 | 0x43C00 | 707 | own |

## 2. Language block [V]

| offset | type | meaning |
|---|---|---|
| +0 | u32 | 0 |
| +4 | u16 | 1 |
| +6 | u16 | N = data sectors = block sectors - 2 |
| +8 | 72 x (u32 size, u32 start) | entry directory; data at **block + 0x400 + start * 0x200** (the code also adds the start of entry 0, which is 0) |
| +0x248 | | zero |
| +0x3FC | u32 | byte sum of [0, 0x400 + N*0x200) without these four bytes; 0 counts as invalid |

| entry | size | content |
|---|---|---|
| 0 | 0x200 | ASCII `MODEL_CODE=C59Y1  FONT_VERSION=Version 1.000  LANG=xxx`. Must stay at start 0: the loader reads three sectors and looks for LANG= at block + 0x400 |
| 1..30 | 0x200 | styles 1..30: u16 glyph[256] for 8-bit text, 0 = none |
| 31 | 0x2370 | u16 map for double-byte (Shift-JIS) text; all 0xFFFF or 0 |
| 32 | 0x2370 | same shape, not used by the loader |
| 33..62 | 4 * count | styles 1..30: u32 codepoint[glyph count], 0 = glyph is not in this style |
| 63 | 4 | u32 glyph count |
| 64 | 4 | u32 size of the glyph records without their offset table |
| 65 | | glyph data: u32 offset[count] from the start of the entry, then records |
| 66, 67, 68 | 4 | u32 0 (inline images: count, size, data; empty) |
| 69 | 4 | u32 string count = 359 (0x167) |
| 70 | 4 | u32 size of the string data without its offset table |
| 71 | | string table |

Entries follow each other in this order, each starts on a sector, padding is zero, and the block ends
with entry 71. The blocks at 0x43800, 0xF1000 ... that start with 0x167 are entry 69; the string table
itself starts two sectors later (ENG 0x43C00, CHS 0xF1400). 0x22400, 0x83C00 ... are entry 63, the glyph
data is two sectors behind them (ENG 0x22800, CHS 0x84000).

The firmware uses only the start sectors (16 bit) of entries 1-31, 33-63, 65, 66, 68, 69 and 71. It never
uses entry sizes nor entries 32, 64, 67 and 70. Entries may therefore move inside the block and may share
sectors; the tool keeps sizes and counts right anyway.

## 3. String table (entry 71) [V]

- u32 offset[359], relative to the start of the entry; first offset 0x59C = 4 * 359, rising.
- Then UTF-16 **big endian** strings, terminated by 0x0000, zero padded to 4 bytes. Id = index, from 0.
- Ids 215, 219 and 292 are empty in English.
- In the text code CR LF starts a new line, and the pair FF FF followed by digits inserts an icon. No
  official string uses either. At most 64 characters per line (buffer limit at 0x48928); longest official
  string 55 characters.
- Accessor 0x2EB70(id): `id > count` gives 0. **id == count passes the test** and would read behind the
  table, so never use an id that is not there.
- New ids: raise entry 69, append offsets and strings. Do it in all 12 languages.
- Id 0x8083 means "draw nothing".

| | file | id 87 | id 99 | id 100 | id 101 | id 102 |
|---|---|---|---|---|---|---|
| ENG offset word | table 0x43C00 | 0x43D5C | 0x43D8C | 0x43D90 | 0x43D94 | 0x43D98 |
| ENG text | | 0x4499C | 0x44A4C | 0x44A60 | 0x44A6C | 0x44A84 |
| CHS offset word | table 0xF1400 | 0xF155C | 0xF158C | 0xF1590 | 0xF1594 | 0xF1598 |
| CHS text | | 0xF1EBC | 0xF1F4C | 0xF1F54 | 0xF1F5C | 0xF1F64 |

## 4. From character to pixels [V]

1. Style n (1..30) selects entry 32+n. The firmware searches codepoint[] from the start; the position is
   the glyph index. 8-bit strings (numbers, file names) use entry n instead. A character that is not found
   draws glyph 0, a blank.
2. Record address = entry 65 + offset[glyph].
3. The pen moves by glyph width + 1.

Styles in use; each glyph belongs to exactly one style. Heights are nominal, a few glyphs are 1-3 px taller.

| style | height | colour | characters CHS / ENG |
|---|---|---|---|
| 1 | 19 | white, buttons and small text | 271 / 117 |
| 2 | 24 | white | 429 / 118 |
| 3 | 19 | grey = disabled version of 1 | 271 / 117 |
| 4 | 24 | grey = disabled version of 2 | 419 / 111 |
| 5 | 36 | red accent | 87 / 85 |
| 6 | 28 | white | 106 / 74 |
| 7 | 36 | white | 87 / 85 |
| 8..30 | | empty, tables all zero | 0 |

Glyph record:

| offset | meaning |
|---|---|
| +0 | 0x80 = RLE by rows, 0x81 = RLE by columns (bit 0x10 = big variant with u32 length and u16 sizes, 0 = raw 2 bit; both only in the .rodata bitmaps) |
| +1, +2 | length big endian, with this 5-byte header, without padding |
| +3, +4 | height, width |
| +5 | tokens: c >= 0x80: next byte repeated c & 0x7F times; else c literal bytes |

Records are zero padded to 4 bytes. A pixel is a palette index. The vendor's encoder: runs of 3 or more are
runs, a run of 2 only as the very last token when no literal is open, tokens up to 127, columns only when
that is strictly shorter. Re-coding all 10374 glyphs with that rule gives the original bytes.

Palette: 256 x RGBA at **0x54E234** (0x54E634 when u32 [0xC1514754] is 1, same content). Loader 0x5270C puts
entry k at hardware index 0x14 + k. Font pixels: 0x18 transparent, 0x26 = 1E1E1E outline, up to 0xDB = FFFFFF;
grey style up to 0xC9 = 787878; red 0xD4 = D02548. Edges are the stroke colour blended into 1E1E1E.
The Chinese glyphs match Microsoft YaHei Light at cell size (mean squared coverage error 0.02-0.03) [I for the origin].

## 5. Code that reads the record [V unless marked]

| VA | what |
|---|---|
| 0x2DDDC(part, dst, sector) | read one sector of a partition |
| 0x2DE4C(n) | header n-1 to 0x5DECE400; n 1..10 from partition 0xA (ND1). Callers use 1, 2, 4 and the loop 1..10 |
| 0x2DE98 | ND1 present? flag byte 0xC09B0CD0 (0xFF = not checked yet) |
| 0x2E5F4(language, mode) | **language loader**: walks the directory, reads 3 sectors to 0x5DE4C400, compares LANG=, reads the rest to +0x600, checks the sum, sets the pointers. mode 1: only checks the block that is still in RAM |
| 0x2E6C4(language) | loader with mode 0; callers 0x41630, 0x44CA4, 0x44D30, 0xAE7C4, 0xB0974; boot call 0x20C50 |
| 0x2E4A8, 0x2E070 | LANG= text to language id (ENG 1, ITA 6, CHS 0xA, KOR 0xC, JPN 0xD) |
| 0x2E528(block) | block checksum |
| 0x2DF00(block) | sets the globals below; 0 clears them |
| 0x2EB18, 20, 28, 30, 38, 40, 64, 70 | loaded flag, 8-bit map(style), double-byte map, character table(style), glyph count, glyph(index), inline image, string(id) |
| 0x2E84C(ram), 0x2E938() | checksum of the record in RAM / in NAND |
| 0x10F6FC | updater branch for ND1: size limit 0x7700 sectors, checks the RAM copy before writing, writes to sector 0xB000, checks again. A bad sum ends this step before ND1 is written; whether the main program is already written by then was not examined |
| 0xB31F4 | reads the picture of header 1 (index 0), not the languages |
| 0x2FDD4 | debug dump of NAND from 0xB000 to a file; trigger not examined |

Globals: 0xC1414B20 double-byte map, 0xC1414B24[30] 8-bit maps, 0xC1414B9C[30] character tables,
0xC150B284 glyph data, 0xC150B288 loaded flag, 0xC150B298 strings, 0xC150B29C glyph count, 0xC150B2A4 string count.

Drawing: 0x14D6D0(plane, x, y, w, h, text) and 0x14D71C(id, style) = width -> 0x56734 / 0x567B0 -> 0x51D68 ->
**0x491E8(id, ...)** -> 0x48E44 layout -> 0x4853C UTF-16 text -> 0x48BA8(glyph, y, x, scale %, plane) one glyph,
unpacked by 0x13834(dst, record, 2). Errors "NO NAND", "NO FONT", "NO STR" at 0x4941C.
Text buttons: constructors 0x14ABE0 (id is the 4th stack argument) and 0x14AD68 (id in r3); object +0x28 disabled,
+0x2C x, y, w, h, +0x5C id (copy at +0x78), +0x68/+0x6A text position, +0x70 style; disabled changes style 1 to 3
and 2 to 4. 0x14ABE0 measures the text once in style 2; the colour-mode page then sets its own position, so characters
that are missing in style 2 do no harm there.

**Hard-coded values.** Only 0xAFE0 (literals 0x2E700, 0xB3390), sector 0xB000, header number 4, the buffers
0x5DECE400 and 0x5DE4C400, the limit 0x7700 and palette 0x54E234. All block offsets, block sizes, entry sizes and
file offsets of the tables were searched as aligned words in .text, .rodata and .data: no hit belongs to this
record. Glyph count and string count come from the record. [V by search; 0xB000 at 0xC09B5880 and 0xC09B58D0 is the
partition table, the other hits are unrelated constants]

## 6. Checksums [V]

| what | where | rule | who checks |
|---|---|---|---|
| language block | block + 0x3FC | byte sum, see section 2 | loader, at boot and at every language change; if wrong it returns 0 and no font is set, so all text is missing |
| record | file 0x1FC = 0x89DF8C60 | sum of all u32 words except this one, mod 2^32 | only the updater (0x10F71C in RAM, 0x10F73C in NAND), not the boot code |
| container | `SUM=299791776` in the ND1 header line | byte sum of the record body | tools/m1codec.py recomputes it |

## 7. Room for changes

| language | behind glyph data | behind strings | after a new layout |
|---|---|---|---|
| ENG | 280 | 468 | 88064 |
| CHS | 28 | 252 | 178176 |
| CHT | 136 | 252 | 166912 |
| DEU | 280 | 140 | 88064 |
| ITA | 280 | 152 | 88064 |
| others | 280-416 | 396-500 | 88064 |

New layout: the 8-bit maps and character tables of styles 8..30 are all zero and entries 31 and 32 are equal, so
each group is stored once and several directory entries point to it. The block keeps its place and size.
A Chinese glyph needs about 250 bytes (19 px) or 350 bytes (24 px).

**Do not enlarge a block.** It is loaded at 0x5DE4C400; CHS ends at 0x5DEF8800 and already covers the header buffer
0x5DECE400 and the buffer 0x5DED6400. What lies behind 0x5DEF8800 is not established.

## 8. Colour-mode labels and their users

| id | hex | ENG | CHS | CHT | FRA | DEU | ESP | ITA |
|---|---|---|---|---|---|---|---|---|
| 87 | 0x57 | Standard | 标准 | 標準 | Standard | Standard | Estándar | Standard |
| 99 | 0x63 | Portrait | 人像 | 人像 | Portrait | Portrait | Retrato | Ritratto |
| 100 | 0x64 | Vivid | 鲜艳 | 鮮艷 | Vif | Lebhaft | Vívido | Vivido |
| 101 | 0x65 | Natural B&W | 黑白 | 黑白 | B & W Natural | SW natürlich | B&N Natural | Naturale B&N |
| 102 | 0x66 | H contrast B&W | 高反差黑白 | 高反差黑白 | H Contraste BW | SW kontrastreich | B&N Alto Contraste | Contrasto alto BN |

No other id has the same text in any language [V]. 人像 is part of id 127 夜景人像 (own string), 黑白 part of 102 and
119 彩色转黑白 (playback conversion). The quality levels are 39, 40, 41 (Fine, Normal, Super Fine), not "Standard".

Colour-mode page: struct 0xC09C55E0, page id 0x1A00, constructor 0x169358 -> 0x169218, draw 0x169374, events 0x1697FC,
tap 0x1694EC. UI property 0x69: 0 Standard, 1 Vivid, 2 Portrait, 3 Natural B&W, 4 H contrast B&W.

| property value | id set at | word | object | button x, y (200 x 133) |
|---|---|---|---|---|
| 0 Standard | 0x16922C | E3A04057 (r4) | 0xC1438F54 | 50, 29 |
| 1 Vivid | 0x169268 | E3A03064 (r3) | 0xC1439000 | 470, 29 |
| 2 Portrait | 0x169290 | E3A03063 (r3) | 0xC14390AC | 260, 29 |
| 3 Natural B&W | 0x1692B4 | E3A03065 (r3) | 0xC1439158 | 50, 172 |
| 4 H contrast B&W | 0x1692E4 | E3A03066 (r3) | 0xC1439204 | 260, 172 |

Text starts at button x + 10, y + 105 (glyph top 134 / 277). The grid place 470, 172 is free.

Scene page: struct 0xC09CE2E4, page id 0x1E00, constructor 0x188F3C -> 0x188D24. Its first entry takes **id 99 at
0x188DE0** (E3A03063); the others are 126, 125, 127-132.

Trace [V within its limits]: (a) constructor and draw function of all 54 pages (page list 0x61BB10) were run in the
emulator with property values 0..7; only pages 0x1A00 (all five) and 0x1E00 (99) drew these ids. (b) every MOV of
0x57 and 0x63-0x66 in 0x120000-0x190000 was classified; the others are property ids, icon ids, sizes and delays.
(c) no table in .rodata/.data used by the UI holds them. (d) the other users of the string accessor (0x4A45C, 0x4A7E0,
0x4AD60, 0x49370) get other ids or icon-only objects; 0x66 at 0xE0DA4 is an x coordinate.
Not covered: an id computed at run time in a state the emulator did not reach; none was found.

"Enter Color Mode 进入色彩模式设置" is id 348, only on the tutorial page 0x2E00 (0x1643C0). The colour-mode page has no title.
The names sent to the phone app are separate ASCII strings (table 0xC09C2B18), not part of this record.

Ids without any user found, if one is preferred to a new id: 83 "Filename Format" and 133 "Filter 滤镜" [I].
New ids (359 and up) are safer.

## 9. Characters 胶片模拟经典铬负正拍立得柯达富士人像黑白电影怀旧银盐暖冷调褪色复古日系港风 (37)

| font | present | missing |
|---|---|---|
| CHS style 1 and 3 | 模正拍人像黑白影色日风 | 胶片拟经典铬负立得柯达富士电怀旧银盐暖冷调褪复古系港 (26) |
| CHS style 2 | 片模正拍立像黑白电影调色复日系风 | 胶拟经典铬负得柯达富士人怀旧银盐暖冷褪古港 |
| CHS style 4 | as style 2 without 黑 | as style 2 and 黑 |
| CHS style 6 | 像日 | the rest |
| CHS style 5 and 7 | 日 | the rest |
| CHT style 1 and 3 | 模正拍人像黑白影色日 | the rest; traditional forms: 風 is there, 膠片擬經典鉻負 and others are not |
| CHT style 2 | 片模正拍立像黑白影色日系 | the rest (traditional: also 電調復風) |
| CHT style 4 | as style 2 without 黑 | |
| CHT style 5, 6, 7 | 日 | |
| all other languages | none | all |

Latin: every language has A-Z, a-z, 0-9 and most punctuation in styles 1-4. Missing in 1 and 3: `# ; [ \ ] ^ { }`,
in 2 and 4 also `$ * < = > @ ~`.

## 10. Text or pictures?

All labels are text from the string table [V: ids drawn by the page code]. Icons are separate: 248 records of 0x14
bytes at 0xC09BC0E4 (lookup 0x14A4B4(icon id)) name numbered bitmaps; pointer list 0x5DCEF0, 1186 entries, same RLE
codec, data in .rodata. All 1186 were decoded and looked at: **there is no colour-mode icon and no picture with a
colour-mode name.** Closest are the playback conversion "Color > W/B" (740-742) and "RGB" (1088-1090). The JPEGs in ND1
are black.

## 11. How it was checked

- Rebuild: every language decoded to plain values (maps, characters, pixels, strings) and encoded again; the record
  is identical, all 12 languages (`python tools/nd1res.py check`).
- Labels: notes/nd1_colour_mode_labels.png, drawn by the tool from the camera's fonts.
- The firmware's loader (0x2E6C4) was run in the emulator with the NAND read replaced by this file: accepts CHS and ENG,
  all 359 strings equal, text widths equal in 210 samples. The colour-mode page was drawn by the original code into plane
  memory; pixels equal the tool's output (0 differences, CHS and ENG): notes/tmp_nd1/fw_page_original.png.
- Edited record, in memory only: 26 new characters in styles 1 and 3, three labels changed in CHS and ENG, two new ids
  in all languages. 0x2E84C accepts it (and rejects it with one flipped byte); the loader accepts CHS, ENG, DEU, ITA,
  CHT, JPN with 361 strings; 0x13834 unpacks the new glyphs correctly; the page shows the new labels
  (fw_page_edited.png). Old glyphs, tables and the other strings are unchanged, and outside the language blocks only
  the word at 0x1FC differs.
- Redirect: with 0x169290 = E3A03F5A in emulator memory the colour-mode page uses id 360, the scene page still 99; with
  equal text only the two id words of the Portrait object differ.
- Damaged data: one changed byte in CHS makes the loader return 0; with the sums refreshed it is accepted; a wrong record
  sum alone does not disturb the loader (bad_sum.py).
- Disabled buttons (object +0x28 = 1): the draw code takes the same characters from style 3.
- Scripts: notes/tmp_nd1/ (fw_load.py, fw_page.py, edit_test.py, redirect_test.py, redirect_fields.py, final_checks.py,
  cli_test.py, width_test.py, allpages.py).

Not established: behaviour on the real camera (nothing was flashed); RAM behind 0x5DEF8800; whether the camera checks the
container `SUM=` itself (not examined here).

## 12. Tool

    python tools/nd1res.py langs | check
    python tools/nd1res.py strings CHS            (ALL for a table, --find TEXT)
    python tools/nd1res.py chars CHS --style 1
    python tools/nd1res.py has CHS 胶片模拟
    python tools/nd1res.py render CHS 高反差黑白 --style 1 --scale 3 -o x.png
    python tools/nd1res.py addchars CHS 经典负片 --font C:/Windows/Fonts/msyhl.ttc -o new.bin
    python tools/nd1res.py -i new.bin set CHS 100=经典负片 --styles 1,3 -o new2.bin
    python tools/nd1res.py addstr CHS=人像 "*=Portrait" -o new.bin
    python tools/nd1res.py glyph CHS 1 黑 indices.png -o new.bin      (PNG of palette indices)
    python tools/nd1res.py unused CHS | recompress CHS -o new.bin

`set` refuses a text whose characters have no glyph. `-o` refuses anything inside img/ and any record with a bad sum.

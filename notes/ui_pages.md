<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/ui/menus/report.md -->

# menus: how far can the official menus be changed towards the X half's manner

Marks: [E] ran in the emulator, [R] read in the code, [I] concluded, [U] unknown.
State: **complete**. Sections 0 to 3b were checked at five places in the listing (5A484 / 5A4B8 / 5A530 / 5A378, 14A958, 14B200, 57408 / 57438,
palette values EC F5 F6 F7) and corrected at places 27 and 46; everything from 3c on is new.

**Result in short.** A repaint after the official drawing (`skin.c`, +4,048 bytes in the module, one more program word) gives 34 of the 54 pages the X half's manner without rewriting one page: near black ground,
blue-grey title bar with the title at the left, chosen row white with dark letters, amber as the only accent, menu as a plain grid with signs twice as large. 6 more pages are right by the colours alone.
Before / after: **pics/before_after.png**; all pages: pics/satlas_1.png .. satlas_3.png; whole module in use: pics/flow.png. Not on the camera yet [U].

## 0. One error of all our older emulators (important for everybody who draws in the emulator)
The value 18h (transparent) is **not written** when the camera draws a letter or an icon. Table C14C77DF (256 bytes, 1 = do not write this value) is built by
C0DC4(style) from the byte C09B2AD8; the palette loader 5270C sets that byte to 18h at the display start (.data has 20h). Our emulators never ran 5270C, so every
letter cell and every icon cut a hole into its ground, and the grey circle round the menu icons was rubbed out. Repair in the emulator: byte C09B5210 = FF, call 5270C. [E]
(`ui.py` does it; notes/xh/screens/scr.py and notes/f4/menu/test/gui.py do not.)
One more: lines of 1 pixel go through a routine pointer [C15716B8+8] that is empty in the emulator (2131C4); `ui.py` draws them itself. [E]

## 1. The 54 pages (table 61BB10) [E: every page drawn by its own functions, t1_all.py]
Pictures: pics/atlas_1.png, atlas_2.png, atlas_3.png (single pictures pics/p_<place>_<id>_<screen>.png); all drawing calls of a page: out/calls_<place>.txt; functions of
each page object: pagetable.txt.

| place | id | page | screens |
|---|---|---|---|
| 0 | 0800 | test page, prints many texts (factory) | 1 |
| 1 | 0000 | photo screen | 1 |
| 2 | 0B00 | **menu**: 23 round icons, 3 x 3 on a screen | 3 |
| 3 | 0B01 | menu in movie mode: 13 icons | 2 |
| 4 | 0C00 | focus mode | 1 |
| 5 | 0D00 | flash | 1 |
| 6 | 0700 | ISO | 3 |
| 7 | 0701 | upper limit of ISO AUTO (arrow in the row AUTO) | 1 |
| 8 | 0900 | empty, no draw function | - |
| 9 | 0A00 | playback (here: no pictures) | 1 |
| 10 | 0E00 | metering | 1 |
| 11 | 0F00 | file format | 2 |
| 12 | 1100 | time lapse | 2 |
| 13 | 1000 | drive and self timer | 1 |
| 14 | 1200 | aspect | 1 |
| 15 | 1900 | card: delete all, format | 1 |
| 16 | 1A00 | colour page (film looks), JPEG boxes | 1 |
| 17 | 1400 | auto playback (review time) | 2 |
| 18 | 1700 | movie size | 3 |
| 19 | 3100 | sound recording | 1 |
| 20 | 1500 | white balance | 2 |
| 21 | 1B00 | picture size | 2 |
| 22 | 1C00 | bracketing | 1 |
| 23 / 24 | 1800 / 1803 | basic set-up, photo / movie mode | 3 / 2 |
| 25 / 26 | 1D00 / 1D01 | phone connection / firmware by phone: draw nothing without a connection | - |
| 27 | 1801 | **date and time from the basic set-up** (opened at 16FCB8 and 171B7C). It hangs in the emulator only because the clock chip is missing (15D654 -> 22C144); with an answered clock it draws normally, 26 calls [E t21_1801.py] | 1 |
| 28 | 1E00 | scene page, JPEG boxes | 1 |
| 29 / 30 / 33 | 1901 / 1902 / 1802 | questions: delete all / format / reset | 1 |
| 31 | 1F00 | firmware information | 1 |
| 32 | 2000 | movie screen | 1 |
| 34 | 1D02 | remote control by the phone | - |
| 35 | 2100 | photo screen of dial position 5 (text: press the shutter, move along the arrow) | 1 |
| 36 | 0A01 | movie playback | 1 |
| 37 | 2200 | connection set-up | 1 |
| 38 | 1D03 | box: card not readable, format? | 1 |
| 39 | 2300 | template page (only the page dots without its data) | 1 |
| 40 | 2400 | start picture | 1 |
| 41 / 42 / 43 | 2500 / 2600 / 2700 | first start: language / date / QR code of the app | 1 |
| 44 | 2800 | update page (firmware page + hold Q and PLAYBACK) | 1 |
| 45 | 2900 | grid lines | 2 |
| 46 | (2600) | date and time, second object C09CEB94 with the same id: 14DD6C (message 10020) puts it directly into CTX+184 [R], probably at switching on without a set clock [I]; open_page(2600) always finds place 42 | 1 |
| 47 / 48 / 49 | 2B00 / 2C00 / 2D00 | time lapse: number / interval / delay | 1 |
| 50..53 | 2E00 2F00 3000 3200 | hints with a button OK | 1 |

## 2. How the pages are built [R unless marked]
**Page object** (44Ch bytes): +0 id, +4 -> 4 plane numbers, +8.. items (count +40C), +414 message function, +418 constructor (all run once at boot, 149C44: positions of rows and
tiles are DATA in .bss after that; words changed in a constructor act only if it is called again), +41C draw, +420 short draw, +424 second draw, +428 scroll control (0 = page without
scrolling; +8 offset, +10 largest offset), +42C leave, +440 enter, +444 plane mask for the draw request.

**From page to display**: 14930C(CTX, id) -> enter function, 14B4C0 -> 56984 (request) -> screen task 5A484: `blx draw` at 5A4B8 / 5A530, then 5A378(mask) copies planes 1..4 to the four
display buffers. Long pages draw a body of up to 3 x 480 lines on planes 5, 6, 7; the scroll job 57438 -> 56B14 copies 480 lines of it into the display buffer of plane 4.
Title bar and page dots stay on plane 3, the scroll bar on plane 2.

**Shared drawing functions** (colour argument = palette value - 14h):
| part | function | who calls |
|---|---|---|
| ground | 14D730 (plane, colour) through 1731D0, 17A6C0, 16B538, 178AB8 ..; menu 168FE4, 139E60.. | every page |
| title bar | rectangle 720 x 92..96 colour E1 on plane 3 (only the ten long pages), text centred at y 47: x = (720 - width)/2 in 1731FC (13 pages), 178ADC (4), 16D6A4 (3), 1785E0, 164D94 .. | all setting pages |
| back sign | picture 1178 (circle with arrow) at (12,11), item type 0: 14A4EC | all setting pages |
| rows | 14B340 (list) -> 14B200 (one row, 96 lines): icon 72x72 at x 12, text at x 129, lines y = 95 + 96 n, chosen row = red frame of 1 pixel | 54 calls, 20 pages |
| line colours | bytes 61C08E: E2 E3 E3 E2 = normal, chosen, chosen, disabled; sides of the frame: 14B300 cmp E3 / 14B304 movne E1 | 14B200 only |
| value with arrows | pictures 1180..1185 (60x72) and text, drawn by each page after the list | set-up, time lapse, connection, movie |
| menu tile | 14A958: circle 0807 grey / 0808 white / 0809 red, icon 72x72 on the same place, name below in 24 px | menu, movie menu |
| buttons | 14AAA0 (rectangle + text; chosen: 14C780 red frame), rounded box: pictures 0779 / 0780 | questions, update page, hints |
| scroll bar | 149050: rectangle x 712, w 3, on plane 2, colour DB (value EF) | long pages |
| page dots | pictures 0641 / 0642 at y 442, 149E58..149F00 | menu, photo, colour page |
| lines | 14BEE0 / 14BF38 -> 56804 -> 10870 | all |

**Letters**: 14D6D0 (text by id) -> 48BA8 -> glyphs of the language block ND1 in RAM (5DE4C400); styles 1 = 24 px line, 2, 6, 7 white, 3 and 4 grey, 5 red. White letters exist on dark ground only
(outline value 26). Own letters: our hook at 487AC. ASCII with own font tables: 14D90C.

**Pictures**: 14D68C(plane, x, y, w, h, -> name) -> 47C78 (name "0123" or list "0123,0124") -> table **5DCEF0** (1186 pointers, .rodata = RAM, number - 1) -> 47A50 decodes. Record: byte 0
mode (80h rows, 81h columns, bit 4 = long form), size 2 bytes, height, width, then tokens: n < 80h = n bytes follow, n >= 80h = next byte (n - 80h) times. Bytes are palette values;
18h = transparent. The size comes from the picture, not from the call: a larger picture is simply drawn larger. Icons come as triples grey / white / red.
**227 of the 1186 pictures are never named by the program (151,928 bytes, largest run 5587EC..55C80F = 16,419 bytes)**: free places in the table and free RAM for own pictures. [R, t8_names.py,
t9_free.py; no page makes a name at run time: E, t10_dyn.py; that no other state does it: I]

**Palette**: four separate tables, one per display layer: plane 1 = table 0 (colour_set 5), plane 2 = 1 (4), plane 3 = 2 (1), planes 4..7 = 3 (2). The official loader 5270C fills all four with the same
numbers from 534654 (values 0..13h) and 54E234 (14h..FF, 4 bytes R G B A, .rodata = RAM). It runs only at the start of the display (4C228: 5 callers). So own colours may differ from layer to layer.

## 3. The levels of change, tried in the emulator
### 3a. Palette (level a) [E: a1_palette.py; pics/a_0before.png, a_1black.png, a_2amber.png, a_3header.png]
| value | official | used for | also on | try |
|---|---|---|---|---|
| EC | 30,30,30 alpha 230 | ground of the two menu pages | nothing else | 0,0,0 opaque |
| F5 | 30,30,30 | ground and title bar of 31 setting pages | playback "no pictures", start picture | 0,0,0 |
| F6 | 51,51,51 | lines between rows | nothing else | 70,78,90 (X half: visible thin grey-blue lines) or black = no lines |
| F7 | 208,37,72 | frame of the chosen row | colour page, scene page | amber |
| 38 8E AD B7 CA CB CD CF D1 D3 D4 | red with its soft edges, 52..208 | chosen icons, red letters (style 5) | photo screen (EV, REC point), playback | amber with the same steps |
| 26 | 30,30,30 | darkest edge of every letter and icon | everywhere | 0,0,0 |
| EF | white 20 % | scroll bar (plane 2) | separators on the photo bars (plane 3) | table 1 only |
| DB, 57, greys 2A..D9 | white, black, 24 greys | letters, icons | everywhere | leave |
Cost: 17 colours = 68 bytes of table + 120 bytes of code (compiled: colours() in restyle.c), 0 words of the program. Reload after 5270C as our pages_tick() already does; or write the 17 words into 54E234 +
4*(value - 14h) as well (then the official loader itself brings them at the next start). Look: plain black ground, amber as the only accent; the form (rows, circles, frames, sizes) stays official.
Side effects: the photo screen gets amber for its red signs; the red REC point of the movie screen becomes amber, too, unless page 2000 gets the official reds back.
One number for several things: title bar and rows are both F5. On the ten long pages the title is on plane 3 and the rows are on planes 5..7, so table 2 alone can give the title another colour, but on the
pages that lie completely on plane 3 (0C00, 0E00, 1000, 1200, 1900, 1C00 ..) everything would change (a_3header.png). So a title bar needs level b.

### 3b. Single words (level b) [E: words.py, b2_words.py; pics/b_words.png]
| change | words | effect |
|---|---|---|
| title at the left | 1731FC, 178ADC, 16D6A4, 1785E0: E2600E2D -> E3A000D0 (x = 104) | 25 pages; not: 1100 (174510..), 2B00/2C00/2D00, 2600, questions (own code) |
| rows without lines | bytes 61C08E, 61C091: E2 -> E1 (2 bytes, in two aligned words) | all 20 list pages; only the chosen row keeps its two lines |
| no sides on the chosen row | 14B304: 13A070E1 -> E3A070E1 | all list pages |
| no page dots | 139DEC, 169008 (bl 149CF0 -> nop) | menu, movie menu |
Not reachable with single words: height of rows, size and place of icon and name (they are data of about 20 list objects, set at boot), larger letters (styles are fixed in ND1), white ground for the chosen row.

### 3c. Pictures (level c) [E: c1_pictures.py, out/c1.txt, pics/c_pictures.png, pics/c_double.png]
Table 5DCEF0 (1186 pointers) and the pictures lie in .rodata = RAM: a changed pointer acts at the next drawing and stays until the battery is out.
| change | cost | effect |
|---|---|---|
| 0807, 0808, 0809 (circle grey / white / red) -> one empty record | 3 pointers + 7 bytes | menu signs without circles |
| 1178 (back sign) -> own chevron | 1 pointer + 403 bytes | back sign on all setting pages |
| a sign twice as large (144 x 144) | 1,343 bytes on average (official 462) | larger, but see below |

Free room for such pictures: the 227 never named ones, 151,928 bytes (largest run 5587EC..55C80F). **Side effect: menu and list pages share the signs.** A doubled S-AF stands correctly in the
menu, but covers the text of the row on page 0C00. So larger signs must be made while drawing (3d), not by replacing pictures.

### 3d. Repaint after the official drawing (the new level; recommended) [E]
The screen task calls every draw function at 5A4B8 / 5A530 and copies the planes to the display only after it (5A378) [R]. Our filter sits there already, so code of ours can change the finished pixels
before anybody sees them: no flicker [I].

`skin.c` does this:
| step | what |
|---|---|
| skin_colours() | 18 numbers in all four layers: F5 EC 26 = 26,26,26 (ground of our own pages); F6 = 78,86,98 (lines); 12 reds -> amber ramp up to 255,184,28; **own numbers FE = 51,56,66 (title bar) and FD = white (chosen row)** |
| skin_after(f) | only draw functions 136000..18BFFF, not on the pages 0000, 0A00, 0A01, 2000, 2100, 2300: ground of the title bar -> FE; title from the middle to x = 104 when a back sign stands there; the row with the red frame -> white with dark letters (table of 27 numbers, exact turn-over); on 0B00 / 0B01 lines between the cells, no page dots |
| skin_before() | turns the white row back before the next official drawing, because the official code often redraws only parts |
| tile() | in the place of 14A958: unpacks the official sign, draws it twice as large (64 lines) without its circle, official name below; grey = cannot be chosen, amber = pressed, as before |
| skin_tiles() | cells 240 x 160 instead of 224 x 135, **touch areas grow with them** (same data, C1428804 / C1436444, 27 + 13 tiles) |

**Cost** [E]: alone 4,180 bytes code and constants, 8 bytes variables. In the whole module: 206,132 -> **210,180 bytes = +4,048**; lower part then 24,064 bytes free (before the film filters),
upper part unchanged (11,516 free). Program words: 5A4B8 and 5A530 (hooked already) and **one new one: 14A958 E92D4076 -> b tile**. No picture, no font.

**Run time** [E, instructions]: menu 0B00 8.73 M -> 12.61 M, 0B01 4.84 M -> 6.92 M (all screens of the long page), list pages +0.5 to +0.75 M (0C00 2.82 -> 3.45 M, 1800 7.16 -> 7.79 M), photo and
playback pages +0. If the processor runs at 200 MHz (assumed, never measured) and needs one cycle per instruction, the menu opens at least 20 ms later [I]; pixels are read and written uncached, that part is not in the figure [U].

**Tests** [E]
- All pages with the final code: no error; title bars are right, also when plane 4 still holds the rows of another page (t32_same.py, out/t32_*.txt).
- Touches (t31_events.py): a partial official redraw is compared with a complete redraw of the page. First run, 27 pages, 56 touches, 51 comparisons: 43 the same, 8 different (0C00 2, 1000 3, 0B01 2, 1C00 1;
  out/t31_a..f.txt). Second run with the final code, 15 pages, 29 touches, 35 comparisons: 29 the same, 6 different (0B00 3, 0C00 2, 1C00 1; out/t31_g..i.txt). All these rows and tiles differ **without the skin, too**
  (out/t31_o.txt, t31_o2.txt, t31_o3.txt): the emulator does not carry out the setting job, so the complete redraw shows the old value [I]. 2B00: my touches hit nothing, not tested.
- Whole module (delivered one + skin) in use, t40_flow.py, pics/flow.png: photo screen -> swipe right -> menu -> ISO -> 200 -> back (menu shows 200) -> touch shooting -> drive -> continuous -> Q ->
  photo screen -> swipe down -> our film page -> closed. Our own page and the LIVE / DATE labels are unchanged.
- Chinese (all pages) and English (0B00, 0B01, 0C00, 1800; pics/eng.png).

**Side effects**: the palette is common to a layer, so the red signs of the photo and movie screen become amber, the REC point of page 2000 too (if it must stay red: load the official reds again when page 2000 opens);
the start picture 2400 should stay red (skin_before leaves it out in the module build; read, not run) [I]. Number boxes of 2B00 / 2C00 / 2D00 stay black (F8, shared with the top bar of 0A01).

**How to merge** (done in the copy fw5/, builder build_skin.py): `diff notes/xh/freeze2/fw5/pages.c notes/ui/menus/fw5/pages.c` shows the 4 places: filter_v calls skin_before / skin_after around `bx r4`; one row more in
page_patches; colours() not static and calling skin_colours() instead of colour_load; add skin.c to SRC and `skin_colours skin_tiles skin_before skin_after tile row` to LOOK.
Own palette numbers left after it: EA, FF.

## 4. How the user reaches the pages
**From the photo screen 0000** [E notes/ui/photo/e3_touch.txt, e3_panel.txt; R 131F4C, 132040..13205C]
| action | page |
|---|---|
| swipe right | menu 0B00 (movie mode 0B01) |
| swipe left | colour page 1A00; dial on scenes 1E00; template 2300 |
| swipe up / down | only the focus point: **free**; our module uses down for the film page 4000 |
| button at (665,240) | round panel with 6 values, stays on page 0000, values by the command dial |
| Q key | focus frame. **There is no Q menu page in this firmware** |
| PLAYBACK / REC | 0A00 / 2000 |

**In the menus** [E on 0B00, 0C00, 0700: t24_keys.py, out/t24.txt; the other pages I]: half press or Q -> photo screen; REC -> 2000; PLAYBACK -> 0A00 from a setting page, nothing in the menu; command dial: nothing; back sign -> 0B00.
Menu: swipe left -> photo screen, up / down -> next screen (job 57408 -> 57438). 1A00: swipe right -> back.

**Menu tiles** [E t22_scroll.py, t24_keys.py] (switch = no page, changes at once):
| screen | 0B00 (photo) | 0B01 (movie) |
|---|---|---|
| 1 | 0700, 1500, 0E00 / 0C00, touch shooting (switch, prop 1A), face (switch, 19) / HDR (switch, 65), 1000, 2200 | 1700, 0700, 1500 / 0E00, 0C00, face / 3100, stabiliser (switch, 7), 1900 |
| 2 | 1100, 1700, 1800 / 1C00, 0F00, 1200 / 1B00, 0D00, 1900 | 2200, 1803, 2900 / 1F00 |
| 3 | AF lamp (switch, prop A), 1400, 2900 / stabiliser (switch, 7), 1F00 | - |

**One level deeper**: 0700 row AUTO -> 0701; 1100 -> 2B00, 2C00, 2D00 [R]; 1800 / 1803 first row -> 1801 [E], last row -> 1802 [R]; 1900 -> 1902 [E], 1901 when pictures exist [R]; 2200 -> 1D00;
1F00 + Q and PLAYBACK held -> 2800 [R]. Every call of open_page with its number: out/t16.txt. 14930C itself exchanges numbers in the movie state: 0 / 2100 -> 2000, 0B00 -> 0B01, 1800 -> 1803 [R].

**Own page in the place of an official one: one pointer.** Table 61BB10 + 4 * place = our object with the same id: all callers, tiles and back signs then open our page [E, t19_misc.py: place 4 replaced, open_page(0C00)
returns 0, our draw function runs]. So pages can be taken over one after the other, and the rest stays usable at every step.

## 5. Decision for every page
S = skin.c gives the full new look. C = right by the colours alone. O = own page is worth it.
| pages | decision | why |
|---|---|---|
| 0C00 0D00 0700 0701 0E00 0F00 1100 1000 1200 1900 1400 1700 3100 1500 1B00 1C00 1800 1803 2200 2900 (20 list pages) | **S** | same list functions, everything reached by one repaint |
| 1801 2600 (two objects) 2B00 2C00 2D00 | **S** | title bar, amber value; number boxes stay black |
| 1901 1902 1802 1F00 2500 2700 | **S** | title bar, amber frame of the chosen button |
| 0B00 0B01 | **S** now, **O** later | the grid is close to the X half; an own quick page with 6 to 8 large values would be closer |
| 1D03 2800 2E00 2F00 3000 3200 | **C** | boxes and hints without title bar, already black and white |
| 1A00 1E00 | **O** (now: only the frame is amber) | ground 0,0,0 with JPEG boxes and names inside the pictures, no shared list functions |
| 2300 | C / O | drawn only with template data, not seen here [U] |
| 1D00 1D01 1D02 | official, colours only | draw nothing without a connection; not judged in pictures [U] |
| 0000 0A00 2000 2100 0A01 | see ui_photo.md and ui_playback.md | photo, playback, movie; the skin leaves them alone except for red -> amber |
| 2400 0800 0900 | official | start picture, factory test, empty |
Sum: 34 S, 6 C, 3 with only the amber frame, 3 unknown, 5 not treated here, 3 official = 54.

## 6. What each level gives
| level | black ground | few lines | title bar, title left | chosen = white row | large signs | one accent | cost |
|---|---|---|---|---|---|---|---|
| a palette | yes | - | - | - | - | yes | 188 bytes, 0 words |
| b words | - | yes | title only, 25 pages | no | - | - | 0 bytes, 9 words |
| c pictures | - | no circles | - | - | breaks the lists | - | 3 pointers + 7 bytes; signs 1.3 KB each |
| **d skin.c (contains a)** | yes | yes | yes | yes | menu | yes | **4,048 bytes, 1 new word** |
| own pages | yes | yes | yes | yes | yes | yes | code per page; one pointer each |

**Not reachable without own pages**: letters larger than 24 lines (fixed styles in ND1), the X half's column of signs at the left edge, values as pills, more or fewer than 4 rows of 96 lines. The row function 14B200 takes the
places of sign and text from the list objects (+32 / +34 of the list, +20..+26, +48.., +58..+5E, +74..+7A of a row; .bss) [R], so other row places are possible the way skin_tiles() does it, one table per page [I, not tried].

## 7. Open points
- Nothing of this ran on the camera: speed with uncached pixels, and the colours on the real display [U].
- 1D00, 1D01, 1D02 and 2300 with their data [U]; rows of 1100 and 1900 that need a time lapse or pictures on the card were read, not tapped.
- If the film filters take own palette numbers, FE and FD must stay with the skin (or be changed in the enum of skin.c).
- A switch tile stays amber until the setting job is done; the emulator does not run that job, so the return to white is concluded from the official code [I].

## 8. Files (notes/ui/menus/)
skin.c = the skin; fw5/ = copy of the module sources with the skin merged; build_skin.py = builder (out/M1PLUS_skin.bin is a **test build, not for the card**: no film filters, no camera test); skin.py, ui.py, modskin.py = emulator;
t30_pages.py, t31_events.py, t32_same.py, t40_flow.py, t24_keys.py, t22_scroll.py = tests; restyle.c = first try, replaced by skin.c. Pictures: pics/before_after.png, satlas_1..3.png (with skin), atlas_1..3.png (official), flow.png, eng.png.

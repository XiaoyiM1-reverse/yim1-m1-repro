<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/net_ui.md -->

# Menu pages around the connection (firmware 3.2-cn, C59Y1)

Offline work only: listing plus emulation. No camera, no radio, nothing flashed.

Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
Words are 32-bit values (little endian in the file). Pictures and scripts are in `notes/tmp_net_ui/`.

## 0. Short answer

1. "App Download" is **not an entry**. It is a caption with a QR picture on the page MENU SETTING > Connection Setup (page 0x2200). Touching
   it does nothing today. [E]
2. "Please scan the QR code to install APP" is another page, 0x2700, the last page of the first-start wizard. No menu opens it. [R]
3. **The camera already has the page we need: 0x1D00.** `0x163858(0)` opens it and starts the hotspot; releasing the Q key stops the hotspot and goes
   back to the page before. No Bluetooth is needed for that. [E]
4. So the smallest change is: **2 branch words + 1 pointer word in .text, 768 bytes of code and data in .rodata, texts in ND1.** Section 1.
   The room is there: the second QR picture (entry 784, 5829 bytes at 0x5A4573) is drawn by nothing. [R]
5. A prototype of exactly this ran through a whole session in the emulator, in Chinese and English: tap, page, phone joins, Q, back in the menu, second
   start. Both codes were read back from the drawn screen with two decoders. [E]  Pictures: `final_sheet.png`, `final_wifi_CHS.png`.

## 1. Proposal (tested in the emulator)

What the user sees: MENU SETTING > Connection Setup > touch the lower right part ("Photos to Phone") > page with two QR codes, network name,
password and address > release Q > back on Connection Setup, hotspot off.

### Words to change

| Address | Official | New (code at 0x5A4574) | What |
|---|---|---|---|
| **0x17C358** .text | EB07D266 `bl 0x370CF8` | EB10A085 `bl tap` | finger lifted on Connection Setup |
| **0x185E74** .text | EBFF1E15 `bl 0x14D6D0` | EB1079CA `bl draw` | last text call of the Wi-Fi branch of page 0x1D00 |
| 0x17C6C8 .text | 00834977 (name "0784") | 00834CB8 (name "0767") | Connection Setup shows the 72x72 radio icon instead of the app QR |
| 0x5A4574-0x5A4873 .rodata | second QR picture | `pagehook.s` + data | room up to 0x5A5C38 = 5828 bytes |
| ND1 text 289 | App Download | e.g. Photos to Phone / 照片到手机 | used by page 0x2200 only: one literal, 0x17C6C4, read at 0x17C13C [E, R] |
| ND1 texts 359, 360 | new | captions above the codes | `tools/nd1res.py addstr`, all 12 languages |

Branch word for another place: `0xEB000000 | ((target - address - 8) >> 2 & 0xFFFFFF)`. Nothing else branches to the two hooked words. [R]
Source for `tools/asm.py`: **`notes/tmp_net_ui/pagehook.s`**, listing `pagehook.lst`, data and test `final_test.py`.

**Do not hook 0x185E78** (`bl 0x14EE70`), although it looks better: the two question screens (modes 1 and 3) jump there from 0x185D80 and would show
the codes too.

### `tap`, called from 0x17C358
- r0 = item number - 2. Items: 0 back arrow, 1 mode row, 2 left arrow, 3 right arrow, **4 = nothing under the finger**. So r0 = 2 is our case;
  every other value goes on to 0x370CF8 (`cmp r0,#1 ; popne {r4,pc} ; mov pc,lr`).
- Stack: {r4, lr} of 0x17C338, then the caller's 0x28 bytes with the touch block at +0x18. **x = s16 [sp+0x24], y = s16 [sp+0x26]** (place where the finger
  went down). r1-r3, ip are free; r4 may be used because our path ends with `pop {r4,pc}`.
- Test used: x >= 360 and y >= 208. All other items keep working, 12 points tried. [E]
- Then `bl 0x14E780` (1 = usable card; the official Bluetooth start asks the same [R, net_wifi.md]) and `mov r0,#0 ; bl 0x163858`.
- Leave the function with `pop {r4,pc}`.

### `draw`, called from 0x185E74
- Only mode 2 gets here [E]. r0-r3 and [sp], [sp+4] are the arguments of the replaced text call: save r0-r7 and lr, draw, restore, `b 0x14D6D0`.
- r4 = C09CCC50 (plane table), r5, r6 are still needed by nothing after this call; the epilogue 0x5D7BC restores r4-r7. [R]
- The page is between "begin" and "end" here, so no flush is needed.
- A code is a white square plus one rectangle per dark module, both with the official rectangle function. 1.0-1.8 million instructions more for the whole
  page, the official page needs 1.4-2.0 million. [E]
- Stack: 1932 bytes, the official Connection Setup page needs 1952. Tap path: 448, official path to the same function 824. [E]

### Room on page 0x1D00 (720 x 480, plane 2)

| Area | Use |
|---|---|
| y 0-248 | free except the icon at x 324-395, y 165-236 |
| y 249-278 | state text 201/202. **Is wiped and drawn again when a phone joins or leaves**, over the width of the longer text. Keep free |
| y 285-309 | text 203 with the Q symbol |
| y 310-479 | free |

- Layout used: codes at (60,46) and (462,46), 6 px per module, 198 x 198 px; captions centred at x 159 and 561, y 24; ASCII lines at y 346 and 390.
- 25 modules (198 px at 6 px, quiet zone of 4 included) hold 32 bytes at level L: `WIFI:T:WPA;S:<name>;P:<8 digits>;;` with a **name of up to 6
  characters**. Longer names give 29 modules: 222 px at 6 px (too high under a caption), 185 px at 5 px (fits).
- `http://192.168.0.10/` fits 25 modules at level M.
- The camera's own app code has 4 px modules and a border of 1 module, so ours are easier to scan. [I] A test with a phone on the real screen is still needed. [U]
- Characters: "照片到手机", "1 扫码连接相机", "2 扫码保存照片" need no new glyph in style 2. **传 and 热 are missing in every style**, 打 网 第 密 络 in style 2.

### Smaller and larger variants
- **No free space at all (3 words, no codes):** the menu item starts the hotspot itself. 0x1393EC E1A00005 -> E3A00000 (`mov r0,#0`), 0x1393F0 E3A01C22 ->
  EB00A918 (`bl 0x163858`), 0x1393F4 EA0000AF -> EA0000B0 (`b 0x1396BC`). Tried: opens 0x1D00, returns to 0x0B00 [E]. Connection Setup is then only reachable from
  the video menu 0x0B01. Good as a first test on the camera.
- **Page 0x2700 as our page: not advised.** 0x163858 itself opens 0x1D00 (0x163884), the back arrow of 0x2700 leads to the wizard page 0x2600 (0x188680), its check
  mark sets the "wizard finished" flag, and after a factory reset the wizard would start the hotspot.

## 2. The pages

Page list 0x61BB10: 54 pointers. Page object (all in .data):

| Offset | Meaning |
|---|---|
| +0 | page id |
| +4 | pointer to the plane table (bytes) |
| +8 ... / +0x40C | item pointers / item count (filled by the constructor at run time) |
| +0x414 | message handler (r0 page, r1 message) |
| +0x418 | constructor (r0 page), run once at boot by 0x149C44 |
| +0x41C / +0x420 | draw / short redraw (r0 = [+0x444]) |
| **+0x42C** | **leave function** (r0 = page that is left), 0 = none |
| +0x438 | highlighted item |
| **+0x440** | **enter function** (r0 = new page), 0 = none |
| +0x444 | value handed to the draw function |

| | Connection Setup | App QR (wizard) | Connection / Wi-Fi |
|---|---|---|---|
| id, object | 0x2200, C09CBAC0 | 0x2700, C09CDE6C | 0x1D00, C09CCC58 |
| constructor | 0x17BFE8 -> 0x17BEC0 | 0x18864C -> 0x1885A8 | 0x185B88 |
| draw | 0x17C1E0 -> 0x17C000 | 0x18882C | 0x185BC0; state text 0x185880 |
| handler | 0x17C598 | 0x1887B8 -> 0x1886C0 | 0x1860F0 |
| leave / enter | 0 / 0 | 0 / 0x1889C0 (returns 0) | 0x185EB4 / 0 |
| plane | 2 to 4 | 3, 4 | 2 |
| opened from | menu | wizard page 0x2600, 0x187FD4 | 0x1862D4(mode) |
| picture | `conn_page.png` | `app_page.png` | `wifi_progress.png`, `wifi_connected.png` |

### Connection Setup, 0x2200
- Texts: 73 title, 268 mode, 269 name, 289 App Download (centre 540, 237), Bluetooth name in ASCII. [E]
- Items: back arrow C144A7CC (12,11,72,72), left arrow C144B4DC (475,108,60,72), right arrow C144B56C (660,108,60,72), row C144A85C (0,96,720,96). [E]
- Menu entry: page 0x0B00, item 8, object C1427484, text 73, icon at (548,324). Handler part 0x1393C4-0x1393F4 -> 0x1396B8 `bl 0x14930C` with r1 = 0x2200. [E]
  Video menu 0x0B01, item 9, object C1435A84: 0x168918-0x16898C. [R]
- Back arrow -> 0x17C368 `mov r1,#0xB00` -> menu. Arrows switch property 0x6F, Connection Mode. [E]

### App QR page, 0x2700
- Texts 308, 309, 310, 311. Items: back arrow C144DF90 -> page 0x2600; check mark C144E020 (636,12) -> 0x14EC14(1) "wizard finished", 0x14E7D4(0), live view. [E, R]

### The QR picture
Bitmap names are four digits and **count from 1: name "0784" is table entry 783.** Table 0x5DCEF0, 1186 pointers.

| | name "0784", entry 783 | name "0785", entry 784 |
|---|---|---|
| pointer word | 0x5DDB2C | 0x5DDB30 |
| record | 0x5A2E32, 5953 bytes, type 0x80 (rows) | 0x5A4573, 5829 bytes, type 0x81 (columns) |
| size | 160 x 160, colours 0xD9 white, 0x57 black | same |
| content (decoded) | http://www.xiaoyi.com/download/mirrorless/cn | .../mirrorless/en |
| used by | 0x17C1A0 at (460,281) on 0x2200; 0x188920 at (280,216) on 0x2700 | **nothing**: no name string, no literal, no other pointer [R] |

Drawn by 0x14D68C. Record format: section 4 of nd1_format.md. In place, a new picture may have 5953 bytes. 160 x 160 is what the camera itself draws; for larger
pictures the size of the unpack buffer DDDE0C00 is [U]. The rectangle method has no such limit.

### Connection / Wi-Fi page, 0x1D00
One page, four faces. Mode word C15579E0, state word C15579DC, previous page id C09CCC4C.

| Mode | Shows | Opened by |
|---|---|---|
| 1 | 122 Pairing up with your camera, 123 Agree, 124 Ignore | Bluetooth: 0x14F9D0, 0x1503A8 |
| **2** | icon "0767", 201 Wi-Fi connection is in progress (state 1) or 202 Wi-Fi is connected (state 2), 203 Press Q key to disconnect | **0x163858** at 0x163884 |
| 3 | 270 Switch to auto mode?, 123, 124 | Bluetooth while the mode is manual: 0x14FA8C, 0x15057C |

- 0x1862D4(r0 = mode) stores the mode, puts the current page on the stack (0x149CA8) and opens 0x1D00. [E]
- Questions: touch a button -> 0x185F48 -> answer 0x14FE60 (1 or 0) -> previous page. "Agree" in mode 3 sets property 0x6F; the handler then goes back and calls
  0x163858(0). **This is the official proof that the hotspot can be started from a page handler.** [E]
- Text 199 "Data communication is in progress": no user found. The constant 199 occurs in the menu code only as a coordinate. [R]
- Page 0x1D01 (C09CD0B4) is "Firmware is being upgraded" by the app, not a Wi-Fi page.

### End of a hotspot session

| Event | Effect |
|---|---|
| **0x10055, Q released** | 0x1639EC stops the hotspot. When the job is done, 0x1638C4 posts 0x49 {2,2} [E] |
| 0x49 {2,2} | page closes, previous page opens (0x14977C) [E]. Also posted when the start **fails** [E] |
| 0x49 {2,3} / {2,4} | phone joined / left: state 2 / 1, only the state text is drawn again [E] |
| every other key and all touches | dropped by 0x14983C while byte C15149DA = 1. Only 4, 0x39, 0x3A, 0x49, 0x4A, 0x10055 and 0x200C0 pass [E, R] |

- The leave function 0x185EB4 stops the hotspot if it is still on (0x163A54 != 0), clears the page stack and the flag C15149DA, and calls 0x14EEE8. [E, R]
- 0x14EE70, called by the draw function, saves the properties 0x7C, 0x7D and 0x80 and sets them to 0; 0x14EEE8 puts them back. Probably the power-saving timers. [R, meaning I]
- If the stop job fails, the page stays and Q can be pressed again. [E for the flags]
- Hotspot words: C1434548 start running, C143454C stop running, C1434550 state (0 off, 1 on, 2 phone joined); name C1434554, password C1434575.

## 3. How page changes work

- **0x14930C(r0 = C09BBF58, r1 = page id)** opens a page. r0 comes from 0x1497FC. Returns 0, or -1 for an unknown id. Keeps r4-r11. [E]
- Order: leave function of the old page (called at 0x14942C, lr 0x149430, current page still the old one) -> [C09BBF58+0x184] = new page -> enter function (0x149488, or 0x14949C for the
  ids 0x0B00, 0x0B01, 0x2100) -> draw request 0x14B4C0. [E with marker functions on page 0x2700]
- While 0x13D724 returns non-zero (a state of its own live-view page 0x2000) three ids are replaced unless the replacement is already open:
  0 and 0x2100 -> 0x2000, 0x0B00 -> 0x0B01, 0x1800 -> 0x1803. [R]
- Drawing is only requested here; another task runs the draw function. [R]
- **Opening and closing have no message id.** The two pointers are the place for code that runs once: for 0x2700 enter = word C09CE2AC (001889C0), leave = word
  C09CE298 (00000000), both in .data. For 0x1D00 the leave pointer is in use. The proposal needs neither.
- Free registers in both functions: r0-r3, ip; keep r4-r11 and return with lr. The return value is not used. [R]
- There is no hardware "back" key. The arrow is a touch item, and each handler opens its parent by id. Only 0x1D00 and a few others use the stack: push 0x149CA8, pop 0x149804,
  open 0x14977C(context, id).
- Message: +8 event id, +0xC -> {event id, pointer to data}. Touch data: {u32 count, s16 x, y, ...}. 0x400D0 finger down, 0x400D1 finger up.
- Post an event: 0x14DEFC(r0 id, r1 time, r2 data, r3 length).

Keys on ordinary pages [E]; names from the pages they open and from the firmware page, where Q + PLAYBACK works:

| Event | Key | Effect on 0x2200 and 0x2700 |
|---|---|---|
| 0x10050 / 51, 0x1005B | PLAYBACK down / up, long | playback page 0x0A00 |
| 0x10054 / 55, 0x10056 | Q down / up, long | live view |
| 0x10030 | shutter button [I] | live view |
| 0x10042 | video button [I] | page 0x2000 |

## 4. Drawing functions for new code

All keep r4-r11 and sp [E, `aapcs.py`]. Arguments five and six are on the stack. Plane 2 for page 0x1D00.

| Function | Address | Arguments |
|---|---|---|
| begin / end + flush | 0x14D888 / 0x14D89C | none. Needed only outside a draw function that has them |
| fill a whole plane | 0x14D730 | r0 plane, r1 colour (0xE5 = transparent) |
| **rectangle** | **0x14C108** | r0 plane, r1 x, r2 y, r3 w, [sp] h, [sp+4] colour |
| text by id | 0x14D6D0 | r0 plane, r1 x, r2 **middle line**, r3 unused, [sp] 0x18, [sp+4] object: +4 u32 id, +0x18 u16 style (2 = 24 px white, 1 = 19 px) |
| width of a text | 0x14D71C | r0 id, r1 style -> r0 |
| **ASCII from memory** | **0x14D90C** | r0 plane, r1 object, r2 0. Object 0x2C bytes in RAM: +0 text (max 31 + NUL), +0x20 u16 x, +0x22 u16 **top**, +0x28 u32 font (1 = 24 px, 0 = 19 px). Writes +0x24, +0x26 |
| width of ASCII | 0x14D8A8 | r0 object, r1 pointer to u16 result |
| bitmap by name | 0x14D68C | r0 plane, r1 x, r2 y, r3 w, [sp] h, [sp+4] pointer to a word that points to "NNNN" |
| bitmap size | 0x14D830 | r0 name, r1 object: writes +0x14 w, +0x16 h |

- Rectangle colour c becomes palette index c + 0x14: 0xC5 white, 0x43 black, 0xD8 page background (dark grey, 90 % opaque).
- **UTF-16 from memory:** there is no ready function. Way that works [E, `utf16.py`]: private table {u32 4, UTF-16BE text, 0}, save the word C150B298, write the table address there, call
  0x14D6D0 with id 0, restore the word. New ND1 texts are cleaner, because they follow the menu language.
- **Bitmap from memory:** there is no function that takes an address; it always goes name -> table 0x5DCEF0. Redirect a table word or use rectangles.
- **JPEG from memory:** 0x7632C(r0 = block: +0 callback, +4 u8 columns, +5 u8 rows, +8 list of {address, size}, +0xC x, y, +0x10 w, h, +0x14 pitch x, y, +0x18 u32), at most 32 pictures. It posts job 0x760E4 to
  the worker, so it returns before the picture is there. 0x15FDC0 is the fixed 3-column grid of the colour page (its table is copied as 16 records). [R, not run]
  Not needed for the codes.

## 5. Limits and open points

- The emulator shows plane memory, not the LCD. Scanning with a phone, colours and touch accuracy need the camera. [U]
- That code in .rodata may be executed is taken from net_space.md, not checked here. The first patch had its code in .text.
- The page belongs to the official app too: when the app switches the hotspot on, it also shows our codes. Harmless if name and password are fixed.
- Fixed name and password, DHCP and web page: net_wifi.md, net_http.md. The codes must be built from the same name and password.
- Without a card the tap does nothing and shows nothing.
- The first bitmap drawn after start of the emulator comes out empty (a table is filled by that call). An effect of the emulator run, the camera has drawn many before. [I]

## 6. Files in notes/tmp_net_ui (run from the work directory, PYTHONUTF8=1)

| File | Shows |
|---|---|
| `final_test.py` | builds code, texts and codes, whole session, reads the codes back |
| `pagehook.s`, `pagehook.lst` | source and listing of the prototype |
| `finish.py` | official page pictures, 12 touch points |
| `render.py`, `ev.py` | draw any page; send events through the real handler 0x1499CC |
| `session.py`, `more.py`, `stack.py`, `aapcs.py` | official session, start/stop callbacks, 3-word variant, stack, registers |
| `hooks_test.py`, `keys.py`, `fwkeys.py`, `menu_trace.py` | enter/leave pointers, keys, menu entry |
| `qrpics.py`, `uiqr.py`, `utf16.py`, `text199.py` | QR pictures, codec, private text, search for text 199 |

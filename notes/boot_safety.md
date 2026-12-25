<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/boot_safety.md -->

# YI M1, firmware 3.2-cn: what must stay untouched, and what happens when something goes wrong

All addresses, sector numbers and sector counts are hexadecimal ("100 sectors" = 128 KiB = one NAND block); the only exception is
"12 sectors of FF", which is decimal. "FIRM+x" is a byte offset in the FIRM partition, a sector has 512 bytes.

How each statement was obtained:

- **[E]** emulated: the camera's own code ran in `tools/armemu.py` (scripts in section 15)
- **[R]** read in the disassembly
- **[I]** inferred
- **[2nd]** second-hand report from the community
- **[U]** unknown

No camera was connected. Everything below that concerns hardware behaviour (decoder, NAND, power block, card switch) is a
conclusion from code, not a measurement.


## 1. Short answer

1. The boot loader (IPL) checks almost nothing. It does not look at SUM, version, magic or any checksum of MAIN, ignores NAND
   read errors, and waits for the decompression block without a timeout. A bad compressed stream therefore stops the camera
   before any code of MAIN runs. [R, E]
2. MAIN does not check itself. Only ND1 has checks: one byte sum per language block at start-up, one word sum in the updater. [R, E]
3. The updater checks LENGTH, SUM, model code, file size and the partition table before it writes. It does not compare
   versions. Official 3.2-cn can be flashed over a modified one from the menu, as long as the menu works. [E]
4. MAIN is written with its first block last. An interrupted or failed write leaves a camera that does not start. There is no
   second copy. [E]
5. **If the camera does not reach MAIN, there is no known recovery.** Holding Q + PLAYBACK while the battery goes in makes the
   IPL load the BOOT partition instead of FIRM, but nobody knows what that partition contains. [R, E for the choice, U for the
   content]
6. If MAIN starts but the menu is unusable, a second update path at power-on exists: a **write-protected** SD card with
   `\FIRMWARE\FIRMWARE.BIN`. It runs before live view. [E; never tried on a camera]
7. **Never repeat a failed update in the same session when the package contains an IPL record** (the official file does). The
   second try overwrites the boot loader with the start of MAIN and reports success. [E] Section 8 has the order of steps that
   still worked in the emulator, and the case in which it does not.
8. The least dangerous edits are raw ND1, then .rodata tables that only the imaging code reads, then such tables in .data, then
   code in imaging-only functions.


## 2. Flash layout

Raw NAND, blocks of 128 KiB (100 sectors), logical-to-physical block map, ECC in the controller.
Partition table: record PTBL (`img/ptbl.bin`), magic `@PEI`, version 1, 13 entries of six words
`{type, attr, load flag, load address, start, length}` with start and length in sectors. The drive ids were found by running
0x235060 / 0x23494C of MAIN. [E]

| Name (type) | NAND start | Length | Load flag | Load address | Drive id in MAIN |
|---|---|---|---|---|---|
| first block (IPL) | 0 | 20000 | - | - | 64 |
| BOOT (10000010) | 40000 | 80000 | 1 | 0 | 66 |
| USER (10000021) | C0000 | 200000 | 2 | C1E00000 | 6C |
| DEBUG (10000022) | 2C0000 | A00000 | 0 | - | 6B |
| ARM926_1 / ARM926_2 / ARM9 (10000101..103) | CC0000 / EC0000 / 10C0000 | 200000 each | 0 | - | 71 / 72 / 73 |
| DATA0..DATA3 (10000200..203) | 12C0000 / 1CC0000 / 1DC0000 / 1EC0000 | A00000 / 100000 x3 | 2 | C2000000 ... | 75..78 |
| CAMDEF (10000013) | 1FC0000 | 40000 | 2 | DFFE0000 | 68 |
| CAMADJ (10000011) | 2000000 | 40000 | 2 | DFFA0000 | 67 |
| **FIRM (10000012)** | 2040000 | 46C0000 | 1 | 0 | 69 |
| FIRM2 (10000110) | not in the table | - | - | - | 74 |

Inside FIRM: MAIN from sector 0, ND1 at sector B000 (header field OFFSET=23068672 = 1600000). FIRM2 is known to MAIN (drive id 74)
but has no entry in the table, and the IPL contains no constant for it, so there is no second copy of MAIN. The update package has no BOOT record.


## 3. The boot loader, from reset to the jump into MAIN

`img/ipl.bin`: file 0-6FF is the first stage, stored four times (0, 1000, 2000, 3000, byte-identical). File 4000-113FF is the
second stage, linked at **23000000** (VA = file offset + 22FFC000). File 1F000 is the hardware descriptor `@HDI`
(model "C59Y1", boot-key masks). Listing: `notes/tmp_boot/ipl_arm.lst`, `ipl_thumb.lst`.

### 3.1 Steps, checks, outcome of each failure

| Step | Code | Check | If it fails |
|---|---|---|---|
| First stage loads the second one (page 8, 27 pages) | FC, 40, Thumb 526 | read result | endless loop 64 |
| Board init, reads the `@HDI` page | 2300027C | read result | endless loop 230002E0 |
| Boot medium | 23002884 | only medium 1 (NAND) has functions; media 0, 2, 3 are empty | "initialize error!", endless loop 23000550 |
| Wake-up from suspend | 2300180C | [22000280] bit 0 = 1 | not a failure: prints "selfrefresh!" and jumps to 0 **without reading flash** |
| Partition table | 2300437C, 2300283C | magic `@PEI` (error 1), count <= 20 (error 2), nothing else | "invalid partition table", endless loop 23000558 |
| Data partitions | 23004194 | none | - |
| BOOT or FIRM | 23003834, 23003588 | key state and power-on cause, section 9.2 | FIRM is the default |
| Load FIRM | 23003C48 | finds `.picbase` and `.secinfo` in the first 10 sectors, needs `.ROM.vector` and `.ROM.text` by name | "Decode Error!", then it **still jumps to 0** |
| Each section | 230039C0 | none. The result of every NAND read is ignored, the function always returns 0 | wrong data, or the wait never ends |
| Jump | 23000534 ff. | none | - |

There is **no check of SUM, CRC, version, model or magic of MAIN**. [R, and E with damaged images]

The text "Instead, I'll load BOOT for you." appears only when the partition table has no FIRM entry. 23003FF8 returns 1 only
then; in every other case, after "Decode Error!" too, it ends with `mov r3, #0` at 23004184 and returns 0. **A damaged MAIN never
leads to BOOT**: tested with MAIN erased and with its first 12 sectors FF, both times with a filled BOOT partition. [R, E]
(The log of the case "PTBL without FIRM entry" shows a line "loading FIRM2". That comes from the test, which renamed the FIRM
entry to type 10000110; the generic pass then loaded it like any other partition. It is not a fallback of the IPL.)

The second stage was run as a whole against an in-memory NAND (`tools/iplemu.py`). With the official file, vectors, .text,
.rodata and .data in memory are byte-identical to `img/*.bin`. The IPL reads FIRM+0..707400 only and never touches ND1.

| Damage | Result [E] |
|---|---|
| MAIN erased, or its first sectors FF | "Decode Error!", jump to garbage at 0 |
| MAIN valid only up to FIRM+400000 | .text right, .rodata and .data garbage. The decoder would need 4B6AB2 input bytes but gets 3EF200, so the real block may wait forever [I] |
| NAND read error inside .rodata | ignored; 2.5 MB wrong; still jumps |
| Name `.ROM.text` damaged | "Decode Error!", still jumps |
| Last word of .secinfo set to 0 | boots, memory identical |

### 3.2 How `.secinfo` is used

`.secinfo` (FIRM+1000, 7A4 bytes, 55 records) is a linked list of `{next, name pointer, address, size, flags, link}` (18 bytes)
followed by the name string. The loader walks it from `.vector` to `.codelimit`:

- raw copy if `flags & 30` is not 0 or the sizes of source and target are equal (`.vector`, `.itcm`, `.secinfo`, `.syscall`)
- otherwise decompression (`.ROM.text`, `.ROM.rodata`, `.ROM.data`)
- `.bss` is cleared, `.ver_table` (C0A03000) gets the version string of the IPL, `.media_init_data` (DFF90000) the NAND state

| Source | Offset in MAIN | Compressed | Target | Size |
|---|---|---|---|---|
| .ROM.text | 2000 | 2F910C | 2000 | 43D438 |
| .ROM.rodata | 2FB800 | 3EEF74 | 43F800 | 570618 |
| .ROM.data | 6EA800 | 1C819 | C09B0000 | 52E50 |

**The word 4E34F129 at 17A0** is not used by the IPL (zeroing it changes nothing [E]) and no code of MAIN refers to 17A0 or
17A4 [R]. It belongs to a family: every linked section ends with such a word (.vector 40: C7318B31, .itcm 168: 2137F308,
.secinfo 17A0: 4E34F129, .syscall 1808: C2CBD0EA, .text AACAE780, .rodata 8C5F6B83, .data 58921F71). They match no CRC-32
variant, sum or Adler-32 of their sections. Probably words of the linker. [I] Leave them alone.

### 3.3 How the decompression block is programmed

Set-up 2300C714, start 2300C7AC, wait 2300C8D0, end 2300C774. Registers are 16 bits wide, base **301402C0**:

| Register | Value |
|---|---|
| set-up | [30002214] or 1, [30001190] = 2, [30002210] = 1011, [30140100] = 3, h[301402C4] = 80, h[30140000] = 0 |
| +0C / +08 | (source - 40000000) >> 3, low / high half |
| +14 / +10 | (target - 40000000) >> 3, low / high half |
| +28 / +24 | **unpacked** size, low / high half |
| +00 | 0, then 1 |
| +5C | FEE = ring start position |
| +60 = 0, +64 | 4 (nine times), then +00 = 0, +58 = 5000, +60 = 0, +64 = 3 |
| +00 | or 0A = start (2A when the whole input is already in memory, size <= 800) |

- **The compressed length is not given to the block.** It stops when the unpacked size is reached. [R]
- Source is 43000000. The IPL first reads 4 sectors, starts the block, and reads the remaining (size - 381) >> 9 sectors to
  43000800 **while the block is running**. It reads at least 280 bytes beyond the end of the stream. How the block waits for
  data that is not there yet is not visible in the code (no register is touched by the NAND code), so it must be in hardware. [I]
- The wait polls [30140280] bit 4000 **without timeout**. No error bit is read, the result is not checked. [R]
- With a software model of the block, the three official streams are used up to their last byte but one: 2F910B, 3EEF73, 1C818
  input bytes, no overshoot. [E]


## 4. Does MAIN check itself?

**No check of MAIN, .text, .rodata, .data or of a record header kept in flash was found.** What was searched [R]:

- All readers of the block device layer (callers of 312238): 29068 (another drive), 2DE24 (ND1 index), F4A44 (generic reader),
  10F36C and 10F424 (updater), 317274 and 3172D0 (version string of the IPL), 323B98 (suspend, section 5). None compares MAIN
  or a header with anything.
- No literal for the section ends or sizes. The CRC-32 table (14F714) belongs to the lens code. No message about a bad checksum
  of the own firmware.
- Reset code 2000 -> 5304 -> first task DBAC: endless loops DBD4 and DBF0 only if the NAND or drive 63 cannot be opened.
- VER is copied to C14C7B57 for display and is never compared; the compare function 55A8 returns 1 for everything.

**ND1 is checked**, in two places [E]:

| Check | Where | If wrong |
|---|---|---|
| Byte sum at block+3FC of the language block in use, over [0,3FC) and [400, 400 + n*200), n = u16 at block+6 | 2E528, at start-up (20BFC -> 2DE98, 2E5F4) and at a language change | no text at all in that language; other languages work; the camera starts |
| Word at 1FC (89DF8C60) = 32-bit sum of all other words of the record | 2EA7C, 2EAD4, only in the updater | the updater wipes the first 128 KiB of the installed ND1 and returns -1 |

`tools/iplemu.py` and `notes/tmp_boot/nd1_startup.py` show: a wrong word at 1FC alone does not matter at start-up; a damaged or
erased ND1 does not stop the start ("NO NAND", "NO FONT", "NO STR" are printed instead of text by 491E8 / 4AD60).

Language blocks: index sector 3 of ND1 holds at file offset 608 twelve pairs of u32 {start sector relative to 3200, sectors}. Each
block carries its name `LANG=xxx` at block+42E. All twelve stored byte sums were recomputed and match. Offsets in the record: ENG 3200, CHS 46A00, CHT F2E00, JPN 19F000, KOR 1E2000, FRA 225000,
DEU 268E00, ESP 2AC800, RUS 2F0600, PTG 333600, IND 376600, ITA 3B9600, end 3FD200.


## 5. Switch-off is normally a suspend: `.data` has a second consumer

The decision is made by E5140 (called from DCE8 and AB58C). The real function returns 1 for the switch-off events {1,6} and
{1,D} when the battery is at 50 % or more and four conditions are at their default ([C09B55CC] not 1, [C140116C+5C] = 0,
[C14E11BB] = 0, [C1510DC4] not 12). Below 50 % it returns 0. [E, `suspend_cond.py`]

- Result 0: real power control 10A05C(0). The next start loads MAIN from flash.
- Result 1: 10A304 -> 323A50. This function re-reads `.ROM.data` from flash, unpacks it with a **software decoder 323984**, sets
  [22000280] bits 0-1 and puts the DRAM into self refresh. At the next power-on the IPL jumps to 0 without reading flash. MAIN
  starts from its reset vector and clears .bss, while .text and .rodata stay as they were in memory. [E up to the self refresh, R]

Consequences:

- A `.data` stream must unpack correctly with **two** decoders. The software decoder runs until the whole input is used and
  returns 52E51 bytes, one more than the section (the stray FF goes to C0A02E50).
- Never write to .text or .rodata at run time. The change would survive switching off and on.
- The updater ends with 10A05C(0), so the start after an update does load the new MAIN. [R]
- "It still switches on" proves nothing about the flash. After a failed update the old MAIN can go on living in DRAM until the
  battery is removed or falls below 50 %. [E for the parts, I for the whole]


## 6. The update path in MAIN

### 6.1 Three ways in

| Way | File | Entry | Conditions |
|---|---|---|---|
| Menu: firmware page, Q + PLAYBACK together, factory page 2800 | `\FIRMWARE.BIN` in the root of the card | 189EFC load, 18934C pre-check, 1893D4 start; jobs 43C90, 43E38, 43E5C | battery >= 50 |
| Phone | transferred file | state machine 151968, same jobs | same |
| Start-up | `\FIRMWARE\FIRMWARE.BIN` (a folder, not the root) | 203E4, block 206AC-208B8 | section 7 |

All of them end in the pre-check **11011C(mode)** and the updater **10FE64(mode)**. The battery level comes in steps 100, 80, 65,
50, 25, 0 (table 54BAC8). The "external power" flag [C1401074+54] is always 0 because F880 returns 0, so a cable does not
replace the 50 %. [E: 49 is refused with -2 and no write, 50 is accepted]

### 6.2 Checks before the first write

1. The file must start with `LENGTH=` (a scrambled file is descrambled by 10F264), else -2.
2. `C59Y1` within the first 40 bytes, else -2. Only the MAIN header is looked at.
3. VER= with at most 10 characters, else -1. **The value is not compared.**
4. LENGTH and SUM of MAIN and of every record that the MAIN header line names (10F954, names in 54C1EC), else -1. SUM is the
   32-bit sum of the body bytes, there is no signature. All records are tested before anything is written.
5. The sum of (100 + body) over all found records, rounded up to 16, must equal the file size, else -1.
6. PTBL record against the installed table (ioctl 2083). Any difference: -4, nothing written.
7. No check of the unpacked content, the streams or `.secinfo`.

### 6.3 Order of writing

1. ND1: word sum in memory, write at sector B000, read back from flash, word sum again.
2. IPL: must pass 31700C ("EV9X", "PURENAND", `@HDI`), skipped if identical to the installed one, **otherwise really written**.
3. MAIN last (10F644 -> 10F46C): 12 sectors of **FF** at the start of FIRM, then everything from sector 100 on in chunks of 100
   sectors, and the **first 100 sectors at the very end**. Every chunk is read back and compared (10F3CC).
4. Success: 10FDD4 and a restart.

If ND1 or IPL fails, 2EAE0 wipes the first 100 sectors of ND1 and the result is -1. If MAIN fails, the result is -1; for a write
error message 171 ("NORLESSERROR") is shown first, with one wait of 7D0 = 2000 units (probably ms), then the function returns.

The header field `LOADADDRESS=` redirects the write to the BOOT partition. A file that itself looks like an IPL image is
written to the IPL block. Never build either.

### 6.4 Emulated cases (`upd_official.py`, `upd_cases.py`, `upd_menu.py`, `upd_reduced.py`)

| Package | Result | Flash writes |
|---|---|---|
| Official over official | finished, MAIN and ND1 identical, IPL and PTBL not written | 59 |
| **Official over a modified MAIN and ND1, menu route** | finished, MAIN and ND1 official again | 59 |
| One byte of MAIN or ND1 changed, old SUM | -1 | 0 |
| MAIN byte changed, new SUM | finished | 59 |
| ND1 byte changed, new SUM, old word at 1FC | **-1, start of the installed ND1 wiped**, MAIN untouched | 1 |
| ND1 changed, new SUM and new word at 1FC | finished | 59 |
| VER = M1CN, M1INT, 3.1-cn, A123456789 | accepted | 59 |
| VER with 11 characters | pre-check -1 | 0 |
| Model C58Y1 in the MAIN header / in the ND1 header | pre-check -2 / accepted | 0 / 59 |
| PTBL changed | -4 | 0 |
| IPL code byte changed, new SUM | **accepted, IPL is written** | 60 |
| IPL marker broken | -1 after ND1 was written, then its start wiped | 2 |
| File 16 bytes short, 16 or 1 byte too long | -1 | 0 |
| MAIN 512 bytes shorter with new LENGTH and SUM | accepted: no fixed length is expected | 59 |
| MAIN + ND1, header list " ND1" | finished, IPL never touched | 59 |
| MAIN alone | finished, ND1 and IPL never touched | 58 |
| Four bodies but only ND1 in the header list | -1 | 0 |

**An official 3.2-cn package can be flashed over a modified one from the menu as long as the
menu works.** Nothing in the updater notices that the installed firmware was modified. [E] Community reports of a 3.2 to 3.1
downgrade fit the missing version compare. [2nd]


## 7. The start-up update path (works without menu and without ND1)

Function 203E4 (called from 25DB4 with the power-on event), before live view starts [E, `upd_startup.py`]:

```
206AC  [C1403A39] = FF -> 3 ; must be 3                          else 208F4 (normal start)
206C8  event {1, 0B or 8}: normal start with the power switch     else 208F4
206F4  card status F38F8() must be -2 = write-protected card      else 208F4
2070C  pre-check 11011C(0) = 1: \FIRMWARE\FIRMWARE.BIN present     else 208F4
20758  battery below 50: "BATTERY    LOW", endless loop 20828
20864  "FIRMWARE    UPDATE", "Please   DO   NOT   turn   off   camera", "... remove   SD card"
208AC  10FE64(0); -4: "PARTITION     ERR" loop 2084C; other error: "FIRM UP       ERR" loop 20858
208B8  success, restart through A5360(0)
```

| Case | Result [E] |
|---|---|
| Locked card, switch ON, official file | texts, finished, 59 writes |
| Card not locked, or unreadable | normal start, 0 writes |
| Started with PLAYBACK (event 0C) | normal start, 0 writes |
| Battery 49 / 50 | "BATTERY LOW" / finished |
| Damaged file with old SUM | "FIRM UP ERR", **0 writes** |
| File without LENGTH= | normal start, 0 writes |

- The texts use glyphs in .rodata (54E234 ... 5541C8), not ND1.
- [C1403A39] is a USB-related setting with default 3. No menu item was found that changes it. A normal camera very probably
  holds 3. [I]
- Status -2 comes from the card driver's write-protect result (-3 -> -14 -> -2). The M1's own menu has the text "SD card write
  protection" (ND1 string 10F, used at 147FCC and 17E240). That the lock switch is wired on the M1 is likely but **not proven**.
- Possible **dry run** on the real camera without a flash write: put a copy of the official file with one changed byte (old SUM) as
  `\FIRMWARE\FIRMWARE.BIN` on a locked card, battery at 50 % or more, switch on. Expected: "FIRMWARE UPDATE", then
  "FIRM UP ERR". Then remove the battery. It would prove that this path can be reached on this camera. [E only]

### 7.1 What runs before the decision at 206C4

Reset 2000 -> 5304 -> DBAC (NAND, IPL version 317210, charger/USB DFA0C, DD54, ND1 20BFC, event loop 2621C) -> A6C74 -> 203E4.
Everything on that way is needed to reach the rescue path.

- **2ADBD8 (configuration builder with gamma) runs at every start before the decision** (DC5C -> DD54 -> DD88 -> 2D1DF8). Do not
  patch or hook it.
- **3D8A08 (imaging context) can run there too** (342E4 -> 34154 -> 9A750 -> 3564FC -> 392324 -> 3D8D04), when the display
  geometry changed. Avoid it.
- Use **429704 (digital gain) with care**: see the second column of the table below.
- 3D7FA0, its seven callbacks, 3D613C, the curve providers, 81DA4, 889F8, 81F04, 355B38 and 3E5B6C-3E6C7C were not reached.

This was checked twice with different methods: function closure (`rescue_check.py`) and an instruction-level flow through .text
(`flow.py`, `flow_wide.py`). The flow follows fall-through, branches and direct calls; the wide pass also lets every switch jump reach
its whole function, which is more than the real code can do. As a control it had to find 19 functions that are known to run
there, and found all of them.

| Start of the search | Direct flow reaches | Wide pass reaches | Calls through pointers, not followed |
|---|---|---|---|
| first task DBAC up to the call 25DB4 of 203E4 | 3D8A08 | 3D8A08, 429704 | 103 |
| 203E4 with the update block, without the normal start 208F4 | 3D8A08 | 3D8A08 | 98 |
| menu update services | 3D8A08 | 3D8A08 | 99 |

81F04 and 3D7FA0 can be reached from the end of the updater (10FDD4, from 10FE20 on). That is after the flash is written and only if the
flag set by 110560 is not 1; both update routes set it. The remaining gap is the last column, plus messages to other tasks.

`tools/rescue_check.py VA:LEN ...` tells for any edit whether it touches the executed (USED), start-up (STARTUP), menu (MENU) or
statically reachable (REACHABLE) set. "free" is no proof: function pointers and messages to other tasks were not followed.

| Free | Not free |
|---|---|
| 81DA4, 889F8, 81F04, 355B38, 3D7FA0, 3D613C, 3D622C, 3D65F8, 3D6750, 3D6B28, 3D7560, 3D6F60, 3D7A5C, 3DD624 ... 3E419C, 3E5B6C-3E5D1C, 3E664C-3E6C7C, 41E7D4, 41EF2C, 4192FC, 15DB34, 15C5BC, 424D8, 45188, 153BA8, 155BB0, 160A50; .rodata 877386-8774E6, 877630-877E30, 877E30+800, 8786E8, 6B8A32, 6B8D01; .data C09E360C, C09E388C, C09C2B18 | 3D8A08 (REACHABLE), 429704 (the tool says free, the wide pass reaches it), 2ADBD8, 40A28, 52A523 (STARTUP), C09E1FA8 (STARTUP?, a loaded address lies just below), C09C3374 (REACHABLE?), 54C1E4-54C2BB, 54BAC8 (USED), 54E234-5541C8+ (font of the rescue texts), 5DE178, 189EFC, 178D2C (MENU), 0-17A3 (USED) |


## 8. Power cut, write errors, and the second try

Emulated with the real updater, then the real IPL on what was left in flash (`upd_power.py`):

| Event | Next start |
|---|---|
| Cut after ND1, before MAIN | old MAIN starts |
| Cut after the FF sectors, in the middle of MAIN, or with only the first block missing | "Decode Error!": **the camera does not start** |
| Write error or a wrongly stored bit anywhere in MAIN | detected, result -1, but the start of MAIN is already FF: **does not start** |

After such an error MAIN still runs from DRAM. What follows depends on the package.

**The second try.** 31700C ("is this buffer an IPL image?") keeps a flag in .bss, byte **C159CBB8**. It is set as soon as the IPL
record of a package has passed the test, and from then on the function returns 1 for **every** buffer (3171EC, 317030). The
pre-check (11023C) and the parser (10F990) ask it about the whole file. With the flag set, any package is taken for a raw IPL
image: state 3, and its first 20000 body bytes go to drive 64, the IPL block. [R, E, `upd_retry.py`]

| First try | Flag after it | Second try in the same session |
|---|---|---|
| Four-record package, write error in MAIN | 1 | "finished", but **the boot loader block now holds the start of MAIN** |
| Same, second try with a package without IPL record | 1 | same destruction |
| Four-record package with wrong SUM (nothing written) | 0 | works |
| Write error while ND1 is written | 0 | works |
| **MAIN + ND1 without IPL record**, write error in MAIN | 0 | **works, camera repaired** |

The low-level write 9E98 does not look at the data. This is a fault of the original firmware, so it also applies to the
official file.

What to do after a failure message in the menu:

1. Leave the battery in. As long as nobody cuts the power, the old MAIN runs from DRAM.
2. Package **without** IPL record: start the update again from the same page.
3. Package **with** IPL record: do not tap again. Switch off with the power switch (battery at 50 % or more, no other route), switch
   on, then flash again. The suspend keeps the old MAIN in DRAM and the restart clears the flag.

The whole sequence of step 3 was emulated with the failed block left erased, as a real NAND would leave it
(`rescue_by_suspend.py`: failed update, suspend function, IPL start without flash access, second update, cold start) [E]:

| Failed block (sector in FIRM) | Suspend | Second update | Cold start afterwards |
|---|---|---|---|
| 1000, 2000, 3600, or the first block | .text, .rodata, .data in DRAM intact | finished, boot loader intact | official MAIN |
| **3700 or 3800** (they hold the `.ROM.data` stream, FIRM+6EA800..707019) | **.data in DRAM is garbage, no error is reported** | not possible | does not start |

So step 3 is the only chance I see after such a failure, but it is not safe in every case: the suspend function reads
`.ROM.data` from the damaged flash and checks nothing. Below 50 % battery the camera really switches off and is lost. An earlier test
(`suspend_after_fail.py`) looked better for block 3700 only because it left the failed block intact. None of this was tried on a
camera; how the menu behaves between the failure and the switch-off is read, not emulated.

This is also the main argument for a package without IPL record: its second try needs neither the suspend nor the restart.

On the start-up route an error ends in an endless loop, so there is no second try. **Prefer the menu route while it works.**


## 9. Recovery when MAIN does not come up

### 9.1 Result

| Possibility | Finding |
|---|---|
| Second copy of MAIN | none. FIRM2 is not in the partition table [R, E] |
| SD or USB boot in the IPL | none. Only the NAND entry of the medium table is filled [R] |
| Fallback to BOOT for a damaged MAIN | none [E] |
| Key combination into BOOT | exists, content of BOOT unknown (9.2) |
| Mask ROM | not in the files. The four copies of the first stage suggest that it tries several pages [I]. Other boot modes: unknown |
| Repair in hardware | NAND programmer or test points: nothing about it in the material I had. I did not search the network [U] |

**So there is no known recovery.** Reports from the community, known here only second-hand, speak of cameras that
no longer turned on, and of none that was revived. [2nd]

### 9.2 Q + PLAYBACK with a fresh battery

23003834 chooses BOOT only if all of this holds [E]:

- [22000308] = 0 and [2200030C] without bit 19 = 100000 (bit 20: cold start, very probably "battery inserted")
- [22000314] & 6 = 2: power switch ON (bit 2 low), bit 1 inactive (an input of the charger/USB code, meaning inferred)
- [22000310] & 3 = 0: PLAYBACK (bit 1) and Q (bit 0) both pressed. Between the test of the cause and this test the IPL waits
  (23002E90 with 186A0 = 100000, probably microseconds), so the keys must stay pressed after the battery is in.

The key names come from the events 10050 and 10054 of the factory-page handler 178D2C, which the official PDF describes as
"Q + PLAYBACK". BOOT is then copied raw to address 0 and started, without any check. If the partition is erased, the camera
jumps into FF. What the factory put there is unknown, and no update package contains it. With a dead camera trying it costs
nothing. It is not a proven recovery.

### 9.3 When MAIN starts but something is broken

| Symptom | Likely cause | What still works |
|---|---|---|
| Wrong colours | wrong table values | everything; re-flash from the menu |
| Freeze when a look or live view starts | crash in patched code | remove the battery; start-up route of section 7 |
| No text, or "NO FONT" | byte sum of the language block | another language, start-up route (does not need ND1) |
| Nothing at all on power-on | stream not decodable, or crash before 206C4 | nothing known |

A crash looks like a freeze: the abort handlers (F530, F580, F5D0, F620, registered at DBB0) save the registers, call
1F2C8(FB..FE), which switches an output, probably an LED, and ends in the endless loop **1F3B8** without any text. [E] No watchdog was
found. Before the handlers are registered the vector code loops at 2910.


## 10. The compressed streams: what is proven safe

Token format: flag byte, lowest bit first, 1 = literal, 0 = match; slot = b0 | (b1 & F0) << 4, length = (b1 & F) + 3; ring of
4096 bytes, first byte goes to slot FEE.

| | text | rodata | data |
|---|---|---|---|
| Tokens / matches | 2119556 / 732823 | 3240392 / 479090 | 79802 / 26983 |
| Distances used | 3..4077 | 3..4077 | 3..4068 |
| Distance 1 or 2 | never | never | never |
| Literal written although a distance-1 / distance-2 match was possible | 204 / 138 | 875 / 1653 | 84 / 1062 |
| Literal written although a distance 3..4077 match was possible | 0 | 0 | 0 |
| Longest literal run / match run | 201 / 47 | 4636 / 1769 | 3083 / 1224 |
| End of stream | extra literal FF; unused flag bits (255, 4) | final flag byte FF (255, 0) | extra literal FF (255, 2) |
| Zero padding after it | 1780 | 140 | 2023 |

- The official encoder is greedy and **leaves out distances 1 and 2 on purpose**: at 4016 places it wrote literals although such a
  match was possible, and at no place did it miss a match of distance 3..4077. This looks like a rule for the hardware (a byte
  that was just written cannot be read back at once). [I]
- Overlapping matches (distance < length) are normal. 112 of the 120 possible pairs with distance 3..17 occur. Not seen: (5,17), (7,15), (9,16),
  (11,14), (11,15), (11,16), (13,15), (13,17).
- Matches whose source or target wraps from slot 4095 to 0 are normal. No match reads a slot that was never written.

**Why the community build failed [I]:** a generic encoder turns every run into distance-1 matches and may use distances up to 4096.
Both never occur in official streams. The second candidate is a changed stream length. Their "3.2 repack" is no counter-example, because
that tool does not know version 3.2 and copies the body unchanged. [2nd] A second report (another file put in place of the MAIN body, no
start afterwards) fits section 6.2, point 7: SUM is the only thing the camera checks.


## 11. Rules for the patch builder

| # | Rule | Reason |
|---|---|---|
| 1 | Leave the IPL and PTBL records byte-identical, or leave them out (rule 11) | a different IPL is really written; a different PTBL is refused with -4 |
| 2 | Never write `LOADADDRESS=` into a header, never offer an IPL image as firmware.bin | writes go to BOOT or to the IPL block |
| 3 | MAIN body length, bytes 0-1FFF (vectors, .itcm, .secinfo, .syscall), section offsets, compressed and unpacked sizes unchanged | the IPL and the suspend function take offsets and sizes from .secinfo and check nothing |
| 4 | Tokens: distance 3..4077, length 3..18, never distance 1, 2 or 4078..4096, no unwritten slot, overlapping pairs only from the 112 seen ones | the only proven envelope of a block without timeout |
| 5 | Every re-encoded window must give exactly the same number of output bytes, and the stream exactly the same number of input bytes | otherwise everything behind the window shifts |
| 6 | Best edit: change literal values only, no flags and no matches | the decoder sees the same token sequence and timing as in the official file |
| 7 | Keep the tail: extra literal FF or flag byte FF, unused flag bits, section tail words, zero padding | known-good end condition; the IPL reads beyond the stream end |
| 8 | .data edits: also run the stream through 323984 | second decoder, used at every normal switch-off |
| 9 | Recompute SUM of each changed record. Header stays 100 bytes, padded with spaces, same order of records, "C59Y1", VER at most 10 characters, exact file size | section 6.2 |
| 10 | ND1: same length. Recompute in this order: byte sum at block+3FC of each edited language block, word sum at 1FC, SUM in the header. Edit only the language blocks that need it | wrong 3FC: no text; wrong 1FC: update refused and the installed ND1 wiped; an untouched language stays usable |
| 11 | Consider the short package: MAIN + ND1 with the header list " ND1" (or MAIN alone if ND1 is unchanged) | the boot loader is never touched and a second try after a write error works. Emulated only; the four-record form is the one proven by official use |
| 12 | Do not touch code or tables that are needed before 206C4 or by the update path; run `rescue_check.py` on every edit. No hooks in 2ADBD8 and 3D8A08 | they decide whether a bad edit can still be undone |
| 13 | Never write to .text or .rodata at run time, keep new variables in memory that is cleared at start | the content survives the suspend |
| 14 | Do not patch the updater, the card and file functions, the battery functions, 54C1E4-54C2BB, 54BAC8, 54E234-5541C8+, or the flash tables in .data (C09B5874-C09B58D8, C09D929C-C09D9AFC) | the emulated update path reads them |
| 15 | Run `verify_fw.py` and `boot_check.py` on the finished file, compare the hash of the file on the card | a wrong file is refused at best |

Rules for flashing:

- Battery at 50 % or more (the PDF says more than 50 %), no interruption for the whole time.
- Prepare a card before the first flash: official file as `\FIRMWARE.BIN` and as `\FIRMWARE\FIRMWARE.BIN`.
- After a failure message follow section 8. Do not tap again with a four-record package.
- Test a new build with a cold start as well (battery out and in), because a normal switch-off keeps MAIN in memory.


## 12. Which segment is the least dangerous

| Rank | Place | If the stream is wrong | If the content is wrong |
|---|---|---|---|
| 1 | ND1 (raw) | no stream; the IPL never reads it | text missing or wrong; camera starts; both update routes work (the start-up route needs no ND1) |
| 2 | .rodata, tables of the imaging code without pointers | camera does not start | wrong picture; rescue possible |
| 3 | .data, tables of the imaging code | camera does not start, or fails after the first switch-off (second decoder) | wrong picture; a wrong pointer crashes; neighbouring words belong to the system |
| 4 | .text, functions used only by the imaging code | camera does not start | freeze when used; rescue through the start-up route |
| never | IPL, PTBL, 0-1FFF, everything not "free" in `rescue_check.py` | - | rescue path lost |

All three compressed segments share the first risk. It is the same for one changed byte and for a hundred, so it is governed by
rules 4 to 7 and not by the choice of the segment.


## 13. `tools/boot_check.py`: test of a finished package

`python tools/boot_check.py NEW.bin` (about 40 s, writes nothing) runs the camera's own code on the file: updater with the
official firmware installed, a simulated write error and second try, the IPL on the resulting flash, the roll-back to official 3.2-cn by the code **of the new firmware** (menu and
start-up route), the software decoder for .data, the ND1 loader for Chinese and English, and the rescue set for every changed
range. It accepts the four-record form, MAIN + ND1, and MAIN alone. (`verify_fw.py` expects four records.)

Tested with in-memory packages (`test_boot_check.py`): the official file, a .rodata, a .text and a .data edit made with `m1patch.py`, an
ND1 edit with correct sums and both short forms pass. A changed updater, ND1 without new sums, a distance-1 match, a changed .secinfo
tail word and a wrong record list are reported.

It cannot see limits of the hardware decoder beyond the official envelope, timing, or parallel tasks.


## 14. Open questions

1. Content of the BOOT partition, and what Q + PLAYBACK at battery insertion does on a real camera.
2. Behaviour of the mask ROM when the IPL block is bad.
3. Whether the M1 reports the lock switch of the card, and whether [C1403A39] is 3 on this camera. The dry run of section 7 would
   answer both without a flash write.
4. The true limits of the hardware decoder and the true reason of the community failure.
5. Meaning of the tail words of the sections.
6. Which parts of the imaging code other tasks or calls through function pointers may run before 206C4 (not followed, section 7.1).
7. Whether a start with PLAYBACK avoids the live-view code, so that the menu could be reached after a bad imaging edit.
8. Whether the old service key sequence for a flash dump (table 531AD8: up up down down left right left right set; 2FDD4 writes FLASH.BIN and
   NAND.BIN to the card) can be entered on the M1. A dump of the own flash would be useful but contains only parts of FIRM.
9. Whether the short package form, the second try and the rescue by switching off behave on the camera as in the emulator.


## 15. Scripts and logs

Run from the work directory with `PYTHONUTF8=1`. Output of the last run: `notes/tmp_boot/log/`.

| File | Purpose |
|---|---|
| `tools/ipl_listing.py` | listing of the IPL (`notes/tmp_boot/ipl_arm.lst`, `ipl_thumb.lst`) |
| `tools/iplemu.py` | second-stage IPL against an in-memory NAND; decoder modelled from its registers |
| `tools/updemu.py` | updater, block device layer and partition code of MAIN; only the flash driver, file functions, locks and messages are models |
| `tools/rescue_check.py` | is an edit outside the code and data needed for a re-flash? Data: `rescue_set.json`, made by `rescue_trace.py`, `startup_merge.py`, `menu_merge.py` |
| `tools/boot_check.py` | test of a finished package, section 13 |
| `notes/tmp_boot/ipl_cases.py` | damaged images, keys, partition table |
| `upd_official.py`, `upd_cases.py`, `upd_menu.py`, `upd_reduced.py`, `upd_startup.py` | update cases of sections 6 and 7 |
| `upd_power.py`, `upd_retry.py`, `rescue_by_suspend.py` | section 8 (`suspend_after_fail.py` is the older, too optimistic version of the last one) |
| `suspend_cond.py` | when a switch-off becomes a suspend |
| `nd1_check.py`, `nd1_lang.py`, `nd1_startup.py` | sums and start-up behaviour of ND1 |
| `envelope.py`, `tails.py`, `crcbrute.py` | stream statistics, stream ends, tail words |
| `poweron_codes.py`, `pmu_users.py`, `event_cmp.py` | power-on causes and keys |
| `flow.py`, `flow_wide.py` | which code can run before the rescue decision and in the update path (section 7.1) |

Limits of the emulation: no caches, interrupts or parallel tasks; the flash driver below AEB4 / BEEC / 9E98 and the card driver
are models; the wipe of ND1 (fill 218734) is a hardware function, the code asks for FF.

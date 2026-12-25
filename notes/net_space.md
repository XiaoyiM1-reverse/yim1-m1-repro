<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/net_space.md -->

# YI M1 Wi-Fi page: room for code and data, packing, file and memory functions, tool chain

Firmware 3.2-cn. Marks: **[E]** ran in the emulator or in a test here, **[R]** read in code or data, **[I]** inferred,
**[U]** not established. Addresses are hexadecimal, sizes decimal unless they start with 0x. Nothing was tried on a camera.
Scripts: `notes/tmp_net_space/` (list in section 9).


## 0. What to use

| Need | Use | State |
|---|---|---|
| Room for code, page text, pictures | **91B860 .. 9AFDE9 in .rodata, 607,626 bytes**: the main processor's own copy of the Wi-Fi chip firmware. No code that can run reads it (section 2). No visible change for the user | R, strong |
| Second choice | smaller template pictures: 134 KB from picture 5 alone, 660 KB from all nine at quality 75 (section 1) | E for size and format, U for the camera's JPEG decoder |
| Execute there? | yes, same memory region and same rights as .text (section 3) | E, R |
| Variables that must be 0 after power-on | **C14C21DC .. C14C325B, 4224 bytes of .bss** (section 6) | R |
| Large work buffer, not cleared | **C15D7BA0 .. C16D7B9F, 1 MB**, the unused `.heap` section | R |
| Read a file in pieces | F06D0 open, 1AC74 size, 1ACAC read, 1AC3C close (section 5) | E with a file model |
| Run something in the camera's file task | 26C8C(function, arguments, length) (section 5) | E, R |
| Packing | `bulk.py`: 3 to 5 s for 1 byte to 300 KB, exact length (section 4) | E |
| C compiler | zig 0.13 makes ARMv5TE code (section 7) | E |

**Do not touch 440C00 .. 527BFF.** It looks like a second, unused copy of the same Wi-Fi firmware (and I first took it for one), but
it is the program `@PDI` of the second processor, and that is the copy which really runs the Wi-Fi chip.


## 1. The nine template pictures

Table: entry k (1..9) at **6E68DC + 8*k = {pointer, size}**. The data are contiguous, 6E7250 .. 83303F, 1,359,344 bytes. [R]

| k | pointer | size word at | size | JPEG ends at | stored size at quality 75 (freed) | quality 60 (freed) | PSNR 75 / 60 |
|---|---|---|---|---|---|---|---|
| 1 | 6E7250 | 6E68E8 | 1F458 = 128088 | +1C684 | 67068 (61020) | 61020 (67068) | 39.6 / 37.7 dB |
| 2 | 7066A8 | 6E68F0 | 1FF84 = 130948 | +1C9D2 | 69308 (61640) | 62812 (68136) | 40.8 / 38.9 |
| 3 | 72662C | 6E68F8 | 22510 = 140560 | +1EB0A | 75092 (65468) | 67736 (72824) | 40.3 / 38.3 |
| 4 | 748B3C | 6E6900 | 2C124 = 180516 | +27FA2 | 86864 (93652) | 76600 (103916) | 37.3 / 35.6 |
| 5 | 774C60 | 6E6908 | 3A184 = 237956 | +37524 | **103468 (134488)** | 87144 (150812) | 33.6 / 31.8 |
| 6 | 7AEDE4 | 6E6910 | 21B24 = 138020 | +1DBD5 | 79052 (58968) | 72020 (66000) | 40.1 / 38.0 |
| 7 | 7D0908 | 6E6918 | 1B874 = 112756 | +18C8D | 59964 (52792) | 55248 (57508) | 41.8 / 39.7 |
| 8 | 7EC17C | 6E6920 | 24AA4 = 150180 | +22164 | 87388 (62792) | 76284 (73896) | 37.0 / 34.9 |
| 9 | 810C20 | 6E6928 | 22420 = 140320 | +1F21C | 70556 (69764) | 62636 (77684) | 40.4 / 38.7 |
| all | | | 1359344 | | 698760 (660584) | 621500 (737844) | |

- **The size in the table alone decides how much is written.** 162110 / 162118 load pointer and size, 16215C posts the job 29680, which
  calls 290D0(path, data, size): one open (mode 2), one write of exactly `size` bytes, close. With the entry changed to 12345 the
  write had length 12345. [E]
- **Readers:** only 16210C-162118. A scan of all literals, of addresses built from immediates and of all data words found no other
  pointer into the pictures; the other hits are numbers such as 800000 or 7A1200 (8,000,000). [R]
- The pictures are written only if a file name 00000001 ... 00000009 is missing in /XIAOYI/MASTER (compare of names at 16073C, no
  compare of size or content). A card keeps its old files. [R]
- Layout of each file: SOI, APP1 (26,628 bytes, EXIF with maker note and preview), DQT x2, DHT x4, SOF0 (640 x 480, 4:2:2, component
  ids 0 1 2), DRI 40, SOS, data, EOI, zero bytes, then at `(index of the byte D9 + 4) & ~3` the block `00 00 59 58`, u32 length 800,
  JSON text, and after it a second block `00 01 59 58` with the drawing. The camera searches backwards from the end of the file for this pattern (29368, 293D8). [R]
- `smaller.py` keeps everything except the two quantisation tables and the picture data; the trailer moves to the new aligned place.
  All re-encoded files decode with Pillow. Quality 75 looks the same as the original side by side (`pics/compare_5_8.png`, pictures
  5 and 8 are the most critical ones), quality 60 is still acceptable at 640 x 480. [E]
- Not established: whether the camera shows a re-encoded template. Risk is low because Huffman tables, subsampling and restart
  interval stay the same. [U]


## 2. A better place: the main processor's copy of the Wi-Fi chip firmware

.rodata contains the firmware images of the Broadcom Wi-Fi chip twice, 607,868 identical bytes (4904D4..524B4F = 91B798..9AFE13). [E]

| Copy | Belongs to | Used? |
|---|---|---|
| 490594 .. 524B25 | the program `@PDI` at 440C00..527BFF. 42EB90 copies E6E00 bytes from 440E00 to DFC90000 and starts the second processor. Its pointers are DFCDF794, DFD2AA0C, DFD73ABC = 490594, 4DB80C, 5248BC | **yes, never touch** |
| **91B858** (4B275 bytes, station image), **966AD0** (490AE, access point image), **9AFB80** (26A, settings text) | the Wi-Fi driver linked into the main program | **no** |

Why the second one is not used:

1. Wi-Fi calls of the main program go through 19 wrappers (42ECAC ... 42F7F8). They test [C15B61D0]: 1 means remote call to the second
   processor (42FF98). The word is written only by 42EC40, whose only caller 34F858 passes 1. The local alternatives
   42F8F0 ... 42F9F0 are stubs that return 0. [R]
2. The images are named only in the selector 43F34C (91B858 at 43F380 and 43F38C, 966AD0 at 43F3C0 and 43F3CC), in the settings
   function 43F404 (43F410), and in the data words C0A02E40 / C0A02E44, which no code loads. The selector returns these and no other
   addresses for all modes. [E, R]
3. 43F34C has one caller (438D2C), and every call chain into it starts at 4319BC, the body of a driver task. 4319BC occurs only in
   the task description near C0A02DB4. No code and no data word points to that description, and the only calls of "create task"
   (2EAC) from 427000 upwards are 4274A4, 427DB4, 42FBC0 and 42FCB8, which use other descriptions. The task cannot be started. [R]
4. `reach.py` follows branches, calls, switches, literals and every data word that could be a function pointer. Without the driver's own
   data as a starting point, 43F34C, 43F404, 43A618 and 438D2C are not reached. [E of the analysis]
5. The remaining constants from live code that fall into the range are numbers: 984C00 = 9,980,928 and 99C600 = 10,077,696 (pixel
   counts), 989680 = 10,000,000, 980088 and 96012C (screen coordinates). [R]
6. If this were wrong anyway, Wi-Fi would fail to start; power-on, menu and re-flash do not come near this code. The instruction-level
   flow from reset, from the first task, from the start-up update and from the menu update does not reach it either
   (`startup_path.py`). [E of the analysis]

Practical limits:

- `rescue_check.py` / `boot_check.py` report STARTUP for edits that include 989280..9896FF or 9AF780 upwards. That is a false alarm of their
  coarse test (10,000,000 is a number; 9AFB80 is loaded by dead code). Staying in **91B860 .. 98927F (449,056 bytes)** avoids it.
- The bytes just before 91B858 (91B774, 91B780, 91B78C, 91ACE4 ...) are read by code that may run. Do not start lower. [R]

Other unused areas, much smaller:

| Area | Bytes | Proof |
|---|---|---|
| 6C005C .. 6C2479, sample picture of the fourth look **in our film build only** (its table entry 6B926C points elsewhere there) | 9,246 | only pointer was 6B926C; 8C793C and 8DB8CC are ramp tables [R] |
| .text 43AB48 .. 43D387, 4366BC .. 438373, 433AB8 .. 434EA7 (driver code of point 3) | 10,304 / 7,352 / 5,104 | `reach.py`; together 58 KB in 21 stretches >= 1 KB, list at the end of `island.txt` [R] |


## 3. Can the CPU execute code in .rodata? Yes.

- The core has a **protection unit, no MMU** (ARM946E-S type: CP15 c6 holds base and size of regions, c5 opcode 2/3 the rights). There are no
  page tables. [R]
- 24C8 and 2420 were run in the emulator; the CP15 registers afterwards [E]:

| Region | Range | Data | Instruction fetch | Cached |
|---|---|---|---|---|
| 0 | 0 .. FFFFFFFF | read/write | allowed | no |
| **1** | **0 .. 0FFFFFFF** | **read only** | **allowed** | data and instructions |
| 2, 3 | 40000000 .. BFFFFFFF | read/write | allowed | no |
| 4 | C0000000 .. FFFFFFFF | read/write | allowed | data and instructions |
| 5 | 0 .. FFF | read only | allowed | no |

  Rights word 633363 for data and for instructions, cacheable 12, write buffer 12, control register 51005.
- .text (2000), .rodata (43F800 .. 9AFE17) and all places of this report lie in region 1, so they have the same rights. All CP15 writes of
  the program were listed; c5 and c6 are written only in 2420 and 27C0, both during start-up. [R]
- Loading: the boot loader unpacks .text and .rodata with the same block and the same function (230039C0); the start code of MAIN
  invalidates both caches at 24B4 / 24B8 after switching them on. Nothing distinguishes the two sections. [R]
- Consequences: `bl` reaches the area from .text (range 32 MB). **A write to 0..0FFFFFFF raises a data abort**, so written data must
  go to C0000000 upwards. The same RAM is visible at 0, 40000000 (uncached) and C0000000 (cached).
- Not proven: nobody has yet run code from .rodata on the real camera. A first build with one harmless small function there,
  called when a menu page is drawn, would settle it. [U]


## 4. Packing

`m1patch.py`, one block of text in picture 5 [E]:

| Bytes | 1000 | 4000 | 16000 | 30000 | 60000 |
|---|---|---|---|---|---|
| Time | 8.2 s | 9.0 s | 13.8 s | 18.8 s | 37.5 s |
| Unrelated official stretches it has to re-encode for the balance | 2 | 9 | 29 | 50 | 102 |

It works, but it always compresses the block as well as possible and must then lose or find thousands of bits around it.

`notes/tmp_net_space/bulk.py` turns this round: the block has to cost exactly as many bits as the official tokens of the same stretch.
It writes literals as long as it is below the official consumption and takes a match when it is above, so the read position follows
the official stream. A short stretch is then solved exactly. Nothing outside the block changes, except matches up to 4095 bytes
behind it that read changed bytes.

    import bulk; from bulk import mc, mp                      # needs tools/ next to notes/, see the first lines
    st = mp.Stream("rodata", fw.stream("rodata"))
    blob, report, filler = bulk.fit(st, 0x91B860 - st.va, 0x9AFDEA - st.va, data)   # data stays at 0x91B860
    st = mp.Stream("rodata", blob)
    blob, report = mp.patch(st, [(va - st.va, bytes), ...])                          # small edits afterwards

`bulk.replace(st, [(raw offset, bytes), ...])` is the version without automatic filler. Both raise `PatchError` if it does not fit.

| Test (all checked with a separately written ring-buffer decoder) [E] | Time | Filler | Longest literal run | Read position against official |
|---|---|---|---|---|
| 40 KB of ARM code at 91B858 | 3.0 s | 0 | 4636 | -139 .. +2753 bytes |
| 60 KB HTML/JavaScript | 2.7 s | 0 | 4636 | -120 .. +870 |
| 40 KB code + 60 KB text | 2.9 s | 0 | 4636 | -162 .. +2622 |
| 300 KB text | 3.5 s | 0 | 4636 | -301 .. +908 |
| 60 KB JPEG data | 4.5 s | 26158 | 4636 | -147 .. +16173 |
| 60 KB deflated text | 4.7 s | 26320 | **12199** | -167 .. +16274 |
| 60 KB / 150 KB text in picture 5 | 2.8 s | 0 | 4636 | -28 .. +2 |

- Same length, same tail, distances 3..4077, no unwritten slot, near pairs only from the official set, last input byte 3EEF73 as in
  the official stream. 4636 is the longest literal run of the official stream.
- Budget: the official stream spends 0.77 bytes per raw byte in the free area (0.86 in the first 128 KB). Text and code are below that. Data that do not
  compress need about 45 % filler behind them, `fit` adds it.
- **Store the web page as plain text, not gzipped.** There is room enough, and gzipped data give literal runs and a read position outside the
  official range. I see no reason why that should hurt, but it is not covered by official use. [I]
- Complete test file (100 KB in the free area, picture 5 at quality 75, 134 KB of text behind it, new table size):
  `boot_check.py` says RESULT OK, 0 failed; the boot loader code unpacks all sections correctly, menu and start-up roll-back work. [E]
  The file held nonsense text and must not be flashed; `make_test_fw.py` builds it again, the log is `out/boot_check.txt`.


## 5. Files on the card, and the camera's file task

Clean functions, own handle, no global "current file" (all follow the usual convention: r0-r3 arguments, r0 result) [E with a model of
the FAT layer, R]:

| Function | Call | Result |
|---|---|---|
| **F06D0** open | r0 = u32 *h, r1 = path, r2 = mode (0 read, 2 create/write) | 0 = ok, else an error status |
| **1AC74** size | r0 = h | bytes, 0 on error |
| **1ACAC** read | r0 = h, r1 = buffer, r2 = length | 0 = ok, FFFFFFFF = error; **h[3] = bytes delivered**, h[1], h[2] = new position. A read at the end gives h[3] = 0 or less than asked |
| **1AC3C** close | r0 = h | 0 = ok, FFFFFFFF = error |
| F0724 write | r0 = handle value h[0], r1 = data, r2 = length | (as used by 290D0) |
| 290D0 write a whole file | r0 = path, r1 = data, r2 = length. A `/` in the path is changed to `\` in place, so a path with `/` must be in RAM; a constant with `\` is fine | creates the folder if needed |
| 1AA70 exists | r0 = folder (`\MISC`) or 0 for the root, r1 = name, r2 = 0, r3 = 0 | 1 = yes, 0 = no [E] |

- **h must be 16 bytes (4 words), set to 0 before the open.**
- Path for F06D0: absolute with backslashes, upper case, `\DCIM\100YIM1\YI000001.JPG`. It decides by the first characters: `\` = absolute path,
  second character `:` = with drive letter, ninth character `.` = 8.3 name in the current folder (EF8C8). [R]
- Below these calls the FAT layer (3148D0 open, 3155E8 size, 314FF4 read, 31535C write, 314C30 close) takes the semaphore
  [C140E35C] with 198ECC and gives it back with 198D44. So any task may call them, but they can block: not from interrupts, and not from a
  task that must not wait. [R] There is a seek, 315430 (through EF710 only for the "current file" C1409884); the read above simply continues at
  its own position. [R]
- The official users are jobs of the camera's file task. They call 2B768(0) (card check) before the first open. [R]

**Running a function in the file task: 26C8C(r0 = function, r1 = arguments, r2 = length)**, length at most 200 (hex, not checked; more would
overwrite the function pointer). The arguments are copied; the worker 26A64 calls function(r0 = pointer to the copy). Returns 0 = posted, 3 = no function. Stack of that
task 5400 = 21,504 bytes, priority 13 (hex). [E for the message, R for the worker]


## 6. Memory

**Heap** (T-Kernel system memory C16D7BA0..C181209F, 1,287,424 bytes, also used for all task stacks and queues) [E]:

| Function | Call |
|---|---|
| **4478** allocate | r0 = bytes -> address aligned to 8, or 0 |
| **4514** free | r0 = address |

Both protect themselves by switching interrupts off, so they can be used from any task. Official callers are only the kernel's own create/delete
functions (2F14, 195EB4, 197C24, 1983D4). How much is free at run time is not known. [U] I would not use it; the areas below are simpler.

**Unused RAM**

| Range | Size | Cleared at start? | Proof |
|---|---|---|---|
| **C14C21DC .. C14C325B** | 4224 | **yes** (.bss, 2038-206C) | one array of the dead driver task; only users 433AF4 and 433B58 (`ram.py`). The whole stretch C14C1B9C..C14C3AAF (7,956 bytes) has only such users [R] |
| C15BC1F4 | 4 | yes | only user 43F358, dead [R] |
| **C15D7BA0 .. C16D7B9F** | 1,048,576 | no | section `.heap` of the linker list; no literal, no computed address, no pointer in any view of the RAM (0, 40000000, 80000000, C0000000, shifted by 2) [R] |
| C1B32900 .. C1BFFFFF | 841,472 | no | gap between the stacks and `.log_save`, no section, no reference [R]. The part below it (C181A0A0 ..) is overwritten by the switch-off function 323A50, otherwise free |

Rules: keep flags that decide "our page is active" in the cleared range; a switch-off is normally a suspend, so uncleared RAM keeps old
values. Fix one list of variables for all parts of the patch, so that two authors do not take the same words.


## 7. Tool chain

| Found | Use |
|---|---|
| **zig 0.13.0** (Python package ziglang) | contains clang and a linker with all ARM targets. `zig cc -target arm-freestanding-eabi -mcpu=arm946e_s -marm` gives ARMv5TE. Compile time 0.2 s. [E] |

- `tools/cc.py` uses this zig, keeps its caches in our own folder and checks every instruction. I tested it with
  `cdemo/demo.c`: C code linked at **91B860**, variables at C14C21DC, opens a file with F06D0, reads 100,000 bytes in pieces of 1024 with 1ACAC, sums them,
  closes. Result and byte count right, static counter works, 260 bytes of code. [E]
- C to camera needs only: flags as in cc.py, one linker line for the base, firmware functions as `name = address`, `.bss` at the RAM address
  above, no written `.data`, no library (the compiler may ask for memcpy, memset, __aeabi_uidiv: supply them in C).
- Fallback without zig: class `Asm` in `tools/film_code.py`. One method per instruction form (mov, movr, add, addr, subs, cmp, ldr, str, ldrb,
  ldrb_p = post-increment, ldrsb_p, stmia_w, b, bl, adr, bx_lr, data, fill); labels by name; `finish()` resolves branches and forward `adr`.
  Missing: push/pop, literal pools, halfword access, shifts by register, logic operations. `tools/asm.py` (also new) is a full text assembler and
  the better fallback.


## 8. Risks and open points

1. Section 2 is a static proof. A test that Wi-Fi still starts belongs into the first flash of a build that uses the area. If the claim were wrong,
   Wi-Fi would not come up; the camera would still start and could be re-flashed.
2. Code in .rodata has not run on a real camera yet (section 3).
3. The real decompression block has only seen our small edits so far. Large blocks stay inside the same token rules and close to the
   official read position, but they are new territory: one build with only filler or text in the area would isolate this.
4. Error numbers of F06D0 (anything but 0) were not decoded.
5. The FAT layer itself was a model in the tests; open, size, read and close were checked for argument order and result handling only.
6. The camera's decoder for re-encoded template pictures is untested.


## 9. Scripts (run from the work directory with PYTHONUTF8=1)

| File in notes/tmp_net_space/ | Purpose |
|---|---|
| `bulk.py`, `test_bulk.py`, `test_bulk2.py`, `make_test_fw.py`, `time_m1patch.py/.txt` | section 4. `out/boot_check.txt` = result for the test file |
| `smaller.py [quality ...]` | section 1, writes `pics/` |
| `emu_template.py`, `adr_scan.py`, `spanstat.py` | who writes how much, address scan, token statistics |
| `reach.py`, `island.py/.txt`, `whychain.py`, `driver_dead.py`, `startup_path.py` | section 2 |
| `emu_mpu.py` | section 3 |
| `emu_file.py`, `emu_heap.py`, `cdemo/` | sections 5 to 7 |
| `ram.py`, `regions.py`, `refs.py` | section 6 and reference maps |
| `find_cc.py/.txt` | compiler search |

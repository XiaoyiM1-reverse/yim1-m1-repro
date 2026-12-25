<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/pb_card.md -->

# Playback speed: card interface and file system (firmware 3.2-cn, C59Y1)

Offline work only: listing, plus emulation of the firmware's own code. No camera, no real card, nothing flashed.
Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
[E] for the file system: the firmware's exFAT/FAT32 code on a synthetic card shaped like a used one; only the SD driver entry points were
replaced. [E] for the bus: the firmware's SD driver against a **model** of a standard SD host and a UHS-I card.

## 0. Short answers

1. **Nothing in the card driver or the file system should be changed.** Both are already efficient. The time is lost one level up: every
   picture is read completely (9.5 MB) where 208 KB would do.
2. Bus, as shipped: with a UHS-I card and a host that reports UHS-I it ends in **SDR50: 100 MHz, 4 bit, 1.8 V, 50 MB/s raw**. Otherwise high
   speed: 50 MHz, 4 bit, 3.3 V, 25 MB/s raw. [E on the model] What the real chip reports is **[U]**, so the real mode is [U] too.
3. The boot code caps the bus at SDR50 on purpose (0xDC08-0xDC18 passes the value 50). Without that call the driver picks SDR104. [E]
4. One file read = **one card command per contiguous piece**, any length, straight into the caller's buffer, by DMA. No fixed waits. [E]
5. Showing one M1 picture: 82 card commands, 18632 sectors. The 208 KB picture at the end: 3 commands, 416 sectors. [E]
6. After two transfer errors the driver silently halves the bus speed until the card is re-inserted or the camera restarts. [E]
7. Only optional patch worth a word: read in 512 KB instead of 128 KB pieces (section 4). Small gain, read path only.

## 1. SD card interface

Standard SD host controller (SDHCI register layout) at 0x21A00000, port number 0xB. Driver 0x2329BC-0x23F134, state block 0xC1594C7C.

### Modes [R, E]
| Step | Where | What |
|---|---|---|
| Card start | 0x23296C(0xB) -> 0x23A7B8 | CMD0, CMD8, ACMD41, ... 10 ms + 2 ms fixed waits |
| Ask for 1.8 V | 0x23E310 | sets the UHS request only if [0x21A00044] & 7 is not 0 (host reports SDR50/SDR104/DDR50) |
| 1.8 V switch | 0x23A9C0-0x23ABE4, 0x2347E4 | CMD11, pads to 1.8 V. If it fails: back to 3.3 V |
| 4 bit | 0x23D1E4 (ACMD6), 0x23DF2C | always when the card allows it |
| UHS mode | 0x23B2F0-0x23B740 | walks the list 0xC09D9371 (5 bytes, 3 = SDR104, 2 = SDR50, 1 = SDR25, 0 = SDR12), CMD6 |
| High speed | 0x23B184-0x23B25C | CMD6 arguments 0x00FFFFF1 / 0x80FFFFF1, for cards without UHS |
| Clock | 0x233A98(0xB, MHz) | base clock 200 / 100 / 50 / 24 MHz, selected in 0x30000A30 (0 / 0x20 / 0x60 / 0xF0) |

### The cap at SDR50
```
DC08 E3A00032 mov r0,#0x32      DC10 E2801E17 add r1,r0,#0x170   ; code 0x1A2
DC0C E58D0000 str r0,[sp]       DC14 E3A0000B mov r0,#0xB        ; r2 = &50, r3 = &error
DC18 EB0C119C bl 0x312290       -> 0x236664 -> 0x23EF00: list 3,2,1,0,0 becomes 2,2,1,0,0  [E, t5_boot50.py]
```
| Simulated start-up (`t6_sdhost.py`) [E] | Result |
|---|---|
| Host reports UHS-I, UHS-I card, as shipped | SDR50, 100 MHz, 4 bit, 1.8 V |
| Same, call at 0xDC18 left out | SDR104, 200 MHz |
| Old high-speed card, or host reports no UHS-I | high speed, 50 MHz, 4 bit, 3.3 V |

### One sector read, 0x2329BC(r0 = 0xB, r1 = sector, r2 = count, r3 = buffer) -> 1 = good [E, `t7_reads.py`]
- CMD13, CMD17 or CMD18 with automatic stop, CMD13. About 3300 instructions, **no fixed delay**. More than 32768 sectors: split.
- Data: external DMA in blocks of 512 KB. The task sleeps on an event flag that the DMA interrupt sets (0x233FBC). [R]
- Commands are waited for by polling the status register in a loop (0x239AAC); 5 polls per read in the model. [R, E]

### Errors [E, `t11_crc.py`]
- A CRC error restarts the card (about 37 commands, 23 ms of fixed waits), repeats the read and moves one step down the mode list.
  As shipped: first error stays at SDR50, **second error -> SDR25, 50 MHz**. The read itself still succeeds.
- The step-down (index 0xC1594C70) survives a new card start. Only the card-detect handler 0x2371B8(0,1) or a power-on clears it.
  (Power-on clears .bss, also after the usual suspend; see boot_safety.md section 5.) [E, R]

## 2. File system

Own exFAT/FAT32 code at 0x3EB000-0x3F9FFF. API with drive 0xB = SD card (0x16 is **not** the card):

| Address | Function | Arguments |
|---|---|---|
| 0xF02CC / 0x314288 | card check + mount / mount | drive |
| 0xF011C | open a listed picture | r0 = 20-byte list entry, r1 = 0 read -> 0 good, handle in 0xC1409884 |
| 0xF1084 / 0xF2000 / 0xF0190 | seek / read / close | offset low, high / buffer, length / date pointer. 1 = good (close: 0) |
| 0x3148D0, 0x314C30, 0x314FF4, 0x31535C, 0x3155B8, 0x3155DC, 0x3155E8 | open, close, read, write, seek, tell, size | |
| 0x315BE4 / 0x315E8C, 0x315FC0 / 0x3160DC | change folder / list files / list folders | |
| 0x313850 / 0x3138A8 | sectors read / write below the file system | device, sector, count, buffer |

### Caches [E]
| For | Buffers | Size of one |
|---|---|---|
| FAT and allocation bitmap | 16 (exFAT and FAT32) | 1 sector |
| Folders | 4 | 4 sectors (2 KB) |
| File data, only for unaligned ends and small reads | 1 | 16 sectors (8 KB) |

Large reads bypass the caches. A parser that jumps between two 8 KB blocks costs one command per jump.

### Counts [E]
| Action | Commands | Sectors |
|---|---|---|
| Open a picture written by the camera (exFAT, contiguous flag) | 1 | 4 |
| Open a picture with a FAT chain | 1-4 | 4-7 |
| Read 208 KB at an unaligned offset near the end | 3 | 416 |
| Read 9.5 MB in 128 KB pieces / 512 KB / one call | 74 / 20 / 2 | 18672 |
| Whole picture job incl. header (sibling script `tmp_pb_show/cardjob.py`) | 82 | 18632 |
| List a folder with 1182 / 981 / 310 files, exFAT | 57 / 47 / 16 | 225 / 185 / 61 |
| Same on FAT32 | 21 / 17 / 6 | 78 / 65 / 21 |
| Mount 64 GB exFAT, 128 KB clusters | 137 | 140 |
| Mount 64 GB exFAT, 32 KB clusters | 494 | 497 |
| Mount 32 GB FAT32, 32 KB clusters (reads the whole FAT) | 135 | 7623 |

- No directory search per open: the RAM list holds the position, so an open reads 2 KB at the right place.
- The playback job opens each file twice (once for the header, once to load). [E, sibling script]
- **NoFatChain is used both ways.** Set: no FAT access at all. Not set: the chain is walked once at open and contiguous runs are merged,
  so a contiguous file with a chain reads just as fast. The camera writes its own files with the flag set (0x03). [E, `t10_write.py`]
- Fragments cost one command each and nothing else.
- The hidden `._` files are skipped, their entries are still read: 167 files = 16 KB = 8 of the 57 commands. [I from the counts]

## 3. How long does it take?

time = commands x t_cmd + bytes / rate. **Assumptions, not measured:** t_cmd = 0.3 ms (card answer time, 0.1-1 ms is realistic), rate = 90 % of
raw. To check: time one file read on the camera with 0x196704 (1 ms clock).

| | SDR50 | High speed |
|---|---|---|
| 208 KB at the end of the file | 6 ms | 10 ms |
| Whole 9.5 MB picture, as shipped | 240 ms | 450 ms |
| Same with 512 KB pieces | 220 ms | 430 ms |
| Folder with 1182 entries (plus 3.9 million instructions) | 20 ms | 22 ms |

Real limit: for small reads the answer time of the card, for whole pictures the bus and the card together. Decoding 20 megapixels, scaling
and the slide come on top (pb_show.md, pb_wait.md). **Reading 208 KB instead of 9.5 MB saves far more than any change to the bus.** [I]

## 4. Patches

| Idea | Word | Gain | Verdict |
|---|---|---|---|
| Card driver, file system, bigger folder buffers | - | about 10 ms per big folder [I] | **leave alone** |
| 512 KB pieces for whole pictures | 0x5B7C4: 03A01802 -> **03A01702** (moveq r1,#0x80000) | 74 -> 20 commands, about 10-30 ms of 240-450 ms [E counts, I time] | optional |
| Lift the cap to SDR104 | 0xDC18: EB0C119C -> E1A00000 | at most half of the transfer time, only if chip, board and card can do it | **do not do it** |

**512 KB pieces.** 0x5B7B4(r0 = length) returns the piece size, one caller (0xF9208 in the loader 0xF91F4). It already returns 512 KB when byte
0xC14C7D4B is set, and official code sets that byte right before the same loader (0x775A4 -> 0x775C4). So the size is an official one. Read path only.
Side effect: the key check after each piece (0x13D9C) comes every 512 KB, 12-23 ms apart. It is pointless if pictures are shown from the 208 KB copy.

**SDR104.** The same bus writes the pictures. The maker set the limit deliberately and nothing shows that 200 MHz was tested on this
board. CRC checks and the step-down would catch most errors, but a stall during a burst could cost a shot.

## 5. Card advice (no firmware needed)

1. **A UHS-I card is enough** (mark "I", U1, U3 or V30). Reading faster than 50 MB/s, UHS-II and "A2" bring nothing here. [R for the cap, I]
2. A card **without** the UHS-I mark is read at half the speed at best. [E on the model]
3. Keep other cameras' pictures off this card. That is the biggest thing the user can do: the file list is rebuilt from every camera folder
   when playback opens (pb_list.md).
4. Format in the camera **after copying everything off** - it deletes all pictures. The camera's formatter makes exFAT with 128 KB clusters on
   64 and 128 GB, 256 KB on 256 GB, FAT32 with 32 KB up to 32 GB [E, `t14_format.py`]. A card that already has 128 KB gains nothing, so formatting alone does
   not make reading faster. It helps by removing the foreign folders.
5. Do not choose smaller clusters on a computer. A 32 GB FAT32 card is slower to mount than a 64 GB exFAT card (7623 against 140 sectors).
6. If playback suddenly became slower: switch off, take the card out, clean the contacts, put it back. This also undoes a step-down.

## 6. Not established

- The capability words of the real host (0x21A00040, 0x21A00044) and therefore SDR50 or high speed. A test build could show: card type
  0xC1594C7C (2 = 3.3 V, 7 = UHS), mode 0xC1594CB4, high-speed flag 0xC1594CE5, step-down index 0xC1594C70, clock select 0x30000A30 & 0xF1.
- The model assumes that the base clock field of the capability word follows 0x300A3000 and that the card reports its new speed after CMD6.
- All times. CPU clock. Whether a card is UHS-I.

## 7. Notes for the other parts

- RTOS: delay 0x1967EC(ms), wait flag 0x1959B4, set 0x1957EC, clear 0x195908, semaphore wait 0x198ECC / signal 0x198D44, time 0x196704. Full list: pb_wait.md.
- **Emulator artefact:** the key check 0x13D9C after each piece costs 131339 instructions when the event queue is not modelled, but 573 with the
  answer "no event" (0x109E70 fills byte 5 with 0xFF). The "9.5 million instructions per picture" in cardjob.py are almost all this loop. [E]
- The key check asks another task of the same CPU (0x2F5AF4 -> 0x2F6A30) and is answered at once, not by the 2 ms cyclic handler. [R]

## 8. Scripts (from the work directory, PYTHONUTF8=1), all in notes/tmp_pb_card/

`vdisk.py` synthetic card, `fsemu.py` file system harness, `t2_mount.py`, `t3_dir.py`, `t4_file.py`, `t8_cache.py`, `t9_small.py`, `t10_write.py`,
`t12_mount.py`, `t13_loader.py` (piece sizes), `t14_format.py`; `t6_sdhost.py` host and card model, `t5_boot50.py`, `t7_reads.py`, `t11_crc.py`; `f.py` prints functions.

<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/pb_list.md -->

# Playback: the file list (firmware 3.2-cn, C59Y1)

Offline work only: listing, plus the firmware's own list, exFAT and GUI code run in the emulator on synthetic cards. No camera, no real card,
nothing flashed. Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
"Example card" = synthetic 64 GB exFAT card with the folders of several cameras (`exfat_img.py`, now sim/vdisk.py).

## 0. Short answers

1. **The list is not why paging is slow.** Going to the next or previous picture never scans the card. It costs one 2 KB read to open the file
   (no search from the start of the folder, no quadratic cost). Only a change of folder reads that folder's list again. [E]
2. **Entering playback scans the whole card every time**, although a correct list is already in memory. The GUI asks "how many pictures"
   (0x15F154); the answer is not looked up but made by a complete new scan: 0x76480 `bl 0xF36A8` with r0 = 0. [E]
3. Example card: 123 reads of 2 KB (246 KB) and 8.9 million instructions per scan. A card with only the 310 M1 pictures: 18 reads the first
   time, 0 when repeated. [E] Estimated 0.1 to 0.2 s per scan [I]; the picture itself costs far more (pb_show.md).
4. Deleting one picture runs **three** full scans: one in the delete job, two more in the GUI afterwards. [E]
5. All folders of the form ###XXXXX are used, from every camera. Order: folder number, then file number. The newest M1 picture is the last one,
   because 603 is the highest number. The `._` files never appear. [E]
6. **Patch P1, one word:** 0x7647C E3A00000 -> **E2670001**. The count then refreshes only the last folder, where new pictures go. Entering
   playback: 123 reads -> 1 to 19. After a delete: 246 reads -> 1. The list in memory is bit for bit the same as before. [E]
7. Leaving out the folders of other cameras in firmware is possible (7 words) but brings no extra speed once P1 is in, and has a trap (section 6).

## 1. From the PLAYBACK key to "which picture"

| # | Step | Addresses |
|---|---|---|
| 1 | Live view page gets the key, remembers page 0xA00, asks the worker to stop live view | 0x12FC4C, 0x15EDE8 -> job 0x7D538 [R] |
| 2 | Callback posts event 2, page 0xA00 is opened | 0x15ED9C, 0x132CC8, 0x14930C [R] |
| 3 | Enter function of the page (object 0xC09CC7F0, pointer at +0x440) | **0x1845A0** [E] |
| 4 | Number of pictures = **full scan**, the GUI waits (limit 5000 ms) | 0x18463C -> 0x15F154 -> 0x7577C -> job **0x76410** -> 0xF36A8(0) [E] |
| 5 | Choose the index, rule below | 0x184670-0x1846D4 [E] |
| 6 | Kind of file: go to its folder, open it, read the header | 0x15F174 -> 0x757D8 -> job 0x76598 -> 0x764D4 -> 0x75F78 [E] |
| 7 | Draw, load the picture | 0x184700, job 0x79764 (pb_show.md) |

Rule for the index (PBUI+0x1B4, PBUI = 0xC144B784) [E, `t_first.py`]:
- new picture since the last visit (flag 0xC09C1C54+0x11, set by 0x14E580(1)): last entry = newest;
- otherwise: the picture that was on the screen last time;
- **first visit after power-on: entry 0**, i.e. the first picture of the lowest folder. Reason: the word 0xC1449E7C (index handed over by the
  video page) is 0 after power-on, 0 counts as valid, and 0x184680 then skips the "newest" rule. [E with cleared RAM; on the camera **[I]**,
  please check: switch on, take no picture, press PLAYBACK.] On the example card this would be a picture from 100CAM_A.
  The automatic review after a shot uses the same page and would clear the word earlier, so it may only show without a shot. [I]

## 2. The scan

**0xF36A8(r0 = mode)** -> r0 = 0 good, bit 0 = more than 128 folders in the root, bit 4 = more than 900 folders in DCIM (then the count is 0).

| Mode | Meaning | Used by |
|---|---|---|
| 0 | every folder | most callers: mount, delete, playback count, network |
| 1 | **only the last folder**, other counts are kept | official code when a new file is created (0x13E10, 0x2BEF4, 0x2BFD0, 0x80B28 ...) and at the end of the mount |
| 2 | last folder counts 0 (freshly created) | new folder, 0x33524 |

| Step | Function | Rule |
|---|---|---|
| Folders | 0xF32E4 | root (first 128 folders) must contain DCIM; then up to 900 folders in DCIM |
| Folder name | 0xF220C(r0 = name) -> 1/0 | digit 1-9, two digits, five characters 0-9 A-Z a-z _ |
| Sort | 0xF2AB0, 0xF2B54 | by number. **Two or more folders with the same number: all of them are dropped** from the list, their number still counts for new folders [E] |
| One folder | 0xF243C (enter), 0xF28CC -> 0xF26B0 | up to 20000 names |
| File name | 0x3F6328, 0xF2644(r0 = name) | at most 12 characters (8.3), four characters 0-9 A-Z a-z _, then number 0001-9999 |
| Extension | 0xF0E00(r0 = ext), 0x2DB44 | shown: JPG, MP4, RAW, DNG. TIF and WAV only count for the numbering. All others are ignored |
| Same number twice | 0x2DB44 | JPG + RAW/DNG = one entry. **Two JPG with the same number: both are dropped** [E] |

It reads folder entries only and opens no picture. [E] Accepted and refused names were run through the firmware: `t_names.py`.

Only **one folder at a time** is held as a list; for the others just a count:

| Address | Content |
|---|---|
| 0xC1409408 / 0xC1409418 / 0xC1409414 | pictures in total / folders / DCF folders |
| 0xC14C3AC4[] , 0xC14C41CC[] | 16 bit per folder: number of pictures, position in DCIM |
| 0xC14093EC / 0xC14093E8 / 0xC14093C4 | current folder / picture inside it / picture overall |
| 0x42B7F400 | names of the current folder, 20 bytes each (8.3 name, attribute, position on the card) |
| 0x42CE7000 (pointer 0xC09B0498) | order table: picture in folder -> entry |
| 0xC1409404 / 0xC14093AC | highest file number in the current folder / highest folder number: **the source of new file names** |

Index to file: 0xF6D2C(r0 = index) then 0xF6DF0(). The second calls 0xF29CC(r0 = folder) only if the folder changes.

## 3. When does it run?

| Event | Scan | Mark |
|---|---|---|
| Card inserted, power-on, everything that mounts the card again (0x2B768, 0xF38F8) | full (0xDD010), then last folder | R |
| **Every visit to playback** | full | E |
| Next / previous picture | none | E |
| Picture taken | last folder before (0x13E10), current folder after saving (0x95958, 0x9595C) | R, E for these functions |
| **Delete one picture** | full in the job (0xF4458), **full twice** in the GUI (0x18429C, 0x184020) | E |
| Phone asks for the file list | full, with a picture/video filter if wanted (0xDCF34) | R |
| After USB | the card is mounted again, so full | I |

There is a cache below: if the wanted folder is the one whose names are in 0x42B7F400, no card access happens (0x313D78 compares path and buffer).
Creating, closing a written file and deleting invalidate it. It holds one folder, so with several folders a full scan always misses. [E]

## 4. Cost

One full scan of the example card [E, `t_table.py`]:

| Folder | Names | Pictures shown | Reads (2 KB) | Sectors | Instructions |
|---|---|---|---|---|---|
| root + DCIM | - | - | 4 | 16 | 0.05 million |
| 100CAM_A | 24 | 24 | 2 | 8 | 0.11 |
| 101CAM_A | 981 | 981 | 46 | 184 | 3.55 |
| 602CAM_B | 1181 | about 1000 | 56 | 224 | 4.07 |
| 603YICAM | 310 | 310 | 15 | 60 | 1.13 |
| **Total** | 2496 | about 2300 | **123** | **492** | **8.9 million** |

| Action | Original | With P1 |
|---|---|---|
| Enter playback, newest M1 picture, right after taking it | 125 reads, 8.9 M | **3 reads, 0.14 M** |
| Enter, M1 picture, another folder was open before | 123, 8.8 M | 19, 1.2 M |
| Enter, picture in 101CAM_A | 173, 12.5 M | 50, 3.7 M |
| GUI after a delete | 246, 17.8 M | **1, 0.25 M** |
| The delete job itself | 266, 15.9 M | same |
| Next / previous inside a folder | 1, 0.02-0.03 M | same |
| Next / previous into 603YICAM / 101CAM_A / 602CAM_B | 18 / 49 / 59 | same |
| Card with only the 310 M1 pictures, enter | 1 to 4 | same |

Into time: reads x t_cmd + bytes / bus rate + instructions x cycles / clock. With t_cmd = 0.3 to 1 ms (pb_card.md) and 1.7 cycles per instruction at
200 MHz (**both assumed**) a full scan is 0.11 to 0.2 s, the P1 version 0.002 to 0.03 s. To measure: 0x196704 (1 ms clock) around 0x76480.

About 170 `._` files cost 8 of the 123 reads and nothing else.

## 5. What the user sees

100CAM_A (24) - 101CAM_A (981) - 602CAM_B (about 1000 JPG; its raw files are not listed) - 603YICAM (310, newest last). Inside a folder the four digits
decide, not the date. After the last picture comes the first one and the other way round, so **one swipe back from the very first picture shows the
newest M1 picture**. [E] Whether pictures of other cameras are drawn correctly is a question for pb_show.md.

## 6. Patches

No jump, call or pointer from elsewhere leads into any of these words (`into.py`), and none is used by the film patch. [R]

### P1. Count without a full scan - recommended (one word)

| Address | Official | New |
|---|---|---|
| 0x7647C | E3A00000 `mov r0,#0` | **E2670001** `rsb r0,r7,#1` |

r7 is 0 without network and 1 with network (set at 0x76424 / 0x76474). So: network off -> mode 1, network on -> mode 0 exactly as before. The phone's
file list with its picture/video filter is untouched. [E: 173 reads in both versions]
The second call, 0x764B0/0x764B4, runs only for a filtered phone request and stays as it is.

Compared with the original after every step, all counters, folder tables, name list, order table and the index [E]:
entering (three starting points, both cards); after two new pictures written by the firmware's own code (numbers 0311, 0312); after the camera opened
folder 604YICAM by itself (counts 310 + 2); after a delete with the firmware's own delete job. **No difference.**
Scripts `t_patch1.py`, `t_new.py`, `t_folder.py`, `t_del.py`.

Why it is safe: every mount does a full scan first [R]; new pictures always go to the last folder [R]; the delete job does its own full scan [E].
Left over: if Wi-Fi drops in the split second between the two scans of a filtered phone request, the counts of the other folders could stay
filtered until the next mount or delete. [I]

### P2. First visit shows the newest picture - optional (one word)

0x184680 2A000008 `bhs 0x1846A8` -> **E1A00000** `mov r0,r0`. First visit after power-on: newest instead of entry 0. Later visits, new picture,
return from a video, index beyond the end: unchanged. [E, `t_first.py`] Do it only after the behaviour in section 1 has been seen on a camera.

### P3. Only ###YICAM folders - possible, not recommended

| Address | Official | New | |
|---|---|---|---|
| 0xF224C | E2410030 | E3510059 | cmp r1,#'Y' |
| 0xF2250 | E350000A | 03520049 | cmpeq r2,#'I' |
| 0xF2254 | 22410041 | 03530043 | cmpeq r3,#'C' |
| 0xF2258 | 2350001A | 035C0041 | cmpeq ip,#'A' |
| 0xF225C | 22410061 | 0354004D | cmpeq r4,#'M' |
| 0xF2260 | 2350001A | 0A000026 | beq 0xF2300 (accept) |
| 0xF2264 | 3A000001 | EA000026 | b 0xF2304 (refuse) |

Runs correctly: 310 pictures, new files 0311 and 0312, next folder 604. [E, `t_own.py`] But 0xF220C serves everything: pictures of other cameras would
disappear from the camera **and** from the phone, for viewing and deleting. And the trap: on a card that has only a folder of another camera the camera would create
100YICAM; the official firmware (and P1) then hides **both**, because the numbers are equal. With P1 there is nothing left to gain in speed.

### Rejected
- Skipping the scan altogether (0x76480 -> nop): the list of the last folder would be stale after some kinds of saving; P1 costs next to nothing more.
- Mode 1 in the delete code (0xF4454, 0xF4498): wrong counts when the deleted picture is not in the last folder.
- Larger folder buffers (table 0x87A5EC): the size of the memory behind them is not known; a few 10 ms at most.
- A faster search when opening files: there is no search.

## 7. Who else uses these functions

- 0x76410 (P1): only 0x7577C, i.e. the GUI count 0x15F154 (13 calls, all on the playback pages) and the phone command at 0x154F10 (network on). [R]
- 0xF36A8: 52 calls (saving, mount, delete, network, movie, editing). **Do not change it.**
- New names come from 0xC1409404 + 1 (0xDCF3C) and 0xC14093AC + 1 (0x2C0A4, own-folder test against "YICAM" at 0xC14C7B44). Not touched by P1 and P2.

Service calls: worker job and wait 0x26CF0(r0 = function, r1 = data, r2 = length), without waiting 0x26C8C, delay in ms 0x1967EC, semaphore
0x198ECC / 0x198D44, GUI event 0x14DEFC. Full list in pb_wait.md.

## 8. Not established

- Real times, CPU clock, card answer time.
- What the camera shows on the first visit after power-on (section 1).
- Real card details: name prefixes in 603YICAM, how many `._` files belong to JPG files, clusters of the folders. They change the counts by a few reads.
- The USB path was not followed step by step.

## 9. Scripts (from the work directory, PYTHONUTF8=1) in notes/tmp_pb_list/

`exfat_img.py` synthetic card; `fsemu.py` emulator with card, worker and GUI stubs (header parsing is stubbed, it belongs to pb_show.md);
`t_scan.py`, `t_table.py`, `t_cost.py` scan; `t_open.py`, `t_page.py` open and paging; `t_enter.py` visits; `t_names.py` rules; `t_patch1.py`,
`t_new.py`, `t_folder.py`, `t_del.py own 100`, `t_del.py all 2000` P1; `t_first.py` P2; `t_own.py` P3; `into.py` jumps into a range;
`fl.py ADDR` prints a function with its shared fragments put back in place.

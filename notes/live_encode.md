<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/live_encode.md -->

# Live Photo on the M1: making the clip inside the camera (firmware 3.2-cn, C59Y1)

Offline work only. No camera was connected, nothing was flashed. Marks: **[E]** ran in the emulator, **[R]** read in code or data,
**[I]** inferred, **[U]** not established. Addresses are hexadecimal. "+35A1000" is an offset in DRAM (CPU C0000000+x, hardware
40000000+x). Neighbours: `live_frames.md` (ring buffer), `live_capture.md` (start/stop of the movie), `live_format.md` (phone side).

## 0. Answer

1. **Time lapse does not convert JPEG files.** It is the normal movie recorder; every interval the camera takes one still-type exposure and
   hands the YUV picture to the H.264 hardware as the next frame. The hand-over is one small function, **32DFD0(address/4)**. [R, E]
2. So the encoder accepts a picture that lies in RAM, but only while the movie recorder runs. It takes YUV, not JPEG. Buffered live view
   frames could be fed this way in principle; whether it works can only be found out on the camera. [I, U]
3. **The MP4 writer is driven by a table in writable data** (C09E0094, 25 records). It already has a QuickTime variant ("qt  " brand).
   With two changed records and 896 bytes of new code and data the firmware's own builder writes a MOV header that carries both Apple marks,
   `com.apple.quicktime.content.identifier` and the `still-image-time` track. **Done in the emulator.** [E]
4. There is **no Motion JPEG writer**: no AVI, no "jpeg" sample entry. [R]
5. **Changing bytes in a stored JPEG and appending a clip to it works with the firmware's own card functions.** [E, on a synthetic exFAT card]
6. Recommendation: photo, then a 2 s movie that the camera itself closes as a ready MOV with the matching identifier. The H.264 clip from
   buffered frames ("before the shutter") is an experiment, not a first version.

An earlier assumption was that no code path takes a still while the movie recorder is open. That is wrong: the time
lapse task does exactly that (EE1D4 calls the still capture path 358438 -> 3580E4 while MP4_Rec_TakeMovie runs). [R]
It does not mean that the user can press the shutter during a movie.

## 1. Time lapse

### What the user can set (page texts and tables) [R]
| Setting | Property | Choices |
|---|---|---|
| Interval | 16 | 0.5, 1, 2, 3, 5, 6, 10, 12, 30, 60 s (table 54B0D8) |
| Duration | 17 | 30 min to 24 h (table 54B168) |
| Video format | 1C | 3840x2160, 2048x1536, 1920x1080, 1280x720, all "30P" (texts at 834298) |
| File retention | page state +98 | text 295 "Photo Only" or 296 "Video Only" |

The switch itself is byte **C14E11C4** (property 15, converter 4184C). The recorder setup gives 29.97 frames per second for all four sizes,
33366 us per frame [E, `recinit.py`]. One picture becomes one frame, so 30 pictures give one second.

### How a picture gets into the video [R]
```
movie job 11B478 -> 11B334 -> 8780C -> EE684 starts task EE1D4 (the interval clock)
EE1D4, step 100: still capture 358438 -> picture pipeline (11D4D0 ... 11D5D0) -> YUV picture in the movie size
120C48: time lapse on?  120C58 ldr r3,[r3] (address of the YUV picture)  -> 194AB4 (address/4) -> 32DFD0 -> 88D28 (counter C14C8DE0 + 1)
recorder, once per pass: 86FD4 -> 8735C -> 32E00C encodes the waiting picture, counter - 1
```
32DFD0 in the emulator with the picture at 44000000 [E, `feed.py`]: writes the address to the encoder registers 300C0108/300C010C
(80 and 0), clears 300C0240/300C0250, notes the address in C146A0F0, C146A184 and C159CEB0. Nothing else. It is only an address, no copy.

### Could 20 to 40 buffered live view frames be fed in?
For it:
- Only an address is handed over. [E]
- The movie's four picture slots are **the same memory as the live view's four slots**: +35A1000, +3D8B000, +4575000, +4D5F000.
  [E, `moviemem.py`; the live view side is in live_frames.md] So a live view frame most likely already has the layout the encoder wants. [I]
- The movie leaves room: at 4K it uses +1E00000 to +8F71C00, its limit is +1BCC0C00. The strip **+1BCC0C00 to +1D54E400 (25.7 MB)** is above
  the movie's limit and at the top of the still work area. If the end of the still area were lowered, a ring there would survive photo and movie:
  49 frames of 720x480 at 1.5 bytes per pixel. [E for the numbers, I for the use]

Against it:
- JPEG frames cannot be fed. They would have to be decoded first.
- The recorder must be running, so the camera changes into movie mode and back after every photo.
- The movie size is fixed at the start. 720x480 has a size number (73) but is not in the list of movie formats (5326C4); the list has
  854x480 (E4), 640x480 (3), 1280x720 (3F) and larger. The setup accepts 73 [E]; whether the hardware does is [U].
- The time lapse code would need a replacement for its capture step. The encoder hardware cannot be emulated here, so nothing of this can be
  proven before a trial on the camera.

## 2. The movie file writer

### Order in the file
`ftyp`, `moov`, `free` (fills up to the card's cluster size), `mdat`. **moov is in front.** The pieces are written to separate cluster chains
and joined at the end, so nothing is moved. [E for the header pieces, R for free/mdat at 345D3C]
A second layout with moov at the end exists in the code (byte +E0 of C146C3C4 = 1) but the setup writes 0 (FEB0C). [E]

### Atoms, as built by the firmware's own code (FMT_CloseMovieFile 33092C) [E, `closefile.py`, `moov.py`]
```
ftyp  "mp42" 24 bytes, or "qt  " 24 bytes
moov  mvhd
      trak (picture)  tkhd tref(chap -> track 3) edts/elst mdia( mdhd hdlr minf( vmhd [hdlr alis: only qt] dinf/dref
                      stbl( stsd[avc1/avcC] stts stsc stss stsz stco )))
      trak (sound)    the same with smhd
      udta/XIAO       maker's atom: time lapse flag, interval, small JPEG
```
Time scale 30000, 1001 per frame. The table is at **C09E0094**: 24 bytes per record = name[5], parent[5], flags u16, reader, writer, last.
The builder walks it in order and calls the writer; a writer that adds nothing makes the atom disappear. Sizes of moov and the chunk offsets
are worked out from the finished pieces (3458A8), so extra atoms do not break the offsets. [R, E for the moov size]

### QuickTime switch
`FEAF0 bl F880` (F880 always returns 0) sets the container byte. With `mov r0,#1` (EBFC4362 -> E3A00001) the setup still succeeds and exactly
one byte in the recorder's memory changes (C146C8FF). [E] The file name would still end in .MP4 (texts "MP4" at 32ADCC and 347738). [R]

### Adding the Apple marks in the camera [E, `liveatoms.c`, `t_live.py`]
Two records that a normal clip does not need are reused:

| Record | Was | Becomes |
|---|---|---|
| C09E00DC (no. 3) | `tref` in `trak`, points to a chapter track that a normal clip does not have | `meta` in `moov`, writer live_meta |
| C09E01B4 (no. 12) | `nmhd` in `minf`, its writer writes nothing | `trak` in `moov`, writer live_still |

New bytes of both records: name, parent `moov`, flags 10 00, reader C8 6A 33 00 (unchanged), writer address, 05 00 00 00.
Result with 45 frames and sound: meta 172 bytes, metadata track 477 bytes, moov size correct, sample `00000009 00000001 FF` found at the file
offset given in the track's stco (924), identifier in place. The new code: 296 bytes of instructions, 896 bytes with its data.
To do before use: both writers must return at once when the clip is not a Live Photo clip, otherwise every movie gets the marks.
Not checked: a complete MOV with real picture data from this path, and any iPhone.

### Better in the camera or in the browser?
Both work. moov is in front and followed by filler, so a web page can also rewrite the header without moving the picture data.
The camera way saves the page the work and is independent of the page; the page way needs no change of the movie recorder.

## 3. Card functions

Drive number 0xB (stored at C1421D60). Handle = 16 bytes {id, position low, position high, bytes done}. Error block = 2 words.

| Function | Address | Arguments |
|---|---|---|
| change folder | 315BE4 | drive, name block, error |
| open / create | 3148D0 | drive, name block {name*, attribute, type 2, date, time}, handle, mode, [stack] error |
| read | 314FF4 | handle, buffer, length, error |
| write | 31535C | handle, buffer, length, error |
| seek | 3155B8 | handle (offset in +4), 0 start / 1 current / 2 end, error |
| tell / size | 3155DC / 3155E8 | handle, error / handle, error, result |
| close with date | 314C30 | handle, date (12CEA600 = lowest used), error |
| application layer | F011C open, F0190 close, EF6B0 read, EF860 write, F1084 seek, F07A0 create, F0724 write, F06D8 close | |

Open modes [E]: 0 read only (a write returns -1); 1 only tests whether the file exists; **2, 9, 20 open an existing file for reading and writing
at position 0; 3 the same at the end**; 4 refuses an existing file (error -4).

**Test on a synthetic exFAT card [E, `t_append.py`]:** open a 7,500,000 byte JPEG in mode 2, write 64 bytes at 6F2 (maker note), go to the end,
append 5 MB, close. An independent reader finds the changed bytes, the rest of the checked first 700,000 bytes untouched, the appended part
correct, and the new size in the directory. If the file is no longer in one piece, the firmware changes it to a cluster chain by itself.

Card traffic: header change 1 read of 8 KB (the write goes out later); 5 MB in 1 MB pieces: 5 x (1 read of 8 KB, 3 writes); close 5 small writes.

**Time.** 4K needs 9.5 MB/s on the card (1080p 1.9, 720p 1.15, 640x480 0.39) by the firmware's own figures. [E] A card that records 4K therefore
takes 5 MB in at most about 0.5 s and 10 MB in at most about 1.1 s. [I] Not measured.

**Who may do it.** Card calls lock themselves (semaphore C140E35C). [R] Suitable places: the photo task while the file is still open (hook at
95654, live_frames.md) or the general worker task: `26C8C(function, data, length)`, which also runs the playback edits. [R] Not the GUI task.
Whether the worker is free right after a photo is [U].

### The photo's own mark
A sample picture of this camera inside the firmware (6E7250) shows the header [R, `jpghdr.py`]: Exif 26628 bytes; tag 927C (maker note) type 7,
13558 bytes, file offset 6F2, starts with "ASDK" and an Olympus-like list of 50 entries. The Apple note needs 69 bytes.
Overwriting the first 69 bytes at the maker note's offset is one write. Take the offset from tag 927C, do not fix it at 6F2.
Consequence: the maker's own note is lost. The camera's reader does look at 927C (3179C0, 31B210, 119E6C); the effect on playback is [U].
Apple's note cannot go into the APP2 block at 6808: it must lie inside the Exif block. [I]
The unused "PrintIM" block (tag C4A5, 636 bytes at file offset 1D0) is an alternative place, if tag 927C is pointed there.

## 4. Designs

### M: photo, then 2 s movie, closed as a ready MOV (recommended)
| Step | Where | Size |
|---|---|---|
| Make a 36 character identifier from file number, date, time; keep it and a flag in RAM | after the photo file is written | about 150 bytes [I] |
| Write the Apple note into the JPEG (open mode 2, read tag 927C, seek, write 69 bytes, close) | same place, or worker | about 300 bytes [I] |
| Start with 15ECAC, stop after 2 s with 15ED44 | see live_capture.md | see there |
| QuickTime header only for this clip: FEAF0 -> call of a small function that returns the flag | 1 word + 12 bytes | [I] |
| Two table records, live_meta, live_still | C09E00DC, C09E01B4 | 48 bytes data, 896 bytes code [E] |

Clip size for 2 s: 720p 2.3 MB, 1080p 3.8 MB, 4K 19 MB (from the rates above). Extra time for the marks: far below 0.1 s. The camera is
busy for about 2 s of movie plus starting and stopping; the start and stop delays are [U].
The motion lies **after** the photo, not around it.

### R: ring of live view frames, appended to the photo
The appending part is proven (section 3). 45 small JPEG frames are perhaps 2 to 3 MB [I], so about 0.3 s after the photo.
The camera cannot turn them into a video file that is known to work on an iPhone; the web page would have to encode H.264.
A plain Motion JPEG MOV could be written with about 1 KB of own code [I], but whether an iPhone takes it as a Live Photo is [U].

### H: ring of YUV frames, encoded in the camera
Ring in +1BCC0C00..+1D54E400; after the photo start the recorder with C14E11C4 = 1; replace step 100 of EE1D4 (EE2F8 to EE504) by a loop
"32DFD0(frame address/4); 88D28(); wait until C14C8DE0 is 0"; then stop. About 45 passes, 1.5 s if one pass takes a frame time [I], plus two
mode changes. Gives motion before the shutter, H.264, all in the camera. Every critical point is [U]: layout, size 720x480, pace of the recorder,
side effects of the time lapse state. Several trials on the camera would be needed, with the risk of hangs (battery out) during tests.

### C: movie only
Nothing new is needed for the clip: same MOV marks as M. The photo would be a 4K frame, which this part did not look at.

## 5. Not established
- Any behaviour on the real camera, any import into an iPhone.
- YUV layout of the encoder input; whether live view frames fit without conversion; lowest usable size.
- Start and stop time of a movie after a photo.
- Whether playback in the camera minds a replaced maker note or the "qt  " brand. (The player has separate code for QuickTime files. [R])
- Whether "Video Only" time lapse also leaves JPEG files.

## 6. Scripts in notes/tmp_live_encode/ (PYTHONUTF8=1, run from the work directory)
| Script | Shows |
|---|---|
| recinit.py SIZE RATE [LAPSE] | the recorder's own setup for a format |
| feed.py | what 32DFD0 writes |
| moviemem.py | memory map of a movie |
| moov.py 0/1, closefile.py 0/1 | atoms and pieces, MP4 and QuickTime |
| liveatoms.c, t_live.py | the two extra atoms, built with tools/cc.py |
| t_append.py MODE [BYTES] [PIECE] | header change and append on a synthetic card (x_*.py: copies of the card emulation in tmp_pb_list) |
| jpghdr.py N | header of the sample pictures in the firmware |

Hint addresses were text addresses. The functions are: MP4_Rec_TakeMovie 32A618, multi_writting task 3462B4, FMT_WriteMovieInfo 32EE84,
FMT_WriteMovieDataChunk 32F5CC, FMT_CloseMovieFile 33092C (3341E8 builds the header), MP4_Rec_Initialize_RecParameters 32C3F4, MOV_Set_WorkArea 323FD0.

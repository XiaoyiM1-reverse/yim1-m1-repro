<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/net_http.md -->

# The web server and the file commands (YI M1, firmware 3.2-cn, C59Y1)

Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
No camera, no Wi-Fi was used. Addresses are hexadecimal, sizes decimal unless they start with 0x. The emulator replaces TCP/IP, tasks, card and
picture decoder by Python (section 9), so nothing here says anything about speed or radio.

## 0. Short answers

1. Port 80. Every path reaches one handler, 14F488, event 1000F2. It understands only `/?data={JSON}`; everything else gets `404`. [E]
2. Raw quotes and %22/%7B work the same. [E]
3. **Recommended patch:** one word at **14F5B0** and **124 bytes** of free space. `/` gets the page from memory, `/ANY.NAME?data={...}` is a command,
   all other paths keep the official 404 (that is what phones need for their internet test, notes/net_phone.md). [E]
   A version without any free space exists too (section 6 A). [E]
4. `GetFileList`: use filetype `all`, count from 1 = newest; **inside an answer the newest is last**. Folders of all cameras are listed. [E, R]
5. `GetFile` with `resulotion` = `Original`, `MidThumb` (1440 x 1080 preview of M1 pictures) or `Thumbnail` (160 x 120), exactly spelled. [E, R]
6. **The page must send JSON commands one at a time** (one shared answer buffer) and **at most three `Original` downloads at a time** (memory). [E]
7. `GetFileList` scans the whole card three times, each `Thumbnail` or `MidThumb` once; `Original` with a Range header never. [E]
8. A command object without the key `command` crashes the official firmware. Three words repair it (section 6 F). [E]

## 1. The server

### 1.1 Start and stop
- Started by 21D68 when the phone has got its address (21DB8 "ADD IP"): message 1D with {0x20, 0, 1} [E] -> 35006C -> 350670 -> 351578 -> 351404 ->
  **353064**(&{port, max connections, 0, 1}). Port 0 means 80, max 0x20 is cut to **8**. [E] Stopped by message 1E -> 35008C -> 350784. [R]
- Tasks: web library and socket layer (state machine 4127D0), request task 3512F8, file task 352DA8, worker task 26A64, GUI task. [R]
- 351404 registers one URI, `/`, with prefix match (3532C8 at 35152C), so every path comes to the same handler. [R, E]

### 1.2 Way of a request
library 4127D0 -> 352C10 / 352B60 -> 3511AC -> message 34 -> 225F8 (record: 64 x 0x2C bytes at C1411168) -> event **1000F2** to the GUI task ->
14E3BC -> **14F488** -> 14F5A0. [E]

At **14F5B0**: `r4` = pointer to 12 bytes **{+0 event number, +4 request handle, +8 URI pointer}**. r0-r3, r5, r6, ip are free. The handler ends with
`pop {r0, r4, r5, r6, pc}` (14F5F8, E8BD8071). The URI pointer is always a multiple of 4 (415580 rounds). [E, R]

URI text: the library decodes the path only (414F08 at 412CE0) and replaces the `?` by a 0 byte. So `/?data=%7B..` arrives as `/`, 0, `data=%7B...`, 0.
The official handler takes URI + 7 and decodes %XX and `+` in place (14F404). [E] Method and headers are not passed on. HEAD, POST, PUT and OPTIONS
arrive like GET; for HEAD the library leaves the body away, except behind its own error texts. [E]

Library's own objects, only for a hook further down: request {+4 method (0 GET 1 POST 2 OPTIONS 3 HEAD 4 PUT 5 DELETE), +8 version, +C path, +10 raw query,
+14 list of headers {name, value, next}}, look-up 415970(request, name); response {+4 status text, +8 list of headers}, add 415EDC(response, name, value). [R]

### 1.3 Functions to answer
All copy their block, post it to the worker task and return at once; callable from any task. [R, E] Callback 0 = none.
```c
typedef struct { u32 handle; const void *body; u32 length; u32 type; u32 status; void (*done)(void *); } SendMem;   /* 24 bytes */
void send_mem (const SendMem *);      /* 24C54 -> worker 23EB8.  The body is NOT copied, it must stay valid (constant data is fine) */
typedef struct { u32 handle; const char *path; void (*done)(void *); } SendFile;                                     /* 12 bytes */
void send_file(const SendFile *);     /* 24D08 -> worker 24268.  "/XIAOYI/X.JPG", two buffers of 128 KB, Range is handled */
typedef struct { u32 handle; const char *path; u32 w, h, kind; void (*done)(void *); } SendSmall;                    /* 24 bytes */
void send_small(const SendSmall *);   /* 24D1C -> worker 2454C.  kind 1 = MidThumb (w = h = 0), kind 2 = Thumbnail (160, 120) */
int  send_json(int code, const char *text, u32 handle, const char *data);                    /* 1510B0, HTTP status 200, shared buffer */
```
Status: any usual number (200, 204, 302, 404, 503 ...). With 404 and other errors the library sends its own text, not yours. [E]

| type | text | type | text | type | text |
|---|---|---|---|---|---|
| 0 | text/html | 5 | application/javascript | 10 | image/vnd.microsoft.icon |
| 1 | text/plain | 6 | image/jpeg | 11 | video/mp4 |
| 2 | text/xml | 7 | image/png | 12 | video/quicktime |
| 3 | text/css | 8 | image/gif | 13 | video/x-msvideo |
| 4 | application/json | 9 | image/svg+xml | 14 | application/octet-stream |

Table of pointers at 527CD8 (used by 22CA4 only, other numbers become 0). [R] No charset is sent: write `<meta charset="utf-8">` or use section 6 E.
Headers sent: status line, Content-Type, Content-Length; for ranges also Accept-Ranges and Content-Range. No Date, no Cache-Control. [E]

### 1.4 Limits [E unless marked]
| Topic | Value |
|---|---|
| Connections | 8. The ninth gets a fixed `503 Service Unavailable` text (9180FC) from the socket layer and is closed [E for 8, R for the text] |
| Keep-alive | HTTP/1.1 stays open, `Connection: close` is respected; HTTP/1.0 closes unless `Connection: Keep-Alive` |
| Idle connection, also one that never sent anything | closed after more than 3 s |
| Request that stops half-way | closed after more than 3 s |
| Slow answer of the camera | no limit (400 s tried) |
| Phone stops reading | no limit in the library (1200 s tried), goes on when the phone reads again. Limits of TCP itself [U] |
| Header lines | 21; more -> `400` |
| Length of the URI | 1450 characters when the request comes in packets of 1460 bytes, 2030 at most; longer -> `500`. If a packet border cuts the URI: 310 |
| Raw space in the URI | `505` |
| `Original` downloads at a time | **3**. The heap has 3 MB, a file needs 2 x 128 KB. The fourth gets `500`, **and the heap loses memory each time**: afterwards only 2 fit, until the server restarts |
| Phone leaves in the middle of a file | all memory comes back (24 rounds with 1 to 3 downloads, real allocator) |
| Page from memory | 440,000 bytes, 8 at once, also next to 3 downloads: right |

## 2. What the official handler answers [E]
| Request | Answer |
|---|---|
| `/`, `/index.html`, `/favicon.ico`, `/hotspot-detect.html`, `/generate_204`, `/?`, `/?x=1`, `/?data=`, broken JSON, unknown command | `404 Not Found`, text/html, 139 bytes |
| `/?data={"command":...}` raw, with %22 %7B %7D, or completely encoded | the command, 200 application/json or the file |
| `/?data={}` or any object without `command` | **jump to a leftover address** (blx ip at 3200F0), camera would crash |
| any request while [C1434550] is not 2 | no answer at all, the connection hangs (test at 14F5A4-14F5AC) |

Unknown extra keys are accepted, so `"t":"12345"` works against caches. JSON: at most 100 tokens; the search takes keys and values, order is free.

## 3. GetFileList [E unless marked]
`{"command":"GetFileList","range_start":"1","range_end":"30","filetype":"all"}`, numbers with or without quotes; keep them at 5 digits or less (short text fields on the stack [I]).
```
{"code":200,"data":[{"path":"/DCIM/603YICAM/YI000005.MP4","date":"1797771600","filetype":"video","protectStatus":false}]}
```
- 1 = newest, 0 is treated like 1, the end is cut to the number of files. (1,3) gives the newest three, (4,6) the next three. **Inside the answer: oldest first.**
- `filetype`: `picture`, `video`, everything else (also missing) = all. With `picture` and `video` the numbers still count all files, so entries are
  missing ((1,3,`video`) gave none although there is one). Always use `all` and filter in the page.
- Start beyond the end: HTTP 200 with `{"code":1506,"data":"no pic anymore err"}`. Start > end: empty list. No range: 404.
- `date` = seconds since 1970 of the camera's **local** clock (show it with getUTC...).
- `filetype` in the answer: `picture`, `raw` (DNG), `video`, `panorama`, `rawJpeg` (last two [R], 1514B0-1514E4).
- No limit is checked. Buffer 125,003 bytes, about 102 per entry = about 1200 entries [R]; 1000 tried. But every request scans the whole card **three times**
  (F36A8, called from 249D4, 237BC, 23A64) [E] and parses the header of each listed JPG twice, 44 reads each [R, E for the reads]. **Ask for 20 to 30 at a time.**
  Cost of a scan: notes/pb_list.md (with folders of other cameras 123 reads of 2 KB and 8.9 million instructions, otherwise next to nothing).
- **All DCF folders are listed**: three digits (first 1-9) and five of 0-9 A-Z a-z _ (F220C), so the folders of other cameras too. Order is folder number, then file
  name (F33F4, F2AB0), not date. "Newest" = highest folder. [R; order inside a model of the card E]

## 4. GetFile, GetFileInfo, GetCameraStatus
`{"command":"GetFile","path":"/DCIM/603YICAM/YI000003.JPG","resulotion":"Original"}`. Both keys are needed, else 404.

| resulotion | Result |
|---|---|
| `Original` | file as it is, byte for byte, HTTP 206 for `Range: bytes=a-b` and `a-`. **Any path on the card**, up to 28 characters, longer -> `500` [E] |
| `MidThumb` | second JPEG at the end of M1 files (MPF), copied unchanged: 1440 x 1080, 3:2 pictures 1440 x 960 [E on synthetic files], about 200 KB (208,320 bytes in the example, see sim/test_photo.py). JPGs of other cameras have none -> `204` [E for the function] |
| `Thumbnail` | EXIF thumbnail, decoded and stored again as 160 x 120 [R]. Works for other cameras' JPGs with a thumbnail; without EXIF -> `204` [E for the choice]. MP4: a movie frame, function 23658 [R]. DNG [U] |

- Reduced pictures need a file that the card scan knows (DCF name); else 404 (`MidThumb`) or 204 (`Thumbnail`). [E] They are written to five buffers of 800 KB in turn
  (06567300 words): not more than five at a time. [R] The same `MidThumb` twice at the same time: the second gets no answer. [E]
- **Every `Thumbnail` and every `MidThumb` starts with one full card scan (24624); `Original` and `GetFileInfo` do none.** [E] So the cheapest way to a small picture is
  `Original` with `Range: bytes=0-65535`: one read of 64 KB, no scan, and it holds the EXIF thumbnail (160 x 120, at 0x4000 in M1 files) and the MPF table with position and
  length of the 1440 x 1080 preview, which a second range then fetches. [E for ranges and reads on a synthetic M1 file, `t_range.py`]
- Content type by extension, capital letters (22CC0): JPG image/jpeg, DNG image/dng, MP4 video/mp4, XML text/xml. **Any other extension, or a missing file: `204 No Content`.**
  So /XIAOYI/INDEX.HTM -> 204, /XIAOYI/INDEX.XML -> 200 text/xml. [E]
- A range beyond the end is not cut: the answer has the asked length and its end is old memory [E]; what the real card driver does at the end of a file is [U]. For files
  smaller than 64 KB be ready for a failure; the real size stands behind the `/` in Content-Range. `bytes=-500` and `bytes=5-2` are answered with nonsense, never send them. [E]
- `GetFileInfo` {"path"}: `{"code":200,"data":{"type":"PICNORMAL","size":"6150","width":"5184","height":"3888","capture_date":"..","shutter_speed":"","FNumber":"0.0","WB":"Auto",
  "ISO":"0","FocalLength":"0","Make":"YI TECHNOLOGY","focus_mode":"S-AF","model":"M1"}}`; type also PICRAW, PICPANO. Not a picture on the list: `{"code":1000,"data":"no such file"}`.
  **For a video there is no answer at all.** [E with a model of the EXIF reader]
- `GetCameraStatus`: `{"code":200,"data":{"batteryLevel":"100","SurplusPhotoCnts":"0","lenVer":"0.0","lenType":""}}`. [E]
- Error codes (HTTP status is 200): 1000 general, 1500 select, 1501 erase, 1502 list, 1503 battery status, 1504 battery low, 1505 file number, 1506 no picture any more,
  1507 no such type, 1508 save, 1510 space out, 1513 firmware does not match, 1515 RC only one. [R]
- All 45 commands: table 6B86A8 {name, function}. **DeleteFile, UpdateFW and CloseAP work for everybody on the network** without any further question. [R]

## 5. Conditions, two requests at once
- Needed: network state [C1434550] = 2 (phone has an address). No menu page and no playback mode is needed: 14E3BC passes the event on whatever page is open. [R]
- "RC only one" (1515) comes only while the remote control mode is on ([C1434504] not 0) and a command is unfinished ([C15535C8]). [R]
- The workers stop a running movie playback. [R] A list blocks the GUI task until it is done. [R]
- All work runs in **one** worker task, one job after the other. [R]
- Two JSON commands at the same time [E, worst order of events]: list + status: **both connections get the second text**; two lists: the first gets **no answer**.
  Reason: one buffer C1516104 and one stored handle per command. List + unknown path, page + list, and several GetFile are fine.
- GetFile has 32 places (C15158E4), then "queue full". [R]

## 6. Patches (`notes/tmp_net_http/patch_page.py` makes the words for any address; listing and proof in `out_patch_page.txt`)

### C. Recommended: only `/` gets the page [E]
| Address | Official | New |
|---|---|---|
| 14F5B0 | E5940008 | `b FREE` |

FREE, 31 words = 124 bytes. Words for **FREE = 91B860**, page at 91B8DD (area from notes/net_space.md); then 14F5B0 = **EA1F30AA**:
```
+00 E5940008 ldr r0,[r4,#8]        uri              +40 E28FC020 add ip,pc,#0x20          -> +68
+04 EBE1D228 bl  19010C            strlen           +44 E89C006E ldm ip,{r1,r2,r3,r5,r6}
+08 E5941008 ldr r1,[r4,#8]                         +48 E5940004 ldr r0,[r4,#4]           request handle
+0C E0815000 add r5,r1,r0                           +4C E92D006F push {r0,r1,r2,r3,r5,r6}
+10 E2455001 sub r5,r5,#1          last character   +50 E1A0000D mov r0,sp
+14 E2850002 add r0,r5,#2          query            +54 EBDC24E6 bl  24C54                send from memory
+18 E28F1040 add r1,pc,#0x40       -> +60           +58 E28DD018 add sp,sp,#0x18
+1C E3A02005 mov r2,#5                              +5C E8BD8071 pop {r0,r4,r5,r6,pc}
+20 EBE1D205 bl  19009C            strncmp          +60 61746164 "data"
+24 E3500000 cmp r0,#0                              +64 0000003D "=",0,0,0
+28 02850007 addeq r0,r5,#7                         +68 0091B8DD address of the page
+2C 0BE0CEDC bleq 14F404           decode %XX       +6C ........ length of the page
+30 0AE0CF4A beq 14F5C0            official path    +70 00000000 content type index (0 = text/html)
+34 E5940008 ldr r0,[r4,#8]                         +74 000000C8 status 200
+38 E1550000 cmp r5,r0             path = "/" ?     +78 00000000 no callback
+3C 1AE0CF44 bne 14F5B4            official path (404)
```
14F404 returns with the flags of its last compare (EQ), so +30 is right after both cases. [R, E]
Why file names: a link `/YI000003.JPG?data={...}` gives the phone a proper name for the saved file. [I for the phone]

### A. Without free space, 22 words [E]
Every request that the dispatcher refuses (result -1) gets the page, also `/favicon.ico`, `/hotspot-detect.html` and unknown commands.
```
14F5B0 E5940008 -> E5945008    14F5C8 E5942004 -> E1A01000    14F5E0 EB001597 -> E89C006E    14F6A8 70747468 -> address of the page
14F5B4 E2800007 -> E2850007    14F5CC E1A01000 -> E2850007    14F5E4 E5942004 -> E5940004    14F6AC 6E656720 -> length
14F5B8 EBFFFF91 stays          14F5D0 E2850007 -> EB001C5F    14F5E8 E28F10B8 -> E92D006F    14F6B0 6C617265 -> 00000000 (text/html)
14F5BC E5945008 -> E2850007    14F5D4 EB001C5E -> E3700001    14F5EC E3A03000 -> E1A0000D    14F6B4 72726520 -> 000000C8 (200)
14F5C0 E2850007 -> EB0102D1    14F5D8 E3700001 -> 18BD8071    14F5F0 E3A00FFA -> EBFB5597    14F6B8 0000726F -> 00000000
14F5C4 EB0102D0 -> E5942004    14F5DC 18BD8071 -> E28FC0C4    14F5F4 EB0006AD -> E28DD018    14F5F8 E8BD8071 stays
```
Checked: no branch, no literal and no data word points into 14F5B0-14F5F8; the text at 14F6A8 ("http general error") is used by 14F5E8 only. [R, whole image scanned]

### B. Hook, 76 bytes, everything except `/?da...` gets the page [E]
`patch_page.hook()`. Simpler than C, but `/hotspot-detect.html` gets the page too.

### D. Handler written in C [E, `t_glue.py`]
14F5B0 -> `b FREE`; FREE: `E1A0500D` mov r5,sp / `E3CDD007` bic sp,sp,#7 / `E1A00004` mov r0,r4 / `bl page` / `E1A0D005` mov sp,r5 / `E3500000` cmp r0,#0 / `18BD8071` popne {r0,r4,r5,r6,pc} /
`E5940008` ldr r0,[r4,#8] / `b 14F5B4`. `int page(const struct {u32 n, handle; const char *uri;} *m)` returns 1 if it has answered, 0 for the official code.
The stack of the firmware is only aligned to 4, therefore the `bic` (not needed if the compiled code has no ldrd/strd).

**Trap: comparing the URI with "/" is not enough.** The URI of `/?data=...` is `/`, 0, `data=...`, so a plain string compare with "/" is true for every command and all commands get the page
[E, `t_same.py`]. `web_request()` in an early fw/net.c had this error. Look behind the 0:
```c
static const char *end(const char *u) { while (*u) u++; return u; }
static int command(const char *e) { return e[1]=='d' && e[2]=='a' && e[3]=='t' && e[4]=='a' && e[5]=='='; }   /* e = end(uri) */
if (command(e)) { m->uri = e - 1; return 0; }        /* official code reads uri + 7: works for "/NAME.JPG?data=..." too [E, t_rename.py] */
if (same(m->uri, "/")) ...                           /* page */
```
`/` and `/?` cannot be told apart: without a query the bytes behind the 0 are left over from older requests (seen: `}`, `l`). Reading 5 bytes there is harmless. [E, `t_stale.py`]

### E. Additional header lines, gzip [E, `t_headers.py`]
Nothing in the main program uses content type 1. Point its table word **527CDC (official 00527D1E)** to a text of your own and send the page with type 1:
`text/html; charset=utf-8\r\nCache-Control: no-store\0`, for a packed page also `\r\nContent-Encoding: gzip`. The emulated answer had exactly these lines; the present page is 9309 bytes, packed 4123.

### F. Repair of the crash without `command` [E, `t_nocommand.py`]
156814 E2480001 -> E1560008, 156818 E1560000 -> BAFFFFF2, 15681C DAFFFFF1 -> EA000040. Such requests then get 404; the tested commands work as before. Optional.

### G. Page from the card instead of memory [E, `t_cardpage.py`]
22D88 "XML",0 -> "HTM",0 and 22D8C "text/xml",0,0,0,0 -> "text/html",0,0,0 (used by 22D30 and 22D3C only [R]), and a hook that calls 24D08 with {handle, "/XIAOYI/INDEX.HTM", 0}.
Missing file -> 204, an empty window. The page can then be changed without a new firmware; not recommended for daily use.

**Address of the page:** choose one that leaves remainder 1, 2 or 3 when divided by 4. Then every copy is done by the CPU. With remainder 0 nearly all of it goes through the DMA block
(2FDD60: size >= 0x400 and equal alignment) [E, `t_copy.py`]. DMA out of .rodata looks right in the code [R] but was not tried.

## 7. Rules for the page
1. One JSON command at a time. Pictures: at most three requests at a time; never the same `MidThumb` twice at the same time.
2. `GetFileList` 1-30, 31-60 ..., filetype `all`, turn each answer round, look at `code`, stop at 1506 or a short answer.
3. Small pictures: first 64 KB of `Original` by Range and the EXIF thumbnail inside (no card scan); `Thumbnail` for RAW, video and as a fallback. Large view: the preview by a second
   range or `MidThumb`; if there is none (other cameras, 204) `Original`. Save: `Original`.
4. `<img>` gets `image/jpeg` and the full length, so "save picture" receives the original bytes. A 204 fires `onerror` [I].
5. No `GetFileInfo` for videos, no object without `command`.
6. Give each request a time limit: a request that the camera drops is never closed by the camera.

## 8. Not established
- Speed; the real behaviour of TCP when the phone sleeps in the middle of a download; whether a phone that leaves and returns finds a fresh server (lost heap memory).
- `Thumbnail` of DNG and the movie frame; the decoder was not run.
- Whether the real card gives the same order as my model when folders of several cameras exist. The code sorts by folder number. [R]
- DMA out of .rodata. Code in .rodata (notes/net_space.md).

## 9. Emulator
`notes/tmp_net_http/httpemu.py`: the firmware's own code runs from the received bytes to the sent bytes (library, middle layer, handler, dispatcher, commands, workers).
```
export MSYS_NO_PATHCONV=1                       # else Git Bash turns "/" into a Windows path
PYTHONUTF8=1 python notes/tmp_net_http/httpemu.py [-v] [--state N] "/" '/?data={"command":"GetFileList","range_start":"1","range_end":"5","filetype":"all"}'
```
In Python: `c = httpemu.HttpCam(patch=f, card={path: (bytes, (y,m,d,h,mi,s))})`, f(c) writes the patch into c.e; `bytes, closed = c.get("/")`; `c.connect() / c.send() / c.pump([..]) / c.hang_up()` for parallel requests, `c.now` = clock.
Replaced by Python: tasks, semaphores, mailboxes, sockets, clock, heap (t_heap.py uses the real one), card access, picture list, EXIF reader, picture decoder, large memory copies.

| Script | Shows |
|---|---|
| patch_page.py | patches A, B, C: words and proof table (26 requests x 4 firmwares) |
| t_list, t_file, t_info, t_small, t_mid, t_kind, t_scans | the file commands, card scans per command |
| t_range, t_path | ranges, length of a path |
| t_limits, t_slow, t_stall, t_abort | lengths, time limits, interrupted transfers |
| t_parallel, t_heap, t_leak, t_bigpage | parallel requests, memory |
| t_report | takes the words of patches A, C and F out of this file, compares the official words with the image and runs them |
| t_stale, t_copy, t_headers, t_glue, t_same, t_rename, t_nocommand, t_cardpage | details of the patches |
| out_*.txt | last output of each |

<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/net_wifi.md -->

# Hotspot: how it is started and stopped (firmware 3.2-cn, C59Y1)

Offline work only: listing plus emulation. No camera, no radio was used.

Marks: **[E]** ran in the emulator, **[R]** read in code or data, **[I]** inferred, **[U]** not established.
"Emulator" means: the firmware's own functions on the first processor. Replaced by a model (`notes/tmp_net_wifi/ossim.py`): the kernel, the
drawing tasks, the second processor (its answers are "success"), and the start functions of the web server, the DNS task and the live view
stream. DHCP and security were run separately in the second processor's own code, recording what it hands to its DHCP library and chip driver.
So the logic up to the radio driver call is proven, not the radio and not packets in the air.

## 0. Short answers

1. **Start: `mov r0,#0` ; `bl 0x163858`, in the GUI task, only when `bl 0x163A54` returns 0.** The firmware already does exactly this
   without a Bluetooth command at 0x186154 / 0x186158. [R] It opens page 0x1D00 and posts one job; the rest runs by itself. [E]
2. **Stop: `bl 0x1639EC`.** The page that was open before comes back by itself. [E]
3. BLE write "ON" and the direct call end in the same four radio calls with byte-identical arguments. The only RAM difference is
   Bluetooth bookkeeping (reply buffer, session flag, connection handle, the text "ON"). [E]
4. Fixed name and password: put them into two buffers before the call (section 2, tested), or patch 4 words and 3 strings for good.
5. Security WPA2-PSK with AES, channel chosen automatically, name up to 32 characters, password 8 to 63 (64 = raw key). [E for the limits]
6. DHCP gives out one address, 192.168.0.3, with router 192.168.0.10 and **no DNS server**. The camera's DNS server answers
   **"no such name" to everything**. [E] So an iPhone should not open a sign-in window today. [I] Two small patches change the camera's side. [E]
7. No battery, card, or "Connection Mode" test in the start function. The caller has to test the card. [E]
8. While the hotspot is on the camera neither sleeps nor switches itself off, and nothing ends the hotspot by time. [E, R]

## 1. The chain

### Tasks
| Task | Entry | Priority, stack | Input |
|---|---|---|---|
| GUI | 0x25268 | 20, 0x3400 | message buffer [0xC14E1248], 0x98 bytes; id 0x80000F00 = "call function", others go to 0x14E3BC |
| worker | 0x26A64 | 19, 0x5400 | message buffer [0xC14E1258], 0x20C bytes; type 0x15 = "call function" |
| main task | loop in 0x2621C | - | mailbox [0xC140E7E4] through 0x34FBE0 -> 0x24E08, table 0x5280F4 (event, handler, name) |
| WLAN driver | 0x34FAFC | 14, 0xB800 | mailbox [0xC140E7E8], command table 0x85EEC4 {command, handler} |
| DNS server | 0x3543A0 | 16, 0x2000 | UDP port 53 |
| web server | 0x3505D8 | 17, 0x3400 | started at the first address lease |

All [R]. **The radio driver, TCP/IP and the DHCP server run on a second ARM processor.** Its program is stored in .rodata at
0x440C00..0x527C00 (header "@PDI"), copied once per boot to 0xDFC90000 by 0x42EB90. [R] Do not use that range as free space.
Address there = .rodata address - 0x440E00 + 0xDFC90000. A listing is in `notes/tmp_net_wifi/cpu2.lst`.

### Start, step by step
Everything from step 3 on was run in the emulator [E]; steps 1-2 were run from the BLE message on [E], the callback itself is [R].

| # | Task | What |
|---|---|---|
| 1 | BLE stack | GATT write callback 0x278C8 fills {5 = write, connection, UUID, data pointer +0x1C, length +0x24} and posts message **0x200102** to the GUI task |
| 2 | GUI | 0x14E3BC -> 0x150070. UUID table 0xC09C3828 (28 bytes each), index 4 = 41106da5. Conditions: [0xC1514A28] = 0, no page change running (0x14B868 = 0), card state 0x14E780 = 1, control session [0xC1433F90] = 1. Text is made upper case and compared at 0x150524. "Connection Mode" 0x17BDF8 = 1 (manual) opens the question page instead. Then **0x163858(0)** at 0x150564 |
| 3 | GUI | **0x163858(type 0)**: leaves if [0xC1434548] = 1; sets [0xC1434548] = 1 and state [0xC1434550] = 1; 0x1497F4(1); 0x1862D4(2) = remember current page and open page 0x1D00 in mode 2; builds a 0x6C byte block {0: type, 4: name, 0x25: password, 0x68: call back 0x1637A0}; 0x24BE8 posts it to the worker |
| 4 | worker | 0x23C60: copies the block to 0xC1411DA8, [0xC09B0814] = 1, **0x21618** "[WIFI] AP_START"; 0x34F8CC loads the second processor (first time only) and starts the driver task; 0x215B0 sends driver command 9 |
| 5 | driver | 0x34FD50 -> 0x42F1E4 = remote call 0x0F XC_WLAN_DrvApStart; result event 9, status 0x0E = started |
| 6 | main | 0x21A8C -> 0x21554: command 0x26, own address 192.168.0.10/24 (XC_WLAN_CoreLinkUp); event 5, status 7 |
| 7 | main | 0x21F24 -> 0x2149C: command 0x2A, DHCP server (XC_WLAN_CoreDhcpSrvStart); event 0x16, status 0x0D |
| 8 | main | 0x21FC0 "DHCP INIT. ready connect" -> command 0x2D, DNS server 0x353BBC; event 0x1A, status 0x1B |
| 9 | main | 0x221E8 "DNS INIT. ready command" -> 0x20FE4 posts call back 0x1637A0 with result 1 |
| 10 | GUI | 0x1637A0: [0xC1434548] = 0. Result 1: only a BLE notification, and none if no phone subscribed. Result other than 1: state 0 and GUI event 0x49 {2,2}, the page closes |

A phone joins [E]: event 9 status 0x0B (associated), event 0x19 (address given) -> 0x21DB8 starts the **web server** (command 0x1D, 0x350670) and
posts GUI message **0x1000F0** -> state 2 and GUI event 0x49 {2,3}. A phone leaves: event 9 status 0x0C -> 0x218FC, DHCP restarts, message
**0x1000F1** -> state 1, event 0x49 {2,4}. Web requests are message 0x1000F2; 0x14F5A4 ignores them **without an answer unless state = 2**. [R]

Other ways in: characteristic 6dad with command 6 ("6,1" on, "6,0" off), 0x14F9F0 [R]; and 0x186158, after the user agreed to "Switch to auto mode?" [R].

### State variables
| Address | Meaning |
|---|---|
| 0xC1434548 | 1 = start is running |
| 0xC143454C | 1 = stop is running |
| 0xC1434550 | **0 off, 1 on (no phone), 2 phone has an address**; getter 0x163A54 |
| 0xC1434554 / 0xC1434575 | name (33 bytes) / password (65 bytes); getters 0x163A44 / 0x163A4C |
| 0xC15149DA | byte, 1 = "hotspot rules" for the user interface, see section 4 |
| 0xC15579E0 | mode of page 0x1D00: 1 pairing, 2 hotspot, 3 question |
| 0xC1411148 + 0,4,8,0xC,0x10,0x14,0x18,0x1C | driver, access point, station, address, DNS, ready, DHCP, web server: 0 off, 1 asked, 2 up, 3 stopping |

## 2. Name and password

- Name: 0x163620, once after start-up (message 0x10020): "YI_M1_" + last three MAC bytes. So it is **already constant per camera**. [E]
- Password: 8 digits. It is **not** renewed per session. It is kept in flash (parameter 5) and read by 0x163620. It changes only on: [E]
  - pairing with a phone that is not of type "ios", and BLE command 9: 0x1636BC, `rand()` seeded with date and time, mod 10;
  - pairing with type "ios": 0x16372C, digits from HMAC-SHA1(name, phone id) (0x1604B8). The iOS app can therefore compute it itself. [I]
- A camera that was never paired has an **empty** password. The driver refuses it (status 6), the page just closes. [E] So a fixed password is needed.

### Recommended: set both just before the call (official app stays untouched)
Tested as one routine of 132 bytes, `notes/tmp_net_wifi/t_wrapper.py`: [E]
```
start:  stmdb sp!,{r4,lr}
        bl   0x163A54        ; state, must be 0
        cmp  r0,#0 ;  bne no
        bl   0x14EBFC        ; [0xC1514A28], must be 0
        cmp  r0,#0 ;  bne no
        bl   0x14E780        ; card state, must be 1
        cmp  r0,#1 ;  bne no
        ldr  r0,=0xC1434554 ; adr r1,name ; bl 0x190160     ; strcpy, at most 32 + NUL
        ldr  r0,=0xC1434575 ; adr r1,word ; bl 0x190160     ; 8 to 63 + NUL
        mov  r0,#0 ; bl 0x163858                            ; copies both into its message
        bl   0x163620                                       ; camera's own name and password back
        mov  r0,#1 ; ldmia sp!,{r4,pc}
no:     mov  r0,#0 ; ldmia sp!,{r4,pc}
```
The driver received exactly name "YI M1 Photos" and password "yim1photos12", flags 0x108 = WPA2-PSK + AES. [E]
QR text: `WIFI:T:WPA;S:<name>;P:<password>;;` [I]

### Alternative: constant for everything (also for the official app)
| Address | Official | New |
|---|---|---|
| 0x163690 | EBFFACA6 `bl 0x14E930` | E1A00000 (do not read the stored password) |
| 0x1636BC | E92D4030 | E12FFF1E `bx lr` (no random password) |
| 0x16372C | E92D4070 | E12FFF1E `bx lr` (no iOS password) |
| 0x163928 | 008331F2 | 00833249 (name text) |
| 0x833208 | 65 zero bytes | password + NUL |
| 0x833249 | 65 zero bytes | name + NUL |
| 0x8331FB | 25 | 00, the format "%s%02x%02x%02x" becomes "%s" |

Works in the emulator with and without a stored password. [E] The three texts have no other user. [R] May break the official iOS app. [I]

## 3. DHCP and DNS

- Block sent by 0x2149C: {1, first 192.168.0.3, last 192.168.0.3, DNS flag 0}. Offered: mask /24, router 192.168.0.10, lease 3600 s,
  no DNS option, no domain. [E] One address = one phone. The radio itself accepts 8 stations (0x47FA30 `mov r0,#8`). [R]
- When the phone leaves, the DHCP server restarts, so the single address is free again. [E]
- DNS: 0x353EC8 looks into a table [0xC159D220] that nothing ever fills. Every A question gets rcode 3, every other type rcode 4. [E, R]

### Patch A: tell the phone to use the camera as DNS server
`0x214E0: 03A01000 (moveq r1,#0) -> 03A01001`. Result: option 6 = 192.168.0.10. [E]

### Patch B: answer every name with 192.168.0.10 (all inside the DNS server's own functions, no other user [R])
| Address | Official | New |  | Address | Official | New |
|---|---|---|---|---|---|---|
| 0x353CA0 | 0A00002D | 0A00001F | | 0x353D40 | 128BB001 | E1C010B8 |
| 0x353D24 | E1A01005 | E2870C01 | | 0x353D44 | 1A000004 | E3A010C0 |
| 0x353D28 | E284A004 | E3A01001 | | 0x353D48 | E3A02E11 | E3811CA8 |
| 0x353D2C | E08B020B | E1C010B0 | | 0x353D4C | E086100A | E381140A |
| 0x353D30 | E1A06200 | E1C010B2 | | 0x353D50 | E1A00007 | E580100C |
| 0x353D34 | E086000A | E3A0103C | | 0x353D54 | EBF8E38D | EAFFFFD4 |
| 0x353D38 | EBF8F11E | E5801004 | | **0x354108** | E3800004 | E1A00000 |
| 0x353D3C | E3500000 | E3A01004 | | | | |

0x354108 turns "not implemented" for AAAA and HTTPS questions into "no error, no data", which phones handle better. [E for the reply, I for the phone]
Optional and only together with patch B, accept questions with an EDNS record: 0x353F70 01900002 -> 03500000, 0x353FDC E374000A -> E5C6B00B, 0x353FE0 01D600D2 -> EA000007. [E]

**Would the iPhone open its sign-in window?** Official: no, because it gets no DNS server at all [E for the camera, I for the phone]. With A and B, captive.apple.com becomes
192.168.0.10, and iOS shows whatever the web server returns for /hotspot-detect.html, provided it is not Apple's "Success" text. [I]
The web server must answer that path; today it does not (see net_http.md).

Optional, no router option (the phone keeps mobile data, but see net_phone.md): 0x44C998 EB007156 -> E3A00000. [E]
Do **not** simply widen the address range: the camera keeps one state for all phones; when one of two leaves, state goes to 1 and the other gets no answers. [R]

## 4. Conditions and side effects

| Topic | Finding |
|---|---|
| Battery | no test: none of the 77 RAM words that the start chain reads is a battery value (list: t_reads.py) [E] |
| SD card | state 0x14E780: 1 usable, 0 none, others = problem cards [I for the names]. BLE path demands 1; **0x163858 does not test it** [E] |
| "Forbidden" flag [0xC1514A28] | counter 0x14E7D4(1/0): card removed (0x10071), messages 0x10090 and 0x100A0 (USB [I]), formatting, recording and others. 0 -> 1 also **stops a running hotspot** [E] |
| Connection Mode | only the BLE handlers look at it; the direct call works in "manual" too [E]. Changing it to manual stops the hotspot [R] |
| Mode dial | ignored while on, stored as pending in 0xC09C3068 [E] |
| Bluetooth | started once at message 0x10020, before any menu [R]. The WLAN start reads no Bluetooth state except the two notification flags [E]. Electrical dependence inside the combo chip [U]; official use has the same order, Bluetooth first |
| Live view | stop job when page 0x1D00 opens, start job when the old page returns [E] |
| Sleep, Auto Power OFF | idle timer 0x2681C: 0x267A4 and 0x267D0 return 0 while a network word is set. Neither happens, in all 216 combinations of settings and timer phase [E]. **The battery drains until the user stops it** |
| Keys and touch | flag 0xC15149DA = 1: 0x14983C swallows everything except events 4, 0x39, 0x3A, 0x49, 0x4A, 0x200C0. Event 0x10055 (round key in the text) stops the hotspot [E] |

How it ends: round key (0x14991C); `CloseAP` web command (0x154B30); BLE "OFF" or unpairing; forbidden flag; mode set to manual; page 0x1D00 closed
for another reason (0x185ED8). [R] Phone gone: the hotspot stays on. [E] Time limit: none among the ten callers of 0x1639EC. [R]

Stop chain [E]: 0x1639EC -> GUI event 0x58, worker 0x23D80 -> web server, DNS, DHCP, address, access point, driver task end -> call back 0x1638C4 ->
state 0, GUI event 0x49 {2,2} -> 0x14983C takes the old page from the stack and opens it.

## 5. Starting from our own menu

Calling rules: both functions follow the normal ARM convention, r0-r3 and r12 are lost, no useful return value, about 0x80 bytes of stack
plus the page change. **GUI task only**: they change the page state without a lock and wait on semaphores. From another task post the call
with 0x254E8(r0 = function, r1 = data, r2 = length above 0); the GUI task then runs it. [R, E]

Bluetooth variables that later code reads, all harmless when 0: [0xC1433F98] and [0xC1433F9C] (notifications wanted; 0 = send nothing) and
[0xC1434450] (2 = answer goes to the 6dad protocol). [R] In the direct run no Bluetooth message was sent. [E]

1. Call the routine of section 2 from a **button or tap handler**, like 0x186158 does. Tested from pages 0x0, 0x2100, 0xA00, 0xB00, 0x2200, 0x2700:
   page 0x1D00 opens, stop returns to the same page, stack empty, all state words 0. [E]
2. Draw the QR codes on page 0x1D00 in mode 2 (object 0xC09CCC58, draw 0x185BC0, messages 0x1860F0). Page and stop key then already work.
3. The hotspot is up when [0xC1434548] = 0 and [0xC1434550] = 1. There is **no GUI event** for "up", only {2,3}, {2,4}, {2,2}.
4. Duration of a start: [U]. Fixed waits read in the code: 100 ms, and at least 1 s, at most about 10 s, for the automatic channel. [R]

### What must not be done
- **Start while the state is not 0**: the call reports failure and sets state 0 although the access point keeps running. [E] Always test 0x163A54.
- **Start from a page's open call back (+0x440)**: the outer page draws over page 0x1D00, and after the stop the page opens again and starts the hotspot
  again, endlessly. Deferring with 0x254E8 repairs the picture, not the loop. [E]
- **Leave out 0x1862D4 or clear the page stack**: if the stack is empty when the hotspot stops, flag 0xC15149DA stays 1 and page 0x1D00 stays.
  From then on the camera swallows every key and touch. [E]
- Expect touch on the QR page: 0x400D0 and all other keys are swallowed before the page sees them. [E] The place to let some through is
  0x1498B8 (1A000020 `bne 0x149940`, r2 = event id). [R]

### Run in the emulator
Three times on and off; stop at eight points inside the start; refused parameters; card removal; second press; stop while off: always back to state 0 and the old page. [E]

## 6. Not established

- Anything about the real radio: start time, range, reception of the fixed name, behaviour of the chip when no BLE phone is connected.
- Which phone behaviour follows from "no error, no data"; whether the sign-in window lets the user save photos.
- Whether the official iOS app computes the password itself.
- Meaning of messages 0x10090 / 0x100A0 and of card states 2 to 6 beyond "not usable".

## 7. Scripts (run from the work directory, PYTHONUTF8=1), all in notes/tmp_net_wifi/

| Script | Shows |
|---|---|
| t_start.py [v] | BLE "ON" against direct call, with full log |
| t_client.py api / key | phone joins, leaves, returns; stop by function or key |
| t_wrapper.py | fixed name and password, conditions, start from several pages |
| t_open.py | why not from an open call back |
| t_again.py | repeats, early stop, failures, misuse |
| t_fixed.py | password life cycle and the permanent patch |
| t_apcfg.py | what the radio side makes of name, password, security |
| t_dhcp.py, t_portal.py | DHCP options, official and patched |
| t_dns.py, t_dns2.py | DNS answers, official and patched |
| t_sleep.py, t_reads.py, t_lv.py, t_modal.py | idle timer, conditions read, live view, event filter |
| cpu2_listing.py -> cpu2.lst | listing of the second processor's program |
| fn.py ADDR | function with shared fragments expanded (names in sym.txt) |

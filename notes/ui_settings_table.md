<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/ui/props/settings.md -->

# Settings of the YI M1 as data

Made by make_table.py from measurements in the emulator [E] and the texts of the official program [R]. The complete lists (all shutter times, icons, all camera bytes, scenes) are in settings.json.

Value **n** text [number in the string table]. Order = order of the official page. "Blocked by" = 1597EC says no while that setting is on; "sets others" = the worker changes these properties by itself when the value is set.
Way: A = at once, 15DB34; B = 15A7E0 on the tap, 15CA80 when the page is left; T = switch in the main menu (15A7E0 + 15CA80); D = dial (live 15A0AC, stored 400 ms after the last step). For an own tile A, B and T are the same: 15DB34.
One value for = the dial positions that share the value (a position takes a new value only if it is allowed there; the template has its own set).

## Taking photos

| nr | setting | values | after reset | one value for | allowed in | blocked by | sets others | camera byte: value>byte | page, way | own function |
|---|---|---|---|---|---|---|---|---|---|---|
| 14 | 光圈 / Aperture | 10 .. 320 = F1.0 .. F32 (30 values) | 56 | A M template | A, M (range of the lens) | - | - | C1401088: 35>23 40>28 56>38 80>50 110>6e 220>dc | photo screen, item F, D | dial_step / dial_set(0x14, v, now) |
| 13 | 快门速度 / Shutter | 72 BULB, 77 TIME, 0 = 60s .. 21 = 1s .. 46 = 1/125s .. 50 = 1/250s .. 68 = 1/4000s (all in the json) | 50 | S M template | S, M | Time lapse ON (only 72 77) | 72 -> 0e=2 1a=0 27=0 64=0 | C1401080: 0>00 1>80 2>00 3>80 4>40 5>00 6>c0 7>40 ..; C1401081: 0>87 1>f0 2>5a 3>c3 4>78 5>2d 6>e1 7>5d .. (+2 more) | photo screen, item S, D | dial_step / dial_set(0x13, v, now) |
| 12 | 曝光补偿 / Exposure compensation | 30 = -5 .. 16 = -0.3, 0 = 0, 15 = +0.3 .. 1 = +5 | 0 | P A S template | Auto (0), P, A, S, video | - | - | C1401110: 0>00 1>32 2>2f 3>2b 4>28 5>25 6>21 7>1e .. | photo screen, item EV, D | dial_step / dial_set(0x12, v, now) |
| 05 | 感光度 / ISO | **0** AUTO [88], **1** 100 (扩展) / 100 (Extend) [90], **2** 200 (推荐) / 200 (Recommend) [91], **3** 400 [92], **4** 800 [93], **5** 1600 [94], **6** 3200 [95], **7** 6400 [96], **8** 12800 [97], **9** 25600 [98] | 0 | P A S M | P, A, S, M | HDR ON | - | C1401124: 0>00 1>03 2>04 3>05 4>06 5>07 6>08 7>09 ..; C14011C6: 0>01 1>00 2>00 3>00 4>00 5>00 6>00 7>00 .. | 0700, B | tile_set(5, v) |
| 21 | 上限设置 / Upper limit of ISO AUTO | **7** 400, **6** 800, **5** 1600, **4** 3200, **3** 6400, **2** 12800, **1** 25600 | 4 | all | Auto (4), P, A, S, M, video (4), scenes 0 (4) 1 (4) 2 (4) 3 (4) 4 (4) 5 (4) 6 (4) 7 (4) 8 (4) | - | - | C14109FC: 0>00 1>01 2>02 3>03 4>04 5>05 6>06 7>07 ..; C1410A00: 0>00 1>24 2>1f 3>09 4>08 5>07 6>06 7>05 .. | 0701, A | tile_iso_limit(v) |
| 22 | - / Upper limit of ISO AUTO, second number |  | 2 | all | no table | - | - | C1410A08: 0>00 1>01 2>02 3>03 4>04 5>05 6>00 7>00; C1410A0C: 0>00 1>09 2>08 3>07 4>06 5>05 6>00 7>00 | 0701, A | done by tile_iso_limit |
| 06 | 白平衡 / White balance | **0** 自动 / Auto [1], **1** 晴天 / Sunny [54], **2** 阴影 / Shadow [56], **3** 阴天 / Cloudy [55], **4** 白炽灯 / Incandescent [69], **5** 自定义 / CWB [86] | 0 | Auto P A S M | Auto, P, A, S, M | HDR ON | - | C1401117: 0>00 1>01 2>08 3>04 4>02 5>46; C14011AB: 0>00 1>01 2>01 3>01 4>01 5>01 | 1500, B | tile_white(v, -1) |
| 18 | 自定义 / Colour temperature of CWB | 0 = 2000 K .. 54 = 11500 K (55 values) | 0 | template only | Auto, P, A, S, M, video, scenes | - | - | - | 1500, A | tile_white(5, index) |
| 10 | 测光模式 / Metering | **1** 多区域测光 / Multi Metering [49], **0** 点测光 / Spot Metering [48], **2** 中央重点测光 / Center Weighted Metering [47] | 1 | P A S M | P, A, S, M | - | - | C1401118: 0>03 1>05 2>02; C14011BC: 0>01 1>02 2>03 | 0E00, A | tile_set(0x10, v) |
| 09 | 对焦模式 / Focus mode | **0** 单次自动对焦 / Single Auto Focus [79], **1** 连续自动对焦 / Continuous Auto Focus [75], **2** 手动对焦 / Manual Focus [60] | 0 | all | Auto, P, A, S, M, video (0 2), scenes 0 1 2 3 4 5 7 8 6 (0 2) | Time lapse ON (only 1) | 1 -> 0b=0 | C140117C: 0>01 1>00 | 0C00, A | tile_focus(0..3) |
| 0B | 手动对焦 / Manual focus | **0** 关 / OFF [2], **1** 开 / ON [71] | 0 | all | Auto, P, A, S, M, video, scenes | - | 1 -> 09=2 0a=0 19=1 1a=0 | C1401116: 0>00 1>02; C14011A3: 0>03 1>00 (+1 more) | 0C00, A | tile_focus(2 or 3) |
| 0D | 峰值对焦 / Peaking | **0** 关 / OFF [2], **1** 开 / ON [71] | 0 | Auto P A S M scene template | Auto, P, A, S, M, scenes | - | - | - | 0C00, A | tile_focus(3) |
| 1A | 触屏拍摄 / Touch shooting | **0** 关 / OFF [2], **1** 开 / ON [71] | 0 | Auto P A S M scene template | Auto, P, A, S, M, scenes | Shutter BULB; Shutter TIME | 1 -> 09=0 0b=0 | - | 0B00 tile 4, T | tile_switch(0x1A, on) |
| 19 | 脸部识别 / Face detection | **0** 开 / ON [71], **1** 关 / OFF [2] | 0 | all | Auto, P, A, S, M, scenes | - | - | C14011A3: 0>03 1>00 | 0B00 tile 5, T | tile_switch(0x19, on) |
| 0A | AF辅助灯 / AF lamp | **0** 关 / OFF [2], **1** 开 / ON [71] | 1 | all | Auto, P, A, S, M, video, scenes | Manual focus ON | - | C14011A4: 0>00 1>01 | 0B00 tile 18, T | tile_switch(0x0A, on) |
| 64 | 连拍自拍 / Drive | **0** 单张拍摄 / Single [70], **1** 连续拍摄 / Continuous [74], **2** 包围拍摄 / AE/WB BKT [57] | 0 | Auto P A S M scene | Auto (0..1), P, A, S, M, scenes 0 (0..1) 1 (0..1) 2 (0..1) 3 (0) 4 (0) 5 (0) 6 (0) 7 (0..1) 8 (0..1) | HDR ON; Exposure bracketing 3F 0.3EV; White balance bracketing 3F 2S; Time lapse ON; Picture size 8160×6120 (Interpolation) (only 1); Shutter BULB; Shutter TIME | 1 -> 27=0 | C1401120: 0>00 1>01; C1401133: 0>00 1>01 (+1 more) | 1000, A | tile_drive(0 or 1) |
| 27 | 连拍自拍 / Self timer | **0** 关 / OFF [2], **1** 2秒延时拍摄 / 2 Seconds Delay [4], **2** 10秒延时拍摄 / 10 Seconds Delay [3] | 0 | Auto P A S M scene | Auto, P, A, S, M, scenes 0 1 3 4 5 6 7 8 | HDR ON; Exposure bracketing 3F 0.3EV; White balance bracketing 3F 2S; Time lapse ON; Shutter BULB; Shutter TIME | 2 -> 64=0 | C1401112: 0>00 1>02 2>03 | 1000, A | tile_drive(2 or 3) |
| 28 | 连拍自拍 / Photos per self timer run | **1** 拍摄1张 / 1 photo [324], **2** 拍摄2张 / 2 photos [325], **3** 拍摄3张 / 3 photos [326] | 1 | all | Auto, P, A, S, M, video, scenes 0 1 7 8 | Picture size 8160×6120 (Interpolation) | - | C14E11C5: 1>01 2>02 3>03 | 1000, A | tile_set(0x28, v) |
| 03 | 画幅比例 / Aspect | **0** 4:3, **2** 3:2, **1** 16:9, **3** 1:1 | 0 | Auto P A S M scene | Auto, P, A, S, M, scenes | File format RAW; File format RAW+JPG; Picture size 8160×6120 (Interpolation) | 1 -> 1b=1; 3 -> 1b=3 | C14011CC: 0>00 1>02 2>01 3>03 | 1200, A | tile_set(3, v) |
| 02 | 画质设定 / Picture size | **0** 8160×6120 (插值) / 8160×6120 (Interpolation) [5], **2** 5184×3888 [6], **3** 4608×3456 [10], **5** 3200×2400 [14], **6** 1920×1440 [18], **7** 640×480 [22] | 2 | Auto P A S M scene template | Auto, P, A, S, M, scenes | HDR ON (only 0); Exposure bracketing 3F 0.3EV (only 0); White balance bracketing 3F 2S (only 0); Time lapse ON (only 6..7); File format RAW; File format RAW+JPG | 0 -> 03=0 1b=0 28=1 64=0 | C140113D: 0>10 2>0e 3>0d 5>06 6>04 7>01 | 1B00, B | tile_set(2, v) |
| 01 | 文件格式 / JPEG quality | **0** 正常 / Normal [40], **1** 精细 / Fine [39], **2** 超精细 / Super Fine [41] | 2 | all | Auto, P, A, S, M, video (0..2), scenes | - | - | C1401078: 0>01 1>02 2>03 3>02 4>02 5>02 6>02 | 0F00, A | tile_format(0..2, 4..6) |
| 08 | 文件格式 / File format | **0** JPG, **1** RAW, **2** RAW+JPG | 0 | Auto P A S M scene template | Auto, P, A, S, M, video (0), scenes | HDR ON (only 1..2); White balance bracketing 3F 2S (only 1..2) | 1 -> 02=2 03=0 1b=0 1e=0; 2 -> 02=2 03=0 1b=0 1e=0 | C1401190: 0>00 1>01 2>02 | 0F00, A | tile_format(0..6) |
| 0E | 闪光设置 / Flash | **0** 自动 / Auto [1], **1** 开 / ON [71], **2** 关 / OFF [2], **3** 慢速同步 / Slow Sync [80] | 2 | Auto P A S M scene | Auto, P, A, S (1..3), M (1..3), scenes 0 2 (0 2) 7 (0 2) 8 (0 2) | HDR ON; Shutter BULB; Shutter TIME | 1 -> 13=46 | C1401090: 0>00 1>01 2>02 3>01; C1401114: 0>00 1>00 2>00 3>01 (+1 more) | 0D00, B | tile_set(0x0E, v) |
| 69 | 色彩模式 / Colour (film look) | **0** 标准 / Standard [87], **2** 人像 / Portrait [99], **1** 鲜艳 / Vivid [100], **3** 黑白 / Natural B&W [101], **4** 高反差黑白 / H contrast B&W [102] | 0 | Auto P A S M | Auto, P, A, S, M | - | 3 -> 64=0 6b=0 | C140108C: 0>00 1>18 2>27 3>01 4>26 5>00 | 1A00, A | tile_set(0x69, v) |
| 65 | 高动态范围 / HDR | **0** 关 / OFF [2], **1** 开 / ON [71] | 0 | P A S M | P, A, S, M | File format RAW; File format RAW+JPG | 1 -> 02=2 05=2 06=0 0e=2 15=0 1e=0 27=0 64=0 6a=0 6b=0 | C1401124: 0>00 1>04; C140112D: 0>7f 1>31 (+1 more) | 0B00 tile 6, T | tile_switch(0x65, on) |
| 6A | 自动曝光包围 / Exposure bracketing | **0** 关 / OFF [2], **4** 3F 0.3EV [302], **5** 3F 0.7EV [303], **6** 3F 1.0EV [304] | 0 | P A S | P, A, S | - | 4 -> 02=2 05=0 15=0 27=0 64=2 65=0 6b=0 | C1401120: 0>00 1>01 2>01 3>01 4>01 5>01 6>01; C1401133: 0>00 1>03 2>03 3>03 4>03 5>03 6>03 | 1C00, A | tile_set(0x6A, v) |
| 6B | 白平衡包围 / White balance bracketing | **0** 关 / OFF [2], **1** 3F 2S [305], **2** 3F 4S [306], **3** 3F 6S [307] | 0 | P A S M | P, A, S, M | File format RAW; File format RAW+JPG; Colour (film look) Natural B&W; Colour (film look) H contrast B&W | 1 -> 02=2 05=0 15=0 64=2 65=0 6a=0 | C1401120: 0>00 1>01 2>01 3>01; C1401133: 0>00 1>03 2>03 3>03 | 1C00, A | tile_set(0x6B, v) |
| 15 | 延时摄影 / Time lapse | **0** 关 / OFF [2], **1** 开 / ON [71] | 0 | P A S M | P, A, S, M | - | 1 -> 02=2 05=0 09=0 13=0 27=0 64=0 65=0 6a=0 6b=0 | C140119D: 0>01 1>00 | 1100, A | tile_set(0x15, v) |
| 16 | 间隔时间 / Time lapse movie: interval | **0** 0.5s, **1** 1s, **2** 2s, **3** 3s, **4** 5s, **5** 6s, **6** 10s, **7** 12s, **8** 30s, **9** 60s | 0 | P A S M | P, A, S, M while 15 = 1, then any number is accepted: check it yourself | - | - | - | 1100, A | tile_set(0x16, v) while 15 = 1 and movie |
| 17 | 连续拍摄时间 / Time lapse movie: duration | **0** 30min, **1** 1h, **2** 2h, **3** 4h, **4** 8h, **5** 12h, **6** 18h, **7** 24h | 0 | P A S M | P, A, S, M while 15 = 1, then any number is accepted: check it yourself | - | - | - | 1100, A | tile_set(0x17, v) while 15 = 1 and movie |
| 1C | 视频设置 / Time lapse movie: size | **0** 3840x2160 30P, **1** 2048x1536 30P, **2** 1920x1080 30P, **3** 1280x720 30P | 0 | P A S M | P, A, S, M while 15 = 1 and kind = movie (word C1514A38 = 1), then any number is accepted: check it yourself | - | - | - | 1100, A | tile_set(0x1C, v) while 15 = 1 and movie |
| 6E | 自动回放 / Review time | **0** 关闭自动回放 / Auto playback OFF [168], **1** 自动回放0.5秒 / Auto playback 0.5 Second [169], **2** 自动回放1秒 / Auto playback 1 Second [170], **3** 自动回放2秒 / Auto playback 2 Seconds [171], **4** 自动回放3秒 / Auto playback 3 Seconds [172], **5** 自动回放5秒 / Auto playback 5 Seconds [173] | 1 | one value | Auto, P, A, S, M, video, scenes | Time lapse ON | - | C1401134: 0>00 1>01 2>02 3>03 4>04 5>06 | 1400, A | tile_set(0x6E, v) |
| 1E | 添加日期水印 / Date on the photo (official) | **0** 关 / OFF [2], **1** 仅日期 / Date Only [277], **2** 日期与时间 / Date/Time [143] | 0 | all | Auto, P, A, S, M, scenes | HDR ON; File format RAW; File format RAW+JPG | - | C1401193: 0>00 1>01 2>02 | 1801, A | tile_set(0x1E, v) |
| - | 构图线 / Grid lines | **0** 关 / OFF [2], **1** 三分法 / Trichotomy [314], **2** 十字线 / Cross Line [353], **3** 对角线 / Diagonal Line [354], **4** 天地线 / Heaven and Earth wire [313] | 0 | all | everywhere | - | - | word C151493C | 2900, word | tile_grid(k) |

- **14** Aperture: value = F number x 10. List u16 at C14253B8. The lens gives the range: first index s16 C1514780, end index s16 C1514782 (the last allowed one is one less); byte C09B7EEB = 0: no lens. The capability table knows no limits here, 1597EC says yes to everything: always check against the range
- **13** Shutter: order of the dial: u32 table 61A374, 57 codes (TIME, BULB, 60s .. 1/4000s). End stops are in the dial code 12CEB4, not in 1597EC: BULB and TIME only in M and not with time lapse, HDR not slower than 1 s, flash on or auto not faster than 1/125 s. S, M and the template share the value: BULB set in S would land in M
- **12** Exposure compensation: order of the dial: u32 table 619D54, 31 codes, index 15 = 0. The number is a code: 0 = 0 EV, 1 = +5 EV .. 15 = +0.3, 16 = -0.3 .. 30 = -5. After quick steps the official dial does not store the last value in the flash (dial_tick does)
- **05** ISO: quick panel of the photo screen: way A
- **21** Upper limit of ISO AUTO: the page also sets 22 (upper limit for movies) with 15DD60: 22 = max(21, 3) - 2
- **22** Upper limit of ISO AUTO, second number: follows 21. 22 = 1 means ISO 6400
- **06** White balance: arrows in the row CWB: way A (6 = 5, then 18)
- **18** Colour temperature of CWB: works only while 06 = 5
- **10** Metering: short names: texts 52, 51, 50
- **09** Focus mode: 2 is never set by hand: manual focus is 0B = 1, the worker then writes 2 here
- **0B** Manual focus: before it: 15E980 and the AF lamp value into C09B972C (only if that is -1)
- **0D** Peaking: only with manual focus
- **1A** Touch shooting: on: 15E9B8 first
- **19** Face detection: 0 = ON. A tap on the picture and the Q key switch it off
- **64** Drive: 2 = bracketing, written by the worker only
- **27** Self timer: stays on after switching off and on
- **03** Aspect: after it the photo screen needs open_page(CTX, 0): picture rectangle C15147D0.. is set by the enter function only. The page shows sizes (texts 6..26 depend on 02)
- **02** Picture size: 0 = 50 megapixels, interpolated; goes back to 2 at every start. Texts shown are for 4:3
- **01** JPEG quality: value 3 is allowed, but no page offers it
- **08** File format: texts of the seven rows: 40 39 41 42 321 322 323
- **0E** Flash: the page offers 0..2 only; 3 = slow sync and 4 = red eye (not allowed) exist in the names for the phone. Flash compensation does not exist
- **69** Colour (film look): our films use their own way (look.c, roll.c): do not offer it twice. 5 = same as 0
- **65** HDR: back to 0 at every start. HDR sets ISO 200 and gives the old ISO back when it is switched off, but not when the camera is switched off: then ISO stays at 200
- **6A** Exposure bracketing: 1..3 are allowed but no page offers them. Back to 0 at every start (with drive 64 = 0)
- **6B** White balance bracketing: back to 0 at every start; clear 27 first (the worker forgets it)
- **15** Time lapse: back to 0 at every start. Number, interval, delay, photo or movie are plain words, see the recipe
- **16** Time lapse movie: interval: allowed only while 15 = 1
- **17** Time lapse movie: duration: allowed only while 15 = 1
- **1E** Date on the photo (official): two arrows in the last row of the date page 1801, compared with a finger there. Burnt in by the official program; our own date stamp is a different thing: only one of the two may be on

## Basic set-up

| nr | setting | values | after reset | one value for | allowed in | blocked by | sets others | camera byte: value>byte | page, way | own function |
|---|---|---|---|---|---|---|---|---|---|---|
| 26 | Live View直方图 / Live histogram | **0** 关 / OFF [2], **1** 开 / ON [71] | 1 | all | Auto, P, A, S, M, scenes | - | - | - | 1800, A | tile_set(0x26, v) |
| 04 | 色彩空间 / Colour space | **0** sRGB, **1** AdobeRGB | 0 | all | Auto, P, A, S, M, video, scenes | - | - | C14C7D74: 0>00 1>01 | 1800, A | tile_set(4, v) |
| 7E | 快门声音 / Shutter sound | **0** 关 / OFF [2], **1** 低 / Low [222], **2** 高 / High [220] | 0 | one value | Auto, P, A, S, M, video, scenes | - | - | C14C7B07: 0>00 1>01 2>03; C14C7D30: 0>00 1>01 2>03 (+1 more) | 1800, A | tile_set(0x7E, v) |
| 7F | 系统操作音 / Sound of the keys | **0** 关 / OFF [2], **1** 低 / Low [222], **2** 高 / High [220] | 1 | one value | Auto, P, A, S, M, video, scenes | - | - | C14C7B0A: 0>00 1>01 2>05 | 1800, A | tile_set(0x7F, v) |
| 7D | 待机休眠 / Sleep (screen off) | **0** 关 / OFF [2], **1** 30秒 / 30 Sec [204], **2** 1分钟 / 1 Min [205], **3** 3分钟 / 3 Min [206], **4** 5分钟 / 5 Min [207], **5** 10分钟 / 10 Min [208] | 2 | one value | Auto, P, A, S, M, video, scenes | - | - | C14E1198: 0>00 1>04 2>05 3>06 4>07 5>08; C1514730: 0>03 1>01 2>01 3>01 4>01 5>01 | 1800, A | tile_set(0x7D, v) |
| 7C | 自动关闭电源 / Power off by itself | **0** 关 / OFF [2], **3** 10分钟 / 10 Min [208], **4** 30分钟 / 30 Min [209], **5** 1小时 / 1h [210], **6** 4小时 / 4h [211] | 4 | one value | Auto, P, A, S, M, video, scenes | - | - | C14109F8: 0>06 1>05 2>00 3>01 4>02 5>03 6>04; C1514730: 0>03 1>01 2>01 3>01 4>01 5>01 6>01 | 1800, A | tile_set(0x7C, v) |
| 80 | 屏幕亮度调整 / Brightness of the screen | **0** -3, **1** -2, **2** -1, **3** 0, **4** +1, **5** +2, **6** +3 | 3 | one value | everywhere, any number is accepted: check it yourself | - | - | C140110A: 0>06 1>05 2>04 3>03 4>02 5>01 6>00 7>03 | 1800, A | tile_set(0x80, v) |
| 79 | 语言 / Language | **1** 简体中文 [145], **2** 繁體中文 [146] | 1 | one value | Auto, P, A, S, M, video, scenes | - | - | C140110F: 0>00 1>01 2>02 3>03 4>04 5>05 6>06 7>07 .. | 1800, A | tile_set(0x79, 1 or 2) |

- **7C** Power off by itself: 1 and 2 are allowed but no page offers them
- **79** Language: every text on the screen has to be drawn again. The numbers 0 English, 5 Francais, 6 Deutsch, 7 Espanol, 11 Italiano exist, but the Chinese camera goes back to 1 at the next start (15DB58)

## Mode

| nr | setting | values | after reset | one value for | allowed in | blocked by | sets others | camera byte: value>byte | page, way | own function |
|---|---|---|---|---|---|---|---|---|---|---|
| 67 | 场景 / Scene | **0** 人像 / Portrait [99], **1** 风景 / Landscape [126], **2** 运动 / Sport [125], **3** 夜景人像 / Night+Portrait [127], **4** 烛光 / Candle [128], **5** 日落 / Sunset [129], **6** 焰火 / Fireworks [130], **7** 沙滩 / Beach [131], **8** 雪地 / Snow [132] | 0 | scene | dial position scene; 1597EC accepts any number at any position: check it yourself | - | - | C140112D: 0>02 1>05 2>01 3>08 4>11 5>0f 6>0a 7>0d .. | 1E00, A | tile_set(0x67, v) |
| 0F | 拍摄模式: / Mode (P A S M inside a template) | **0** Auto, **1** P, **2** A, **3** S, **4** M, **5** Scene | - | - | Auto (0), P (1), A (2), S (3), M (4), video, scenes 0 (0) 1 (0) 2 (0) 3 (0) 4 (0) 5 (0) 6 (0) 7 (0) 8 (0) | - | - | - | -, - | never |

- **67** Scene: dial position scene only
- **0F** Mode (P A S M inside a template): the mode comes from the dial, event 200C0

## Movies

| nr | setting | values | after reset | one value for | allowed in | blocked by | sets others | camera byte: value>byte | page, way | own function |
|---|---|---|---|---|---|---|---|---|---|---|
| 66 | 视频设置 / Movie size | **0** 3840×2160 30P [28], **4** 2048×1536 30P [29], **5** 1920×1080 60P [30], **6** 1920×1080 30P [31], **7** 1920×1080 24P [32], **8** 1280×720 60P [33], **9** 1280×720 30P [34], **10** 1280×720 24P [35], **11** 640×480 240P [36] | 0 | all | Auto, P, A, S, M, video, scenes | - | - | C140107C: 0>c3 4>07 5>50 6>50 7>50 8>3f 9>3f 10>3f ..; C14010AC: 0>c3 4>07 5>50 6>50 7>50 8>3f 9>3f 10>3f .. (+3 more) | 1700, B | official page |
| 07 | 视频防抖 / Movie stabiliser | **0** 开 / ON [71], **1** 关 / OFF [2] | 1 | all | Auto, P, A, S, M, video, scenes | - | - | C14C7D42: 0>01 1>00 | 0B00 tile 21, T | tile_switch(7, on) |
| 2A | 录音功能 / Sound recording | **0** 关 / OFF [2], **1** 开 / ON [71] | 1 | all | Auto, P, A, S, M, video, scenes | - | - | C14C7D66: 0>00 1>01 | 3100, A | tile_set(0x2A, v) |
| 2B | 音量大小 / Recording level | **0** 1, **1** 2, **2** 3, **3** 4, **4** 5 | 4 | all | Auto, P, A, S, M, video, scenes | - | - | C14C7D67: 0>00 1>01 2>02 3>03 4>04 | 3100, A | tile_set(0x2B, v) |
| 2C | 风噪消减 / Wind noise filter | **0** 关 / OFF [2], **1** 开 / ON [71] | 0 | all | Auto, P, A, S, M, video, scenes | - | - | - | 3100, A | tile_set(0x2C, v) |

- **66** Movie size: changes sensor mode and buffers of the video system
- **07** Movie stabiliser: 0 = ON

## Internal

| nr | setting | values | after reset | one value for | allowed in | blocked by | sets others | camera byte: value>byte | page, way | own function |
|---|---|---|---|---|---|---|---|---|---|---|
| 1B | - / Aspect, copy for the live picture | **0** 4:3, **2** 3:2, **1** 16:9, **3** 1:1 | 0 | Auto P A S M scene | Auto, P, A, S, M, scenes | - | - | - | -, - | never |

- **1B** Aspect, copy for the live picture: follows 03

## Time lapse numbers (plain words, not properties)

| what | word | function | page | start value |
|---|---|---|---|---|
| Time lapse: number of photos | C09C1CF0 | 14EFE4(1..9999) | 2B00 | 99 |
| Time lapse: interval, seconds | C09C1CF4 | 14EFB4(n > 0) | 2C00 | 1 |
| Time lapse: delay, seconds | C1514A34 | 14EFCC(n >= 0) | 2D00 | 0 |
| Time lapse: photos or movie | C1514A38 | 14F004(k), then 15CA80(15) | 1100 | 0 |

## Not in the camera

- Flash compensation: no text, no page, no property
- Electronic level: no text, no page, no property
- Focus area: no property. A tap sets it: 15E91C(1, x, y), 15EAB8(2, x, y); fields of 60 x 40 pixels

## Other property numbers

- 0C: never allowed (mask empty)
- 2D: the auto focus mode to come back to after manual focus
- 6C: no page, camera byte C1401119
- 6D: no page, camera byte C14C7D77
- 6F: no page
- 71: no page, no camera byte
- 72: no page, camera byte C14E11B7
- 7A: date sent by the phone
- 81: live way only
- 82: live way only
- 83: grid lines in the menu records only; the real value is the word C151493C

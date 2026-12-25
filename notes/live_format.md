<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/live_format.md -->

# Live Photo from the M1: what phones accept (format, import routes, browser part)

Marks: [E] run here on the PC, [R] read in code, data, a specification or a header dump, [I] inferred, [S] web source (list at the end),
[U] not established. **Nothing here was tried on a real iPhone or Android phone.** Most import reports come from converter web sites and
hobby projects; Apple documents none of the file routes.

## 0. Answer

1. **iPhone: yes, but not by itself.** A Live Photo is always a pair (JPEG or HEIC + QuickTime MOV with the same identifier). There is no
   single file a camera could write that Photos shows as a Live Photo. Every route without an app needs some taps on the phone. [S]
2. **The pair can be made without a PC.** The browser of the phone can build it from the camera's ordinary JPEG and MP4. Done and tested as
   JavaScript, 9 KB without comments, 4 KB gzipped, no HTTPS-only function. [E]
3. **Best reported last step on a phone alone:** the page offers `IMG_0001.pvt.zip`; Safari saves it to Files; tap the zip, open the
   `.pvt`, tap **the name at the top**, "Save to Photos". One converter site lists this as tested on iOS 26.6.1 and 27 (JPEG + H.264);
   iOS 17 and 18 are "pending" there. [S1, S2] About five taps per picture.
4. **Do not rely on** saving JPG and MOV as two items: sources contradict each other. [S1, S2, S3, S4, S5]
5. **Android is easier:** one JPEG with the MP4 behind it is a normal download that Google Photos and most makers' galleries play. [S6]
6. **Before any firmware work, try the test kit** `notes/tmp_live_format/kit/` on an iPhone (10 minutes, section 7).

## 1. iPhone: what Photos needs

| Part | Requirement | Mark |
|---|---|---|
| Still | JPEG or HEIC with an Apple maker note, tag 0x0011 = identifier (a UUID as text) | [S7, S8] |
| Video | QuickTime MOV with metadata key `com.apple.quicktime.content.identifier` = the same text | [S7, S8] |
| Video | a timed metadata track with one `com.apple.quicktime.still-image-time` sample. Almost every working tool writes it; without it the pair may load but behave badly | [S8] |
| Codec | H.264 (`avc1`) or HEVC (`hvc1`). No report of anything else | [S1, S2] |
| Motion JPEG | [U]. No source for or against in a Live Photo. Apple listed it for the iPhone 4 (in .avi only); the iPhone 17 page lists HEVC, H.264, AV1 | [S9, S10] |
| Length | 2 to 3 s is safe. One tool accepts 0.5 to 20 s, another warns that Photos is unreliable above about 5 s | [S1, S2] |
| Sound | optional. Both silent and AAC files are reported to work | [S1, S8] |
| Size | no minimum found [U]. Tools keep the video at or below 1920 pixels. Same picture shape as the photo avoids a jump [I] | [S2] |
| Names | same base name, `.JPG` and `.MOV`. A still called `.jpeg` failed on iOS 27.0.1 in one app | [S11] |
| Order in MOV | index (`moov`) at the end is fine, iPhone files have it there too | [S12] |

Known bug: on **iOS 26.6.2** saving JPEG + MOV fails (PHPhotosErrorDomain 3302) while HEIC/HEVC + MOV works; not in 27.0 RC. [S13]
It was reported for apps; the Files route may be hit too [I]. The phone should run iOS 27.

A warning from one project: a hand-written metadata track was ignored by AVFoundation (error 3302). [S14] The track used here is the
572 byte constant from gif-to-livephoto-py, which agrees box by box with a file written by AVFoundation.

## 2. iPhone: import routes

| Route | Result | Evidence |
|---|---|---|
| Safari download of `.pvt.zip`, Files, name menu, Save to Photos | **works according to two converter sites**, one with a device table (iOS 26.6.1, 27). Not the Share button: that saves only the still | [S1, S2] |
| Zip with two loose files, select both, Share, "Save 2 Items" | **contradictory.** Yes: ezgif, lullpane. No or "can split": 10015.io, auto-one.cn, LivePhotoPro | [S1-S5] |
| `.livp` opened in Files | unreliable: ezgif says iOS cannot save it; other sites say it can | [S3] |
| AirDrop of a `.pvt` from a Mac | works, three independent projects; `metadata.plist` inside is required | [S15, S16, S17] |
| AirDrop of the two loose files | arrives as photo + separate video | [S15, S17, S18] |
| **SD card or camera by cable: Photos > Collections > Devices > Import** | **not proven.** The importer class in Apple's framework has `isLivePhoto`, `videoComplement`, `isVideoComplementOf:` and `performAdditionalLivePhotoChecksOnImageAsset:` [R, S19], so it does pair files [I]. One user report says yes (DCIM in the root, names starting with IMG_). Apple only says that renamed or copied files may not import, nothing about Live Photos | [S19, S20] |
| `navigator.share` with both files | not available on the camera's http page (secure context only) [R]; also ends in "Save 2 Items" | [S21, S22] |
| Shortcuts | no built-in action that makes one. The free app "Actions" (iOS 26 or later) adds "Make Live Photo from Video": **a video only**, one of its frames becomes the still. Fits design C, not A or B. Whether "Save to Photo Album" keeps a `.pvt` is [U] | [S23] |
| Mac: import both files into Photos | pairs them, iCloud brings them to the phone | [S18, S24] |
| Windows: i4 Tools (爱思助手) by cable, "导入实况照片" | imports JPG + MOV pairs with equal names, also whole folders | [S25] |
| Windows: iCloud | iCloud.com took only the still (old report); iCloud for Windows is [U] | [S26] |
| An app that uses PhotoKit (`.photo` + `.pairedVideo`) | the only route Apple documents | Apple PhotoKit |

**Certain** (documented by Apple or by the maker of the tool): an app with PhotoKit, Mac Photos, i4 Tools. **Reported to work:** `.pvt.zip` in
Files, `.pvt` by AirDrop. **Contradictory:** two loose files, `.livp`. **Untested by anyone I found for sure:** card import.
macOS Image Capture only copies files into a folder, it makes no Live Photo [I].

## 3. Android

- One file: JPEG, XMP in an APP1 segment, MP4 appended unchanged. Google's specification 1.0 asks for `MotionPhoto=1`, `MotionPhotoVersion=1`,
  `MotionPhotoPresentationTimestampUs`, a `Container:Directory` with a `Primary` and a `MotionPhoto` item (the second with its `Length`), a name
  ending in `MP.jpg`, and AVC, HEVC or AV1 video. **Motion JPEG is not allowed.** [S6]
- `make_pair.py` writes exactly that plus the older `MicroVideo*` names. [E: file structure]
- Makers: Google, Samsung: this format. Xiaomi: HyperOS 3 needs only this XMP; older versions used `MicroVideo*` (and EXIF 0x8897 by some
  reports). OPPO: gallery also wants EXIF UserComment `oplus_8388608`. vivo, Honor, Huawei: own markers; Huawei is said to search for the
  MP4 itself. All from hobby projects, no phone tested by us. [S27, S28, S29, S30]
- **iPhones do not read this file:** Photos shows only the still. [S31] Google Photos on iOS is said to play it and to save it back as a
  Live Photo (old forum report [S32]).
- WeChat Moments: iOS since September 2024, Android since 8.0.58 (April 2025), brand by brand. Xiaohongshu: iOS, and Android on OPPO, vivo,
  iQOO models. Both take the Live Photo from the phone's album, so the import above comes first [I]. [S33, S34]

## 4. The page in Safari on plain http

Works without HTTPS: XMLHttpRequest, Blob, TextEncoder, `crypto.getRandomValues`, `<a download>` (iOS 13+), canvas, and by specification
MediaRecorder and `canvas.captureStream`. Not available: `navigator.share`, WebCodecs, `crypto.randomUUID`. [R, S21, S22, S35, S36, S37]

- **Tested in node [E]:** `make_pair.js` gives the same bytes as `make_pair.py` in 30 combinations (5 EXIF layouts x 3 MP4 layouts x 2 settings).
- Speed and memory [E, PC]: 10 MB photo + 25 MB clip packed in 0.2 to 0.5 s; node stood at 240 MB after three such runs. Should be no
  problem for an iPhone [I]; the Wi-Fi transfer will take far longer.
- Risk: `blob:` downloads broke once in iOS 17.4.1 and were repaired in 17.5 [S38]. Fallback: the camera sends the zip itself with
  `Content-Disposition: attachment`.

**Design A (JPEG frames) needs one more step**, because phones want H.264:
- (a) in the browser: draw the frames on a canvas, record with MediaRecorder, make a normal MOV of it. `frames.js` (6 KB) does it. The part
  "fragmented MP4 to normal MOV" is tested [E], the recording in Safari is [U].
- (b) no conversion: a MOV with the JPEG frames as they are. Built and decodable [E], whether iOS accepts it is [U]: kit file 0007.

## 5. What the camera must write

**Level 0, recommended first: nothing special.** Ordinary JPEG + ordinary MP4 (H.264, AAC or silent, 2 to 3 s), linked by name or number.
Identifier, MOV and package are made in the browser.

**Level 1, pairing inside the camera** (only useful for card or cable import, and only if kit file 0004 proves that route):
- Names `IMG_0001.JPG` + `IMG_0001.MOV` in one folder below `\DCIM`.
- JPEG: EXIF tag 0x927C = these 69 bytes: `"Apple iOS" 00 00 01 "MM" 0001 0011 0002 00000025 00000020 00000000`, 36 characters, `00`.
- MOV: the camera writes `ftyp`, `mdat`, then `moov` last [R], so the file can be finished by **appending**: [E]
  - in place, 24 bytes: `ftyp` contents to `"qt  " 00000200 "qt  " "qt  "`, `moov` size, next track number in `mvhd`
  - appended, 773 bytes: still-image-time track (584, or 572 for time 0), identifier box (172), `mdat` with the 9 byte sample
    `00000009 00000001 FF` (17). `append_only()` in `make_kit.py` is the recipe. The checker `verify.py` accepts the result.
- Firmware pointers [R]: 0x32F37C `cmp r1,#1` chooses brand `qt  ` (0x71742020, minor 0x20070900) or `mp42`, value from `[fp+0xDC]`;
  box table with 25 records of 24 bytes at 0xC09E0094; private box `XIAO` in `udta`, writer 0x34EC94.

**Shape:** the M1 photo is 4:3 (or as set), a movie is 16:9 and may be cropped. The Live Photo will jump when it starts to play [I].
Taking the photo in 16:9 reduces this.

### Recommendation
- **iPhone:** page button "实况" -> `IMG_0001.pvt.zip` -> Files -> `.pvt` -> name menu -> Save to Photos.
- **Android:** same button -> `IMG_0001MP.jpg` -> normal download.
- **Design C** has the shortest iPhone path if the user installs "Actions": one Shortcut could fetch the clip and make the Live Photo [I, U].

## 6. File proof (`notes/tmp_live_format/`)

| File | Purpose |
|---|---|
| `make_pair.py` | JPEG + MP4 -> .JPG, .MOV, .livp, .zip, .pvt.zip, Android MP.jpg. Standard library only, nothing re-encoded |
| `make_pair.js` | the same for the web page, 11 KB with comments |
| `frames.js` | design A: frames to MOV |
| `camera_mux.py`, `test_pair.py`, `test_js.mjs`, `test_frames.*`, `speed.mjs` | tests, run `test_pair.py NODE.EXE` first; the MP4 test files copy the camera's box order |
| `make_kit.py`, `kit/` | files for the phone test |

Results [E]: all EXIF fields and the thumbnail kept, image data unchanged; `mdat` byte for byte at the same place, so no offset table is
touched; decoded frames and sound identical; checker `verify.py`: 16 passed, 0 failed, 1 warning (index at the end, harmless).
Test pictures were synthetic: **no real M1 JPEG or MP4 was available**, a real one must be run once.

## 7. Phone test (synthetic colour bars with a counter, 2 s, beep)

Copy `kit/` to iCloud Drive or send the files as documents, not through a chat app that converts them.

| File | Do | Tells us |
|---|---|---|
| `IMG_0001.pvt.zip` | Files: tap, open, name at the top, Save to Photos, long press in Photos | the recommended route |
| `IMG_0002.pvt.zip` | same (silent, still = first frame) | if 0001 fails: is it sound or cover time? |
| `IMG_0007_MJPEG.pvt.zip` | same | can design A skip the conversion? |
| `IMG_0008_append.pvt.zip` | same | is the append-only file good enough for the camera? |
| `IMG_0003.zip` | unzip, select both, Share, Save 2 Items | settles the contradiction |
| `IMG_0005.livp` | open in Files, try to save | same |
| `DCIM/100APPLE/IMG_0004.*` | copy to an empty SD card, card reader, Photos > Devices > Import | is pairing in the camera worth it? |
| `IMG_0006MP.jpg` | Android phone, gallery or Google Photos | Android |

If 0001 and 0002 both fail: next try EXIF Make = "Apple", then HEIC (cannot be made by the camera or this script).

## 8. Corrections to earlier assumptions

- "Only the PC can combine" is wrong: the phone's browser can [E], and the camera could append the MOV part [E for the file].
- The `.pvt.zip` route was missing; `.livp` in Files was ranked too high.
- `content.identifier` is 38 characters long, so key_size is 46, not 40 / 48.

## 9. Sources

S1 livephotopro.com, /live-photo-maker · S2 10015.io/tools/video-to-live-photo · S3 ezgif.com/video-to-livephoto, /gif-to-livephoto ·
S4 lullpane.com/guides/save-live-photo-from-zip · S5 auto-one.cn · S6 developer.android.com/media/platform/motion-photo-format ·
S7 github.com/leolovehua/livephoto-kit · S8 pypi.org/project/gif-to-livephoto · S9 support.apple.com/en-us/112562 (iPhone 4) ·
S10 apple.com iPhone 17 specs (regional pages, search result) · S11 github.com/immich-app/immich/issues/32440 ·
S12 omniviewer.org/s/pvt/what-is-a-pvt-file-apple-live-photo-packages.html · S13 developer.apple.com/forums/tags/photokit (thread 845589) ·
S14 github.com/LXD-8/dsh-livephoto · S15 github.com/deepratna-awale/open-wallpaper-engine-mac/pull/221 ·
S16 github.com/BeetMan/XDRemux-Flutter docs/formats/live-photo-pvt.md · S17 privacyimg.com/live-photo-converter · S18 v2ex.com/t/1138522 ·
S19 github.com/nst/iOS-Runtime-Headers Photos.framework/PHImportAsset.h (older iOS), same class in w0lfschild/macOS_headers ·
S20 support.apple.com/en-us/118280 · S21 MDN Navigator.share, W3C Web Share · S22 W3C WebCodecs · S23 sindresorhus.com/actions,
/guides/video-to-live-photo-iphone · S24 pypi.org/project/makelive · S25 m.i4.cn/article/20061.html · S26 discussions.apple.com/thread/251856372
(search result) · S27 github.com/Map9876/ZLC · S28 github.com/Shiniese/MotionSwap · S29 github.com/CYQawa/YunX/pull/202 ·
S30 wszqkzqk.github.io/2024/08/01/ · S31 igloo302.github.io/MotionPhotoConverter · S32 discussions.apple.com/thread/252183998 (search result) ·
S33 finance.sina.com.cn 2025-04-24 and related reports (search result) · S34 ithome.com/0/787/689.htm, /0/792/687.htm (search result) ·
S35 MDN Crypto.getRandomValues · S36 W3C mediastream-recording, mediacapture-fromelement · S37 MDN browser-compat-data ·
S38 developer.apple.com/forums/thread/751063 (search result)

"Search result" = only the search engine's summary was read, not the page.

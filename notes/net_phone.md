<!-- part of the raw research notes; file names in it are those of the project, see README.md in this folder. Original name: notes/net_phone.md -->

# Phone side: scan a QR code, open http://192.168.0.10/, save the photos (YI M1)

The current iPhone system is iOS 27 (27.3 is on Apple's page), so facts are given for iOS 18, 26 and 27.

Marks
- [S] a linked source says so (Apple staff, Apple/Google documentation, or a field report; the kind of source is named)
- [R] I read it in source code (WebKit, Android) or in the camera image
- [E] ran in the emulator: the camera's own HTTP code, with `notes/tmp_net_http/httpemu.py` of the HTTP part
- [I] my conclusion, [U] not established, must be tried on a real phone

Nothing here was tried on a real iPhone or on the camera.

## 0. Result

1. Real AirDrop is out of reach for this camera (section 1).
2. **Leave DHCP, DNS and the 404 answers of the camera as they are.** The stock camera gives the phone an address and a router,
   no DNS server, answers every name with NXDOMAIN (notes/net_wifi.md) and answers the test pages of the phones with 404 [E].
   For an iPhone that means "test failed", and Apple's engineer writes that a failed test counts as "not a sign-in network". So no
   sign-in window, and after a join by hand the phone stays. The official YI app lived with the same hotspot for years [I].
   Do not answer "Success", do not redirect. (section 3)
3. If the iPhone has no mobile internet while it is on the camera and that disturbs, the one patch that helps is
   **leaving out the router option (DHCP option 3)**: one word, 0x44C998 `EB007156` -> `E3A00000` (found by the hotspot part,
   notes/net_wifi.md section 3; I ran it alone: the offer then has address, mask and lease, no router and no DNS, result 0 [E]). Price: the phone will then no longer join by itself later. (section 2)
4. Safari opens `http://192.168.0.10/` without https upgrade, without a warning page (default settings) and without the
   local-network question [R]. Long press > "Save to Photos" writes the received JPEG bytes unchanged, EXIF included [R].
5. `navigator.share` does not exist on this page, because it is http [R]. So a web page alone cannot save many pictures at once.
   - 1 to about 10 photos: full-size view, long press, "next" button.
   - 10 to 50 or "all new": a Shortcut (快捷指令) on the iPhone. **It already works with the stock HTTP commands of the camera**;
     it only needs the hotspot with a fixed name and password. [E for the camera's answers, S for the phone side]
6. A tested page of 4102 bytes (2125 bytes as gzip) that uses only stock commands is in `notes/tmp_net_phone/page.html`.

## 1. AirDrop

AirDrop needs two things a normal Wi-Fi device does not have. The sender wakes the receiver with a special Bluetooth LE
advertisement, then both sides talk over AWDL, Apple's own link layer: IPv6 between devices that hop together between channels
6, 44 and 149. An open re-implementation needs a Wi-Fi card with active monitor mode and frame injection [S OWL, OpenDrop].
What changed: iOS 26.0 opened the standard Wi-Fi Aware to **apps**, because of the EU Digital Markets Act [S EU Commission, Apple].
On 20 November 2025 Google made Quick Share talk to AirDrop on the Pixel 10, only while the iPhone is set to "Everyone for 10
minutes" [S Google]; by the end of 2026 more than 70 Android phones can do it [S 9to5Google]. Google published no recipe that
another device could use [I], and the reports disagree whether AWDL or Wi-Fi Aware is used [S]. For the M1: both radio programs in the
image are for BCM43430A1, version 7.10.48.2, builds of 2016-04-05 and 2016-05-19, with the feature lists
`sdio-g-pool-apcs-idsup-idauth` (rodata 0x490514) and `sdio-g-pool-idsup-idauth-keepalive-txbf-pktfilter-mchan-proptxstatus`
(0x490540). Neither lists AWDL or NAN (= Wi-Fi Aware), and neither word occurs as text in the image [R]. The public patch kit
Nexmon supports this chip only with other radio programs (7.45.41.26 and 7.45.41.46, Raspberry Pi) [S]. One would have to patch the
radio program, then write AWDL, IPv6, mDNS, TLS and the AirDrop protocol for an ARM9. **Answer: no practical way.**

- OWL https://github.com/seemoo-lab/owl , OpenDrop https://github.com/seemoo-lab/opendrop , Nexmon https://github.com/seemoo-lab/nexmon
- EU factsheet of 2026-05-11 https://digital-markets-act.ec.europa.eu/factsheet-how-dma-making-smartphones-better-interoperability-and-data-portability-case-studies-2026-05-11_en
- https://blog.google/security/android-quick-share-support-for-airdrop-security/ (2025-11-20), https://9to5google.com/guides/quick-share/

## 2. Wi-Fi QR code and life on a network without internet

| Question | Answer |
|---|---|
| Reading `WIFI:T:WPA;S:..;P:..;;` | Camera app since iOS 11: yellow banner, tap "Join" (加入), confirm the name. No change up to iOS 26. [S wifiqrcode.app, a third-party guide] |
| Is it remembered? | Yes, saved like a network typed by hand [S same guide]. A fixed name and password therefore pays off; with the stock random password people had to forget the network each time [S bullbin README]. |
| Does it stay without internet? | After a **manual** join iOS does not check for internet and stays until something else happens, for example sleep [S Apple DTS, 734361]. That a QR join counts as manual is [I]. |
| Does it join by itself later? | Only if the network looks complete: address, mask **and router**, and not a sign-in network. Otherwise iOS leaves at once [S 734361]. "iOS will not auto-join such a network" if it does not become the default route [S 734344]. With the stock camera (router yes, no DNS) auto-join is possible but not certain [U]. |
| At home? | iOS chooses among known networks by score; it does not leave a working home Wi-Fi for the camera [S Apple 102169, I]. At home the user has to scan the code (or tap the network) every time. |
| Mobile internet meanwhile? | If the network does not lead to the internet, "if it was a manual join, iOS will stay on the network but leave the default route set to WWAN" (mobile data), and connecting to an IP address is enough to reach the device over Wi-Fi [S Apple DTS, 660216, search excerpt]. So other apps should keep their internet with the stock camera too, but because a failed test is not the same as "no internet" for iOS this must be tried [U, test T4]. Without a router the Wi-Fi *cannot* become the default route [S Apple forum, search excerpt, thread not confirmed]; photo-booth guides use exactly this trick, router field empty [S booth.events 2026-01]. |
| Messages | iOS may ask "not connected to the internet": the right answer is "Keep Trying Wi-Fi", not "Use Cellular Data" [S Apple forum 685191/724445, search excerpt]. "No Internet Connection" under the network name is normal [S esp32_nat_router #280]. |
| Help of iOS itself | Wi-Fi Assist, in iOS 27 "Connectivity Assist" (Settings > Wi-Fi), uses mobile data next to a Wi-Fi without internet [S Apple]. |

What makes an iPhone leave the camera [S 734361 unless marked]
- the screen locks and the phone sleeps ("typically shortly after screen lock"), or 30 minutes without an app that asks for lasting Wi-Fi
- cancel in a sign-in window (section 3)
- the user or iOS picks another network. A known Wi-Fi with internet nearby can win in the middle of a session [S forum 736321, search excerpt]
- the hotspot restarts with another password

Other points
- The camera hands out exactly one address (192.168.0.3, notes/net_wifi.md): one phone at a time. iPhones use a *fixed* private MAC
  address for WPA2 networks, but a new one after "Forget This Network" [S Apple 102509]. The camera frees the address when the phone leaves (net_wifi.md). If a second phone gets no address, let the first one leave
  or restart the hotspot. [I]
- WPA2 with AES gives no "weak security" text; WPA/WPA2 mixed or TKIP does [S Apple 102766].

Sources: https://developer.apple.com/forums/thread/734361 (The iOS Wi-Fi Lifecycle), /734344 (Working with a Wi-Fi Accessory), /660216,
/692768, /666276, /736321, /685191, /724445 (the forum refused direct reading of all but the first two, so only search excerpts were seen);
https://support.apple.com/en-us/102169 (2026-06-12), /102509, /102766, /109323;
https://help.booth.events/en/articles/13352191-how-to-set-internet-priority-on-ios ; https://github.com/martin-ger/esp32_nat_router/issues/280

## 3. The internet test of the phones

| Phone | Request | "Internet is fine" | Sign-in window | "No internet", stays |
|---|---|---|---|---|
| iPhone, Mac | `GET http://captive.apple.com/hotspot-detect.html`, User-Agent `CaptiveNetworkSupport-… wispr`; older ones also `/library/test/success.html` | page `<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>` | a redirect; in practice also any other page | request fails; 404 did not open the window either [S NSPanelManager PR 78] |
| Android (AOSP main) [R] | `http://connectivitycheck.gstatic.com/generate_204`, `https://www.google.com/generate_204`, then `http://www.google.com/gen_204`, `http://play.googleapis.com/generate_204` | https test answers 204 | http test gives a redirect, or 200 with more than 4 bytes | anything else; http 204 but no https = "limited connection" |

Chinese Android brands use their own host names with the same path `/generate_204` [I, not checked today].

What the stock camera does [E/R]: no DNS option, every name NXDOMAIN, and `/hotspot-detect.html` and `/generate_204` with foreign Host
headers both get `404 Not Found`. So the test fails on both systems.

**The iPhone sign-in window.** It is a small separate browser.
- It cannot download files [S CaptivePortalSettings README]; an admin report says the same of the Mac version. Saving a picture by long press in it: [U].
- `alert`/`confirm` do nothing [S flipper-tesla-fsd PR 232]. `sessionStorage` throws [S divideandconquer.se 2017]. No Web Inspector.
- Links to Safari changed several times (iOS 10 to 11); no dependable way is known [S Apple forum 75498].
- Without a "Success" at the end it comes back after every join, and leaving it drops the Wi-Fi [S PR 231]. With iOS 18 and 26: "anywhere I click … the device automatically
  disconnects" [S esp32_nat_router #280, 2026-11]. Apple: "Canceling the login process disassociates the device"; only "Without Internet" keeps it
  [S Apple 102554, 2026-12-15].
- On iOS 26 it often fails with "Hotspot login cannot open the page because the network connection was lost" [S Apple forum 805035, 2025-10].
- Apple's engineer: for such accessories "becoming a captive network is generally a bad idea" [S 734344].

**Answering "Success".** Then the iPhone believes in the internet and sends everything to the camera: no messages for its user, and dozens of
useless connections for a server with five slots [S PR 231 for the effect, I for the load]. One project warns that iOS checks again with a second host
and then drops the network [S CaptivePortalSettings]. Apple's engineer advises against pretending internet [S 712896, search excerpt].

**Recommendation:** neither. Leave the stock behaviour. The page is opened by a second QR code, not by the sign-in window.
If somebody wants the window anyway: first answer 302 to `/`, and the Success page for the same phone after `/` was loaded once, otherwise
the phone leaves when the window closes [S PR 231]. The page must then tell the user to tap "Done" and to scan the second code.

Sources: https://github.com/jamesmulcahy/NSPanelManager-firmware/pull/78 , https://github.com/hypery11/flipper-tesla-fsd/pull/231 and /232 ,
https://github.com/ksasao/CaptivePortalSettings , https://support.apple.com/en-us/102554 , https://developer.apple.com/forums/thread/805035 ,
AOSP `NetworkStack/res/values/config.xml` and `NetworkMonitor.java` (main)

## 4. Safari on http://192.168.0.10/

| Point | Fact |
|---|---|
| Upgrade to https | Since Safari 18.2 page loads are tried with https first, **but not for IP addresses**: `ResourceRequestBase.cpp`: "Do not automatically upgrade localhost or IP address connections unless the CSP policy requires it." Same code in the release branches 7620 to 7626 (iOS 18.2 to 27); 7618/7619 (iOS 17/18.0) have no upgrade. [R; branch to iOS version is I] |
| Warning page | Only if the user switched on Settings > Apps > Safari > "Not Secure Connection Warning" (不安全连接警告); it is off unless switched on [S Apple]. Then an IP address gives a warning page, before the fix of 2026-06 (branches 7625, 7626) an error without a way on [R/S WebKit bug 284559]. Typing the address with `http://` worked. |
| Local network question | None: "Traffic originating from WKWebView, SFSafariViewController, and Safari doesn't require local network access" [S Apple TN3179]. Other browsers on the iPhone may ask. |
| Long press on a picture | "Save to Photos" (Chinese probably 存储到“照片”, not verified) hands the received file, unchanged, to the photo library (`WebPageIOS.mm` `cachedImage->resourceBuffer()`, `PageClientImplIOS.mm` `UIImageDataWriteToSavedPhotosAlbum`). So full size and EXIF stay. Both lines are the same in all branches 7618 to 7626 (iOS 17.4 to 27) [R]. The menu saves the file of the `<img>`, not the target of a link around it [R]. |
| Trap 1 | If the picture is still loading, the buffer holds only a part. Block the long press until `onload` (`-webkit-touch-callout:none`). [I from the code] |
| Trap 2 | The entry is missing if Safari has no access to Photos (Settings > Privacy & Security > Photos > Safari) [R]. That explains some "cannot save" reports on iOS 26. |
| Trap 3 | A picture inside a link shows the link preview instead [S]. Use a bare `<img>`. |
| Trap 4 | Photos sorts by the date in the EXIF data. The new picture is in the collection "Recently Saved", not at the end of the library. A wrong camera clock moves it. [S for the collection, I] |
| `download` attribute | Works for the same address, one file per tap, with a question to confirm. The file goes to the Files app, not to Photos: Files > Share > "Save Image". A script that starts many downloads is unreliable: only the last file or an interrupted load [S FileSaver.js #165 and others, older]. |
| MP4 | Plays in `<video>`; the camera answers range requests with 206 as Safari needs [E]. To save: `download`, then Files > Share > "Save Video" [S several guides]. |
| DNG | Not in WebKit's list of picture types, so `<img>` shows nothing [R]. Only as a download. The camera makes a small JPEG preview for DNG and MP4 with `Thumbnail` [E]. |
| `navigator.share` | `[SecureContext]` in `NavigatorShare.idl`, all branches [R]. 192.168.0.10 over http is not a secure context [R]. Also missing: service worker, wake lock, clipboard API, crypto.subtle. |
| blob: addresses | Work on http, but the whole file sits in memory. Not needed: use `<img src>` directly. Safe limits [U]. |
| An https page on the internet that reads the camera | Blocked as mixed content in released Safari. WebKit main has a setting for it (local network access), Chrome since 142 allows it after a question [R/S]. Later idea, not now. |

**Smoothest way to save**

| Number | Way | Touches |
|---|---|---|
| 1 | tap the small picture, wait for the original, long press, "Save to Photos" | 3 |
| 10 | the same with a "next" button (long press, save, next), about 3 per photo; or select on the page and hand the list to the Shortcut | about 30, or 13 |
| 50 / all new | Shortcut, started by hand, by a QR code or by the automation "joined Wi-Fi YI-M1" | 0 to 2 |

Without the Shortcut there is no good way for 50 photos from a plain http page. (Drag and drop of several pictures into the Photos app exists since iOS 15
[S how-to guides], but it is fiddly.)

Sources: WebKit on GitHub, branches main and safari-7618 to 7626; https://bugs.webkit.org/show_bug.cgi?id=284559 ;
https://support.apple.com/guide/iphone/get-http-website-warnings-iphfba2ed790/ios ; https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy

## 5. Shortcuts (快捷指令)

**Does it work with http and 192.168…?** Yes, widely used: `http://192.168.1.50/json/state` for WLED lamps, `http://192.168.1.10:2560` for a
photo server [S meowscript.com, bariseksi/iphone-shortcuts-media-transfer]. The camera's server accepts exactly the addresses below [E].

**Questions on the first run** (choose 始终允许 / Always Allow; run it once by hand while connected, because a run in the background cannot ask):
1. shortcut may connect to 192.168.0.10 [S, exact words U]
2. app Shortcuts may use the local network. The rule covers every app's local connections; whether Apple's own Shortcuts app is asked is [U]. A
   background run without this permission is refused silently [S TN3179].
3. shortcut may save to Photos [S]
4. many files: Settings > (Apps >) 快捷指令 > 高级 > 允许共享大量数据 [S Apple]. One author needed it for *sending* many photos; for saving it is [U].

**Limits:** a transfer stops when the screen goes off [S bariseksi]. Set 设置 > 显示与亮度 > 自动锁定 to 5 minutes for big imports, or touch the screen.
Memory: a loop collects the last result of every round [S Apple guide], so end the loop with the action 无 (Nothing). Do 30 to 50 photos per run.
At 2 MB/s and 8 MB per JPEG a photo needs 4 s, 50 need more than 3 minutes [I; real speed of the camera U].

**Automation "joined Wi-Fi":** trigger 无线局域网 > 网络 > 选取; it can run without asking (Apple's guide for iOS 18 lists it) [S].
- iOS 18 / 26: 自动化 > + > 无线局域网 > YI-M1 > 立即运行 > choose the shortcut. The phone preselects "run after confirmation" [S calpaper.app].
- iOS 27: the trigger is an action at the top of the shortcut (编辑 > 自动化); also switch on 隐私 > "Allow Running When Locked" [S Apple guide].
- It is not perfectly dependable: some reports of triggers that did not fire, one after the update to iOS 26 [S Apple Community]. Keep a manual way: icon on the home
  screen, or the button on the web page.

**A. First version: "import the newest N" (10 actions, iOS 18, 26, 27).** Name of the shortcut: `M1`. Action names are those of Apple's Chinese guide
except where marked °.

| # | 操作 | 设置 |
|---|---|---|
| 1 | 请求输入 | 类型“数字”，提示“导入最新几张？”，默认 10 |
| 2 | 获取 URL 内容 | `http://192.168.0.10/?data=%7B%22command%22:%22GetFileList%22,%22range_start%22:%221%22,%22range_end%22:%22`【请求输入的结果】`%22,%22filetype%22:%22all%22%7D` |
| 3 | 获取词典值 | 键 `data`，来自【URL 内容】 |
| 4 | 重复每一项 | 【词典值】 |
| 5 | 　获取词典值 | 键 `path`，来自【重复项目】 |
| 6 | 　如果 | 【词典值】包含 `.JPG` |
| 7 | 　　获取 URL 内容 | `http://192.168.0.10/?data=%7B%22command%22:%22GetFile%22,%22path%22:%22`【词典值】`%22,%22resulotion%22:%22Original%22%7D` |
| 8 | 　　存储到相簿 (in newer versions maybe 存储到“照片”) | 【URL 内容】→ 最近项目，or an album "YI M1" |
| 9 | 　结束如果，then 无，结束重复 | 无 keeps the photos out of the result list |
| 10 | 显示通知 | “M1 导入完成” |

`resulotion` is the camera's own spelling and must stay. N counts files of all kinds: with JPEG+DNG, N = 10 gives 5 photos. For DNG or video too: drop action 6
(DNG into Photos by this way: [U]).

**B. Automatic version, only new photos.** Like A, with these changes:
- no action 1; write a fixed number, 50, into the address of action 2
- at the start: 获取文件夹中的文件° (Get File from Folder), folder Shortcuts in iCloud Drive, path `M1.txt`, "error if not found" off; then 设定变量 `记录`
- in the loop: 获取词典值 `date`; 文本 = 【path】 空格 【date】; 如果 【记录】 不包含 【文本】 → actions 7 and 8, then 追加到文本文件° 【文本】 → `M1.txt`
- path plus date, because the file numbers can start again after formatting the card [I]
- needs iCloud Drive switched on [S KeepEssenceApp PR 111]; it should also work offline [I]. iOS 27 has a simpler memory: 获取存储的内容 and 储存内容 instead of the file [S Apple 149045]
- then add the Wi-Fi trigger.

**C. "Save the selected ones" from the web page.** The page opens `shortcuts://run-shortcut?name=M1&input=text&text=<paths, one per line>`; the address form is
documented by Apple [S], Safari asks once whether to open the app [I]. In the shortcut: 如果 【快捷指令输入】 有值 → 拆分文本 (换行) → 重复每一项 with actions 7 and 8, 否则 → the part from A or B.
The same address can be a third QR code on the camera screen, "run the import": a shortcut site says the iPhone camera app does this since iOS 12 [S, one source; U on iOS 27].

**Shorter with a small extra page of the camera (optional patch):** `GET /new` answers `text/plain`, one full file address per line, newest 30 JPEGs. Then
获取 URL 内容 → 从输入中获取 URL° → 重复每一项 → 获取 URL 内容 → 存储到相簿 is all. Not necessary.

**Two-action variant:** a shortcut in the share sheet with 从输入中获取图像° and 存储到相簿 saves all pictures of the open Safari page [S sindresorhus.com, 2026-11].
Whether the originals arrive unchanged is [U]; the page would have to show full-size pictures.

**Sharing without a Mac:** yes. On the iPhone: share > 拷贝 iCloud 链接, or 选项 > 文件 > 任何人 (a file checked by Apple) [S Apple guide]. A file made on a PC is not
accepted without Apple's signature [I]. So the user has to type the shortcut in once, about 5 minutes for A. In iOS 18/26 the automation itself is not
shared; in iOS 27 it travels with the shortcut but arrives switched off [S MacStories, calpaper.app].

Sources: https://support.apple.com/zh-cn/guide/shortcuts/apd58d46713f/ios (获取 URL 内容), /apdc11deb2c1/ios (重复每一项), /apdaf74d75a5/ios (存储到相簿),
/apd624386f42/ios (URL 运行), /apd961a4fc65/ios (允许一次/始终允许, 允许共享大量数据), /apdf01f8c054/ios (共享), /apde31e9638b/ios (无线局域网),
/apd602971e63/8.0/ios/18.0 (自动运行), https://support.apple.com/guide/shortcuts/add-automations-apdfbdbd7123/ios (iOS 27),
https://support.apple.com/zh-cn/149045 (iOS 27), https://calpaper.app/guides/shortcuts-automation-not-running/ ,
https://www.macstories.net/stories/ios-and-ipados-27-review/12/ and /13/

## 6. Android in short

- The same QR code works in the camera or in the Wi-Fi settings of current phones [S guides]. The phone accepts a network with an address only [R `IpClient.java`].
- After the failed test: notification "YI-M1 has no internet access, tap for options" (无法访问互联网), then "Stay connected?" The user must say **yes**
  (and "don't ask again") [R AOSP texts].
- Until then Android keeps mobile data as the default network, and Chrome may send `http://192.168.0.10/` to the mobile network, where it fails
  [S CaptivePortalSettings; R `NetworkRanker.java` prefers tested networks]. Hint for the page of the camera: "如果打不开，请关闭移动数据".
- Chrome: "Always use secure connections" is on by default since Chrome 154 (October 2026), but only for public sites; addresses like 192.168.0.1 are
  excluded [S Google]. The local-network question of Chrome 142 is for public pages that reach into the home network, not for a page that comes from the camera [S/I].
- Saving: `<a download>` saves directly to Downloads, the gallery shows the folder [I]. Several files: Chrome asks once "allow multiple downloads" [I]. `navigator.share` is missing
  on http here too.

Source: https://blog.google/security/https-by-defau/ , https://developer.chrome.com/blog/local-network-access , AOSP main

## 7. Recommendations

**Camera screen**
1. Start the hotspot, show QR 1: `WIFI:T:WPA;S:YI-M1;P:<password>;;`. Only letters, digits and `-`, so nothing needs escaping and the code stays small.
   31 characters fit version 2 with error level L, 25 x 25 modules.
2. When the phone has its address, change to QR 2: `http://192.168.0.10/` (20 characters, version 2). **One code at a time**; two codes next to each other
   confuse the camera app [I]. If "phone connected" cannot be detected easily, let a key switch.
3. Black on white, white border of 4 modules, at least 4 screen pixels per module. Print name, password and address as text below.
4. Text: "1 扫码加入 Wi-Fi" / "2 扫码打开照片" and "一次一部手机，传输时不要锁屏".

**Network**
- Fixed name and password, WPA2 with AES. Change nothing in DHCP and DNS in the first build.
- Option for later, one word only: no router option, 0x44C998 `EB007156` -> `E3A00000` (see 0.3). Build it as a second version for test T4, not together with
  the first one.
- Do not use patches A and B of net_wifi.md (camera as DNS server, every name = 192.168.0.10): they are what would open the sign-in window.

**HTTP answers**

| Request | Answer |
|---|---|
| `/` | 200, `Content-Type: text/html; charset=utf-8`, `Content-Length`, `Cache-Control: no-store` (else Safari may show an old page after an update) |
| `/?data=…` | stock |
| everything else (`/favicon.ico`, `/hotspot-detect.html`, `/generate_204`, …) | stock 404, never 200 with a page, never a redirect, whatever the Host header says |
| JPEG files | stock: `image/jpeg`, length, no `Content-Disposition` |

- If space is short: store the page as gzip and add `Content-Encoding: gzip`, 2125 instead of 4102 bytes. All browsers accept it.
- Safari may open connections before it needs them and keeps used ones open [I]. The server has five. Check that idle ones are closed after some seconds, or send
  `Connection: close` with files; otherwise the Shortcut may find no free place while the page is still open.

**Page** (prototype `notes/tmp_net_phone/page.html`)
- One file, no outside links, system font, icon as `data:,` so that no `/favicon.ico` request is made.
- List commands strictly one after the other (the camera builds all JSON answers in one buffer, notes/net_http.md), pictures at most three at a time.
- 24 newest files with `Thumbnail` (160 x 120, also for DNG and MP4), "更多" loads the next 24. Newest first: the camera sends each block oldest first, so reverse it [E].
- Tap = original in a plain `<img>`, long press blocked until it is complete, then the hint "长按照片，选‘存储到照片’"; "下一张".
- DNG and MP4: label on the small picture, download link.
- "选择" + "存入相册" hands the list to the Shortcut `M1`. Explain on the page that this needs the Shortcut.
- No delete function.
- Tested with a mock camera in desktop Chrome (24 cells, 24 more, next, select, DNG, MP4; never more than 3 pictures or 1 list at a time). The addresses it
  builds were given to the camera's own code in the emulator and answered correctly [E]. **Not tested in Safari.**

## 8. Tests on a real iPhone (10 minutes, decide the open points)

| # | Do | Good | If not |
|---|---|---|---|
| T1 | scan QR 1, join | Wi-Fi sign, no sign-in window | a window appears: the camera answers the test page; check 404/NXDOMAIN |
| T2 | wait 60 s with the screen on, look at the network | still joined ("no internet" text is fine) | build without router option |
| T3 | scan QR 2 | page appears in 2 s, no warning | VPN or proxy app off; Safari warning setting off |
| T4 | still joined, mobile data on: open a normal website | loads | acceptable for short transfers; otherwise the build without router option |
| T5 | save one photo by long press | full size and EXIF in Photos (swipe up) | "Save to Photos" missing: Settings > Privacy & Security > Photos > Safari |
| T6 | close and reopen the hotspot away from other Wi-Fi, unlock the phone | joins by itself | normal without router option |
| T7 | Shortcut A with 3, then 30 photos | all in Photos, note the seconds | screen lock, "allow large amounts" |
| T8 | trigger "joined YI-M1" | import starts | run by hand or by QR 3 |

## 9. Open
- Mobile internet and auto-join with the stock DHCP answer (router, no DNS): T4, T6. The two Apple statements about it do not fully agree.
- Whether the Shortcuts app shows the local-network question, and the exact Chinese words of all questions: T7.
- Real transfer speed; whether the phone locks during a long import.
- Whether iOS changes to a known home Wi-Fi in the middle of a transfer. If it does: switch off auto-join of the home network for the import.

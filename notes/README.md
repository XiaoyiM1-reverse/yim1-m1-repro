# 原始研究笔记（英文）

这里是分析固件时随手记下的原始笔记，按发现的先后写成，没有整理过。**先看 `教程/` 和 `地址参考/`**，那里是整理过、核对过的；想知道某个结论是怎么来的，再到这里查。

阅读时注意：

- 标记的意思：`[E]` 或 `ran` = 在模拟器里运行过；`[R]` 或 `read` = 从程序或数据里读出来的；`[I]` = 推断；`[U]` = 不知道。`[E]` 不等于在真机上验证过。
- 早期的结论有些后来被推翻。同一件事如果几份笔记说法不同，以 `later_*`、`module_*` 和教程为准。
- 笔记里的文件名是当时的名字。最后还在用的文件改了名、换了位置，对照表在下面。笔记里提到而表里没有的脚本是一次性的试验，没有收进来。
- `fw3/`、`fw4/`、`fw5/` 是模块源码的几个旧版本，最后一版就是 `src/module/`。

| 笔记 | 内容 |
|---|---|
| boot_safety | 启动程序和升级程序怎么读固件、哪里会变砖、第二条升级通道 |
| nd1_format、text_spec | 字库和文字（ND1）的格式，怎么加新字 |
| ui_menu、net_ui | 页面、按钮、触摸、画图函数、设置的保存 |
| ui_pages、ui_photo、ui_playback、ui_settings、ui_settings_table | 每一页的编号和画图程序、取景和回放画面上的每个位置、全部设置项 |
| colour_topdown、isp_bottomup | 从菜单往下、从硬件寄存器往上找到的色彩处理 |
| live_capture、live_encode、live_frames、live_format | 实况照片：取景画面、硬件 JPEG、文件格式 |
| net_wifi、net_http、net_space、net_ideas、net_phone | Wi-Fi、网页服务、固件里能放程序的空位 |
| pb_* | 回放照片：分层、触摸、读卡、为什么慢 |
| later_live_*、later_date、later_looks、later_films、later_lut_* | 之后加的声音、开关、日期、胶片、LUT |
| module_* | 模块里的胶卷模式、3:4 裁切、2 合 1、滤镜、自己的页面 |
| [ext32plus_mta_uvc](ext32plus_mta_uvc.md) | （中文）`3.2+ 增强版` 完整技术说明：内存布局、全部补丁表、4 模式 USB/UVC、常驻 Wi-Fi 与 HTTP/OTA 接口 |
| [session_log_2026_12](session_log_2026_12.md) | （中文）2026-12 对话研发与逆向全记录（41 次提交的发现、踩坑、根因与真机验证结论） |

## 旧文件名和现在的位置

| 当时 | 现在 |
|---|---|
| `SPEKTRAFILM_LICENSE.txt` | `data/looks/SPEKTRAFILM_LICENSE.txt` |
| `fw/h264i.c` | `src/f2/h264i.c` |
| `fw/h264i.h` | `src/f2/h264i.h` |
| `fw/live.c` | `src/f2/live.c` |
| `fw/livefile.c` | `src/f2/livefile.c` |
| `fw/livefile.h` | `src/f2/livefile.h` |
| `fw/m1fw.h` | `src/f2/m1fw.h` |
| `fw/net.c` | `src/f2/net.c` |
| `fw/plus.c` | `src/f2/plus.c` |
| `fw/stilltrak.h` | `src/f2/stilltrak.h` |
| `fw/web.c` | `src/f2/web.c` |
| `notes/f3/mine/camsim.py` | `tests/camsim.py` |
| `notes/f3/mine/ui/disp.py` | `sim/disp.py` |
| `notes/f3/sound/sndcam.py` | `sim/sndcam.py` |
| `notes/f3/switch/lvlib.py` | `sim/lvlib.py` |
| `notes/f3/switch/mkicon.py` | `tools/icon_live.py` |
| `notes/f4/date/cam.py` | `sim/cam.py` |
| `notes/f4/date/check.py` | `sim/photo_check.py` |
| `notes/f4/date/digits.py` | `tools/date_digits.py` |
| `notes/f4/date/yuv.py` | `sim/yuv.py` |
| `notes/f4/films2/CHANGELOG.txt` | `data/looks/CHANGELOG.txt` |
| `notes/f4/films2/CREDITS.txt` | `data/looks/CREDITS.txt` |
| `notes/f4/films2/gold200.json` | `data/looks/gold200.json` |
| `notes/f4/films2/portra400.json` | `data/looks/portra400.json` |
| `notes/f4/films2_check/corrected/ultramax400.json` | `data/looks/ultramax400.json` |
| `notes/f4/menu/lib.py` | `tools/f2image.py` |
| `notes/f4/mine/box_gold200.png` | `data/looks/box_gold200.png` |
| `notes/f4/mine/box_portra400.png` | `data/looks/box_portra400.png` |
| `notes/f4/mine/box_ultramax400.png` | `data/looks/box_ultramax400.png` |
| `notes/f4/mine/boxes.py` | `tools/film_boxes.py` |
| `notes/f4/mine/labels.py` | `tests/t_labels.py` |
| `notes/f4/mine/mkicon.py` | `tools/icon_date.py` |
| `notes/f4/t/look_data.py` | `tools/look_data.py` |
| `notes/f4/t/test/gui.py` | `sim/gui.py` |
| `notes/f4/t/test/t_letter.py` | `tests/t_letter.py` |
| `notes/f4/t/test/t_page.py` | `tests/t_page.py` |
| `notes/f4/t/test/t_regs.py` | `tests/t_regs.py` |
| `notes/f4/t/test/t_safe.py` | `tests/t_safe.py` |
| `notes/f4/t/test/tap.py` | `sim/tap.py` |
| `notes/tmp_boot/rescue_set.json` | `data/rescue_set.json` |
| `notes/tmp_boot/upd_startup.py` | `tools/upd_startup.py` |
| `notes/tmp_fix2/sim/camera.py` | `sim/camera.py` |
| `notes/tmp_fix2/sim/cardread.py` | `sim/cardread.py` |
| `notes/tmp_fix2/sim/simcore.py` | `sim/simcore.py` |
| `notes/tmp_live_frames/fs/fsemu.py` | `sim/fsemu.py` |
| `notes/tmp_live_frames/fs/t2_mount.py` | `sim/fs_mount.py` |
| `notes/tmp_live_frames/fs/t3_dir.py` | `sim/fs_dir.py` |
| `notes/tmp_live_frames/fs/t_append.py` | `sim/fs_append.py` |
| `notes/tmp_live_frames/fs/vdisk.py` | `sim/vdisk.py` |
| `notes/tmp_lut/fit/cube2look.py` | `tools/cube2look.py` |
| `notes/tmp_lut/fit/model.py` | `tools/colour_model.py` |
| `notes/tmp_lut/fit/sheet.py` | `tools/lut_sheet.py` |
| `notes/tmp_nd1/fw_load.py` | `sim/fw_load.py` |
| `notes/tmp_net_http/httpemu.py` | `sim/httpemu.py` |
| `notes/tmp_net_space/bulk.py` | `tools/bulk.py` |
| `notes/tmp_net_ui/ev.py` | `sim/ev.py` |
| `notes/tmp_net_ui/render.py` | `sim/render.py` |
| `notes/tmp_pb_show/emu_fs.py` | `sim/emu_fs.py` |
| `notes/tmp_pb_show/job.py` | `sim/job.py` |
| `notes/tmp_pb_show/mkjpg.py` | `sim/test_photo.py` |
| `notes/tmp_pb_show/patch_small.py` | `tools/patch_small.py` |
| `notes/tmp_pb_touch/touchsim.py` | `sim/touchsim.py` |
| `notes/xh/freeze6/build_xh.py` | `tools/build_module.py` |
| `notes/xh/freeze6/fw5/clip.c` | `src/module/clip.c` |
| `notes/xh/freeze6/fw5/dateicon.h` | `src/module/dateicon.h` |
| `notes/xh/freeze6/fw5/entry.c` | `src/module/entry.c` |
| `notes/xh/freeze6/fw5/filter.c` | `src/module/filter.c` |
| `notes/xh/freeze6/fw5/fx.c` | `src/module/fx.c` |
| `notes/xh/freeze6/fw5/h264i.c` | `src/module/h264i.c` |
| `notes/xh/freeze6/fw5/h264i.h` | `src/module/h264i.h` |
| `notes/xh/freeze6/fw5/half.c` | `src/module/half.c` |
| `notes/xh/freeze6/fw5/label.c` | `src/module/label.c` |
| `notes/xh/freeze6/fw5/livefile.c` | `src/module/livefile.c` |
| `notes/xh/freeze6/fw5/livefile.h` | `src/module/livefile.h` |
| `notes/xh/freeze6/fw5/liveicon.h` | `src/module/liveicon.h` |
| `notes/xh/freeze6/fw5/look.c` | `src/module/look.c` |
| `notes/xh/freeze6/fw5/m1fw.h` | `src/module/m1fw.h` |
| `notes/xh/freeze6/fw5/mod.h` | `src/module/mod.h` |
| `notes/xh/freeze6/fw5/pages.c` | `src/module/pages.c` |
| `notes/xh/freeze6/fw5/roll.c` | `src/module/roll.c` |
| `notes/xh/freeze6/fw5/serve.c` | `src/module/serve.c` |
| `notes/xh/freeze6/fw5/snd.c` | `src/module/snd.c` |
| `notes/xh/freeze6/fw5/snd.h` | `src/module/snd.h` |
| `notes/xh/freeze6/fw5/stamp.c` | `src/module/stamp.c` |
| `notes/xh/freeze6/fw5/stamp_data.h` | `src/module/stamp_data.h` |
| `notes/xh/freeze6/fw5/stilltrak.h` | `src/module/stilltrak.h` |
| `notes/xh/freeze6/fw5/two.c` | `src/module/two.c` |
| `notes/xh/freeze6/fw5/web.c` | `src/module/web.c` |
| `notes/xh/freeze6/fw5/xh.h` | `src/module/xh.h` |
| `notes/xh/freeze6/xh_screens.py` | `tools/screens_data.py` |
| `notes/xh/geometry/geo.py` | `sim/geo.py` |
| `notes/xh/screens/scr.py` | `sim/scr.py` |
| `notes/xh/t/ask.py` | `tests/ask.py` |
| `notes/xh/t/cam_fx.py` | `tests/cam_fx.py` |
| `notes/xh/t/cam_roll.py` | `tests/cam_roll.py` |
| `notes/xh/t/cam_two.py` | `tests/cam_two.py` |
| `notes/xh/t/countdown.py` | `tests/countdown.py` |
| `notes/xh/t/countleft.py` | `tests/countleft.py` |
| `notes/xh/t/dial2.py` | `tests/dial2.py` |
| `notes/xh/t/dial3.py` | `tests/dial3.py` |
| `notes/xh/t/doneview.py` | `tests/doneview.py` |
| `notes/xh/t/ev_driver.json` | `data/touch_events.json` |
| `notes/xh/t/ev_driver.py` | `tests/ev_driver.py` |
| `notes/xh/t/events.py` | `tests/events.py` |
| `notes/xh/t/finger.py` | `tests/finger.py` |
| `notes/xh/t/flag.py` | `tests/flag.py` |
| `notes/xh/t/flow.py` | `tests/flow.py` |
| `notes/xh/t/fxarm.c` | `tests/fxarm.c` |
| `notes/xh/t/fxarm.py` | `tests/fxarm.py` |
| `notes/xh/t/fxcam.py` | `sim/fxcam.py` |
| `notes/xh/t/fxpic.py` | `sim/fxpic.py` |
| `notes/xh/t/fxview.py` | `tests/fxview.py` |
| `notes/xh/t/gbase.py` | `tests/gbase.py` |
| `notes/xh/t/hints.py` | `tests/hints.py` |
| `notes/xh/t/lvway.py` | `tests/lvway.py` |
| `notes/xh/t/modscr.py` | `sim/modscr.py` |
| `notes/xh/t/pace.py` | `tests/pace.py` |
| `notes/xh/t/pump.py` | `sim/pump.py` |
| `notes/xh/t/pv.py` | `tests/pv.py` |
| `notes/xh/t/realtouch.py` | `tests/realtouch.py` |
| `notes/xh/t/reasons.py` | `tests/reasons.py` |
| `notes/xh/t/rep/screen/base2.py` | `tests/base2.py` |
| `notes/xh/t/reset.py` | `tests/reset.py` |
| `notes/xh/t/restart.py` | `tests/restart.py` |
| `notes/xh/t/review1.py` | `tests/review1.py` |
| `notes/xh/t/rubbish.py` | `tests/rubbish.py` |
| `notes/xh/t/small.py` | `tests/small.py` |
| `notes/xh/t/swipes.py` | `tests/swipes.py` |
| `notes/xh/t/taps2.py` | `tests/taps2.py` |
| `notes/xh/t/taps3.py` | `tests/taps3.py` |
| `notes/xh/t/twoview.py` | `tests/twoview.py` |
| `tools/live_emu.py` | `sim/live_emu.py` |
| `tools/sim_f2.py` | `tests/sim_f2.py` |
| `tools/test_asm.py` | `tests/test_asm.py` |
| `tools/test_f2.py` | `tests/test_f2.py` |
| `tools/test_film.py` | `tests/test_film.py` |
| `tools/test_patch.py` | `tests/test_patch.py` |
| `tools/test_text.py` | `tests/test_text.py` |
| `tools/unpack_check.py` | `tools/unpack.py` |
| `web/index.html` | `src/f2/page/index.html` |
| `web/live.wasm` | `src/f2/page/live.wasm` |
| `web3/index.html` | `src/module/page/index.html` |
| `web3/live.wasm` | `src/module/page/live.wasm` |

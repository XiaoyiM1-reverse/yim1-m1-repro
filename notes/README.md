# 研究笔记目录（`notes/`）

这里是分析固件时随手记下的原始笔记，按发现的先后写成，没有整理过。**先看 `教程/` 和 `地址参考/`**，那里是整理过、核对过的；想知道某个结论是怎么来的，再到这里查。

阅读时注意：

- 标记的意思：`[E]` 或 `ran` = 在模拟器里运行过；`[R]` 或 `read` = 从程序或数据里读出来的；`[I]` = 推断；`[U]` = 不知道。`[E]` 不等于在真机上验证过。
- 早期的结论有些后来被推翻。同一件事如果几份笔记说法不同，以 `later_*`、`module_*` 和教程为准。
- 笔记里的文件名是当时的名字。最后还在用的文件改了名、换了位置，对照表在下面。笔记里提到而表里没有的脚本是一次性的试验，没有收进来。
- `fw3/`、`fw4/`、`fw5/` 是模块源码的几个旧版本，最后一版就是 `src/module/`。

## 本仓库新增文档（中文，3.2+ 增强版）

| 文档 | 内容 |
|---|---|
| [`ext32plus_mta_uvc.md`](ext32plus_mta_uvc.md) | `3.2+ 增强版（ext32plus）` 完整技术说明：内存布局、构建期/运行期全部补丁表、4 模式非阻塞 USB/UVC 720p 上限、常驻 Wi-Fi 与 HTTP/OTA 接口 |
| [`fw_32f3_vs_32f2.md`](fw_32f3_vs_32f2.md) | `3.2-f3` vs `3.2-f2` 反汇编对比与 `3.2-l1` 洁净室源码重编方案（逐段字节差异、加载器反汇编、专项指令比对、真机验证与后续路线） |
| [`session_log_2026_12.md`](session_log_2026_12.md) | 2026-12 对话研发与逆向全记录（全部迭代的发现、踩坑、根因与真机验证结论） |

## 原作者原始研究笔记（英文，@李叶 / 小红书 `@奶狗酸奶`，共 40 份）

### 启动安全、字库与色彩基础（5 份）

| 笔记 | 内容 |
|---|---|
| [`boot_safety.md`](boot_safety.md) | 启动程序与升级流程防变砖分析：哪些区域不能动、出错会发生什么、第二条升级/救援通道 |
| [`nd1_format.md`](nd1_format.md) | ND1 资源包（`img/nd1.bin`）结构：字库与菜单文字格式解析 |
| [`text_spec.md`](text_spec.md) | 色彩模式标签、版本文字规格及补字方法 |
| [`colour_topdown.md`](colour_topdown.md) | 自顶向下分析色彩模式（从菜单选择到成片流程） |
| [`isp_bottomup.md`](isp_bottomup.md) | 自底向上分析图像管线与 ISP 硬件寄存器（色调与色彩来源） |

### UI 界面、菜单与属性系统（6 份）

| 笔记 | 内容 |
|---|---|
| [`ui_menu.md`](ui_menu.md) | 色彩模式周边菜单 UI、按钮、触摸与绘制函数 |
| [`ui_pages.md`](ui_pages.md) | 官方菜单页面结构及向 X half 风格改造的可行性分析 |
| [`ui_photo.md`](ui_photo.md) | 普通拍摄取景界面（页面对象 `0xC09B8088`）元素布局与绘制逻辑 |
| [`ui_playback.md`](ui_playback.md) | 回放、弹窗、警告、模式转盘、开关机图与视频界面分析 |
| [`ui_settings.md`](ui_settings.md) | 官方属性系统（设置项如何作为数据读写与持久化） |
| [`ui_settings_table.md`](ui_settings_table.md) | 小蚁 M1 全部设置项编号与数据总表 |

### Live Photo 实况照片（4 份）

| 笔记 | 内容 |
|---|---|
| [`live_frames.md`](live_frames.md) | 方案 A：取景实时帧环形缓冲分析 |
| [`live_capture.md`](live_capture.md) | 实况照片拍摄时序（方案 B 与 C） |
| [`live_encode.md`](live_encode.md) | 机内硬件编码生成实况短片流程 |
| [`live_format.md`](live_format.md) | 手机端兼容的实况照片文件格式、导入路径与浏览器端处理 |

### Wi-Fi、HTTP 与固件代码空间（6 份）

| 笔记 | 内容 |
|---|---|
| [`net_wifi.md`](net_wifi.md) | 相机 Wi-Fi 热点启动、维持与关闭机制 |
| [`net_http.md`](net_http.md) | 机内 Web 服务器与文件传输 HTTP 命令 |
| [`net_space.md`](net_space.md) | Wi-Fi 页面与固件内可存放自定义代码/数据的空位、打包、文件/内存函数及工具链 |
| [`net_ui.md`](net_ui.md) | 连接设置相关的菜单页面与 UI 跳转 |
| [`net_phone.md`](net_phone.md) | 手机端扫码连接、访问 `http://192.168.0.10/` 与保存照片流程 |
| [`net_ideas.md`](net_ideas.md) | 基于轻量级补丁可扩展的其他功能构想 |

### 回放系统（6 份）

| 笔记 | 内容 |
|---|---|
| [`pb_card.md`](pb_card.md) | 回放速度分析：SD 卡接口与文件系统读卡瓶颈 |
| [`pb_layers.md`](pb_layers.md) | 回放显示分层、帧缓冲、滑动切换与缩略图条带 |
| [`pb_list.md`](pb_list.md) | 回放照片文件列表构建与索引机制 |
| [`pb_show.md`](pb_show.md) | 单张照片解码与上屏显示流程 |
| [`pb_touch.md`](pb_touch.md) | 回放页（`0x0A00`）触摸屏事件传递与手势处理 |
| [`pb_wait.md`](pb_wait.md) | 回放中的固定等待延时、动画与模式切换耗时 |

### 后续新增功能 `later_*`（8 份）

| 笔记 | 内容 |
|---|---|
| [`later_live_after.md`](later_live_after.md) | 实况照片快门按下后的拍后帧采集分析 |
| [`later_live_sound.md`](later_live_sound.md) | 实况照片音频录制与封装调研 |
| [`later_live_switch.md`](later_live_switch.md) | 实况照片开关按钮实现分析 |
| [`later_date.md`](later_date.md) | 照片印日期功能调研与实现报告 |
| [`later_films.md`](later_films.md) | 三款胶片风格（Portra 400 / UltraMax 400 / Gold 200）色彩拟合报告 |
| [`later_looks.md`](later_looks.md) | 色彩模式页扩展三款新风格与取景页 DATE 开关集成 |
| [`later_lut_fit.md`](later_lut_fit.md) | 将 3D LUT（`.cube`）拟合到小蚁 M1 色彩硬件模块的方法 |
| [`later_lut_load.md`](later_lut_load.md) | 运行期模块动态挂载第 6 个色彩按钮「我的 LUT」 |

### 存储卡模块 `module_*`（5 份）

| 笔记 | 内容 |
|---|---|
| [`module_files.md`](module_files.md) | 读取历史照片与生成新文件（2 合 1 拼图与接触印相表） |
| [`module_filters.md`](module_filters.md) | 成片像素级滤镜效果实现 |
| [`module_geometry.md`](module_geometry.md) | 画面几何变换（3:4 竖幅裁切、镜像、带边方形、双图合一） |
| [`module_roll.md`](module_roll.md) | 胶卷模式核心逻辑（无界面版计数与拍满机制） |
| [`module_screens.md`](module_screens.md) | 模块自绘独立页面（页面对象、绘制函数、取景窗与胶卷页） |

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

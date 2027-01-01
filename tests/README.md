# 测试

在资料根目录里运行，先要用 `build_all.py` 生成过一遍：

```powershell
python run_tests.py
```

| 命令 | 作用 |
|---|---|
| `python run_tests.py` | 主要的测试 |
| `python run_tests.py full` | 全部 186 个，同时跑 4 个时大约 11 分钟 |
| `python run_tests.py only=roll` | 只跑名字里有 roll 的，`only=` 后面是正则表达式 |
| `python run_tests.py list` | 列出每个测试的名字和命令，复制出来就能单独运行 |
| `jobs=4` | 加在后面：同时跑 4 个。默认是处理器核心数的一半，最多 10 个。有几个测试自己还会开 2 个进程 |

每个测试的完整输出在 `work/test/log/`，汇总在 `work/test/summary.txt`。

**通过只说明程序在模拟器里是对的。** 官方固件的程序在模拟器里真的一条一条地执行，但是传感器、屏幕、图像处理和 JPEG 硬件、存储卡、麦克风、Wi-Fi 芯片都是替身，替身是按“程序往硬件里写什么、等什么回答”写出来的。硬件自己的脾气，例如时间快慢、寄存器的副作用，要到真机上才知道。

## 每个文件测什么

| 文件 | 测什么 | 用到的模拟器 |
|---|---|---|
| cores.py | C 写的快速处理器和 Python 写的慢速处理器：72,000 条随机指令的结果要一模一样 | armfast、armemu |
| test_asm.py | 自己写的小汇编器：把官方程序的反汇编再汇编一遍，机器码要一样。正常结果是 same 117035、not covered 2597、different 368（那 368 个是混在程序里的数据），所以单独运行时退出码是 1 | 不需要 |
| test_patch.py | 改几个字节后重新压缩：长度、结尾、能不能原样解开 | 不需要 |
| test_text.py | 改过文字的固件：官方程序读入新的字库和文字，画出每个菜单文字 | armemu |
| test_film.py | 3.2-f1 的四款色彩：官方程序写进图像处理寄存器的值 | armemu |
| check_f2.py（在 tools/） | 3.2-f2 里改过的每个字、新程序放的位置、寄存器有没有被破坏 | armemu |
| test_f2.py、sim_f2.py | 3.2-f2：Live 图、手机页面、回放加速、装入模块；整台相机拍照存卡 | live_emu、camera |
| camsim.py | 模块的 Live 图：整台相机从半按到文件存好 | camera、sndcam |
| cam_fx.py、cam_roll.py、cam_two.py | 滤镜；胶卷模式；2 合 1 和总览图。存下来的照片会真的解码检查 | cam、geo |
| pace.py | 滤镜算得很慢时接连拍照：每张 Live 图的画面和声音都要完整 | cam、cam_fx |
| fxarm.py、small.py | 滤镜在 ARM 模拟器里和在电脑上编译的结果逐字节比较；小图上的效果 | armemu |
| t_page、t_letter、t_regs、t_safe | 色彩页面和按钮；补进去的汉字；写进硬件的数值；固件不对时什么都不改 | gui、armemu |
| t_labels、flow、fxview、doneview、twoview、hints、reasons、pv、events、rubbish、review1、taps2、taps3、dial2、dial3、lvway、restart、flag、ask、finger、swipes、countdown、countleft、reset | 界面：官方的画面程序加上模块。点、滑、按键、转盘、自拍倒数、关机再开、恢复出厂设置、存着奇怪数值的设置 | scr、modscr、pump |
| refuse.py | 模块遇到不是 3.2-f2 的固件：入口表里只要有一处不一样，就一处都不改 | modscr |
| realtouch.py | 从触摸屏的原始数据开始：官方的触摸驱动和手势程序真的运行，手指点和滑都落到该去的地方 | touchsim、modscr |
| window_walk.py | 能点的模拟器：自动走一遍所有页面、拍照、换模式，截图在 `work/test/walk_*.png` | window |
| test_dump.py | 设置页中的 NAND dump 拒绝条件、分区导出、BOOT 拒读、DEBUG 单扇区错误和中途停止 | modscr |

MTA 的原生互操作测试不在这组模拟器测试中。安装 `requirements.txt` 后单独运行 `python tests/test_mta_proto.py`，它会编译本地测试服务器并执行 TLS、WebSocket、P2P 和 ZIP 互操作检查。该测试不连接相机。

## 三个“已知”的结果

`full` 里有三个测试显示“已知”，不算失败：

- `f2_camera_full`：卡快满时官方程序自己也写不出照片，没有东西可以比较。
- `f2_camera_raw`：RAW 文件里有一个计时用的数字每次都不同，逐字节比较时差 2 到 3 个字节。
- `f2_camera_error`：3.2-f2 的已知弱点。照片还没有写完，卡就出错或者被拔掉时，这一张会丢；官方固件在同样的情况下能保住照片。

## 处理器：快的和慢的

`sim/armfast.c` 是用 C 写的 ARM 处理器，第一次使用时自动编译，放在 `build/` 里，比 `tools/armemu.py` 里用 Python 写的快十几倍。两个的结果完全一样，`cores.py` 就是比这个的。没有编译器，或者想自己跟踪每一条指令时用慢的：

```powershell
$env:M1_SLOW = "1"
```

关掉就是 `Remove-Item Env:M1_SLOW`。

# 小蚁 YI M1 · 3.1-cn 底包与 M1PLUS 移植研究

**`3.1base` · 离线研究中（HOLD）· 未进行 3.1 真机验证**

这个分支以小蚁 M1（C59Y1）的原厂 **3.1-cn** 为底包，研究如何把 3.2-l1 加载器和 3.2+ 增强版 M1PLUS 迁移到 3.1。核心工作在 [`research31/`](research31/)。这里发布的是研究源码、函数地址表和验证方法，**没有发布可上机的 3.1 固件与模块两件套**。

> `out/`、`official/` 和旧教程中的版本来自 3.2 主线，不是本分支的 3.1 成品。请勿把实验镜像改名刷入相机，也不要将 3.2 的真机结果作为 3.1 的验证依据。

[3.1 函数地址表](research31/addresses.csv) · [3.2 原始说明与归属声明](README-3.2.md) · [主线](https://github.com/XiaoyiM1-reverse/yim1-m1-repro/tree/main) · [项目协作规范](WORKFLOW.md)

## 当前进展

| 研究项 | 已有证据 | 尚待确认 |
|---|---|---|
| 原厂镜像与函数地址 | 比较了两个版本的 MAIN、ND1、IPL、PTBL；建立 352 个候选函数对应关系 | 地址命中不等于调用约定、参数和语义完全相同 |
| L1 加载器 | 有限重试实验已完成双目录重建，41 项摘要一致；模拟了介质未就绪、读取失败和任务抢占 | 真实调度、缓存、内存所有权和设备启动行为 |
| 反编译对照 | 选取 16 个共同函数，15 个一致，主循环出现预期调用替换；另外识别 4 个新增函数 | 对照范围不是整机全部代码；仍有反编译警告 |
| M1PLUS 主模块 | 对 715 条外部调用边做了回读；测试 USB 队列、无线交接和页面退出重入 | 间接调用覆盖、异步竞争、CPU2 资源复制时序 |
| 显示服务 | 跨版本模拟图层选择、矩形像素写入和整屏填充寄存器序列 | 真实 DMA 完成、锁等待与显示效果 |
| ADRP 覆盖层 | 复核 28 个外部跳板，20 个沿用旧地址；分别研究原版保留、内容检查和迁移模型 | 原版覆盖层仍有不兼容调用；统一候选尚未通过完整验收 |

**如何解读结果：** 上表汇总的是不同实验的阶段记录。41 项重建对照属于有限重试基线，不覆盖其后所有 UI、覆盖层和统一候选实验。通过单项测试只说明该输入和运行条件下的行为符合预期。模拟器里的文件系统、任务、外设等部分服务使用替身。

## 从哪里读代码

| 目的 | 入口 |
|---|---|
| 核对原厂输入和地址 | [镜像比较](research31/compare.py)、[地址匹配](research31/map31.py)、[短函数差分](research31/caller_leaf31.py) |
| 重建与独立回读 | [实验构建](research31/build31.py)、[镜像审计](research31/audit31.py)、[段表校验](research31/sections31.py)、[独立重建](research31/rebuild31.py) |
| 查看加载器及反编译差异 | [有限重试](research31/retry_tick31.inc)、[任务抢占](research31/retry_interleave31.py)、[Ghidra 导出](research31/decomp31.ps1)、[伪代码对照](research31/decomp_check31.py) |
| 查看模块迁移与界面实验 | [源码暂存](research31/stage31.py)、[扩展链接](research31/link31.py)、[USB 回归](research31/usb_retry31.py)、[页面生命周期](research31/epoch_boot31.py)、[组合模型](research31/epoch_pair31.py) |
| 跟踪覆盖层初始化 | [地址模型](research31/overlay_model31.py)、[计时后续](research31/post_clock31.py)、[第二服务](research31/service_215eb0_31.py)、[后续路径](research31/post_215eb0_31.py) |
| 核对候选身份及验收状态 | [重建证据](research31/retry_evidence31.py)、[基线验收](research31/retry_gate31.py)、[启动检查](research31/boot_check31.py)、[统一候选实验](research31/unified31.py) |

## 离线复现起点

在 Windows PowerShell 中进入仓库根目录。研究使用 Python 3.13、NumPy、Capstone 5.0.7、Unicorn 2.1.4、Zig 0.13.0。反编译另需 Ghidra 12.1.4 和兼容的 JDK；运行前核对脚本中的本地工具路径。

1. 自行准备原厂 **3.1-cn ZIP**，放入本机 `build/inputs/3.1-cn.zip`，或通过 `M1_STOCK31_ZIP` 指向实际文件。ZIP 内应只有一个名为 `firmware.bin` 的文件。本次新增内容不包含该压缩包。
2. 检查 **ZIP 内镜像** 的 SHA-256，而非 ZIP 文件本身。3.1-cn：`97dfa394efc91f8643c3b1a0673be2dd96590754b29080ce60d3498ebe3d15be`。3.2-cn 对照镜像：`92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4`。
3. 从镜像比较开始。以下命令只生成本地研究数据，不连接相机。

```powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install numpy capstone==5.0.7 unicorn==2.1.4 ziglang==0.13.0
$env:M1_STOCK31_ZIP = (Resolve-Path '.\build\inputs\3.1-cn.zip').Path
& $py -B -X utf8 research31/compare.py $env:M1_STOCK31_ZIP
if ($LASTEXITCODE) { throw '原厂输入校验失败' }
& $py -B -X utf8 research31/map31.py
```

需要进一步复现时，先阅读 [重建驱动](research31/rebuild31.py) 中的输入列表、执行顺序及开关。在已有依赖和历史对照输入的环境中，可执行：

```powershell
& $py -B -X utf8 research31/rebuild31.py $env:M1_STOCK31_ZIP --model --retry-lab
```

- `build/lab31/` 是基准实验目录，`retry-lab/`、`wifi-experiment/`、`epoch-experiment/` 分别保存不同实验。`build/clean31-*` 是独立重建快照。上述重建命令不自动补齐所有工作目录报告、Ghidra 结果或后续实验。
- 多个脚本在导入时会生成文件。按依赖顺序串行运行，不要并发写入同一目录。不要启用 Python `-O`，否则会跳过断言。
- 以报告中的 `status`、候选哈希和测试范围为准。`retry_gate31.py` 退出码为 0 时也可能报告 `HOLD`。

## 交付前仍需解决什么

原版 ADRP 中仍有旧的函数入口、字面量和运算基址。基准模型也曾接受文件头相同但内容不同的覆盖层。单独的内容检查可以识别混用，却无法证明内部调用兼容。下一步需把地址复核、加载器、完整模块、启动检查和回归结果绑定到**同一对候选文件**，再做独立重建与联合验证。禁用功能的对照实验不算完成移植。

保留原作者署名及音频缓冲禁用条件，遵守 USB 串行处理和 Wi-Fi 交接顺序。研究不写入 BOOT/IPL。更多背景见 [项目约束](AGENTS.md) 和 [3.2 复现说明](README-3.2.md)。

## 原作者声明与许可

本项目基于 **@李叶（小红书 `@奶狗酸奶`）** 的小蚁 M1 固件修改资料。仓库维护者负责复现及后续二次开发。本分支完整保留了 [原 3.2 README](README-3.2.md)，以下为原作者对原始资料的说明，并非本分支的测试结论。

> **限制和风险，请先看完**
>
> - **只认一个版本**：小蚁 M1（型号代码 C59Y1）的官方固件 3.2-cn。3.1 和国际版的程序位置不一样，没有试过，不要用。
> - **刷机的风险自己承担**。主程序启动不了的相机，目前没有已知的办法救回来。
> - **在真机上验证过的只有三个固件**：文字测试、3.2-f1、3.2-f2，都是刷在作者的相机上。
> - **存储卡上的模块 M1PLUS.BIN 只在模拟器里运行过**，还没有真机上的结果。
> - **这里没有官方固件**，也没有从里面取出来的程序、图片和字库，因为版权属于小蚁和它的供应商。需要的内容都从你自己下载的文件生成，生成的东西也请不要转发。
> - 只在 Windows 11 和 Python 3.13 上测试过。Linux 和 macOS 没有试过。

本仓库采用 [MIT License](LICENSE) 开源。原作者为 **@李叶（小红书 `@奶狗酸奶`）**。作者自己写的程序和教程还没有选定许可：可以阅读和自己使用，转发或发布之前，请先在你得到这份资料的地方问作者。三款胶卷色彩的数据来自开源项目 spektrafilm，许可是 CC BY-SA 4.0，转发这些数据时要带上它的说明文件。感谢 yi-mirrorless-firmware-tools、XIAOYI_M1 和 xiaoyi_m1_re_liveview 三个项目公开的研究。地址和完整的清单在 [LICENSES.md](LICENSES.md)。

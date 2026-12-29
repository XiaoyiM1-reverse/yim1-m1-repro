# USB 救砖逆向原始笔记与脚本（`rescue/usb_notes/`）

本目录是 [`小蚁M1 BOOT固件USB救砖通道与MAIN侧逆向成果.md`](../小蚁M1%20BOOT固件USB救砖通道与MAIN侧逆向成果.md) 引用的原始笔记、脚本和 udev 规则；合并文档里的 `event12.md:…`、`hostcomm.md:…`、`HANDOFF.md:…` 等引用都指向这里的文件。

| 文件 | 内容 |
|---|---|
| `event12.md` | 事件 `0x12` 触发方式（六视角复核 + 真机只读实测） |
| `hostcomm.md` | hostcomm 帧格式、命令表 |
| `data_path.md` | 数据通道与写入路径 |
| `upgrade_plan.md` | 7 步升级步骤表（不可逆起点、abortIf、证据地址） |
| `usb_desc.md` | USB 描述符分析（部分结论被 `event12.md` 更正） |
| `review_independent.md` | 独立复核 |
| `main_boot_rgb.md` / `rgb_and_sd_update.md` | MAIN 侧 / SD 升级路径分析 |
| `host_plan.md` | 主机侧探测计划 |
| `flash_attempt.md` / `rehearsal_result.md` | 真机演练与刷写结果记录 |
| `HANDOFF.md` | 2026-12-25 早期交接记录（当时写路径尚未实测；最终结果见合并文档） |
| `probe_296b_linux.py` / `probe_296b.py` | 只读探测脚本（只发 cmd 4/`0x1A` 与 cmd 1/`0x12`） |
| `rehearse_no_write.py` | 无写盘演练（第 1–5 步，硬编码拒绝 `0x03` 末包） |
| `flash_main.py` | 写 MAIN（需 `--confirm-write`；第 6 步不可逆） |
| `99-xacti-296b.rules` | udev 规则（VID `296b` / PID `0001`） |

说明：原始笔记里的本机绝对路径已归一化（`<workspace>` 等），内容未改。安全操作请优先用 [`../kit/救砖工具.py`](../kit/救砖工具.py)（带官方包硬校验与双门禁）。

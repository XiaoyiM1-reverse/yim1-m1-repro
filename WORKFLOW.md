# Yi M1 协作工作流（WORKFLOW）

## 1. 决策与执行分工
- **Neon**：负责架构分析、根因定位、逆向验证与方案决策。
- **Helium**：负责按既定方案精准改码、编译构建、运行验证与 Git 同步。

## 2. 构建、验证与 Wi-Fi OTA 规范
- **构建 `3.2+ 增强版`**：
  ```powershell
  python tools/build_32plus_mta.py
  python tools/build_l1.py
  ```
  脚本会自动校验 `ADRP` 覆盖层 `sum==0`、`"3-f3"` 前缀 tag、整包 32-bit 校验和，以及 `MTA_RAM + 0x8800 <= 0x416B0000`。
- **模拟与单元测试**：
  ```powershell
  python tools/emu_32plus.py
  python tests/test_mta_proto.py
  ```
- **Wi-Fi 无线调试与 OTA**（连上相机热点 `http://192.168.0.10`）：
  ```powershell
  python tools/m1_wifi_dbg.py status
  python tools/m1_wifi_dbg.py push out/7_3.2+增强版/M1PLUS.BIN
  ```
  - 若首推偶发失败，自动重试一次；
  - **重要**：若相机当前插着 USB 且处于 MSC 模式（`usb_cur=4`），务必先调用 `http://192.168.0.10/usb?mode=1&open=1` 卸载 Windows 盘符，再执行 OTA 写入。

## 3. GitHub 公开组织仓库同步规范
- 公开仓库：`https://github.com/XiaoyiM1-reverse/yim1-m1-repro`（`public`，`main` 分支通过 Ruleset `30562694` 限制仅组织 Owner 可推送）。
- 仓库内保留的二进制产物：`official/3.2-cn.zip`、`official/小蚁M1_3.2+_安装包.zip`、`out/4_Live图版/firmware.bin`（`3.2-f2`）、`out/7_3.2+增强版/firmware.bin`（`3.2-f3`）、`out/8_3.2-l1/firmware.bin`（`3.2-l1`）、`out/7_3.2+增强版/M1PLUS.BIN`、`out/6_互传版/M1PLUS.BIN`、`out/5_新功能文件/M1PLUS.BIN`，以及真机全分区 NAND Dump 归档 **`dump/DUMP.zip`**（含 `dump/PROBE.LOG` 与 `dump/README.md`）。
- 每次对话只要产生代码、固件产物或文档更新，执行 `git status` 确认未混入 `work/`、`official/firmware_3.2-cn.bin`、`private/`、`firmware.bin`、`.venv/` 后，提交（`git commit`）并推送（`git push origin main`）。

## 4. 本机 Gemini 客户端与共享 GitHub MCP 状态
- `C:\Users\xiaolu\AppData\Local\Google\Gemini` 当前为 **Gemini Desktop GUI 应用（v1.29.3）**，不含 CLI 或 MCP Server 接口，暂不能由 agent 直接通过 MCP 联动调用。
- 如需后续在子项目中与本机 Gemini 共同构建并共享 GitHub MCP，可安装 `@google/gemini-cli`，并在 MCP 配置中共享同一套 GitHub MCP / `gh` 认证。

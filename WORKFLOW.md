# Yi M1 协作工作流（WORKFLOW）

## 1. 决策与执行分工
- **Neon**：负责架构分析、根因定位、逆向验证与方案决策。
- **Helium**：负责按既定方案精准改码、编译构建、运行验证与 Git 同步。

## 2. GitHub 私有仓库同步规范
- 私有仓库：`https://github.com/Phiedeir/yim1-m1-repro`（`private: true`）。
- 每次对话只要产生代码或固件产物更新，必须执行：
  1. 编译并验证 `out/7_3.2+增强版/M1PLUS.BIN`、`out/6_互传版/M1PLUS.BIN` 与 `tests/test_mta_proto.py`；
  2. `git status` 确认未包含 `DUMP`、`work/`、`official/`、`private/`、`firmware.bin`、`.venv/`；
  3. 提交（`git commit`）并推送（`git push origin main`）源码与 `out/*/M1PLUS.BIN` 产物。

## 3. 本机 Gemini 客户端与共享 GitHub MCP 状态
- `C:\Users\xiaolu\AppData\Local\Google\Gemini` 当前为 **Gemini Desktop GUI 应用（v1.29.3）**，不含 CLI 或 MCP Server 接口，暂不能由 agent 直接通过 MCP 联动调用。
- 如需后续在子项目中与本机 Gemini 共同构建并共享 GitHub MCP，可安装 `@google/gemini-cli`，并在 MCP 配置中共享同一套 GitHub MCP / `gh` 认证。

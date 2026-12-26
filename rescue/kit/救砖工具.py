#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""小蚁 M1 USB 救砖工具（单文件，Python 3.8+，只依赖 pyusb；libusb-package 可选）。

为什么有这个文件
================
2026-12-25 真机打通 BOOT 固件自带的 USB 升级通道（hostcomm），2026-12-26 用户确认
「官方 3.2-cn 包经 BOOT 的 USB mode=1 通道写入 MAIN 后，相机能正常开机」。
本文件把当时三个真机跑通的脚本（_extract/usb_notes/probe_296b_linux.py、
rehearse_no_write.py、flash_main.py）合并成一个跨平台（Linux / Windows / macOS）
子命令工具，并把安全守门做成**硬编码、无法被参数绕过**的。

协议事实（全部有出处；路径相对 m1-usb-rescue-portable/）
========================================================
- 设备：BOOT USB 模式枚举为 296b:0001「XACTI DSC (for BOOT)」，High Speed；
  EP 0x01 Bulk OUT 512、EP 0x82 Bulk IN 512，接口 bNumEndpoints=2，**配置描述符里没有 EP3**
  （HANDOFF.md:63；_extract/usb_notes/usb_desc.md；_extract/usb_notes/event12.md:104-108）。
- 事件 0x12 的触发（本次任务最大的突破）：主机往 EP 0x01 发一个整包 bulk OUT，OUT 完成即置位
  USB 控制器状态寄存器 0x21000148 低 8 位；事件轮询 0x22e3c 在 0x22f08/0x22f0c/0x22f10 返回 0x12；
  事件循环 0x1e1e4 跳 0x1e1a8 → 0x1e1b8 bl 0x1ddf4（全二进制唯一调用者）。
  **不需要任何唤醒序列 / 控制请求 / 魔法字节**（event12.md §3.2；HANDOFF.md:110-119）。
- 主机→设备帧：`1B 43 <u16 L LE> <payload> <u16 sum16 LE>`，总长 L+6。
  **必须整包一次 dev.write 写出**——拆成「4 字节头 + L+2」两次写，固件回裸 0x11（event12.md:133）。
- 设备→主机应答帧：`03 <seq> <u16 L LE> <payload> <u16 sum16 LE>`，sum16 = payload 逐字节 16 位和
  （event12.md:120-121）。读完应答帧必须向 EP 0x01 补发 1 字节 0x06（event12.md:127）。
- 裸单字节：0x06=ACK、0x15=重试/NAK、0x11=命令错误、0x18=数据/状态错误（event12.md:129）。
- 已实测的两条只读帧（event12.md:123-125）：
    cmd 4/0x1A  发 1b 43 02 00 04 1a 1e 00 → 收 03 00 0a 00 56 65 72 2d 42 4f 4f 54 61 00 ef 02（Ver-BOOTa\0）
    cmd 1/0x12  发 1b 43 02 00 01 12 13 00 → 收 03 00 04 00 01 00 00 00 01 00（u32 LE = 1）
- 7 步升级序列（_extract/usb_notes/upgrade_plan.md:21-29；第 1–5 步真机演练通过、第 6 步真机刷写成功）：
    1 只读探针 cmd 4/0x1A（可选）           1b 43 02 00 04 1a 1e 00（读完应答补发 06）
    2 解锁 cmd 0/0x20 u32 0x0FEDBEBE        1b 43 06 00 00 20 be be ed 0f 98 02 → 裸 0x06（不补发）
      只把值写进 RAM [0xC0107B44]（upgrade_plan.md:43-52）
    3 回读 cmd 1/0x20                       1b 43 02 00 01 20 21 00 → BE BE ED 0F（读完补发 06）
    4 首包 cmd 3/0x1D + firmware[0x0:0x4000] → 裸 0x06，只追加到 RAM 0x4554500C（upgrade_plan.md:62-74）
    5 0x02 续包 ×713（seq 0..0xC8，255→0 回绕）→ 每帧裸 0x06；0x15 原帧重发最多 6 次，
      0x18/0x11/其它字节/超时立即停（upgrade_plan.md:76-90）
    6 0x03 末包 seq 0xC9 + firmware[0xB28000:0xB29A00]（6656 字节）→ **不可逆**
      裸 0x06 = CheckFirm(1) 通过、TransFirm(1) 已开始写 MAIN；主机没有中止窗口
      0x15（再读一字节可能是 0x18）= CheckFirm 失败、未写闪存、必须断电复位（upgrade_plan.md:92-107）
    （第 7 步「写后存活探针」本工具不发：收到 0x06 后不再发送任何帧/字节。）
- 写闪存只写 MAIN（cmd 0x69 → PTBL area 5，base 扇区 0x10200，size 0x23600 扇区），
  与 BOOT（area 4，base 0x200）/ IPL 不重叠（upgrade_plan.md:148,162；flash_attempt.md:36-39）。
  BOOT 的 TransFirm 对 ND1/IPL 走 0xbe5c 打印 'Error Param %d'/'SKIP!' 后返回 1 **不写**
  （HANDOFF.md:105；rescue/小蚁M1 BOOT固件USB救砖通道与MAIN侧逆向成果.md §8）。任何路径都不能发 cmd 0x66（写 BOOT）
  或 0x64（写 IPL）（HANDOFF.md:104-105；flash_attempt.md:36-37）。
- 写完设备进 0xd354 死循环 / 自动关机、USB 断开消失（外部文档：约 20–90 秒）；主机侧无法区分
  「写成功」与「写中途复位」；host 命令 0..6 里没有读 NAND 的命令，所以「重刷不能证明写完整」
  （flash_attempt.md:23-33；HANDOFF.md:156）。
- 红绿蓝屏幕是**硬件问题**（屏幕延长排线有地方断了，2026-12-26 用户确认），不是固件问题。
  这是「静态分析的边界」的教训：几轮静态分析找不到 RGB 来源，正是因为它不在固件里。

本次任务踩过的坑（代码里对应位置也有注释）
==========================================
1. **只读守门读错字节**：曾把 frame[0]（帧头 0x1B）当命令码，导致任何帧都被拒；
   命令码在 frame[4]、子命令在 frame[5]（event12.md:136；HANDOFF.md:47）。selftest B7 是回归检查。
2. **拆包发送**：send_frame 拆成 4+4 两次写，固件回裸 0x11；必须整包一次 dev.write（event12.md:133,137）。
   selftest H1/H2 用假设备验证只调一次 dev.write。
3. **末包 = 不可逆**：一旦发出 0x03，主机没有中止窗口；写序先写开头 12 扇区 0xFF，中断即砖
   （upgrade_plan.md:125-130；HANDOFF.md:156）。
4. **重刷不能证明写完整**：TransFirm 在 mode=1 于 0xd2e8 丢弃返回值后进 0xd354 死循环
   （HANDOFF.md:156；小蚁M1 BOOT固件USB救砖通道与MAIN侧逆向成果.md §9.4）。
5. **设备权限**：Linux 上 /dev/bus/usb/BBB/DDD 默认 root:root 0664，需要 udev 规则或 chmod 0666；
   不要用 sudo 跑本脚本（event12.md:108；HANDOFF.md:19,25-32）。

安全守门（硬编码，参数无法绕过）
================================
- guard_frame() 是所有 Bulk OUT 帧的唯一出口：
  * 命令帧（首字节 0x1B、第二字节 0x43）只放行 (cmd, sub) ∈
    {(0x00,0x20), (0x01,0x20), (0x01,0x12), (0x04,0x1A), (0x03,0x1D)}；
    cmd 0x02/0x05/0x06 以及 0x64/0x66 恒被拒；长度字段必须等于实际总长-6 且 L ∈ [2, 0x8000]；
    帧尾 sum16 必须与 payload 重算一致。
  * 续帧（首字节 0x02）校验 L ∈ [1, 0x8000]、长度一致、sum16 一致。
  * 首字节只允许 0x1B / 0x02 / 0x03（0x03 另受授权约束）。
- 0x03 末包只能由 WriteAuthorization 放行；WriteAuthorization 只能由 authorize_write() 在
  confirm_write=True 时签发（同时再核对固件大小+SHA-256），授权里封存「按已校验固件尾部构造的期望末包」，
  guard 要求待发帧与它逐字节相等、seq 必须 = 续包数 mod 256 = 0xC9、长度必须 = 6656+6，
  且整个进程只允许发一帧（在 dev.write 之前就置位，write 抛错也不允许再试）。
- 固件：大小必须 11,704,832 字节且 SHA-256 必须等于
  92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4；**不提供任何覆盖开关**。
- flash 没有 --confirm-write：在打开/枚举设备之前就拒绝退出，不发送任何字节。
- 裸字节：主机→设备只允许 1 字节 0x06（应答帧之后的会话收尾）；0x1B 续帧、0x00/0xFF 轮询、0x15 等永不发送。
- 每帧等 ACK：0x15 原帧重发最多 6 次；0x18 / 0x11 / 其它字节 / 超时 → 立即停并明确提示未写闪存。
- 收到末包裸 0x06 之后，本脚本不再发送任何帧/字节（连 0x06 收尾也不补）。

用法
====
  python 救砖工具.py doctor                    环境自检（不向设备发数据）
  python 救砖工具.py selftest                  守门与帧构造自测（完全不碰设备）
  python 救砖工具.py probe                     只读探测（cmd 4/0x1A + cmd 1/0x20）
  python 救砖工具.py rehearse --firmware PATH  无写盘演练（第 1–5 步，绝不发 0x03）
  python 救砖工具.py flash --firmware PATH --confirm-write   正式写 MAIN（第 1–6 步，不可逆）
  python 救砖工具.py bundle [--ai ...]         结构化状态报告（--ai 只打印模型建议，不执行）

出处（相对 m1-usb-rescue-portable/）
===================================
HANDOFF.md；README.md；_extract/usb_notes/{event12,upgrade_plan,flash_attempt,rehearsal_result,
usb_desc,hostcomm,data_path,review_independent}.md；rescue/小蚁M1 BOOT固件USB救砖通道与MAIN侧逆向成果.md；
既有真机脚本 _extract/usb_notes/{probe_296b_linux,rehearse_no_write,flash_main}.py。
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import platform
import struct
import sys
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

TOOL_NAME = "救砖工具.py"
TOOL_VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# 常量（全部来自真机实测 / 已复核笔记）
# ---------------------------------------------------------------------------

# 设备与端点（HANDOFF.md:63,70-73；event12.md:104-108；usb_desc.md）
VID = 0x296B
PID = 0x0001
EP_OUT = 0x01          # EP1 Bulk OUT，wMaxPacketSize=512
EP_IN = 0x82           # EP2 Bulk IN，wMaxPacketSize=512
READ_MAX = 512
INTERFACE = 0

# 官方 3.2-cn firmware.bin（HANDOFF.md:21,108,141；README.md:70-71）
EXPECT_SIZE = 11704832
EXPECT_SHA256 = "92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4"
FW_HEADER_HINT = "LENGTH=7370752 C59Y1 VER=M1CN DVR=Ver1.42 SUM=937552776 ND1 IPL PTBL"
FW_DO_NOT_USE = "3.2-f3（SHA c3fbfc88…）或任何改版 / 修改版包"

# 升级布局（upgrade_plan.md:62-107；flash_main.py:33-39；rehearse_no_write.py:33-39）
CHUNK = 0x4000                    # 单帧数据 16384 字节（保守值，上限 0x8000）
FIRST_OFFSET = 0x0
CONT_OFFSET = 0x4000
CONT_END = 0xB28000               # 续包覆盖 [0x4000, 0xB28000)
TOTAL_CONT = (CONT_END - CONT_OFFSET) // CHUNK   # 713
FINAL_OFFSET = CONT_END           # 0xB28000
FINAL_LEN = EXPECT_SIZE - FINAL_OFFSET           # 6656
FINAL_SEQ = TOTAL_CONT % 256      # 0xC9 = 201
MAX_PAYLOAD = 0x8000              # 单帧 L 上限（upgrade_plan.md:73,156；0x1db08-0x1db2c 钳 0x8002）
MAX_RETRIES = 6                   # 同一帧 0x15 最多原帧重发 6 次（upgrade_plan.md:87；flash_main.py:224）
UNLOCK_MAGIC = 0x0FEDBEBE

FIRST_BYTE_COMMAND = 0x1B
FIRST_BYTE_CONT = 0x02
FIRST_BYTE_FINAL = 0x03


def _check_layout() -> None:
    """布局常量一旦被改错，import 就失败（不给错位刷写留机会）。"""
    problems: List[str] = []
    if FIRST_OFFSET + CHUNK != CONT_OFFSET:
        problems.append("FIRST_OFFSET + CHUNK != CONT_OFFSET")
    if CONT_OFFSET + TOTAL_CONT * CHUNK != FINAL_OFFSET:
        problems.append("CONT_OFFSET + TOTAL_CONT*CHUNK != FINAL_OFFSET")
    if FINAL_OFFSET + FINAL_LEN != EXPECT_SIZE:
        problems.append("FINAL_OFFSET + FINAL_LEN != EXPECT_SIZE")
    if TOTAL_CONT != 713 or FINAL_SEQ != 0xC9 or FINAL_LEN != 6656 or EXPECT_SIZE != 0xB29A00:
        problems.append("固定值不对：TOTAL_CONT=%d FINAL_SEQ=0x%02X FINAL_LEN=%d EXPECT_SIZE=0x%X（应为 713 / 0xC9 / 6656 / 0xB29A00）"
                        % (TOTAL_CONT, FINAL_SEQ, FINAL_LEN, EXPECT_SIZE))
    if problems:
        raise RuntimeError("升级布局常量自检失败：" + "；".join(problems))


_check_layout()

# 超时（毫秒，沿用真机脚本：flash_main.py:172-174,238,248；probe_296b_linux.py:192）
SEND_TIMEOUT_MS = 2000
ACK_TIMEOUT_MS = 1500
RESPONSE_TIMEOUT_MS = 1500
FINAL_FIRST_TIMEOUT_MS = 5000
FINAL_SECOND_TIMEOUT_MS = 5000
CLOSE_TIMEOUT_MS = 1000

# 退出码
EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2        # 用法 / 固件校验失败 / 依赖缺失 / 守门拒绝
EXIT_NO_DEVICE = 3    # 找不到 296b:0001
EXIT_PROTOCOL = 4     # 通信超时、意外应答、协议不符
EXIT_OPEN = 5         # 打不开设备（权限/驱动）或 claim 接口失败

EXIT_CODE_EPILOG = (
    "退出码：0 成功；1 一般失败；2 用法/固件校验失败/依赖缺失/守门拒绝；"
    "3 未找到 296b:0001；4 通信异常/意外应答/协议不符；5 打不开设备（权限/驱动）或 claim 失败。"
)


# ---------------------------------------------------------------------------
# 异常
# ---------------------------------------------------------------------------

class GuardError(PermissionError):
    """硬守门拒绝。继承 PermissionError，调用方一眼能看出「这是守门，不是 bug」。"""


class FirmwareError(ValueError):
    """固件校验失败（大小或 SHA-256 不符）。"""


# ---------------------------------------------------------------------------
# 帧构造与校验和
# ---------------------------------------------------------------------------

def sum16(data: bytes) -> int:
    """payload 逐字节 16 位和（event12.md:121）。"""
    return sum(data) & 0xFFFF


def build_cmd_frame(payload: bytes) -> bytes:
    """命令帧：1B 43 <u16 L LE> <payload> <u16 sum16 LE>，总长 L+6（event12.md:118-119）。"""
    payload = bytes(payload)
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload 太长：%d > 0x%X" % (len(payload), MAX_PAYLOAD))
    return (bytes([FIRST_BYTE_COMMAND, 0x43]) + struct.pack("<H", len(payload)) + payload
            + struct.pack("<H", sum16(payload)))


def build_cont_frame(seq: int, data: bytes) -> bytes:
    """0x02 续帧：02 <seq> <u16 L LE> <data> <u16 sum16 LE>，总长 L+6（upgrade_plan.md:79-81）。"""
    data = bytes(data)
    if len(data) > MAX_PAYLOAD:
        raise ValueError("续帧数据太长：%d > 0x%X" % (len(data), MAX_PAYLOAD))
    return (bytes([FIRST_BYTE_CONT, seq & 0xFF]) + struct.pack("<H", len(data)) + data
            + struct.pack("<H", sum16(data)))


def _build_final_frame_raw(seq: int, data: bytes) -> bytes:
    """内部构造 0x03 末包（upgrade_plan.md:92-96）。

    **不对外**：外部拿不到未授权末包——flash 只能通过 authorize_write() 拿到授权里封存的期望帧，
    再由 send_frame(auth=...) 放行。
    """
    data = bytes(data)
    if len(data) > MAX_PAYLOAD:
        raise ValueError("末包数据太长：%d > 0x%X" % (len(data), MAX_PAYLOAD))
    return (bytes([FIRST_BYTE_FINAL, seq & 0xFF]) + struct.pack("<H", len(data)) + data
            + struct.pack("<H", sum16(data)))


# ---------------------------------------------------------------------------
# 硬守门：白名单 + 写授权 + 唯一发送出口
# ---------------------------------------------------------------------------

# 命令帧白名单：(cmd, sub) —— cmd=frame[4]，sub=frame[5]（event12.md:136）。
ALLOWED_COMMAND_FRAMES = frozenset({
    (0x00, 0x20),   # 解锁：写 RAM [0xC0107B44] = u32 0x0FEDBEBE
    (0x01, 0x20),   # 回读 [0xC0107B44]（解锁验证）
    (0x01, 0x12),   # 只读常量 1（实测）
    (0x04, 0x1A),   # 版本 Ver-BOOTa\0（实测）
    (0x03, 0x1D),   # 首包：只把数据追加到 RAM 缓冲 0x4554500C
})

# 永久禁止的命令码：
#  0x02/0x05 不在白名单（0x05 会置 [0xC01084E4]=1，且与 cmd 3 同跳 0x1d974，不需要）；
#  0x06 查询也不在；
#  0x64 / 0x66 是写 IPL / 写 BOOT 的命令（HANDOFF.md:104-105；flash_attempt.md:36-37），任何路径都不许发。
PERMANENTLY_FORBIDDEN_CMDS = frozenset({0x02, 0x05, 0x06, 0x64, 0x66})

# 主机→设备唯一允许的裸字节：应答帧后的会话收尾 0x06（event12.md:127,150,154）。
ALLOWED_BARE_BYTES = frozenset({b"\x06"})

# 写授权：模块私有 seal；_AUTH_ISSUED 保证每进程最多签发一次；
# _final_state["sent"] 保证每进程最多发一帧末包。
_WRITE_SEAL = object()
_AUTH_ISSUED = False
_final_state: Dict[str, bool] = {"sent": False}


class WriteAuthorization:
    """0x03 末包的一次性写授权。只有 authorize_write() 能创建。

    说明：这是防误用、防参数绕过的硬守门，不是防同进程恶意代码（同进程 Python 无法真正私有）。
    """

    __slots__ = ("_seal", "frame", "seq", "data_len")

    def __init__(self, seal: Any, frame: bytes) -> None:
        if seal is not _WRITE_SEAL:
            raise TypeError("WriteAuthorization 只能由 authorize_write() 创建")
        self._seal = seal
        self.frame = bytes(frame)
        self.seq = self.frame[1]
        self.data_len = len(self.frame) - 6

    @property
    def sealed(self) -> bool:
        # 用 getattr 而不是 self._seal：object.__new__(WriteAuthorization) 伪造出来的对象没有 _seal
        # （__slots__），这里必须安全地返回 False，让守门抛 GuardError 而不是 AttributeError。
        return getattr(self, "_seal", None) is _WRITE_SEAL


def authorize_write(confirm_write: bool, firmware: bytes) -> WriteAuthorization:
    """签发 0x03 末包写授权（flash --confirm-write 的唯一入口）。

    不满足任一条件就抛 GuardError / FirmwareError：
    - confirm_write 不是 True（缺 --confirm-write）：拒绝构造末包；
    - 固件大小或 SHA-256 不符：拒绝（没有覆盖开关）；
    - 本进程已签发过授权；
    - 算出的末包不符合布局（seq 必须 = 续包数 mod 256 = 0xC9、数据必须是固件尾部 6656 字节）。
    """
    global _AUTH_ISSUED
    if confirm_write is not True:
        raise GuardError("没有 --confirm-write：拒绝构造 0x03 末包（不会触发 CheckFirm/TransFirm 写闪存）")
    validate_firmware_bytes(firmware)
    data = bytes(firmware[FINAL_OFFSET:FINAL_OFFSET + FINAL_LEN])
    if len(data) != FINAL_LEN:
        raise GuardError("固件尾部长度不是 %d 字节" % FINAL_LEN)
    frame = _build_final_frame_raw(FINAL_SEQ, data)
    if frame[0] != FIRST_BYTE_FINAL or frame[1] != FINAL_SEQ:
        raise GuardError("末包布局自检失败（首字节/seq）")
    if struct.unpack_from("<H", frame, 2)[0] != FINAL_LEN or len(frame) != FINAL_LEN + 6:
        raise GuardError("末包布局自检失败（长度）")
    if _AUTH_ISSUED:
        raise GuardError("本进程已签发过一次写授权：末包只允许发恰好一帧")
    _AUTH_ISSUED = True
    return WriteAuthorization(_WRITE_SEAL, frame)


def guard_frame(frame: bytes, auth: Optional[WriteAuthorization] = None) -> str:
    """所有要发往 EP 0x01 的帧都必须先过这里（唯一守门）。返回 "command" / "cont" / "final"。

    被拒抛 GuardError。这里的检查是硬编码的：没有任何命令行参数或环境变量能改变白名单、
    跳过 sum16/长度校验、或在没有授权时放行 0x03。
    """
    if not isinstance(frame, (bytes, bytearray)):
        raise GuardError("帧必须是 bytes/bytearray，收到 %r" % (type(frame),))
    frame = bytes(frame)
    n = len(frame)
    if n < 6:
        raise GuardError("帧太短（%d 字节）：最短是 6 字节的 0x02 续帧，命令帧至少 8 字节" % n)
    first = frame[0]

    # ---- 0x03 末包：不可逆，只允许「授权里封存的那一帧」，且全进程只放行一次 ----
    if first == FIRST_BYTE_FINAL:
        if auth is None:
            raise GuardError(
                "拒绝发送首字节 0x03 的帧：这是末包，会触发 CheckFirm(1)→TransFirm(1) 写闪存（不可逆）；"
                "只有 flash --confirm-write 才能构造和发送它")
        if not isinstance(auth, WriteAuthorization) or not auth.sealed:
            raise GuardError("拒绝发送 0x03 末包：授权对象无效（必须来自 authorize_write()）")
        if _final_state["sent"]:
            raise GuardError("拒绝再次发送 0x03 末包：整个流程只允许恰好一帧末包")
        if n != FINAL_LEN + 6:
            raise GuardError("拒绝发送 0x03 末包：帧长 %d，必须是 %d（%d 字节固件尾部 + 6）"
                             % (n, FINAL_LEN + 6, FINAL_LEN))
        if frame[1] != FINAL_SEQ:
            raise GuardError("拒绝发送 0x03 末包：seq=0x%02X，必须是续包数 mod 256 = 0x%02X"
                             % (frame[1], FINAL_SEQ))
        if not hmac.compare_digest(frame, auth.frame):
            raise GuardError(
                "拒绝发送 0x03 末包：帧内容与授权时按官方固件尾部构造的期望帧不一致"
                "（数据必须是 firmware.bin[0x%X:0x%X]，seq 0x%02X）"
                % (FINAL_OFFSET, FINAL_OFFSET + FINAL_LEN, FINAL_SEQ))
        return "final"

    # ---- 0x1B 命令帧 ----
    if first == FIRST_BYTE_COMMAND:
        if n < 8:
            raise GuardError("命令帧太短（%d 字节）：负载至少要有 cmd + sub 2 字节" % n)
        if frame[1] != 0x43:
            raise GuardError("拒绝发送非命令帧 0x%02X 0x%02X（命令帧头必须是 1B 43）" % (first, frame[1]))
        plen = struct.unpack_from("<H", frame, 2)[0]
        if plen < 2:
            raise GuardError("命令帧长度字段 L=%d 非法（至少为 2：cmd + sub）" % plen)
        if plen > MAX_PAYLOAD:
            raise GuardError("命令帧长度字段 L=%d 超过单帧上限 0x%X" % (plen, MAX_PAYLOAD))
        if n != plen + 6:
            raise GuardError("命令帧长度字段 L=%d 与实际总长 %d 不符（应为 L+6=%d）" % (plen, n, plen + 6))
        # 命令码在 frame[4]、子命令/tag 在 frame[5]。
        # frame[0]=0x1B / frame[1]=0x43 是帧头，不是命令码——这里曾经写成 frame[0]，
        # 导致任何帧都被拒（event12.md:136；HANDOFF.md:47）。别再改回去（selftest B7 守着）。
        cmd = frame[4]
        sub = frame[5]
        if cmd in PERMANENTLY_FORBIDDEN_CMDS:
            raise GuardError(
                "拒绝发送命令 0x%02X/0x%02X：cmd 0x%02X 被永久禁止"
                "（0x64=写 IPL、0x66=写 BOOT 永不发送；0x02/0x05/0x06 不在允许清单内）" % (cmd, sub, cmd))
        if (cmd, sub) not in ALLOWED_COMMAND_FRAMES:
            raise GuardError(
                "拒绝发送命令 0x%02X/0x%02X：不在白名单 {00/20, 01/20, 01/12, 04/1A, 03/1D} 内" % (cmd, sub))
        if struct.unpack_from("<H", frame, 4 + plen)[0] != sum16(frame[4:4 + plen]):
            raise GuardError("拒绝发送命令 0x%02X/0x%02X：帧尾 sum16 与 payload 重算不符" % (cmd, sub))
        return "command"

    # ---- 0x02 续帧 ----
    if first == FIRST_BYTE_CONT:
        plen = struct.unpack_from("<H", frame, 2)[0]
        if plen < 1:
            raise GuardError("续帧长度字段 L=%d 非法（至少 1 字节数据）" % plen)
        if plen > MAX_PAYLOAD:
            raise GuardError("续帧长度字段 L=%d 超过单帧上限 0x%X" % (plen, MAX_PAYLOAD))
        if n != plen + 6:
            raise GuardError("续帧长度字段 L=%d 与实际总长 %d 不符（应为 L+6=%d）" % (plen, n, plen + 6))
        if struct.unpack_from("<H", frame, 4 + plen)[0] != sum16(frame[4:4 + plen]):
            raise GuardError("拒绝发送续帧 seq=0x%02X：帧尾 sum16 与数据重算不符" % frame[1])
        return "cont"

    raise GuardError(
        "拒绝发送首字节 0x%02X 的帧：只允许 0x1B 命令帧、0x02 续帧，以及 flash --confirm-write 下唯一一帧 0x03 末包"
        % first)


def guard_bare_byte(data: bytes) -> None:
    """主机→设备的裸字节只允许 1 字节 0x06（应答帧后的会话收尾，event12.md:127）。

    0x1B 续帧（沿用旧长度，风险高）、0x00/0xFF 轮询（无固件依据）、0x15 等一律不发。
    """
    if not isinstance(data, (bytes, bytearray)) or bytes(data) not in ALLOWED_BARE_BYTES:
        raise GuardError(
            "拒绝发送裸字节 %s：主机→设备只允许 1 字节 0x06（应答帧后的会话收尾）；"
            "0x1B 续帧、0x00/0xFF 轮询、0x15 等永不发送"
            % (bytes(data).hex(" ") if isinstance(data, (bytes, bytearray)) and len(data) else repr(data)))


def send_frame(dev: Any, frame: bytes, auth: Optional[WriteAuthorization] = None,
               timeout: int = SEND_TIMEOUT_MS) -> str:
    """唯一把 frame 写到 EP 0x01 的入口：先过 guard_frame，再**整包一次** dev.write。

    为什么必须整包一次写：实测把帧拆成「4 字节头 + L+2」两次 bulk 写，固件回裸 0x11
    （命令错误），拿不到应答帧（event12.md:133；HANDOFF.md:80）。所以这里只调用一次 dev.write，
    绝不拆分、绝不循环写。
    """
    kind = guard_frame(frame, auth=auth)
    if kind == "final":
        if _final_state["sent"]:
            raise GuardError("拒绝再次发送 0x03 末包：整个流程只允许恰好一帧末包")
        # 在 dev.write 之前就置位：即使 write 抛错（字节可能已发出），也不允许再试第二帧末包。
        _final_state["sent"] = True
    written = dev.write(EP_OUT, frame, timeout=timeout)
    if written is not None and int(written) != len(frame):
        raise IOError("dev.write 只写出 %d/%d 字节（不重试；若这是末包请按『已发出』处理）"
                      % (int(written), len(frame)))
    return kind


def send_session_close(dev: Any) -> None:
    """应答帧之后的会话收尾：向 EP 0x01 发 1 字节 0x06（event12.md:127,150,154）。"""
    guard_bare_byte(b"\x06")
    written = dev.write(EP_OUT, b"\x06", timeout=CLOSE_TIMEOUT_MS)
    # 和 send_frame 一样检查返回值：1 字节短写（0 字节）必须报错，不能让调用方以为收尾已发出。
    if written is not None and int(written) != 1:
        raise IOError("dev.write 只写出 %s/1 字节（1 字节 0x06 收尾未写完）" % (written,))


# ---------------------------------------------------------------------------
# 应答解析
# ---------------------------------------------------------------------------

def parse_reply_frame(raw: bytes) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """解析设备→主机应答帧：03 <seq> <u16 L LE> <payload> <u16 sum16 LE>（event12.md:120-121）。

    返回 (info, error)。info = {flag, seq, len, payload, sum_field, sum_calc, sum_ok}。
    """
    if len(raw) < 6:
        return None, "应答帧太短（%d 字节）" % len(raw)
    flag = raw[0]
    if flag != 0x03:
        return None, "首字节不是 0x03（收到 0x%02X）" % flag
    seq = raw[1]
    plen = struct.unpack_from("<H", raw, 2)[0]
    if len(raw) != plen + 6:
        return None, "长度字段 L=%d 与实际总长 %d 不符（应为 %d）" % (plen, len(raw), plen + 6)
    payload = raw[4:4 + plen]
    sum_field = struct.unpack_from("<H", raw, 4 + plen)[0]
    sum_calc = sum16(payload)
    return {"flag": flag, "seq": seq, "len": plen, "payload": payload,
            "sum_field": sum_field, "sum_calc": sum_calc, "sum_ok": sum_field == sum_calc}, None


def describe_bare_byte(b: int) -> str:
    if b == 0x06:
        return "0x06 = ACK/成功"
    if b == 0x15:
        return "0x15 = 重试/NAK（请原帧重发；同一帧最多 6 次，第 7 次回 0x18）"
    if b == 0x11:
        return "0x11 = 命令错误（未知命令/参数）"
    if b == 0x18:
        return "0x18 = 数据/状态错误（seq 错/子命令错/状态非法/重试耗尽）"
    return "0x%02X = 未知裸字节" % b


def describe_raw_reply(raw: bytes) -> str:
    if len(raw) == 1:
        return describe_bare_byte(raw[0])
    return "非单字节应答（帧头 0x%02X）" % raw[0] if raw else "空应答"


def _format_hex(data: bytes, limit: int = 48) -> str:
    if len(data) <= limit:
        return data.hex(" ")
    return data[:limit].hex(" ") + " …（共 %d 字节）" % len(data)


def _format_exc(e: BaseException) -> str:
    text = "%s: %s" % (type(e).__name__, e)
    errno = getattr(e, "errno", None)
    if errno is not None and ("[Errno %s]" % errno) not in text:
        text = "[Errno %s] %s" % (errno, text)
    return text


# ---------------------------------------------------------------------------
# 固件硬校验（大小 + SHA-256；没有覆盖开关）
# ---------------------------------------------------------------------------

def validate_firmware_bytes(data: bytes) -> str:
    """硬校验官方 3.2-cn 包（HANDOFF.md:21,141；README.md:70-71）。

    大小必须 11,704,832 字节，SHA-256 必须匹配；不匹配抛 FirmwareError。
    **不提供覆盖开关**：没有任何参数/环境变量能绕过（任务要求：默认且唯一行为是拒绝）。
    """
    if len(data) != EXPECT_SIZE:
        raise FirmwareError("固件大小不对：%d 字节，必须是 %d 字节（官方 3.2-cn firmware.bin）"
                            % (len(data), EXPECT_SIZE))
    digest = hashlib.sha256(data).hexdigest()
    if not hmac.compare_digest(digest, EXPECT_SHA256):
        raise FirmwareError(
            "固件 SHA-256 不匹配：\n    实际 %s\n    期望 %s\n"
            "  必须是官方 3.2-cn firmware.bin；不要用 %s。" % (digest, EXPECT_SHA256, FW_DO_NOT_USE))
    return digest


def _firmware_header_summary(data: bytes) -> str:
    """只读地摘出包内文本头（仅展示，不参与守门）。"""
    try:
        head = data[:0x80].split(b"\r\n", 1)[0].split(b"\n", 1)[0].split(b"\x00", 1)[0]
        return head.decode("ascii", "replace").strip()
    except Exception:
        return ""


def load_and_validate_firmware(path: str) -> Tuple[bytes, Dict[str, Any]]:
    """读固件并校验；返回 (bytes, info)。Windows/Linux/macOS 上的中文路径都能直接读。"""
    if not path:
        raise FirmwareError("没有给 --firmware 路径")
    if not os.path.isfile(path):
        raise FirmwareError("找不到固件文件：%s" % path)
    size = os.path.getsize(path)
    if size != EXPECT_SIZE:
        raise FirmwareError("固件大小不对：%s 是 %d 字节，必须是 %d 字节" % (path, size, EXPECT_SIZE))
    with open(path, "rb") as f:
        data = f.read()
    digest = validate_firmware_bytes(data)
    info = {
        "path": os.path.abspath(path),
        "size": len(data),
        "sha256": digest,
        "header": _firmware_header_summary(data),
    }
    return data, info


# ---------------------------------------------------------------------------
# 运行记录（bundle 的「最近一次命令与输出」从这里读）
# ---------------------------------------------------------------------------

STATE_ENV = "YI_M1_RESCUE_STATE_DIR"
STATE_FILE = "last_run.json"


def state_dir() -> str:
    """最近一次运行记录的位置。优先环境变量 YI_M1_RESCUE_STATE_DIR，否则用户在系统里的缓存目录。"""
    override = os.environ.get(STATE_ENV)
    if override:
        return override
    sysname = platform.system()
    if sysname == "Windows":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "yi-m1-rescue")
    if sysname == "Darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Caches", "yi-m1-rescue")
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "yi-m1-rescue")


def state_path() -> str:
    return os.path.join(state_dir(), STATE_FILE)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _redact_argv(argv: List[str]) -> List[str]:
    """把 --api-key 的值从 argv 里抹掉（不写进运行记录）。"""
    out: List[str] = []
    skip_next = False
    for item in argv:
        if skip_next:
            out.append("<已隐去>")
            skip_next = False
            continue
        if item in ("--api-key", "--api_key"):
            out.append(item)
            skip_next = True
            continue
        if item.startswith("--api-key=") or item.startswith("--api_key="):
            out.append(item.split("=", 1)[0] + "=<已隐去>")
            continue
        out.append(item)
    return out


class RunLog:
    """一次子命令运行的记录；结束时写进状态文件（写失败不影响退出码）。bundle 自己不写。"""

    def __init__(self, command: str, argv: Optional[Sequence[str]] = None) -> None:
        self.command = command
        self.argv = _redact_argv(list(argv if argv is not None else sys.argv))
        self.steps: List[Dict[str, Any]] = []
        self.lines: List[str] = []
        self.device: Dict[str, Any] = {}
        self.permission_error: Optional[str] = None
        self.extra: Dict[str, Any] = {}
        self.started = _now_iso()

    def say(self, text: str = "") -> None:
        print(text)
        self.lines.append(text)
        if len(self.lines) > 400:
            self.lines = self.lines[-400:]

    def step(self, name: str, ok: bool, detail: str = "") -> None:
        self.steps.append({"name": name, "ok": bool(ok), "detail": detail})
        self.say("  %s %s%s" % ("✓" if ok else "✗", name, (" —— " + detail) if detail else ""))

    def save(self, exit_code: int) -> None:
        entry = {
            "time": self.started,
            "command": self.command,
            "argv": self.argv,
            "exit_code": int(exit_code),
            "device": self.device,
            "permission_error": self.permission_error,
            "steps": self.steps,
            "output_tail": self.lines[-80:],
            "extra": self.extra,
        }
        try:
            d = state_dir()
            os.makedirs(d, exist_ok=True)
            p = state_path()
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(entry, f, ensure_ascii=False, indent=2)
            os.replace(tmp, p)
        except OSError:
            pass
        except Exception:
            pass


def read_last_run() -> Optional[Dict[str, Any]]:
    try:
        with open(state_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 跨平台后端与设备枚举
# ---------------------------------------------------------------------------

def load_backend() -> Tuple[Any, Optional[str], List[str]]:
    """加载 libusb 后端：先系统 libusb-1.0，失败再 libusb-package。

    返回 (backend|None, source|None, errors)。不接触设备。
    """
    errors: List[str] = []
    try:
        import usb.backend.libusb1 as libusb1
    except Exception as e:
        return None, None, ["无法 import pyusb（%s）" % _format_exc(e)]
    try:
        backend = libusb1.get_backend()
        if backend is not None:
            return backend, "系统 libusb-1.0（usb.backend.libusb1.get_backend()）", errors
        errors.append("usb.backend.libusb1.get_backend() 返回 None：系统找不到 libusb-1.0")
    except Exception as e:
        errors.append("usb.backend.libusb1.get_backend() 异常：%s" % _format_exc(e))
    try:
        import libusb_package
    except ImportError:
        errors.append("未安装 libusb-package（可选回退）")
    except Exception as e:
        errors.append("import libusb_package 异常：%s" % _format_exc(e))
    else:
        try:
            backend = libusb_package.get_libusb1_backend()
            if backend is not None:
                return backend, "libusb-package（自带 libusb；版本 %s）" % getattr(libusb_package, "__version__", "未知"), errors
            errors.append("libusb_package.get_libusb1_backend() 返回 None")
        except Exception as e:
            errors.append("libusb_package.get_libusb1_backend() 异常：%s" % _format_exc(e))
    return None, None, errors


def backend_install_hints(sysname: str) -> List[str]:
    py = sys.executable or "python3"
    if sysname == "Linux":
        return [
            "安装 pyusb：%s -m pip install pyusb" % py,
            "系统需要 libusb-1.0：Debian/Ubuntu `sudo apt install libusb-1.0-0`；Fedora `sudo dnf install libusb1`；Arch `sudo pacman -S libusb`",
            "或装自带 libusb 的轮子：%s -m pip install libusb-package（本工具优先系统 libusb，找不到再用它）" % py,
        ]
    if sysname == "Windows":
        return [
            "安装 pyusb：%s -m pip install pyusb libusb-package" % py,
            "Windows 上建议一起装 libusb-package（自带 libusb-1.0.dll，不用自己找 dll）",
        ]
    if sysname == "Darwin":
        return [
            "安装 pyusb：%s -m pip install pyusb" % py,
            "系统需要 libusb：brew install libusb（或 %s -m pip install libusb-package 自带 dylib）" % py,
        ]
    return ["安装 pyusb，并确保系统有 libusb-1.0"]


def _read_sysfs_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return None


def _read_sysfs_bytes(path: str) -> Optional[bytes]:
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def _u16(buf: bytes, off: int) -> int:
    return buf[off] | (buf[off + 1] << 8)


def parse_descriptors(raw: bytes) -> Dict[str, Any]:
    """解析 Linux sysfs `descriptors` 原始字节（设备描述符 + 配置描述符树）。纯本地解析。"""
    out: Dict[str, Any] = {"device": {}, "configs": [], "endpoints": []}
    i = 0
    n = len(raw)
    cur_cfg: Optional[Dict[str, Any]] = None
    while i + 2 <= n:
        blen = raw[i]
        btype = raw[i + 1]
        if blen < 2 or i + blen > n:
            out["parse_error"] = "描述符在偏移 %d 处长度异常（bLength=%d）" % (i, blen)
            break
        chunk = raw[i:i + blen]
        if btype == 0x01 and blen >= 18:
            out["device"] = {
                "bLength": blen, "bcdUSB": _u16(chunk, 2), "bDeviceClass": chunk[4],
                "bDeviceSubClass": chunk[5], "bDeviceProtocol": chunk[6],
                "bMaxPacketSize0": chunk[7], "idVendor": _u16(chunk, 8), "idProduct": _u16(chunk, 10),
                "bcdDevice": _u16(chunk, 12), "iManufacturer": chunk[14], "iProduct": chunk[15],
                "iSerialNumber": chunk[16], "bNumConfigurations": chunk[17],
            }
        elif btype == 0x02 and blen >= 9:
            cur_cfg = {
                "wTotalLength": _u16(chunk, 2), "bNumInterfaces": chunk[4],
                "bConfigurationValue": chunk[5], "iConfiguration": chunk[6],
                "bmAttributes": chunk[7], "bMaxPower": chunk[8], "interfaces": [],
            }
            out["configs"].append(cur_cfg)
        elif btype == 0x04 and blen >= 9 and cur_cfg is not None:
            cur_cfg["interfaces"].append({
                "bInterfaceNumber": chunk[2], "bAlternateSetting": chunk[3],
                "bNumEndpoints": chunk[4], "bInterfaceClass": chunk[5],
                "bInterfaceSubClass": chunk[6], "bInterfaceProtocol": chunk[7], "endpoints": [],
            })
        elif btype == 0x05 and blen >= 7 and cur_cfg is not None and cur_cfg["interfaces"]:
            ep = {"bEndpointAddress": chunk[2], "bmAttributes": chunk[3],
                  "wMaxPacketSize": _u16(chunk, 4), "bInterval": chunk[6]}
            cur_cfg["interfaces"][-1]["endpoints"].append(ep)
            out["endpoints"].append(ep)
        i += blen
    return out


def _linux_sysfs_device(dev: Any) -> Optional[str]:
    """在 /sys/bus/usb/devices 下按 busnum/devnum 找到设备目录（判断 sysfs 属主用 uid/gid 属主会变）。"""
    base = "/sys/bus/usb/devices"
    try:
        names = os.listdir(base)
    except OSError:
        return None
    for name in names:
        d = os.path.join(base, name)
        bus_txt = _read_sysfs_text(os.path.join(d, "busnum"))
        dev_txt = _read_sysfs_text(os.path.join(d, "devnum"))
        try:
            if int(bus_txt or "") == dev.bus and int(dev_txt or "") == dev.address:
                return d
        except (TypeError, ValueError):
            continue
    return None


def _linux_permission_check(dev: Any) -> Dict[str, Any]:
    """检查 /dev/bus/usb/BBB/DDD 的权限（只 stat + open 节点，不传输任何 USB 数据）。"""
    out: Dict[str, Any] = {
        "node": None, "exists": False, "mode": None, "owner": None, "group": None,
        "readable": None, "writable": None, "os_open_ok": None, "error_text": None,
        "udev_rule_installed": None, "udev_rule_paths_checked": [], "ok": False,
    }
    rule_paths = [
        "/etc/udev/rules.d/99-xacti-296b.rules",
        "/run/udev/rules.d/99-xacti-296b.rules",
        "/usr/lib/udev/rules.d/99-xacti-296b.rules",
        "/lib/udev/rules.d/99-xacti-296b.rules",
    ]
    out["udev_rule_paths_checked"] = rule_paths
    out["udev_rule_installed"] = any(os.path.isfile(p) for p in rule_paths)
    if dev.bus is None or dev.address is None:
        out["error_text"] = "无法从 pyusb 得到 bus/address，不能定位 /dev/bus/usb 节点"
        return out
    node = "/dev/bus/usb/%03d/%03d" % (dev.bus, dev.address)
    out["node"] = node
    try:
        st = os.stat(node)
    except OSError as e:
        out["error_text"] = "%s" % e
        return out
    out["exists"] = True
    out["mode"] = "0%o" % (st.st_mode & 0o7777)
    try:
        import pwd
        out["owner"] = "%s(uid=%d)" % (pwd.getpwuid(st.st_uid).pw_name, st.st_uid)
    except Exception:
        out["owner"] = "uid=%d" % st.st_uid
    try:
        import grp
        out["group"] = "%s(gid=%d)" % (grp.getgrgid(st.st_gid).gr_name, st.st_gid)
    except Exception:
        out["group"] = "gid=%d" % st.st_gid
    out["readable"] = os.access(node, os.R_OK)
    out["writable"] = os.access(node, os.W_OK)
    try:
        fd = os.open(node, os.O_RDWR)
        os.close(fd)
        out["os_open_ok"] = True
        out["ok"] = True
    except OSError as e:
        out["os_open_ok"] = False
        out["ok"] = False
        out["error_text"] = "%s" % e    # 权限错误原文，例如 [Errno 13] Permission denied: '/dev/bus/usb/003/004'
    return out


def _pyusb_basic_report(dev: Any) -> Dict[str, Any]:
    """非 Linux：只用 pyusb 已缓存的设备描述符字段（不调用 get_string / get_active_configuration，不发控制请求）。"""
    return {
        "bLength": getattr(dev, "bLength", None),
        "bcdUSB": getattr(dev, "bcdUSB", None),
        "bDeviceClass": getattr(dev, "bDeviceClass", None),
        "bDeviceSubClass": getattr(dev, "bDeviceSubClass", None),
        "bDeviceProtocol": getattr(dev, "bDeviceProtocol", None),
        "bMaxPacketSize0": getattr(dev, "bMaxPacketSize0", None),
        "idVendor": getattr(dev, "idVendor", None),
        "idProduct": getattr(dev, "idProduct", None),
        "bcdDevice": getattr(dev, "bcdDevice", None),
        "bNumConfigurations": getattr(dev, "bNumConfigurations", None),
    }


def collect_device_status(usb_mod: Any, backend: Any) -> Dict[str, Any]:
    """只做只读枚举 + 只读系统文件检查；**不发送任何 USB 数据**、不 claim 接口。

    - Linux：读 /sys 拿描述符（纯文件），再 stat + open /dev/bus/usb 节点测权限（open 不传输数据）。
    - Windows / macOS：只用 pyusb 缓存的设备描述符字段；不尝试打开设备。
    返回 dict（doctor 打印 + bundle JSON 共用）。
    """
    sysname = platform.system()
    info: Dict[str, Any] = {
        "vid": "0x%04X" % VID, "pid": "0x%04X" % PID, "enumerated": False, "error": None,
        "bus": None, "address": None, "speed": None, "speed_text": None,
        "source": None, "descriptors": None, "sysfs": None, "sysfs_fields": None,
        "permission": None, "skipped": False,
    }
    try:
        dev = usb_mod.core.find(idVendor=VID, idProduct=PID, backend=backend)
    except Exception as e:
        info["error"] = _format_exc(e)
        return info
    if dev is None:
        return info
    info["enumerated"] = True
    info["bus"] = dev.bus
    info["address"] = dev.address
    info["speed"] = getattr(dev, "speed", None)
    info["speed_text"] = _speed_text(info["speed"])
    if sysname == "Linux":
        sysdir = _linux_sysfs_device(dev)
        info["sysfs"] = sysdir
        if sysdir:
            fields: Dict[str, Any] = {}
            for key in ("idVendor", "idProduct", "bcdDevice", "bDeviceClass", "manufacturer",
                        "product", "serial", "speed", "bConfigurationValue", "bNumInterfaces",
                        "busnum", "devnum"):
                val = _read_sysfs_text(os.path.join(sysdir, key))
                if val is not None:
                    fields[key] = val
            info["sysfs_fields"] = fields
            raw = _read_sysfs_bytes(os.path.join(sysdir, "descriptors"))
            if raw:
                info["descriptors"] = parse_descriptors(raw)
                info["source"] = "Linux sysfs %s/descriptors（纯文件读取，未访问设备）" % sysdir
        info["permission"] = _linux_permission_check(dev)
    else:
        info["descriptors"] = _pyusb_basic_report(dev)
        info["source"] = "pyusb 设备描述符缓存（未发控制请求）"
        if sysname == "Windows":
            note = ("Windows 没有 /dev 节点权限概念；能否打开取决于 296b:0001 是否绑了 WinUSB/libusb 驱动"
                    "（probe 打开失败时用 Zadig 重新绑定）")
        elif sysname == "Darwin":
            note = "macOS 不需要绑驱动；能否打开只取决于系统里是否有 libusb"
        else:
            note = "非 Linux 系统：不检查文件权限"
        info["permission"] = {"applicable": False, "ok": None, "note": note}
    return info


def _speed_text(speed: Any) -> str:
    mapping = {0: "未知", 1: "Low (1.5 Mbps)", 2: "Full (12 Mbps)", 3: "High (480 Mbps)",
               4: "Super (5 Gbps)", 5: "Super+ (10 Gbps)"}
    if isinstance(speed, int):
        return mapping.get(speed, "枚举值 %d" % speed)
    return str(speed)


def _ep_type(attr: int) -> str:
    t = attr & 0x03
    return {0: "control", 1: "isochronous", 2: "bulk", 3: "interrupt"}.get(t, "?")


# ---------------------------------------------------------------------------
# 打开设备（probe / rehearse / flash 用）
# ---------------------------------------------------------------------------

def _permission_denied(e: BaseException) -> bool:
    errno = getattr(e, "errno", None)
    text = str(e)
    return (errno in (13, 1) or "Access denied" in text or "Permission denied" in text
            or "Insufficient permissions" in text)


def _not_configured_error(e: BaseException) -> bool:
    """是否为「设备尚未配置」错误。

    pyusb 的 Device.get_active_configuration() 在设备未配置时抛 USBError('Configuration not set')
    （.venv .../usb/core.py:262）；只有这种错误才应该兜底调标准 SET_CONFIGURATION(1)，
    设备掉线/权限被拒等其它错误必须原样上抛，不能被掩盖。
    """
    text = str(e).lower()
    return "configuration not set" in text or "not configured" in text


def no_device_sentence(sysname: str) -> str:
    extra = ""
    if sysname == "Linux":
        extra = "（`lsusb -d 296b:0001` 应显示 XACTI DSC (for BOOT)）"
    elif sysname == "Windows":
        extra = "（设备管理器里应出现 XACTI DSC (for BOOT) / USB\\VID_296B&PID_0001；Code 28 无驱动属预期，需用 Zadig 绑 WinUSB）"
    return ("未找到 296b:0001（XACTI DSC (for BOOT)）。相机开机运行 MAIN 时不会枚举这个 ID —— "
            "这是正常的，只有 BOOT USB 模式才枚举。请让相机进入 BOOT USB 模式：电源开关 ON，按住背面 ▷ 和 ○，"
            "装入充满电的电池，保持 1–2 秒再松手，然后重试%s。" % extra)


def open_failure_sentence(sysname: str, raw_text: str) -> str:
    if sysname == "Windows":
        return ("无法打开 296b:0001 设备（原文：%s）。Windows 上最常见的原因是 296b:0001 还没绑定 WinUSB/libusb 驱动："
                "用 Zadig（管理员）选 XACTI DSC (for BOOT) → 目标驱动 WinUSB → Install，再重插相机/重新进 BOOT 模式；"
                "若已绑好，请确认没有其它程序占用设备。" % raw_text)
    if sysname == "Darwin":
        return ("无法打开 296b:0001 设备（原文：%s）。请确认已安装 libusb（brew install libusb，或 pip install libusb-package "
                "自带 dylib），并确认没有其它程序占用设备。" % raw_text)
    if sysname == "Linux":
        return ("无法打开 296b:0001 设备（原文：%s）。当前用户对 /dev/bus/usb 节点没有读写权限："
                "请按 doctor 的提示安装 udev 规则（99-xacti-296b.rules）或临时 chmod 0666 后重插相机；"
                "不要用 sudo 跑本脚本。" % raw_text)
    return ("无法打开 296b:0001 设备（原文：%s）。请检查权限（Linux 需 udev 规则，Windows 需 WinUSB 驱动，"
            "macOS 需 libusb）。" % raw_text)


def cleanup_device(dev: Any, usb_mod: Any) -> None:
    try:
        usb_mod.util.release_interface(dev, INTERFACE)
    except Exception:
        pass
    try:
        usb_mod.util.dispose_resources(dev)
    except Exception:
        pass


def open_rescue_device(usb_mod: Any, backend: Any, say: Callable[[str], None],
                       rec: Optional[RunLog] = None) -> Tuple[Any, int, str]:
    """打开 296b:0001 并 claim 接口 0；失败返回 (None, 退出码, 一句话原因)。

    只做 open + claim + 读配置描述符（仅当设备未配置时按 HANDOFF.md:115 调标准 SET_CONFIGURATION(1)），
    不发任何 hostcomm 帧。打开后校验端点确实是 EP 0x01 Bulk OUT / EP 0x82 Bulk IN（实测描述符），
    不符就拒绝发任何帧。
    """
    sysname = platform.system()
    try:
        dev = usb_mod.core.find(idVendor=VID, idProduct=PID, backend=backend)
    except Exception as e:
        text = _format_exc(e)
        if _permission_denied(e):
            if rec is not None:
                rec.permission_error = text
            return None, EXIT_OPEN, open_failure_sentence(sysname, text)
        return None, EXIT_NO_DEVICE, "查找 296b:0001 时出错：%s" % text
    if dev is None:
        return None, EXIT_NO_DEVICE, no_device_sentence(sysname)
    if rec is not None:
        rec.device.update({"found": True, "bus": dev.bus, "address": dev.address,
                           "speed": getattr(dev, "speed", None)})
    try:
        # 只 open 设备句柄，不传输数据（probe_296b_linux.py:120-129 同做法）；先显式打开是为了
        # 在最早处给出清楚的权限/驱动错误，否则会在后面读描述符时变成模糊异常。
        managed_open = getattr(getattr(dev, "_ctx", None), "managed_open", None)
        if managed_open is not None:
            managed_open()
    except Exception as e:
        text = _format_exc(e)
        if rec is not None:
            rec.permission_error = text
        return None, EXIT_OPEN, open_failure_sentence(sysname, text)

    claim_err: Optional[BaseException] = None
    try:
        usb_mod.util.claim_interface(dev, INTERFACE)
    except Exception as e:
        claim_err = e
        if sysname in ("Linux", "Darwin"):
            # 本设备在 Linux 上接口 0 无内核驱动（HANDOFF.md:17）；万一被别的驱动占着，尝试 detach 后再 claim。
            try:
                usb_mod.util.detach_kernel_driver(dev, INTERFACE)
                usb_mod.util.claim_interface(dev, INTERFACE)
                claim_err = None
            except Exception as e2:
                claim_err = e2
    if claim_err is not None:
        text = _format_exc(claim_err)
        if rec is not None:
            rec.permission_error = text
        cleanup_device(dev, usb_mod)
        return None, EXIT_OPEN, open_failure_sentence(sysname, "claim 接口 0 失败：" + text)

    # 读配置描述符并校验端点（读描述符是只读的；未配置时按 HANDOFF.md:115 调标准 SET_CONFIGURATION(1)）
    try:
        try:
            cfg = dev.get_active_configuration()
        except Exception as e:
            # 只对「设备未配置」兜底 SET_CONFIGURATION(1)；其它错误（掉线、权限、I/O 失败）不掩盖。
            if not _not_configured_error(e):
                raise
            dev.set_configuration(1)
            cfg = dev.get_active_configuration()
    except Exception as e:
        text = _format_exc(e)
        cleanup_device(dev, usb_mod)
        if _permission_denied(e) and rec is not None:
            rec.permission_error = text
        return None, EXIT_PROTOCOL, "读配置描述符失败（%s）；没有发送任何 hostcomm 帧。请先用 doctor 查看设备状态。" % text

    eps: List[Tuple[int, int, int]] = []
    try:
        for intf in cfg:
            for ep in intf:
                eps.append((int(ep.bEndpointAddress), int(ep.bmAttributes), int(ep.wMaxPacketSize)))
    except Exception as e:
        cleanup_device(dev, usb_mod)
        return None, EXIT_PROTOCOL, "遍历配置描述符失败（%s）；没有发送任何 hostcomm 帧。" % _format_exc(e)

    has_out = any(a == EP_OUT and (attr & 0x03) == 0x02 for a, attr, _ in eps)
    has_in = any(a == EP_IN and (attr & 0x03) == 0x02 for a, attr, _ in eps)
    if not (has_out and has_in):
        desc = ", ".join("0x%02X(attr=0x%02X,maxPacket=%d)" % e for e in eps) or "无"
        cleanup_device(dev, usb_mod)
        return None, EXIT_PROTOCOL, (
            "设备的端点与已知 296b:0001 BOOT 设备不符（找不到 EP 0x01 Bulk OUT 或 EP 0x82 Bulk IN；实际端点：%s）。"
            "拒绝发送任何帧。" % desc)
    if rec is not None:
        rec.device["endpoints"] = ["0x%02X" % a for a, _, _ in eps]
    say("设备已打开并 claim 接口 0：bus=%s address=%s；端点 0x01 Bulk OUT / 0x82 Bulk IN 校验通过" % (dev.bus, dev.address))
    return dev, EXIT_OK, ""


# ---------------------------------------------------------------------------
# 会话与帧交换
# ---------------------------------------------------------------------------

class DeviceSession:
    """一个已打开并 claim 的设备会话。所有发送都经过 send_frame / send_session_close 守门。"""

    def __init__(self, dev: Any, usb_mod: Any, auth: Optional[WriteAuthorization] = None) -> None:
        self.dev = dev
        self.usb_mod = usb_mod
        self.auth = auth

    def send(self, frame: bytes) -> str:
        return send_frame(self.dev, frame)

    def send_final(self) -> str:
        if self.auth is None:
            raise GuardError("没有写授权：拒绝发送 0x03 末包")
        return send_frame(self.dev, self.auth.frame, auth=self.auth)

    def close_session(self) -> Optional[str]:
        try:
            send_session_close(self.dev)
            return None
        except Exception as e:
            return _format_exc(e)

    def read_raw(self, timeout: int) -> Tuple[Optional[bytes], Optional[str]]:
        try:
            return bytes(self.dev.read(EP_IN, READ_MAX, timeout=timeout)), None
        except Exception as e:
            return None, _format_exc(e)


def exchange_bare_ack(sess: DeviceSession, frame: bytes, name: str,
                      say: Callable[[str], None], allow_retry: bool = True) -> Dict[str, Any]:
    """发一帧、等裸 0x06 ACK；0x15 原帧重发最多 MAX_RETRIES(6) 次；其它字节/超时立即失败。"""
    resend = 0
    while True:
        try:
            sess.send(frame)
        except GuardError:
            raise
        except Exception as e:
            return {"ok": False, "detail": "%s：发送失败（%s）" % (name, _format_exc(e)),
                    "retries": resend, "raw": None}
        raw, err = sess.read_raw(ACK_TIMEOUT_MS)
        if err is not None:
            return {"ok": False, "detail": "%s：等待 ACK 超时/读取失败（%s）" % (name, err),
                    "retries": resend, "raw": None}
        if raw == b"\x06":
            return {"ok": True, "detail": "收到裸 0x06（ACK）", "retries": resend, "raw": raw}
        if raw == b"\x15":
            if allow_retry and resend < MAX_RETRIES:
                resend += 1
                say("    [%s] 收到 0x15（重试/NAK）→ 原帧重发第 %d/%d 次" % (name, resend, MAX_RETRIES))
                continue
            return {"ok": False,
                    "detail": "%s：连续 %d 次 0x15（重试耗尽：每帧最多原帧重发 %d 次）"
                              % (name, resend + 1, MAX_RETRIES),
                    "retries": resend, "raw": raw}
        return {"ok": False,
                "detail": "%s：收到意外应答 %s ⇒ %s" % (name, _format_hex(raw), describe_raw_reply(raw)),
                "retries": resend, "raw": raw}


def exchange_response_frame(sess: DeviceSession, frame: bytes, expected_payload: Optional[bytes],
                            name: str, say: Callable[[str], None]) -> Dict[str, Any]:
    """发一帧、等设备应答帧 `03 <seq> <L> <payload> <sum16>`；0x15 原帧重发最多 6 次。"""
    resend = 0
    while True:
        try:
            sess.send(frame)
        except GuardError:
            raise
        except Exception as e:
            return {"ok": False, "detail": "%s：发送失败（%s）" % (name, _format_exc(e)),
                    "retries": resend, "raw": None, "payload": None}
        raw, err = sess.read_raw(RESPONSE_TIMEOUT_MS)
        if err is not None:
            return {"ok": False, "detail": "%s：等待应答帧超时/读取失败（%s）" % (name, err),
                    "retries": resend, "raw": None, "payload": None}
        if raw == b"\x15":
            if resend < MAX_RETRIES:
                resend += 1
                say("    [%s] 收到 0x15（重试/NAK）→ 原帧重发第 %d/%d 次" % (name, resend, MAX_RETRIES))
                continue
            return {"ok": False, "detail": "%s：连续 %d 次 0x15（重试耗尽）" % (name, resend + 1),
                    "retries": resend, "raw": raw, "payload": None}
        if len(raw) == 1:
            return {"ok": False,
                    "detail": "%s：收到裸字节 %s ⇒ %s" % (name, raw.hex(" "), describe_bare_byte(raw[0])),
                    "retries": resend, "raw": raw, "payload": None}
        info, perr = parse_reply_frame(raw)
        if perr is not None or info is None:
            return {"ok": False,
                    "detail": "%s：应答帧解析失败（%s）；原始字节 %s" % (name, perr, _format_hex(raw)),
                    "retries": resend, "raw": raw, "payload": None}
        if not info["sum_ok"]:
            return {"ok": False,
                    "detail": "%s：应答帧 sum16 不符（帧尾 0x%04X，重算 0x%04X）；原始字节 %s"
                              % (name, info["sum_field"], info["sum_calc"], _format_hex(raw)),
                    "retries": resend, "raw": raw, "payload": info["payload"]}
        if expected_payload is not None and info["payload"] != expected_payload:
            return {"ok": False,
                    "detail": "%s：应答 payload 不符（期望 %s，收到 %s）；原始字节 %s"
                              % (name, expected_payload.hex(" "), info["payload"].hex(" "), _format_hex(raw)),
                    "retries": resend, "raw": raw, "payload": info["payload"]}
        return {"ok": True,
                "detail": "应答帧正确（seq=%d，L=%d，sum16=0x%04X）"
                          % (info["seq"], info["len"], info["sum_calc"]),
                "retries": resend, "raw": raw, "payload": info["payload"]}


# ---------------------------------------------------------------------------
# 升级计划（所有帧在一次构建里守门校验；rehearse/flash 的帧都从这里来）
# ---------------------------------------------------------------------------

def build_upgrade_frames(fw: bytes, cont_count: int) -> Dict[str, Any]:
    """构造并守门校验第 1–5 步的全部帧（**不构造 0x03 末包**）。

    末包只能由 authorize_write() 生成（flash --confirm-write 专用）。
    """
    if not 0 <= cont_count <= TOTAL_CONT:
        raise ValueError("cont_count 必须在 0..%d" % TOTAL_CONT)
    if len(fw) != EXPECT_SIZE:
        raise FirmwareError("固件长度不是 %d 字节" % EXPECT_SIZE)
    probe = build_cmd_frame(bytes([0x04, 0x1A]))
    unlock = build_cmd_frame(bytes([0x00, 0x20]) + struct.pack("<I", UNLOCK_MAGIC))
    readback = build_cmd_frame(bytes([0x01, 0x20]))
    first = build_cmd_frame(bytes([0x03, 0x1D]) + fw[FIRST_OFFSET:FIRST_OFFSET + CHUNK])
    conts = [build_cont_frame(k % 256, fw[CONT_OFFSET + k * CHUNK:CONT_OFFSET + (k + 1) * CHUNK])
             for k in range(cont_count)]
    for fr in [probe, unlock, readback, first]:
        guard_frame(fr)
    for fr in conts:
        guard_frame(fr)
    return {"probe": probe, "unlock": unlock, "readback": readback, "first": first, "conts": conts}


# ---------------------------------------------------------------------------
# 各步骤（第 1–5 步只碰 RAM；第 6 步不可逆）
# ---------------------------------------------------------------------------

def step_1_probe(sess: DeviceSession, frame: bytes, say: Callable[[str], None], tag: str) -> Tuple[bool, str]:
    say("步骤 %s：只读探针 cmd 4/0x1A（期望应答帧 payload 'Ver-BOOTa\\0'）" % tag)
    say("    发 %d 字节（整包一次写出）：%s" % (len(frame), frame.hex(" ")))
    res = exchange_response_frame(sess, frame, b"Ver-BOOTa\x00", "只读探针", say)
    if not res["ok"]:
        return False, res["detail"] + "（未写闪存）"
    say("    收 %s" % _format_hex(res["raw"]))
    err = sess.close_session()
    if err is not None:
        return False, ("应答帧正确，但补发 1 字节 0x06 收尾失败（%s）；设备可能停在等收尾字节的状态，"
                       "建议断电并重新进 BOOT 模式后再试。" % err)
    say("    已补发 1 字节 0x06 收尾")
    return True, res["detail"]


def step_2_unlock(sess: DeviceSession, frame: bytes, say: Callable[[str], None], tag: str) -> Tuple[bool, str]:
    say("步骤 %s：解锁帧 cmd 0/0x20，u32 0x%08X（只写 RAM [0xC0107B44]）" % (tag, UNLOCK_MAGIC))
    say("    发 %d 字节（整包一次写出）：%s" % (len(frame), frame.hex(" ")))
    res = exchange_bare_ack(sess, frame, "解锁帧", say)
    if not res["ok"]:
        return False, res["detail"] + "（未写闪存；不要继续发首包）"
    say("    收到裸 0x06（cmd 0 的 ACK 本身即会话结束，不补发 0x06）")
    return True, "解锁帧已 ACK（仅写 RAM；必须靠第 3 步回读确认）"


def step_3_readback(sess: DeviceSession, frame: bytes, say: Callable[[str], None], tag: str) -> Tuple[bool, str]:
    say("步骤 %s：解锁回读 cmd 1/0x20（期望应答帧 payload BE BE ED 0F = 0x0FEDBEBE）" % tag)
    say("    发 %d 字节（整包一次写出）：%s" % (len(frame), frame.hex(" ")))
    res = exchange_response_frame(sess, frame, b"\xBE\xBE\xED\x0F", "解锁回读", say)
    if not res["ok"]:
        return False, res["detail"] + "（解锁未生效或协议异常；未写闪存，不要发首包）"
    val = struct.unpack("<I", res["payload"])[0]
    say("    收 %s → [0xC0107B44] = 0x%08X ✓" % (_format_hex(res["raw"]), val))
    err = sess.close_session()
    if err is not None:
        return False, "回读正确，但补发 1 字节 0x06 收尾失败（%s）；建议断电重插后再试。" % err
    say("    已补发 1 字节 0x06 收尾")
    return True, "回读 0x0FEDBEBE：解锁实测生效"


def step_4_first(sess: DeviceSession, frame: bytes, say: Callable[[str], None], tag: str) -> Tuple[bool, str]:
    say("步骤 %s：首包 cmd 3/0x1D + %d 字节（firmware[0x%X:0x%X]，只追加到 RAM 0x4554500C）"
        % (tag, CHUNK, FIRST_OFFSET, FIRST_OFFSET + CHUNK))
    say("    发 %d 字节（整包一次写出）：头 %s … 尾 %s" % (len(frame), frame[:6].hex(" "), frame[-2:].hex(" ")))
    res = exchange_bare_ack(sess, frame, "首包", say)
    if not res["ok"]:
        return False, res["detail"] + "（未写闪存；设备可能没进数据循环）"
    say("    收到裸 0x06（不补发 0x06）：设备进入内层数据循环 0x1da84")
    return True, "首包已 ACK，设备进入内层数据循环"


def step_5_cont(sess: DeviceSession, frames: List[bytes], say: Callable[[str], None], tag: str) -> Tuple[bool, str]:
    say("步骤 %s：0x02 续包 %d 帧（firmware[0x%X:0x%X]；seq 从 0 起每帧 +1，255→0 回绕）"
        % (tag, len(frames), CONT_OFFSET, CONT_OFFSET + len(frames) * CHUNK))
    if not frames:
        return True, "本轮没有续包要发（--frames 0）"
    retries_total = 0
    for k, frame in enumerate(frames):
        res = exchange_bare_ack(sess, frame, "续包 k=%d seq=0x%02X" % (k, k % 256), say)
        retries_total += res["retries"]
        if not res["ok"]:
            return False, (
                "续包 k=%d（seq=0x%02X，数据偏移 0x%X）失败：%s —— 未写闪存（第 6 步末包从未发送；"
                "rehearse 不构造它，flash 路径下也只是构造了、没有发）。"
                "重来必须先从第 2 步解锁 + 第 4 步首包重来，并先手动断电/复位。"
                % (k, k % 256, CONT_OFFSET + k * CHUNK, res["detail"]))
        if (k + 1) % 100 == 0 or k + 1 == len(frames):
            say("    已确认 %d/%d 帧（累计 0x15 重试 %d 次）" % (k + 1, len(frames), retries_total))
    return True, "%d/%d 续包全部收到裸 0x06（累计 0x15 重试 %d 次）" % (len(frames), len(frames), retries_total)


def step_6_final(sess: DeviceSession, say: Callable[[str], None], tag: str) -> Tuple[int, str]:
    """第 6 步：发 0x03 末包（不可逆）。返回 (退出码, 说明)。发出后绝不再发送任何帧/字节。"""
    auth = sess.auth
    if auth is None or not isinstance(auth, WriteAuthorization) or not auth.sealed:
        raise GuardError("没有有效写授权：拒绝进入第 6 步（0x03 末包）")
    frame = auth.frame
    say("步骤 %s：末包 0x03（不可逆）seq=0x%02X，数据 %d 字节（firmware[0x%X:0x%X]），帧总长 %d"
        % (tag, frame[1], auth.data_len, FINAL_OFFSET, FINAL_OFFSET + FINAL_LEN, len(frame)))
    say("    头 %s … 尾 %s" % (frame[:4].hex(" "), frame[-4:].hex(" ")))
    say("    ⚠️ 发出后主机没有中止窗口：设备会在同一调用栈里 CheckFirm(1)→TransFirm(1)，写序先写开头 12 扇区 0xFF。")
    try:
        sess.send_final()
    except GuardError:
        raise
    except Exception as e:
        return EXIT_PROTOCOL, (
            "发送末包时 USB 写入失败（%s）：设备可能已收到部分或全部帧，无法判断是否已开始写闪存。"
            "不要再发送任何帧，等设备掉线后手动断电重启观察。" % _format_exc(e))
    raw, err = sess.read_raw(FINAL_FIRST_TIMEOUT_MS)
    if err is not None:
        return EXIT_PROTOCOL, (
            "等待末包应答超时/读取失败（%s）：无法判断 CheckFirm/TransFirm 是否已开始。"
            "不要再发送任何帧，等设备掉线后手动断电重启观察。" % err)
    say("    收到 %s" % _format_hex(raw))
    if raw == b"\x06":
        say("")
        say("  → 收到裸 0x06：CheckFirm(1) 通过、TransFirm(1) 已开始写 MAIN 闪存。")
        say("  ⚠️ 不可逆：现在【不要断电、不要拔线、不要再发任何帧】——本脚本不会再发送任何东西，也不会自动重启。")
        say("  ⚠️ 写完（外部文档：约 20–90 秒）设备会进 0xd354 死循环 / 自动关机，USB 会断开消失 —— 那是写完的正常现象。")
        say("  ⚠️ 主机侧无法区分『写成功』与『写中途复位』：请等设备从 USB 消失后手动断电，再开机验证。")
        return EXIT_OK, "CheckFirm 通过、TransFirm 已开始写；设备随后会掉线，需手动断电开机验证"
    if raw == b"\x15":
        second, err2 = sess.read_raw(FINAL_SECOND_TIMEOUT_MS)
        if err2 is not None:
            second_text = "再读一字节超时/失败（%s）" % err2
        else:
            second_text = "再读一字节收到 %s" % _format_hex(second)
        say("  → 收到裸 0x15（%s）⇒ CheckFirm(1) 失败。" % second_text)
        say("  → 闪存未写（CheckFirm 在 TransFirm 之前就失败，TransFirm 没有被调用）。")
        say("  ⚠️ 必须手动断电/复位后再决定；【不得再发 0x03】——[0xC01084E7] 残留 1 时重发会直接重跑 CheckFirm/TransFirm。")
        return EXIT_PROTOCOL, "CheckFirm 失败（0x15），未写闪存；必须断电复位"
    if raw == b"\x18":
        say("  → 收到单个裸 0x18：seq 错或 0x29ee8 返回非 0（子命令/状态错）；未写闪存。")
        say("  ⚠️ 必须手动断电/复位后再决定；【不得再发 0x03】。")
        return EXIT_PROTOCOL, "单个 0x18，未写闪存；必须断电复位"
    if raw == b"\x11":
        say("  → 收到裸 0x11：命令错误（读帧失败）；没有走到 CheckFirm，未写闪存。")
        say("  ⚠️ 必须手动断电/复位后再决定；【不得再发 0x03】。")
        return EXIT_PROTOCOL, "0x11 命令错误，未写闪存；必须断电复位"
    say("  → 未知应答 %s：无法判断是否已写。不要再发送任何帧，等设备掉线后手动断电重启观察。" % _format_hex(raw))
    return EXIT_PROTOCOL, "未知应答，无法判断；不要再发任何帧，手动断电重启观察"


# ---------------------------------------------------------------------------
# 设备执行器（rehearse / flash 共用）
# ---------------------------------------------------------------------------

def _run_steps_on_device(fw: bytes, frames: Dict[str, Any], *, auth: Optional[WriteAuthorization],
                         do_final: bool, rec: RunLog, total_cont: int) -> int:
    """在设备上执行第 1–5 步（do_final=True 时再执行第 6 步）。"""
    say = rec.say
    # 延迟 import：selftest 与 flash（无 --confirm-write）不需要 pyusb。
    try:
        import usb
        import usb.core  # noqa: F401
        import usb.util  # noqa: F401
    except Exception as e:
        say("缺少依赖 pyusb：%s" % _format_exc(e))
        say("请先安装：%s -m pip install pyusb（可选 libusb-package）；或运行 doctor 查看环境。" % (sys.executable or "python3"))
        rec.step("依赖 pyusb", False, _format_exc(e))
        rec.save(EXIT_USAGE)
        return EXIT_USAGE

    backend, source, backend_errors = load_backend()
    if backend is None:
        say("找不到可用的 libusb 后端：")
        for msg in backend_errors:
            say("  - %s" % msg)
        for h in backend_install_hints(platform.system()):
            say("  · %s" % h)
        rec.step("libusb 后端", False, "; ".join(backend_errors))
        rec.save(EXIT_USAGE)
        return EXIT_USAGE
    say("libusb 后端：%s" % source)

    dev, code, err = open_rescue_device(usb, backend, say, rec)
    if dev is None:
        say("")
        say(err)
        rec.step("打开设备", False, err)
        rec.save(code)
        return code

    total_steps = 6 if do_final else 5
    exit_code = EXIT_FAIL
    try:
        sess = DeviceSession(dev, usb, auth=auth)

        ok, detail = step_1_probe(sess, frames["probe"], say, "1/%d" % total_steps)
        rec.step("只读探针 cmd 4/0x1A", ok, detail)
        if not ok:
            exit_code = EXIT_PROTOCOL
            return exit_code

        ok, detail = step_2_unlock(sess, frames["unlock"], say, "2/%d" % total_steps)
        rec.step("解锁帧 cmd 0/0x20", ok, detail)
        if not ok:
            exit_code = EXIT_PROTOCOL
            return exit_code

        ok, detail = step_3_readback(sess, frames["readback"], say, "3/%d" % total_steps)
        rec.step("解锁回读 cmd 1/0x20", ok, detail)
        if not ok:
            exit_code = EXIT_PROTOCOL
            return exit_code

        ok, detail = step_4_first(sess, frames["first"], say, "4/%d" % total_steps)
        rec.step("首包 cmd 3/0x1D（%d 字节）" % CHUNK, ok, detail)
        if not ok:
            exit_code = EXIT_PROTOCOL
            return exit_code

        ok, detail = step_5_cont(sess, frames["conts"], say, "5/%d" % total_steps)
        rec.step("0x02 续包 ×%d" % total_cont, ok, detail)
        if not ok:
            exit_code = EXIT_PROTOCOL
            return exit_code

        if not do_final:
            say("")
            if total_cont == TOTAL_CONT:
                say("演练完成：第 1–5 步全部通过，%d 个续包全部收到裸 0x06。" % total_cont)
            else:
                say("演练（部分）完成：只发了 %d/%d 个续包，全部收到裸 0x06。" % (total_cont, TOTAL_CONT))
            say("闪存未改：第 6 步 0x03 末包在本命令里从未构造、从未发送。")
            say("设备现在停在 0x1da84 内层数据循环等下一帧 —— 请手动断电重启"
                "（断电后 RAM 缓冲清空；再进 BOOT 模式要重新按 ▷+○ 装电池）。")
            exit_code = EXIT_OK
            return exit_code

        exit_code, detail = step_6_final(sess, say, "6/%d" % total_steps)
        rec.step("末包 0x03（不可逆）", exit_code == EXIT_OK, detail)
        return exit_code
    finally:
        cleanup_device(dev, usb)
        rec.save(exit_code)


# ---------------------------------------------------------------------------
# 子命令：rehearse
# ---------------------------------------------------------------------------

def _cmd_prefix() -> str:
    script = os.path.abspath(__file__)
    py = sys.executable or "python3"
    if " " in py:
        py = '"%s"' % py
    if " " in script:
        script = '"%s"' % script
    return "%s %s" % (py, script)


def cmd_rehearse(args: argparse.Namespace) -> int:
    rec = RunLog("rehearse", sys.argv)
    say = rec.say
    say("=== 小蚁 M1 救砖工具 · 无写盘演练（rehearse：第 1–5 步，绝不发 0x03 末包）===")
    say("【会不会向设备发数据】会：发送第 1–5 步的 hostcomm 帧（探针/解锁/回读/首包/续包，只碰 RAM，闪存不会改）。")
    say("")
    if not 0 <= args.frames <= TOTAL_CONT:
        say("--frames 必须在 0..%d 之间（收到 %d）" % (TOTAL_CONT, args.frames))
        rec.step("参数", False, "--frames 越界")
        rec.save(EXIT_USAGE)
        return EXIT_USAGE
    try:
        fw, fw_info = load_and_validate_firmware(args.firmware)
    except FirmwareError as e:
        say("固件校验失败：%s" % e)
        say("→ 没有打开设备、没有向设备发送任何数据。")
        rec.step("固件校验", False, str(e))
        rec.save(EXIT_USAGE)
        return EXIT_USAGE
    say("固件核对通过：%d 字节，SHA-256 %s…" % (len(fw), fw_info["sha256"][:16]))
    say("  路径：%s" % fw_info["path"])
    if fw_info.get("header"):
        say("  包内头：%s" % fw_info["header"])
    try:
        frames = build_upgrade_frames(fw, args.frames)
    except GuardError as e:
        say("守门拒绝：%s" % e)
        rec.step("守门自检", False, str(e))
        rec.save(EXIT_USAGE)
        return EXIT_USAGE
    say("守门通过：%d 帧（1 探针 + 1 解锁 + 1 回读 + 1 首包 + %d 续包），没有 0x03 末包"
        % (4 + args.frames, args.frames))
    say("  首包：头 %s …（总长 %d）" % (frames["first"][:8].hex(" "), len(frames["first"])))
    if frames["conts"]:
        say("  续包 k=0：头 %s …（总长 %d）" % (frames["conts"][0][:8].hex(" "), len(frames["conts"][0])))
    say("  覆盖数据 firmware[0x%X:0x%X]；末包区间 firmware[0x%X:0x%X]（%d 字节）不构造、不发送"
        % (FIRST_OFFSET, CONT_OFFSET + args.frames * CHUNK, FINAL_OFFSET, EXPECT_SIZE, FINAL_LEN))
    say("")
    if args.dry_run:
        say("--dry-run：只做了固件校验与守门自检，没有碰设备。")
        rec.step("dry-run", True, "未碰设备")
        rec.save(EXIT_OK)
        return EXIT_OK
    # 注意：rehearse 路径里 auth=None、do_final=False —— 下面这个调用链里没有构造/发送 0x03 的代码路径。
    return _run_steps_on_device(fw, frames, auth=None, do_final=False, rec=rec, total_cont=args.frames)


# ---------------------------------------------------------------------------
# 子命令：flash
# ---------------------------------------------------------------------------

def cmd_flash(args: argparse.Namespace) -> int:
    rec = RunLog("flash", sys.argv)
    say = rec.say
    say("=== 小蚁 M1 救砖工具 · 正式写 MAIN（flash：第 1–6 步，第 6 步不可逆）===")
    say("【会不会向设备发数据】会（仅当带 --confirm-write）：发送第 1–6 步的 hostcomm 帧；没有 --confirm-write 则拒绝且不碰设备。")
    say("")
    try:
        fw, fw_info = load_and_validate_firmware(args.firmware)
    except FirmwareError as e:
        say("固件校验失败：%s" % e)
        say("→ 没有打开设备、没有向设备发送任何数据。")
        rec.step("固件校验", False, str(e))
        rec.save(EXIT_USAGE)
        return EXIT_USAGE
    say("固件核对通过：%d 字节，SHA-256 %s…" % (len(fw), fw_info["sha256"][:16]))
    say("  路径：%s" % fw_info["path"])
    if fw_info.get("header"):
        say("  包内头：%s" % fw_info["header"])

    if not args.confirm_write:
        say("")
        say("拒绝：flash 没有带 --confirm-write —— 不会构造/发送 0x03 末包，也没有碰设备。")
        say("  · 未打开、未枚举设备；未 claim 接口；未向设备发送任何字节；闪存未被触碰。")
        say("  · 第 6 步（0x03 末包）会让设备 CheckFirm(1)→TransFirm(1) 写 MAIN 闪存，不可逆"
            "（写序先写开头 12 扇区 0xFF，中断即砖；发出后主机没有中止窗口）。")
        say("  · 只验证第 1–5 步（只碰 RAM、不写闪存）：%s rehearse --firmware <官方 firmware.bin>" % _cmd_prefix())
        say("  · 确认要写 MAIN：%s flash --firmware <官方 firmware.bin> --confirm-write" % _cmd_prefix())
        rec.step("拒绝发末包（缺 --confirm-write）", True, "未碰设备、未发送任何数据")
        rec.save(EXIT_USAGE)
        return EXIT_USAGE

    # 有 --confirm-write：签发写授权（内部再次核对固件、按固件尾部算期望末包）
    try:
        auth = authorize_write(True, fw)
    except (GuardError, FirmwareError) as e:
        say("守门拒绝：%s" % e)
        say("→ 没有打开设备、没有向设备发送任何数据。")
        rec.step("写授权", False, str(e))
        rec.save(EXIT_USAGE)
        return EXIT_USAGE
    try:
        frames = build_upgrade_frames(fw, TOTAL_CONT)
    except GuardError as e:
        say("守门拒绝：%s" % e)
        rec.step("守门自检", False, str(e))
        rec.save(EXIT_USAGE)
        return EXIT_USAGE

    say("守门通过：1 探针 + 1 解锁 + 1 回读 + 1 首包 + %d 续包 + 1 末包（seq 0x%02X，%d 字节数据）"
        % (TOTAL_CONT, FINAL_SEQ, FINAL_LEN))
    say("  末包：头 %s … 尾 %s（总长 %d）" % (auth.frame[:4].hex(" "), auth.frame[-4:].hex(" "), len(auth.frame)))
    say("  覆盖整个文件 [0x0:0x%X]" % len(fw))
    say("")
    if args.dry_run:
        say("--dry-run：只做了固件校验、写授权与守门自检，没有碰设备。")
        rec.step("dry-run", True, "未碰设备")
        rec.save(EXIT_OK)
        return EXIT_OK
    return _run_steps_on_device(fw, frames, auth=auth, do_final=True, rec=rec, total_cont=TOTAL_CONT)


# ---------------------------------------------------------------------------
# 子命令：probe
# ---------------------------------------------------------------------------

def _print_pyusb_descriptors(dev: Any, usb_mod: Any, say: Callable[[str], None]) -> None:
    say("设备信息（读描述符；不写设备）：")
    say("  bus=%s address=%s speed=%s" % (dev.bus, dev.address, _speed_text(getattr(dev, "speed", None))))
    say("  idVendor=0x%04X idProduct=0x%04X bcdDevice=0x%04X bDeviceClass=0x%02X bNumConfigurations=%d"
        % (dev.idVendor, dev.idProduct, dev.bcdDevice, dev.bDeviceClass, dev.bNumConfigurations))
    for name, idx in (("manufacturer", dev.iManufacturer), ("product", dev.iProduct),
                      ("serial", dev.iSerialNumber)):
        try:
            val = usb_mod.util.get_string(dev, idx) if idx else None
        except Exception as e:
            val = "<读取失败 %s>" % _format_exc(e)
        say("  %-12s: %r" % (name, val))
    try:
        cfg = dev.get_active_configuration()
        say("  configuration: bConfigurationValue=%s" % getattr(cfg, "bConfigurationValue", "?"))
        for intf in cfg:
            say("    interface %d alt %d bNumEndpoints=%d class=0x%02X/0x%02X/0x%02X"
                % (intf.bInterfaceNumber, intf.bAlternateSetting, intf.bNumEndpoints,
                   getattr(intf, "bInterfaceClass", 0), getattr(intf, "bInterfaceSubClass", 0),
                   getattr(intf, "bInterfaceProtocol", 0)))
            for ep in intf:
                say("      EP 0x%02X attr=0x%02X(%s) maxPacket=%d interval=%d"
                    % (ep.bEndpointAddress, ep.bmAttributes, _ep_type(int(ep.bmAttributes)),
                       ep.wMaxPacketSize, ep.bInterval))
    except Exception as e:
        say("  读配置描述符失败：%s" % _format_exc(e))


def step_probe_key(sess: DeviceSession, frame: bytes, say: Callable[[str], None], tag: str) -> Tuple[bool, str]:
    """只读密钥回读 cmd 1/0x20（读 RAM [0xC0107B44]）。值是什么都不算错：probe 不会写解锁魔数。"""
    say("步骤 %s：只读密钥回读 cmd 1/0x20（读 RAM [0xC0107B44]）" % tag)
    say("    发 %d 字节（整包一次写出）：%s" % (len(frame), frame.hex(" ")))
    res = exchange_response_frame(sess, frame, None, "密钥回读", say)
    if not res["ok"]:
        return False, res["detail"] + "（未写闪存）"
    payload = res["payload"]
    if payload is None or len(payload) != 4:
        return False, "应答 payload 长度不是 4 字节（收到 %s），不是预期的 u32 LE；原始字节 %s" % (
            payload.hex(" ") if payload is not None else "无", _format_hex(res["raw"]))
    val = struct.unpack("<I", payload)[0]
    say("    收 %s → 密钥回读 [0xC0107B44] = 0x%08X" % (_format_hex(res["raw"]), val))
    err = sess.close_session()
    if err is not None:
        return False, "应答帧正确，但补发 1 字节 0x06 收尾失败（%s）；建议断电并重新进 BOOT 模式后再试。" % err
    say("    已补发 1 字节 0x06 收尾")
    if val == UNLOCK_MAGIC:
        return True, "回读 0x0FEDBEBE：解锁已生效（设备当前处于已解锁状态；probe 本身不写解锁魔数）"
    if val == 0:
        return True, "回读 0x00000000：未解锁（正常 —— probe 不会写解锁魔数）"
    return True, "回读 0x%08X：不是解锁魔数 0x0FEDBEBE（当前未解锁，正常；probe 不会写解锁魔数）" % val


def cmd_probe(args: argparse.Namespace) -> int:
    rec = RunLog("probe", sys.argv)
    say = rec.say
    say("=== 小蚁 M1 救砖工具 · 只读探测（probe）===")
    say("【会不会向设备发数据】会：只发只读命令帧 cmd 4/0x1A 与 cmd 1/0x20（以及应答后的 1 字节 0x06 收尾）。不写闪存、不解锁。")
    say("")
    try:
        import usb
        import usb.core  # noqa: F401
        import usb.util  # noqa: F401
    except Exception as e:
        say("缺少依赖 pyusb：%s" % _format_exc(e))
        say("请先安装：%s -m pip install pyusb（可选 libusb-package）；或运行 doctor 查看环境。" % (sys.executable or "python3"))
        rec.step("依赖 pyusb", False, _format_exc(e))
        rec.save(EXIT_USAGE)
        return EXIT_USAGE
    backend, source, backend_errors = load_backend()
    if backend is None:
        say("找不到可用的 libusb 后端：")
        for msg in backend_errors:
            say("  - %s" % msg)
        for h in backend_install_hints(platform.system()):
            say("  · %s" % h)
        rec.step("libusb 后端", False, "; ".join(backend_errors))
        rec.save(EXIT_USAGE)
        return EXIT_USAGE
    say("libusb 后端：%s" % source)

    dev, code, err = open_rescue_device(usb, backend, say, rec)
    if dev is None:
        say("")
        say(err)
        rec.step("打开设备", False, err)
        rec.save(code)
        return code

    exit_code = EXIT_PROTOCOL
    try:
        _print_pyusb_descriptors(dev, usb, say)
        say("")
        frames = _probe_frames()
        sess = DeviceSession(dev, usb, auth=None)
        ok1, detail1 = step_1_probe(sess, frames["probe"], say, "1/2")
        rec.step("只读探针 cmd 4/0x1A（Ver-BOOTa）", ok1, detail1)
        if not ok1:
            exit_code = EXIT_PROTOCOL
            return exit_code
        say("")
        ok2, detail2 = step_probe_key(sess, frames["readback"], say, "2/2")
        rec.step("只读密钥回读 cmd 1/0x20", ok2, detail2)
        if not ok2:
            exit_code = EXIT_PROTOCOL
            return exit_code
        say("")
        say("probe 完成：Ver-BOOTa ✓；密钥回读 —— %s" % detail2)
        exit_code = EXIT_OK
        return exit_code
    finally:
        cleanup_device(dev, usb)
        rec.save(exit_code)


def _probe_frames() -> Dict[str, bytes]:
    """probe 只发两条只读帧：cmd 4/0x1A（Ver-BOOTa）与 cmd 1/0x20（密钥回读）；构造后立即守门校验。"""
    probe = build_cmd_frame(bytes([0x04, 0x1A]))
    readback = build_cmd_frame(bytes([0x01, 0x20]))
    guard_frame(probe)
    guard_frame(readback)
    return {"probe": probe, "readback": readback}


# ---------------------------------------------------------------------------
# 子命令：doctor / bundle 的环境采集与打印
# ---------------------------------------------------------------------------

def collect_environment(include_device: bool = True) -> Dict[str, Any]:
    """采集环境信息（Python / pyusb / 后端 / 设备枚举与描述符 / 权限）。**不发送任何 USB 数据**。"""
    sysname = platform.system()
    report: Dict[str, Any] = {
        "os": {
            "system": sysname,
            "release": platform.release(),
            "version": platform.version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "python": {"version": platform.python_version(), "executable": sys.executable,
                   "ok": sys.version_info >= (3, 8), "required": ">=3.8"},
        "pyusb": {"installed": False, "version": None, "error": None},
        "backend": {"ok": False, "source": None, "errors": []},
        "device": None,
    }
    usb_mod = None
    try:
        import usb
        import usb.core  # noqa: F401
        import usb.util  # noqa: F401
        usb_mod = usb
        report["pyusb"]["installed"] = True
        report["pyusb"]["version"] = getattr(usb, "__version__", "未知")
    except Exception as e:
        report["pyusb"]["error"] = _format_exc(e)

    backend = None
    if usb_mod is not None:
        backend, source, errs = load_backend()
        report["backend"] = {"ok": backend is not None, "source": source, "errors": errs}
    else:
        report["backend"]["errors"].append("pyusb 未安装，无法加载 libusb 后端")

    if include_device and backend is not None and usb_mod is not None:
        try:
            report["device"] = collect_device_status(usb_mod, backend)
        except Exception as e:
            report["device"] = {"vid": "0x%04X" % VID, "pid": "0x%04X" % PID, "enumerated": False,
                                "error": _format_exc(e)}
    else:
        report["device"] = {"vid": "0x%04X" % VID, "pid": "0x%04X" % PID, "enumerated": False,
                            "error": None, "skipped": True}
    return report


def print_environment_report(report: Dict[str, Any], say: Callable[[str], None]) -> None:
    osr = report["os"]
    say("[1/4] 操作系统")
    say("  %s（%s，%s）" % (osr["system"], osr["release"], osr["machine"]))
    say("  %s" % osr["platform"])
    say("")
    say("[2/4] Python")
    py = report["python"]
    say("  版本: %s（%s）" % (py["version"], "满足 >=3.8" if py["ok"] else "不满足：需要 Python 3.8+"))
    say("  解释器: %s" % py["executable"])
    say("")
    say("[3/4] pyusb 与 libusb 后端")
    pyusb = report["pyusb"]
    if pyusb["installed"]:
        say("  pyusb: 已安装（版本 %s）" % pyusb["version"])
    else:
        say("  pyusb: 未安装（%s）" % pyusb.get("error"))
    backend = report["backend"]
    if backend["ok"]:
        say("  libusb 后端: 可用 —— %s" % backend["source"])
    else:
        say("  libusb 后端: 不可用")
        for msg in backend["errors"]:
            say("    - %s" % msg)
    say("")
    say("[4/4] 设备 296b:0001（XACTI DSC (for BOOT)）")
    dev = report.get("device") or {}
    _describe_device_status(dev, osr["system"], say)


def _describe_device_status(dev: Dict[str, Any], sysname: str, say: Callable[[str], None]) -> None:
    if dev.get("skipped"):
        say("  跳过（没有可用的 pyusb / libusb 后端）")
        return
    if dev.get("error"):
        say("  枚举出错：%s" % dev["error"])
    if not dev.get("enumerated"):
        say("  枚举结果：未找到（VID %s / PID %s）" % (dev.get("vid"), dev.get("pid")))
        return
    say("  枚举结果：已找到 296b:0001")
    say("  bus=%s address=%s speed=%s" % (dev.get("bus"), dev.get("address"),
                                         "%s（枚举值 %s）" % (dev.get("speed_text"), dev.get("speed"))))
    if dev.get("source"):
        say("  描述符来源：%s" % dev["source"])
    if sysname == "Linux":
        sf = dev.get("sysfs_fields") or {}
        if sf:
            say("  sysfs: manufacturer=%r product=%r serial=%r bConfigurationValue=%s bNumInterfaces=%s"
                % (sf.get("manufacturer"), sf.get("product"), sf.get("serial"),
                   sf.get("bConfigurationValue"), sf.get("bNumInterfaces")))
        desc = dev.get("descriptors") or {}
        if desc.get("parse_error"):
            say("  描述符解析提示：%s" % desc["parse_error"])
        d = desc.get("device") or {}
        if d:
            say("  设备描述符: bcdUSB=0x%04X bDeviceClass=0x%02X bMaxPacketSize0=%d idVendor=0x%04X "
                "idProduct=0x%04X bcdDevice=0x%04X bNumConfigurations=%d"
                % (d["bcdUSB"], d["bDeviceClass"], d["bMaxPacketSize0"], d["idVendor"],
                   d["idProduct"], d["bcdDevice"], d["bNumConfigurations"]))
        for cfg in desc.get("configs", []):
            say("  配置描述符: wTotalLength=%d bNumInterfaces=%d bConfigurationValue=%d bmAttributes=0x%02X bMaxPower=%d"
                % (cfg["wTotalLength"], cfg["bNumInterfaces"], cfg["bConfigurationValue"],
                   cfg["bmAttributes"], cfg["bMaxPower"]))
            for intf in cfg["interfaces"]:
                say("    接口 %d alt %d: bNumEndpoints=%d class=0x%02X/0x%02X/0x%02X"
                    % (intf["bInterfaceNumber"], intf["bAlternateSetting"], intf["bNumEndpoints"],
                       intf["bInterfaceClass"], intf["bInterfaceSubClass"], intf["bInterfaceProtocol"]))
                for ep in intf["endpoints"]:
                    say("      端点 0x%02X attr=0x%02X(%s) wMaxPacketSize=%d bInterval=%d"
                        % (ep["bEndpointAddress"], ep["bmAttributes"], _ep_type(ep["bmAttributes"]),
                           ep["wMaxPacketSize"], ep["bInterval"]))
            eps = [ep for intf in cfg["interfaces"] for ep in intf["endpoints"]]
            if eps:
                has_out = any(ep["bEndpointAddress"] == EP_OUT and (ep["bmAttributes"] & 3) == 2
                              and ep["wMaxPacketSize"] == 512 for ep in eps)
                has_in = any(ep["bEndpointAddress"] == EP_IN and (ep["bmAttributes"] & 3) == 2
                             and ep["wMaxPacketSize"] == 512 for ep in eps)
                has_ep3 = any(ep["bEndpointAddress"] == 0x83 for ep in eps)
                if has_out and has_in and not has_ep3:
                    say("    ✓ 与实测描述符一致：EP 0x01 Bulk OUT 512、EP 0x82 Bulk IN 512、端点总数=%d、没有 EP3" % len(eps))
                else:
                    say("    ✗ 与实测描述符不一致：期望 EP 0x01 Bulk OUT 512 + EP 0x82 Bulk IN 512 且无 EP3；"
                        "实际端点=%s" % ", ".join("0x%02X" % ep["bEndpointAddress"] for ep in eps))
        perm = dev.get("permission") or {}
        if perm:
            say("  权限：节点 %s（owner=%s group=%s mode=%s）当前用户可读=%s 可写=%s"
                % (perm.get("node"), perm.get("owner"), perm.get("group"), perm.get("mode"),
                   perm.get("readable"), perm.get("writable")))
            if perm.get("os_open_ok") is True:
                say("  权限测试（只 open 节点，不传输数据）：可读写 ✓")
            elif perm.get("os_open_ok") is False:
                say("  权限测试（只 open 节点，不传输数据）：失败 —— %s" % perm.get("error_text"))
            say("  udev 规则 99-xacti-296b.rules：%s"
                % ("已安装" if perm.get("udev_rule_installed") else "未安装"))
    else:
        d = dev.get("descriptors") or {}
        if d:
            say("  设备描述符（pyusb 缓存，未发控制请求）: bcdUSB=0x%04X bDeviceClass=0x%02X bMaxPacketSize0=%s "
                "idVendor=0x%04X idProduct=0x%04X bcdDevice=0x%04X bNumConfigurations=%s"
                % (d.get("bcdUSB") or 0, d.get("bDeviceClass") or 0, d.get("bMaxPacketSize0"),
                   d.get("idVendor") or 0, d.get("idProduct") or 0, d.get("bcdDevice") or 0,
                   d.get("bNumConfigurations")))
        say("  端点/配置描述符：请用 probe 查看（probe 会读配置描述符并做只读探测）。")
        note = (dev.get("permission") or {}).get("note")
        if note:
            say("  权限/驱动：%s" % note)


def device_hints(sysname: str, dev: Dict[str, Any]) -> List[str]:
    """按操作系统给出针对性的下一步提示。"""
    hints: List[str] = []
    if not dev or dev.get("skipped"):
        return hints
    if dev.get("error"):
        hints.append("pyusb 枚举设备时出错：%s" % dev["error"])
    if not dev.get("enumerated"):
        hints.append("没有枚举到 VID 0x296B / PID 0x0001（XACTI DSC (for BOOT)）—— 相机不在 BOOT USB 模式时这是正常结果。")
        hints.append("相机开机运行 MAIN（正常拍摄）时不会枚举 296b:0001；只有 BOOT USB 模式才枚举。")
        hints.append("进入 BOOT USB 模式：电源开关 ON，按住背面 ▷ 和 ○，装入充满电的电池，保持 1–2 秒再松手。")
        if sysname == "Linux":
            hints.append("进入后用 `lsusb -d 296b:0001` 确认出现 XACTI DSC (for BOOT)；然后重跑：%s doctor" % _cmd_prefix())
        elif sysname == "Windows":
            hints.append("Windows 驱动：设备管理器里出现 XACTI DSC (for BOOT) / USB\\VID_296B&PID_0001（Code 28 无驱动属预期）"
                         "→ 用 Zadig（管理员）选它 → 目标驱动 WinUSB → Install；"
                         "或自签 INF 后 `pnputil /add-driver .\\XactiBootWinUSB.inf /install`"
                         "（INF 型号行写 USB\\VID_296B&PID_0001，不要带 REV_?8;0）。")
            hints.append("装好后重插相机 / 重新进 BOOT 模式，再重跑：%s doctor" % _cmd_prefix())
        elif sysname == "Darwin":
            hints.append("macOS 不需要绑驱动（装好 libusb 即可）；重新进 BOOT 模式后重跑：%s doctor" % _cmd_prefix())
        else:
            hints.append("重新进 BOOT 模式后重跑：%s doctor" % _cmd_prefix())
        return hints

    if sysname == "Linux":
        perm = dev.get("permission") or {}
        if perm:
            hints.append("设备节点 %s：owner=%s group=%s mode=%s；当前用户可读=%s 可写=%s"
                         % (perm.get("node"), perm.get("owner"), perm.get("group"), perm.get("mode"),
                            perm.get("readable"), perm.get("writable")))
            if perm.get("ok") is False:
                hints.append("权限不足：打开设备节点失败，原文：%s" % perm.get("error_text"))
                if perm.get("udev_rule_installed"):
                    hints.append("udev 规则文件 99-xacti-296b.rules 已存在但仍打不开：可能规则没 reload 或装好后没重插相机。"
                                 "可先临时放权限（你自己执行，需要 sudo；不要用 sudo 跑本脚本）：sudo chmod 0666 %s"
                                 % perm.get("node"))
                else:
                    hints.append("udev 规则未安装。请你自己执行下面这条 sudo 命令（不要用 sudo 跑本脚本）：")
                    hints.append("  sudo install -m 0644 m1-usb-rescue-portable/_extract/usb_notes/99-xacti-296b.rules "
                                 "/etc/udev/rules.d/99-xacti-296b.rules && sudo udevadm control --reload-rules && sudo udevadm trigger")
                hints.append("装好后重插相机（或重新进 BOOT 模式），再重跑：%s doctor" % _cmd_prefix())
            elif perm.get("ok") is True:
                hints.append("设备节点可读写 ✓ —— 可以运行：%s probe（只读探测，不写闪存）" % _cmd_prefix())
        else:
            hints.append("可以运行：%s probe（只读探测，不写闪存）" % _cmd_prefix())
    elif sysname == "Windows":
        hints.append("设备已枚举。若 probe 打开失败（Access denied / Not supported / Insufficient permissions），"
                     "说明 296b:0001 还没绑定 WinUSB：用 Zadig（管理员）选 XACTI DSC (for BOOT) → 目标驱动 WinUSB → Install，"
                     "重插后再试。")
        hints.append("驱动绑好后可以运行：%s probe（只读探测，不写闪存）" % _cmd_prefix())
        hints.append("中文路径：本脚本用 Python 3 的 unicode 路径 API，支持中文目录；若控制台乱码，请改用 Windows Terminal 或 chcp 65001。")
    elif sysname == "Darwin":
        hints.append("libusb 已能看到设备（macOS 不需要绑驱动）—— 可以运行：%s probe（只读探测，不写闪存）" % _cmd_prefix())
    else:
        hints.append("可以运行：%s probe（只读探测，不写闪存）" % _cmd_prefix())
    return hints


def next_step_hints(report: Dict[str, Any]) -> List[str]:
    sysname = report["os"]["system"]
    hints: List[str] = []
    if not report["python"]["ok"]:
        hints.append("Python 版本太旧（%s）：本工具需要 Python 3.8+。" % report["python"]["version"])
    if not report["pyusb"]["installed"]:
        hints.append("pyusb 未安装：%s -m pip install pyusb（可选再装 libusb-package）" % (sys.executable or "python3"))
    if report["pyusb"]["installed"] and not report["backend"]["ok"]:
        hints.extend(backend_install_hints(sysname))
    if report["backend"]["ok"]:
        hints.extend(device_hints(sysname, report.get("device") or {}))
    if sysname == "Linux":
        # 不论设备是否枚举、也不论 device_hints 是否提前返回，Linux 都要给 euid 相关提醒。
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            hints.append("提醒：当前以 root 运行。建议改用普通用户 + udev 规则运行本工具（不要用 sudo 跑）。")
        else:
            hints.append("Linux 提醒：不要用 sudo 跑本脚本；设备权限靠 udev 规则（99-xacti-296b.rules）或临时 chmod 0666。")
    if not hints:
        hints.append("环境正常。")
    return hints


# ---------------------------------------------------------------------------
# 子命令：doctor / selftest
# ---------------------------------------------------------------------------

def cmd_doctor(args: argparse.Namespace) -> int:
    rec = RunLog("doctor", sys.argv)
    say = rec.say
    say("=== 小蚁 M1 救砖工具 · 环境自检（doctor）===")
    say("【会不会向设备发数据】不会：只做只读枚举 + 读系统文件（Linux 只 open 节点测权限）；"
        "不发送任何 hostcomm 帧、不 claim 接口、不写设备。")
    say("")
    report = collect_environment(include_device=True)
    print_environment_report(report, say)
    say("")
    say("提示与下一步：")
    hints = next_step_hints(report)
    for h in hints:
        say("  · %s" % h)
    env_ok = report["python"]["ok"] and report["pyusb"]["installed"] and report["backend"]["ok"]
    exit_code = EXIT_OK if env_ok else EXIT_USAGE
    rec.step("环境自检", env_ok, "Python/pyusb/后端 %s" % ("可用" if env_ok else "不可用"))
    rec.extra["device_enumerated"] = bool((report.get("device") or {}).get("enumerated"))
    if not (report.get("device") or {}).get("enumerated"):
        say("")
        if env_ok:
            say("（设备不在是正常状态：相机开机运行 MAIN 时不会枚举 296b:0001。doctor 仍以退出码 0 结束，"
                "因为环境本身可用。）")
        else:
            say("（设备不在是正常状态：相机开机运行 MAIN 时不会枚举 296b:0001。但上面的环境检查没通过，"
                "doctor 以退出码 %d 结束 —— 请先按提示修好环境。）" % EXIT_USAGE)
    rec.save(exit_code)
    return exit_code


class _FakeDevice:
    """selftest 用的假设备：只记录 dev.write 调用，绝不碰 USB。"""

    def __init__(self) -> None:
        self.write_calls: List[Tuple[int, bytes, Any]] = []

    def write(self, endpoint: int, data: bytes, timeout: Any = None) -> int:
        self.write_calls.append((endpoint, bytes(data), timeout))
        return len(data)


def cmd_selftest(args: argparse.Namespace) -> int:
    rec = RunLog("selftest", sys.argv)
    say = rec.say
    say("=== 小蚁 M1 救砖工具 · selftest（守门与帧构造自测）===")
    say("【会不会向设备发数据】不会：完全不碰设备（不 import pyusb，只用内存里的假设备）。")
    say("")
    results: List[Tuple[bool, str]] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        results.append((bool(cond), "%s%s" % (name, (" —— " + detail) if detail else "")))

    def _raises(exc_type: Any, fn: Callable[[], Any]) -> bool:
        try:
            fn()
        except exc_type:
            return True
        except Exception:
            return False
        return False

    def _allowed(frame: bytes, auth: Any = None) -> bool:
        try:
            guard_frame(frame, auth=auth)
            return True
        except GuardError:
            return False

    def expect_reject(name: str, frame: bytes, auth: Any = None) -> None:
        try:
            guard_frame(frame, auth=auth)
        except GuardError as e:
            check(name, True, "已拒绝：%s" % e)
        except Exception as e:
            check(name, False, "抛出的不是 GuardError：%r" % (e,))
        else:
            check(name, False, "没有被拒绝！")

    def expect_allow(name: str, frame: bytes, want_kind: str, auth: Any = None) -> None:
        try:
            kind = guard_frame(frame, auth=auth)
            check(name, kind == want_kind, "放行（%s）" % kind)
        except Exception as e:
            check(name, False, "被误拒：%s" % e)

    # ---------- A. 帧构造逐字节对照（event12.md:123-125；upgrade_plan.md:46,57,66,81,95） ----------
    probe = build_cmd_frame(bytes([0x04, 0x1A]))
    check("A1 实测只读帧 cmd 4/0x1A 字节逐字节 = 1b430200041a1e00",
          probe.hex() == "1b430200041a1e00", probe.hex())
    const_frame = build_cmd_frame(bytes([0x01, 0x12]))
    check("A2 实测只读帧 cmd 1/0x12 字节逐字节 = 1b43020001121300",
          const_frame.hex() == "1b43020001121300", const_frame.hex())
    unlock = build_cmd_frame(bytes([0x00, 0x20]) + struct.pack("<I", UNLOCK_MAGIC))
    check("A3 解锁帧 = 1b4306000020bebeed0f9802（upgrade_plan.md:46）",
          unlock.hex() == "1b4306000020bebeed0f9802", unlock.hex())
    readback = build_cmd_frame(bytes([0x01, 0x20]))
    check("A4 回读帧 = 1b43020001202100（upgrade_plan.md:57）",
          readback.hex() == "1b43020001202100", readback.hex())
    first0 = build_cmd_frame(bytes([0x03, 0x1D]) + b"\x00" * CHUNK)
    # 注意：首包 payload = [0x03, 0x1D] + 数据，所以零数据时 sum16 = 0x03 + 0x1D = 0x0020（LE 20 00）。
    check("A5 首包头 = 1b 43 02 40 03 1d、L=0x4002、总长 16392、帧尾 sum16=0x0020（payload 含 cmd+sub）",
          first0[:6] == bytes.fromhex("1b430240031d")
          and struct.unpack_from("<H", first0, 2)[0] == 0x4002
          and len(first0) == 16392 and first0[-2:] == b"\x20\x00",
          "len=%d L=0x%X 尾=%s" % (len(first0), struct.unpack_from("<H", first0, 2)[0], first0[-2:].hex(" ")))
    cont0 = build_cont_frame(0, b"\x00" * CHUNK)
    check("A6 续包 k=0 帧头 = 02 00 00 40、总长 16390",
          cont0[:4] == bytes.fromhex("02000040") and len(cont0) == 16390, "len=%d" % len(cont0))
    cont_c8 = build_cont_frame(0xC8, b"\x00" * CHUNK)
    check("A7 续包 k=712 帧头 = 02 c8 00 40", cont_c8[:4] == bytes.fromhex("02c80040"), cont_c8[:4].hex(" "))
    check("A8 布局：713 续包、末包 seq=0xC9(=201)、末包 6656 字节、覆盖整个 11,704,832 字节文件",
          TOTAL_CONT == 713 and FINAL_SEQ == 0xC9 == 201 and FINAL_LEN == 6656
          and CONT_OFFSET + TOTAL_CONT * CHUNK == FINAL_OFFSET and FINAL_OFFSET + FINAL_LEN == EXPECT_SIZE,
          "TOTAL_CONT=%d FINAL_SEQ=0x%02X FINAL_LEN=%d" % (TOTAL_CONT, FINAL_SEQ, FINAL_LEN))
    final0 = _build_final_frame_raw(FINAL_SEQ, b"\x00" * FINAL_LEN)
    check("A9 末包（零数据）头 = 03 c9 00 1a、L=0x1A00、总长 6662",
          final0[:4] == bytes.fromhex("03c9001a") and len(final0) == FINAL_LEN + 6
          and struct.unpack_from("<H", final0, 2)[0] == FINAL_LEN, "len=%d" % len(final0))
    info1, err1 = parse_reply_frame(bytes.fromhex("03 00 0A 00 56 65 72 2D 42 4F 4F 54 61 00 EF 02"))
    check("A10 实测应答帧 1 解析：payload=Ver-BOOTa\\0，sum16=0x02EF",
          err1 is None and info1 is not None and info1["payload"] == b"Ver-BOOTa\x00"
          and info1["sum_ok"] and info1["sum_calc"] == 0x02EF, "%s" % (err1 or "ok"))
    info2, err2 = parse_reply_frame(bytes.fromhex("03 00 04 00 01 00 00 00 01 00"))
    check("A11 实测应答帧 2 解析：payload=u32 1，sum16=0x0001",
          err2 is None and info2 is not None and info2["payload"] == b"\x01\x00\x00\x00"
          and info2["sum_ok"] and info2["sum_calc"] == 0x0001, "%s" % (err2 or "ok"))
    info3, err3 = parse_reply_frame(bytes.fromhex("03 00 04 00 BE BE ED 0F 78 02"))
    check("A12 解锁回读应答帧（upgrade_plan.md:58）解析：payload=BE BE ED 0F，sum16=0x0278",
          err3 is None and info3 is not None and info3["payload"] == b"\xBE\xBE\xED\x0F"
          and info3["sum_ok"] and info3["sum_calc"] == 0x0278, "%s" % (err3 or "ok"))

    # ---------- B. 白名单命令帧被放行 ----------
    expect_allow("B1 放行 cmd 4/0x1A（实测只读帧）", bytes.fromhex("1b430200041a1e00"), "command")
    expect_allow("B2 放行 cmd 1/0x12（实测只读帧）", bytes.fromhex("1b43020001121300"), "command")
    expect_allow("B3 放行 cmd 1/0x20（解锁回读）", readback, "command")
    expect_allow("B4 放行 cmd 0/0x20（解锁帧，只写 RAM）", unlock, "command")
    expect_allow("B5 放行 cmd 3/0x1D（首包，只追加 RAM 缓冲）", first0, "command")
    expect_allow("B6 放行 0x02 续帧", cont0, "cont")
    check("B7 守门读的是 frame[4]/frame[5]（不是 frame[0]=0x1B）：04/1A 放行而 03/18 被拒（回归 event12.md:136）",
          _allowed(bytes.fromhex("1b430200041a1e00")) and not _allowed(bytes.fromhex("1b43020003181b00")), "")

    # ---------- C. 0x03 末包：无授权/伪造授权被拒；有授权也只能发恰好一帧 ----------
    expect_reject("C1 首字节 0x03 末包（无授权）被拒", final0)
    expect_reject("C2 首字节 0x03 末包（假 auth=object()）被拒", final0, auth=object())
    forged = object.__new__(WriteAuthorization)
    expect_reject("C3 首字节 0x03 末包（绕过构造函数伪造的 WriteAuthorization）被拒", final0, auth=forged)
    check("C4 WriteAuthorization 不能直接构造（seal 必须来自 authorize_write）",
          _raises(TypeError, lambda: WriteAuthorization(object(), final0)), "")
    # 按 authorize_write 成功后的形态构造一个真授权（模块私有 seal），检验「只放行期望帧本身」
    good_auth = WriteAuthorization(_WRITE_SEAL, final0)
    expect_allow("C5 带有效授权、与期望帧逐字节相等的末包被放行", final0, "final", auth=good_auth)
    bad_final = bytearray(final0)
    bad_final[-1] ^= 0xFF
    expect_reject("C6 带授权但帧内容与期望末包不一致（改了 1 字节）被拒", bytes(bad_final), auth=good_auth)
    wrong_seq = _build_final_frame_raw(0xC8, b"\x00" * FINAL_LEN)
    expect_reject("C7 带授权但 seq 不是 0xC9（续包数 mod 256）的末包被拒", wrong_seq, auth=good_auth)
    wrong_len = _build_final_frame_raw(FINAL_SEQ, b"\x00" * (FINAL_LEN - 1))
    expect_reject("C8 带授权但数据不是固件尾部 6656 字节（少 1 字节）的末包被拒", wrong_len, auth=good_auth)

    fake = _FakeDevice()
    saved_sent = _final_state["sent"]
    _final_state["sent"] = False
    try:
        try:
            kind = send_frame(fake, final0, auth=good_auth)
            check("C9 带有效授权发末包：send_frame 放行，且只调用 1 次 dev.write（整包一次写）",
                  kind == "final" and len(fake.write_calls) == 1 and fake.write_calls[0][1] == final0,
                  "write 次数=%d" % len(fake.write_calls))
        except Exception as e:
            check("C9 带有效授权发末包：send_frame 放行，且只调用 1 次 dev.write（整包一次写）",
                  False, "意外异常：%s" % e)
        try:
            send_frame(fake, final0, auth=good_auth)
            check("C10 第二帧 0x03 末包被拒（整个流程只允许恰好一帧）", False, "没有被拒绝")
        except GuardError as e:
            check("C10 第二帧 0x03 末包被拒（整个流程只允许恰好一帧）",
                  len(fake.write_calls) == 1, "已拒绝：%s" % e)
        except Exception as e:
            check("C10 第二帧 0x03 末包被拒（整个流程只允许恰好一帧）", False, "抛出的不是 GuardError：%r" % (e,))
    finally:
        _final_state["sent"] = saved_sent

    # ---------- D. 命令帧被拒：cmd 0x02/0x05/0x06/0x64/0x66、非白名单 sub、非法首字节 ----------
    for cmd in (0x02, 0x05, 0x06, 0x64, 0x66):
        expect_reject("D1 命令帧 cmd 0x%02X 被拒" % cmd, build_cmd_frame(bytes([cmd, 0x00])))
    for cmd, sub in ((0x00, 0x02), (0x00, 0x00), (0x01, 0x1A), (0x01, 0x00), (0x04, 0x20),
                     (0x03, 0x18), (0x06, 0x1A), (0x02, 0x20), (0x05, 0x1D)):
        expect_reject("D2 命令 0x%02X/0x%02X 不在白名单被拒" % (cmd, sub), build_cmd_frame(bytes([cmd, sub])))
    for first_byte in (0x00, 0xFF, 0x06, 0x1A, 0x04, 0x43, 0x01):
        bad = bytes([first_byte]) + bytes.fromhex("430200041a1e00")
        expect_reject("D3 首字节 0x%02X 不在 {0x1B, 0x02, 0x03} 被拒" % first_byte, bad)
    expect_reject("D4 帧头第二字节不是 0x43（1B 42 …）被拒", bytes.fromhex("1b420200041a1e00"))

    # ---------- E. 长度字段与实际长度不符被拒 ----------
    expect_reject("E1 命令帧 L=3 但实际总长 8（应 9）被拒", bytes.fromhex("1b430300041a1e00"))
    expect_reject("E2 命令帧 L=2 但实际总长 9 被拒", bytes.fromhex("1b430200041a1e0000"))
    expect_reject("E3 续帧 L=0x4000 但实际总长 8 被拒", bytes.fromhex("0200004000000000"))
    expect_reject("E4 续帧 L=0x0001 但实际总长 8（应 7）被拒", bytes.fromhex("0200000100000000"))
    expect_reject("E5 帧太短（5 字节）被拒", b"\x02\x00\x00\x00\x00")
    expect_reject("E6 命令帧 L=1（负载放不下 cmd+sub）被拒",
                  bytes([0x1B, 0x43]) + struct.pack("<H", 1) + b"\x04" + struct.pack("<H", 4))
    raw_big_cmd = (bytes([0x1B, 0x43]) + struct.pack("<H", 0x8001) + b"\x04\x1A"
                   + b"\x00" * (0x8001 - 2) + struct.pack("<H", sum16(b"\x04\x1A")))
    expect_reject("E7 命令帧 L=0x8001 超过单帧上限被拒", raw_big_cmd)
    expect_reject("E8 续帧 L=0x8001 超过单帧上限被拒",
                  bytes([0x02, 0x00]) + struct.pack("<H", 0x8001) + b"\x00" * 0x8001 + struct.pack("<H", 0))
    expect_reject("E9 续帧 L=0 被拒", bytes([0x02, 0x00]) + struct.pack("<H", 0) + struct.pack("<H", 0))

    # ---------- F. sum16 不符被拒 ----------
    bad_sum_cmd = bytearray(bytes.fromhex("1b430200041a1e00"))
    bad_sum_cmd[-1] ^= 0xFF
    expect_reject("F1 命令帧 sum16 不符被拒", bytes(bad_sum_cmd))
    bad_sum_cont = bytearray(cont0)
    bad_sum_cont[-2] ^= 0xFF
    expect_reject("F2 续帧 sum16 不符被拒", bytes(bad_sum_cont))

    # ---------- G. 裸字节白名单 ----------
    def _bare_ok(data: bytes) -> bool:
        try:
            guard_bare_byte(data)
            return True
        except GuardError:
            return False

    check("G1 裸字节 0x06 放行（应答帧后的会话收尾）", _bare_ok(b"\x06"), "")
    for data in (b"\x15", b"\x18", b"\x1b", b"\x00", b"\xff", b"\x06\x06", b""):
        check("G2 裸字节 %s 被拒（主机→设备只允许 1 字节 0x06）" % (data.hex(" ") or "<空>"),
              not _bare_ok(data), "")

    # ---------- H. 整包一次写出 ----------
    fake2 = _FakeDevice()
    send_frame(fake2, bytes.fromhex("1b430200041a1e00"))
    check("H1 send_frame 对只读帧只调 1 次 dev.write，且数据就是整帧（不拆包）",
          len(fake2.write_calls) == 1 and fake2.write_calls[0][0] == EP_OUT
          and fake2.write_calls[0][1] == bytes.fromhex("1b430200041a1e00"),
          "write 调用次数=%d" % len(fake2.write_calls))
    fake3 = _FakeDevice()
    send_frame(fake3, first0)
    check("H2 16392 字节长帧同样只调 1 次 dev.write（实测整包要求，event12.md:133）",
          len(fake3.write_calls) == 1 and len(fake3.write_calls[0][1]) == 16392
          and fake3.write_calls[0][1] == first0, "write 调用次数=%d" % len(fake3.write_calls))

    # ---------- I. 固件硬校验（没有覆盖开关） ----------
    check("I1 固件大小不符（16 字节）被拒",
          _raises(FirmwareError, lambda: validate_firmware_bytes(b"\x00" * 16)), "")
    big_wrong = b"\x00" * EXPECT_SIZE
    check("I2 固件大小对但 SHA-256 不符被拒（%d 字节全 0）" % EXPECT_SIZE,
          _raises(FirmwareError, lambda: validate_firmware_bytes(big_wrong)), "")
    del big_wrong
    check("I3 authorize_write(confirm_write=False, …) 拒绝构造末包（缺 --confirm-write）",
          _raises(GuardError, lambda: authorize_write(False, b"")), "")
    check("I4 authorize_write(confirm_write=True, 非官方字节) 仍被固件校验拒绝（哈希不能靠参数覆盖）",
          _raises(FirmwareError, lambda: authorize_write(True, b"")), "")
    check("I5 上面失败的 authorize_write 没有留下写授权（_AUTH_ISSUED 仍为 False）",
          _AUTH_ISSUED is False, "")
    check("I6 selftest 用过的假授权/假设备没有留下末包发送状态", _final_state["sent"] == saved_sent, "")
    pf = _probe_frames()
    check("I7 probe 的两条只读帧构造并过守门（cmd 4/0x1A、cmd 1/0x20）",
          pf["probe"].hex() == "1b430200041a1e00" and pf["readback"].hex() == "1b43020001202100", "")

    # ---------- J. 复核建议加固点（纯内存假设备，不碰 USB） ----------
    class _ShortWriteFake:
        def __init__(self, ret: int) -> None:
            self.ret = ret
            self.calls: List[Tuple[int, bytes]] = []

        def write(self, endpoint: int, data: bytes, timeout: Any = None) -> int:
            self.calls.append((endpoint, bytes(data)))
            return self.ret

    close_ok = _ShortWriteFake(1)
    send_session_close(close_ok)
    check("J1 send_session_close 发恰好 1 字节 0x06 到 EP 0x01",
          close_ok.calls == [(EP_OUT, b"\x06")], "calls=%r" % (close_ok.calls,))
    try:
        send_session_close(_ShortWriteFake(0))
        check("J2 send_session_close 对短写（0/1 字节）抛 IOError", False, "没有抛错")
    except IOError as e:
        check("J2 send_session_close 对短写（0/1 字节）抛 IOError", True, str(e))
    check("J3 _not_configured_error 只认「未配置」类错误，不掩盖掉线/权限错误",
          _not_configured_error(Exception("Configuration not set"))
          and not _not_configured_error(Exception("[Errno 19] No such device"))
          and not _not_configured_error(Exception("Access denied")), "")
    saved_geteuid = getattr(os, "geteuid", None)
    if saved_geteuid is not None:
        try:
            os.geteuid = lambda: 0  # type: ignore[assignment]
            rep = {"os": {"system": "Linux"}, "python": {"ok": True, "version": "3.8"},
                   "pyusb": {"installed": True}, "backend": {"ok": True},
                   "device": {"skipped": True}}
            hs = next_step_hints(rep)
            check("J4 Linux euid==0 且设备未枚举时仍给出「不要用 sudo」提醒",
                  any("不要用 sudo" in h for h in hs), "提示=%r" % (hs,))
        finally:
            os.geteuid = saved_geteuid
    else:
        check("J4 Linux euid==0 且设备未枚举时仍给出「不要用 sudo」提醒", True, "本平台无 os.geteuid，跳过")

    # ---------- 汇总 ----------
    passed = sum(1 for ok, _ in results if ok)
    total = len(results)
    say("")
    for ok, text in results:
        say("  [%s] %s" % ("PASS" if ok else "FAIL", text))
    say("")
    say("selftest：%d/%d 项通过" % (passed, total))
    exit_code = EXIT_OK if passed == total else EXIT_FAIL
    rec.step("selftest 汇总", exit_code == EXIT_OK, "%d/%d" % (passed, total))
    rec.save(exit_code)
    return exit_code


# ---------------------------------------------------------------------------
# 子命令：bundle（+ --ai）
# ---------------------------------------------------------------------------

ERROR_CODE_TABLE: List[Dict[str, str]] = [
    {"byte": "0x06", "direction": "设备→主机",
     "meaning": "ACK / 成功（cmd 0/2/3/5、数据帧接收、CheckFirm 通过后、TransFirm 开始前）",
     "source": "hostcomm.md §2.3；event12.md:129"},
    {"byte": "0x15", "direction": "设备→主机",
     "meaning": "重试/NAK（请原帧重发；同一帧最多 6 次，第 7 次回 0x18）；CheckFirm 失败时也发 0x15（紧跟 0x18）",
     "source": "hostcomm.md §2.3/§4；upgrade_plan.md:87,99"},
    {"byte": "0x11", "direction": "设备→主机",
     "meaning": "命令错误（未知命令/参数；实测拆包发送也回 0x11）",
     "source": "hostcomm.md §2.3；event12.md:133"},
    {"byte": "0x18", "direction": "设备→主机",
     "meaning": "数据/状态错误（seq 错、子命令错、状态非法、重试耗尽）",
     "source": "hostcomm.md §2.3/§4；upgrade_plan.md:88,100-101"},
    {"byte": "0x06", "direction": "主机→设备",
     "meaning": "应答帧之后的会话收尾事件（0x1d718 只等 1 字节）；本工具只在读完应答帧后发 1 字节 0x06",
     "source": "hostcomm.md §2.3；event12.md:127"},
    {"byte": "0x1B", "direction": "主机→设备",
     "meaning": "同会话续帧（会沿用旧 buf 长度，风险高）—— 本工具永不发送",
     "source": "hostcomm.md §3.1；HANDOFF.md:84,119"},
    {"byte": "0x00/0xFF", "direction": "主机→设备",
     "meaning": "旧笔记里的『轮询字节』，无固件依据 —— 本工具永不发送",
     "source": "HANDOFF.md:83"},
]

KNOWN_LESSONS: List[str] = [
    "只读守门读错字节：曾把 frame[0]（帧头 0x1B）当命令码导致任何帧都被拒；命令码在 frame[4]、子命令在 frame[5]（event12.md:136；HANDOFF.md:47）。selftest B7 是回归检查。",
    "拆包发送：send_frame 拆成 4 字节头 + L+2 两次写，固件回裸 0x11（命令错误）；必须整包一次 dev.write（event12.md:133）。本工具 send_frame 只调一次 dev.write，selftest H1/H2 用假设备验证。",
    "末包 = 不可逆：一旦发出 0x03，主机没有中止窗口；写序先写开头 12 扇区 0xFF，中断即砖（upgrade_plan.md:125-130；HANDOFF.md:156）。",
    "重刷不能证明写完整：BOOT 写 MAIN 时确实逐块读回比对（0xcc3c），但 TransFirm 在 mode=1 于 0xd2e8 丢弃返回值后进 0xd354 死循环；host 命令 0..6 里没有读 NAND 的命令（HANDOFF.md:156）。",
    "设备权限：Linux 上 /dev/bus/usb/BBB/DDD 默认 root:root 0664，需要 udev 规则或 chmod 0666；不要用 sudo 跑探测/刷写脚本（event12.md:108；HANDOFF.md:19）。",
    "写完设备自动关机、USB 断开消失（外部文档：约 20–90 秒）—— 这是写完的正常现象；主机侧无法区分写成功与中途复位（flash_attempt.md:23-33）。",
    "红绿蓝屏幕是硬件问题（屏幕延长排线有地方断了，2026-12-26 用户确认），不是固件问题；几轮静态分析找不到 RGB 来源，正是因为它不在固件里 —— 这是『静态分析的边界』的教训。",
    "MAIN 的 SD 更新检查开机不会自动跑（\\\\FIRMWARE.BIN 根目录检查函数 0x43c90 的唯一入口 0x41d78 只由消息 0x54 触发，MAIN 内找不到发送者），插卡没反应符合静态预期、不是卡不兼容；MAIN 的 SD 驱动接受 58.9 GB / 32 KB 簇 / MBR 的卡。",
    "MAIN 没有开机自检（90 项 boot marker 里没有 VERIFY/CRC 阶段）；IPL 只认分区记录不认内容（解码失败只在 0x80c8 打印 Decode Error! 仍返回 0）。",
    "ND1 与 IPL 在 BOOT 的 TransFirm 里不写（走 0xbe5c 打印 Error Param/SKIP 后返回 1）；外部群友文档说会写，与我们两轮独立复核冲突，以复核为准（HANDOFF.md:105）。",
    "写的是 MAIN（cmd 0x69 → PTBL area 5，base 扇区 0x10200，size 0x23600 扇区），与 BOOT（area 4，base 0x200）和 IPL 不重叠（upgrade_plan.md:148,162；flash_attempt.md:36-39）。",
    "BOOT 阶段没有屏幕输出；写完要手动断电再开机验证（HANDOFF.md:162）。",
    "官方 3.2-cn 包四段 SUM 按固件规则实算全部一致：MAIN 937552776、ND1 299791776、IPL 5714438、PTBL 5181；块起点 0x0/0x707900/0xB08800/0xB28900（HANDOFF.md:108,141）。",
]

KNOWN_LIMITATIONS: List[str] = [
    "主机侧无法区分『写成功』与『写中途复位』；写完设备自动关机 / USB 断开消失（外部文档约 20–90 秒）是唯一的外部信号（flash_attempt.md:23-33）。",
    "host 命令 0..6 里没有读 NAND 的命令 → 重刷不能证明上次写完整（HANDOFF.md:156）。",
    "第 6 步发出 0x03 后主机没有中止窗口；写序先写开头 12 扇区 0xFF（upgrade_plan.md:125-130）。",
    "第 6 步若收到 0x15（+0x18）= CheckFirm 失败、未写闪存，但 [0xC01084E7] 残留 1，必须断电复位，不能重发 0x03（upgrade_plan.md:99,106）。",
    "若设备 PTBL 与包内 PTBL 不一致，0x2082 分支语义未验证，属残余风险；静态无法读取设备 PTBL（upgrade_plan.md:161,169）。",
    "BOOT 阶段没有屏幕输出（HANDOFF.md:162）；写后要手动断电再开机验证。",
    "Linux 需 udev 规则或临时 chmod 0666；Windows 需 WinUSB/libusb 驱动（Zadig）；macOS 需 libusb。",
    "本工具不提供固件哈希覆盖开关：非官方 3.2-cn 包一律拒绝（大小 11,704,832 + SHA-256 92b3f1fd… 必须同时匹配）。",
    "设备不在（相机开机运行 MAIN 时不会枚举 296b:0001）时 probe/rehearse/flash 直接以退出码 3 结束，不发送任何数据。",
    "bundle 的『最近一次命令与输出』来自本机运行记录（Linux ~/.cache/yi-m1-rescue/last_run.json，Windows %LOCALAPPDATA%\\yi-m1-rescue\\last_run.json，macOS ~/Library/Caches/yi-m1-rescue/last_run.json；可用环境变量 YI_M1_RESCUE_STATE_DIR 覆盖）；bundle 自己不自写记录。",
]

AI_SYSTEM_PROMPT = """你是「小蚁 M1 USB 救砖工具 救砖工具.py」的诊断助手。你只输出文字建议；工具不会、你也不能执行任何命令。

事实基线（来自 2026-12-25 真机实测与独立复核，不要与之矛盾）：
1. 设备：相机进 BOOT USB 模式后枚举为 296b:0001「XACTI DSC (for BOOT)」，High Speed；EP 0x01 Bulk OUT 512、EP 0x82 Bulk IN 512，接口 bNumEndpoints=2，配置描述符里没有 EP3。相机开机运行 MAIN 时不会枚举 296b:0001，这是正常的。
2. 协议：主机→设备帧 1B 43 <u16 L> <payload> <u16 sum16>（总长 L+6），必须整包一次写出；设备→主机应答帧 03 <seq> <u16 L> <payload> <u16 sum16>；读完应答帧要向 EP 0x01 补发 1 字节 0x06；裸字节 0x06=ACK、0x15=重试、0x11=命令错误、0x18=数据/状态错误。
3. 事件 0x12 的触发：主机往 EP 0x01 发一个整包 bulk OUT 即可（OUT 完成置位寄存器 0x21000148 低 8 位 → 0x22e3c 返回 0x12 → 0x1e1b8 调 0x1ddf4），不需要任何唤醒序列/控制请求/魔法字节。
4. 升级 7 步（第 1–5 步只碰 RAM；第 6 步不可逆）：1) 只读探针 cmd 4/0x1A → Ver-BOOTa\\0；2) 解锁 cmd 0/0x20 u32 0x0FEDBEBE → 裸 0x06（只写 RAM [0xC0107B44]）；3) 回读 cmd 1/0x20 → BE BE ED 0F；4) 首包 cmd 3/0x1D + firmware[0x0:0x4000] → 裸 0x06；5) 0x02 续包 ×713，seq 0..0xC8，每帧裸 0x06，0x15 原帧重发最多 6 次；6) 0x03 末包 seq 0xC9 + firmware[0xB28000:0xB29A00]（6656 字节）→ 裸 0x06 = CheckFirm(1) 通过、TransFirm(1) 已开始写 MAIN，不可逆，主机没有中止窗口；0x15(+0x18) = CheckFirm 失败、未写闪存、必须断电复位；7) 可选存活探针 —— 本工具不发。
5. 写的是 MAIN（cmd 0x69 → PTBL area 5，base 扇区 0x10200），与 BOOT/IPL 不重叠。ND1 与 IPL 在 BOOT 的 TransFirm 里不写。任何情况下都不许发 cmd 0x66（写 BOOT）或 0x64（写 IPL）；命令白名单只有 (00,20)(01,20)(01,12)(04,1A)(03,1D)。
6. 固件硬校验：必须是官方 3.2-cn firmware.bin，11,704,832 字节，SHA-256 92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4；不匹配一律拒绝，没有覆盖开关。
7. 写完现象：设备进 0xd354 死循环 / 自动关机，USB 断开消失（外部文档：约 20–90 秒）；主机侧无法区分写成功与中途复位；host 命令里没有读 NAND 的命令，所以重刷不能证明写完整。写完要手动断电再开机验证。
8. 红绿蓝屏幕是硬件问题（屏幕延长排线断开，2026-12-26 用户确认），不是固件问题；不要再建议从固件里找 RGB。MAIN 的 SD 更新检查开机不会自动跑（插卡没反应符合预期，不是卡不兼容）。MAIN 没有开机自检。
9. 已实测：无写盘演练第 1–5 步 717 帧全部 ACK、零重试，闪存未改；正式刷写第 6 步收到裸 0x06，之后设备从 USB 消失，用户确认相机能正常开机。
10. 设备权限：Linux 的 /dev/bus/usb/BBB/DDD 默认 root:root 0664，需 udev 规则（99-xacti-296b.rules）或临时 chmod 0666，不要用 sudo 跑本脚本；Windows 必须绑 WinUSB/libusb（Zadig）；macOS 需 libusb。

输出要求：
- 只用中文，简短可操作，按顺序给出 1–5 条建议。
- 每条写明：命令（只能是 救砖工具.py 的子命令：doctor / selftest / probe / rehearse / flash / bundle）、是否向设备发数据、风险。
- 绝不要建议绕过工具直接发原始 USB 命令、修改白名单、发 cmd 0x64/0x66、刷非官方固件或修改哈希校验。
- 涉及 flash 必须提醒：需要 --confirm-write，第 6 步不可逆。
- 信息不足时明确说“需要用户确认/补充”，不要编造设备状态。
"""


def suggest_next_steps(report: Dict[str, Any]) -> List[Dict[str, Any]]:
    """根据当前状态给出下一步候选（给 AI 与人类看；本工具不会自动执行）。"""
    sysname = report["os"]["system"]
    steps: List[Dict[str, Any]] = []
    prefix = _cmd_prefix()

    if not report["python"]["ok"]:
        steps.append({"id": "fix-python", "title": "升级 Python 到 3.8+", "command": "",
                      "sends_data_to_device": False, "risk": "无"})
    if not report["pyusb"]["installed"]:
        steps.append({"id": "install-pyusb", "title": "安装 pyusb（可选 libusb-package）",
                      "command": "%s -m pip install pyusb libusb-package" % (sys.executable or "python3"),
                      "sends_data_to_device": False, "risk": "无"})
    if report["pyusb"]["installed"] and not report["backend"]["ok"]:
        steps.append({"id": "fix-libusb", "title": "让 libusb 后端可用", "command": "；".join(backend_install_hints(sysname)),
                      "sends_data_to_device": False, "risk": "无"})

    dev = report.get("device") or {}
    if report["backend"]["ok"]:
        if not dev.get("enumerated"):
            steps.append({
                "id": "enter-boot-mode",
                "title": "让相机进入 BOOT USB 模式：电源 ON，按住背面 ▷ 和 ○，装入电池保持 1–2 秒；"
                         "相机开机运行 MAIN 时不会枚举 296b:0001（正常）",
                "command": "lsusb -d 296b:0001" if sysname == "Linux" else "",
                "sends_data_to_device": False, "risk": "无"})
            if sysname == "Windows":
                steps.append({
                    "id": "bind-winusb",
                    "title": "Windows：用 Zadig（管理员）给 XACTI DSC (for BOOT) 绑 WinUSB 驱动，或 pnputil 安装自签 INF",
                    "command": "Zadig → XACTI DSC (for BOOT) → WinUSB → Install",
                    "sends_data_to_device": False, "risk": "无（绑定驱动本身需要管理员）"})
            steps.append({"id": "rerun-doctor", "title": "重跑 doctor 确认设备枚举与权限",
                          "command": "%s doctor" % prefix, "sends_data_to_device": False, "risk": "无"})
        else:
            perm = dev.get("permission") or {}
            if sysname == "Linux" and perm.get("ok") is False:
                steps.append({
                    "id": "linux-udev",
                    "title": "安装 udev 规则（需要你自己执行 sudo，不要用 sudo 跑本脚本），然后重插相机 / 重新进 BOOT 模式",
                    "command": "sudo install -m 0644 m1-usb-rescue-portable/_extract/usb_notes/99-xacti-296b.rules "
                               "/etc/udev/rules.d/99-xacti-296b.rules && sudo udevadm control --reload-rules && sudo udevadm trigger",
                    "sends_data_to_device": False, "risk": "无"})
                steps.append({"id": "rerun-doctor", "title": "重跑 doctor 确认权限",
                              "command": "%s doctor" % prefix, "sends_data_to_device": False, "risk": "无"})
            else:
                steps.append({
                    "id": "probe",
                    "title": "只读探测：读描述符 + cmd 4/0x1A（Ver-BOOTa）+ cmd 1/0x20（密钥回读），读完应答补发 0x06",
                    "command": "%s probe" % prefix, "sends_data_to_device": True, "risk": "只读，不写闪存"})
                steps.append({
                    "id": "rehearse",
                    "title": "无写盘演练（第 1–5 步，只碰 RAM，绝不发 0x03 末包；做完手动断电重启）",
                    "command": "%s rehearse --firmware <官方 firmware.bin>" % prefix,
                    "sends_data_to_device": True,
                    "risk": "只碰 RAM；需要官方 3.2-cn firmware.bin（大小+SHA-256 核对通过）"})
                steps.append({
                    "id": "flash",
                    "title": "正式写 MAIN（第 6 步 0x03 末包不可逆：写序先写开头 12 扇区 0xFF，中断即砖；写后手动断电重启验证）",
                    "command": "%s flash --firmware <官方 firmware.bin> --confirm-write" % prefix,
                    "sends_data_to_device": True, "risk": "不可逆"})
    steps.append({
        "id": "ai-second-opinion",
        "title": "把 bundle 交给 OpenAI 兼容接口做二次判断（只打印建议，绝不自动执行）",
        "command": "%s bundle --ai --api-base <URL> --api-key <KEY> --model <MODEL>" % prefix,
        "sends_data_to_device": False, "risk": "会把 bundle 发到模型 API"})
    steps.append({"id": "selftest", "title": "在任何设备操作前先跑守门自测",
                  "command": "%s selftest" % prefix, "sends_data_to_device": False, "risk": "无"})
    return steps


def _extract_permission_error(report: Dict[str, Any], last_run: Optional[Dict[str, Any]]) -> Optional[str]:
    dev = report.get("device") or {}
    perm = dev.get("permission") or {}
    if perm.get("error_text"):
        return perm["error_text"]
    if dev.get("error"):
        return dev["error"]
    if last_run and last_run.get("permission_error"):
        return last_run["permission_error"]
    return None


def _chat_completions_url(api_base: str) -> str:
    base = (api_base or "").strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def _run_ai_advice(bundle: Dict[str, Any], args: argparse.Namespace) -> int:
    """把 bundle 发给 OpenAI 兼容接口，只打印模型建议。绝不执行任何命令、绝不访问 USB 设备。"""
    api_base = (args.api_base or os.environ.get("OPENAI_BASE_URL") or os.environ.get("OPENAI_API_BASE")
                or "https://api.openai.com/v1")
    api_key = args.api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("YI_M1_AI_API_KEY")
    model = args.model or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"
    print()
    print("=== AI 建议（--ai）===")
    print("【会不会向设备发数据】不会：这一步只把 bundle 发给模型 API，只打印模型文字建议，绝不执行任何命令。")
    if not api_key:
        print("缺少 API key：请用 --api-key 或环境变量 OPENAI_API_KEY 提供。没有发送任何请求。")
        return EXIT_USAGE
    url = _chat_completions_url(api_base)
    print("接口：%s；模型：%s" % (url, model))
    user_text = (
        "以下是当前 bundle（JSON）：\n```json\n%s\n```\n"
        "请只输出下一步建议（中文、简短、可操作），每条标明命令、是否向设备发数据、风险。"
        % json.dumps(bundle, ensure_ascii=False, indent=2)
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": AI_SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ],
        "stream": False,
    }
    try:
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + api_key},
            method="POST")
    except Exception as e:
        print("构造模型请求失败：%s" % _format_exc(e))
        return EXIT_FAIL
    try:
        with urllib.request.urlopen(req, timeout=int(args.timeout)) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", "replace")[:2000]
        except Exception:
            detail = ""
        print("模型接口返回 HTTP %s：%s" % (e.code, detail))
        return EXIT_FAIL
    except Exception as e:
        print("调用模型接口失败：%s" % _format_exc(e))
        return EXIT_FAIL
    try:
        data = json.loads(body)
        content = data["choices"][0]["message"]["content"]
    except Exception:
        content = None
    if not isinstance(content, str) or not content.strip():
        print("模型返回不是预期的 chat/completions 结构，原文（截断）：%s" % body[:2000])
        return EXIT_FAIL
    print("----- 模型建议（仅供参考，脚本不会执行任何一条）-----")
    print(content.strip())
    print("----- /模型建议 -----")
    print("提醒：以上只是模型建议；本工具不会自动执行任何命令。涉及 flash 的建议请自行确认后再带 --confirm-write 运行。")
    return EXIT_OK


def cmd_bundle(args: argparse.Namespace) -> int:
    # 先读「上一次命令」的记录，再采集环境 —— bundle 自己不写运行记录，避免把有效记录冲掉。
    last_run = read_last_run()
    report = collect_environment(include_device=True)
    device = report.get("device") or {}
    bundle: Dict[str, Any] = {
        "generated_at": _now_iso(),
        "tool": {"name": TOOL_NAME, "version": TOOL_VERSION, "script": os.path.abspath(__file__)},
        "os": report["os"],
        "python": report["python"],
        "pyusb": report["pyusb"],
        "backend": report["backend"],
        "device": device,
        "permission_error_text": _extract_permission_error(report, last_run),
        "last_run": last_run,
        "error_codes": ERROR_CODE_TABLE,
        "firmware_requirement": {
            "size": EXPECT_SIZE,
            "sha256": EXPECT_SHA256,
            "header": FW_HEADER_HINT,
            "note": "不匹配一律拒绝；没有覆盖开关",
        },
        "allowed_command_frames": [
            {"cmd": "0x%02X" % c, "sub": "0x%02X" % s}
            for c, s in sorted(ALLOWED_COMMAND_FRAMES)
        ],
        "forbidden": {
            "command_frames": "cmd 0x02/0x05/0x06 不在白名单；cmd 0x64=写 IPL、0x66=写 BOOT 永不发送",
            "final_frame": "0x03 末包只允许 flash --confirm-write 构造并发恰好一帧（seq 0xC9、固件尾部 6656 字节）",
            "bare_bytes": "主机→设备只允许 1 字节 0x06（应答帧后的会话收尾）",
        },
        "upgrade_layout": {
            "chunk": CHUNK, "first_offset": FIRST_OFFSET, "cont_offset": CONT_OFFSET,
            "total_cont": TOTAL_CONT, "final_offset": FINAL_OFFSET, "final_len": FINAL_LEN,
            "final_seq": FINAL_SEQ, "irreversible_step": 6,
        },
        "known_error_code_semantics": ERROR_CODE_TABLE,
        "known_lessons": KNOWN_LESSONS,
        "known_limitations": KNOWN_LIMITATIONS,
        "next_steps": suggest_next_steps(report),
    }

    say = print
    say("=== 小蚁 M1 救砖工具 · bundle（结构化状态报告，给 AI / 排障用）===")
    say("【会不会向设备发数据】不会：只做只读枚举 + 读系统文件 + 读上次运行记录（不发送任何 hostcomm 帧）。"
        "加 --ai 时才会把本报告发给模型 API。")
    say("")
    print_environment_report(report, say)
    say("")
    say("[最近一次命令与输出]")
    if last_run:
        say("  时间: %s" % last_run.get("time"))
        say("  命令: %s（退出码 %s）" % (last_run.get("command"), last_run.get("exit_code")))
        say("  argv: %s" % " ".join(str(x) for x in (last_run.get("argv") or [])))
        steps = last_run.get("steps") or []
        if steps:
            say("  步骤:")
            for st in steps:
                say("    %s %s%s" % ("✓" if st.get("ok") else "✗", st.get("name"),
                                     (" —— " + st.get("detail", "")) if st.get("detail") else ""))
        tail = last_run.get("output_tail") or []
        if tail:
            say("  输出尾部（最后 %d 行）:" % len(tail))
            for line in tail[-30:]:
                say("    | %s" % line)
        if last_run.get("permission_error"):
            say("  权限错误原文: %s" % last_run.get("permission_error"))
    else:
        say("  没有记录（运行过 probe / rehearse / flash / doctor / selftest 之后才有）。记录位置：%s" % state_path())
    say("")
    say("[权限错误原文]")
    say("  %s" % (bundle["permission_error_text"] or "（无）"))
    say("")
    say("[已知错误码语义]")
    for item in ERROR_CODE_TABLE:
        say("  %-9s %s %s（%s）" % (item["byte"], item["direction"], item["meaning"], item["source"]))
    say("")
    say("[建议的下一步候选]（本工具不会自动执行）")
    for i, st in enumerate(bundle["next_steps"], 1):
        say("  %d. [%s] %s" % (i, st["id"], st["title"]))
        if st.get("command"):
            say("     命令: %s" % st["command"])
        say("     向设备发数据: %s；风险: %s" % ("是" if st["sends_data_to_device"] else "否", st["risk"]))
    say("")
    say("[已知限制]")
    for item in KNOWN_LIMITATIONS:
        say("  · %s" % item)
    say("")
    say("----- JSON -----")
    say(json.dumps(bundle, ensure_ascii=False, indent=2))
    say("----- /JSON -----")

    if args.ai:
        return _run_ai_advice(bundle, args)
    if args.api_base or args.api_key or args.model:
        say("（已给出 --api-base/--api-key/--model，但没加 --ai：不会调用模型接口。）")
    return EXIT_OK


# ---------------------------------------------------------------------------
# 命令行入口
# ---------------------------------------------------------------------------

def _configure_stdio() -> None:
    """Windows 控制台默认 GBK/cp936：统一成 UTF-8，避免中文路径与 ✓/⚠️ 文案编码报错。"""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    epilog = EXIT_CODE_EPILOG + "\n安全守门是硬编码的：命令行参数无法绕过白名单、固件校验、末包授权或整包写出。"
    ap = argparse.ArgumentParser(
        prog="救砖工具.py",
        description=(
            "小蚁 M1（Xacti 296b:0001『XACTI DSC (for BOOT)』）USB 救砖工具。\n"
            "走 BOOT 固件的 hostcomm 通道：只读探测、无写盘演练、把官方 3.2-cn firmware.bin 写入 MAIN 闪存"
            "（仅 flash 子命令，且必须 --confirm-write）。\n"
            "每个子命令的 --help 都写明它会不会向设备发数据。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=epilog,
    )
    ap.add_argument("--version", action="version", version="%(prog)s " + TOOL_VERSION)
    sub = ap.add_subparsers(dest="command", metavar="<子命令>")
    sub.required = True

    p = sub.add_parser(
        "doctor",
        help="环境自检（不向设备发数据）",
        description=(
            "环境自检：Python 版本 / pyusb 是否安装 / libusb 后端能否加载 / 设备 296b:0001 是否枚举 / 权限与驱动提示。\n"
            "【会不会向设备发数据】不会：只做只读枚举 + 读 /sys 等系统文件（Linux 只 open 设备节点测权限）；"
            "不发送任何 hostcomm 帧、不 claim 接口、不写设备。\n"
            "设备不在（相机开机运行 MAIN 时不会枚举 296b:0001）是正常状态，会给提示并以退出码 0 结束；"
            "只有 Python/pyusb/libusb 后端不可用时才退出 2。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXIT_CODE_EPILOG,
    )
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser(
        "selftest",
        help="守门与帧构造自测（完全不碰设备）",
        description=(
            "守门与帧构造自测：只读命令帧放行、0x03 末包无授权被拒、cmd 0x02/0x05/0x06 被拒、"
            "非法首字节被拒、长度字段不符被拒、实测两条只读帧字节与校验和逐字节正确、"
            "整包一次 dev.write、末包只允许发一帧、固件校验不可绕过。\n"
            "【会不会向设备发数据】不会：完全不碰设备（不 import pyusb，只用内存里的假设备）。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXIT_CODE_EPILOG,
    )
    p.set_defaults(func=cmd_selftest)

    p = sub.add_parser(
        "probe",
        help="只读探测：描述符 + cmd 4/0x1A + cmd 1/0x20（只发只读帧）",
        description=(
            "只读探测：读描述符，发 cmd 4/0x1A（期望 Ver-BOOTa\\0）与 cmd 1/0x20（回读 RAM [0xC0107B44]），"
            "读完应答帧补发 1 字节 0x06。\n"
            "【会不会向设备发数据】会：只发只读命令帧（不写闪存、不解锁、不发 cmd 0/3/5）。\n"
            "注意：读描述符包括 usb.util.get_string 发出的标准只读控制读（GET_DESCRIPTOR 字符串），"
            "所以 probe 不是零访问——与 doctor/bundle 只读枚举、不发任何控制请求不同。\n"
            "cmd 1/0x20 的回读值是什么都不算错：probe 不写解锁魔数，未解锁时通常回 0x00000000。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXIT_CODE_EPILOG,
    )
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser(
        "rehearse",
        help="无写盘演练：第 1–5 步（会发数据；只碰 RAM，绝不发 0x03 末包）",
        description=(
            "无写盘演练：只发第 1–5 步（探针 → 解锁 → 回读 → 首包 → 0x02 续包）。\n"
            "【会不会向设备发数据】会：发送第 1–5 步的 hostcomm 帧；只碰 RAM（[0xC0107B44]、0x4554500C 起缓冲），"
            "闪存一个字节都不会改。\n"
            "【不会做什么】本命令的代码路径里没有构造/发送 0x03 末包的代码（硬编码 auth=None、do_final=False）。\n"
            "做完请手动断电重启（设备停在 0x1da84 数据循环里等下一帧）。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXIT_CODE_EPILOG,
    )
    p.add_argument("--firmware", required=True,
                   help="官方 3.2-cn firmware.bin 路径（大小 11,704,832 + SHA-256 必须匹配，否则拒绝）")
    p.add_argument("--frames", type=int, default=TOTAL_CONT,
                   help="只发前 N 个 0x02 续包（0..%d，默认 %d = 完整演练）" % (TOTAL_CONT, TOTAL_CONT))
    p.add_argument("--dry-run", action="store_true",
                   help="只做固件校验与守门自检、打印帧计划；不碰设备")
    p.set_defaults(func=cmd_rehearse)

    p = sub.add_parser(
        "flash",
        help="正式写 MAIN：第 1–6 步（会发数据；没有 --confirm-write 就拒绝且不碰设备）",
        description=(
            "正式写 MAIN 闪存：第 1–6 步；第 6 步（0x03 末包）触发 CheckFirm(1)→TransFirm(1)，不可逆。\n"
            "【会不会向设备发数据】会（仅当带 --confirm-write）：发送第 1–6 步的 hostcomm 帧；"
            "**没有 --confirm-write 时直接拒绝，不枚举、不打开设备、不发送任何字节**。\n"
            "不可逆说明：发出 0x03 后主机没有中止窗口；写序先写开头 12 扇区 0xFF，中断即砖；"
            "写的是 MAIN（与 BOOT/IPL 不重叠）；写完后设备进 0xd354 死循环 / 自动关机、USB 断开，需手动断电开机验证。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXIT_CODE_EPILOG,
    )
    p.add_argument("--firmware", required=True,
                   help="官方 3.2-cn firmware.bin 路径（大小 11,704,832 + SHA-256 必须匹配，否则拒绝）")
    p.add_argument("--confirm-write", action="store_true",
                   help="明确确认要发第 6 步（0x03 末包 → 写 MAIN，不可逆）。没有它：拒绝发末包且不碰设备")
    p.add_argument("--dry-run", action="store_true",
                   help="配合 --confirm-write 使用：只做固件校验、写授权与守门自检，不碰设备")
    p.set_defaults(func=cmd_flash)

    p = sub.add_parser(
        "bundle",
        help="结构化状态报告（给 AI/排障用；不向设备发数据，--ai 只把报告发给模型）",
        description=(
            "把当前状态打成结构化报告（人类可读文本 + JSON）：OS / Python / pyusb 版本 / 后端 / "
            "设备枚举状态与描述符 / 权限错误原文 / 最近一次命令与输出 / 已知错误码语义 / 建议的下一步候选。\n"
            "【会不会向设备发数据】不会（只做只读枚举 + 读系统文件 + 读上次运行记录）。\n"
            "加 --ai 时：把 bundle + 内置系统提示词发给 OpenAI 兼容接口（--api-base/--api-key/--model），"
            "只打印模型建议，绝不自动执行任何命令。bundle 自己不写运行记录。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EXIT_CODE_EPILOG,
    )
    p.add_argument("--ai", action="store_true",
                   help="把 bundle 发给 OpenAI 兼容接口，只打印模型建议，绝不自动执行任何命令")
    p.add_argument("--api-base", default=None,
                   help="OpenAI 兼容 API 基址（默认取 OPENAI_BASE_URL，否则 https://api.openai.com/v1）")
    p.add_argument("--api-key", default=None,
                   help="API key（默认取 OPENAI_API_KEY）；不会写进运行记录")
    p.add_argument("--model", default=None,
                   help="模型名（默认取 OPENAI_MODEL，否则 gpt-4o-mini）")
    p.add_argument("--timeout", type=int, default=60, help="模型接口超时秒数（默认 60）")
    p.set_defaults(func=cmd_bundle)
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except GuardError as e:
        print("守门拒绝：%s" % e)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("")
        print("已中断（Ctrl+C）。若正在传输中，设备状态未知：不要再发送任何帧，手动断电重启。")
        return EXIT_FAIL
    except Exception as e:
        print("未预期的错误：%s" % _format_exc(e))
        traceback.print_exc()
        return EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
r"""无写盘演练：只发第 1-5 步，绝不发第 6 步（0x03 末包）。

第 1-5 步只碰 RAM（[0xC0107B44]、0x4554500C 起的接收缓冲、几个全局标志），
闪存一个字节都不会改；发完断电重启即可恢复。
第 6 步（0x03 末包）会让设备在同一调用栈里 CheckFirm(1)→TransFirm(1) 写闪存，
不可逆、主机没有中止窗口 —— 本脚本在守门里硬编码拒绝任何首字节为 0x03 的帧。

用法：
  rehearse_no_write.py --dry-run        只打印将要发的帧，不碰设备
  rehearse_no_write.py --frames 10      只发前 10 个 0x02 续包（快速冒烟）
  rehearse_no_write.py                  完整演练（第 1-5 步，713 个续包）

帧格式（2026-12-25 真机实测）：主机→设备 `1B 43 <u16 L LE> <payload> <u16 sum16 LE>`，
总长 L+6，**必须整包一次写出**（拆包固件会回裸 0x11）。
0x02 续帧：`02 <seq> <u16 L LE> <data> <u16 sum16 LE>`，总长 L+6。
"""
import argparse
import hashlib
import struct
import sys

VID = 0x296B
PID = 0x0001
EP_OUT = 0x01
EP_IN = 0x82
READ_MAX = 512

FIRMWARE_DEFAULT = "official_3.2-cn/firmware.bin"
EXPECT_SIZE = 11704832
EXPECT_SHA256 = "92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4"

CHUNK = 0x4000          # 每帧数据 16384 字节（保守值，上限是 0x8000）
FIRST_OFFSET = 0x0
CONT_OFFSET = 0x4000
CONT_END = 0xB28000     # 续包覆盖 [0x4000, 0xB28000)，之后 6656 字节属于末包，本脚本不发
TOTAL_CONT = (CONT_END - CONT_OFFSET) // CHUNK   # 713

# 只放行这五条只读/RAM 命令帧；cmd 0x02/0x05/0x06 一律拒绝。
ALLOWED_CMDS = {
    (0x00, 0x20),   # 解锁：写 RAM [0xC0107B44] = 0x0FEDBEBE
    (0x01, 0x20),   # 回读 [0xC0107B44]
    (0x01, 0x12),   # 只读常量
    (0x04, 0x1A),   # 版本 Ver-BOOTa
    (0x03, 0x1D),   # 首包：只把数据追加到 RAM 缓冲 0x4554500C
}
# 首字节 0x03 = 末包标记，触发 CheckFirm(1)→TransFirm(1) 写闪存。绝对不发。
FORBIDDEN_FIRST = {0x03}


class GuardError(PermissionError):
    pass


def guard(frame: bytes) -> None:
    """硬守门：任何帧发出去之前都必须过这里。"""
    if len(frame) < 8:
        raise GuardError("帧太短：%d 字节" % len(frame))
    first = frame[0]
    if first in FORBIDDEN_FIRST:
        raise GuardError("拒绝发送首字节 0x%02X 的帧：这是末包，会触发写闪存" % first)
    if first == 0x1B:
        if frame[1] != 0x43:
            raise GuardError("拒绝发送非命令帧 0x%02X 0x%02X" % (first, frame[1]))
        plen = struct.unpack_from("<H", frame, 2)[0]
        if len(frame) != plen + 6:
            raise GuardError("帧长度字段 %d 与实际长度 %d 不符" % (plen, len(frame)))
        cmd, sub = frame[4], frame[5]
        if (cmd, sub) not in ALLOWED_CMDS:
            raise GuardError("拒绝发送命令 0x%02X/0x%02X（不在只读/RAM 白名单内）" % (cmd, sub))
    elif first == 0x02:
        plen = struct.unpack_from("<H", frame, 2)[0]
        if len(frame) != plen + 6:
            raise GuardError("续帧长度字段 %d 与实际长度 %d 不符" % (plen, len(frame)))
    else:
        raise GuardError("拒绝发送首字节 0x%02X 的帧（只允许 0x1B 命令帧与 0x02 续帧）" % first)


def cmd_frame(payload: bytes) -> bytes:
    return bytes([0x1B, 0x43]) + struct.pack("<H", len(payload)) + payload + struct.pack("<H", sum(payload) & 0xFFFF)


def cont_frame(seq: int, data: bytes) -> bytes:
    return bytes([0x02, seq & 0xFF]) + struct.pack("<H", len(data)) + data + struct.pack("<H", sum(data) & 0xFFFF)


def parse_response(raw: bytes):
    """返回 (kind, payload)：kind = 'frame' / 'byte' / 'short'。"""
    if len(raw) == 1:
        return "byte", raw
    if len(raw) < 6:
        return "short", raw
    plen = struct.unpack_from("<H", raw, 2)[0]
    return "frame", raw[4:4 + plen]


def main() -> int:
    ap = argparse.ArgumentParser(description="小蚁 M1 BOOT USB 无写盘演练（绝不发 0x03 末包）")
    ap.add_argument("--firmware", default=FIRMWARE_DEFAULT, help="官方 firmware.bin 路径")
    ap.add_argument("--frames", type=int, default=TOTAL_CONT, help="发多少个 0x02 续包（默认 %d）" % TOTAL_CONT)
    ap.add_argument("--dry-run", action="store_true", help="只打印将要发的帧，不碰设备")
    args = ap.parse_args()

    if not 0 <= args.frames <= TOTAL_CONT:
        print("--frames 必须在 0..%d 之间" % TOTAL_CONT)
        return 2

    with open(args.firmware, "rb") as f:
        fw = f.read()
    if len(fw) != EXPECT_SIZE:
        print("固件大小不对：%d，期望 %d" % (len(fw), EXPECT_SIZE))
        return 2
    digest = hashlib.sha256(fw).hexdigest()
    if digest != EXPECT_SHA256:
        print("固件 SHA-256 不对：%s" % digest)
        print("期望 %s" % EXPECT_SHA256)
        return 2
    print("固件核对通过：%d 字节，SHA-256 %s" % (len(fw), digest[:16] + "…"))

    # 预先构造并守门校验全部帧（发之前就把关）
    probe = cmd_frame(bytes([0x04, 0x1A]))
    unlock = cmd_frame(bytes([0x00, 0x20, 0xBE, 0xBE, 0xED, 0x0F]))
    readback = cmd_frame(bytes([0x01, 0x20]))
    first = cmd_frame(bytes([0x03, 0x1D]) + fw[FIRST_OFFSET:FIRST_OFFSET + CHUNK])
    conts = [cont_frame(k % 256, fw[CONT_OFFSET + k * CHUNK:CONT_OFFSET + (k + 1) * CHUNK]) for k in range(args.frames)]
    for fr in [probe, unlock, readback, first] + conts:
        guard(fr)
    print("守门通过：共 %d 帧（1 探针 + 1 解锁 + 1 回读 + 1 首包 + %d 续包），无 0x03 末包" % (4 + len(conts), len(conts)))
    print("  首包   : %s …（总长 %d）" % (first[:8].hex(" "), len(first)))
    print("  续包 k=0: %s …（总长 %d）" % (conts[0][:8].hex(" ") if conts else "-", len(conts[0]) if conts else 0))
    print("  覆盖数据 [0x%X:0x%X]，末包区间 [0x%X:0x%X] 不发" % (
        FIRST_OFFSET, CONT_OFFSET + args.frames * CHUNK, CONT_END, len(fw)))

    if args.dry_run:
        print("--dry-run：没有碰设备。")
        return 0

    try:
        import usb.core
        import usb.util
        import usb.backend.libusb1
    except ImportError as e:
        print("缺少依赖:", e)
        return 2
    backend = usb.backend.libusb1.get_backend()
    if backend is None:
        print("未找到 libusb-1.0 后端")
        return 2
    dev = usb.core.find(idVendor=VID, idProduct=PID, backend=backend)
    if dev is None:
        print("未找到 296b:0001；确认相机在 BOOT USB 模式（lsusb 应显示 296b:0001）")
        return 3
    try:
        dev._ctx.managed_open()
    except Exception as e:
        print("打不开设备（权限？）：%s" % e)
        print("先执行 sudo chmod 0666 /dev/bus/usb/BBB/DDD 或安装 usb_notes/99-xacti-296b.rules")
        return 5
    usb.util.claim_interface(dev, 0)

    def send(frame: bytes) -> None:
        guard(frame)
        dev.write(EP_OUT, frame, timeout=2000)

    def recv(timeout: int = 1500):
        return bytes(dev.read(EP_IN, READ_MAX, timeout=timeout))

    try:
        # 第 1 步：只读探针
        print("步骤 1/5 只读探针 cmd 4/0x1A")
        send(probe)
        kind, payload = parse_response(recv())
        if kind != "frame" or payload != b"Ver-BOOTa\x00":
            print("  探针应答不对（%s, %r）→ 停" % (kind, payload))
            return 4
        print("  应答 Ver-BOOTa ✓，发 0x06 结束会话")
        dev.write(EP_OUT, b"\x06", timeout=1000)

        # 第 2 步：解锁
        print("步骤 2/5 解锁 cmd 0/0x20")
        send(unlock)
        raw = recv()
        if raw != b"\x06":
            print("  期望裸 0x06，收到 %s → 停" % raw.hex(" "))
            return 4
        print("  裸 0x06 ✓（会话已结束，不补发 0x06）")

        # 第 3 步：回读验证
        print("步骤 3/5 回读 cmd 1/0x20")
        send(readback)
        kind, payload = parse_response(recv())
        if kind != "frame" or payload != b"\xbe\xbe\xed\x0f":
            print("  回读不是 0x0FEDBEBE（%s, %r）→ 停，解锁未生效" % (kind, payload))
            return 4
        print("  回读 0x0FEDBEBE ✓，发 0x06 结束会话")
        dev.write(EP_OUT, b"\x06", timeout=1000)

        # 第 4 步：首包
        print("步骤 4/5 首包 cmd 3/0x1D + %d 字节" % CHUNK)
        send(first)
        raw = recv()
        if raw != b"\x06":
            print("  期望裸 0x06，收到 %s → 停" % raw.hex(" "))
            return 4
        print("  裸 0x06 ✓，设备进入内层数据循环（不补发 0x06）")

        # 第 5 步：0x02 续包
        print("步骤 5/5 续包 %d 帧" % len(conts))
        for k, frame in enumerate(conts):
            attempt = 0
            while True:
                send(frame)
                try:
                    raw = recv()
                except usb.core.USBError as e:
                    print("  k=%d 读超时（%s）→ 停；未写闪存" % (k, e))
                    return 4
                if raw == b"\x06":
                    break
                if raw == b"\x15" and attempt < 6:
                    attempt += 1
                    print("  k=%d 收到 0x15，原帧重发（第 %d 次）" % (k, attempt))
                    continue
                print("  k=%d 收到 %s → 停；未写闪存（重来要从第 2 步开始，建议先断电）" % (k, raw.hex(" ")))
                return 4
            if (k + 1) % 50 == 0 or k + 1 == len(conts):
                print("  已确认 %d/%d 帧" % (k + 1, len(conts)))
    finally:
        try:
            usb.util.release_interface(dev, 0)
        except Exception:
            pass
        usb.util.dispose_resources(dev)

    print()
    print("演练完成：%d 个续包全部 ACK，设备仍在等下一帧。" % len(conts))
    print("闪存未改（第 6 步 0x03 末包从未发送）。现在手动断电重启即可。")
    print("注意：断电后相机会退出 BOOT USB 模式，再进要重新按 ▷+○ 装电池。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
r"""写 MAIN 闪存（mode=1）：第 1-6 步，第 6 步不可逆。

⚠️ 第 6 步（0x03 末包）会让设备在同一调用栈里 CheckFirm(1)→发裸 0x06→TransFirm(1)，
   主机没有中止窗口；写序是先写开头 12 扇区 0xFF，中断即砖。
   必须显式传 --confirm-write 才会发第 6 步。

写的是 MAIN（cmd 0x69 → PTBL area 5，base 扇区 0x10200），与 BOOT（area 4）/ IPL 不重叠，
所以写坏 MAIN 不会毁掉 BOOT，仍可用物理按键重进 hostcomm 再刷。

用法：
  flash_main.py --dry-run              只打印帧计划并做守门自检，不碰设备
  flash_main.py --confirm-write        跑完整 1-6 步（不可逆）
  flash_main.py --confirm-write --probe-after 180
                                       写完后等 180 秒再发一条只读探针，用来区分
                                       「设备还活着（写前失败）」和「已进死循环」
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

CHUNK = 0x4000
FIRST_OFFSET = 0x0
CONT_OFFSET = 0x4000
CONT_END = 0xB28000          # 续包覆盖 [0x4000, 0xB28000)
TOTAL_CONT = (CONT_END - CONT_OFFSET) // CHUNK   # 713
FINAL_OFFSET = CONT_END      # 末包数据 [0xB28000, 文件尾)
FINAL_LEN = EXPECT_SIZE - FINAL_OFFSET           # 6656

ALLOWED_CMDS = {
    (0x00, 0x20),   # 解锁：写 RAM [0xC0107B44] = 0x0FEDBEBE
    (0x01, 0x20),   # 回读 [0xC0107B44]
    (0x01, 0x12),   # 只读常量
    (0x04, 0x1A),   # 版本 Ver-BOOTa
    (0x03, 0x1D),   # 首包：只把数据追加到 RAM 缓冲 0x4554500C
}


class GuardError(PermissionError):
    pass


def guard(frame: bytes, allow_final: bool = False) -> None:
    if len(frame) < 8:
        raise GuardError("帧太短：%d 字节" % len(frame))
    first = frame[0]
    if first == 0x03:
        if not allow_final:
            raise GuardError("拒绝发送 0x03 末包（本脚本当前不允许写闪存）")
        plen = struct.unpack_from("<H", frame, 2)[0]
        if len(frame) != plen + 6:
            raise GuardError("末包长度字段 %d 与实际长度 %d 不符" % (plen, len(frame)))
        return
    if first == 0x1B:
        if frame[1] != 0x43:
            raise GuardError("拒绝发送非命令帧 0x%02X 0x%02X" % (first, frame[1]))
        plen = struct.unpack_from("<H", frame, 2)[0]
        if len(frame) != plen + 6:
            raise GuardError("帧长度字段 %d 与实际长度 %d 不符" % (plen, len(frame)))
        cmd, sub = frame[4], frame[5]
        if (cmd, sub) not in ALLOWED_CMDS:
            raise GuardError("拒绝发送命令 0x%02X/0x%02X（不在白名单内）" % (cmd, sub))
    elif first == 0x02:
        plen = struct.unpack_from("<H", frame, 2)[0]
        if len(frame) != plen + 6:
            raise GuardError("续帧长度字段 %d 与实际长度 %d 不符" % (plen, len(frame)))
    else:
        raise GuardError("拒绝发送首字节 0x%02X 的帧" % first)


def cmd_frame(payload: bytes) -> bytes:
    return bytes([0x1B, 0x43]) + struct.pack("<H", len(payload)) + payload + struct.pack("<H", sum(payload) & 0xFFFF)


def cont_frame(seq: int, data: bytes) -> bytes:
    return bytes([0x02, seq & 0xFF]) + struct.pack("<H", len(data)) + data + struct.pack("<H", sum(data) & 0xFFFF)


def final_frame(seq: int, data: bytes) -> bytes:
    return bytes([0x03, seq & 0xFF]) + struct.pack("<H", len(data)) + data + struct.pack("<H", sum(data) & 0xFFFF)


def parse_response(raw: bytes):
    if len(raw) == 1:
        return "byte", raw
    if len(raw) < 6:
        return "short", raw
    plen = struct.unpack_from("<H", raw, 2)[0]
    return "frame", raw[4:4 + plen]


def main() -> int:
    ap = argparse.ArgumentParser(description="小蚁 M1 BOOT USB 写 MAIN 闪存（第 6 步不可逆）")
    ap.add_argument("--firmware", default=FIRMWARE_DEFAULT)
    ap.add_argument("--confirm-write", action="store_true", help="确认要发第 6 步（写闪存，不可逆）")
    ap.add_argument("--probe-after", type=int, default=0, help="写完后等 N 秒再发只读探针（0=不发）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    with open(args.firmware, "rb") as f:
        fw = f.read()
    if len(fw) != EXPECT_SIZE:
        print("固件大小不对：%d，期望 %d" % (len(fw), EXPECT_SIZE))
        return 2
    digest = hashlib.sha256(fw).hexdigest()
    if digest != EXPECT_SHA256:
        print("固件 SHA-256 不对：%s（期望 %s）" % (digest, EXPECT_SHA256))
        return 2
    print("固件核对通过：%d 字节，SHA-256 %s…" % (len(fw), digest[:16]))

    probe = cmd_frame(bytes([0x04, 0x1A]))
    unlock = cmd_frame(bytes([0x00, 0x20, 0xBE, 0xBE, 0xED, 0x0F]))
    readback = cmd_frame(bytes([0x01, 0x20]))
    first = cmd_frame(bytes([0x03, 0x1D]) + fw[FIRST_OFFSET:FIRST_OFFSET + CHUNK])
    conts = [cont_frame(k % 256, fw[CONT_OFFSET + k * CHUNK:CONT_OFFSET + (k + 1) * CHUNK]) for k in range(TOTAL_CONT)]
    final_seq = TOTAL_CONT % 256
    final = final_frame(final_seq, fw[FINAL_OFFSET:FINAL_OFFSET + FINAL_LEN])

    for fr in [probe, unlock, readback, first] + conts:
        guard(fr)
    guard(final, allow_final=True)
    assert final[0] == 0x03 and struct.unpack_from("<H", final, 2)[0] == FINAL_LEN and len(final) == FINAL_LEN + 6
    assert final_seq == 713 % 256 == 0xC9
    print("守门通过：1 探针 + 1 解锁 + 1 回读 + 1 首包 + %d 续包 + 1 末包（seq 0x%02X，%d 字节数据）" % (
        TOTAL_CONT, final_seq, FINAL_LEN))
    print("  末包：%s …（总长 %d）" % (final[:8].hex(" "), len(final)))
    print("  覆盖整个文件 [0x0:0x%X]" % len(fw))

    if args.dry_run:
        print("--dry-run：没有碰设备。")
        return 0
    if not args.confirm_write:
        print("未传 --confirm-write：只做了守门自检，没有碰设备。")
        print("确认要写闪存（不可逆）后，加 --confirm-write 再跑。")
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
        print("未找到 296b:0001；确认相机在 BOOT USB 模式")
        return 3
    try:
        dev._ctx.managed_open()
    except Exception as e:
        print("打不开设备（权限？）：%s" % e)
        return 5
    usb.util.claim_interface(dev, 0)

    def send(frame: bytes, allow_final: bool = False) -> None:
        guard(frame, allow_final=allow_final)
        dev.write(EP_OUT, frame, timeout=2000)

    def recv(timeout: int = 1500):
        return bytes(dev.read(EP_IN, READ_MAX, timeout=timeout))

    try:
        print("步骤 1/6 只读探针 cmd 4/0x1A")
        send(probe)
        kind, payload = parse_response(recv())
        if kind != "frame" or payload != b"Ver-BOOTa\x00":
            print("  探针应答不对（%s, %r）→ 停" % (kind, payload))
            return 4
        print("  Ver-BOOTa ✓，发 0x06 结束会话")
        dev.write(EP_OUT, b"\x06", timeout=1000)

        print("步骤 2/6 解锁 cmd 0/0x20")
        send(unlock)
        raw = recv()
        if raw != b"\x06":
            print("  期望裸 0x06，收到 %s → 停" % raw.hex(" "))
            return 4
        print("  裸 0x06 ✓")

        print("步骤 3/6 回读 cmd 1/0x20")
        send(readback)
        kind, payload = parse_response(recv())
        if kind != "frame" or payload != b"\xbe\xbe\xed\x0f":
            print("  回读不是 0x0FEDBEBE（%s, %r）→ 停" % (kind, payload))
            return 4
        print("  0x0FEDBEBE ✓，发 0x06 结束会话")
        dev.write(EP_OUT, b"\x06", timeout=1000)

        print("步骤 4/6 首包 cmd 3/0x1D + %d 字节" % CHUNK)
        send(first)
        raw = recv()
        if raw != b"\x06":
            print("  期望裸 0x06，收到 %s → 停" % raw.hex(" "))
            return 4
        print("  裸 0x06 ✓，进入内层数据循环")

        print("步骤 5/6 续包 %d 帧" % TOTAL_CONT)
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
                print("  k=%d 收到 %s → 停；未写闪存" % (k, raw.hex(" ")))
                return 4
            if (k + 1) % 100 == 0 or k + 1 == TOTAL_CONT:
                print("  已确认 %d/%d 帧" % (k + 1, TOTAL_CONT))

        print()
        print("步骤 6/6 末包（不可逆）seq 0x%02X，%d 字节" % (final_seq, FINAL_LEN))
        print("  ⚠️ 发出后主机没有中止窗口；写序先写开头 12 扇区 0xFF。")
        send(final, allow_final=True)
        try:
            raw = recv(timeout=5000)
        except usb.core.USBError as e:
            print("  读超时（%s）→ 无法判断；先不要再发任何帧，手动断电重启观察" % e)
            return 4
        print("  收到 %s" % raw.hex(" "))
        if raw == b"\x06":
            print("  → 裸 0x06 = CheckFirm(1) 通过、TransFirm(1) 已开始写 MAIN 闪存。")
            print("  ⚠️ 现在【不要断电、不要拔线、不要再发任何帧】，等它写完。")
        elif raw == b"\x15":
            try:
                second = recv(timeout=5000)
            except usb.core.USBError:
                second = b""
            print("  → 裸 0x15 + %s = CheckFirm(1) 失败；未写闪存。" % second.hex(" "))
            print("  必须断电/复位后再决定（[0xC01084E7] 残留 1 时重发 0x03 会重跑 CheckFirm/TransFirm）。")
            return 4
        elif raw == b"\x18":
            print("  → 单个裸 0x18 = seq 错或 0x29ee8 返回非 0；未写闪存。")
            print("  必须断电/复位后再决定。")
            return 4
        else:
            print("  → 未知应答；无法判断是否已写。先不要再发任何帧，手动断电重启观察。")
            return 4

        if args.probe_after > 0:
            import time
            print("  等待 %d 秒后发只读探针（区分「设备还活着」和「已进 0xd354 死循环」）…" % args.probe_after)
            time.sleep(args.probe_after)
            try:
                send(probe)
                kind, payload = parse_response(recv(timeout=3000))
                print("  探针有应答（%s, %r）→ 设备还活着，说明 TransFirm 在写前失败，闪存未写。" % (kind, payload))
            except usb.core.USBError as e:
                print("  探针无应答（%s）→ 设备已进死循环；无法区分写成功还是写中途失败，只能断电重启验证。" % e)
    finally:
        try:
            usb.util.release_interface(dev, 0)
        except Exception:
            pass
        usb.util.dispose_resources(dev)

    print()
    print("写完后设备停在 0xd354 死循环、不会自己重启。手动断电再开机验证是否能启动。")
    print("BOOT 阶段没有屏幕输出；如果不开机，记录：是否还能枚举 296b:0001、是否需要按键组合重进 hostcomm。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

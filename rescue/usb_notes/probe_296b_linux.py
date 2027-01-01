#!/usr/bin/env python3
r"""Linux 版最小探测骨架：pyusb + 系统 libusb-1.0 访问小蚁 M1 BOOT USB 模式（VID 0x296B / PID 0x0001）。

硬约束：只允许发送只读探测帧（cmd 4/0x1A = 版本 "Ver-BOOTa"、cmd 1/0x12 = 读常量 1），
绝不发送 cmd 0 / 3 / 5（会进入固件写入路径 CheckFirm(1)/TransFirm(1)）。
默认行为只读取描述符，不发任何 bulk 数据；只有显式传入 --probe 才会发只读探测帧。

与 Windows 原版 probe_296b.py 的差异：
- 去掉 libusb_package，改用系统 libusb-1.0（usb.backend.libusb1.get_backend()）。
- 打开设备失败（权限不足）时打印清楚的一句话并退出。
- 默认只读描述符，--probe 才发送只读探测帧。

前置条件：系统有 libusb-1.0.so.0；当前用户对 /dev/bus/usb/BBB/DDD 有读写权限
（见同目录 99-xacti-296b.rules 与交付说明中的一条 sudo 安装命令）。
协议依据见同目录 host_plan.md / hostcomm.md。
"""
import argparse
import struct
import sys

VID = 0x296B
PID = 0x0001
EP_OUT = 0x01          # EP1 OUT bulk（BOOT.BIN 0x347bc）
EP_IN = 0x82           # EP2 IN  bulk（BOOT.BIN 0x347c3）
READ_MAX = 512         # 实际 wMaxPacketSize 是 512（另见 usb_desc.md）

# 安全白名单：探测阶段只允许这两条只读命令；cmd 0/3/5 是固件写入路径，绝对禁止。
READONLY_CMDS = {0x04: 0x1A, 0x01: 0x12}
FORBIDDEN_CMDS = {0x00, 0x03, 0x05}


def build_request(kind: int, second: int, payload: bytes) -> bytes:
    """主机->设备帧：kind + second + u16 L + payload + u16 sum16(payload)，总长 L+6。

    kind=0x1B 为命令帧，second 固定 0x43；数据帧 kind=0x02/0x03，second 为 seq。
    末尾 2 字节固件读入但不校验（0x1ddf4 按 L+2 读 buf+4；0x1d7d8 只解析 L 字节）。
    """
    assert len(payload) <= 0x8000 - 6
    return (bytes([kind, second]) + struct.pack('<H', len(payload)) + payload
            + struct.pack('<H', sum(payload) & 0xFFFF))


def assert_readonly_frame(frame: bytes) -> None:
    """硬约束守门：只放行白名单里的只读命令帧，拒绝 cmd 0/3/5。

    命令帧布局：1B 43 <u16 L> <payload...> <u16 sum>，总长 L+6。
    命令码在 payload[0]（即 frame[4]），子命令/tag 在 payload[1]（即 frame[5]）。
    注意：frame[0]=0x1B / frame[1]=0x43 是帧头，不是命令码。
    """
    if len(frame) < 8:
        raise ValueError('frame too short')
    if frame[0] != 0x1B or frame[1] != 0x43:
        raise PermissionError('拒绝发送非命令帧 0x%02X 0x%02X' % (frame[0], frame[1]))
    plen = struct.unpack_from('<H', frame, 2)[0]
    if plen < 2 or len(frame) != plen + 6:
        raise PermissionError('帧长度字段 %d 与实际长度 %d 不符' % (plen, len(frame)))
    cmd = frame[4]
    sub = frame[5]
    if cmd in FORBIDDEN_CMDS or cmd not in READONLY_CMDS:
        raise PermissionError('拒绝发送非只读命令 0x%02X（硬约束：绝不发送 cmd 0/3/5）' % cmd)
    if sub != READONLY_CMDS[cmd]:
        raise PermissionError('拒绝发送非白名单子命令 0x%02X/0x%02X' % (cmd, sub))


def send_frame(dev, frame: bytes, timeout: int = 1000) -> None:
    assert_readonly_frame(frame)
    # 实测（2026-12-25）：整帧必须一次写出。
    # 拆成「4 字节头 + L+2」两次写，固件会回裸字节 0x11（命令错误），拿不到应答帧。
    dev.write(EP_OUT, frame, timeout=timeout)


def read_frame(dev, timeout: int = 1500):
    """读一帧应答：[0]=0x03, [1]=seq, [2..3]=L, [4..4+L-1]=payload, 末尾 2 字节 sum16。"""
    raw = bytes(dev.read(EP_IN, READ_MAX, timeout=timeout))
    if len(raw) < 6:
        return raw, None, 'too short'
    flag, seq, plen = raw[0], raw[1], struct.unpack_from('<H', raw, 2)[0]
    payload = raw[4:4 + plen]
    tail = struct.unpack_from('<H', raw, 4 + plen)[0] if len(raw) >= 6 + plen else None
    return raw, payload, (flag, seq, plen, tail, sum(payload) & 0xFFFF)


def _permission_denied(err: Exception) -> bool:
    return getattr(err, 'errno', None) in (13, 1) or 'Access denied' in str(err) or 'Permission denied' in str(err)


def main() -> int:
    ap = argparse.ArgumentParser(description='小蚁 M1 BOOT USB 只读探测（默认只读描述符）')
    ap.add_argument('--info', action='store_true', help='只打印描述符/端点，不发任何数据（默认行为）')
    ap.add_argument('--probe', action='store_true', help='显式发送只读探测帧（cmd 4/0x1A、cmd 1/0x12）；绝不发 cmd 0/3/5')
    ap.add_argument('--both', action='store_true', help='连第二条只读帧（cmd 1/0x12）一起发；默认只发第一条')
    args = ap.parse_args()

    try:
        import usb.core
        import usb.util
        import usb.backend.libusb1
    except ImportError as e:
        print('缺少依赖:', e)
        print('请先执行: .venv/bin/python -m pip install pyusb')
        return 2

    backend = usb.backend.libusb1.get_backend()
    if backend is None:
        print('未找到 libusb-1.0 后端（系统缺少 libusb-1.0.so.0 或 pyusb 未能加载）。')
        return 2

    try:
        dev = usb.core.find(idVendor=VID, idProduct=PID, backend=backend)
    except usb.core.USBError as e:
        if _permission_denied(e):
            print('无法打开 296b:0001 设备：当前用户对 /dev/bus/usb 设备节点没有权限（%s）；请先按交付说明安装 udev 规则并重插相机。' % e)
            return 5
        print('查找 296b:0001 设备失败:', e)
        return 3
    if dev is None:
        print('未找到 296b:0001 设备；请确认相机已在 BOOT USB 模式并插好（lsusb 应显示 296b:0001）。')
        return 3

    # 显式打开设备句柄（只 open /dev/bus/usb/BBB/DDD，不发任何 USB 数据），
    # 以便权限不足时在最早处给出清楚的一句话；否则会在读字符串描述符时变成模糊的 ValueError。
    try:
        dev._ctx.managed_open()
    except (usb.core.USBError, ValueError) as e:
        if _permission_denied(e) or 'Access denied' in str(e) or 'Permission denied' in str(e):
            print('无法打开 296b:0001 设备：当前用户对 /dev/bus/usb 设备节点没有权限（%s）；请先按交付说明安装 udev 规则并重插相机。' % e)
            return 5
        print('打开 296b:0001 设备失败:', e)
        return 5

    try:
        print('device: bus=%s addr=%s speed=%s' % (dev.bus, dev.address, getattr(dev, 'speed', '?')))
        print('idVendor=0x%04X idProduct=0x%04X bcdDevice=0x%04X bDeviceClass=0x%02X bNumConfigurations=%d' % (
            dev.idVendor, dev.idProduct, dev.bcdDevice, dev.bDeviceClass, dev.bNumConfigurations))
        for name, idx in (('manufacturer', dev.iManufacturer), ('product', dev.iProduct), ('serial', dev.iSerialNumber)):
            try:
                print('%-12s: %r' % (name, usb.util.get_string(dev, idx) if idx else None))
            except (usb.core.USBError, ValueError) as e:
                print('%-12s: <读取失败 %s>' % (name, e))

        # 只读描述符：不调用 set_configuration()，避免对设备产生不必要的状态影响
        cfg = dev.get_active_configuration()
        print('configuration: %s' % cfg)
        for intf in cfg:
            print('  interface %d alt %d' % (intf.bInterfaceNumber, intf.bAlternateSetting))
            for ep in intf:
                print('    EP 0x%02X attr=0x%02X maxPacket=%d interval=%d' % (
                    ep.bEndpointAddress, ep.bmAttributes, ep.wMaxPacketSize, ep.bInterval))
    except (usb.core.USBError, ValueError) as e:
        if _permission_denied(e):
            print('无法读取 296b:0001 描述符：当前用户对 /dev/bus/usb 设备节点没有权限（%s）；请先按交付说明安装 udev 规则并重插相机。' % e)
            return 5
        print('读配置描述符失败:', e)
        usb.util.dispose_resources(dev)
        return 4

    if not args.probe:
        usb.util.dispose_resources(dev)
        return 0

    # ===== 以下仅在显式 --probe 时执行：只发白名单只读命令 =====
    try:
        usb.util.claim_interface(dev, 0)
    except usb.core.USBError as e:
        if _permission_denied(e):
            print('无法 claim 接口 0：当前用户对 /dev/bus/usb 设备节点没有权限（%s）；请先按交付说明安装 udev 规则并重插相机。' % e)
            return 5
        print('claim_interface(0) 失败:', e)
        usb.util.dispose_resources(dev)
        return 4

    try:
        # 1) cmd 4 / sub 0x1A：只读，返回 "Ver-BOOTa\0"
        req = build_request(0x1B, 0x43, bytes([0x04, 0x1A]))
        assert_readonly_frame(req)
        print('OUT', req.hex(' '))
        send_frame(dev, req)
        try:
            raw, payload, meta = read_frame(dev)
            print('IN ', raw.hex(' '))
            print('   parsed(flag,seq,len,tail,sum_calc)=', meta)
            print('   expect: 03 00 0a 00 56 65 72 2d 42 4f 4f 54 61 00 ef 02 (payload b"Ver-BOOTa\\x00")')
            ok = payload == b'Ver-BOOTa\x00'
            print('   RESULT:', 'OK' if ok else 'MISMATCH')
        except usb.core.USBError as e:
            print('读超时/失败:', e)
            print('  见 host_plan.md §6：可能设备不在 0x1ddf4 会话（事件 0x12 未到）或残留半帧。先停下，不要发 cmd 0/3/5。')
            return 4
        finally:
            # 应答后 1 字节事件：0x06 = 结束本次会话（0x1d718 -> 0x1d76c）
            try:
                dev.write(EP_OUT, b'\x06', timeout=1000)
            except usb.core.USBError as e:
                print('发送结束事件 06 失败:', e)

        if not args.both:
            print('（默认只发第一条只读帧；加 --both 才会发第二条 cmd 1/0x12）')
            return 0

        # 2) cmd 1 / tag 0x12：只读，返回 u32 1（若事件 0x12 未重新触发，这一步可能超时，不算致命）
        req = build_request(0x1B, 0x43, bytes([0x01, 0x12]))
        assert_readonly_frame(req)
        print('OUT', req.hex(' '))
        send_frame(dev, req)
        try:
            raw, payload, meta = read_frame(dev)
            print('IN ', raw.hex(' '))
            print('   parsed(flag,seq,len,tail,sum_calc)=', meta)
            print('   expect: 03 00 04 00 01 00 00 00 01 00 (payload 01 00 00 00)')
            print('   RESULT:', 'OK' if payload == b'\x01\x00\x00\x00' else 'MISMATCH')
        except usb.core.USBError as e:
            print('第二次探测读超时/失败（可能需要重新触发会话事件 0x12）:', e)
        finally:
            try:
                dev.write(EP_OUT, b'\x06', timeout=1000)
            except usb.core.USBError:
                pass
    finally:
        try:
            usb.util.release_interface(dev, 0)
        except usb.core.USBError:
            pass
        usb.util.dispose_resources(dev)
    return 0


if __name__ == '__main__':
    sys.exit(main())

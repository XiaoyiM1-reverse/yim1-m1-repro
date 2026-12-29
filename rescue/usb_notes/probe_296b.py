#!/usr/bin/env python3
r"""最小探测骨架：WinUSB + pyusb 访问小蚁 M1 BOOT USB 模式（VID 0x296B / PID 0x0001）。

只发只读命令（cmd 4/0x1A = 版本 "Ver-BOOTa"，cmd 1/0x12 = 读常量 1），
绝不发送 cmd 0 / 3 / 5（会进入固件写入路径 CheckFirm(1)/TransFirm(1)）。

前置条件：已用 Zadig（或自签 INF + pnputil）把 USB\VID_296B&PID_0001 绑定到 WinUSB；
已执行 `py -m pip install --user pyusb libusb-package`。

本文件只做过语法编译检查，未在本机实际运行（未装驱动、未装 pyusb）。
协议依据见同目录 host_plan.md / hostcomm.md。
"""
import argparse
import struct
import sys

VID = 0x296B
PID = 0x0001
EP_OUT = 0x01          # EP1 OUT bulk（BOOT.BIN 0x347bc）
EP_IN = 0x82           # EP2 IN  bulk（BOOT.BIN 0x347c3）
READ_MAX = 512         # 实际 wMaxPacketSize 可能是 64 或 512，读大一点无妨


def build_request(kind: int, second: int, payload: bytes) -> bytes:
    """主机->设备帧：kind + second + u16 L + payload + u16 sum16(payload)，总长 L+6。

    kind=0x1B 为命令帧，second 固定 0x43；数据帧 kind=0x02/0x03，second 为 seq。
    末尾 2 字节固件读入但不校验（0x1ddf4 按 L+2 读 buf+4；0x1d7d8 只解析 L 字节）。
    """
    assert len(payload) <= 0x8000 - 6
    return (bytes([kind, second]) + struct.pack('<H', len(payload)) + payload
            + struct.pack('<H', sum(payload) & 0xFFFF))


def send_frame(dev, frame: bytes, timeout: int = 1000) -> None:
    # 与固件两次 0x226dc 读对应：先 4 字节头，再 L+2 字节
    dev.write(EP_OUT, frame[:4], timeout=timeout)
    dev.write(EP_OUT, frame[4:], timeout=timeout)


def read_frame(dev, timeout: int = 1500):
    """读一帧应答：[0]=0x03, [1]=seq, [2..3]=L, [4..4+L-1]=payload, 末尾 2 字节 sum16。"""
    raw = bytes(dev.read(EP_IN, READ_MAX, timeout=timeout))
    if len(raw) < 6:
        return raw, None, 'too short'
    flag, seq, plen = raw[0], raw[1], struct.unpack_from('<H', raw, 2)[0]
    payload = raw[4:4 + plen]
    tail = struct.unpack_from('<H', raw, 4 + plen)[0] if len(raw) >= 6 + plen else None
    return raw, payload, (flag, seq, plen, tail, sum(payload) & 0xFFFF)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--info', action='store_true', help='只打印描述符/端点，不发任何数据')
    args = ap.parse_args()

    try:
        import usb.core
        import usb.util
        import libusb_package
    except ImportError as e:
        print('缺少依赖:', e)
        print('请先执行: py -m pip install --user pyusb libusb-package')
        return 2

    backend = libusb_package.get_libusb1_backend()
    dev = usb.core.find(idVendor=VID, idProduct=PID, backend=backend)
    if dev is None:
        print('未找到 296b:0001。先确认已绑定 WinUSB：')
        print('  MSYS_NO_PATHCONV=1 pnputil /enum-devices /deviceid "USB\\VID_296B&PID_0001" /drivers /stack')
        return 3

    print('device: bus=%s addr=%s speed=%s' % (dev.bus, dev.address, getattr(dev, 'speed', '?')))
    print('idVendor=0x%04X idProduct=0x%04X bcdDevice=0x%04X bDeviceClass=0x%02X bNumConfigurations=%d' % (
        dev.idVendor, dev.idProduct, dev.bcdDevice, dev.bDeviceClass, dev.bNumConfigurations))
    for name, idx in (('manufacturer', dev.iManufacturer), ('product', dev.iProduct), ('serial', dev.iSerialNumber)):
        try:
            print('%-12s: %r' % (name, usb.util.get_string(dev, idx) if idx else None))
        except usb.core.USBError as e:
            print('%-12s: <读取失败 %s>' % (name, e))

    try:
        dev.set_configuration()
    except usb.core.USBError as e:
        print('set_configuration 失败/已配置:', e)
    try:
        cfg = dev.get_active_configuration()
        print('configuration: %s' % cfg)
        for intf in cfg:
            print('  interface %d alt %d' % (intf.bInterfaceNumber, intf.bAlternateSetting))
            for ep in intf:
                print('    EP 0x%02X attr=0x%02X maxPacket=%d interval=%d' % (
                    ep.bEndpointAddress, ep.bmAttributes, ep.wMaxPacketSize, ep.bInterval))
    except usb.core.USBError as e:
        print('读配置描述符失败:', e)

    if args.info:
        usb.util.dispose_resources(dev)
        return 0

    usb.util.claim_interface(dev, 0)
    try:
        # 1) cmd 4 / sub 0x1A：只读，返回 "Ver-BOOTa\0"
        req = build_request(0x1B, 0x43, bytes([0x04, 0x1A]))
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

        # 2) cmd 1 / tag 0x12：只读，返回 u32 1（若事件 0x12 未重新触发，这一步可能超时，不算致命）
        req = build_request(0x1B, 0x43, bytes([0x01, 0x12]))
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

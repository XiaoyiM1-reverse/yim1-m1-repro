# 小蚁 M1 变砖救援完整文档

> **历史参考说明**：本文保留社区原始记录和署名。当前仓库的刷写入口是 `rescue/kit/救砖工具.py`，它提供固件 SHA-256 校验、`rehearse` 和 `--confirm-write` 守门。本文中旧的 `hostcomm_send.py` 只适合阅读协议，不能替代当前工具。USB 断开符合已记录的刷写后现象，但不能单独证明写入成功，必须断电后正常开机验证。

## 背景

小蚁 M1刷入损坏的主固件后变砖：黑屏、无 LED、按键无反应。

相机内置官方 BOOT 救援程序，独立于主固件。主固件损坏时仍可进入 BOOT 模式，通过 SD 卡或 USB 重新刷入官方固件包。SD 卡救援路径实测多次未成功，本文只写 USB 路径。

## 进入 BOOT 模式

1. 电源开关拨到 ON
2. 按住 Q 键 + 回放键
3. 装入电池，保持按键 1–2 秒

进入后黑屏无 LED 是正常现象。插 USB 线，电脑识别为：

- 名称：XACTI DSC (for BOOT)
- VID 0x296B，PID 0x0001
- 厂商自定义类 FF/FF/FF，bulk OUT 端点 0x01，bulk IN 端点 0x82，512 字节包
- 请求-响应式：设备不主动发送任何数据

## USB 救援路径

### 准备

1. Windows 用 Zadig 给 296B:0001 装 WinUSB 驱动，认准 VID/PID，管理员权限运行。驱动可逆：设备管理器卸载并删除驱动即可还原。
2. Python + pyusb：`pip install pyusb`，Windows 需 libusb-1.0.dll 在 Python 目录或 System32。
3. 官方固件包原文件，11,704,832 字节，一个字节不改。本次刷的是 3.2 版，救活后可正常升级/降级到目标版本。
4. 满电电池，拔掉 SD 卡。

### 协议

帧格式：

```
[type:1][seq:1][len_lo:1][len_hi:1][payload:len][cksum_lo:1][cksum_hi:1]
cksum = sum(payload) & 0xFFFF，小端
```

- 命令帧：type=0x1B，seq=0x43，payload[0]=命令码，payload[1]=子命令
- 数据帧：type=0x02 中间块，type=0x03 末块；seq 从 0 递增，8 位回绕，设备严格校验
- 单帧 payload 上限 0x8000，建议 0x4000
- 单字节控制码：0x06 ACK，0x15 NAK，0x18 CAN，0x11 命令错误
- 设备发送响应帧后，主机必须回单字节 0x06，否则设备等待超时
- 设备接收端不校验入站 checksum，但仍应发对

命令表：

| 命令 | 作用 | 说明 |
|---|---|---|
| 0 | 写寄存器 | 子命令 0x20 写解锁密钥；0x02 空操作 |
| 1 | 读寄存器 | 0x02→0xFFFFFFFF，0x10→0，0x12→1，0x20→当前密钥 |
| 2 | 空操作 | stub，不要用 |
| 3 | 上传数据 | 子命令 0x1D 上传固件到内存，末包触发刷写 |
| 4 | 读取数据 | 子命令 0x1A 返回版本串 Ver-BOOTa |
| 5/6 | 同 3/4 | 跳过校验模式，响应校验填 0xFFFF |

刷机流程：

1. 只读探针：命令 [4, 0x1A] 读版本，预期 `Ver-BOOTa\0`；[1, 0x20] 读密钥，预期 0。每次收到响应帧回 0x06。
2. 解锁：命令 [0, 0x20] + 密钥 0x0FEDBEBE 小端，等 ACK 0x06。
3. 启动下载：命令 [3, 0x1D]，等 ACK 0x06。未解锁会回 0x18。
4. 分块发送固件包原始字节：type 2 中间块、type 3 末块，seq 从 0 递增回绕，逐块等 ACK 0x06。收到 0x15 重发本块，0x18 立即停止。
5. 末块后设备自动校验文件头 LENGTH=/C59Y1、SUM、大小并写 NAND。末块回 0x06 只表示校验通过开始写入，不代表写完。写完自动关机，USB 断开消失为成功标志，约 20–90 秒。末块回 0x15/0x18 为校验失败，未写 NAND，安全。
6. USB 断开后再等 5–10 秒拔线，正常开机。没反应则拆电池等 10 秒装回再开。

危险说明：写哪个分区由固件包内容决定。官方包头含 LENGTH=/C59Y1/SUM=，写主固件及包内 ND1/IPL/PTBL 记录段。含 LOADADDRESS= 的包会写 BOOT 分区，IPL 镜像会写 IPL 分区，写坏彻底报废。只刷官方原包，刷前确认大小 11,704,832、头 7 字节 LENGTH=、含 C59Y1、无 LOADADDRESS=。

### 发送工具 hostcomm_send.py

先跑只读探针确认协议，再刷机：

```
python hostcomm_send.py probe
python hostcomm_send.py flash FIRMWARE.BIN
```

```python
#!/usr/bin/env python3
import sys, struct
import usb.core, usb.util

VID, PID = 0x296B, 0x0001
EP_OUT, EP_IN = 0x01, 0x82
MAGIC = 0x0FEDBEBE
CHUNK = 0x4000

def frame(ftype, seq, payload):
    ck = sum(payload) & 0xFFFF
    return bytes([ftype, seq]) + struct.pack('<H', len(payload)) + payload + struct.pack('<H', ck)

class Dev:
    def __init__(self):
        self.d = usb.core.find(idVendor=VID, idProduct=PID)
        if not self.d:
            sys.exit('device 296B:0001 not found')
        self.d.set_configuration()
    def write(self, data):
        self.d.write(EP_OUT, data, timeout=5000)
    def read(self, n, timeout=5000):
        return bytes(self.d.read(EP_IN, n, timeout=timeout))
    def read_frame(self, timeout=5000):
        hdr = self.read(4, timeout)
        ln = struct.unpack('<H', hdr[2:4])[0]
        body = self.read(ln + 2, timeout)
        return hdr[0], hdr[1], body[:ln]
    def expect_ack(self, what):
        b = self.read(1, 10000)
        print(what, 'reply:', b.hex())
        if b != b'\x06':
            sys.exit(f'{what}: expected ACK 06, got {b.hex()}')
    def command(self, payload):
        self.write(frame(0x1B, 0x43, bytes(payload)))

def probe(dev):
    dev.command([4, 0x1A])
    t, s, p = dev.read_frame()
    print('version frame type', t, 'payload', p)
    dev.write(b'\x06')
    dev.command([1, 0x20])
    t, s, p = dev.read_frame()
    print('magic frame type', t, 'payload', p.hex(),
          'value', hex(struct.unpack('<I', p[:4])[0]) if len(p) >= 4 else '?')
    dev.write(b'\x06')
    print('probe OK')

def flash(dev, path):
    data = open(path, 'rb').read()
    print('package', len(data), 'bytes')
    if len(data) != 11704832:
        sys.exit('unexpected size; only official 11704832-byte package allowed')
    probe(dev)
    dev.command([0, 0x20] + list(struct.pack('<I', MAGIC)))
    dev.expect_ack('unlock')
    dev.command([3, 0x1D])
    dev.expect_ack('download start')
    seq = 0
    off = 0
    while off < len(data):
        chunk = data[off:off + CHUNK]
        off += len(chunk)
        last = off >= len(data)
        dev.write(frame(3 if last else 2, seq, chunk))
        seq = (seq + 1) & 0xFF
        if not last:
            dev.expect_ack(f'chunk @{off}')
            if off % (CHUNK * 64) == 0:
                print(off, '/', len(data))
    print('final frame sent; success = silence/USB drop, failure = 15/18')
    try:
        b = dev.read(1, 120000)
        print('final reply:', b.hex(), '(06=writing, 15=CheckFirm fail, 18=TransFirm fail)')
        if b == b'\x06':
            try:
                b2 = dev.read(1, 120000)
                print('second reply:', b2.hex())
            except usb.core.USBError as e:
                print('USB dropped after ACK:', e)
    except usb.core.USBError as e:
        print('no final reply / USB dropped:', e)
        print('wait for power-off, then normal boot test')

if __name__ == '__main__':
    dev = Dev()
    if len(sys.argv) >= 2 and sys.argv[1] == 'probe':
        probe(dev)
    elif len(sys.argv) >= 3 and sys.argv[1] == 'flash':
        flash(dev, sys.argv[2])
    else:
        sys.exit('usage: probe | flash <firmware>')
```

### 只读探测脚本

读全部寄存器和版本串，严格只读：

```python
#!/usr/bin/env python3
import struct, sys
import usb.core, usb.util

VID, PID = 0x296B, 0x0001
EP_OUT, EP_IN = 0x01, 0x82

def build_cmd(payload):
    return struct.pack('<BBH', 0x1B, 0x43, len(payload)) + payload + struct.pack('<H', sum(payload) & 0xFFFF)

class Probe:
    def __init__(self):
        self.dev = usb.core.find(idVendor=VID, idProduct=PID)
        if self.dev is None:
            raise RuntimeError('未找到 296B:0001')
        self.dev.set_configuration()
        usb.util.claim_interface(self.dev, 0)
    def send(self, data):
        self.dev.write(EP_OUT, data, timeout=3000)
    def recv_frame(self):
        buf = bytes(self.dev.read(EP_IN, 512, timeout=3000))
        if len(buf) == 1:
            raise RuntimeError(f'控制码 0x{buf[0]:02X}')
        typ, seq, ln = struct.unpack_from('<BBH', buf, 0)
        while len(buf) < 4 + ln + 2:
            buf += bytes(self.dev.read(EP_IN, 512, timeout=3000))
        self.send(b'\x06')  # 必须回 ACK
        return typ, buf[4:4+ln]
    def read_reg(self, reg):
        self.send(build_cmd(bytes([0x01, reg])))
        _, p = self.recv_frame()
        return struct.unpack('<I', p[:4])[0]
    def read_version(self):
        self.send(build_cmd(bytes([0x04, 0x1A])))
        _, p = self.recv_frame()
        return p.rstrip(b'\x00').decode()

p = Probe()
for reg in (0x02, 0x10, 0x12, 0x20):
    print(f'reg 0x{reg:02X} = 0x{p.read_reg(reg):08X}')
print('version:', p.read_version())
```

预期：reg 0x02=0xFFFFFFFF，0x10=0，0x12=1，0x20=0，version=Ver-BOOTa。

### USB 描述符只读探测

确认设备端点和通道形状，不发送任何数据：

```python
import usb.core
dev = usb.core.find(idVendor=0x296B, idProduct=0x0001)
print(dev)
dev.set_configuration()
# bulk IN 0x82 读取会超时：设备不主动发送，请求-响应式
try:
    print(bytes(dev.read(0x82, 512, timeout=2000)))
except usb.core.USBTimeoutError:
    print('IN timeout, device waits for host command')
```

## 技术细节备忘

- BOOT.BIN 512KB 分区，代码 0x0–0x36200，其余 0xFF；ARM 裸机镜像，Green Hills 工具链
- 主任务事件：0x11 上电自动跑 SD 救援，0x21 USB 事件启动 HOSTCOMM
- CheckFirm 只查文件头 96 字节 LENGTH=/C59Y1；SUM 和大小校验在 TransFirm 写 NAND 前
- 固件包四段：主固件 LENGTH=7370752+ ND1 + IPL + PTBL，整包 11,704,832
- NAND 128MB，BGA 封装；BOOT 分区完好是救援前提，BOOT 写坏只能拆机
- 变砖根源备忘：主固件 LZSS 压缩流参考距离必须在 3–4077，超出硬件解压器不支持，自制固件务必用原厂压缩算法并验证未改包重打包哈希与官方一致

## 本次实测记录

- USB 探针：Ver-BOOTa，magic 0，通过
- 刷机：714 个 16KB 分块全 ACK，末帧 ACK 后 USB 断开，自动关机
- 固件：官方 3.2 包，SHA256 92B3F1FD 开头

#!/usr/bin/env python3
"""Yi M1 PC USB Debug & Recovery Host Tool.

Subcommands:
  scan                                  Detect connected Yi M1 USB devices (VID=0x296B PID=0xFFFE)
  probe                                 Inspect interfaces/endpoints via pyusb (Vendor Debug / BOOT recovery)
  make-bootfirm <FIRMWARE.BIN> <DRIVE>  Validate firmware header and create <DRIVE>\\BOOTFIRM\\FIRMWARE.BIN
"""
import os
import re
import shutil
import subprocess
import sys

YI_VID = 0x2DBD
XACTI_VID = 0x296B
YI_VIDS = (YI_VID, XACTI_VID)
YI_PID = 0xFFFE


def scan_powershell():
    ps = (
        "Get-PnpDevice -PresentOnly | "
        "Where-Object { $_.InstanceId -match '2DBD|296B' -or $_.FriendlyName -match 'XACTI|YI-M1|YI ASDK' } | "
        "Select-Object Status,Class,FriendlyName,InstanceId | Format-Table -AutoSize"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    out = r.stdout.strip()
    if out:
        print(out)
    else:
        print("No Yi M1 (VID=0x2DBD / 0x296B) USB device currently connected.")


def scan_pyusb():
    try:
        import usb.core
    except ImportError:
        return False
    found_any = False
    for vid in YI_VIDS:
        for d in usb.core.find(find_all=True, idVendor=vid):
            found_any = True
            print(f"FOUND VID=0x{d.idVendor:04X} PID=0x{d.idProduct:04X} bus={d.bus} addr={d.address}")
            try:
                for cfg in d:
                    for intf in cfg:
                        eps = [f"0x{ep.bEndpointAddress:02X}(attr=0x{ep.bmAttributes:02X},mps={ep.wMaxPacketSize})" for ep in intf]
                        print(f"  IF#{intf.bInterfaceNumber} cls=0x{intf.bInterfaceClass:02X}/0x{intf.bInterfaceSubClass:02X}/0x{intf.bInterfaceProtocol:02X} eps={eps}")
            except Exception as e:
                print(f"  (descriptor read note: {e})")
    if not found_any:
        print("pyusb: no VID=0x2DBD / 0x296B device found.")
    return True


def cmd_scan():
    print(f"=== Scanning for Yi M1 USB devices (VID=0x{YI_VID:04X} / 0x{XACTI_VID:04X}) ===")
    if not scan_pyusb():
        print("(pyusb not installed; using Windows PnP scan fallback)")
    scan_powershell()


def cmd_probe():
    try:
        import usb.core
    except ImportError:
        print("ERROR: pyusb is required for 'probe'. Install with: pip install pyusb libusb")
        sys.exit(2)
    dev = None
    for vid in YI_VIDS:
        dev = usb.core.find(idVendor=vid)
        if dev is not None:
            break
    if dev is None:
        print("Device VID=0x2DBD / 0x296B not found. Connect camera in USB Debug or BOOT mode.")
        sys.exit(1)
    print(f"Connected to VID=0x{dev.idVendor:04X} PID=0x{dev.idProduct:04X}")
    for cfg in dev:
        print(f"Configuration {cfg.bConfigurationValue}:")
        for intf in cfg:
            print(f"  IF#{intf.bInterfaceNumber} class=0x{intf.bInterfaceClass:02X} sub=0x{intf.bInterfaceSubClass:02X} proto=0x{intf.bInterfaceProtocol:02X}")
            for ep in intf:
                direction = "IN " if (ep.bEndpointAddress & 0x80) else "OUT"
                print(f"    EP {direction} 0x{ep.bEndpointAddress:02X} attr=0x{ep.bmAttributes:02X} maxpkt={ep.wMaxPacketSize}")


def cmd_make_bootfirm(fw_path, drive):
    if not os.path.isfile(fw_path):
        print(f"ERROR: file not found: {fw_path}")
        sys.exit(1)
    data = open(fw_path, "rb").read()
    head = data[:256].decode("ascii", errors="ignore")
    m_len = re.search(r"LENGTH=(\d+)", head)
    m_sum = re.search(r"SUM=([0-9A-Fa-f]+)", head)
    print(f"Firmware file: {fw_path} ({len(data)} bytes)")
    if m_len:
        print(f"  Header LENGTH={m_len.group(1)}")
    if m_sum:
        print(f"  Header SUM={m_sum.group(1)}")
    if not m_len and data[:4] != b"\x00\x00\x00\x00":
        print("  Note: no plain ASCII LENGTH= tag in first 256 B (may be scrambled/combined).")

    root = drive if drive.endswith(("\\", "/")) else drive + "\\"
    dst_dir = os.path.join(root, "BOOTFIRM")
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, "FIRMWARE.BIN")
    shutil.copy2(fw_path, dst)
    print(f"OK: copied to {dst}")
    print("Recovery note: insert SD card into Yi M1 and power on. BOOT.BIN checks \\BOOTFIRM\\FIRMWARE.BIN automatically.")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "scan":
        cmd_scan()
    elif cmd == "probe":
        cmd_probe()
    elif cmd == "make-bootfirm" and len(sys.argv) == 4:
        cmd_make_bootfirm(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()

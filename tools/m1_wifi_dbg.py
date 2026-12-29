#!/usr/bin/env python3
"""Yi M1 Wi-Fi Wireless Debug & Safe OTA Tool (zero external dependencies).

Connect PC to the Yi M1 Wi-Fi hotspot (192.168.0.10), then run:
  python tools/m1_wifi_dbg.py status                Show camera/MTA/USB/HDMI/OTA status
  python tools/m1_wifi_dbg.py log                   Print live \\MTA.LOG from camera RAM
  python tools/m1_wifi_dbg.py extlog                Print live \\EXT.LOG from camera RAM
  python tools/m1_wifi_dbg.py radio                 Print \\M1RADIO.TXT AirDrop radio log from SD
  python tools/m1_wifi_dbg.py mta                   Trigger BLE scan (3s), wait, and print log
  python tools/m1_wifi_dbg.py uvc                   Launch official UVC live-view (0x0E6CB0 + 0x12)
  python tools/m1_wifi_dbg.py peek <HEX> [N]        Read-only peek N 32-bit words from camera RAM/MMIO
  python tools/m1_wifi_dbg.py push <M1PLUS.BIN>     Safely upload & checksum-verify M1PLUS.BIN OTA
"""
import base64
import json
import os
import struct
import sys
import time
import urllib.request

BASE = os.environ.get("M1_HOST", "http://192.168.0.10")
CHUNK = 512  # 512 raw bytes -> 684 Base64 chars (well under HTTP URI limit 1450)


def http_get(path, timeout=8):
    url = BASE + path
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def verify_m1plus(data):
    if len(data) < 64 or len(data) % 4 != 0 or len(data) > 0xFD000:
        raise ValueError(f"Invalid M1PLUS.BIN size: {len(data)}")
    w = struct.unpack(f"<{len(data)//4}I", data)
    if w[0] != 0x4C50314D or w[1] != 1 or w[2] != len(data) or w[3] != 0xC15DA000 or w[6] not in (0x32662D32, 0x314C3133):
        raise ValueError("Invalid M1PL header")
    if (sum(w) & 0xFFFFFFFF) != 0:
        raise ValueError("M1PL 32-bit word checksum mismatch")


def cmd_push(path, max_attempts=2):
    data = open(path, "rb").read()
    verify_m1plus(data)
    print(f"Verified {path}: {len(data)} bytes ({len(data)/1024:.1f} KB)")

    chunk = CHUNK
    env_chunk = os.environ.get("M1_CHUNK")
    if env_chunk:
        chunk = int(env_chunk)
    else:
        try:
            st0 = json.loads(http_get("/status"))
            c0 = int(st0.get("ota_chunk", 0))
            if 256 <= c0 <= 1024:
                chunk = c0
        except Exception:
            pass
    print(f"Using OTA chunk size: {chunk} B")

    total = len(data)
    for attempt in range(1, max_attempts + 1):
        if attempt > 1:
            print(f"Retrying OTA upload (attempt {attempt}/{max_attempts})...")
        r = http_get("/up?reset=1").strip()
        if not r.startswith("OK"):
            raise RuntimeError(f"reset failed: {r}")

        for off in range(0, total, chunk):
            part = data[off:off + chunk]
            b64 = base64.urlsafe_b64encode(part).decode("ascii")
            resp = http_get(f"/up?o={off}&d={b64}").strip()
            if not resp.startswith("OK"):
                raise RuntimeError(f"chunk at {off} failed: {resp}")
            done = min(off + chunk, total)
            if off % (chunk * 16) == 0 or done == total:
                print(f"\r  uploading: {done}/{total} bytes ({100*done//total}%)", end="", flush=True)
        print()

        resp = http_get(f"/up?commit={total}").strip()
        print("commit:", resp)
        if resp.startswith("OK"):
            break
        if "ERR_CSUM" in resp and attempt < max_attempts:
            continue
        raise RuntimeError(f"commit failed: {resp}")

    for _ in range(20):
        time.sleep(0.5)
        st = json.loads(http_get("/status"))
        if st.get("ota_st") == 2:
            print("SAVED OK to \\M1PLUS.BIN! Reboot camera to load the new build.")
            return
        if st.get("ota_st") == 3:
            raise RuntimeError("Camera reported SD write error (ota_st=3)")
    print("Warning: timed out polling ota_st; check /status.")


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    cmd = sys.argv[1].lower()
    if cmd == "status":
        print(http_get("/status").strip())
    elif cmd == "log":
        print(http_get("/log"), end="")
    elif cmd == "extlog":
        print(http_get("/extlog"), end="")
    elif cmd == "sdlog":
        print(http_get("/sdlog"), end="")
    elif cmd == "radio":
        print(http_get("/radio"), end="")
    elif cmd == "mta":
        print(http_get("/mta").strip())
        print("Waiting 4.5s for BLE scan...")
        time.sleep(4.5)
        print(http_get("/log"), end="")
    elif cmd == "uvc":
        print(http_get("/uvc").strip())
    elif cmd == "peek" and len(sys.argv) in (3, 4):
        n = sys.argv[3] if len(sys.argv) == 4 else "1"
        print(http_get(f"/peek?a={sys.argv[2]}&n={n}").strip())
    elif cmd == "push" and len(sys.argv) == 3:
        cmd_push(sys.argv[2])
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()

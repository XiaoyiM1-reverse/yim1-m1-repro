#!/usr/bin/env python3
"""Verify the dedicated MTA edition build/6_mta/M1PLUS.BIN:
- M1PL header, version 1, length <= PLUSMAX, 4-byte alignment, checksum == 0, "2-f2" tag
- All core MTA symbols present in build/6_mta/symbols.json
"""
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "build", "6_mta", "M1PLUS.BIN")
OUT = os.path.join(ROOT, "out", "6_互传版", "M1PLUS.BIN")
SYM = os.path.join(ROOT, "build", "6_mta", "symbols.json")
PLUS = 0xC15DA000
PLUSMAX = 0xFD000

data = open(BIN, "rb").read()
out_data = open(OUT, "rb").read()
assert data == out_data, "out/6_互传版/M1PLUS.BIN mismatch"
assert 64 <= len(data) <= PLUSMAX and len(data) % 4 == 0, len(data)

words = struct.unpack(f"<{len(data)//4}I", data)
magic, ver, length, base, entry, csum, tag, resv = words[:8]
assert magic == 0x4C50314D, hex(magic)
assert ver == 1, ver
assert length == len(data), (length, len(data))
assert base == PLUS, hex(base)
assert (sum(words) & 0xFFFFFFFF) == 0, "checksum failed"
assert tag == 0x32662D32, hex(tag)

syms = json.load(open(SYM))
for required in (
    "entry", "install", "mta_st", "mta_start_scan", "mta_start_send", "mta_stop",
    "mta_step", "m1_ble_scan", "m1_ble_handshake", "m1_wifi_start_ap", "m1_wifi_stop_ap",
    "m1_wifi_state", "m1_tcp_listen", "mta_tls_accept", "mta_http_send_zip", "mta_build_p2p_info"
):
    assert required in syms, f"missing symbol: {required}"

print(f"MTA M1PLUS.BIN verified: {len(data)} bytes ({len(data)/1024:.1f} KB), checksum=0, entry=0x{entry:08X}, {len(syms)} symbols")
print("RESULT mta_ui all ok")

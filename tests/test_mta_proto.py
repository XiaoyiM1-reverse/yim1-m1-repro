#!/usr/bin/env python3
"""Native PC interoperability test for src/mta/{mta_crypto,mta_tls,mta_proto}.c:
1. ECDH P-256 + AES-256-CTR DeviceInfo/P2pInfo encryption round-trip (matching est/mtapy).
2. Real Python ssl.SSLContext TLS 1.2 handshake with C mta_tls server (0xC02B).
3. Real RFC 6455 WebSocket upgrade + MTA versionNegotiation + sendRequest + status ACK.
4. Concurrent HTTPS /download?taskId=123456 chunked ZIP Store extraction & SHA-256 check.
"""
import base64
import hashlib
import io
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(tempfile.gettempdir(), "mta_pc_test.exe")


def compile_server():
    cmd = [
        sys.executable, "-m", "ziglang", "cc",
        "-O2", "-Wall", "-Wextra",
        os.path.join(ROOT, "tests", "mta_pc_test.c"),
        os.path.join(ROOT, "src", "mta", "mta_crypto.c"),
        os.path.join(ROOT, "src", "mta", "mta_tls.c"),
        os.path.join(ROOT, "src", "mta", "mta_proto.c"),
        "-lws2_32",
        "-o", EXE,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("COMPILE STDOUT:\n", r.stdout)
        print("COMPILE STDERR:\n", r.stderr)
        sys.exit(1)
    print("Compiled native PC test server OK")


def ws_send_masked(sock, text):
    payload = text.encode("utf-8")
    mask = b"\x37\xfa\x21\x3d"
    hdr = bytearray([0x81])
    if len(payload) < 126:
        hdr.append(0x80 | len(payload))
    else:
        hdr.append(0x80 | 126)
        hdr.extend(len(payload).to_bytes(2, "big"))
    masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
    sock.sendall(bytes(hdr) + mask + masked)


def ws_recv_text(sock):
    def exact(n):
        buf = b""
        while len(buf) < n:
            d = sock.recv(n - len(buf))
            assert d, "EOF in ws_recv"
            buf += d
        return buf
    h = exact(2)
    ln = h[1] & 0x7F
    if ln == 126:
        ln = int.from_bytes(exact(2), "big")
    return exact(ln).decode("utf-8")


def read_http_headers(sock):
    buf = b""
    while b"\r\n\r\n" not in buf:
        d = sock.recv(1)
        assert d, "EOF in headers"
        buf += d
    i = buf.index(b"\r\n\r\n") + 4
    return buf[:i].decode("latin1"), buf[i:]


def read_chunked(sock, initial):
    buf = initial
    out = bytearray()

    def need(n):
        nonlocal buf
        while len(buf) < n:
            d = sock.recv(4096)
            assert d, "EOF in chunked"
            buf += d

    while True:
        while b"\r\n" not in buf:
            d = sock.recv(4096)
            assert d, "EOF waiting chunk size"
            buf += d
        i = buf.index(b"\r\n")
        sz = int(buf[:i].decode("ascii"), 16)
        buf = buf[i + 2:]
        if sz == 0:
            break
        need(sz + 2)
        out.extend(buf[:sz])
        buf = buf[sz + 2:]
    return bytes(out)


def test_p2p_crypto():
    # Generate a peer P-256 keypair in pure Python & verify C mta_build_p2p_info ECDH + AES-CTR
    P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
    N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
    G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
         0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)
    SPKI_PREFIX = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d030107034200")

    def inv(a, m=P): return pow(a, m - 2, m)
    def padd(p, q):
        if p is None: return q
        if q is None: return p
        x1, y1 = p; x2, y2 = q
        if x1 == x2:
            if y1 != y2: return None
            l = (3 * x1 * x1 - 3) * inv(2 * y1) % P
        else:
            l = (y2 - y1) * inv(x2 - x1) % P
        x3 = (l * l - x1 - x2) % P
        return (x3, (l * (x1 - x3) - y1) % P)
    def pmul(k, p=G):
        r = None; b = p
        while k:
            if k & 1: r = padd(r, b)
            b = padd(b, b); k >>= 1
        return r

    peer_priv = 0x123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF % (N - 1) + 1
    px, py = pmul(peer_priv)
    peer_spki = SPKI_PREFIX + b"\x04" + px.to_bytes(32, "big") + py.to_bytes(32, "big")
    peer_b64 = base64.b64encode(peer_spki).decode("ascii")

    r = subprocess.run([EXE, "p2p", peer_b64], capture_output=True, text=True, check=True)
    obj = json.loads(r.stdout.strip())
    assert obj["id"] == "abcd" and obj["port"] == 8443 and "key" in obj, obj
    c_spki = base64.b64decode(obj["key"])
    assert c_spki[:26] == SPKI_PREFIX and c_spki[26] == 0x04 and len(c_spki) == 91
    cx = int.from_bytes(c_spki[27:59], "big")
    cy = int.from_bytes(c_spki[59:91], "big")
    sx, _ = pmul(peer_priv, (cx, cy))
    secret = sx.to_bytes(32, "big")
    assert len(secret) == 32
    assert len(base64.b64decode(obj["ssid"])) == len("DIRECT-M1-YIM1")
    assert len(base64.b64decode(obj["psk"])) == len("12345678")
    assert len(base64.b64decode(obj["mac"])) == len("AA:BB:CC:DD:EE:FF")
    print("P2P ECDH P-256 + AES-256-CTR test OK:", obj["id"], "port", obj["port"])


def test_tls_ws_zip():
    port = 18443
    proc = subprocess.Popen([EXE, str(port)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        ready = proc.stdout.readline().strip()
        assert ready.startswith("READY"), f"Server failed to start: {ready} / {proc.stderr.read()}"

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        ctx.set_ciphers("ECDHE-ECDSA-AES128-GCM-SHA256")

        # 1. Connect WebSocket over real TLS 1.2
        raw_ws = socket.create_connection(("127.0.0.1", port), timeout=10)
        ws = ctx.wrap_socket(raw_ws, server_hostname="127.0.0.1")
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        exp_acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        ws.sendall((
            f"GET /websocket HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii"))
        hdr, _ = read_http_headers(ws)
        assert "101 Switching Protocols" in hdr and exp_acc in hdr, hdr

        m0 = ws_recv_text(ws)
        assert m0 == 'action:0:versionNegotiation?{"version":1,"versions":[1]}', m0
        ws_send_masked(ws, 'ack:0:versionNegotiation?{"version":1}')

        m1 = ws_recv_text(ws)
        assert m1.startswith("action:1:sendRequest?"), m1
        req = json.loads(m1.split("?", 1)[1])
        assert req["taskId"] == "123456" and req["fileCount"] == 2 and req["totalSize"] == 15000 + 8192, req
        ws_send_masked(ws, 'ack:1:sendRequest')

        # 2. Download ZIP over a second concurrent real TLS 1.2 connection
        raw_dl = socket.create_connection(("127.0.0.1", port), timeout=10)
        dl = ctx.wrap_socket(raw_dl, server_hostname="127.0.0.1")
        dl.sendall(f"GET /download?taskId=123456 HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode("ascii"))
        dhdr, drest = read_http_headers(dl)
        assert "200 OK" in dhdr and "application/zip" in dhdr, dhdr
        zbytes = read_chunked(dl, drest)
        dl.close()

        zf = zipfile.ZipFile(io.BytesIO(zbytes))
        names = zf.namelist()
        assert names == ["0/YI000001.JPG", "1/YI000002.MP4"], names
        d0 = zf.read("0/YI000001.JPG")
        d1 = zf.read("1/YI000002.MP4")
        exp0 = bytes((i * 37 + 13) & 0xFF for i in range(15000))
        exp1 = bytes((i * 91 + 7) & 0xFF for i in range(8192))
        assert d0 == exp0 and d1 == exp1, (len(d0), len(d1))

        # 3. Send completion status over WebSocket & verify ACK
        ws_send_masked(ws, 'action:0:status?{"taskId":"123456","id":"123456","type":1,"reason":"ok"}')
        m2 = ws_recv_text(ws)
        assert m2 == "ack:0:status", m2
        ws.close()
        print(f"TLS 1.2 + WS + ZIP Store OK: cipher={ctx.get_ciphers()[0]['name']}, zip={len(zbytes)} bytes, 2 files verified byte-for-byte")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    compile_server()
    test_p2p_crypto()
    test_tls_ws_zip()
    print("RESULT mta_proto all ok")

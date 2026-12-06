# tools/mkfs.py
"""
mkfs.py — build a TOKIFS image.
Everything is stored in 8-byte words.

Usage:
    python -m tools.mkfs system.img BOOT=boot.elf
"""
import struct
import sys

MAGIC = b"TOKIFS\x00\x00"
VERSION = 1
# Name (16) + load_addr (8) + entry (8) + offset (8) + length (8) = 48 bytes
ENTRY_SIZE = 48


def pad8(b: bytes) -> bytes:
    r = len(b) % 8
    if r:
        b += b"\x00" * (8 - r)
    return b


def build(images):
    n = len(images)
    # Header is 16 bytes: Magic (8), Version (4), File Count (4)
    header = pad8(MAGIC + struct.pack("<I", VERSION) + struct.pack("<I", n))
    
    dir_size = n * ENTRY_SIZE
    data_off = len(header) + dir_size
    data_off = (data_off + 7) & ~7

    dir_blob = bytearray()
    data_blob = bytearray()
    cursor = data_off
    for name, blob in images:
        blob = pad8(blob)
        nm = name.encode()[:16].ljust(16, b"\x00")
        dir_blob += nm
        dir_blob += struct.pack("<Q", 0)       # load_addr
        dir_blob += struct.pack("<Q", 0)       # entry
        dir_blob += struct.pack("<Q", cursor)  # offset
        dir_blob += struct.pack("<Q", len(blob)) # length
        data_blob += blob
        cursor += len(blob)

    out = bytearray(header)
    out += dir_blob
    if len(out) < data_off:
        out += b"\x00" * (data_off - len(out))
    out += data_blob
    return bytes(out)


def main(argv):
    if len(argv) < 3:
        print("usage: python -m tools.mkfs <out.img> NAME=FILE [NAME=FILE ...]")
        return 1
    out_path = argv[1]
    images = []
    for spec in argv[2:]:
        if "=" not in spec:
            print(f"bad spec: {spec!r}")
            return 1
        name, path = spec.split("=", 1)
        with open(path, "rb") as f:
            images.append((name, f.read()))
    blob = build(images)
    with open(out_path, "wb") as f:
        f.write(blob)
    print(f"[mkfs] {out_path}: {len(images)} file(s), {len(blob)} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

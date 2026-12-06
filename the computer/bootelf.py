# bootelf.py
"""
TOKI-64 .elf memory-image format.

Layout (little-endian):
    magic       : 8 bytes  b"TOKI64MI"
    version     : u32      (=1)
    entry       : u64
    num_records : u32
    per record:
        addr    : u64
        length  : u32      (number of 64-bit words)
        words   : length * u64

load(path) -> (entry, {addr: word})
"""
import struct

MAGIC = b"TOKI64MI"
VERSION = 1


def encode_image(entry: int, image: dict[int, int]) -> bytes:
    addrs = sorted(image)
    runs: list[tuple[int, list[int]]] = []
    cur_start = None
    cur_words: list[int] = []
    prev = None
    for a in addrs:
        if cur_start is None:
            cur_start, cur_words, prev = a, [image[a]], a
        elif a == prev + 8:
            cur_words.append(image[a])
            prev = a
        else:
            runs.append((cur_start, cur_words))
            cur_start, cur_words, prev = a, [image[a]], a
    if cur_start is not None:
        runs.append((cur_start, cur_words))

    out = bytearray()
    out += MAGIC
    out += struct.pack("<I", VERSION)
    out += struct.pack("<Q", entry & 0xFFFFFFFFFFFFFFFF)
    out += struct.pack("<I", len(runs))
    for start, words in runs:
        out += struct.pack("<Q", start & 0xFFFFFFFFFFFFFFFF)
        out += struct.pack("<I", len(words))
        for w in words:
            out += struct.pack("<Q", w & 0xFFFFFFFFFFFFFFFF)
    return bytes(out)


def decode_image(data: bytes) -> tuple[int, dict[int, int]]:
    if data[:8] != MAGIC:
        raise ValueError("not a TOKI-64 memory image (bad magic)")
    (ver,) = struct.unpack_from("<I", data, 8)
    if ver != VERSION:
        raise ValueError(f"unsupported version {ver}")
    (entry,) = struct.unpack_from("<Q", data, 12)
    (n,) = struct.unpack_from("<I", data, 20)
    pos = 24
    image: dict[int, int] = {}
    for _ in range(n):
        (start,) = struct.unpack_from("<Q", data, pos); pos += 8
        (ln,) = struct.unpack_from("<I", data, pos); pos += 4
        for i in range(ln):
            (w,) = struct.unpack_from("<Q", data, pos); pos += 8
            image[(start + 8 * i) & 0xFFFFFFFFFFFFFFFF] = w
    return entry, image


def dump(path: str, entry: int, image: dict[int, int]):
    with open(path, "wb") as f:
        f.write(encode_image(entry, image))


def load(path: str) -> tuple[int, dict[int, int]]:
    with open(path, "rb") as f:
        return decode_image(f.read())

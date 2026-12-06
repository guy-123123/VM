# memory.py
MASK64 = 0xFFFFFFFFFFFFFFFF

CORE_SELECT_SHIFT = 56
CORE_SELECT_MASK = 0xFF
GPU_SELECT = 0x10
DISK_SELECT = 0x20

RAM_BASE = 0xF000_0000_0000_0000
RAM_SIZE = 1 * 1024 * 1024
IO_BASE = 0xF000_0001_0000_0000
IO_SIZE = 256

DISK_BASE = (DISK_SELECT << CORE_SELECT_SHIFT) & MASK64
DISK_SIZE = 0x100000


def core_base(core_id: int, gpu_id: int) -> int:
    if core_id == gpu_id:
        return (GPU_SELECT << CORE_SELECT_SHIFT) & MASK64
    return (core_id << CORE_SELECT_SHIFT) & MASK64


def is_core(addr: int) -> bool:
    sel = (addr >> CORE_SELECT_SHIFT) & CORE_SELECT_MASK
    return sel < 0x20


def is_disk(addr: int) -> bool:
    return DISK_BASE <= addr < DISK_BASE + DISK_SIZE


class Memory:
    def __init__(self, io=None):
        self.io = io
        self.core: dict[int, int] = {}
        self.ram = bytearray(RAM_SIZE)

    def read(self, addr: int) -> int:
        addr &= MASK64
        if IO_BASE <= addr < IO_BASE + IO_SIZE:
            return self.io.read_port(addr - IO_BASE) if self.io else 0
        if RAM_BASE <= addr < RAM_BASE + RAM_SIZE:
            off = addr - RAM_BASE
            return int.from_bytes(self.ram[off:off + 8], "little")
        if is_disk(addr) and self.io is not None:
            idx = (addr - DISK_BASE) // 8 * 8
            if 0 <= idx < len(self.io.disk_data):
                chunk = bytes(self.io.disk_data[idx:idx + 8])
                chunk = chunk + b"\x00" * (8 - len(chunk))
                return int.from_bytes(chunk, "little")
            return 0
        if is_core(addr):
            return self.core.get(addr, 0)
        return 0

    def write(self, addr: int, value: int):
        addr &= MASK64
        value &= MASK64
        if IO_BASE <= addr < IO_BASE + IO_SIZE:
            if self.io:
                self.io.write_port(addr - IO_BASE, value)
            return
        if RAM_BASE <= addr < RAM_BASE + RAM_SIZE:
            off = addr - RAM_BASE
            self.ram[off:off + 8] = value.to_bytes(8, "little")
            return
        if is_disk(addr) and self.io is not None:
            idx = (addr - DISK_BASE) // 8 * 8
            if 0 <= idx < len(self.io.disk_data):
                chunk = value.to_bytes(8, "little")
                for k in range(8):
                    if idx + k < len(self.io.disk_data):
                        self.io.disk_data[idx + k] = chunk[k]
                        self.io._flush_byte(idx + k, chunk[k])
            return
        if is_core(addr):
            self.core[addr] = value
            return

    def read_words(self, addr: int, n: int) -> list[int]:
        return [self.read((addr + 8 * i) & MASK64) for i in range(n)]

    def write_words(self, addr: int, words):
        for i, w in enumerate(words):
            self.write((addr + 8 * i) & MASK64, w & MASK64)

    def load_image(self, image: dict[int, int]):
        for addr, val in image.items():
            self.write(addr, val)

    def clear_ram(self):
        self.ram[:] = b"\x00" * RAM_SIZE
        self.core.clear()

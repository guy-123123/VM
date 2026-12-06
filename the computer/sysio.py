# sysio.py
import os
import sys
from collections import deque
from display import Display


DEFAULT_DISK_PATH = "system.img"
DEFAULT_SECTOR_SIZE = 64
DEFAULT_NUM_SECTORS = 64


class IOController:
    CMD_READ = 1
    CMD_WRITE = 2
    CMD_FLUSH = 3

    def __init__(
        self,
        display: Display | None = None,
        disk_path: str = DEFAULT_DISK_PATH,
        sector_size: int = DEFAULT_SECTOR_SIZE,
        num_sectors: int = DEFAULT_NUM_SECTORS,
        mem=None,
    ):
        self.key_buffer: deque[int] = deque()
        self.cycles: int = 0
        self.output_log: list[str] = []
        self.mem = mem

        self.disk_path = disk_path
        self.sector_size = sector_size
        self.num_sectors = num_sectors
        self.disk_file = None
        self.disk_data: bytearray = self._open_disk()

        self.disk_sector = 0
        self.disk_buffer = 0
        self.disk_status = 0

        if display is not None:
            self.bind_display(display)

    # ---------- disk file ----------

    def _open_disk(self) -> bytearray:
        size = self.sector_size * self.num_sectors
        try:
            self.disk_file = open(self.disk_path, "r+b")
        except FileNotFoundError:
            self.disk_file = open(self.disk_path, "w+b")
            self.disk_file.write(b"\x00" * size)
            self.disk_file.flush()

        self.disk_file.seek(0, os.SEEK_END)
        cur = self.disk_file.tell()
        if cur < size:
            self.disk_file.seek(0, os.SEEK_END)
            self.disk_file.write(b"\x00" * (size - cur))
            self.disk_file.flush()

        self.disk_file.seek(0)
        data = bytearray(self.disk_file.read(size))
        if len(data) < size:
            data.extend(b"\x00" * (size - len(data)))
        return data

    def _flush_byte(self, idx: int, val: int):
        if self.disk_file is None:
            return
        try:
            self.disk_file.seek(idx)
            self.disk_file.write(bytes([val & 0xFF]))
            self.disk_file.flush()
        except OSError:
            self.disk_status = 1

    def _save_disk(self, data: bytearray | None = None):
        if data is None:
            data = self.disk_data
        if self.disk_file is None:
            return
        try:
            self.disk_file.seek(0)
            self.disk_file.write(data)
            self.disk_file.flush()
        except OSError:
            self.disk_status = 1

    def close(self):
        if self.disk_file is not None:
            try:
                self.disk_file.close()
            finally:
                self.disk_file = None

    # ---------- display / keys ----------

    def bind_display(self, display: Display):
        display.root.bind("<KeyPress>", self._on_key_press)

    def _on_key_press(self, event):
        if event.keycode is not None:
            code = ord(event.char) if event.char else event.keycode
            self.key_buffer.append(code)

    # ---------- ports ----------

    def read_port(self, port: int) -> int:
        if port == 0:
            return self.key_buffer.popleft() if self.key_buffer else 0
        if port == 2:
            return self.cycles
        if port == 3:
            return len(self.key_buffer)
        if port == 7:
            return self.disk_status
        return 0

    def write_port(self, port: int, value: int):
        val = value & 0xFFFFFFFFFFFFFFFF
        if port == 1:
            if 0 <= val < 0x110000:
                ch = chr(val)
                if ch == "\r":
                    ch = "\n"
                elif ord(ch) < 32 and ch not in ("\n", "\t"):
                    return
                sys.stdout.write(ch)
                sys.stdout.flush()
                self.output_log.append(ch)
            else:
                text = str(val)
                sys.stdout.write(text)
                sys.stdout.flush()
                self.output_log.append(text)
        elif port == 4:
            self.disk_sector = int(val)
        elif port == 5:
            self.disk_buffer = int(val)
        elif port == 6:
            self._disk_command(int(val))

    # ---------- legacy sector I/O ----------

    def _disk_command(self, cmd: int):
        self.disk_status = 0
        if cmd == self.CMD_READ:
            self._disk_read()
        elif cmd == self.CMD_WRITE:
            self._disk_write()
        elif cmd == self.CMD_FLUSH:
            self._save_disk()
        else:
            self.disk_status = 1

    def _sector_valid(self) -> bool:
        return 0 <= self.disk_sector < self.num_sectors

    def _disk_read(self):
        if not self._sector_valid() or self.mem is None:
            self.disk_status = 1
            return
        base = self.disk_sector * self.sector_size
        for i in range(self.sector_size):
            self.mem.write(0xF000000000000000 + self.disk_buffer + 8 * i,
                           self.disk_data[base + i])

    def _disk_write(self):
        if not self._sector_valid() or self.mem is None:
            self.disk_status = 1
            return
        base = self.disk_sector * self.sector_size
        for i in range(self.sector_size):
            word = self.mem.read(0xF000000000000000 + self.disk_buffer + 8 * i)
            self.disk_data[base + i] = word & 0xFF
        self._save_disk()

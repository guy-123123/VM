# gpu.py
from collections import deque
from cpucore import CPUCore, MASK64, PC
from gpucore import GPUShaderCore, SHADER_PREFIX
from display import Display

GPU_ID_BIT = 1 << 63
GPU_CONTROLLER_ID = GPU_ID_BIT | 0
GPU_CTRL_PREFIX = 0x0100
LANE_SELECT_BIT = 1 << 63

FONT_3X5: dict[str, int] = {
    " ": 0b000_000_000_000_000, "0": 0b111_101_101_101_111,
    "1": 0b010_110_010_010_111, "2": 0b111_001_111_100_111,
    "3": 0b111_001_111_001_111, "4": 0b101_101_111_001_001,
    "5": 0b111_100_111_001_111, "6": 0b111_100_111_101_111,
    "7": 0b111_001_001_001_001, "8": 0b111_101_111_101_111,
    "9": 0b111_101_111_001_111, "A": 0b010_101_111_101_101,
    "B": 0b110_101_110_101_110, "C": 0b111_100_100_100_111,
    "D": 0b110_101_101_101_110, "E": 0b111_100_111_100_111,
    "F": 0b111_100_111_100_100, "G": 0b111_100_101_101_111,
    "H": 0b101_101_111_101_101, "I": 0b111_010_010_010_111,
    "J": 0b001_001_001_101_111, "K": 0b101_101_110_101_101,
    "L": 0b100_100_100_100_111, "M": 0b101_111_111_101_101,
    "N": 0b101_111_111_111_101, "O": 0b111_101_101_101_111,
    "P": 0b111_101_111_100_100, "Q": 0b111_101_101_111_001,
    "R": 0b111_101_110_101_101, "S": 0b111_100_111_001_111,
    "T": 0b111_010_010_010_010, "U": 0b101_101_101_101_111,
    "V": 0b101_101_101_101_010, "W": 0b101_101_111_111_101,
    "X": 0b101_101_010_101_101, "Y": 0b101_101_010_010_010,
    "Z": 0b111_001_010_100_111, ":": 0b000_010_000_010_000,
    "!": 0b010_010_010_000_010, "-": 0b000_000_111_000_000,
    "+": 0b000_010_111_010_000, ".": 0b000_000_000_000_010,
}


class GPUControllerCore(CPUCore):
    def __init__(self, mem, mailboxes, shaders, display=None, io=None):
        super().__init__(core_id=0, mem=mem, mailboxes=mailboxes, io=io)
        self.core_id = GPU_CONTROLLER_ID
        self.shaders = shaders
        self.display = display
        self.irq_vector = 0
        self.in_irq = False
        self.sleeping = True

        self.isa.update({
            GPU_CTRL_PREFIX | 0x00: self.sload,
            GPU_CTRL_PREFIX | 0x01: self.sread,
            GPU_CTRL_PREFIX | 0x02: self.sload_ram,
            GPU_CTRL_PREFIX | 0x03: self.sstore_ram,
            GPU_CTRL_PREFIX | 0x04: self.setpx,
            GPU_CTRL_PREFIX | 0x05: self.sdraw,
            GPU_CTRL_PREFIX | 0x06: self.dclear,
            GPU_CTRL_PREFIX | 0x07: self.dflush,
            GPU_CTRL_PREFIX | 0x08: self.dchar,
            GPU_CTRL_PREFIX | 0x09: self.dtext,
            GPU_CTRL_PREFIX | 0x0A: self.setirq,
            GPU_CTRL_PREFIX | 0x0B: self.iret,
        })

    def trigger_nmi(self, vector=None):
        self.sleeping = False
        self.in_irq = False
        super().trigger_nmi(vector)

    def check_irq(self):
        q = self.mailboxes.get(self.core_id)
        if not self.in_irq and not self.halted and q:
            self.in_irq = True
            self.sleeping = False
            self.regf[PC] = self.irq_vector & MASK64

    def step(self):
        self.check_irq()
        if self.sleeping or self.halted:
            return
        super().step()

    def sload(self, reg, values, c, imm, *_):
        if isinstance(values, int):
            values = [values]
        for lane, v in zip(self.shaders, values):
            lane.regf[reg & 3] = v & MASK64

    def sread(self, dst, lane_idx, shader_reg, imm, *_):
        self.regf[dst & 7] = self.shaders[lane_idx].regf[shader_reg & 3]

    def sload_ram(self, reg, addr, c, imm, *_):
        base = addr if imm else self.regf[addr & 7]
        for i, lane in enumerate(self.shaders):
            lane.regf[reg & 3] = self.mem.read(base + 8 * i) & MASK64

    def sstore_ram(self, reg, addr, c, imm, *_):
        base = addr if imm else self.regf[addr & 7]
        for i, lane in enumerate(self.shaders):
            self.mem.write(base + 8 * i, lane.regf[reg & 3])

    def setpx(self, x, y, col, immx, immy, immc, *_):
        if self.display:
            px = x if immx else self.regf[x & 7]
            py = y if immy else self.regf[y & 7]
            cc = col if immc else self.regf[col & 7]
            self.display.set_pixel(px, py, cc)

    def sdraw(self, xr, yr, cr, *_):
        if self.display:
            for lane in self.shaders:
                self.display.set_pixel(lane.regf[xr & 3], lane.regf[yr & 3], lane.regf[cr & 3])

    def dclear(self, color, b, c, imm, *_):
        if self.display:
            self.display.clear(color if imm else self.regf[color & 7])

    def dflush(self, *args):
        if self.display:
            self.display.refresh()

    def _blit_char(self, x, y, ch, color):
        glyph = FONT_3X5.get(ch.upper(), FONT_3X5[" "])
        for row in range(5):
            for col in range(3):
                bit = 14 - (row * 3 + col)
                if (glyph >> bit) & 1:
                    self.display.set_pixel(x + col, y + row, color)

    def dchar(self, x, y, ch, immx, immy, immch, *_):
        if not self.display: return
        px = x if immx else self.regf[x & 7]
        py = y if immy else self.regf[y & 7]
        cc = ch if immch else self.regf[ch & 7]
        color = self.regf[6] & 0xFFFFFF     # r6 = current text color
        self._blit_char(px, py, chr(cc & 0x7F), color)

    def dtext(self, x, y, text, color, from_ram):
        if not self.display:
            return
        if from_ram:
            chars = []
            addr = text
            while True:
                w = self.mem.read(addr)
                if w == 0:
                    break
                chars.append(chr(w & 0x7F))
                addr += 8
            s = "".join(chars)
        else:
            s = str(text)
        cx = x
        for ch in s:
            self._blit_char(cx, y, ch, color)
            cx += 4

    def setirq(self, vector, b, c, imm, *_):
        self.irq_vector = (vector if imm else self.regf[vector & 7]) & MASK64

    def iret(self, *args):
        self.in_irq = False
        self.sleeping = True


class GPU:
    def __init__(self, num_shaders=8, mem=None, mailboxes=None, display=None, io=None):
        self.mem = mem
        self.mailboxes = mailboxes if mailboxes is not None else {}
        self.mailboxes.setdefault(GPU_CONTROLLER_ID, deque())
        self.shaders = [GPUShaderCore(lane_index=i) for i in range(num_shaders)]
        self.controller = GPUControllerCore(self.mem, self.mailboxes, self.shaders, display, io)

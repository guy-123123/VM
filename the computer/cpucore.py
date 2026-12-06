# cpucore.py
from collections import deque

MASK64 = 0xFFFFFFFFFFFFFFFF
PC = 7
CPU_PREFIX = 0x0000
INSTR_BYTES = 40


class CPUCore:
    def __init__(self, core_id: int, mem, mailboxes=None, io=None):
        self.core_id = core_id
        self.mem = mem
        self.mailboxes = mailboxes if mailboxes is not None else {}
        self.io = io
        self.regf = [0, 0, 0, 0, 0, 0, 0, 0, [0, 0, 0]]
        self.halted = False
        self.nmi_vector = 0

        self.isa = {
            CPU_PREFIX | 0x00: self.mov,
            CPU_PREFIX | 0x01: self.Not,
            CPU_PREFIX | 0x02: self.And,
            CPU_PREFIX | 0x03: self.Or,
            CPU_PREFIX | 0x04: self.Xor,
            CPU_PREFIX | 0x05: self.add,
            CPU_PREFIX | 0x06: self.sub,
            CPU_PREFIX | 0x07: self.mul,
            CPU_PREFIX | 0x08: self.div,
            CPU_PREFIX | 0x09: self.mod,
            CPU_PREFIX | 0x0A: self.shl,
            CPU_PREFIX | 0x0B: self.shr,
            CPU_PREFIX | 0x0C: self.ashr,
            CPU_PREFIX | 0x0D: self.ror,
            CPU_PREFIX | 0x0E: self.rol,
            CPU_PREFIX | 0x0F: self.cmp,
            CPU_PREFIX | 0x10: self.beq,
            CPU_PREFIX | 0x11: self.load,
            CPU_PREFIX | 0x12: self.store,
            CPU_PREFIX | 0x13: self.pin,
            CPU_PREFIX | 0x14: self.pout,
            CPU_PREFIX | 0x15: self.msgs,
            CPU_PREFIX | 0x16: self.msgr,
            CPU_PREFIX | 0x17: self.nop,
            CPU_PREFIX | 0x18: self.die,
            CPU_PREFIX | 0x19: self.setnmi,
            CPU_PREFIX | 0x1A: self.jmp,
            CPU_PREFIX | 0x1B: self.bne,
            CPU_PREFIX | 0x1C: self.blt,
            CPU_PREFIX | 0x1D: self.bltu,
            CPU_PREFIX | 0x1E: self.bge,
            CPU_PREFIX | 0x1F: self.bgeu,
            CPU_PREFIX | 0x20: self.ble,
            CPU_PREFIX | 0x21: self.bleu,
            CPU_PREFIX | 0x22: self.bgt,
            CPU_PREFIX | 0x23: self.bgtu,
            CPU_PREFIX | 0x24: self.jal,
            CPU_PREFIX | 0x25: self.jr,
            CPU_PREFIX | 0x26: self.jalr,
        }

    def _signed64(self, v: int) -> int:
        return v - (1 << 64) if v & (1 << 63) else v

    def trigger_nmi(self, vector: int | None = None):
        self.halted = False
        if vector is not None:
            self.nmi_vector = vector & MASK64
        self.regf[PC] = self.nmi_vector & MASK64

    def step(self):
        if self.halted:
            return
        pc = self.regf[PC]
        w0 = self.mem.read(pc)
        w1 = self.mem.read((pc + 8) & MASK64)
        w2 = self.mem.read((pc + 16) & MASK64)
        w3 = self.mem.read((pc + 24) & MASK64)
        w4 = self.mem.read((pc + 32) & MASK64)
        self.regf[PC] = (pc + INSTR_BYTES) & MASK64

        fn = self.isa.get(w0 & MASK64)
        if fn is None:
            raise ValueError(f"Illegal opcode {hex(w0)} at {hex(pc)}")

        imm  = bool(w4 & 1)
        immb = bool(w4 & 2)
        immc = bool(w4 & 4)
        immv = bool(w4 & 8)
        imma = bool(w4 & 16)
        fn(w1, w2, w3, imm, immb, immc, immv, imma)

    def mov(self, a, b, c, imm, *_):
        self.regf[b & 7] = (a if imm else self.regf[a & 7]) & MASK64

    def Not(self, a, b, c, imm, *_):
        self.regf[b & 7] = ~(a if imm else self.regf[a & 7]) & MASK64

    def And(self, a, b, c, imm, *_):
        vc = c if imm else self.regf[c & 7]
        self.regf[a & 7] = (self.regf[b & 7] & vc) & MASK64

    def Or(self, a, b, c, imm, *_):
        vc = c if imm else self.regf[c & 7]
        self.regf[a & 7] = (self.regf[b & 7] | vc) & MASK64

    def Xor(self, a, b, c, imm, *_):
        vc = c if imm else self.regf[c & 7]
        self.regf[a & 7] = (self.regf[b & 7] ^ vc) & MASK64

    def add(self, a, b, c, imm, *_):
        vc = c if imm else self.regf[c & 7]
        self.regf[a & 7] = (self.regf[b & 7] + vc) & MASK64

    def sub(self, a, b, c, imm, immb, immc, *_):
        vb = b if immb else self.regf[b & 7]
        vc = c if immc else self.regf[c & 7]
        self.regf[a & 7] = (vb - vc) & MASK64

    def mul(self, a, b, c, imm, *_):
        vc = c if imm else self.regf[c & 7]
        self.regf[a & 7] = (self.regf[b & 7] * vc) & MASK64

    def div(self, a, b, c, imm, immb, immc, *_):
        try:
            vb = b if immb else self.regf[b & 7]
            vc = c if immc else self.regf[c & 7]
            self.regf[a & 7] = (vb // vc) & MASK64
        except ZeroDivisionError:
            self.regf[a & 7] = MASK64

    def mod(self, a, b, c, imm, immb, immc, *_):
        vb = b if immb else self.regf[b & 7]
        vc = c if immc else self.regf[c & 7]
        try:
            self.regf[a & 7] = (vb % vc) & MASK64
        except ZeroDivisionError:
            self.regf[a & 7] = vb & MASK64

    def shl(self, a, b, c, imm, immb, immc, *_):
        vb = (b if immb else self.regf[b & 7]) & MASK64
        sh = (c if immc else self.regf[c & 7]) & 63
        self.regf[a & 7] = (vb << sh) & MASK64

    def shr(self, a, b, c, imm, immb, immc, *_):
        vb = (b if immb else self.regf[b & 7]) & MASK64
        sh = (c if immc else self.regf[c & 7]) & 63
        self.regf[a & 7] = (vb >> sh) & MASK64

    def ashr(self, a, b, c, imm, immb, immc, *_):
        vb = self._signed64((b if immb else self.regf[b & 7]) & MASK64)
        sh = (c if immc else self.regf[c & 7]) & 63
        self.regf[a & 7] = (vb >> sh) & MASK64

    def ror(self, a, b, c, imm, immb, immc, *_):
        vb = (b if immb else self.regf[b & 7]) & MASK64
        sh = (c if immc else self.regf[c & 7]) & 63
        self.regf[a & 7] = ((vb >> sh) | (vb << (64 - sh))) & MASK64

    def rol(self, a, b, c, imm, immb, immc, *_):
        vb = (b if immb else self.regf[b & 7]) & MASK64
        sh = (c if immc else self.regf[c & 7]) & 63
        self.regf[a & 7] = ((vb << sh) | (vb >> (64 - sh))) & MASK64

    def cmp(self, a, b, c, imm, immb, *_):
        va = (a if imm else self.regf[a & 7]) & MASK64
        vb = (b if immb else self.regf[b & 7]) & MASK64
        self.regf[8][0] = 1 if va == vb else 0
        self.regf[8][1] = 1 if va < vb else 0
        self.regf[8][2] = 1 if self._signed64(va) < self._signed64(vb) else 0

    def _branch(self, cond, offset):
        if cond:
            self.regf[PC] = (self.regf[PC] + self._signed64(offset)) & MASK64

    def beq(self, offset, *_):
        self._branch(self.regf[8][0] == 1, offset)

    def bne(self, offset, *_):
        self._branch(self.regf[8][0] == 0, offset)

    def blt(self, offset, *_):
        self._branch(self.regf[8][2] == 1, offset)

    def bltu(self, offset, *_):
        self._branch(self.regf[8][1] == 1, offset)

    def bge(self, offset, *_):
        self._branch(self.regf[8][2] == 0, offset)

    def bgeu(self, offset, *_):
        self._branch(self.regf[8][1] == 0, offset)

    def ble(self, offset, *_):
        self._branch(self.regf[8][2] == 1 or self.regf[8][0] == 1, offset)

    def bleu(self, offset, *_):
        self._branch(self.regf[8][1] == 1 or self.regf[8][0] == 1, offset)

    def bgt(self, offset, *_):
        self._branch(self.regf[8][2] == 0 and self.regf[8][0] == 0, offset)

    def bgtu(self, offset, *_):
        self._branch(self.regf[8][1] == 0 and self.regf[8][0] == 0, offset)

    def jmp(self, offset, *_):
        self.regf[PC] = (self.regf[PC] + self._signed64(offset)) & MASK64

    def jal(self, link, offset, *_):
        self.regf[link & 7] = self.regf[PC]
        self.regf[PC] = (self.regf[PC] + self._signed64(offset)) & MASK64

    def jr(self, target, b, c, imm, *_):
        self.regf[PC] = (target if imm else self.regf[target & 7]) & MASK64

    def jalr(self, link, target, c, imm, *_):
        self.regf[link & 7] = self.regf[PC]
        self.regf[PC] = (target if imm else self.regf[target & 7]) & MASK64

    def load(self, dst, addr, c, imm, immb, immc, immv, imma):
        a = addr if imma else self.regf[addr & 7]
        self.regf[dst & 7] = self.mem.read(a) & MASK64

    def store(self, src, addr, c, imm, immb, immc, immv, imma):
        v = src if immv else self.regf[src & 7]
        a = addr if imma else self.regf[addr & 7]
        self.mem.write(a, v & MASK64)

    def pin(self, dst, port, c, imm, *_):
        p = port if imm else self.regf[port & 7]
        if self.io:
            self.regf[dst & 7] = self.io.read_port(p) & MASK64

    def pout(self, port, src, c, imm, immb, immc, immv, imma):
        p = port if imm else self.regf[port & 7]
        v = self.regf[src & 7]
        if self.io:
            self.io.write_port(p, v & MASK64)

    def msgs(self, tocore, msg, c, imm, *_):
        payload = (msg if imm else self.regf[msg & 7]) & MASK64
        self.mailboxes.setdefault(tocore, deque()).append((self.core_id, payload))

    def msgr(self, dst, b, c, imm, *_):
        q = self.mailboxes.get(self.core_id)
        if q:
            _, payload = q.popleft()
            self.regf[dst & 7] = payload & MASK64
        else:
            self.regf[PC] = (self.regf[PC] - INSTR_BYTES) & MASK64

    def nop(self, *args):
        pass

    def die(self, *args):
        self.halted = True

    def setnmi(self, vector, b, c, imm, *_):
        self.nmi_vector = (vector if imm else self.regf[vector & 7]) & MASK64

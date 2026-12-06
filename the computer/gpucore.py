# gpucore.py
MASK64 = 0xFFFFFFFFFFFFFFFF
SHADER_PREFIX = 0x0200


class GPUShaderCore:
    def __init__(self, lane_index: int, num_regs: int = 4):
        self.lane_index = lane_index
        self.regf = [0] * num_regs
        self.regf[0] = lane_index & MASK64
        self.isa = {
            SHADER_PREFIX | 0x00: self.mov,
            SHADER_PREFIX | 0x01: self.Not,
            SHADER_PREFIX | 0x02: self.And,
            SHADER_PREFIX | 0x03: self.Or,
            SHADER_PREFIX | 0x04: self.Xor,
            SHADER_PREFIX | 0x05: self.add,
            SHADER_PREFIX | 0x06: self.sub,
        }

    def mov(self, a, b, c, imm, *_):
        self.regf[b & 3] = (a if imm else self.regf[a & 3]) & MASK64

    def Not(self, a, b, c, imm, *_):
        self.regf[b & 3] = ~(a if imm else self.regf[a & 3]) & MASK64

    def And(self, a, b, c, imm, *_):
        vc = c if imm else self.regf[c & 3]
        self.regf[a & 3] = (self.regf[b & 3] & vc) & MASK64

    def Or(self, a, b, c, imm, *_):
        vc = c if imm else self.regf[c & 3]
        self.regf[a & 3] = (self.regf[b & 3] | vc) & MASK64

    def Xor(self, a, b, c, imm, *_):
        vc = c if imm else self.regf[c & 3]
        self.regf[a & 3] = (self.regf[b & 3] ^ vc) & MASK64

    def add(self, a, b, c, imm, *_):
        vc = c if imm else self.regf[c & 3]
        self.regf[a & 3] = (self.regf[b & 3] + vc) & MASK64

    def sub(self, a, b, c, imm, immb, immc, *_):
        vb = b if immb else self.regf[b & 3]
        vc = c if immc else self.regf[c & 3]
        self.regf[a & 3] = (vb - vc) & MASK64

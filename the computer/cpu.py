# cpu.py
from collections import deque
from cpucore import CPUCore


class CPU:
    def __init__(self, num_cores: int = 2, mem=None, mailboxes=None, io=None):
        self.mem = mem
        self.mailboxes = mailboxes if mailboxes is not None else {}
        self.cores: list[CPUCore] = []
        for i in range(num_cores):
            self.mailboxes.setdefault(i, deque())
            self.cores.append(CPUCore(i, mem=mem, mailboxes=self.mailboxes, io=io))

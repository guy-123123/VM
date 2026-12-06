# motherboard.py
from collections import deque
from cpucore import PC
from cpu import CPU
from gpu import GPU, GPU_CONTROLLER_ID
from display import Display
from sysio import IOController
from memory import Memory, core_base


class Motherboard:
    def __init__(
        self,
        num_cpu_cores: int = 2,
        num_gpu_shaders: int = 8,
        display_width: int = 480,
        display_height: int = 180,
        display_scale: int = 3,
    ):
        self.msg_bus: dict[int, deque] = {}
        self.display = Display(width=display_width, height=display_height, scale=display_scale)
        self.mem = Memory()
        self.io = IOController(display=self.display, mem=self.mem)
        self.mem.io = self.io

        self.cpu = CPU(
            num_cores=num_cpu_cores,
            mem=self.mem,
            mailboxes=self.msg_bus,
            io=self.io,
        )
        self.gpu = GPU(
            num_shaders=num_gpu_shaders,
            mem=self.mem,
            mailboxes=self.msg_bus,
            display=self.display,
            io=self.io,
        )

        self.core_map = {
            **{core.core_id: core for core in self.cpu.cores},
            GPU_CONTROLLER_ID: self.gpu.controller,
        }
        self.entry = 0

    def reset(self):
        self.mem.clear_ram()
        for q in self.msg_bus.values():
            q.clear()
        for core in self.cpu.cores:
            core.regf = [0, 0, 0, 0, 0, 0, 0, 0, [0, 0, 0]]
            core.halted = False
            core.nmi_vector = 0

        ctrl = self.gpu.controller
        ctrl.regf = [0, 0, 0, 0, 0, 0, 0, 0, [0, 0, 0]]
        ctrl.halted = False
        ctrl.in_irq = False
        ctrl.sleeping = True
        ctrl.irq_vector = 0
        ctrl.nmi_vector = 0

    def load_image(self, entry: int, image: dict[int, int]):
        self.mem.load_image(image)
        self.entry = entry

    def send_nmi(self, core_id: int, vector: int | None = None):
        target = self.core_map.get(core_id)
        if target is None:
            raise ValueError(f"Unknown core ID {hex(core_id)}")
        target.trigger_nmi(vector)

    def run(self, max_cycles: int = 100_000_000):
        for core in self.cpu.cores:
            core.regf[PC] = core_base(core.core_id, GPU_CONTROLLER_ID) & 0xFFFFFFFFFFFFFFFF
            core.halted = False

        ctrl = self.gpu.controller
        ctrl.regf[PC] = core_base(GPU_CONTROLLER_ID, GPU_CONTROLLER_ID) & 0xFFFFFFFFFFFFFFFF
        ctrl.halted = False
        ctrl.in_irq = False
        ctrl.sleeping = True
        ctrl.irq_vector = core_base(GPU_CONTROLLER_ID, GPU_CONTROLLER_ID) & 0xFFFFFFFFFFFFFFFF

        for cycle in range(max_cycles):
            self.io.cycles = cycle
            if all(c.halted for c in self.cpu.cores) and \
               (self.gpu.controller.sleeping or self.gpu.controller.halted):
                return cycle
            for c in self.cpu.cores:
                if not c.halted:
                    c.step()
            self.gpu.controller.step()
            if cycle % 30 == 0:
                try:
                    self.display.refresh()
                except Exception:
                    pass
        return max_cycles

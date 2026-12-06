# main.py
import threading
from motherboard import Motherboard
from bootelf import load


class PCCase:
    def __init__(self, model_name="TOKI-64 WORKSTATION",
                 num_cpu_cores=2, num_gpu_shaders=8):
        self.model_name = model_name
        self.powered_on = False
        self.mobo = Motherboard(
            num_cpu_cores=num_cpu_cores,
            num_gpu_shaders=num_gpu_shaders,
            display_width=480,
            display_height=180,
            display_scale=3,
        )
        self.mobo.display.root.title(f"{model_name} — Virtual Display")

    def power_on(self):
        print(f"[{self.model_name}] Power ON")
        self.powered_on = True

    def _cpu_thread(self, max_cycles):
        try:
            cycles = self.mobo.run(max_cycles=max_cycles)
            print(f"\n[{self.model_name}] Halted after {cycles} cycles")
        except Exception as e:
            print(f"\n[{self.model_name}] CPU thread crashed: {e!r}")

    def load_and_run(self, entry, image, max_cycles=100_000_000):
        if not self.powered_on:
            raise RuntimeError("Cannot run while PC is off")
        self.mobo.reset()
        self.mobo.load_image(entry, image)

        t = threading.Thread(
            target=self._cpu_thread,
            args=(max_cycles,),
            daemon=True,
        )
        t.start()
        self.mobo.display.mainloop()


if __name__ == "__main__":
    pc = PCCase(model_name="SINA-64 RIG")
    pc.power_on()
    entry, image = load("boot.elf")
    print(f"[{pc.model_name}] Loaded boot.elf entry={hex(entry)} words={len(image)}")
    pc.load_and_run(entry, image)

# tools/build.py
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.assembler import assemble_file
from bootelf import dump


def main(argv):
    if len(argv) < 3:
        print("usage: python -m tools.build <input.asm> <output.elf>")
        return 1
    src, dst = argv[1], argv[2]
    if not os.path.exists(src):
        print(f"[build] error: source file not found: {src}")
        return 1
    entry, image = assemble_file(src)
    dump(dst, entry, image)
    size = os.path.getsize(dst)
    print(f"[build] {src} -> {dst}  entry={hex(entry)}  words={len(image)}  bytes={size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

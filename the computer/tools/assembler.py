# tools/assembler.py
"""
TOKI-64 assembler — emits a memory image.
assemble_image(source) -> (entry, {addr: word})
"""

import re

CPU_PREFIX = 0x0000
GPU_CTRL_PREFIX = 0x0100
SHADER_PREFIX = 0x0200
GPU_CONTROLLER_ID = 1 << 63
LANE_SELECT_BIT = 1 << 63
MASK64 = 0xFFFFFFFFFFFFFFFF
INSTR_BYTES = 40

CORE_SELECT_SHIFT = 56
GPU_SELECT = 0x10


def _core_base(core: int) -> int:
    if core == GPU_CONTROLLER_ID:
        return (GPU_SELECT << CORE_SELECT_SHIFT) & MASK64
    return (core << CORE_SELECT_SHIFT) & MASK64


CPU_OPS = {
    "mov":  (CPU_PREFIX | 0x00, "single"),
    "not":  (CPU_PREFIX | 0x01, "single"),
    "and":  (CPU_PREFIX | 0x02, "single"),
    "or":   (CPU_PREFIX | 0x03, "single"),
    "xor":  (CPU_PREFIX | 0x04, "single"),
    "add":  (CPU_PREFIX | 0x05, "single"),
    "sub":  (CPU_PREFIX | 0x06, "bc"),
    "mul":  (CPU_PREFIX | 0x07, "single"),
    "div":  (CPU_PREFIX | 0x08, "bc"),
    "mod":  (CPU_PREFIX | 0x09, "bc"),
    "shl":  (CPU_PREFIX | 0x0A, "bc"),
    "shr":  (CPU_PREFIX | 0x0B, "bc"),
    "ashr": (CPU_PREFIX | 0x0C, "bc"),
    "ror":  (CPU_PREFIX | 0x0D, "bc"),
    "rol":  (CPU_PREFIX | 0x0E, "bc"),
    "cmp":  (CPU_PREFIX | 0x0F, "ab"),
    "beq":  (CPU_PREFIX | 0x10, "rel"),
    "load": (CPU_PREFIX | 0x11, "load"),
    "store":(CPU_PREFIX | 0x12, "store"),
    "pin":  (CPU_PREFIX | 0x13, "single"),
    "pout": (CPU_PREFIX | 0x14, "pout"),
    "msgs": (CPU_PREFIX | 0x15, "single"),
    "msgr": (CPU_PREFIX | 0x16, "onearg"),
    "nop":  (CPU_PREFIX | 0x17, "none"),
    "die":  (CPU_PREFIX | 0x18, "none"),
    "setnmi": (CPU_PREFIX | 0x19, "single"),
    "jmp":  (CPU_PREFIX | 0x1A, "rel"),
    "bne":  (CPU_PREFIX | 0x1B, "rel"),
    "blt":  (CPU_PREFIX | 0x1C, "rel"),
    "bltu": (CPU_PREFIX | 0x1D, "rel"),
    "bge":  (CPU_PREFIX | 0x1E, "rel"),
    "bgeu": (CPU_PREFIX | 0x1F, "rel"),
    "ble":  (CPU_PREFIX | 0x20, "rel"),
    "bleu": (CPU_PREFIX | 0x21, "rel"),
    "bgt":  (CPU_PREFIX | 0x22, "rel"),
    "bgtu": (CPU_PREFIX | 0x23, "rel"),
    "jal":  (CPU_PREFIX | 0x24, "jal"),
    "jr":   (CPU_PREFIX | 0x25, "jr"),
    "jalr": (CPU_PREFIX | 0x26, "jalr"),
}

GPU_OPS = {
    "sload":      (GPU_CTRL_PREFIX | 0x00, "shader_vals"),
    "sread":      (GPU_CTRL_PREFIX | 0x01, "3regs"),
    "sload_ram":  (GPU_CTRL_PREFIX | 0x02, "load"),
    "sstore_ram": (GPU_CTRL_PREFIX | 0x03, "load"),
    "setpx":      (GPU_CTRL_PREFIX | 0x04, "px"),
    "sdraw":      (GPU_CTRL_PREFIX | 0x05, "3regs"),
    "dclear":     (GPU_CTRL_PREFIX | 0x06, "color"),
    "dflush":     (GPU_CTRL_PREFIX | 0x07, "none"),
    "dchar":      (GPU_CTRL_PREFIX | 0x08, "dchar"),
    "dtext":      (GPU_CTRL_PREFIX | 0x09, "dtext"),
    "setirq":     (GPU_CTRL_PREFIX | 0x0A, "single"),
    "iret":       (GPU_CTRL_PREFIX | 0x0B, "none"),
}

SHADER_OPS = {
    "sh.mov": (SHADER_PREFIX | 0x00, "single"),
    "sh.not": (SHADER_PREFIX | 0x01, "single"),
    "sh.and": (SHADER_PREFIX | 0x02, "single"),
    "sh.or":  (SHADER_PREFIX | 0x03, "single"),
    "sh.xor": (SHADER_PREFIX | 0x04, "single"),
    "sh.add": (SHADER_PREFIX | 0x05, "single"),
    "sh.sub": (SHADER_PREFIX | 0x06, "bc"),
}


def _strip_comment(line: str) -> str:
    out = []
    in_q = False
    esc = False
    for ch in line:
        if esc:
            out.append(ch)
            esc = False
            continue
        if ch == "\\" and in_q:
            out.append(ch)
            esc = True
            continue
        if ch == '"':
            in_q = not in_q
            out.append(ch)
            continue
        if not in_q and ch in (";", "#"):
            break
        out.append(ch)
    return "".join(out).rstrip()


def _split_operands(s: str) -> list[str]:
    parts, buf, depth, in_q = [], "", 0, False
    esc = False
    for ch in s:
        if esc:
            buf += ch
            esc = False
            continue
        if ch == "\\" and in_q:
            buf += ch
            esc = True
            continue
        if ch == '"':
            in_q = not in_q
            buf += ch
            continue
        if not in_q:
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append(buf.strip())
                buf = ""
                continue
        buf += ch
    if buf.strip():
        parts.append(buf.strip())
    return parts


def _parse_int(tok: str, symbols: dict[str, int], core: int) -> int:
    tok = tok.strip()
    if not tok:
        raise ValueError("empty operand")
    if len(tok) == 3 and tok[0] == "'" and tok[2] == "'":
        return ord(tok[1])
    if tok in symbols:
        return symbols[tok]
    try:
        if tok.lower().startswith("0x"):
            return int(tok, 16)
        if tok.lower().startswith("0b"):
            return int(tok, 2)
        return int(tok, 10)
    except ValueError:
        raise ValueError(f"unknown operand / label: {tok!r}")


def _parse_string(tok: str) -> str:
    tok = tok.strip()
    if not (tok.startswith('"') and tok.endswith('"')):
        raise ValueError(f"expected string literal, got {tok!r}")
    return tok[1:-1].encode().decode("unicode_escape")


def assemble_file(path: str) -> tuple[int, dict[int, int]]:
    with open(path, "r", encoding="utf-8-sig") as f:
        return assemble_image(f.read())


# ---------------------------------------------------------------------------
# Sizing helpers — used by pass 1 so labels after data pseudo-ops are correct.
# ---------------------------------------------------------------------------

_STRING_PSEUDO = {"asciz"}


def _item_size_words(item, core, symbols) -> int:
    """Number of 8-byte words this raw item emits. Used in pass 1."""
    if isinstance(item, tuple):
        return 0
    text = item
    parts = text.split(None, 1)
    mnem = parts[0].lower()
    operands = _split_operands(parts[1]) if len(parts) > 1 else []

    if mnem in ("db", "dw", "dq"):
        return max(1, len(operands))
    if mnem == "asciz":
        try:
            s = _parse_string(operands[0])
        except Exception:
            return 1
        return len(s) + 1
    if mnem == "dtext":
        # dtext x, y, "STR", color  -> emits the string inline + a 5-word insn
        if len(operands) >= 3 and operands[2].strip().startswith('"'):
            try:
                s = _parse_string(operands[2])
            except Exception:
                s = ""
            return len(s) + 1 + 5
        return 5
    return 5  # every normal instruction is 5 words


def assemble_image(source: str) -> tuple[int, dict[int, int]]:
    raw_lines: list[tuple[int, str | tuple, int]] = []
    core = 0
    equates: dict[str, int] = {}

    for ln, raw in enumerate(source.splitlines(), 1):
        text = _strip_comment(raw).strip()
        if not text:
            continue
        if text.lower().startswith(".equ"):
            rest = text[4:].strip()
            parts = rest.split(",", 1)
            if len(parts) != 2:
                raise ValueError(f"line {ln}: .equ needs NAME, VALUE")
            equates[parts[0].strip()] = _parse_int(parts[1].strip(), equates, 0)
            continue
        m = re.match(r"^(cpu(\d+)|gpu|core\s+(.+?))\s*:\s*$", text, re.IGNORECASE)
        if m:
            if m.group(1).lower() == "gpu":
                core = GPU_CONTROLLER_ID
            elif m.group(2) is not None:
                core = int(m.group(2))
            else:
                core = _parse_int(m.group(3), equates, core)
            continue
        m = re.match(r"^([A-Za-z_.][\w.]*)\s*:\s*$", text)
        if m:
            raw_lines.append((ln, ("__label__", m.group(1)), core))
            continue
        raw_lines.append((ln, text, core))

    # ---- pass 1: symbols, with real per-item sizes ----
    symbols: dict[str, int] = dict(equates)
    pc_by_core: dict[int, int] = {}
    for ln, item, c in raw_lines:
        if isinstance(item, tuple):
            name = item[1]
            if name in symbols:
                raise ValueError(f"line {ln}: duplicate label {name!r}")
            symbols[name] = pc_by_core.get(c, _core_base(c))
            continue
        base = pc_by_core.get(c, _core_base(c))
        pc_by_core[c] = base + _item_size_words(item, c, symbols) * 8

    # ---- pass 2: emit ----
    image: dict[int, int] = {}
    pc_by_core = {}
    entry = None
    for ln, item, c in raw_lines:
        if isinstance(item, tuple):
            continue
        base = pc_by_core.get(c, _core_base(c))
        if entry is None and c == 0:
            entry = base
        try:
            emitted = _emit(item, c, symbols, base)
        except Exception as e:
            raise ValueError(f"line {ln}: {e}") from e
        image.update(emitted)
        pc_by_core[c] = base + len(emitted) * 8

    if entry is None:
        entry = _core_base(0)
    return entry, image


def _emit(text: str, core: int, symbols: dict[str, int], pc: int) -> dict[int, int]:
    parts = text.split(None, 1)
    mnem = parts[0].lower()
    operands = _split_operands(parts[1]) if len(parts) > 1 else []

    if mnem == "call":
        target = _parse_int(operands[0].strip(), symbols, core)
        return _pack(core, CPU_PREFIX | 0x24, [6, target - (pc + INSTR_BYTES), 0],
                     {"imm": True}, pc)
    if mnem == "ret":
        return _pack(core, CPU_PREFIX | 0x25, [6, 0, 0], {}, pc)
    if mnem in ("db", "dw", "dq"):
        out = {}
        for i, t in enumerate(operands):
            out[pc + i * 8] = _parse_int(t, symbols, core) & MASK64
        return out
    if mnem == "asciz":
        s = _parse_string(operands[0])
        out = {}
        for i, ch in enumerate(s):
            out[pc + i * 8] = ord(ch) & MASK64
        out[pc + len(s) * 8] = 0
        return out

    lane = None
    if mnem.startswith("sh[") and "]." in mnem:
        close = mnem.index("]")
        lane = int(mnem[3:close])
        mnem = "sh." + mnem[close + 2:]

    if mnem in SHADER_OPS:
        opcode, layout = SHADER_OPS[mnem]
        op_word = opcode
        if lane is not None:
            op_word |= LANE_SELECT_BIT | ((lane & 0xFFFF) << 16)
        args, flags = _build(layout, operands, symbols, core, pc)
        return _pack(GPU_CONTROLLER_ID, op_word, args, flags, pc)
    if mnem in GPU_OPS:
        opcode, layout = GPU_OPS[mnem]
        if layout == "dtext" and len(operands) >= 3 and operands[2].strip().startswith('"'):
            return _emit_dtext_literal(opcode, operands, symbols, core, pc)
        args, flags = _build_gpu(layout, operands, symbols, core)
        return _pack(GPU_CONTROLLER_ID, opcode, args, flags, pc)
    if mnem in CPU_OPS:
        opcode, layout = CPU_OPS[mnem]
        args, flags = _build(layout, operands, symbols, core, pc)
        return _pack(core, opcode, args, flags, pc)
    raise ValueError(f"unknown mnemonic {mnem!r}")


def _emit_dtext_literal(opcode, operands, symbols, core, pc) -> dict[int, int]:
    """dtext x, y, "STRING", [color]  -> inline string words + a 5-word insn."""
    x = _parse_int(operands[0].strip(), symbols, core)
    y = _parse_int(operands[1].strip(), symbols, core)
    s = _parse_string(operands[2])
    color = _parse_int(operands[3].strip(), symbols, core) if len(operands) > 3 else 0xFFFFFF

    str_addr = pc
    out: dict[int, int] = {}
    for i, ch in enumerate(s):
        out[str_addr + i * 8] = ord(ch) & MASK64
    out[str_addr + len(s) * 8] = 0

    insn_pc = str_addr + (len(s) + 1) * 8
    insn = _pack(GPU_CONTROLLER_ID, opcode, [x, y, str_addr, color, 1],
                 {"from_ram": True}, insn_pc)
    out.update(insn)
    return out


def _pack(core: int, opcode: int, args: list, flags: dict, pc: int) -> dict[int, int]:
    while len(args) < 3:
        args.append(0)
    w = 0
    if flags.get("imm") or flags.get("immx"):   w |= 1
    if flags.get("immb") or flags.get("immy"):  w |= 2
    if flags.get("immc") or flags.get("immch"): w |= 4
    if flags.get("immv"):  w |= 8
    if flags.get("imma") or flags.get("immaddr"): w |= 16
    if flags.get("from_ram"): w |= 2  # alias onto immb for dtext's from_ram slot
    return {
        pc + 0:  opcode & MASK64,
        pc + 8:  args[0] & MASK64,
        pc + 16: args[1] & MASK64,
        pc + 24: args[2] & MASK64,
        pc + 32: w & MASK64,
    }


_IMM_FLAG_NAMES = {
    "imm", "immb", "immc", "immv", "imma",
    "immport", "immval", "immx", "immy", "immch",
    "immaddr", "from_ram",
}


def _split_flag_tokens(ops):
    imm_flags = set()
    clean = []
    for o in ops:
        ol = o.strip().lower()
        if ol in _IMM_FLAG_NAMES:
            imm_flags.add(ol)
        else:
            clean.append(o)
    return clean, imm_flags


def _looks_like_reg(tok: str) -> bool:
    tl = tok.strip().lower()
    return len(tl) > 1 and tl[0] == "r" and tl[1:].isdigit()


def _build(layout, ops, symbols, core, pc=0, allow_reg=True):
    ops, imm_flags = _split_flag_tokens(ops)

    def is_imm(f):
        return "imm" in imm_flags or f in imm_flags

    def val(tok, as_reg=False):
        tok = tok.strip()
        if as_reg and _looks_like_reg(tok):
            return int(tok.strip().lower()[1:])
        return _parse_int(tok, symbols, core)

    def auto_imm3(args, base_flag):
        """For 3-operand ALU forms: if the 3rd operand isn't a reg, mark immediate."""
        if len(args) >= 3 and not _looks_like_reg(str(args[2])):
            imm_flags.add(base_flag)

    if layout == "none":
        return [], {}
    if layout == "onearg":
        return [val(ops[0], True)], {}
    if layout == "single":
        # every operand may be a register name; regs parse as indices,
        # non-regs fall through to _parse_int (numbers, labels, 'c')
        args = [val(o, as_reg=True) for o in ops[:3]]
        # add/and/or/xor/mul decode `imm` on the *third* operand (c).
        # If c isn't a register token, mark it immediate.
        if len(ops) >= 3 and not _looks_like_reg(ops[2]):
            imm_flags.add("imm")
        return args, {"imm": "imm" in imm_flags}
    if layout == "bc":
        a = val(ops[0], True)
        b = val(ops[1], allow_reg)
        c_raw = ops[2] if len(ops) > 2 else "0"
        c = val(c_raw, allow_reg)
        if not _looks_like_reg(c_raw):
            imm_flags.add("immc")
        if len(ops) > 1 and not _looks_like_reg(ops[1]):
            imm_flags.add("immb")
        return [a, b, c], {"immb": is_imm("immb"), "immc": is_imm("immc")}
    if layout == "ab":
        # cmp: decode reads `imm` for operand a and `immb` for operand b.
        a_raw = ops[0]
        b_raw = ops[1] if len(ops) > 1 else "0"
        a = val(a_raw, allow_reg)
        b = val(b_raw, allow_reg)
        if not _looks_like_reg(a_raw):
            imm_flags.add("imm")
        if not _looks_like_reg(b_raw):
            imm_flags.add("immb")
        return [a, b], {"imm": is_imm("imm"), "immb": is_imm("immb")}
    if layout == "load":
        # load dst, addr[, imma]  — dst is always a reg index
        dst = val(ops[0], True)
        addr_raw = ops[1]
        addr = val(addr_raw, allow_reg)
        if not _looks_like_reg(addr_raw):
            imm_flags.add("imma")
        return [dst, addr], {"imma": is_imm("imma")}
    if layout == "store":
        # store src, addr[, immv][, imma]
        src_raw = ops[0]
        addr_raw = ops[1]
        src = val(src_raw, allow_reg)
        addr = val(addr_raw, allow_reg)
        if not _looks_like_reg(src_raw):
            imm_flags.add("immv")
        if not _looks_like_reg(addr_raw):
            imm_flags.add("imma")
        return [src, addr], {"immv": is_imm("immv"), "imma": is_imm("imma")}
    if layout == "pout":
        port_raw = ops[0]
        src_raw = ops[1] if len(ops) > 1 else "0"
        port = val(port_raw, allow_reg)
        src = val(src_raw, allow_reg)
        if not _looks_like_reg(port_raw):
            imm_flags.add("imm")
        if not _looks_like_reg(src_raw):
            imm_flags.add("immv")
        return [port, src], {"imm": is_imm("imm"), "immv": is_imm("immv")}
    if layout == "rel":
        tok = ops[0].strip()
        if _looks_like_reg(tok):
            raise ValueError(f"conditional branch needs a label, got register {tok!r}")
        return [_parse_int(tok, symbols, core) - (pc + INSTR_BYTES)], {"imm": True}
    if layout == "jr":
        tok = ops[0].strip()
        if _looks_like_reg(tok):
            return [int(tok[1:])], {}
        return [_parse_int(tok, symbols, core)], {"imm": True}
    if layout == "jal":
        # jal rLink, label     -> relative offset (imm)
        # jal rLink, reg       -> register-indirect via jalr semantics
        link = val(ops[0], True)
        tok = ops[1].strip()
        if _looks_like_reg(tok):
            return [link, int(tok[1:])], {"immb": True}
        return [link, _parse_int(tok, symbols, core) - (pc + INSTR_BYTES)], {"imm": True}
    if layout == "jalr":
        link = val(ops[0], True)
        tok = ops[1].strip()
        if _looks_like_reg(tok):
            return [link, int(tok[1:])], {}
        return [link, _parse_int(tok, symbols, core)], {"imm": True}
    raise ValueError(f"unhandled layout {layout!r}")


def _build_gpu(layout, ops, symbols, core):
    ops, imm_flags = _split_flag_tokens(ops)

    def val(tok, as_reg=False):
        tok = tok.strip()
        if as_reg and _looks_like_reg(tok):
            return int(tok.strip().lower()[1:])
        return _parse_int(tok, symbols, core)

    def is_imm(f):
        return "imm" in imm_flags or f in imm_flags

    if layout == "none":
        return [], {}
    if layout == "shader_vals":
        reg = val(ops[0], True)
        values = [_parse_int(o, symbols, core) for o in ops[1:]]
        return [reg, values[0] if values else 0], {}
    if layout == "3regs":
        return [val(ops[0], True), val(ops[1], True), val(ops[2], True)], {}
    if layout == "load":
        dst = val(ops[0], True)
        addr_raw = ops[1]
        addr = val(addr_raw, True)
        if not _looks_like_reg(addr_raw):
            imm_flags.add("imma")
        return [dst, addr], {"imma": is_imm("imma")}
    if layout == "px":
        x_raw, y_raw, c_raw = ops[0], ops[1], ops[2]
        x, y, c = val(x_raw), val(y_raw), val(c_raw)
        if not _looks_like_reg(x_raw):
            imm_flags.add("immx")
        if not _looks_like_reg(y_raw):
            imm_flags.add("immy")
        if not _looks_like_reg(c_raw):
            imm_flags.add("immc")
        return [x, y, c], {
            "immx": is_imm("immx"), "immy": is_imm("immy"), "immc": is_imm("immc")}
    if layout == "color":
        return [val(ops[0])], {"imm": "imm" in imm_flags}
    if layout == "dchar":
        x_raw, y_raw, ch_raw = ops[0], ops[1], ops[2]
        x, y, ch = val(x_raw, True), val(y_raw, True), val(ch_raw, True)
        if not _looks_like_reg(x_raw):
            imm_flags.add("immx")
        if not _looks_like_reg(y_raw):
            imm_flags.add("immy")
        if not _looks_like_reg(ch_raw):
            imm_flags.add("immch")
        return [x, y, ch], {
            "immx": is_imm("immx"), "immy": is_imm("immy"), "immch": is_imm("immch")}
    if layout == "dtext":
        # Non-literal path: dtext x, y, addr[, color]
        x, y = val(ops[0]), val(ops[1])
        addr = val(ops[2])
        color = val(ops[3]) if len(ops) > 3 else 0xFFFFFF
        return [x, y, addr, color, 1], {"from_ram": True}
        if layout == "single":
            args = [val(o, as_reg=True) for o in ops[:3]]
            if len(ops) >= 3 and not _looks_like_reg(ops[2]):
                imm_flags.add("imm")
            return args, {"imm": "imm" in imm_flags}
    raise ValueError(f"unhandled GPU layout {layout!r}")

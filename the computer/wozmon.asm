; wozmon.asm — TOKI-64 Woz Monitor
; Output is drawn on the GPU display via dchar/dflush.
;
; cpu0 registers:
;   r0 char, r1 address, r2 nibble count, r3 byte, r4 loop, r5 temp, r6 link, r7 PC
;
; Flag note:
;   "single" ops (mov/add/and/or/xor/mul/not) honor `imm` only.
;   "bc" ops (sub/div/mod/shl/shr) honor `immb`/`immc`.
;   Register operands must NOT set the corresponding imm flag.
;
; GPU console driver uses controller regs:
;   r1 = cursor x (px), r2 = cursor y (px), r6 = text color
;
; NOTE: put_byte / put_addr must NOT use `call`/`ret` internally,
;       because they are themselves called. They send chars with
;       inline `msgs GPU, r0` so r6 is never clobbered.

.equ RAM, 0xF000000000000000
.equ MASK64, 0xFFFFFFFFFFFFFFFF
.equ GPU, 0x8000000000000000

cpu0:
start:
    mov 10, r0, imm
    call emit
    mov 'W', r0, imm
    call emit
    mov 'O', r0, imm
    call emit
    mov 'Z', r0, imm
    call emit
    mov ' ', r0, imm
    call emit
    mov '6', r0, imm
    call emit
    mov '4', r0, imm
    call emit
    mov 10, r0, imm
    call emit

prompt:
    mov 0, r1, imm
    mov ':', r0, imm
    call emit
    mov ' ', r0, imm
    call emit

main_loop:
    pin r0, 0, imm
    cmp r0, 0, immb
    beq main_loop
    call emit
    cmp r0, 13, immb
    beq do_cr
    cmp r0, ' ', immb
    beq do_space
    cmp r0, ':', immb
    beq do_colon
    cmp r0, 'R', immb
    beq do_run
    cmp r0, 'r', immb
    beq do_run
    call hexval
    cmp r5, MASK64, immb
    beq main_loop
    shl r6, r1, 4, immc
    or  r1, r6, r5
    jmp main_loop

do_cr:
    jmp dump8

do_space:
    jmp dump8

do_colon:
    mov 0, r3, imm
    mov 0, r2, imm
write_loop:
    pin r0, 0, imm
    cmp r0, 0, immb
    beq write_loop
    cmp r0, 13, immb
    beq write_do_cr
    cmp r0, ' ', immb
    beq write_loop
    call emit
    call hexval
    cmp r5, MASK64, immb
    beq write_loop
    shl r6, r3, 4, immc
    or  r3, r6, r5
    add r2, r2, 1, imm
    cmp r2, 2, immb
    bne write_loop
    store r3, r1
    call put_byte
    mov ' ', r0, imm
    call emit
    add r1, r1, 8, imm
    mov 0, r2, imm
    mov 0, r3, imm
    jmp write_loop
write_do_cr:
    call emit
    cmp r2, 0, immb
    beq write_end
    store r3, r1
    call put_byte
    add r1, r1, 8, imm
write_end:
    mov 10, r0, imm
    call emit
    jmp prompt

do_run:
    mov 10, r0, imm
    call emit
    jr r1

dump8:
    mov 10, r0, imm
    call emit
    call put_addr
    mov ':', r0, imm
    call emit
    mov ' ', r0, imm
    call emit
    mov 0, r4, imm
dump_loop:
    load r3, r1
    call put_byte
    mov ' ', r0, imm
    call emit
    add r1, r1, 8, imm
    add r4, r4, 1, imm
    cmp r4, 8, immb
    bne dump_loop
    mov 10, r0, imm
    call emit
    jmp prompt

; ---------- subroutines ----------

; emit: send r0 to the GPU console mailbox
; safe to call (uses r6 as link); not used from inside put_byte/put_addr
emit:
    msgs GPU, r0
    jr r6

hexval:
    cmp r0, '9', immb
    bgt hexval_alpha
    cmp r0, '0', immb
    blt hexval_bad
    sub r5, r0, '0', immc
    jr r6
hexval_alpha:
    cmp r0, 'a', immb
    blt hexval_upper
    sub r0, r0, 32, immc
hexval_upper:
    cmp r0, 'A', immb
    blt hexval_bad
    cmp r0, 'F', immb
    bgt hexval_bad
    sub r5, r0, 'A', immc
    add r5, r5, 10, imm
    jr r6
hexval_bad:
    mov MASK64, r5, imm
    jr r6

; put_byte: prints r3 as 2 hex digits
; sends chars inline (msgs) — does NOT call emit, so r6 is preserved
put_byte:
    shr r5, r3, 4, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pb_hi_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pb_lo
pb_hi_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pb_lo:
    and r5, r3, 15, imm
    cmp r5, 10, immb
    blt pb_lo_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jr r6
pb_lo_d:
    add r0, r5, '0', imm
    msgs GPU, r0
    jr r6

; put_addr: prints r1 as 16 hex digits
; sends chars inline (msgs) — does NOT call emit, so r6 is preserved
put_addr:
    shr r5, r1, 60, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_15_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_14
pa_15_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_14:
    shr r5, r1, 56, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_14_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_13
pa_14_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_13:
    shr r5, r1, 52, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_13_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_12
pa_13_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_12:
    shr r5, r1, 48, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_12_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_11
pa_12_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_11:
    shr r5, r1, 44, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_11_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_10
pa_11_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_10:
    shr r5, r1, 40, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_10_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_9
pa_10_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_9:
    shr r5, r1, 36, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_9_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_8
pa_9_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_8:
    shr r5, r1, 32, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_8_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_7
pa_8_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_7:
    shr r5, r1, 28, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_7_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_6
pa_7_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_6:
    shr r5, r1, 24, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_6_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_5
pa_6_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_5:
    shr r5, r1, 20, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_5_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_4
pa_5_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_4:
    shr r5, r1, 16, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_4_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_3
pa_4_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_3:
    shr r5, r1, 12, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_3_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_2
pa_3_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_2:
    shr r5, r1, 8, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_2_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_1
pa_2_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_1:
    shr r5, r1, 4, immc
    and r5, r5, 15, imm
    cmp r5, 10, immb
    blt pa_1_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jmp pa_0
pa_1_d:
    add r0, r5, '0', imm
    msgs GPU, r0
pa_0:
    and r5, r1, 15, imm
    cmp r5, 10, immb
    blt pa_0_d
    add r0, r5, 'A', imm
    sub r0, r0, 10, immc
    msgs GPU, r0
    jr r6
pa_0_d:
    add r0, r5, '0', imm
    msgs GPU, r0
    jr r6

cpu1:
    die

; ---------- GPU console driver ----------
; r1 = cursor x (px), r2 = cursor y (px), r6 = text color
gpu:
    mov 2, r1, imm
    mov 2, r2, imm
    mov 0xFFFFFF, r6, imm
    dclear 0x000000, imm
    dflush
gpu_loop:
    msgr r0
    cmp r0, 10, immb
    beq gpu_nl
    cmp r0, 13, immb
    beq gpu_nl
    dchar r1, r2, r0
    add r1, r1, 4, imm
    cmp r1, 476, immb
    blt gpu_flush
    mov 2, r1, imm
    add r2, r2, 6, imm
gpu_flush:
    cmp r2, 174, immb
    blt gpu_do_flush
    dclear 0x000000, imm
    mov 2, r1, imm
    mov 2, r2, imm
gpu_do_flush:
    dflush
    jmp gpu_loop
gpu_nl:
    mov 2, r1, imm
    add r2, r2, 6, imm
    jmp gpu_flush
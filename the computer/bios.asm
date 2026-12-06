; bios.asm — TOKIFS + TOKI64MI loader
; Disk window is 8-byte addressable: DISK + 8*i = 8 bytes of system.img.
;
; Registers: r0 temp, r1 cursor, r2 temp/dest, r3 temp/len,
;            r4 entry, r5 temp, r6 temp, r7 PC

.equ DISK,      0x2000000000000000
.equ FS_MAGIC,  0x00005346494B4F54
.equ IMG_MAGIC, 0x494D3436494B4F54
.equ BOOT_NAME, 0x00000000544F4F42
.equ M32,       0xFFFFFFFF

cpu0:
start:
    mov DISK, r1, imm
    load r0, r1
    mov FS_MAGIC, r2, imm
    cmp r0, r2
    bne fail

    mov DISK, r1, imm
    add r1, r1, 8, imm
    load r0, r1
    shr r4, r0, 32, immc

    mov DISK, r1, imm
    add r1, r1, 16, imm
scan:
    cmp r4, 0, immb
    beq fail
    load r0, r1
    mov BOOT_NAME, r2, imm
    cmp r0, r2
    beq found
    add r1, r1, 48, imm      ; entry size is 48
    sub r4, r4, 1, immc
    jmp scan

found:
    add r1, r1, 32, imm      ; offset is at +32
    load r5, r1
    mov M32, r2, imm
    and r5, r5, M32, imm

    mov DISK, r1, imm
    add r1, r1, r5

    load r0, r1
    mov IMG_MAGIC, r2, imm
    cmp r0, r2
    bne fail

    mov r1, r6
    add r6, r6, 12, imm
    load r2, r6
    mov M32, r0, imm
    and r2, r2, M32, imm
    add r6, r6, 4, imm
    load r3, r6
    and r3, r3, M32, imm
    shl r3, r3, 32, immc
    or  r4, r3, r2

    add r6, r6, 4, imm
    load r0, r6
    and r5, r0, M32, imm

    add r6, r6, 4, imm
    mov r6, r1

records:
    cmp r5, 0, immb
    beq jump_entry

    mov DISK, r6, imm
    add r6, r6, r1
    load r0, r6
    and r0, r0, M32, imm
    add r6, r6, 4, imm
    load r3, r6
    and r3, r3, M32, imm
    shl r3, r3, 32, immc
    or  r2, r3, r0

    add r6, r6, 4, imm
    load r3, r6
    and r3, r3, M32, imm

    add r6, r6, 4, imm
    mov r6, r1

    mov r3, r0
copy:
    cmp r0, 0, immb
    beq next_record
    load r6, r1
    store r6, r2
    add r1, r1, 8, imm
    add r2, r2, 8, imm
    sub r0, r0, 1, immc
    jmp copy

next_record:
    sub r5, r5, 1, immc
    jmp records

jump_entry:
    jr r4

fail:
    die

cpu1:
    die

gpu:
    die
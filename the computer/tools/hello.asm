; hello.asm — TOKI-64 demo
; 1) prints "HELLO" to stdout via port 1
; 2) counts down 5..1 printing digits
; 3) GPU clears the screen and draws 8 colored dots via shaders
; 4) CPU halts, GPU halts

cpu0:
    ; --- print "HELLO" ---
    mov r0, 'H', imm
    pout 1, r0, immport, immval
    mov r0, 'E', imm
    pout 1, r0, immport, immval
    mov r0, 'L', imm
    pout 1, r0, immport, immval
    mov r0, 'L', imm
    pout 1, r0, immport, immval
    mov r0, 'O', imm
    pout 1, r0, immport, immval
    mov r0, 10, imm
    pout 1, r0, immport, immval

    ; --- countdown 5..1 ---
    mov r0, 5, imm
count_loop:
    add r1, r0, '0', imm
    pout 1, r1, immport, immval
    sub r0, r0, 1, immc
    cmp r0, 0, immb
    bne count_loop
    mov r0, 10, imm
    pout 1, r0, immport, immval

    ; --- ask GPU to draw the splash ---
    msgs 0x8000000000000000, 1, imm

    ; --- halt CPU0 ---
    die

cpu1:
    die

gpu:
    ; wake up (the msgs from cpu0 lands here)
    msgr r0

    ; clear the screen to dark blue
    dclear 0x080C18, imm

    ; draw title text
    dtext 2, 2, "HELLO TOKI-64", 0x00FFAA
    dtext 2, 9, "COUNTDOWN OK", 0xFFFFFF

    ; --- shader dots ---
    ; r0 in every lane = lane index (hardwired)
    ; x = lane + 4, y = 18, color = per-lane
    sh.add r1, r0, 4, imm         ; r1 = lane + 4  (x)
    sh.mov 18, r2, imm            ; r2 = 18        (y)
    sh.mov 0x00AAFF, r3, imm      ; r3 = default color

    sh[0].mov 0xFF3355, r3, imm   ; lane 0 red
    sh[1].mov 0xFFAA33, r3, imm   ; lane 1 orange
    sh[2].mov 0xFFFF33, r3, imm   ; lane 2 yellow
    sh[3].mov 0x33FF55, r3, imm   ; lane 3 green
    sh[4].mov 0x33FFFF, r3, imm   ; lane 4 cyan
    sh[5].mov 0x3388FF, r3, imm   ; lane 5 blue
    sh[6].mov 0xAA33FF, r3, imm   ; lane 6 purple
    sh[7].mov 0xFF33AA, r3, imm   ; lane 7 pink

    sdraw r1, r2, r3              ; draw one pixel per lane
    dflush

    ; put GPU back to sleep
    iret
    @ Enter with r0 = initial MSP, r1 = Thumb reset PC, r2 = VTOR.
    @ This code must execute from flash. No calls, pushes or returns.
    @ Clear all nRF52840 SRAM, including the active loader stack.
    mov.w r3, #0x20000000
    mov.w r4, #0x40000
    add r4, r3
    movs r5, #0
2:
    str r5, [r3], #4
    cmp r3, r4
    blo 2b
    @ Publish only the sanitized clock word after clearing everything.
    movw r3, #0xfff0
    movt r3, #0x2002
    str r12, [r3]
    dsb sy
    movw r3, #0xed08
    movt r3, #0xe000
    str r2, [r3]
    dsb sy
    isb sy
    msr msp, r0
    @ Retain only the public reset PC in the general registers.
    mov r0, r5
    mov r2, r5
    mov r3, r5
    mov r4, r5
    mov r6, r5
    mov r7, r5
    mov r8, r5
    mov r9, r5
    mov r10, r5
    mov r11, r5
    mov r12, r5
    mov lr, r5
    bx r1

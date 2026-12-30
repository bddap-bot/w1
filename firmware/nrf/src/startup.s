    @ Both the clock and simulator loader start here. Preserve the RAM
    @ command buffer, zero only the current image's globals, then run main.
    .section .vectors, "a"
    .word 0x20040000
    .word reset
    .rept 62
    .word trap
    .endr

    .text
    .global reset
    .thumb_func
reset:
    cpsid i
    ldr r0, =__bss_start
    ldr r1, =__bss_end
    movs r2, #0
1:
    cmp r0, r1
    bhs main
    str r2, [r0], #4
    b 1b

    .thumb_func
trap:
    cpsid i
    wfi
    b trap

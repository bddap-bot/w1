    @ Every image starts here. Keep the board test's report and the loader's
    @ upload buffer, zero only this image's globals, then run main.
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
    @ nRF52840 revision 3 locks its debug port at every reset until firmware
    @ writes this key to APPROTECT.DISABLE. Keep it open for repair.
    ldr r0, =0x40000558
    movs r1, #0x5a
    str r1, [r0]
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

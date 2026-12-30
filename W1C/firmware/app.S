.syntax unified
.thumb
.section .vectors,"a"
.word 0x2003f000
.word reset
.text
.thumb_func
.global reset
reset:
 ldr r0,=0x20000008
 ldr r1,=0x57414354
 str r1,[r0]
1: wfi
 b 1b

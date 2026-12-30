ENTRY(reset)
MEMORY {
    FLASH (rx) : ORIGIN = 0x00000000, LENGTH = 1M
    RAM (rw) : ORIGIN = 0x20000000, LENGTH = 256K
}
SECTIONS {
    .vectors : { KEEP(*(.vectors)) } > FLASH
    .text : { *(.text*) *(.rodata*) } > FLASH
    .data : { *(.data*) } > RAM
    .bss (NOLOAD) : {
        . = ALIGN(4);
        __bss_start = .;
        *(.bss*) *(COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } > RAM
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
}
ASSERT(ADDR(.vectors) == 0 && SIZEOF(.vectors) == 256, "bad nRF52840 vectors")
ASSERT(SIZEOF(.data) == 0, "cold startup supports zero-initialized RAM only")
ASSERT(__bss_end <= 0x20030000, "reserve at least 64 KiB for stack")

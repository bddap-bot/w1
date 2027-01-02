ENTRY(reset)
PROVIDE(IMAGE = 0);
PROVIDE(LIMIT = 1M);
MEMORY {
    FLASH (rx) : ORIGIN = IMAGE, LENGTH = LIMIT
    RAM (rw) : ORIGIN = 0x20000000, LENGTH = 256K
}
SECTIONS {
    .vectors : { KEEP(*(.vectors)) } > FLASH
    .text : { *(.text*) *(.rodata*) } > FLASH
    .data : { *(.data*) } > RAM
    .report (NOLOAD) : { KEEP(*(.report)) } > RAM
    .bss (NOLOAD) : {
        . = ALIGN(4);
        __bss_start = .;
        *(.bss*) *(COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } > RAM
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
}
ASSERT(ADDR(.vectors) == IMAGE && SIZEOF(.vectors) == 256, "bad nRF52840 vectors")
ASSERT(SIZEOF(.data) == 0, "cold startup supports zero-initialized RAM only")
ASSERT(ADDR(.report) == 0x20000000, "the README gives probes this address")
ASSERT(__bss_end <= 0x2002fff0, "reserve time, trial report and 64 KiB stack")
ASSERT(IMAGE != 0 || LIMIT == 1M || __bss_end <= 0x20004000, "overlap with loader input")

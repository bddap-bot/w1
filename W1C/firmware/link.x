ENTRY(reset)
SECTIONS {
 . = 0;
 .vectors : { KEEP(*(.vectors)) }
 .text : { *(.text*) *(.rodata*) }
 .data : { *(.data*) }
 .bss : { *(.bss*) }
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
}

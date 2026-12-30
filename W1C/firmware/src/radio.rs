// Simulation-only transport. No BLE link layer or GATT. Never flash to a real device.
use core::ptr::{read_volatile as rd, write_volatile as wr};
unsafe fn reg(offset: u32) -> *mut u32 {
    (0x40001000 + offset) as *mut u32
}
pub unsafe fn test(flags: u32) -> ! {
    let tx = flags & 32 != 0;
    let buf = 0x20001000 as *mut u8;
    let img = 0x20002000 as *mut u8;
    for (off, value) in [
        (0x504, buf as u32),
        (0x508, 2),
        (0x510, 3),
        (0x514, 0x108),
        (0x518, 0x02030025),
        (0x51c, 0x89bed600),
        (0x524, 0x8e),
        (0x52c, 0),
        (0x530, 1),
        (0x534, 0x103),
        (0x538, 0x65b),
        (0x53c, 0x555555),
        (0x554, 37),
        (0x200, 3),
    ] {
        wr(reg(off), value)
    }
    let mut bits = 0u32;
    let mut count = 0u32;
    loop {
        if tx {
            for _ in 0..30000 {
                core::arch::asm!("nop")
            }
            let seq = (count * 3 % 8) as usize;
            count += 1;
            if flags & 128 != 0 && seq == 4 {
                continue;
            }
            for (i, v) in [
                0x42, 31, 1, 2, 3, 4, 5, 0xc6, 24, 0xff, 0xff, 0xff, seq as u8,
            ]
            .iter()
            .enumerate()
            {
                wr(buf.add(i), *v)
            }
            for i in 0..20 {
                wr(buf.add(i + 13), rd((0x40000 + 20 * seq + i) as *const u8))
            }
        }
        wr(reg(0x110), 0);
        wr(reg(0x10c), 0);
        wr(reg(if tx { 0 } else { 4 }), 1);
        while rd(reg(0x10c)) == 0 {}
        while rd(reg(0x110)) == 0 {}
        if tx {
            wr(0x20000010 as *mut u32, count);
            if count >= 24 {
                loop {
                    core::arch::asm!("wfi")
                }
            }
            continue;
        }
        let seq = rd(buf.add(12)) as usize;
        if seq > 7 || rd(buf.add(1)) != 31 {
            continue;
        }
        for i in 0..20 {
            wr(img.add(20 * seq + i), rd(buf.add(13 + i)))
        }
        bits |= 1 << seq;
        wr(0x20000010 as *mut u32, bits);
        if bits == 255 {
            let result = w1_check::decide(
                core::slice::from_raw_parts(img, 160),
                &*(0x38000 as *const [u8; 32]),
                7,
                0,
            );
            wr(0x20000004 as *mut u32, result as u32);
            loop {
                core::arch::asm!("wfi")
            }
        }
    }
}

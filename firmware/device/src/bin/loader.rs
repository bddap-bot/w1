//! Simulation only. RAM commands, public test seeds and mapped memory replace
//! physical controls, a device RNG, BLE and NVMC in this machine.
#![no_std]
#![no_main]

use core::ptr::{read_volatile, write_volatile};
use w1_bsp::{display::Display, qr};
use w1_device::{input, status, stop, Capture, INPUT, MAX_INPUT};
use w1_recovery::{
    boot, confirm, enroll, gatt::Gate, request_wipe, Action, Confirmation, Error, Flash, Slot,
    FLASH_SIZE, HEADER, PAGE,
};

struct Mapped;

impl Flash for Mapped {
    fn read(&self, addr: usize, len: usize) -> Result<&[u8], Error> {
        if addr < Slot::A.start() || addr > FLASH_SIZE || len > FLASH_SIZE - addr {
            return Err(Error::Flash);
        }
        Ok(unsafe { core::slice::from_raw_parts(addr as *const u8, len) })
    }

    fn erase_page(&mut self, addr: usize) -> Result<(), Error> {
        if addr < Slot::A.start() || addr > FLASH_SIZE - PAGE || addr % PAGE != 0 {
            return Err(Error::Flash);
        }
        for pos in (addr..addr + PAGE).step_by(4) {
            unsafe { write_volatile(pos as *mut u32, u32::MAX) }
        }
        Ok(())
    }

    fn program_word(&mut self, addr: usize, word: u32) -> Result<(), Error> {
        if addr < Slot::A.start() || addr > FLASH_SIZE - 4 || addr % 4 != 0 {
            return Err(Error::Flash);
        }
        unsafe {
            if read_volatile(addr as *const u32) & word != word {
                return Err(Error::Flash);
            }
            write_volatile(addr as *mut u32, word);
        }
        Ok(())
    }
}

fn run() -> Result<(), Error> {
    let mut flash = Mapped;
    match input(0) {
        1 => {
            assert_eq!(boot(&mut flash, true)?, Action::Recover);
            status(2, 1);
            return Ok(());
        }
        2 | 3 => {
            let len = input(1) as usize;
            if !(HEADER..=MAX_INPUT).contains(&len) {
                return Err(Error::Length);
            }
            let image = unsafe { core::slice::from_raw_parts(INPUT as *const u8, len) };
            // Public fixture challenge, time and power supplied by the emulator.
            let mut gate = Gate::default();
            let mut rx = gate
                .open(&mut flash, [input(8) as u8; 16], 0)
                .map_err(|_| Error::Format)?;
            let mut packets = image;
            let mut time = 0;
            while let Some((&size, rest)) = packets.split_first() {
                let (packet, tail) = rest.split_at_checked(size as usize).ok_or(Error::Length)?;
                rx.write(packet, time, input(9) == 1)
                    .map_err(|_| Error::Format)?;
                time += 1;
                packets = tail;
            }
            if input(0) == 3 {
                assert_eq!(rx.status()[12], 0);
                status(2, 3);
                return Ok(());
            }
            if rx.status()[12] != 1 {
                return Err(Error::Length);
            }
        }
        4 => {
            let gesture = Confirmation::from_hold(true, 5000).unwrap();
            request_wipe(&mut flash, gesture)?;
        }
        5 => {
            confirm(&mut flash, Slot::A, 1)?;
        }
        6 => {
            confirm(&mut flash, Slot::B, 3)?;
        }
        0 => {}
        _ => return Err(Error::Format),
    }
    match boot(&mut flash, false)? {
        action @ (Action::Enroll | Action::ResumeWipe) => {
            let mask = if action == Action::Enroll { 0 } else { 0xa5 };
            let seed = core::array::from_fn(|i| i as u8 ^ mask);
            enroll(&mut flash, &seed)?;
            let mut panel = Capture::default();
            let mut lcd = Display::start(&mut panel).unwrap();
            qr::draw(&mut lcd, &seed);
            lcd.flush().unwrap();
            status(2, 4);
        }
        Action::Recover => status(2, 1),
        Action::Boot(app) => {
            status(2, if app.trial { 2 } else { 7 });
            status(6, app.version);
            status(7, app.slot.vectors());
            unsafe {
                write_volatile(0xe000_ed08 as *mut u32, app.slot.vectors());
                core::arch::asm!(
                    "dsb", "isb", "msr msp, {sp}", "bx {pc}",
                    sp = in(reg) app.sp, pc = in(reg) app.pc, options(noreturn)
                )
            }
        }
    }
    Ok(())
}

#[no_mangle]
pub extern "C" fn reset() -> ! {
    if run().is_err() {
        status(2, 0xee);
    }
    stop()
}

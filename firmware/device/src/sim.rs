//! Stand-ins for the link, the supply monitor and a debugger, in registers
//! that only the emulators map.
use core::ptr::{read_volatile, write_volatile};
use w1_recovery::{
    confirm,
    gatt::{Gate, Receiver},
    Error, Flash, Slot, HEADER,
};

const BASE: usize = 0x6000_0000;
const INPUT: usize = 0x2000_4000;
const MAX_INPUT: usize = 0x20000;

/// Report progress to the host.
pub fn status(index: usize, value: u32) {
    assert!(index < 16);
    unsafe { write_volatile((BASE as *mut u32).add(index), value) }
}

fn input(index: usize) -> u32 {
    assert!(index < 16);
    unsafe { read_volatile((BASE as *const u32).add(index)) }
}

/// Decline even to claim NVMC on an unintended target. The fixture ID is
/// only an accident guard, never a security boundary or a secret.
pub fn permitted() -> bool {
    let device = 0x1000_0060 as *const u32;
    unsafe { [read_volatile(device), read_volatile(device.add(1))] == [0x5731_5349, 0x4d4f_4e4c] }
}

/// Whether the supply can finish a flash operation.
pub fn write_power() -> bool {
    input(9) == 1
}

/// Take the request that this boot should serve.
pub fn command() -> u32 {
    let command = input(0);
    status(0, 0);
    command
}

fn interactive<F: Flash>(mut rx: Receiver<'_, F>) -> Result<(), Error> {
    // One WFI per acknowledged write. Report the real receiver
    // fields to the host. A staged image needs a separate reset.
    let mut rejected = false;
    loop {
        let state = rx.status();
        for (base, data) in [(3, rx.challenge()), (12, state)] {
            for (i, word) in data.chunks_exact(4).enumerate() {
                status(base + i, u32::from_le_bytes(word.try_into().unwrap()));
            }
        }
        if rejected {
            return Err(Error::Format);
        }
        status(2, 6);
        if state[12] == 1 {
            return Ok(());
        }
        // SAFETY: only the simulator writes this region, while
        // stopped. No packet borrow crosses the next wait.
        unsafe { core::arch::asm!("wfi") }
        let len = input(1) as usize;
        if len > 244 {
            return Err(Error::Length);
        }
        let packet = unsafe { core::slice::from_raw_parts(INPUT as *const u8, len) };
        rejected = rx.write(packet, input(10).into(), write_power()).is_err();
    }
}

/// Serve one request. True ends this boot, false continues to the app.
pub fn serve<F: Flash>(flash: &mut F, command: u32) -> Result<bool, Error> {
    let request = if command == 0 {
        0
    } else if matches!(command, 2 | 3 | 6) {
        // Do not sample entropy on an unclaimed watch. Let boot_if finish
        // an authorized wipe, dispatch a staged trial or roll it back.
        match w1_recovery::next_slot(flash) {
            Ok(_) => command,
            Err(Error::Wiping | Error::Pending) => 0,
            Err(e) => return Err(e),
        }
    } else if w1_recovery::wipe_pending(flash)? {
        0
    } else {
        command
    };
    match request {
        2 | 3 | 6 => {
            // One simulated connection per reset. Never use the mailbox
            // as an entropy source. Enrollment follows a separate boot path.
            // SAFETY: exclusive reset-state RNG, no radio, PPI or interrupt user.
            let random = unsafe { w1_nrf::RandomBlock::generate() }.map_err(|_| Error::Seed)?;
            let challenge = w1_recovery::gatt::challenge(random.as_bytes());
            drop(random);
            if !write_power() {
                return Err(Error::Flash);
            }
            let mut gate = Gate::default();
            let mut rx = gate
                .open(flash, challenge, 0)
                .map_err(|_| Error::Format)?;
            if command == 6 {
                return interactive(rx).map(|()| true);
            }
            let len = input(1) as usize;
            if !(HEADER..=MAX_INPUT).contains(&len) {
                return Err(Error::Length);
            }
            let image = unsafe { core::slice::from_raw_parts(INPUT as *const u8, len) };
            let mut packets = image;
            let mut time = 0;
            while let Some((&size, rest)) = packets.split_first() {
                let (packet, tail) = rest.split_at_checked(size as usize).ok_or(Error::Length)?;
                rx.write(packet, time, write_power())
                    .map_err(|_| Error::Format)?;
                time += 1;
                packets = tail;
            }
            if command == 3 {
                assert_eq!(rx.status()[12], 0);
                status(2, 3);
                return Ok(true);
            }
            if rx.status()[12] != 1 {
                return Err(Error::Length);
            }
        }
        5 => {
            // Independent simulator observation. Never a radio command.
            let slot = match input(10) {
                a if a == Slot::A.vectors() => Slot::A,
                b if b == Slot::B.vectors() => Slot::B,
                _ => return Err(Error::Slot),
            };
            confirm(flash, slot, input(11))?;
        }
        0 => {}
        _ => return Err(Error::Format),
    }
    Ok(false)
}

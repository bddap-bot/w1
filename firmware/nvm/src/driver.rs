use w1_recovery::{Error, Flash, Slot, FLASH_SIZE, PAGE, USER_DATA};

const PART: usize = 0x1000_0100;
const PAGE_SIZE: usize = 0x1000_0010;
const PAGES: usize = 0x1000_0014;
const EVENTS_POFWARN: usize = 0x4000_0108;
const POFCON: usize = 0x4000_0510;
const READY: usize = 0x4001_e400;
const CONFIG: usize = 0x4001_e504;
const ERASEPAGE: usize = 0x4001_e508;
const READ: u32 = 0;
const WRITE: u32 = 1;
const ERASE: u32 = 2;
const START: usize = Slot::A.start();

// nRF52840 PS, ACL. Entries reset with the processor and take addresses
// and lengths in bytes. Each covers at most half of physical flash.
const ACL: usize = 0x4001_e800;
const WRITE_DISABLE: u32 = 1;
const HALF: usize = FLASH_SIZE / 2;
const REGIONS: [(usize, usize); 2] = [(0, HALF), (HALF, USER_DATA - HALF)];
const _: () = {
    assert!(HALF % PAGE == 0 && USER_DATA % PAGE == 0);
    assert!(USER_DATA > HALF && USER_DATA < FLASH_SIZE);
};

/// Exclusive loader flash access that ends before application dispatch.
pub trait LoaderFlash: Flash {
    /// Protect firmware and recovery state against writes and page erases.
    /// On failure, do not launch or retry until hardware reset.
    fn protect_for_app(self) -> Result<(), Error>;
}
const POLLS: usize = if cfg!(test) { 8 } else { 8_000_000 };

pub(crate) trait Bus {
    fn write_power(&self) -> bool;
    fn load(&self, addr: usize) -> u32;
    fn store(&mut self, addr: usize, value: u32);
    fn bytes(&self, addr: usize, len: usize) -> &[u8];
}

pub(crate) struct Controller<B> {
    bus: B,
    failed: bool,
}

impl<B: Bus> Controller<B> {
    pub(crate) fn new(bus: B) -> Result<Self, Error> {
        if bus.load(PART) != 0x52840
            || bus.load(PAGE_SIZE) != PAGE as u32
            || bus.load(PAGES) != (FLASH_SIZE / PAGE) as u32
        {
            return Err(Error::Flash);
        }
        let device = Self { bus, failed: false };
        device.idle()?;
        if !device.pof_clear() {
            return Err(Error::Flash);
        }
        // A non-reset ACL may already block a read, write or erase.
        // Refuse before accessing either journal or any application data.
        for i in 0..8 {
            for field in [0, 4, 8] {
                if device.bus.load(ACL + 16 * i + field) != 0 {
                    return Err(Error::Flash);
                }
            }
        }
        Ok(device)
    }

    fn wait(&self) -> Result<(), Error> {
        for _ in 0..POLLS {
            if self.bus.load(READY) == 1 {
                return Ok(());
            }
            core::hint::spin_loop();
        }
        Err(Error::Flash)
    }

    fn idle(&self) -> Result<(), Error> {
        if self.failed || self.bus.load(CONFIG) != READ {
            return Err(Error::Flash);
        }
        self.wait()
    }

    fn pof_clear(&self) -> bool {
        // nRF52840 anomaly 242. The loader starts with the comparator
        // disabled and owns that setting. Never clear a pending warning
        // or borrow POFWARN as the source of write permission.
        self.bus.load(POFCON) & 1 == 0 && self.bus.load(EVENTS_POFWARN) == 0
    }

    fn admitted(&self) -> bool {
        self.bus.write_power() && self.pof_clear()
    }

    fn command(&mut self, addr: usize, data: Option<u32>) -> Result<(), Error> {
        // An erase can last much longer than a power sample taken on
        // packet receipt. Refusal poisons this handle even if power returns.
        self.failed = true;
        if !self.admitted() {
            return Err(Error::Flash);
        }
        let mode = if data.is_some() { WRITE } else { ERASE };
        self.bus.store(CONFIG, mode);
        self.wait()?;
        // If permission disappeared while enabling, still restore READ.
        let enabled = self.bus.load(CONFIG) == mode && self.admitted();
        if enabled {
            match data {
                Some(word) => self.bus.store(addr, word),
                None => self.bus.store(ERASEPAGE, addr as u32),
            }
            self.wait()?;
        }
        self.bus.store(CONFIG, READ);
        self.wait()?;
        if !enabled || self.bus.load(CONFIG) != READ {
            return Err(Error::Flash);
        }
        let size = if data.is_some() { 4 } else { PAGE };
        let expected = data.unwrap_or(u32::MAX);
        for at in (addr..addr + size).step_by(4) {
            if self.bus.load(at) != expected {
                return Err(Error::Flash);
            }
        }
        // Completion can be durable even when we refuse to acknowledge
        // it. Let recovery inspect the actual journal after reset.
        if !self.admitted() {
            return Err(Error::Flash);
        }
        self.failed = false;
        Ok(())
    }
}

impl<B: Bus> LoaderFlash for Controller<B> {
    fn protect_for_app(mut self) -> Result<(), Error> {
        self.idle()?;
        for (i, (start, size)) in REGIONS.into_iter().enumerate() {
            let base = ACL + i * 16;
            // The address write is required even at zero. All three
            // registers are write-once. Check the extent before enabling.
            self.bus.store(base, start as u32);
            self.bus.store(base + 4, size as u32);
            let addr_diff = self.bus.load(base) ^ start as u32;
            let size_diff = self.bus.load(base + 4) ^ size as u32;
            if addr_diff | size_diff != 0 {
                return Err(Error::Flash);
            }
            self.bus.store(base + 8, WRITE_DISABLE);
        }
        // MMIO stores include DSB and ISB. Re-read both entire regions
        // after the final write, also covering the two-clock activation delay.
        // Always take the full six-word readback, even on a mismatch.
        let mut mismatch = 0;
        for (i, (start, size)) in REGIONS.into_iter().enumerate() {
            let base = ACL + i * 16;
            mismatch |= self.bus.load(base) ^ start as u32;
            mismatch |= self.bus.load(base + 4) ^ size as u32;
            mismatch |= self.bus.load(base + 8) ^ WRITE_DISABLE;
        }
        if mismatch != 0 {
            return Err(Error::Flash);
        }
        self.idle()
    }
}

impl<B: Bus> Flash for Controller<B> {
    fn read(&self, addr: usize, len: usize) -> Result<&[u8], Error> {
        if !(START..=FLASH_SIZE).contains(&addr) || len > FLASH_SIZE - addr {
            return Err(Error::Flash);
        }
        self.idle()?;
        Ok(self.bus.bytes(addr, len))
    }

    fn erase_page(&mut self, addr: usize) -> Result<(), Error> {
        if !(START..FLASH_SIZE).contains(&addr) || addr % PAGE != 0 {
            return Err(Error::Flash);
        }
        self.idle()?;
        self.command(addr, None)
    }

    fn program_word(&mut self, addr: usize, word: u32) -> Result<(), Error> {
        if !(START..USER_DATA).contains(&addr) || addr % 4 != 0 {
            return Err(Error::Flash);
        }
        self.idle()?;
        if self.bus.load(addr) != u32::MAX {
            return Err(Error::Flash);
        }
        if word == u32::MAX {
            return Ok(());
        }
        self.command(addr, Some(word))
    }
}

#[cfg(test)]
#[path = "tests.rs"]
mod tests;

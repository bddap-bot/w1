use w1_recovery::{Error, Flash, Slot, FLASH_SIZE, PAGE, USER_DATA};

const PART: usize = 0x1000_0100;
const PAGE_SIZE: usize = 0x1000_0010;
const PAGES: usize = 0x1000_0014;
const READY: usize = 0x4001_e400;
const CONFIG: usize = 0x4001_e504;
const ERASEPAGE: usize = 0x4001_e508;
const READ: u32 = 0;
const WRITE: u32 = 1;
const ERASE: u32 = 2;
const START: usize = Slot::A.start();
const POLLS: usize = if cfg!(test) { 8 } else { 8_000_000 };

pub(crate) trait Bus {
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

    fn command(&mut self, addr: usize, data: Option<u32>) -> Result<(), Error> {
        self.failed = true;
        let mode = if data.is_some() { WRITE } else { ERASE };
        self.bus.store(CONFIG, mode);
        self.wait()?;
        let enabled = self.bus.load(CONFIG) == mode;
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
        self.failed = false;
        Ok(())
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

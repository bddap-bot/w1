extern crate alloc;

use alloc::{vec, vec::Vec};

use crate::{Error, Flash, FLASH_SIZE, PAGE};

/// A host model with aligned page erases and aligned, one-way word writes.
#[derive(Clone)]
pub struct SimFlash(pub(crate) Vec<u8>);

impl Default for SimFlash {
    fn default() -> Self {
        Self(vec![0xff; FLASH_SIZE])
    }
}

impl SimFlash {
    /// Start from an exact flash snapshot.
    pub fn from_bytes(data: &[u8]) -> Result<Self, Error> {
        if data.len() != FLASH_SIZE {
            return Err(Error::Length);
        }
        Ok(Self(data.to_vec()))
    }

    /// Borrow all flash bytes, including loader space.
    pub fn bytes(&self) -> &[u8] {
        &self.0
    }
}

impl Flash for SimFlash {
    fn read(&self, addr: usize, len: usize) -> Result<&[u8], Error> {
        self.0
            .get(addr..addr.checked_add(len).ok_or(Error::Flash)?)
            .ok_or(Error::Flash)
    }

    fn erase_page(&mut self, addr: usize) -> Result<(), Error> {
        if addr % PAGE != 0 || addr > FLASH_SIZE - PAGE {
            return Err(Error::Flash);
        }
        self.0[addr..addr + PAGE].fill(0xff);
        Ok(())
    }

    fn program_word(&mut self, addr: usize, word: u32) -> Result<(), Error> {
        if addr % 4 != 0 || addr > FLASH_SIZE - 4 {
            return Err(Error::Flash);
        }
        let dest = &mut self.0[addr..addr + 4];
        let bytes = word.to_le_bytes();
        if dest.iter().zip(bytes).any(|(old, new)| old & new != new) {
            return Err(Error::Flash);
        }
        dest.copy_from_slice(&bytes);
        Ok(())
    }
}

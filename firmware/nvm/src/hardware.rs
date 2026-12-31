use core::marker::PhantomData;
use core::ptr::{read_volatile, write_volatile};

use w1_recovery::Error;

use crate::driver::{Bus, Controller, LoaderFlash};

struct Mmio<P>(P, PhantomData<*mut ()>);

impl<P: Fn() -> bool> Bus for Mmio<P> {
    fn write_power(&self) -> bool {
        (self.0)()
    }

    fn load(&self, addr: usize) -> u32 {
        // SAFETY: The private controller supplies aligned FICR, POWER, NVMC, ACL or flash addresses.
        unsafe { read_volatile(addr as *const u32) }
    }

    fn store(&mut self, addr: usize, value: u32) {
        // SAFETY: Only CONFIG, ERASEPAGE, ACL or a checked recovery word can reach this point.
        unsafe {
            write_volatile(addr as *mut u32, value);
            core::arch::asm!("dsb", "isb", options(nostack, preserves_flags));
        }
    }

    fn bytes(&self, addr: usize, len: usize) -> &[u8] {
        // SAFETY: Bounds and idle state were checked. Exclusive ownership keeps
        // the mapped region immutable until this borrow expires.
        unsafe { core::slice::from_raw_parts(addr as *const u8, len) }
    }
}

/// Claim a blocking, loader-only nRF52840 flash adapter.
///
/// # Safety
///
/// Call from the privileged loader on an nRF52840 with exclusive control of
/// ACL, NVMC and the contiguous mapped flash range 0x40000..0x100000. No aliases,
/// interrupts, running application, DMA, debugger or radio stack may access
/// that range or operate ACL or NVMC concurrently. Code and vectors must reside
/// outside the range. The caller must guarantee write power and ensure a
/// hardware reset after a failed operation before handing off control.
/// `write_power` must be a bounded, non-panicking check that does not
/// touch the controlled resources. It can run with write mode enabled.
/// Keep the power-fail comparator disabled and exclusively owned while
/// using this handle (nRF52840 anomaly 242). The callback must use an
/// independent source of admission. Polling cannot guarantee power during
/// an operation already in flight.
pub unsafe fn claim(write_power: impl Fn() -> bool) -> Result<impl LoaderFlash, Error> {
    Controller::new(Mmio(write_power, PhantomData))
}

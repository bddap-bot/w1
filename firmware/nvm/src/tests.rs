extern crate std;

use super::*;
use core::cell::Cell;
use std::{vec, vec::Vec};
use w1_recovery::{boot, confirm, enroll, install, sign_header, Action, JOURNAL};

struct Mock {
    memory: Vec<u8>,
    geometry: [u32; 3],
    acl: [u32; 32],
    config: u32,
    pofcon: u32,
    warning: u32,
    warn_on_enable: bool,
    busy: Cell<usize>,
    writes: Vec<(usize, u32)>,
    ignore: Option<usize>,
    cut: Option<usize>,
    deny_after: Cell<Option<usize>>,
}

impl Default for Mock {
    fn default() -> Self {
        Self {
            memory: vec![0xff; FLASH_SIZE],
            geometry: [0x52840, 4096, 256],
            acl: [0; 32],
            config: 0,
            pofcon: 0,
            warning: 0,
            warn_on_enable: false,
            busy: Cell::new(0),
            writes: Vec::new(),
            ignore: None,
            cut: None,
            deny_after: Cell::new(None),
        }
    }
}

impl Bus for Mock {
    fn write_power(&self) -> bool {
        // Refuse just one sample. Power is available again on retry.
        let remaining = self.deny_after.get();
        self.deny_after.set(remaining.and_then(|n| n.checked_sub(1)));
        remaining != Some(0)
    }

    fn load(&self, addr: usize) -> u32 {
        match addr {
            PART => self.geometry[0],
            PAGE_SIZE => self.geometry[1],
            PAGES => self.geometry[2],
            CONFIG => self.config,
            POFCON => self.pofcon,
            EVENTS_POFWARN => self.warning,
            _ if (ACL..ACL + 128).contains(&addr) => self.acl[(addr - ACL) / 4],
            READY => {
                let busy = self.busy.get();
                self.busy.set(busy.saturating_sub(1));
                u32::from(busy == 0)
            }
            _ => u32::from_le_bytes(self.bytes(addr, 4).try_into().unwrap()),
        }
    }

    fn store(&mut self, addr: usize, value: u32) {
        assert_eq!(self.busy.get(), 0);
        if (ACL..ACL + 128).contains(&addr) {
            assert_eq!(self.config, READ);
            assert!(!self.writes.iter().any(|&(a, _)| a == addr));
            // Independent map. Reject wrong order, a skipped zero write,
            // read blocking or changes beyond the reserved pages.
            let expected = [
                (0x4001_e800, 0),
                (0x4001_e804, 0x8_0000),
                (0x4001_e808, 1),
                (0x4001_e810, 0x8_0000),
                (0x4001_e814, 0x6_3000),
                (0x4001_e818, 1),
            ];
            let i = self.writes.iter().filter(|(a, _)| *a >= ACL).count();
            assert_eq!((addr, value), expected[i]);
            self.writes.push((addr, value));
            if self.ignore != Some(addr) {
                self.acl[(addr - ACL) / 4] = value;
            }
            return;
        }
        self.writes.push((addr, value));
        self.busy.set(2);
        if self.ignore == Some(addr) {
            return;
        }
        if self.cut == Some(addr) {
            self.busy.set(usize::MAX);
            return;
        }
        match addr {
            CONFIG => {
                self.config = value;
                if value != READ && self.warn_on_enable {
                    self.warning = 1;
                }
            }
            ERASEPAGE => {
                assert_eq!(self.config, ERASE);
                let start = value as usize;
                self.memory[start..start + PAGE].fill(0xff);
            }
            _ => {
                assert_eq!(self.config, WRITE);
                assert_eq!(self.load(addr), u32::MAX);
                self.memory[addr..addr + 4].copy_from_slice(&value.to_le_bytes());
            }
        }
    }

    fn bytes(&self, addr: usize, len: usize) -> &[u8] {
        &self.memory[addr..addr + len]
    }
}

#[test]
fn reject_wrong_chip_geometry_mode_and_busy_controller() {
    for field in 0..3 {
        let mut mock = Mock::default();
        mock.geometry[field] ^= 1;
        assert!(Controller::new(mock).is_err());
    }
    assert!(Controller::new(Mock {
        config: WRITE,
        ..Mock::default()
    })
    .is_err());
    assert!(Controller::new(Mock {
        busy: Cell::new(POLLS),
        ..Mock::default()
    })
    .is_err());
}

#[test]
fn reject_invalid_ranges_and_alignment_before_writes() {
    let mut f = Controller::new(Mock::default()).unwrap();
    for addr in [
        0,
        START - 4,
        START + 1,
        USER_DATA,
        FLASH_SIZE,
        0x1000_1000,
        usize::MAX,
    ] {
        assert_eq!(f.program_word(addr, 0), Err(Error::Flash));
    }
    for addr in [START - PAGE, START + 4, FLASH_SIZE, 0x1000_1000, usize::MAX] {
        assert_eq!(f.erase_page(addr), Err(Error::Flash));
    }
    for (addr, len) in [
        (0, 0),
        (START - 1, 1),
        (FLASH_SIZE, 1),
        (START, usize::MAX),
        (usize::MAX, 1),
    ] {
        assert_eq!(f.read(addr, len), Err(Error::Flash));
    }
    assert!(f.bus.writes.is_empty());
}

#[test]
fn power_warning_never_overrides_the_nvmc_erratum() {
    for (pofcon, warning) in [(1, 0), (0, 1), (1, 1)] {
        let bus = Mock {
            pofcon,
            warning,
            ..Mock::default()
        };
        assert!(Controller::new(bus).is_err());
        let mut f = Controller::new(Mock::default()).unwrap();
        f.bus.pofcon = pofcon;
        f.bus.warning = warning;
        assert_eq!(f.program_word(START, 0), Err(Error::Flash));
        assert!(f.bus.writes.is_empty());
    }
    for mode in [ERASE, WRITE] {
        let mut f = Controller::new(Mock {
            // A threshold setting by itself does not enable the comparator.
            pofcon: 8,
            warn_on_enable: true,
            ..Mock::default()
        })
        .unwrap();
        let result = if mode == WRITE {
            f.program_word(START, 0)
        } else {
            f.erase_page(START)
        };
        assert_eq!(result, Err(Error::Flash));
        assert_eq!(f.bus.writes, [(CONFIG, mode), (CONFIG, READ)]);
        assert_eq!(f.bus.warning, 1);
        assert!(f.protect_for_app().is_err());
    }
}

#[test]
fn dropped_write_power_stops_even_if_the_controller_is_ready() {
    for mode in [ERASE, WRITE] {
        for allowed in 0..=2 {
            let mut f = Controller::new(Mock::default()).unwrap();
            f.bus.deny_after.set(Some(allowed));
            let result = if mode == WRITE {
                f.program_word(START, 0)
            } else {
                f.bus.memory[START] = 0;
                f.erase_page(START)
            };
            assert_eq!(result, Err(Error::Flash));
            assert_eq!(f.bus.config, READ);
            assert_eq!(f.bus.writes.len(), [0, 2, 3][allowed]);
            let changed = f.bus.memory[START] == if mode == ERASE { 0xff } else { 0 };
            assert_eq!(changed, allowed == 2);
            assert!(f.bus.write_power());
            assert!(f.read(START, 4).is_err());
            assert!(f.erase_page(START).is_err());
            assert!(f.program_word(START + 4, 0).is_err());
            assert_eq!(f.bus.writes.len(), [0, 2, 3][allowed]);
            assert!(f.protect_for_app().is_err());
        }
    }
}

#[test]
fn full_page_erase_and_single_program_return_to_read_only() {
    let mut f = Controller::new(Mock::default()).unwrap();
    f.bus.memory[START..START + PAGE].fill(0x42);
    assert_eq!(f.program_word(START, 0), Err(Error::Flash));
    f.erase_page(START).unwrap();
    assert!(f.read(START, PAGE).unwrap().iter().all(|&b| b == 0xff));
    f.program_word(START, u32::MAX).unwrap();
    f.program_word(START, 0x12345678).unwrap();
    assert_eq!(f.program_word(START, 0), Err(Error::Flash));
    assert_eq!(f.read(START, 4).unwrap(), &[0x78, 0x56, 0x34, 0x12]);
    assert_eq!(
        f.bus.writes,
        [
            (CONFIG, ERASE),
            (ERASEPAGE, START as u32),
            (CONFIG, READ),
            (CONFIG, WRITE),
            (START, 0x12345678),
            (CONFIG, READ),
        ]
    );
    f.program_word(USER_DATA - 4, 0).unwrap();
    f.erase_page(FLASH_SIZE - PAGE).unwrap();
}

#[test]
fn detect_ignored_program_erase_and_mode_changes() {
    for ignore in [CONFIG, START, ERASEPAGE] {
        let mut f = Controller::new(Mock {
            ignore: Some(ignore),
            ..Mock::default()
        })
        .unwrap();
        let result = if ignore == ERASEPAGE {
            f.bus.memory[START + PAGE - 1] = 0;
            f.erase_page(START)
        } else {
            f.program_word(START, 0)
        };
        assert_eq!(result, Err(Error::Flash));
        assert_eq!(f.bus.config, READ);
        assert_eq!(f.read(START, 4), Err(Error::Flash));
    }
}

#[test]
fn check_reset_acl_before_using_flash() {
    for i in 0..8 {
        for field in 0..3 {
            let mut bus = Mock::default();
            bus.acl[4 * i + field] = 1;
            assert!(Controller::new(bus).is_err());
        }
    }
}

#[test]
fn only_dispatch_with_the_complete_write_protected_map() {
    let mut device = Controller::new(Mock::default()).unwrap();
    device.program_word(START, 0x12345678).unwrap();
    device.protect_for_app().unwrap();
    for offset in [4, 8, 16, 20, 24] {
        let bus = Mock {
            ignore: Some(ACL + offset),
            ..Mock::default()
        };
        let device = Controller::new(bus).unwrap();
        assert_eq!(device.protect_for_app(), Err(Error::Flash));
    }
    let mut device = Controller::new(Mock::default()).unwrap();
    device.bus.config = ERASE;
    assert_eq!(device.protect_for_app(), Err(Error::Flash));
}

#[test]
fn interrupted_second_install_boots_the_previous_slot_after_reset() {
    let key = [42; 32];
    let image = |slot: Slot, version| {
        let mut app = [0; 10];
        app[..4].copy_from_slice(&0x20040000u32.to_le_bytes());
        app[4..8].copy_from_slice(&(slot.vectors() + 9).to_le_bytes());
        app[8..].copy_from_slice(&[0xfe, 0xe7]);
        let header = sign_header(&key, slot, version, &app).unwrap();
        [header.as_slice(), &app].concat()
    };
    let mut f = Controller::new(Mock::default()).unwrap();
    enroll(&mut f, &key).unwrap();
    install(&mut f, &image(Slot::A, 1)).unwrap();
    assert!(matches!(boot(&mut f,false),Ok(Action::Boot(app)) if app.trial));
    confirm(&mut f, Slot::A, 1).unwrap();
    f.bus.cut = Some(JOURNAL);
    assert_eq!(install(&mut f, &image(Slot::B, 2)), Err(Error::Flash));
    assert_eq!(f.read(START, 4), Err(Error::Flash));
    let mut restarted = Controller::new(Mock {
        memory: f.bus.memory,
        ..Mock::default()
    })
    .unwrap();
    assert!(
        matches!(boot(&mut restarted,false),Ok(Action::Boot(app)) if !app.trial && app.slot == Slot::A && app.version == 1)
    );
}

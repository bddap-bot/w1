use w1_bsp::{
    buttons::{Buttons, Key::*},
    ir::Command,
};

#[test]
fn bounces_holds_and_chords_preserve_other_keys() {
    let mut keys = Buttons::default();
    for (ms, down) in [(0, true), (3, false), (5, true), (24, true)] {
        let event = keys.sample(ms, [down, false, false]);
        assert!(!event.pressed(One));
    }
    let event = keys.sample(25, [true, true, true]);
    assert!(event.pressed(One) && keys.held(One));
    assert!(!event.pressed(Two));
    let event = keys.sample(45, [true, true, true]);
    assert!(event.pressed(Two) && event.pressed(Three));
    assert!(!event.pressed(One));
    assert!(!event.double_pressed(Three));
    keys.sample(60, [false, false, false]);
    let released = keys.sample(80, [false, false, false]);
    assert!(released.released(One) && released.released(Two) && released.released(Three));
    assert!(!keys.held(One));
}

#[test]
fn double_press_window_crosses_timer_wrap_and_consumes_pairs() {
    for gap in [399, 400, 401] {
        let mut keys = Buttons::default();
        let mut sample =
            |dt, down| keys.sample((u32::MAX - 123).wrapping_add(dt), [down, false, false]);
        sample(0, true);
        assert!(sample(20, true).pressed(One));
        sample(30, false);
        sample(50, false);
        sample(gap, true);
        assert_eq!(sample(gap + 20, true).double_pressed(One), gap <= 400);
        sample(gap + 30, false);
        sample(gap + 50, false);
        sample(gap + 90, true);
        assert_eq!(sample(gap + 110, true).double_pressed(One), gap > 400);
    }
}

#[test]
fn nec_pulse_vector_and_complements() {
    let code = Command {
        address: 1,
        command: 0x80,
    };
    let mut pulses = code.encode();
    assert_eq!(&pulses[..6], &[9000, 4500, 562, 1688, 562, 563]);
    assert_eq!(pulses[19], 563);
    assert_eq!(pulses[49], 1688);
    assert_eq!(pulses[65], 563);
    assert_eq!(pulses.iter().map(|&n| u32::from(n)).sum::<u32>(), 68_062);
    assert_eq!(Command::decode(&pulses), Some(code));
    for len in 0..67 {
        assert_eq!(Command::decode(&pulses[..len]), None);
    }
    pulses[8] = 600;
    assert_eq!(Command::decode(&pulses), Some(code));
    for bit in 0..32 {
        let mut corrupt = pulses;
        let space = &mut corrupt[3 + bit * 2];
        *space = if *space > 1000 { 563 } else { 1688 };
        assert_eq!(Command::decode(&corrupt), None);
    }
    for index in 0..67 {
        let mut corrupt = pulses;
        corrupt[index] = 0;
        assert_eq!(Command::decode(&corrupt), None);
    }
}

#[test]
fn all_short_nec_commands_round_trip() {
    for address in 0..=255 {
        for command in 0..=255 {
            let code = Command { address, command };
            assert_eq!(Command::decode(&code.encode()), Some(code));
        }
    }
}

#[test]
fn port_and_local_bit_number_are_distinct() {
    use w1_bsp::pins::{LCD_SCLK, LCD_VCOM};
    assert_eq!(
        (LCD_SCLK.pad, LCD_SCLK.psel(), LCD_SCLK.mask()),
        (20, 4, 16)
    );
    assert_eq!(
        (LCD_VCOM.pad, LCD_VCOM.psel(), LCD_VCOM.mask()),
        (26, 41, 512)
    );
}

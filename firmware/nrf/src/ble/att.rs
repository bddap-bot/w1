//! One fixed ATT bearer. Each reply fits even a legacy 27-byte LL payload.
use super::Service;

fn le(bytes: &[u8]) -> u16 {
    u16::from_le_bytes([bytes[0], bytes[1]])
}

fn error(op: u8, handle: u16, code: u8, out: &mut [u8]) -> usize {
    let [lo, hi] = handle.to_le_bytes();
    out[..5].copy_from_slice(&[1, op, lo, hi, code]);
    5
}

// GAP (name, appearance), GATT, then the application's service.
// Return one item at a time so 16-bit and 128-bit UUIDs never mix.
const SERVICES: [(u8, u8, u8); 3] = [(1, 5, 0), (6, 6, 1), (7, 13, 2)];
const CHARACTERISTICS: [(u8, u8, u8); 5] =
    [(2, 2, 0), (4, 2, 1), (8, 2, 2), (10, 2, 3), (12, 8, 4)];

pub(super) fn reply(
    service: &mut impl Service,
    mtu: &mut usize,
    req: &[u8],
    out: &mut [u8],
) -> usize {
    let Some(&op) = req.first() else { return 0 };
    if op & 0x40 != 0 {
        return 0;
    } // commands never receive a response
    if req.len() < 3 || req.len() > *mtu {
        return error(op, 0, 4, out);
    }
    let start = le(&req[1..]);
    if op == 2 && req.len() == 3 {
        *mtu = usize::from(start.clamp(23, 247));
        out[..3].copy_from_slice(&[3, 247, 0]);
        return 3;
    }
    if start == 0 {
        return error(op, start, 1, out);
    }
    let uuid = service.uuid();
    match op {
        0x10 | 8 | 4 | 6 if req.len() >= 5 => {
            let end = le(&req[3..]);
            if end < start {
                return error(op, start, 1, out);
            }
            let in_range = |h: u8| (start..=end).contains(&u16::from(h));
            let kind = &req[5..];
            if (op == 0x10 && kind == [0, 0x28]) || (op == 6 && kind.starts_with(&[0, 0x28])) {
                for (first, last, index) in SERVICES {
                    let standard = [index, 0x18];
                    let id: &[u8] = if index == 2 { &uuid } else { &standard };
                    if !in_range(first) {
                        continue;
                    }
                    if op == 6 {
                        if &kind[2..] != id {
                            continue;
                        }
                        out[..5].copy_from_slice(&[7, first, 0, last, 0]);
                        return 5;
                    }
                    out[..6].copy_from_slice(&[17, 4 + id.len() as u8, first, 0, last, 0]);
                    out[6..6 + id.len()].copy_from_slice(id);
                    return 6 + id.len();
                }
            } else if op == 8 && kind == [3, 0x28] {
                for (handle, flags, index) in CHARACTERISTICS {
                    if !in_range(handle) {
                        continue;
                    }
                    let standard = [index, 0x2a];
                    let mut custom = uuid;
                    custom[12] = custom[12].wrapping_add(index.wrapping_sub(1));
                    let id: &[u8] = if index >= 2 { &custom } else { &standard };
                    out[..7].copy_from_slice(&[
                        9,
                        5 + id.len() as u8,
                        handle,
                        0,
                        flags,
                        handle + 1,
                        0,
                    ]);
                    out[7..7 + id.len()].copy_from_slice(id);
                    return 7 + id.len();
                }
            }
            error(op, start, 10, out)
        }
        10 if req.len() == 3 => {
            out[0] = 11;
            match start {
                3 => {
                    out[1..3].copy_from_slice(b"W1");
                    3
                }
                5 => {
                    out[1..3].copy_from_slice(&[0x40, 0]);
                    3
                }
                9 | 11 => {
                    out[1..17].copy_from_slice(&service.read(start == 11));
                    17
                }
                _ => error(op, start, 2, out),
            }
        }
        18 if start == 13 => {
            if !service.write(&req[3..]) {
                return error(op, start, 0x80, out);
            }
            out[0] = 19;
            1
        }
        18 => error(op, start, 3, out),
        _ => error(op, start, 6, out),
    }
}

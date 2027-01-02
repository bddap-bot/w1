//! Host utility for W1 application packages. No physical device access.
#![forbid(unsafe_code)]

use std::{
    env,
    error::Error,
    fs::{File, OpenOptions},
    io::{self, IsTerminal, Read, Write},
    process::ExitCode,
};
use w1_recovery::{
    boot, confirm, enroll, inspect, install, owner, sign_header, transport::Session, verify,
    Action, SimFlash, Slot, HEADER, MAX_PAYLOAD,
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

const HELP: &str = "W1 image tools
  w1 owner
  w1 sign <a|b> <version> <app.bin> <image.w1>
  w1 time <nonce-hex> <local-seconds-since-midnight>
  w1 transfer <nonce-hex> <a|b> <version> <app.bin>
  w1 info <image.w1>
  w1 verify <public-key-hex> <a|b> <exclusive-floor> <image.w1>
  w1 demo <app-a.bin> <app-b.bin>

Pipe a w1d: credential to owner, time, transfer or sign on stdin. Use 64 lowercase hex digits.
Link A at 0x40200, B at 0x90200. Versions start at 1. The initial floor is 0.
Demo runs entirely in memory with a public test key.";

fn slot(label: &str) -> Result<Slot> {
    match label {
        "a" => Ok(Slot::A),
        "b" => Ok(Slot::B),
        _ => Err("choose slot a or b".into()),
    }
}

fn number(label: &str) -> Result<u32> {
    if !label.bytes().all(|b| b.is_ascii_digit()) {
        return Err("expected an unsigned decimal number".into());
    }
    Ok(label.parse()?)
}

fn key<const N: usize>(hex: &[u8]) -> Result<[u8; N]> {
    let mut bytes = [0; N];
    if hex.len() != 2 * N
        || !hex
            .iter()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(b))
    {
        return Err(format!("expected exactly {} lowercase hexadecimal digits", 2 * N).into());
    }
    for (out, pair) in bytes.iter_mut().zip(hex.chunks_exact(2)) {
        *out = u8::from_str_radix(std::str::from_utf8(pair)?, 16)?;
    }
    Ok(bytes)
}

fn credential() -> Result<[u8; 32]> {
    let input = io::stdin();
    if input.is_terminal() {
        return Err("pipe the credential on stdin to avoid terminal echo".into());
    }
    let mut data = Vec::with_capacity(70);
    input.lock().take(71).read_to_end(&mut data)?;
    let line = data
        .strip_suffix(b"\r\n")
        .or_else(|| data.strip_suffix(b"\n"))
        .unwrap_or(&data);
    let secret = key(line
        .strip_prefix(b"w1d:")
        .ok_or("expected a w1d: credential on stdin")?)?;
    if secret == [0; 32] || secret == [255; 32] {
        return Err("invalid enrollment seed".into());
    }
    Ok(secret)
}

fn read(path: &str, limit: usize) -> Result<Vec<u8>> {
    let mut data = Vec::new();
    File::open(path)?
        .take((limit + 1) as u64)
        .read_to_end(&mut data)?;
    if data.len() > limit {
        return Err("input is larger than the available slot".into());
    }
    Ok(data)
}

fn package(seed: &[u8; 32], slot: Slot, version: u32, data: &[u8]) -> Result<Vec<u8>> {
    let header = sign_header(seed, slot, version, data)?;
    let image = [header.as_slice(), data].concat();
    verify(&image, &owner(seed), slot, 0)?;
    Ok(image)
}

fn check_boot(flash: &mut SimFlash, slot: Slot, version: u32, trial: bool) -> Result<()> {
    let Action::Boot(app) = boot(flash, false)? else {
        return Err("simulator did not select an application".into());
    };
    if (app.slot, app.version, app.trial) != (slot, version, trial) {
        return Err("unexpected simulated boot".into());
    }
    println!(
        "Slot {slot:?} v{version} {}",
        if trial { "trial" } else { "confirmed" }
    );
    Ok(())
}

fn demo(a: &str, b: &str) -> Result<()> {
    let seed = std::array::from_fn(|i| i as u8);
    let initial = package(&seed, Slot::A, 1, &read(a, MAX_PAYLOAD)?)?;
    let other = read(b, MAX_PAYLOAD)?;
    let trial = package(&seed, Slot::B, 2, &other)?;
    let mut flash = SimFlash::default();
    println!("In-memory recovery simulation with a public test credential");
    enroll(&mut flash, &seed)?;
    install(&mut flash, &initial)?;
    check_boot(&mut flash, Slot::A, 1, true)?;
    confirm(&mut flash, Slot::A, 1)?;
    let mut interrupted = Session::new(&mut flash);
    for chunk in trial[..HEADER + other.len() / 2].chunks(20) {
        interrupted.write(chunk)?;
    }
    interrupted.abort();
    println!("Interrupted halfway through B");
    check_boot(&mut flash, Slot::A, 1, false)?;
    let mut transfer = Session::new(&mut flash);
    for chunk in trial.chunks(20) {
        transfer.write(chunk)?;
    }
    transfer.finish()?;
    check_boot(&mut flash, Slot::B, 2, true)?;
    println!("Simulated reset before B reported healthy");
    check_boot(&mut flash, Slot::A, 1, false)?;
    install(&mut flash, &package(&seed, Slot::B, 3, &other)?)?;
    check_boot(&mut flash, Slot::B, 3, true)?;
    confirm(&mut flash, Slot::B, 3)?;
    check_boot(&mut flash, Slot::B, 3, false)
}

fn run(args: &[&str]) -> Result<()> {
    match args {
        [] | ["--help"] | ["-h"] => println!("{HELP}"),
        ["time", nonce, seconds] => {
            let frame = w1_recovery::gatt::clock_frame(
                &credential()?,
                &key(nonce.as_bytes())?,
                number(seconds)?,
            )?;
            io::stdout().write_all(&frame)?;
        }
        ["owner"] => {
            for byte in owner(&credential()?) {
                print!("{byte:02x}");
            }
            println!();
        }
        ["sign", target, version, app, output] => {
            let target = slot(target)?;
            let version = number(version)?;
            let input = read(app, MAX_PAYLOAD)?;
            let image = package(&credential()?, target, version, &input)?;
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(output)?;
            file.write_all(&image)?;
            file.sync_all()?;
            println!(
                "Signed slot {target:?} v{version} ({} payload bytes)",
                input.len()
            );
        }
        ["transfer", nonce, target, version, app] => {
            if io::stdout().is_terminal() {
                return Err("pipe binary output to a transport".into());
            }
            let nonce = key::<16>(nonce.as_bytes())?;
            if nonce == [0; 16] || nonce == [255; 16] {
                return Err("invalid challenge".into());
            }
            let secret = credential()?;
            let image = package(
                &secret,
                slot(target)?,
                number(version)?,
                &read(app, MAX_PAYLOAD)?,
            )?;
            let proof = w1_recovery::gatt::authorize(&secret, &nonce, image[..HEADER].try_into()?);
            let mut output = io::stdout().lock();
            output.write_all(&proof)?;
            output.write_all(&image)?;
        }
        ["info", path] => {
            let info = inspect(&read(path, HEADER + MAX_PAYLOAD)?)?;
            println!(
                "Unverified header, slot {:?} v{} ({} payload bytes, vectors at {:#x})",
                info.slot,
                info.version,
                info.payload_len,
                info.slot.vectors()
            );
        }
        ["verify", public, target, floor, path] => {
            let data = read(path, HEADER + MAX_PAYLOAD)?;
            let app = verify(
                &data,
                &key(public.as_bytes())?,
                slot(target)?,
                number(floor)?,
            )?;
            println!(
                "Verified slot {:?} v{} (SP {:#x}, PC {:#x})",
                app.slot, app.version, app.sp, app.pc
            );
        }
        ["demo", a, b] => demo(a, b)?,
        _ => return Err(HELP.into()),
    }
    Ok(())
}

fn main() -> ExitCode {
    let args: Vec<_> = env::args_os().skip(1).collect();
    let words = args.iter().map(|a| a.to_str()).collect::<Option<Vec<_>>>();
    if let Err(error) = words
        .ok_or_else(|| "expected UTF-8 arguments".into())
        .and_then(|args| run(&args))
    {
        eprintln!("w1: {error}");
        ExitCode::FAILURE
    } else {
        ExitCode::SUCCESS
    }
}

use std::{
    env, fs,
    io::Write,
    path::PathBuf,
    process::{self, Command, Stdio},
};

const FIXTURE: &str = "w1d:000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f";
const PUBLIC: &str = "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8";

// Independent result from Python cryptography's Ed25519PrivateKey.sign.
const SIGNATURE: &str = concat!(
    "ba2ce97b16fd6e681f0dd1fe3e8968c0e8f66feced49d67c7e78f450bc1a6841",
    "425e7e74829fae31892d7b06f466a99ae0c38f22a9572dde97a99b7a4c6e660e"
);

struct Dir(PathBuf);

impl Drop for Dir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

impl Dir {
    fn run(&self, args: &[&str], input: &str, success: bool) -> String {
        let mut child = Command::new(env!("CARGO_BIN_EXE_w1"))
            .current_dir(&self.0)
            .args(args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .unwrap();
        if let Err(e) = child.stdin.take().unwrap().write_all(input.as_bytes()) {
            assert!(!success && e.kind() == std::io::ErrorKind::BrokenPipe);
        }
        let output = child.wait_with_output().unwrap();
        let text = String::from_utf8([output.stdout, output.stderr].concat()).unwrap();
        assert!(!text.contains(&FIXTURE[4..]));
        assert_eq!(output.status.success(), success, "{text}");
        text
    }
}

#[test]
fn cli_roundtrip_and_failures() {
    let path = env::temp_dir().join(format!("w1-commands-{}", process::id()));
    fs::create_dir(&path).unwrap();
    let dir = Dir(path);
    fs::write(dir.0.join("a.bin"), [0, 0, 4, 32, 9, 2, 4, 0, 254, 231]).unwrap();
    fs::write(dir.0.join("b.bin"), [0, 0, 4, 32, 9, 2, 9, 0, 254, 231]).unwrap();
    for bad in [
        "",
        &FIXTURE[4..],
        &FIXTURE[..67],
        &FIXTURE.to_uppercase(),
        &format!("{FIXTURE}\n\n"),
        &format!("{FIXTURE}\r\nx"),
        &format!("{FIXTURE}x"),
        &format!("w1d:{}", "00".repeat(32)),
        &format!("w1d:{}", "zz".repeat(32)),
    ] {
        dir.run(&["owner"], bad, false);
    }
    let public = dir.run(&["owner"], FIXTURE, true);
    assert_eq!(public.trim(), PUBLIC);
    assert_eq!(dir.run(&["owner"], &format!("{FIXTURE}\r\n"), true), public);
    let sign = ["sign", "a", "1", "a.bin", "a.w1"];
    dir.run(&sign, &format!("{FIXTURE}\n"), true);
    let path = dir.0.join("a.w1");
    let mut bytes = fs::read(&path).unwrap();
    assert_eq!(bytes.len(), 522);
    let signature = bytes[..64]
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect::<String>();
    assert_eq!(signature, SIGNATURE);
    dir.run(&sign, FIXTURE, false);
    assert_eq!(fs::read(&path).unwrap(), bytes);
    for (slot, version) in [("a", "0"), ("a", "4294967296"), ("b", "1"), ("x", "1")] {
        dir.run(
            &["sign", slot, version, "a.bin", "wrong.w1"],
            FIXTURE,
            false,
        );
    }
    assert!(!dir.0.join("wrong.w1").exists());
    assert!(dir.run(&["info", "a.w1"], "", true).contains("Unverified"));
    let verify = ["verify", PUBLIC, "a", "0", "a.w1"];
    assert!(dir.run(&verify, "", true).contains("Verified slot A v1"));
    dir.run(&["verify", PUBLIC, "a", "1", "a.w1"], "", false);
    dir.run(&["verify", PUBLIC, "b", "0", "a.w1"], "", false);
    bytes[512] ^= 1;
    fs::write(&path, &bytes).unwrap();
    dir.run(&verify, "", false);
    fs::write(&path, &bytes[..500]).unwrap();
    dir.run(&["info", "a.w1"], "", false);
    let report = dir.run(&["demo", "a.bin", "b.bin"], "", true);
    assert!(report.contains("Interrupted halfway"));
    assert!(report.contains("Slot B v3 confirmed"));
}

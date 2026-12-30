import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

root = Path(__file__).resolve().parent
output = root / "target" / "renode"
reports = root.parent / "checks"
reports.mkdir(exist_ok=True)
if not (output / "verifier.bin").is_file():
    raise SystemExit("Run bash build.sh first.")
os.chdir(output)
# Only test keys. A real enrolled device must use its own trusted public key.
k = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
owner = k.public_key().public_bytes_raw()


def sign(payload, v=7, target=b"W1C-APP1"):
    m = target + struct.pack("<III", len(payload), v, 0x40000) + bytes(44) + payload
    return k.sign(m) + m


app = Path("app.bin").read_bytes()
valid = sign(app)
cases = [
    ("signed", valid, 0, 2),
    ("bad_image", valid[:-1] + bytes([valid[-1] ^ 1]), 0, 3),
    ("old", sign(app, 6), 0, 3),
    ("wrong_target", sign(app, 7, b"OTHER123"), 0, 3),
    ("invalid_sp", sign(bytes(4) + app[4:]), 0, 3),
    ("invalid_pc", sign(app[:4] + bytes(4) + app[8:]), 0, 3),
    ("recovery", valid, 4, 1),
    ("pending_wipe", valid, 31, 4),
    ("confirmed_wipe", valid, 2, 5),
    ("unenrolled", valid, 8, 6),
    ("trial_failed", valid, 16, 7),
    ("blank", bytes([255]) * 160, 0, 3),
    ("bad_signature", bytes([valid[0] ^ 1]) + valid[1:], 0, 3),
]
renode = shutil.which("renode")
if not renode:
    raise SystemExit("Put renode on PATH before running this test.")
repl = Path(renode).resolve().parent / "platforms/cpus/nrf52840.repl"
if os.environ.get("W1_RENODE_MODEL"):
    repl = Path(os.environ["W1_RENODE_MODEL"])
if not repl.is_file():
    raise SystemExit("Set W1_RENODE_MODEL to the full path of Renode's nrf52840.repl.")
# Skip optional SVD metadata so the emulator can run offline.
Path("model.repl").write_text(
    "\n".join(l for l in repl.read_text().splitlines() if "ApplySVD" not in l) + "\n"
)
cmd = (
    "mach create\nmachine LoadPlatformDescription @"
    + str(Path("model.repl").resolve())
    + "\n"
)
for i, (name, data, flags, expected) in enumerate(cases):
    f = Path("test" + str(i) + ".bin")
    f.write_bytes(
        Path("verifier.bin").read_bytes().ljust(0x38000, b"\xff")
        + owner
        + bytes(0x8000 - 32)
        + data
    )
    cmd += f"""machine Reset
sysbus LoadBinary @{f.resolve()} 0
sysbus WriteDoubleWord 0x20000000 {flags}
sysbus WriteDoubleWord 0x20000004 0
sysbus WriteDoubleWord 0x20000008 0
emulation RunFor "0.30"
sysbus ReadDoubleWord 0x20000004
sysbus ReadDoubleWord 0x20000008
"""
Path("run.resc").write_text(cmd + "quit\n")
r = subprocess.run(
    ["renode", "--plain", "--disable-xwt", "--console", "run.resc"],
    stdin=subprocess.DEVNULL,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    timeout=150,
)
Path("raw.log").write_bytes(r.stdout)
# Renode logs from another thread and can split a printed value.
printed = re.sub(rb"\[\d\d:\d\d:[\d.]+\] \[\w+\] .*\n", b"", r.stdout)
ans = [int(x, 16) for x in re.findall(rb"(?m)^\r*(0x[0-9a-fA-F]{8})\s*$", printed)]
r.check_returncode()
if len(ans) != len(cases) * 2:
    raise RuntimeError(f"Unexpected response {ans}. See raw.log.")
fail = 0
with (reports / "renode.txt").open("w") as out:
    for i, (name, _, _, ex) in enumerate(cases):
        a, b = ans[2 * i : 2 * i + 2]
        ok = a == ex and b == (0x57414354 if ex == 2 else 0)
        print(name, ex, a, hex(b), "PASS" if ok else "FAIL", file=out)
        fail += not ok
if fail:
    raise RuntimeError(f"Failed {fail} checks. See renode.txt.")
print(f"Passed all {len(cases)} simulated boot checks.")

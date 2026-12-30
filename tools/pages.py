"""Stage the exact released viewer files for GitHub Pages or local preview."""
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
dist = root / "dist"
site = dist / "pages"
labs = dist / "W1C-Labs.zip"
digest = sha256(labs.read_bytes()).hexdigest()
if f"{digest}  {labs.name}" not in (dist / "SHA256SUMS.txt").read_text().splitlines():
    raise SystemExit("Release checksum missing or incorrect for W1C-Labs.zip")

site.mkdir(exist_ok=False)
copyfile(root / "site/index.html", site / "index.html")
with ZipFile(labs) as archive:
    for member, output in [
        ("assembly.jpg", "assembly.jpg"),
        ("W1C-Watch-Lab.html", "watch/index.html"),
        ("W1C-Power-Lab.html", "power/index.html"),
    ]:
        target = site / output
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(archive.read(member))

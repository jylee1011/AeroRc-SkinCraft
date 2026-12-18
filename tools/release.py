"""Build and verify a tag-specific, self-contained AeroRc-SkinCraft ZIP."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NUMBER = r"(?:0|[1-9][0-9]*)"
TAG = re.compile(rf"v{NUMBER}\.{NUMBER}\.{NUMBER}(?:-(?:alpha|beta|rc)\.{NUMBER})?")
DOCS = ("README.md", "SKIN-DESIGN.md", "HANDOFF.md", "readme.txt")
STATIC = (*DOCS, "BRIEF.md", "CHANGELOG.md", "DESIGN-INPUT.md", "requirements.txt",
          "aircraft.py", "bridge.py", "verify_delivery.py",
          ".agents/skills/aerorc-skincraft/SKILL.md", "docs/bell.png", "docs/a4f.png")
MODELS = ("bell", "a4f", "f104", "f4u", "mig15")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def version(tag):
    require(TAG.fullmatch(tag), "Expected vX.Y.Z or vX.Y.Z-{alpha,beta,rc}.N")
    return tag[1:]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def filenames(tag):
    name = f"AeroRc-SkinCraft-{version(tag)}.zip"
    return name, name + ".sha256"


def payload(tag):
    ver = version(tag)
    paths = [ROOT / f for f in STATIC]
    paths += list((ROOT / "rc_cad").glob("*.py"))
    paths += list((ROOT / "examples").glob("*.json"))
    data = {}
    for path in paths:
        require(path.resolve() == path and path.is_file(), f"Unexpected release path: {path}")
        data[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    # Only replace release identifiers. Keep historical measurements and engine version.
    patterns = {
        "aircraft.py": rb"(?m)^release='[^']+'",
        "bridge.py": rb"clientInfo=dict\(name='aerorc-skincraft',version='[^']+'",
    }
    for file, pattern in patterns.items():
        matches = list(re.finditer(pattern, data[file]))
        require(len(matches) == 1, f"Expected one version in {file}")
        old = matches[0].group()
        data[file] = data[file].replace(old, old.rsplit(b"'", 2)[0] + b"'" + ver.encode() + b"'")
    for file in DOCS:
        data[file], n = re.subn(rb"^(# )?AeroRc-SkinCraft \d+\.\d+\.\d+(?:-[\w.]+)?",
                                rb"\1AeroRc-SkinCraft " + ver.encode(), data[file], count=1)
        require(n == 1, f"Check title of {file}")
    manifest = {k: sha(v) for k, v in sorted(data.items())}
    data["SHA256.json"] = json.dumps(manifest, indent=2).encode()
    return data


def archive(tag):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, content in sorted(payload(tag).items()):
            z.writestr(zipfile.ZipInfo(name), content, compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def verify(tag, folder, smoke=True):
    name, sidecar = filenames(tag)
    require({f.name for f in folder.iterdir()} == {name, sidecar}, "Expected two release files")
    raw = (folder / name).read_bytes()
    digest = sha(raw)
    require((folder / sidecar).read_bytes() == f"{digest}  {name}\n".encode(), "Wrong SHA-256")
    expected = payload(tag)
    with zipfile.ZipFile(io.BytesIO(raw)) as z, tempfile.TemporaryDirectory() as tmp:
        require(sorted(z.namelist()) == sorted(expected), "Wrong ZIP file list")
        require(z.testzip() is None, "ZIP CRC error")
        for file, content in expected.items():
            require(z.read(file) == content, f"Unexpected file content: {file}")
            if file.endswith(".py"):
                compile(content, file, "exec")
        if smoke:
            tool = Path(tmp) / "tool"
            z.extractall(tool)
            def cli(*args):
                return subprocess.check_output([sys.executable, "-B", "aircraft.py", *args], cwd=tool)
            require(cli("doctor").startswith(f"AeroRc-SkinCraft {version(tag)} ".encode()), "CLI version")
            for model in MODELS:
                project = Path(tmp) / model
                cli("init", project, "--example", model)
                cli("validate", project)
                record = json.loads((project / "project.json").read_bytes())
                require(record["created_with"] == version(tag), "Wrong project version")
    print(f"Verified {name} ({len(expected)} files) SHA-256 {digest}")
    return digest


def build(tag, folder):
    name, sidecar = filenames(tag)
    raw = archive(tag)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / name).write_bytes(raw)
    (folder / sidecar).write_bytes(f"{sha(raw)}  {name}\n".encode())
    verify(tag, folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "verify"])
    parser.add_argument("tag")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    (build if args.action == "build" else verify)(args.tag, args.folder)

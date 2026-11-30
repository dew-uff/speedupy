"""Build the wheels of SpeeduPy: one per platform of native/manifest.json, and a generic one.

Usage: python .github/scripts/build-wheels.py <out-dir>

1. `uv build --wheel` builds the generic wheel, `py3-none-any`. It carries no
   native binary: `[tool.uv.build-backend] wheel-exclude` in pyproject.toml
   leaves `native_lib/` out. pip installs it where no platform wheel fits, and
   there only the portable hashes (md5, xxhash) work.
2. For each platform folder of the manifest, a copy of the generic wheel is
   rewritten into a platform wheel. uv_build makes only pure wheels, and the
   binaries are not compiled by this build (native.yml builds them), so the
   rewrite is the whole difference between the two:
   - the folder's binaries go in `speedupy/native_lib/<folder>/`, each checked
     against the sha256 of the manifest, with `native/NOTICE` beside them (the
     licenses of their third-party sources);
   - `WHEEL` says `Root-Is-Purelib: false` and `Tag: py3-none-<platform_tag>`,
     the tag of the manifest; the `wheels` job of CI runs `auditwheel show` on
     the Linux wheels to check it;
   - `RECORD` is written again with the sha256 and size of every file;
   - the file is named for the tag, as the wheel format requires.
   Every other file is copied byte for byte, with its zip entry's date, so
   the same inputs give the same wheels. `LICENSE` is in every wheel, in
   `.dist-info/licenses/`, where uv_build puts it.

The script uses the standard library only. test/test_build_wheels.py tests the
rewrite.
"""

import base64
import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "native" / "manifest.json"
LIBRARY_ROOT = ROOT / "src" / "speedupy" / "native_lib"
NOTICE = ROOT / "native" / "NOTICE"
GENERIC_SUFFIX = "-py3-none-any.whl"
PACKAGE_LIB = "speedupy/native_lib"


def _record_row(name, data):
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
    return [name, f"sha256={digest.decode()}", str(len(data))]


def _wheel_metadata(text, tag):
    """WHEEL of the generic wheel, for a platform wheel of ``tag``."""
    lines = []
    for line in text.splitlines():
        key = line.partition(":")[0]
        if key == "Root-Is-Purelib":
            lines.append("Root-Is-Purelib: false")
        elif key == "Tag":
            if not any(old.startswith("Tag:") for old in lines):
                lines.append(f"Tag: py3-none-{tag}")
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def _binaries(folder, entry, library_root):
    """The folder's binaries, as the manifest lists them, sha256 checked."""
    listed = entry["binaries"]
    found = {p.name for p in (library_root / folder).iterdir() if p.is_file()}
    if found != set(listed):
        sys.exit(
            f"{library_root / folder}: the manifest lists {sorted(listed)}, "
            f"the folder holds {sorted(found)}"
        )
    binaries = {}
    for name, binary in sorted(listed.items()):
        data = (library_root / folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != binary["sha256"]:
            sys.exit(f"{folder}/{name}: its sha256 is not the manifest's")
        binaries[name] = data
    return binaries


def platform_wheel(generic, folder, manifest, library_root, notice, out_dir):
    """Write the wheel of ``folder`` from the generic wheel; return its path."""
    generic = Path(generic)
    if not generic.name.endswith(GENERIC_SUFFIX):
        sys.exit(f"{generic.name}: not a py3-none-any wheel")
    entry = manifest["platforms"][folder]
    tag = entry["platform_tag"]
    binaries = _binaries(folder, entry, Path(library_root))
    path = Path(out_dir) / generic.name.replace(GENERIC_SUFFIX, f"-py3-none-{tag}.whl")

    with zipfile.ZipFile(generic) as source:
        infos = source.infolist()
        if any(info.filename.startswith(PACKAGE_LIB) for info in infos):
            sys.exit(f"{generic.name}: the generic wheel carries native_lib/")
        records = [i for i in infos if i.filename.endswith(".dist-info/RECORD")]
        if len(records) != 1:
            sys.exit(f"{generic.name}: expected one .dist-info/RECORD")
        record_name = records[0].filename
        date_time = infos[0].date_time

        files = []  # (ZipInfo, bytes), in the order they are written
        for info in infos:
            if info.filename == record_name:
                continue
            data = source.read(info)
            if info.filename.endswith(".dist-info/WHEEL"):
                data = _wheel_metadata(data.decode(), tag).encode()
            files.append((info, data))

    for name, data in [*binaries.items(), ("NOTICE", Path(notice).read_bytes())]:
        info = zipfile.ZipInfo(f"{PACKAGE_LIB}/{folder}/{name}", date_time)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        files.append((info, data))

    # RECORD lists files only: uv_build also writes directory entries, and
    # auditwheel opens every path that RECORD names.
    rows = [_record_row(i.filename, data) for i, data in files if not i.is_dir()]
    rows.append([record_name, "", ""])
    record = io.StringIO()
    csv.writer(record, lineterminator="\n").writerows(rows)
    record_info = zipfile.ZipInfo(record_name, date_time)
    record_info.compress_type = zipfile.ZIP_DEFLATED
    record_info.external_attr = 0o644 << 16

    with zipfile.ZipFile(path, "w") as target:
        for info, data in files:
            target.writestr(info, data)
        target.writestr(record_info, record.getvalue())
    return path


def platform_wheels(generic, manifest, library_root, notice, out_dir):
    """One platform wheel per folder of the manifest."""
    return [
        platform_wheel(generic, folder, manifest, library_root, notice, out_dir)
        for folder in sorted(manifest["platforms"])
    ]


def build_generic(out_dir):
    """`uv build --wheel` into ``out_dir``; return the generic wheel."""
    with tempfile.TemporaryDirectory() as build_dir:
        subprocess.run(
            ["uv", "build", "--wheel", "--out-dir", build_dir], cwd=ROOT, check=True
        )
        (built,) = Path(build_dir).glob("*.whl")
        return Path(shutil.copy2(built, Path(out_dir) / built.name))


def main(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    generic = build_generic(out_dir)
    wheels = [
        generic,
        *platform_wheels(generic, manifest, LIBRARY_ROOT, NOTICE, out_dir),
    ]
    for wheel in wheels:
        print(f"{hashlib.sha256(wheel.read_bytes()).hexdigest()}  {wheel.name}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])

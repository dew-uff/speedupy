"""The rewrite of the generic wheel into one wheel per platform (#176).

These tests build a small generic wheel, binaries and a manifest in tmp_path
and never call `uv build` (it would fetch the backend): the `wheels` job of CI
builds the real wheels and installs each one on its platform.
"""

import base64
import csv
import hashlib
import importlib.util
import io
import tomllib
import zipfile
from pathlib import Path

import pytest
from packaging.utils import parse_wheel_filename

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "build-wheels.py"

DIST_INFO = "speedupy-1.7.0.dist-info"
GENERIC_FILES = {
    "speedupy/__init__.py": b"# the package\n",
    "speedupy/speedupy.py": b"def deterministic(f):\n    return f\n",
    f"{DIST_INFO}/METADATA": b"Metadata-Version: 2.4\nName: speedupy\nVersion: 1.7.0\n",
    f"{DIST_INFO}/WHEEL": (
        b"Wheel-Version: 1.0\nGenerator: uv 0.13.6\n"
        b"Root-Is-Purelib: true\nTag: py3-none-any\n"
    ),
    f"{DIST_INFO}/entry_points.txt": b"[console_scripts]\nspeedupy-setup = x:main\n",
    f"{DIST_INFO}/licenses/LICENSE": b"MIT License\n",
}
BINARIES = {
    "linux-x86_64": {"liba5hash.so": b"\x7fELF a5", "libmuseair.so": b"\x7fELF muse"},
    "windows-amd64": {"a5hash.dll": b"MZ a5", "museair.dll": b"MZ muse"},
}
TAGS = {"linux-x86_64": "manylinux_2_28_x86_64", "windows-amd64": "win_amd64"}
NOTICE = b"The licenses of the two sources.\n"


def _load_script():
    spec = importlib.util.spec_from_file_location("build_wheels", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record_line(name, data):
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
    return [name, f"sha256={digest.decode()}", str(len(data))]


def _write_wheel(path, files):
    rows = [_record_line(name, data) for name, data in files.items()]
    rows.append([f"{DIST_INFO}/RECORD", "", ""])
    record = io.StringIO()
    csv.writer(record, lineterminator="\n").writerows(rows)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as wheel:
        # uv_build writes the directories as entries of their own, which RECORD
        # does not list.
        for directory in ("speedupy/", f"{DIST_INFO}/"):
            wheel.writestr(zipfile.ZipInfo(directory, (2026, 11, 29, 0, 0, 0)), b"")
        for name, data in files.items():
            wheel.writestr(zipfile.ZipInfo(name, (2026, 11, 29, 0, 0, 0)), data)
        wheel.writestr(f"{DIST_INFO}/RECORD", record.getvalue())


def _read(path):
    with zipfile.ZipFile(path) as wheel:
        return {name: wheel.read(name) for name in wheel.namelist()}


@pytest.fixture
def build_wheels():
    return _load_script()


@pytest.fixture
def tree(tmp_path):
    """A generic wheel, a native_lib/ of two platforms, a manifest, a NOTICE."""
    generic = tmp_path / "speedupy-1.7.0-py3-none-any.whl"
    _write_wheel(generic, GENERIC_FILES)
    library_root = tmp_path / "native_lib"
    platforms = {}
    for folder, binaries in BINARIES.items():
        (library_root / folder).mkdir(parents=True)
        for name, data in binaries.items():
            (library_root / folder / name).write_bytes(data)
        platforms[folder] = {
            "platform_tag": TAGS[folder],
            "binaries": {
                name: {"sha256": hashlib.sha256(data).hexdigest()}
                for name, data in binaries.items()
            },
        }
    notice = tmp_path / "NOTICE"
    notice.write_bytes(NOTICE)
    out = tmp_path / "out"
    out.mkdir()
    return {
        "generic": generic,
        "manifest": {"platforms": platforms},
        "library_root": library_root,
        "notice": notice,
        "out": out,
    }


def _platform_wheel(build_wheels, tree, folder="linux-x86_64"):
    return build_wheels.platform_wheel(
        tree["generic"],
        folder,
        tree["manifest"],
        tree["library_root"],
        tree["notice"],
        tree["out"],
    )


def test_the_platform_wheel_is_named_for_its_platform_tag(build_wheels, tree):
    wheel = _platform_wheel(build_wheels, tree)

    assert wheel.name == "speedupy-1.7.0-py3-none-manylinux_2_28_x86_64.whl"
    _name, _version, _build, tags = parse_wheel_filename(wheel.name)
    assert {str(tag) for tag in tags} == {"py3-none-manylinux_2_28_x86_64"}


def test_the_wheel_metadata_declares_the_tag_and_platlib(build_wheels, tree):
    wheel = _platform_wheel(build_wheels, tree)

    lines = _read(wheel)[f"{DIST_INFO}/WHEEL"].decode().splitlines()
    assert lines == [
        "Wheel-Version: 1.0",
        "Generator: uv 0.13.6",
        "Root-Is-Purelib: false",
        "Tag: py3-none-manylinux_2_28_x86_64",
    ]


def test_the_platform_wheel_carries_only_its_binaries_and_the_notice(
    build_wheels, tree
):
    files = _read(_platform_wheel(build_wheels, tree))

    native = {name: data for name, data in files.items() if "native_lib" in name}
    assert native == {
        "speedupy/native_lib/linux-x86_64/liba5hash.so": b"\x7fELF a5",
        "speedupy/native_lib/linux-x86_64/libmuseair.so": b"\x7fELF muse",
        "speedupy/native_lib/linux-x86_64/NOTICE": NOTICE,
    }


def test_every_other_file_is_the_generic_wheels(build_wheels, tree):
    files = _read(_platform_wheel(build_wheels, tree))

    for name, data in GENERIC_FILES.items():
        if not name.endswith("/WHEEL"):
            assert files[name] == data, name
    assert "speedupy/native_lib/linux-x86_64/NOTICE" in files
    assert f"{DIST_INFO}/licenses/LICENSE" in files


def test_the_record_lists_every_file_with_its_hash_and_size(build_wheels, tree):
    files = _read(_platform_wheel(build_wheels, tree))

    rows = list(csv.reader(io.StringIO(files[f"{DIST_INFO}/RECORD"].decode())))
    record = f"{DIST_INFO}/RECORD"
    # Files only: auditwheel opens every path RECORD lists.
    assert sorted(row[0] for row in rows) == sorted(
        name for name in files if not name.endswith("/")
    )
    for name, digest, size in rows:
        if name == record:
            assert (digest, size) == ("", "")
        else:
            assert [name, digest, size] == _record_line(name, files[name]), name


def test_a_wheel_for_each_platform_of_the_manifest(build_wheels, tree):
    wheels = build_wheels.platform_wheels(
        tree["generic"],
        tree["manifest"],
        tree["library_root"],
        tree["notice"],
        tree["out"],
    )

    assert sorted(wheel.name for wheel in wheels) == [
        "speedupy-1.7.0-py3-none-manylinux_2_28_x86_64.whl",
        "speedupy-1.7.0-py3-none-win_amd64.whl",
    ]
    windows = _read(tree["out"] / "speedupy-1.7.0-py3-none-win_amd64.whl")
    assert sorted(name for name in windows if "native_lib" in name) == [
        "speedupy/native_lib/windows-amd64/NOTICE",
        "speedupy/native_lib/windows-amd64/a5hash.dll",
        "speedupy/native_lib/windows-amd64/museair.dll",
    ]


def test_a_binary_that_differs_from_the_manifest_is_refused(build_wheels, tree):
    (tree["library_root"] / "linux-x86_64" / "libmuseair.so").write_bytes(b"other")

    with pytest.raises(SystemExit, match="libmuseair.so.*sha256"):
        _platform_wheel(build_wheels, tree)


def test_a_binary_missing_from_the_folder_is_refused(build_wheels, tree):
    (tree["library_root"] / "linux-x86_64" / "liba5hash.so").unlink()

    with pytest.raises(SystemExit, match="liba5hash.so"):
        _platform_wheel(build_wheels, tree)


def test_a_generic_wheel_that_carries_a_binary_is_refused(build_wheels, tree):
    _write_wheel(
        tree["generic"],
        {**GENERIC_FILES, "speedupy/native_lib/linux-x86_64/liba5hash.so": b"x"},
    )

    with pytest.raises(SystemExit, match="native_lib"):
        _platform_wheel(build_wheels, tree)


def test_the_sdist_and_the_generic_wheel_leave_the_binaries_out(build_wheels):
    # `uv build` reads these two keys: the generic wheel and the sdist carry no
    # binary, and only the platform wheels get the folder the script fills.
    backend = tomllib.loads(
        (SCRIPT.parents[2] / "pyproject.toml").read_text(encoding="utf-8")
    )["tool"]["uv"]["build-backend"]

    assert backend["wheel-exclude"] == ["native_lib"]
    assert backend["source-exclude"] == ["native_lib"]
    assert build_wheels.PACKAGE_LIB == "speedupy/native_lib"

"""Check the SpeeduPy wheel that pip installed in this environment.

Usage: python -I .github/scripts/check-wheel.py <folder> <manifest> <reference>

<folder> is the platform folder of native/manifest.json the wheel is for
(linux-x86_64, ...), or `generic` for the py3-none-any wheel. <manifest> is
native/manifest.json and <reference> the module of reference values
(test/test_execute_exp/test_services/test_hashes/native_reference_values.py).
The `wheels` job of CI runs it, with the interpreter of a fresh environment,
from a directory outside the checkout, so `speedupy` can only come from the
installed wheel. It checks:

1. the tag of the installed wheel: the manifest's for <folder>, `any` for
   `generic`;
2. the hashes: md5 and xxhash everywhere; a5hash and museair against the
   reference values in a platform wheel, and, in the generic wheel, failing
   with the ImportError that names the hash and the platform;
3. `speedupy-setup` on a small script, then two runs with the cache: the
   second serves every call from it.
"""

import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = """\
from speedupy.speedupy import deterministic


@deterministic
def fibonacci(n):
    return n if n < 2 else fibonacci(n - 1) + fibonacci(n - 2)


def main():
    print(fibonacci(20))


if __name__ == "__main__":
    main()
"""
# Of b"abc": MD5 (RFC 1321) and XXH3 128 bits.
PORTABLE = {
    "MD5Hash": "900150983cd24fb0d6963f7d28e17f72",
    "XXHashHash": "06b05ab6733a618578af5f94892f3950",
}
NATIVE = {"a5hash": ("A5Hash", "A5HASH"), "museair": ("MuseairBFastHash", "MUSEAIR")}


def fail(message):
    sys.exit(f"check-wheel: {message}")


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _hash_class(class_name):
    module = importlib.import_module(
        f"speedupy.execute_exp.services.hashes.{class_name}"
    )
    return getattr(module, class_name)


def check_tag(folder, manifest):
    tags = [
        line.partition(":")[2].strip()
        for line in importlib.metadata.distribution("speedupy")
        .read_text("WHEEL")
        .splitlines()
        if line.startswith("Tag:")
    ]
    platform = (
        "any" if folder == "generic" else manifest["platforms"][folder]["platform_tag"]
    )
    if tags != [f"py3-none-{platform}"]:
        fail(f"installed wheel tags {tags}, expected py3-none-{platform}")
    print(f"tag: py3-none-{platform}")


def check_hashes(folder, reference):
    for class_name, expected in PORTABLE.items():
        got = _hash_class(class_name)(serializer=None)._hash(b"abc")
        if got != expected:
            fail(f"{class_name}: {got}, expected {expected}")
        print(f"{class_name}: ok")

    from speedupy.execute_exp.services.hashes import native

    for library, (class_name, table) in NATIVE.items():
        hash_class = _hash_class(class_name)
        if folder == "generic":
            try:
                hash_class(serializer=None)._hash(b"abc")
            except ImportError as error:
                message = str(error)
                expected = (
                    f"The hash {library} is not available on {native.platform_name()}"
                )
                if expected not in message or "no native binaries" not in message:
                    fail(f"{class_name}: unexpected message: {message}")
                print(f"{class_name}: not available, as expected: {message}")
            else:
                fail(f"{class_name} ran from the generic wheel")
            continue
        values = getattr(reference, table)
        for (name, seed), value in sorted(values.items()):
            got = hash_class(serializer=None, seed=seed)._hash(reference.INPUTS[name])
            if got != f"{value:016x}":
                fail(
                    f"{class_name}({name!r}, seed={seed}): {got}, expected {value:016x}"
                )
        print(f"{class_name}: {len(values)} reference values match")


def _run(args, cwd):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        fail(f"{args} exited {result.returncode}:\n{result.stdout}\n{result.stderr}")
    return result.stdout


def check_setup_and_cache():
    setup = shutil.which("speedupy-setup", path=str(Path(sys.executable).parent))
    if setup is None:
        fail(f"speedupy-setup is not next to {sys.executable}")
    with tempfile.TemporaryDirectory() as experiment:
        Path(experiment, "script.py").write_text(SCRIPT, encoding="utf-8")
        _run([setup, "-s", "sqlite", "script.py"], experiment)
        cached = [sys.executable, "script.py", "-s", "sqlite", "-mt", "0"]
        first = _run(cached, experiment)
        second = _run([*cached, "--profile"], experiment)
    calls = re.search(r"^Number of calls to @deterministic: (\d+)\r?$", second, re.M)
    hits = re.search(r"^Number of cache hits: (\d+)\r?$", second, re.M)
    if not (first.startswith("6765") and second.startswith("6765")):
        fail(f"unexpected output:\n{first}\n{second}")
    if not (calls and hits and int(calls[1]) > 0 and calls[1] == hits[1]):
        fail(f"the second run was not served from the cache:\n{second}")
    print(f"speedupy-setup and the cache: {hits[1]} of {calls[1]} calls were hits")


def main(folder, manifest_path, reference_path):
    import speedupy

    package = Path(speedupy.__file__).resolve().parent
    if "site-packages" not in package.parts:
        fail(f"speedupy comes from {package}, not from the installed wheel")
    print(f"package: {package}")
    has_binaries = (package / "native_lib").exists()
    if has_binaries == (folder == "generic"):
        fail(
            f"native_lib/ {'present' if has_binaries else 'absent'} in a {folder} wheel"
        )
    if folder != "generic":
        found = sorted(p.name for p in (package / "native_lib").iterdir())
        if found != [folder]:
            fail(f"native_lib/ holds {found}, expected only {folder}")
        if not (package / "native_lib" / folder / "NOTICE").is_file():
            fail("native_lib/ has no NOTICE")

    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    check_tag(folder, manifest)
    check_hashes(folder, _load(reference_path, "native_reference_values"))
    check_setup_and_cache()
    print(f"check-wheel: {folder} ok on {sys.platform} {os.name}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])

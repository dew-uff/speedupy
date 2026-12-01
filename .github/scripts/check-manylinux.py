"""Fail when a Linux wheel declares a manylinux tag its binaries do not meet.

Usage: python .github/scripts/check-manylinux.py <wheel> <auditwheel-output>

<auditwheel-output> is what `auditwheel show <wheel>` printed. auditwheel
reads the glibc symbol versions the binaries use and reports the most
compatible tag they allow ("This constrains the platform tag to ..."). The tag
the wheel declares comes from native/manifest.json, through build-wheels.py; it
is true when it needs a glibc at least as new as the reported one. A binary
that needs a newer glibc than the declared tag says would fail to load on the
older systems pip would install the wheel on, so that, an unknown policy, or
another architecture fails the check. test/test_check_manylinux.py tests it.
"""

import re
import sys
from pathlib import Path

# The tags of before PEP 600, as the glibc they mean.
LEGACY = {"manylinux1": (2, 5), "manylinux2010": (2, 12), "manylinux2014": (2, 17)}
TAG = re.compile(
    r"^(?:manylinux_(\d+)_(\d+)|(manylinux1|manylinux2010|manylinux2014))_(\w+)$"
)
REPORTED = re.compile(r'This constrains the platform tag to "([^"]+)"')


def _parse(tag):
    match = TAG.match(tag)
    if match is None:
        return None
    major, minor, legacy, arch = match.groups()
    glibc = LEGACY[legacy] if legacy else (int(major), int(minor))
    return arch, glibc


def declared_tag(wheel_name):
    """(architecture, glibc) of the platform tag in the wheel's file name."""
    platform = Path(wheel_name).name.removesuffix(".whl").split("-")[-1]
    parsed = _parse(platform)
    if parsed is None:
        sys.exit(f"{wheel_name}: no manylinux tag in its name")
    return parsed


def reported_tag(text):
    """(architecture, glibc) that auditwheel reports, or None."""
    match = REPORTED.search(" ".join(text.split()))
    return _parse(match[1]) if match else None


def check(wheel_name, text):
    arch, glibc = declared_tag(wheel_name)
    declared = f"manylinux_{glibc[0]}_{glibc[1]}_{arch}"
    reported = reported_tag(text)
    if reported is None:
        match = REPORTED.search(" ".join(text.split()))
        what = f'"{match[1]}"' if match else "nothing"
        sys.exit(f"{wheel_name}: auditwheel reports no manylinux tag ({what})")
    reported_arch, reported_glibc = reported
    reported_name = f"manylinux_{reported_glibc[0]}_{reported_glibc[1]}_{reported_arch}"
    if reported_arch != arch:
        sys.exit(
            f"{wheel_name}: auditwheel reports {reported_name}, for {reported_arch}"
        )
    if reported_glibc > glibc:
        sys.exit(
            f"{wheel_name}: the binaries need {reported_name}, a newer glibc than the "
            f"declared {declared}"
        )
    return f"{wheel_name}: declares {declared}; auditwheel allows {reported_name}: ok"


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(check(sys.argv[1], Path(sys.argv[2]).read_text(encoding="utf-8")))

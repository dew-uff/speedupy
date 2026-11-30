"""check-manylinux.py: the manylinux tag of a wheel is true of its binaries (#176).

`auditwheel show` reports the most compatible tag the binaries allow. The
declared tag is true when it needs a glibc at least as new as that one: a
binary that needs a newer glibc than the tag says would not load on the older
systems pip would install the wheel on.
"""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1] / ".github" / "scripts" / "check-manylinux.py"
)
WHEEL = "speedupy-1.7.0-py3-none-manylinux_2_28_x86_64.whl"


def _load_script():
    spec = importlib.util.spec_from_file_location("check_manylinux", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _report(tag, wrap=False):
    # The shape auditwheel 6.8.2 prints; it wraps its lines near 70 columns.
    separator = "\n" if wrap else " "
    return (
        f"\n{WHEEL} is consistent with\nthe following platform tag: "
        f'"manylinux_2_28_x86_64".\n\nThis constrains the platform tag to{separator}'
        f'"{tag}". In order\nto achieve a more compatible tag, you would need to '
        "recompile a new\nwheel from source.\n"
    )


@pytest.fixture
def check_manylinux():
    return _load_script()


def test_the_declared_tag_comes_from_the_wheel_name(check_manylinux):
    assert check_manylinux.declared_tag(WHEEL) == ("x86_64", (2, 28))
    assert check_manylinux.declared_tag(
        "speedupy-1.7.0-py3-none-manylinux_2_28_aarch64.whl"
    ) == ("aarch64", (2, 28))


def test_the_reported_tag_is_read_across_a_wrapped_line(check_manylinux):
    text = _report("manylinux_2_17_x86_64", wrap=True)

    assert check_manylinux.reported_tag(text) == ("x86_64", (2, 17))


@pytest.mark.parametrize("reported", ["manylinux_2_28_x86_64", "manylinux_2_17_x86_64"])
def test_a_tag_as_old_or_older_than_the_declared_one_passes(check_manylinux, reported):
    message = check_manylinux.check(WHEEL, _report(reported))

    assert reported in message


def test_a_legacy_alias_is_read_as_its_glibc(check_manylinux):
    assert check_manylinux.reported_tag(_report("manylinux2014_x86_64")) == (
        "x86_64",
        (2, 17),
    )


def test_a_binary_that_needs_a_newer_glibc_fails(check_manylinux):
    with pytest.raises(SystemExit, match="manylinux_2_34_x86_64.*manylinux_2_28"):
        check_manylinux.check(WHEEL, _report("manylinux_2_34_x86_64"))


def test_a_binary_outside_every_manylinux_policy_fails(check_manylinux):
    with pytest.raises(SystemExit, match="no manylinux tag"):
        check_manylinux.check(WHEEL, _report("linux_x86_64"))


def test_another_architecture_fails(check_manylinux):
    with pytest.raises(SystemExit, match="aarch64"):
        check_manylinux.check(WHEEL, _report("manylinux_2_17_aarch64"))

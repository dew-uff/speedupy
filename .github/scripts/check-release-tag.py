"""Fail unless a tag is the version that pyproject.toml declares.

Usage: python .github/scripts/check-release-tag.py <tag> [<pyproject.toml>]

release.yml runs it first, on every tag that starts with a digit or with `v`
and a digit, before anything is built or published. A release tag:

- has no leading `v` (`2.0.0rc2`, not `v2.0.0rc2`);
- has no local version (`+metadata`), which PyPI and TestPyPI refuse;
- is a PEP 440 version in its normalized form, the one pip prints (`2.0.0rc2`,
  not `2.0.0-rc.2`, `2.0.0RC2` or `2.0.0c2`);
- equals `project.version` of pyproject.toml, character for character.

The script uses the standard library only. test/test_check_release_tag.py tests
it, with `packaging` as the oracle for the normalized form.
"""

import re
import sys
import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"
# A number without leading zeros: str(packaging.version.Version) drops them.
_N = r"(?:0|[1-9][0-9]*)"
# PEP 440, normalized, public: [N!]N(.N)*[{a|b|rc}N][.postN][.devN]. The epoch
# 0 is never written.
NORMALIZED = re.compile(
    rf"(?:[1-9][0-9]*!)?{_N}(?:\.{_N})*(?:(?:a|b|rc){_N})?(?:\.post{_N})?(?:\.dev{_N})?"
)


def is_normalized(text):
    """True when ``text`` is a public PEP 440 version in its normalized form."""
    return NORMALIZED.fullmatch(text) is not None


def check(tag, version):
    """The success message, or exit with the reason ``tag`` is not ``version``."""
    if tag[:1] in ("v", "V"):
        sys.exit(f"{tag}: a release tag has no leading v; tag {tag[1:]} instead")
    if "+" in tag:
        sys.exit(f"{tag}: a local version (+...) cannot be published on PyPI")
    if not is_normalized(tag):
        sys.exit(
            f"{tag}: not a normalized PEP 440 version (as 2.0.0, 2.0.0rc2, 2.0.0.post1)"
        )
    if tag != version:
        sys.exit(f"{tag}: the tag is not project.version of pyproject.toml, {version}")
    return f"{tag}: equals project.version: ok"


def project_version(pyproject):
    data = tomllib.loads(Path(pyproject).read_text(encoding="utf-8"))
    return data["project"]["version"]


def main(tag, pyproject=PYPROJECT):
    return check(tag, project_version(pyproject))


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    print(main(*sys.argv[1:]))

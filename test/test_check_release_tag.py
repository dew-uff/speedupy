"""check-release-tag.py: a tag publishes only when it is the project's version (#176).

A release tag is the version of pyproject.toml, character for character, in the
normalized form of PEP 440: no leading `v`, no local version (`+...`, which
PyPI and TestPyPI refuse) and no other spelling of the same version. The oracle
for "normalized" is `packaging`, the library pip uses.
"""

import importlib.util
import tomllib
from pathlib import Path

import pytest
import yaml
from packaging.version import InvalidVersion, Version

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "check-release-tag.py"
RELEASE = ROOT / ".github" / "workflows" / "release.yml"

NORMALIZED = [
    "2.0.0",
    "2.0.0rc2",
    "2.0.0a1",
    "2.0.0b3",
    "2.0.0rc0",
    "2.0.0.post1",
    "2.0.0.dev4",
    "2.0.0rc2.post1.dev3",
    "1!2.0",
    "0.1",
    "10.20.30",
]
# PEP 440 versions, spelled otherwise than pip prints them.
NOT_NORMALIZED = [
    "2.0.0-rc.2",
    "2.0.0RC2",
    "2.0.0_rc2",
    "2.0.0c1",
    "2.0.0rc",
    "2.0.0-pre.1",
    "1.3.5-pre",
    "2.0.0.alpha1",
    "2.0.0-1",
    "01.0",
    "0!1.0",
]
NOT_PEP440 = ["archive/issue_15", "latest", "2.0.0-rc.2.x", "2..0", ""]
LEADING_V = ["v2.0.0rc2", "V2.0.0"]
LOCAL = ["2.0.0rc2+metadata", "1.0.1+time-measure"]


def _load_script():
    spec = importlib.util.spec_from_file_location("check_release_tag", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def check_release_tag():
    return _load_script()


def _pip_normalized(text):
    try:
        version = Version(text)
    except InvalidVersion:
        return False
    return version.local is None and str(version) == text


@pytest.mark.parametrize(
    "text", NORMALIZED + NOT_NORMALIZED + NOT_PEP440 + LEADING_V + LOCAL
)
def test_normalized_means_what_packaging_prints(check_release_tag, text):
    assert check_release_tag.is_normalized(text) == _pip_normalized(text)


@pytest.mark.parametrize("tag", NORMALIZED)
def test_a_normalized_tag_equal_to_the_version_passes(check_release_tag, tag):
    assert tag in check_release_tag.check(tag, tag)


@pytest.mark.parametrize("tag", NOT_NORMALIZED + NOT_PEP440)
def test_a_tag_that_is_not_a_normalized_version_fails(check_release_tag, tag):
    with pytest.raises(SystemExit, match="normalized PEP 440"):
        check_release_tag.check(tag, tag)


@pytest.mark.parametrize("tag", LEADING_V)
def test_a_leading_v_fails(check_release_tag, tag):
    with pytest.raises(SystemExit, match="leading v"):
        check_release_tag.check(tag, tag[1:])


@pytest.mark.parametrize("tag", LOCAL)
def test_a_local_version_fails(check_release_tag, tag):
    with pytest.raises(SystemExit, match="local version"):
        check_release_tag.check(tag, tag)


def test_a_tag_that_differs_from_the_version_fails(check_release_tag):
    with pytest.raises(SystemExit, match="2.0.0rc3.*2.0.0rc2"):
        check_release_tag.check("2.0.0rc3", "2.0.0rc2")


def test_the_version_is_read_from_the_pyproject(check_release_tag, tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nname = "x"\nversion = "1.2.3"\n', encoding="utf-8")

    assert "1.2.3" in check_release_tag.main("1.2.3", pyproject)
    with pytest.raises(SystemExit, match="1.2.4.*1.2.3"):
        check_release_tag.main("1.2.4", pyproject)


def test_the_project_version_is_a_release_tag(check_release_tag):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]

    assert version in check_release_tag.main(version, ROOT / "pyproject.toml")


def _release():
    return yaml.safe_load(RELEASE.read_text(encoding="utf-8"))


def test_the_release_runs_on_version_tags_only():
    # PyYAML reads the key `on` as True (YAML 1.1). archive/* tags start with
    # neither pattern; a v-prefixed tag runs, to fail at the first job.
    release = _release()

    assert release[True] == {"push": {"tags": ["[0-9]*", "v[0-9]*"]}}
    tag_job = release["jobs"]["tag"]
    assert "needs" not in tag_job
    runs = [step.get("run", "") for step in tag_job["steps"]]
    assert any("check-release-tag.py" in run for run in runs)
    assert any(
        'merge-base --is-ancestor "$GITHUB_SHA" origin/main' in run for run in runs
    )


def test_only_the_publish_job_can_mint_an_oidc_token():
    release = _release()

    assert release["permissions"] == {"contents": "read"}
    minting = [
        name
        for name, job in release["jobs"].items()
        if job.get("permissions", {}).get("id-token") == "write"
    ]
    assert minting == ["publish"]

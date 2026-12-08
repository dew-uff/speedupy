"""SpeeduPy as an installed package (Task 27, issue #176).

The project is installed in the environment the tests run in (``uv sync``
installs it in editable mode), and the tests import it from there: the root of
the checkout is not on ``sys.path``. The checks that need a fresh interpreter
run one, from a scratch directory, so that nothing the suite already imported
hides the case under test.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import speedupy
import speedupy.speedupy
from speedupy.execute_exp.services.hashes import native

SCRIPT = (
    "from speedupy.speedupy import deterministic\n\n\n"
    "@deterministic\ndef double(x):\n    return 2 * x\n\n\n"
    "def main():\n    print(double(21))\n\n\n"
    'if __name__ == "__main__":\n    main()\n'
)


def _run(args, cwd):
    return subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, timeout=120, check=False
    )


def _python(code, cwd):
    return _run([sys.executable, "-c", code], cwd)


def _console_script(name):
    """The console script ``name`` of the environment the tests run in."""
    found = shutil.which(name, path=str(Path(sys.executable).parent))
    assert found, f"{name} is not installed next to {sys.executable}"
    return found


def test_the_package_is_imported_from_src():
    package_dir = Path(speedupy.__file__).resolve().parent
    assert package_dir.name == "speedupy"
    assert package_dir.parent.name == "src"


def test_the_public_decorators_import_from_the_package():
    assert speedupy.deterministic is speedupy.speedupy.deterministic
    assert speedupy.initialize_speedupy is speedupy.speedupy.initialize_speedupy
    assert speedupy.maybe_deterministic is speedupy.speedupy.maybe_deterministic


def test_an_unknown_name_of_the_package_raises_attribute_error():
    with pytest.raises(AttributeError, match="no_such_name"):
        speedupy.no_such_name  # noqa: B018


def test_from_speedupy_import_the_decorators_in_a_fresh_interpreter(tmp_path):
    result = _python(
        "from speedupy import deterministic, initialize_speedupy\n"
        "import speedupy.speedupy as m\n"
        "assert deterministic is m.deterministic\n"
        "assert initialize_speedupy is m.initialize_speedupy\n",
        tmp_path,
    )
    assert result.returncode == 0, result.stderr


def test_importing_setup_does_not_import_the_execution(tmp_path):
    # speedupy.speedupy builds SpeeduPySettings at import, which parses
    # sys.argv with the execution's parser: setup's own options would exit 2.
    result = _python(
        "import sys\n"
        "sys.argv = ['speedupy-setup', '-s', 'sqlite', 'script.py']\n"
        "import speedupy.setup_exp.setup\n"
        "print('speedupy.speedupy' in sys.modules)\n",
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


@pytest.mark.parametrize("exec_mode", ["manual", "no-cache"])
def test_the_stable_modes_do_not_import_scipy(exec_mode, tmp_path):
    # #186: init_exec_mode() imported the three experimental modes, and with
    # them scipy.stats, whatever --exec-mode was: about 0.6 s at every start.
    result = _python(
        "import sys\n"
        f"sys.argv = ['script.py', '--exec-mode', {exec_mode!r}]\n"
        "from speedupy.speedupy import SpeeduPy\n"
        "SpeeduPy()\n"
        "print('scipy' in sys.modules)\n",
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


def test_speedupy_setup_prepares_an_experiment(tmp_path):
    (tmp_path / "script.py").write_text(SCRIPT)

    result = _run([_console_script("speedupy-setup"), "script.py"], tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / ".speedupy" / "functions_speedupy.json").is_file()
    code = (tmp_path / "script.py").read_text()
    assert "from speedupy.speedupy import initialize_speedupy" in code
    assert "sys.path" not in code


def test_speedupy_setup_help_names_the_command(tmp_path):
    result = _run([_console_script("speedupy-setup"), "--help"], tmp_path)

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("usage: speedupy-setup ")


def test_setup_runs_as_a_module(tmp_path):
    result = _run(
        [sys.executable, "-m", "speedupy.setup_exp.setup", "--help"], tmp_path
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("usage: speedupy-setup ")


def test_the_native_binaries_are_inside_the_package():
    package_dir = Path(speedupy.__file__).resolve().parent
    assert native.LIBRARY_ROOT == package_dir / "native_lib"
    assert sorted(p.name for p in native.LIBRARY_ROOT.iterdir()) == sorted(
        native.PLATFORM_LIBRARIES
    )

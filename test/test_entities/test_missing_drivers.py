"""A server backend whose driver is not installed fails with a clear message,
and nothing else needs it (D7: the server backends are optional extras)."""

import contextlib
import importlib
import importlib.metadata
import os
import sys
import tomllib
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from remove_paths import remove_paths

from speedupy.execute_exp.services import factory
from speedupy.execute_exp.services.storages.FileSystemStorage import FileSystemStorage
from speedupy.setup_exp.services.environment_service import init_env

# Database module -> (extra of the pip install, import roots of its driver).
BACKENDS = {
    "speedupy.entities.MySQLDatabase": ("mysql", ("mysql",)),
    "speedupy.entities.MongoDatabase": ("mongo", ("pymongo", "gridfs")),
    "speedupy.entities.GridFSDatabase": ("mongo", ("pymongo", "gridfs")),
    "speedupy.entities.RedisDatabase": ("redis", ("redis",)),
    "speedupy.entities.MemcachedDatabase": ("memcached", ("pymemcache",)),
}
ALL_DRIVER_ROOTS = ("mysql", "pymongo", "gridfs", "redis", "pymemcache")
# The memory architectures that need Memcached, and the module they share.
MEMCACHED_ARCHITECTURES = [
    f"speedupy.execute_exp.services.memory_architecures.{name}"
    for name in (
        "AbstractMemcachedArch",
        "MemcachedWriteBackMemArch",
        "MemcachedWriteThroughMemArch",
    )
]

PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


_ABSENT = object()


@contextlib.contextmanager
def drivers_hidden(roots, forget=()):
    """Make ``import <root>`` raise ImportError, for each of ``roots``.

    A submodule that is already imported would be found without its parent
    being looked at, so every loaded name under a root is hidden too. The
    modules in ``forget`` are dropped, to be imported again inside the block.

    Only the entries touched here are put back on exit. ``patch.dict`` would
    restore all of ``sys.modules`` and so forget whatever was first imported
    inside the block, numpy for one, which then loads a second time.
    """
    hide = {}
    for root in roots:
        for name in list(sys.modules):
            if name == root or name.startswith(root + "."):
                hide[name] = None
        hide[root] = None
    for name in forget:
        hide.setdefault(name, _ABSENT)

    saved = {name: sys.modules.get(name, _ABSENT) for name in hide}
    try:
        for name, value in hide.items():
            if value is _ABSENT:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value
        yield
    finally:
        for name, value in saved.items():
            if value is _ABSENT:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value


class TestMissingDrivers(unittest.TestCase):
    def import_without(self, module_name, roots):
        # Import it again: the copy in sys.modules found its driver.
        with drivers_hidden(roots, forget=[module_name]):
            return importlib.import_module(module_name)

    def test_each_backend_names_the_extra_that_installs_its_driver(self):
        for module_name, (extra, roots) in BACKENDS.items():
            with self.subTest(module=module_name):
                with self.assertRaises(ImportError) as raised:
                    self.import_without(module_name, roots)

                message = str(raised.exception)
                self.assertIn(f"The {extra} backend needs the ", message)
                self.assertIn(f'pip install "speedupy[{extra}]"', message)
                # The driver's own error is kept as the cause.
                self.assertIsInstance(raised.exception.__cause__, ImportError)

    def test_a_missing_driver_does_not_leave_a_broken_module_behind(self):
        before = {name: sys.modules.get(name) for name in BACKENDS}

        for module_name, (_extra, roots) in BACKENDS.items():
            with self.assertRaises(ImportError):
                self.import_without(module_name, roots)

        self.assertEqual({name: sys.modules.get(name) for name in BACKENDS}, before)


EXECUTION_MODES = "speedupy.execute_exp.services.execution_modes"
PROBABILISTIC_ERROR_MODE = f"{EXECUTION_MODES}.ProbabilisticErrorMode"
# The modules of the experimental execution modes, forgotten so that each test
# imports them again with scipy hidden.
EXPERIMENTAL_MODE_MODULES = [
    f"{EXECUTION_MODES}.{name}"
    for name in (
        "AccurateMode",
        "ProbabilisticCountingMode",
        "ProbabilisticErrorMode",
    )
]


def _exec_mode_settings(exec_mode):
    return Mock(
        exec_mode=[exec_mode],
        serializer=["pickle"],
        min_num_exec=20,
        min_mode_occurrence=0.8,
        max_error_per_function=None,
        confidence_lv=0.95,
    )


class TestMissingScipy(unittest.TestCase):
    """scipy is the extra `experimental`: only probabilistic-error needs it (#186)."""

    def setUp(self):
        hiding = drivers_hidden(("scipy",), forget=EXPERIMENTAL_MODE_MODULES)
        hiding.__enter__()
        self.addCleanup(hiding.__exit__, None, None, None)

    def test_probabilistic_error_names_the_extra_that_installs_scipy(self):
        with self.assertRaises(ImportError) as raised:
            importlib.import_module(PROBABILISTIC_ERROR_MODE)

        message = str(raised.exception)
        self.assertIn("The probabilistic-error execution mode needs scipy", message)
        self.assertIn('pip install "speedupy[experimental]"', message)
        self.assertIsInstance(raised.exception.__cause__, ImportError)

    def test_the_stable_modes_build_without_scipy(self):
        for exec_mode in ("manual", "no-cache"):
            with self.subTest(exec_mode=exec_mode):
                settings = _exec_mode_settings(exec_mode)
                with patch.object(factory, "SpeeduPySettings", return_value=settings):
                    self.assertIsNone(factory.init_exec_mode())
        for module_name in EXPERIMENTAL_MODE_MODULES:
            self.assertNotIn(module_name, sys.modules)

    def test_the_other_experimental_modes_build_without_scipy(self):
        expected = {
            "accurate": "AccurateMode",
            "probabilistic-counting": "ProbabilisticCountingMode",
        }
        for exec_mode, class_name in expected.items():
            with self.subTest(exec_mode=exec_mode):
                settings = _exec_mode_settings(exec_mode)
                with patch.object(factory, "SpeeduPySettings", return_value=settings):
                    mode = factory.init_exec_mode()

                self.assertEqual(type(mode).__name__, class_name)
        self.assertNotIn(PROBABILISTIC_ERROR_MODE, sys.modules)

    def test_probabilistic_error_without_scipy_stops_at_init(self):
        settings = _exec_mode_settings("probabilistic-error")
        with patch.object(factory, "SpeeduPySettings", return_value=settings):
            with self.assertRaises(ImportError) as raised:
                factory.init_exec_mode()

        self.assertIn('pip install "speedupy[experimental]"', str(raised.exception))


def _distributions_of(roots):
    """The installed distributions that provide the import ``roots``."""
    provided = importlib.metadata.packages_distributions()
    return {canonicalize_name(dist) for root in roots for dist in provided[root]}


def _names(requirements):
    return {canonicalize_name(Requirement(r).name) for r in requirements}


class TestExtras(unittest.TestCase):
    """The extras of pyproject.toml install exactly the drivers of BACKENDS."""

    def setUp(self):
        project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
        self.extras = project.get("optional-dependencies", {})
        self.dependencies = project["dependencies"]

    def test_each_extra_installs_exactly_the_driver_of_its_backends(self):
        expected = {}
        for extra, roots in BACKENDS.values():
            expected.setdefault(extra, set()).update(_distributions_of(roots))

        for extra, distributions in expected.items():
            with self.subTest(extra=extra):
                self.assertEqual(_names(self.extras.get(extra, [])), distributions)

    def test_all_installs_every_backend_extra_and_nothing_else(self):
        backend_extras = {extra for extra, _roots in BACKENDS.values()}

        self.assertEqual(set(self.extras), backend_extras | {"all", "experimental"})
        (requirement,) = (Requirement(r) for r in self.extras.get("all", [""]))
        self.assertEqual(requirement.name, "speedupy")
        self.assertEqual(requirement.extras, backend_extras)

    def test_the_default_install_has_no_driver(self):
        drivers = _distributions_of(ALL_DRIVER_ROOTS)

        self.assertEqual(_names(self.dependencies) & drivers, set())

    def test_experimental_installs_scipy_and_the_default_install_does_not(self):
        # #186: scipy serves only the probabilistic-error execution mode.
        self.assertEqual(_names(self.extras.get("experimental", [])), {"scipy"})
        self.assertNotIn("scipy", _names(self.dependencies))

    def test_numpy_is_a_range_not_a_pin(self):
        # #186: an exact pin decided the numpy of the user's environment. The
        # floor is the numpy of the literal keys of test_cache_keys.py; a new
        # major version stays out until its keys are checked (#170).
        (numpy,) = (
            Requirement(r) for r in self.dependencies if Requirement(r).name == "numpy"
        )
        self.assertIsNone(numpy.marker)
        for version, accepted in {
            "1.26.3": False,
            "1.26.4": True,
            "2.2.6": True,
            "2.5.5": True,
            "3.0.0": False,
        }.items():
            with self.subTest(version=version):
                self.assertEqual(numpy.specifier.contains(version), accepted)


class TestNoDriverNeededForTheDefaultInstall(unittest.TestCase):
    """The ``file`` and ``sqlite`` storages work with no server driver."""

    def setUp(self):
        remove_paths(".speedupy")
        self.addCleanup(remove_paths, ".speedupy")
        # Hide the drivers, and drop the Database modules that already imported
        # them, so that importing one of them again would fail.
        hiding = drivers_hidden(ALL_DRIVER_ROOTS, forget=list(BACKENDS))
        hiding.__enter__()
        self.addCleanup(hiding.__exit__, None, None, None)

    def test_setup_with_the_file_and_sqlite_storages(self):
        for storage in ("file", "sqlite"):
            with self.subTest(storage=storage):
                remove_paths(".speedupy")
                init_env(storage)
                self.assertTrue(os.path.isfile(".speedupy/speedupy.db"))
                self.assertTrue(os.path.isdir(".speedupy/cache"))

        for module_name in BACKENDS:
            self.assertNotIn(module_name, sys.modules)

    def test_execution_builds_each_memory_architecture_that_needs_no_server(self):
        # #179: init_mem_arch() imported the Memcached architectures, and with
        # them pymemcache, whatever --mem-arch was. They are forgotten too: an
        # earlier test may have imported them with the driver present.
        init_env("file")
        expected = {
            "0-dict": "ZeroDictMemArch",
            "1-dict": "OneDictMemArch",
            "2-dict": "OneDictOldDataOneDictNewDataMemArch",
            "2-dict-fast": "OneDictAllDataOneDictNewDataMemArch",
        }
        for mem_arch, class_name in expected.items():
            with self.subTest(mem_arch=mem_arch):
                settings = Mock(
                    mem_arch=[mem_arch],
                    retrieval_strategy=["lazy"],
                    retrieval_exec_mode=["sequential"],
                    storage=["file"],
                    serializer=["pickle"],
                )
                with (
                    drivers_hidden((), forget=MEMCACHED_ARCHITECTURES),
                    patch.object(factory, "SpeeduPySettings", return_value=settings),
                ):
                    mem_arch_object = factory.init_mem_arch()

                self.assertEqual(type(mem_arch_object).__name__, class_name)

    def test_execution_builds_the_file_storage(self):
        settings = Mock(storage=["file"], serializer=["pickle"])
        with patch.object(factory, "SpeeduPySettings", return_value=settings):
            storage = factory._init_storage()

        self.assertIsInstance(storage, FileSystemStorage)

    def test_execution_builds_the_sqlite_storage(self):
        init_env("sqlite")
        settings = Mock(storage=["sqlite"], serializer=["pickle"])
        with patch.object(factory, "SpeeduPySettings", return_value=settings):
            storage = factory._init_storage()
        # Runs before the removal that setUp registered: Windows does not remove
        # an open database file.
        self.addCleanup(storage._SQLiteStorage__local.db_connection.close_connection)

        self.assertEqual(type(storage).__name__, "SQLiteStorage")


if __name__ == "__main__":
    unittest.main()

"""SpeeduPy: speeds up scripts by memoizing pure functions with a persistent cache.

The public decorators import from the package:

    from speedupy import deterministic, initialize_speedupy

They live in ``speedupy.speedupy``, which is also what setup injects into a
script. That module builds ``SpeeduPySettings()`` at import, and with it parses
``sys.argv`` with the execution's parser. So the package imports it only when
one of the decorators is asked for (PEP 562): importing any other submodule,
``speedupy.setup_exp.setup`` for one, does not parse the command line.
"""

import importlib

_PUBLIC = ("deterministic", "initialize_speedupy", "maybe_deterministic")

__all__ = list(_PUBLIC)


def __getattr__(name):
    if name in _PUBLIC:
        # Looked up on every access, never cached here, so that a reload of
        # speedupy.speedupy is seen through the package too.
        return getattr(importlib.import_module("speedupy.speedupy"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

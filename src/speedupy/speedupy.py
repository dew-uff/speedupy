import contextlib
import copy
import io
import sys
import time
from functools import wraps
from typing import Any, Dict, List, Tuple

from speedupy.execute_exp.entitites.FunctionCallProv import FunctionCallProv
from speedupy.execute_exp.entitites.Metadata import Metadata
from speedupy.execute_exp.services.DataAccess import DataAccess
from speedupy.execute_exp.services.factory import (
    get_hash,
    init_exec_mode,
    init_revalidation,
)
from speedupy.execute_exp.services.Profiler import Profiler
from speedupy.execute_exp.services.setup_mode import check_setup_mode
from speedupy.execute_exp.SpeeduPySettings import SpeeduPySettings
from speedupy.logger.log import debug
from speedupy.SingletonMeta import SingletonMeta
from speedupy.util import check_python_version


class SpeeduPy(metaclass=SingletonMeta):
    def __init__(self):
        check_setup_mode(SpeeduPySettings().exec_mode[0])
        self.exec_mode = init_exec_mode()
        self.revalidation = init_revalidation(self.exec_mode)
        self.hash = get_hash()
        self.min_exec_time_to_memoize = SpeeduPySettings().min_exec_time_to_memoize[0]
        self.measure_time = SpeeduPySettings().measure_time
        self.profile = SpeeduPySettings().profile


def initialize_speedupy(f):
    @wraps(f)
    def wrapper(*method_args, **method_kwargs):
        DataAccess().init_data_access()
        f(*method_args, **method_kwargs)
        DataAccess().close_data_access()

    result = wrapper
    if SpeeduPy().profile:
        result = _profile(result)
    if SpeeduPy().measure_time:
        result = _measure_time(result)
    return result


def _profile(f):
    @wraps(f)
    def wrapper(*method_args, **method_kwargs):
        f(*method_args, **method_kwargs)
        Profiler().report()

    return wrapper


def _measure_time(f):
    @wraps(f)
    def wrapper(*method_args, **method_kwargs):
        start = time.perf_counter()
        f(*method_args, **method_kwargs)
        end = time.perf_counter()
        print(f"TOTAL EXECUTION TIME: {end - start}")

    return wrapper


def deterministic(f):
    @wraps(f)
    def wrapper(*method_args, **method_kwargs):
        debug("calling {0}".format(f.__qualname__))
        Profiler().num_deterministic_calls += 1

        func_globals = method_kwargs.pop("func_globals")
        func_call_hash = DataAccess().get_id(f.__qualname__, method_args, method_kwargs)
        c = DataAccess().get_cache_entry(func_call_hash, f.__qualname__)
        if _cache_doesnt_exist(c):
            debug("cache miss for {0}({1})".format(f.__qualname__, method_args))

            return_value, stdout_msg, stderr_msg, elapsed_time = (
                _execute_func_measuring_time(f, method_args, method_kwargs)
            )

            if elapsed_time > SpeeduPy().min_exec_time_to_memoize:
                DataAccess().create_cache_entry(
                    func_call_hash,
                    (copy.deepcopy(return_value), stdout_msg, stderr_msg),
                    f.__qualname__,
                )
            else:
                Profiler().num_func_call_too_fast_to_memoize += 1
                func_globals[f.__name__] = f
            return return_value
        else:
            debug("cache hit for {0}({1})".format(f.__qualname__, method_args))
            Profiler().num_cache_hit += 1
            return_value, stdout_msg, stderr_msg = c
            sys.stdout.write(stdout_msg)
            sys.stderr.write(stderr_msg)
            return return_value

    return wrapper


def _cache_doesnt_exist(cache) -> bool:
    return cache is None


def _execute_func_measuring_time(f, method_args, method_kwargs):
    out_buf = io.StringIO()
    err_buf = io.StringIO()

    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        start = time.perf_counter()
        return_value = f(*method_args, **method_kwargs)
        end = time.perf_counter()

    stdout_msg = out_buf.getvalue()
    stderr_msg = err_buf.getvalue()

    sys.stdout.write(stdout_msg)
    sys.stderr.write(stderr_msg)

    return return_value, stdout_msg, stderr_msg, end - start


# TODO: TEST
def maybe_deterministic(f):
    @wraps(f)
    def wrapper(*method_args, **method_kwargs):
        f_hash = DataAccess().get_function_hash(f.__qualname__)
        fc_hash = SpeeduPy().hash.get_id(f_hash, method_args, method_kwargs)
        fc_prov = DataAccess().get_function_call_prov_entry(fc_hash)
        if SpeeduPy().revalidation.revalidation_in_current_execution(fc_prov):
            result = _revalidate_func(
                f, method_args, method_kwargs, f_hash, fc_hash, fc_prov
            )
        else:
            if _updating_FunctionCallProv_may_speed_up_func_call(fc_hash, fc_prov):
                DataAccess().add_metadata_collected_to_a_func_call_prov(fc_prov)

            if _FunctionCallProv_has_enough_data_to_classify_func_call(fc_prov):
                if SpeeduPy().exec_mode.func_call_can_be_cached(fc_prov):
                    SpeeduPy().revalidation.decrement_num_exec_to_next_revalidation(
                        fc_prov
                    )
                    result = SpeeduPy().exec_mode.get_func_call_cache(fc_prov)
                else:
                    result = f(*method_args, **method_kwargs)
            else:
                result, _ = _execute_func_collecting_metadata(
                    f, method_args, method_kwargs, f_hash, fc_hash
                )
        return result

    return wrapper


def _revalidate_func(
    f,
    method_args: List,
    method_kwargs: Dict,
    f_hash: str,
    fc_hash: str,
    fc_prov: FunctionCallProv,
) -> Any:
    result, md = _execute_func_collecting_metadata(
        f, method_args, method_kwargs, f_hash, fc_hash
    )
    SpeeduPy().revalidation.calculate_next_revalidation(fc_prov, md)
    DataAccess().add_metadata_collected_to_a_func_call_prov(fc_prov)
    return result


def _execute_func_collecting_metadata(
    f, method_args: List, method_kwargs: Dict, func_hash: str, func_call_hash: str
) -> Tuple[Any, Metadata]:
    return_value, stdout_msg, stderr_msg, elapsed_time = _execute_func_measuring_time(
        f, *method_args, **method_kwargs
    )
    md = Metadata(func_hash, method_args, method_kwargs, return_value, elapsed_time)
    DataAccess().add_to_metadata(func_call_hash, md)
    return return_value, md


def _updating_FunctionCallProv_may_speed_up_func_call(
    fc_hash: str, fc_prov: FunctionCallProv
) -> bool:
    num_metadata = DataAccess().get_amount_of_collected_metadata(fc_hash)
    return (fc_prov.total_num_exec < SpeeduPy().exec_mode.min_num_exec) and (
        fc_prov.total_num_exec + num_metadata >= SpeeduPy().exec_mode.min_num_exec
    )


def _FunctionCallProv_has_enough_data_to_classify_func_call(
    fc_prov: FunctionCallProv,
) -> bool:
    return fc_prov.total_num_exec >= SpeeduPy().exec_mode.min_num_exec


_ignored_annotation_warned = False


def _identity_maybe_deterministic(f):
    """@maybe_deterministic in manual and no-cache: the annotation is ignored.

    The warning goes to stderr, once per process, and only when the decorator is
    actually applied: a script that never uses it prints nothing extra.
    """
    global _ignored_annotation_warned
    if not _ignored_annotation_warned:
        _ignored_annotation_warned = True
        sys.stderr.write(
            "SpeeduPy: @maybe_deterministic is ignored in "
            f"{SpeeduPySettings().exec_mode[0]} mode; the experimental modes "
            "need setup run with the same --exec-mode (see docs/experimental.md).\n"
        )
    return f


check_python_version()

if SpeeduPySettings().exec_mode == ["no-cache"]:

    def initialize_speedupy(f):
        if SpeeduPy().measure_time:
            return _measure_time(f)

        return f

    def deterministic(f):
        return f

    maybe_deterministic = _identity_maybe_deterministic

elif SpeeduPySettings().exec_mode == ["manual"]:
    maybe_deterministic = _identity_maybe_deterministic

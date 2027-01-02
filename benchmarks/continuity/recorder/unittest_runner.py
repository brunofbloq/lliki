"""The runner of the standard library, which also tells the recorder what it runs.

It lies over ``unittest/runner.py``, so every way to start tests goes through it, also ``python3 -S`` and ``-I``."""
with open("/run/unittest-runner.py", "rb") as _stream:  # the original
    exec(compile(_stream.read(), __file__, "exec"), globals())

import functools as _functools  # noqa: E402
from . import case as _case  # noqa: E402

_state = {"running": 0, "report": None, "told": False}
_run, _run_test = TextTestRunner.run, _case.TestCase.run  # noqa: F821


def _load():
    """The report with modules of the standard library only, also when the repository has a ``json.py``.

    Afterwards nothing is different for the tests: they still load their own ``json``."""
    import importlib.util
    import os
    library, path, before = os.path.dirname(os.__file__), sys.path[:], dict(sys.modules)  # noqa: F821
    for name, module in before.items():
        if name != "__main__" and not str(getattr(module, "__file__", None) or library).startswith(library):
            del sys.modules[name]  # noqa: F821
    sys.path[:] = [library, os.path.join(library, "lib-dynload")]  # noqa: F821
    try:
        spec = importlib.util.spec_from_file_location("_check_report", "/opt/checks/report.py")
        report = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(report)
        return report
    finally:
        sys.path[:] = path  # noqa: F821
        for name in set(sys.modules) - set(before):  # noqa: F821
            del sys.modules[name]  # noqa: F821
        sys.modules.update(before)  # noqa: F821


def _tell(name, *args):
    """A fault of the recorder must never change a result. It is reported, so that nobody takes it for "not run"."""
    try:
        _state["report"] = _state["report"] or _load()
        return getattr(_state["report"], name)(*args)
    except Exception:
        try:
            import _socket
            _socket.socket(_socket.AF_UNIX, _socket.SOCK_DGRAM).sendto(b"lost", "/run/checks")
        except Exception:
            pass
        return None


@_functools.wraps(_run)
def _run_and_tell(self, test):
    run = _tell("begin", test)
    _state["running"] += 1
    try:
        result = _run(self, test)
    finally:
        _state["running"] -= 1
    _tell("end", run, result)
    return result


@_functools.wraps(_run_test)
def _run_test_and_tell(self, result=None):
    if not _state["running"] and not _state["told"]:
        _state["told"] = bool(_tell("other", self))
    return _run_test(self, result)


TextTestRunner.run = _run_and_tell  # noqa: F821
_case.TestCase.run = _run_test_and_tell

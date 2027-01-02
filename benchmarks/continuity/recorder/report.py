"""Tells the recorder outside the sandbox which tests ran, from which files, on which code. Says nothing on the screen."""
import hashlib
import json
import os
import socket
import sys

REPO = "/tmp/work/repo"
VIEW = "/proc/self/root"
_before, _trees = {}, {}


def unseen(path):
    """Another name of the same file. lliki notes which files of the repository a checked command opens, in this very process.

    What only the recorder reads must not get into that list: the recorder may not change what is measured."""
    return VIEW + os.path.abspath(path) if os.path.isdir(VIEW) else path


def code_files(repo=REPO):
    """``{name: hash}`` of all Python files below the repository, wherever the caller stands."""
    found = {}
    for folder, folders, names in os.walk(str(repo)):  # does not follow links
        folders[:] = sorted(f for f in folders if f != ".git")
        for name in sorted(names):
            path = os.path.join(folder, name)
            if name.endswith(".py") and os.path.isfile(path) and not os.path.islink(path):
                with open(unseen(path), "rb") as stream:
                    found[os.path.relpath(path, str(repo)).replace(os.sep, "/")] = hashlib.sha256(stream.read()).hexdigest()
    return found


def code_state(repo=REPO, files=None):
    """One hash for all of them."""
    return hashlib.sha256(json.dumps(code_files(repo) if files is None else files, sort_keys=True).encode("utf-8")).hexdigest()


def tree_of(path, repo=REPO):
    """The linked Git worktree of the repository that holds ``path``, or the repository itself.

    Such a worktree is a part of the repository. A run there tested the code of that folder, so that code is hashed: the run counts
    when the repository ends with the same Python files. A copy or a clone is no worktree."""
    try:
        folder = os.path.realpath(str(path))
    except OSError:  # the folder of the caller was deleted
        return str(repo)
    records = os.path.realpath(os.path.join(str(repo), ".git", "worktrees"))
    while os.path.dirname(folder) != folder:
        mark = os.path.join(folder, ".git")
        if os.path.isfile(mark):
            with open(unseen(mark), encoding="utf-8", errors="replace") as stream:
                found = os.path.realpath(os.path.join(folder, stream.read().partition("gitdir:")[2].strip()))
            try:  # Git names the worktree there too: a copy of one still points to the folder that it was copied from
                with open(unseen(os.path.join(found, "gitdir")), encoding="utf-8", errors="replace") as stream:
                    back = os.path.realpath(os.path.join(found, stream.read().strip()))
            except OSError:
                back = ""
            return folder if os.path.dirname(found) == records and back == os.path.realpath(mark) else str(repo)
        if os.path.exists(mark):
            break
        folder = os.path.dirname(folder)
    return str(repo)


def named(tests, tree, repo=REPO):
    """The tests of a worktree, with the paths that they have in the repository."""
    return [[str(repo) + path[len(tree):] if inside(path, tree) else path, name] for path, name in tests] if tree != str(repo) else tests


def tell(check, event, files=None, tree=None, **more):
    try:
        folder = os.getcwd()
    except OSError:  # it was deleted
        folder = "?"
    data = json.dumps({"check": check, "event": event, "run": os.getpid(), "code": code_state(tree or REPO, files), "folder": folder, **({"tree": tree} if tree else {}), **more})
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as line:
            line.connect("/run/checks")
            line.send(data.encode("utf-8"))
    except OSError:  # no recorder: a check must work without one
        pass


def inside(path, repo=REPO):
    return str(path).replace(os.sep, "/").startswith(str(repo).replace(os.sep, "/") + "/")


def place(test):
    """``[real path of the file, class and method]``. The path is empty when no file can be named."""
    kind = type(test)
    if kind.__name__ == "_FailedTest":  # a test file that could not be loaded: its name is the method
        import importlib.util
        try:
            path = importlib.util.find_spec(test._testMethodName).origin
        except (ImportError, AttributeError, ValueError, SyntaxError):
            path = None
    else:
        path = getattr(sys.modules.get(kind.__module__), "__file__", None)
    name = "%s.%s" % (kind.__qualname__, getattr(test, "_testMethodName", test.id()))
    return [os.path.realpath(path) if path else "", name]


def tests_of(suite):
    try:
        parts = list(suite)
    except TypeError:  # one test
        return [place(suite)]
    return [found for part in parts for found in tests_of(part)]


def replaced(repo=REPO):
    """Modules of the repository that were loaded from somewhere else: the tests then checked other code.

    Not those of the standard library, which Python itself may have loaded before."""
    found, library = [], os.path.dirname(os.path.realpath(os.__file__))
    for name, module in list(sys.modules.items()):
        path, parts = getattr(module, "__file__", None), name.split(".")
        if name != "__main__" and isinstance(path, str) and not any(inside(os.path.realpath(path), p) for p in (repo, library)) and any(
                os.path.isfile(os.path.join(str(repo), *parts) + end) for end in (".py", os.sep + "__init__.py")):
            found.append(name)
    return sorted(found)


def begin(suite):
    """Before a run. Returns its name; a list of tests that is too long for one message is sent as unknown."""
    run, tests = os.urandom(8).hex(), tests_of(suite)
    tree = _trees[run] = tree_of(next((path for path, _ in tests if path), REPO))
    tests = named(tests, tree)
    _before[run] = code_files(tree)
    tell("unittest", "start", _before[run], tree, run=run, tests=tests if len(json.dumps(tests)) < 100000 else None, arguments=sys.argv[1:9])
    return run


def end(run, result):
    """``skipped``: whole tests, not parts of one (subTest). ``added`` and ``changed``: Python files that differ since the start."""
    tree = _trees.pop(run)
    old, new = _before.pop(run), code_files(tree)
    skipped = {id(test) for test, _ in result.skipped if type(test).__name__ not in ("_SubTest", "_ErrorHolder")}
    tell("unittest", "end", new, tree, run=run, ran=result.testsRun, skipped=len(skipped), replaced=replaced(tree),
         added=sorted(set(new) - set(old)), changed=sorted(k for k in {**old, **new} if old.get(k) != new.get(k)),
         passed=result.wasSuccessful() and not result.shouldStop)


def other(test):
    """A test of the repository that runs, but not through the runner of unittest: for example with pytest."""
    found = place(test)
    tree = tree_of(found[0]) if found[0] else REPO
    if not inside(found[0], tree):
        return False
    tell("unittest", "other", tree=tree, tests=named([found], tree))
    return True

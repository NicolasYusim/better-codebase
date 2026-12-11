"""Run one trusted command and clean up its process group or Windows job."""

import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import uuid


_GRACE = 0.25


def _signal_group(proc, sig):
    try:
        try:
            os.killpg(proc.pid, sig)
        except PermissionError:
            # Darwin may report EPERM for a group containing only the
            # unreaped leader. Retry after confirming/reaping that child.
            # An actual permission failure on a surviving group propagates.
            if proc.poll() is None:
                raise
            os.killpg(proc.pid, sig)
        return True
    except ProcessLookupError:
        return False


def _run_posix(argv, options, timeout):
    proc = subprocess.Popen(argv, **options, start_new_session=True)
    try:
        return proc.wait(timeout=timeout)
    finally:
        # The leader may exit before a child which ignores SIGTERM.
        try:
            if _signal_group(proc, signal.SIGTERM):
                time.sleep(_GRACE)
                _signal_group(proc, signal.SIGKILL)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def _windows_api():
    import ctypes
    from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR, LPVOID

    dll = ctypes.WinDLL("kernel32", use_last_error=True)

    def checked(result, function, args):
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
        return result

    for name, result, args in (
        ("CreateJobObjectW", HANDLE, [LPVOID, LPCWSTR]),
        ("OpenJobObjectW", HANDLE, [DWORD, BOOL, LPCWSTR]),
        ("AssignProcessToJobObject", BOOL, [HANDLE, HANDLE]),
        ("TerminateJobObject", BOOL, [HANDLE, DWORD]),
        ("CloseHandle", BOOL, [HANDLE]),
    ):
        fn = getattr(dll, name)
        fn.restype, fn.argtypes, fn.errcheck = result, args, checked
    return dll


def _windows_launcher(name, error_file, argv):
    # Join the parent's job *before* starting the command. A host which
    # disallows nested jobs gets a startup error without executing the check.
    try:
        api = _windows_api()
        job = api.OpenJobObjectW(0x0001, False, name)  # JOB_OBJECT_ASSIGN_PROCESS
        try:
            api.AssignProcessToJobObject(job, -1)  # GetCurrentProcess pseudo-handle
        finally:
            api.CloseHandle(job)
        return subprocess.call(argv)
    except OSError as exc:
        Path(error_file).write_text(str(exc), encoding="utf-8")
        return 1


def _run_windows(argv, options, timeout):
    api = _windows_api()
    name = "Local\\better-codebase-" + uuid.uuid4().hex
    job = api.CreateJobObjectW(None, name)
    try:
        with tempfile.TemporaryDirectory() as temp:
            error = Path(temp) / "startup-error"
            launcher = [sys.executable, "-I", "-S", str(Path(__file__).resolve()), name, str(error), *argv]
            proc = subprocess.Popen(launcher, **options, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    proc.send_signal(signal.CTRL_BREAK_EVENT)
                    proc.wait(timeout=_GRACE)
                except (OSError, subprocess.TimeoutExpired):
                    pass
                raise subprocess.TimeoutExpired(argv, timeout) from None
            finally:
                # Stop the launcher first, including when its startup deadline
                # expires just before it joins the job.
                proc.kill()
                proc.wait()
                api.TerminateJobObject(job, 1)
            if error.exists():
                raise OSError(error.read_text(encoding="utf-8"))
            return code
    finally:
        api.CloseHandle(job)


def run_managed(argv, *, cwd, env, stdout, stderr, timeout, stdin=subprocess.DEVNULL):
    """Use files for I/O so inherited stream handles cannot stall shutdown."""
    if subprocess.PIPE in (stdin, stdout, stderr):
        raise ValueError("managed commands require file-backed input and output")
    options = dict(cwd=cwd, env=env, stdin=stdin, stdout=stdout, stderr=stderr)
    if os.name == "posix":
        code = _run_posix(argv, options, timeout)
    elif os.name == "nt":
        code = _run_windows(argv, options, timeout)
    else:
        raise OSError("process-tree management is unavailable on this OS")
    return subprocess.CompletedProcess(argv, code)


if __name__ == "__main__" and os.name == "nt":
    sys.exit(_windows_launcher(sys.argv[1], sys.argv[2], sys.argv[3:]))

"""subprocess.run for the converter's child processes (studio.py, trace.py, lineart_trace.py).

On Windows a child started from a long-running or minimised console sometimes dies before it runs a line
with exit code 3221225794 (0xC0000142, STATUS_DLL_INIT_FAILED: the new console could not be set up).
Children here get no console of their own (CREATE_NO_WINDOW), and that one failure is retried twice.
"""
import subprocess
import sys
import time

DLL_INIT_FAILED = (3221225794, -1073741502)


def run(cmd, **kw):
    if sys.platform == "win32":
        kw["creationflags"] = kw.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
    kw.setdefault("stdin", subprocess.DEVNULL)
    check = kw.pop("check", False)
    for attempt in range(3):
        r = subprocess.run(cmd, **kw)
        if r.returncode not in DLL_INIT_FAILED:
            break
        time.sleep(0.5 * (attempt + 1))
    if check and r.returncode:
        raise subprocess.CalledProcessError(r.returncode, cmd, r.stdout, r.stderr)
    return r

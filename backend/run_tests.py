"""Run every backend test script (test_*.py) and print a pass / fail / skip table.

The tests are plain scripts (no pytest). Each one runs in its own process with a time limit.
Exit code 0 = passed, 77 = skipped (e.g. needs a running server), anything else = failed.

    python run_tests.py                 all scripts
    python run_tests.py billing email   only scripts whose name contains one of the words
    python run_tests.py --no-db         skip the scripts that need a Postgres database
    COVERAGE=1 python run_tests.py      also measure coverage (then: coverage combine && coverage report)

Most scripts use SQLite in memory. The ones that use DATABASE_URL write test users / tests to it,
so this runner refuses to run them against anything but a local database (localhost / 127.0.0.1 /
the CI service called "postgres"). Never point it at production.
"""
import os
import re
import signal
import subprocess
import sys
import time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
TIMEOUT = int(os.getenv("TEST_TIMEOUT", "300"))
SKIP = 77

# Scripts that read / write the database named by DATABASE_URL (the rest use SQLite in memory)
NEEDS_DB = {
    "test_brevo_email.py", "test_google_login.py", "test_multi_feature_update.py", "test_phase3_duration.py",
    "test_phase4_notice_board.py", "test_phase5_features.py", "test_quiz_cascade_delete_e2e.py",
    "test_resend_email_flow.py", "test_concurrent_start.py",
}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "postgres", "db"}


def db_is_local() -> bool:
    url = os.getenv("DATABASE_URL", "")
    if not url:
        return False
    host = urlparse(re.sub(r"^[a-z0-9+]+://", "x://", url)).hostname or ""
    return host in LOCAL_HOSTS


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    no_db = "--no-db" in sys.argv
    scripts = sorted(f for f in os.listdir(HERE) if f.startswith("test_") and f.endswith(".py"))
    if args:
        scripts = [s for s in scripts if any(a in s for a in args)]

    local_db = db_is_local()
    rows, failed = [], 0
    for name in scripts:
        if name in NEEDS_DB and (no_db or not local_db):
            why = "--no-db" if no_db else "DATABASE_URL is not a local database"
            rows.append((name, "SKIP", 0.0, why))
            continue
        t0 = time.time()
        # -X faulthandler: on a time-out the script gets SIGABRT and prints where every thread was stuck
        cmd = [sys.executable, "-X", "faulthandler", "-u"]
        if os.getenv("COVERAGE"):
            cmd += ["-m", "coverage", "run", "--rcfile", os.path.join(HERE, ".coveragerc")]
        proc = subprocess.Popen(cmd + [name], cwd=HERE,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            out, _ = proc.communicate(timeout=TIMEOUT)
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            proc.send_signal(signal.SIGABRT)
            try:
                out, _ = proc.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, _ = proc.communicate()
            rc, out = -1, (out or "") + f"\ntimed out after {TIMEOUT}s"
        dt = time.time() - t0
        last = next((l.strip() for l in reversed(out.splitlines()) if l.strip()), "")
        if rc == 0:
            rows.append((name, "PASS", dt, ""))
        elif rc == SKIP:
            rows.append((name, "SKIP", dt, last))
        else:
            failed += 1
            rows.append((name, "FAIL", dt, last))
            sys.stderr.write(f"\n----- {name} (exit {rc}) -----\n{out[-8000:]}\n")

    width = max(len(r[0]) for r in rows) if rows else 10
    print()
    for name, status, dt, note in rows:
        print(f"{status:4}  {name:<{width}}  {dt:6.1f}s  {note[:110]}")
    counts = {s: sum(1 for r in rows if r[1] == s) for s in ("PASS", "FAIL", "SKIP")}
    print(f"\n{counts['PASS']} passed, {counts['FAIL']} failed, {counts['SKIP']} skipped ({len(rows)} scripts)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

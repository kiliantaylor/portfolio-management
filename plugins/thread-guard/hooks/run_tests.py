#!/usr/bin/env python3
"""Run the plugin's whole test suite at once and record the result for exactly this code.

Why (Kilian 2026-12-22: "if something runs slow, figure it out and speed it up"): one file after another the suite took 126 s,
and in one evening three code reviews each ran it again (232, 137 and 22 s) although the builder had just run it. Here every
test_*.py runs in its own process, one worker per processor core (126 s to 43 s), and the result is saved under a hash of the code it ran
on, so approach_gate.py can put it in the build review's brief and nobody runs it again for the same code.

    python3 run_tests.py            run every test; prints the failures, the slowest files and the time; exit 1 on a failure
    python3 run_tests.py a b        only test_a.py and test_b.py (after a failure); not recorded as a suite result
The hash covers every file of the plugin and the project's valuation/*.py and routines/*.py, which some hooks and tests load.
Tests: python3 test_run_tests.py
"""
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import glob, hashlib, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
VAL = '/mnt/project-files/valuation'
RESULT = os.environ.get('RUN_TESTS_RESULT', '/tmp/thread-guard-suite.json')


def code_hash(here=HERE, val=VAL):
    h, top = hashlib.sha256(), os.path.dirname(here)
    files = [os.path.join(d, f) for d, sub, fs in os.walk(top) if '__pycache__' not in d for f in fs]
    for p in sorted(files):
        h.update(os.path.relpath(p, top).encode() + b'\0')
        with open(p, 'rb') as f: h.update(hashlib.sha256(f.read()).digest())
    for p in sorted(glob.glob(os.path.join(val, '*.py')) + glob.glob(os.path.join(os.path.dirname(val), 'routines', '*.py'))):  # a network folder: size and time of change, not the bytes
        s = os.stat(p); h.update(f'{p}\0{s.st_size}\0{s.st_mtime_ns}\0'.encode())
    return h.hexdigest()


def run(names=(), here=HERE):
    files = [os.path.join(here, f'test_{n}.py') for n in names] or sorted(glob.glob(os.path.join(here, 'test_*.py')))
    code, t0 = code_hash(here), time.time()

    def one(p):
        t = time.time()
        r = subprocess.run([sys.executable, '-B', p], capture_output=True, text=True, cwd=here)
        return dict(file=os.path.basename(p), ok=r.returncode == 0, seconds=round(time.time() - t, 1), out=(r.stdout + r.stderr)[-3000:])
    with ThreadPoolExecutor(os.cpu_count() or 1) as ex: rows = list(ex.map(one, files))
    res = dict(code=code, files=len(rows), failed=[r['file'] for r in rows if not r['ok']], seconds=round(time.time() - t0, 1),
               slowest=[[r['file'], r['seconds']] for r in sorted(rows, key=lambda r: -r['seconds'])[:3]])
    if code_hash(here) != code: res['code'] = None  # a file changed while the tests ran: the result is of no one version
    if not names:
        with open(RESULT + '.tmp', 'w') as f: json.dump(res, f)
        os.replace(RESULT + '.tmp', RESULT)
    return res, rows


def recorded(here=HERE):
    """The saved suite result for exactly the code on disk now, or None."""
    try: r = json.load(open(RESULT))
    except (OSError, ValueError): return None
    return r if r.get('code') and r['code'] == code_hash(here) else None


def main(argv):
    res, rows = run(argv)
    for r in rows:
        if not r['ok']: print(f'FAILED {r["file"]}\n{r["out"]}\n')
    print(f'{res["files"]} test files, {len(res["failed"])} failed, {res["seconds"]} s; slowest: ' + ', '.join(f'{f} {s} s' for f, s in res['slowest']))
    return 1 if res['failed'] else 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))

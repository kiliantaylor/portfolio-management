#!/usr/bin/env python3
"""Run the plugin's whole test suite at once and record the result for exactly this code.

Why (Kilian 2026-12-22: "if something runs slow, figure it out and speed it up"): one file after another the suite took 126 s,
and in one evening three code reviews each ran it again (232, 137 and 22 s) although the builder had just run it. Here every
test_*.py runs in its own process, one worker per processor core (126 s to 43 s), and the result is saved under a hash of the code it ran
on, so nobody runs it again for the same code.

    python3 run_tests.py            the tests of what changed: since the last full run here, else since origin/main; exit 1 on a failure
    python3 run_tests.py --all      every test, once before a merge; one that already passed on exactly this code is not run again
    python3 run_tests.py a b        only test_a.py and test_b.py
EVERY RUN KEEPS ITS RECORD (Kilian 2026-12-24: "make all runs follow a protocol that keeps a record"; every test had been run twice, since the first run left
none for the merge). Each test's result is saved as it ends, for exactly the plugin files it ran on, whichever way it was started: alone, in a loop, in a run
that is cut off, or by hand (testrun.py brings it here). Once every test has a result for the same files, that is the full run merge_check.py asks for.
Inside approach_gate.py try nothing saved is kept, so no test starts there.
Why not every test each time (Kilian 2026-12-24: "this has taken an hour stop taking so long"): it was run again after each small edit.
A changed file's tests are test_FILE.py and every test that imports it; a changed test is run itself; one that failed in the last full
run is run again. A file no test covers that way, or one that every hook goes through (WIDE), takes the full run.
A file that takes over LONGEST_S seconds or starts Python more than STARTS times counts as failed (Kilian 2026-12-24: "never do that"), and
merge_check.py lets a plugin change be merged only when a full run of exactly its files is recorded here with none failed.
The hash covers every file of the plugin and the project's valuation/*.py and routines/*.py, which some hooks and tests load.
Tests: python3 test_run_tests.py
"""
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import ctypes, fcntl, glob, hashlib, json, os, re, signal, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
VAL = '/mnt/project-files/valuation'
RESULT = '/tmp/thread-guard-suite.json'   # the last full run; beside it, one file for each version of the plugin with the result of each test

LIBC = ctypes.CDLL(None)


def code_hash(here=HERE, val=VAL):
    h, top = hashlib.sha256(), os.path.dirname(here)
    files = [os.path.join(d, f) for d, sub, fs in os.walk(top) if '__pycache__' not in d for f in fs]
    for p in sorted(files):
        h.update(os.path.relpath(p, top).encode() + b'\0')
        with open(p, 'rb') as f: h.update(hashlib.sha256(f.read()).digest())
    for p in sorted(glob.glob(os.path.join(val, '*.py')) + glob.glob(os.path.join(os.path.dirname(val), 'routines', '*.py'))):  # a network folder: size and time of change, not the bytes
        s = os.stat(p); h.update(f'{p}\0{s.st_size}\0{s.st_mtime_ns}\0'.encode())
    return h.hexdigest()


# A slow test is a failed one (Kilian 2026-12-24: "never do that", on tests that started Python anew for every check, and "THATS RIDICULOUS", on slow steps that ended in a note).
LONGEST_S = 60   # four side by side; the slowest took 41 s so when this was set, after a fix, and 296 s before it
STARTS = 100     # the most any file needed then was 70; the four slow ones had started it over 1,000 times each
WIDE = ('run.py', 'session_log.py', 'hooks.json', 'checks.json', 'testenv.py')


# loaded by every Python the tests start; then the one it stands before, such as a trial run's (approach_gate.py try)
COUNTER = '''import os, sys
n = os.environ.get('TG_STARTS', '')
if os.path.dirname(n) == os.path.dirname(os.path.abspath(__file__)): open(n, 'a').write('x')   # not of a run inside this one
sys.path[:] = [p for p in sys.path if os.path.abspath(p) != os.path.dirname(os.path.abspath(__file__))]
del sys.modules['sitecustomize']
try: import sitecustomize
except ImportError: pass
'''


def prints(here=HERE):
    """{file of the plugin: hash of its text}."""
    top, out = os.path.dirname(here), {}
    for d, _, fs in os.walk(top):
        if '__pycache__' in d: continue
        for f in fs:
            with open(os.path.join(d, f), 'rb') as h: out[os.path.relpath(os.path.join(d, f), top)] = hashlib.sha256(h.read()).hexdigest()
    return out


def blobs(here=HERE):
    """{file of the plugin: the id git gives its text}, which GitHub names for a commit too (merge_check.py)."""
    top, out = os.path.dirname(here), {}
    for f in prints(here):
        with open(os.path.join(top, f), 'rb') as h: b = h.read()
        out[f] = hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()
    return out


def since_main(here=HERE):
    """The plugin's files that differ from origin/main, committed or not. None: not known."""
    g = lambda *a: subprocess.run(['git', '-C', os.path.dirname(here), *a], capture_output=True, text=True)
    a, b = g('diff', '--name-only', '--relative', 'origin/main'), g('ls-files', '--others', '--exclude-standard')
    return None if a.returncode or b.returncode else sorted(set(a.stdout.split('\n') + b.stdout.split('\n')) - {''})


def touched(here=HERE):
    """(the tests to run for what changed or None for all of them, why)."""
    try: last = json.load(open(RESULT))
    except (OSError, ValueError): last = {}
    now, was = prints(here), last.get('prints') if last.get('here') == here else None
    changed = sorted(p for p in {*now, *was} if now.get(p) != was.get(p)) if was else since_main(here)
    if changed is None: return None, 'what changed is not known'
    if was and not changed and last.get('code') != code_hash(here): return None, 'the project scripts some tests load changed'
    code = [os.path.basename(p) for p in changed if p.endswith(('.py', 'hooks.json', 'checks.json'))]
    wide = [f for f in code if f in WIDE]
    if wide: return None, f'every hook goes through {wide[0]}'
    text = {}
    for p in glob.glob(os.path.join(here, 'test_*.py')):
        with open(p, encoding='utf-8') as h: text[os.path.basename(p)] = '\n'.join(re.findall(r'^.*\bimport\b.*$', h.read(), re.M))
    out = {f for f in (last.get('failed') or []) if was and f in text}
    for f in code:
        mine = {f} & set(text) or {t for t, s in text.items() if t == 'test_' + f or re.search(r'(?<!\w)' + re.escape(f[:-3]) + r'(?!\w)', s)}
        if not mine and f in map(os.path.basename, now) and not f.startswith('test_'): return None, f'no test imports {f}'
        out |= mine
    return sorted(f[5:-3] for f in out), 'changed: ' + (', '.join(code) or 'no code')


def version(here=HERE): return hashlib.sha256(json.dumps(blobs(here), sort_keys=True).encode()).hexdigest()


def results(ver):
    """{test file: its last result on this version of the plugin}."""
    try: return json.load(open(f'{RESULT}.{ver[:16]}'))
    except (OSError, ValueError): return {}


def save(ver, code, r, here):
    """Keep one test's result; once every test has one, write the full run. False: a plugin file changed while it ran, so it is of no one version."""
    def put(path, d):
        with open(path + '.tmp', 'w') as f: json.dump(d, f)
        os.replace(path + '.tmp', path)
    with open(RESULT + '.lock', 'w') as k:
        fcntl.flock(k, fcntl.LOCK_EX)
        if version(here) != ver: return False
        got = {**results(ver), r['file']: dict(ok=r['ok'], seconds=r['seconds'], code=code)}
        put(f'{RESULT}.{ver[:16]}', got)
        names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(here, 'test_*.py')))
        if all(n in got for n in names):
            put(RESULT, dict(code=code if all(got[n]['code'] == code for n in names) else ver, here=here, prints=prints(here), blobs=blobs(here), files=len(names),
                             failed=[n for n in names if not got[n]['ok']], seconds=round(sum(got[n]['seconds'] for n in names), 1)))
    return True


def left(here=HERE):
    """The tests with no pass yet on exactly this code."""
    got, code = results(version(here)), code_hash(here)
    return [f[5:-3] for f in sorted(os.path.basename(p) for p in glob.glob(os.path.join(here, 'test_*.py'))) if not (got.get(f, {}).get('ok') and got[f]['code'] == code)]


def _ends_with_us():
    """In a test's process before it starts: the system kills it when this run ends, however it ends (Kilian 2026-12-24: "THIS BETTER NOT MEAN IF I SAY STOP A THREAD WONT STOP")."""
    LIBC.prctl(1, signal.SIGKILL)   # PR_SET_PDEATHSIG


def run(names=(), here=HERE):
    if os.environ.get('APPROACH_TRIAL'): raise SystemExit('NOT RUN: inside approach_gate.py try the result would be thrown away and the tests would have to be run again. Run run_tests.py by itself.')
    files = [os.path.join(here, f'test_{n}.py') for n in names] or sorted(glob.glob(os.path.join(here, 'test_*.py')))
    code, ver, t0 = code_hash(here), version(here), time.time()

    count = tempfile.mkdtemp(prefix='tg_starts_')
    with open(os.path.join(count, 'sitecustomize.py'), 'w') as f: f.write(COUNTER)

    def one(p):
        t, n = time.time(), os.path.join(count, os.path.basename(p) + '.n')
        r = subprocess.run([sys.executable, '-B', p], capture_output=True, text=True, cwd=here, preexec_fn=_ends_with_us if sys.platform == 'linux' else None, env=dict(os.environ, TG_STARTS=n, PYTHONPATH=os.pathsep.join([count] + [x for x in [os.environ.get('PYTHONPATH')] if x])))
        s, starts = round(time.time() - t, 1), os.path.getsize(n) if os.path.exists(n) else 0
        slow = [x for x in (s > LONGEST_S and f'TOO SLOW: it took {s} s, and no test file may take more than {LONGEST_S}.', starts > STARTS and f'STARTS PYTHON {starts} TIMES, and no test file may do so more than {STARTS} times: start the hooks with testwarm.py.') if x]
        row = dict(file=os.path.basename(p), ok=r.returncode == 0 and not slow, seconds=s, starts=starts, out=''.join(x[:600] + '\n' for x in (r.stdout + r.stderr)[:-3000].split('\n') if x.startswith('FAIL')) + (r.stdout + r.stderr)[-3000:] + ''.join('\n' + x + ' Find what takes the time and fix it now (Kilian 2026-12-24).' for x in slow))
        return dict(row, saved=save(ver, code, row, here))
    with ThreadPoolExecutor(os.cpu_count() or 1) as ex: rows = list(ex.map(one, files))
    res = dict(files=len(rows), failed=[r['file'] for r in rows if not r['ok']], seconds=round(time.time() - t0, 1), unsaved=[r['file'] for r in rows if not r['saved']],
               slowest=[[r['file'], r['seconds']] for r in sorted(rows, key=lambda r: -r['seconds'])[:3]])
    return res, rows


def main(argv, here=HERE):
    names, why = [a for a in argv if a != '--all'], ''
    if '--all' in argv: names = None
    elif not names:
        names, why = touched(here)
        print(f'{why}: ' + ('every test' if names is None else ' '.join(names) or 'no test to run') + ('' if names is None else '. Before a merge, once: run_tests.py --all'))
    if names is None:
        names, n = left(here), len(glob.glob(os.path.join(here, 'test_*.py')))
        if len(names) < n: print(f'{n - len(names)} of {n} tests already passed on exactly this code: not run again.')
    if not names: return 0
    res, rows = run(names, here)
    for r in rows:
        if not r['ok']: print(f'FAILED {r["file"]}\n{r["out"]}\n')
        elif len(rows) == 1: print(r['out'].rstrip())
    print(f'{res["files"]} test files, {len(res["failed"])} failed, {res["seconds"]} s; slowest: ' + ', '.join(f'{f} {s} s' for f, s in res['slowest']))
    if res['unsaved']: print(f'NOT SAVED: a plugin file changed while {len(res["unsaved"])} of them ran, so their result is of no one version. Leave the files alone until the tests end.')
    return 1 if res['failed'] or res['unsaved'] else 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))

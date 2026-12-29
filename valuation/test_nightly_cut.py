"""nightly.py: a step that does nothing is said while it lasts, price pulls included, and a command's time limit stops the command,
not the run. No nightly is run. python3 test_nightly_cut.py"""
import contextlib, io, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nightly, runlock, side_by_side
nightly.IDLE_LOOK_S = .5


def step(cmd):
    e = io.StringIO()
    with contextlib.redirect_stderr(e): r = nightly.Run._run(['sh', '-c', cmd], T, 60, 'a step')
    assert r[0] and r[1] == 'end\n', r; return e.getvalue()


def quick_step():
    assert step('sleep 0.1; echo end') == ''


def idle_step():
    said = step('sleep 1.8; echo end'); assert said.count('STALLED STEP') == 1 and os.listdir(runlock.NOTICES) == [], said  # idle: said once, during it, and gone after it
    assert nightly.TOLD.decode() in said  # the stall line carries the same mark


def busy_step():
    assert step(f'{sys.executable} -c "\nimport time; t = time.time()\nwhile time.time() - t < 1.8: pass"; echo end') == ''  # slow but working


def little_work():
    assert step('for i in 1 2 3 4 5 6 7 8 9; do sleep .2; echo x > /dev/null; done; echo end') == ''  # a little work now and then


def time_limit():
    r = nightly.Run._run(['sh', '-c', 'echo part; sleep 9'], T, .5, 'x'); assert not r[0] and r[1] == 'part\n' and 'timed out after' in r[2], r


def limit_ends_all():
    # at its time limit a step ends with everything it started; one that had cut itself loose no longer holds up the run either
    import time
    for cmd, left in ((f'echo part; sh -c "sleep 9; touch {T}/late" & wait', False), (f'echo part; (setsid sh -c "sleep 9" &) ; sleep 9', True)):
        t0 = time.time(); r = nightly.Run._run(['sh', '-c', cmd], T, .5, 'x'); took = time.time() - t0
        assert not r[0] and r[1] == 'part\n' and 'timed out after' in r[2] and took < 5, (r, took)


def price_pull():
    # a price pull is watched too, and two steps side by side keep their own notices
    import threading, time
    open(f'{T}/pull.py', 'w').write('import time; time.sleep(3); print("end")'); e = io.StringIO()
    with contextlib.redirect_stderr(e):
        L = [threading.Thread(target=nightly.watched, args=([sys.executable, f'{T}/pull.py', n], 60)) for n in 'ab']; [x.start() for x in L]
        time.sleep(2.2); seen = os.listdir(runlock.NOTICES); [x.join() for x in L]
    assert e.getvalue().count('STALLED STEP') == 2 and len(seen) == 2 and os.listdir(runlock.NOTICES) == [], (e.getvalue(), seen)
    r = nightly.watched([sys.executable, f'{T}/pull.py'], .3); assert r.returncode == 1 and r.stderr.startswith('timed out'), r
    assert 'subprocess.run' not in open(f'{HERE}/nightly.py').read().split('def step1(')[1].split('\ndef ')[0]


import json, re, subprocess, threading, time
os.environ['ONCE_TRACE'] = os.devnull  # the small programs below are scratch files: once_site would record every call in them, and their timing is what is tested
stub = open(f'{HERE}/nightly.py').read(); j = stub.index("TOLD = b'")
def cmd(name, body):
    with open(f'{T}/{name}.py', 'w') as f: f.write('import json, os, subprocess, sys, time\ndef say(s): print(s, file=sys.stderr, flush=True)\ndef main():\n' + body + '\n' + stub[j:])
    return [sys.executable, f'{T}/{name}.py']
def go(c, *a): return subprocess.run([*c, *a], capture_output=True, text=True)
def follow(r): return re.search(r'--follow (\S+)', r.stderr).group(1)


def followed():
    n = cmd('n', '    say("start"); time.sleep(float(sys.argv[1])); print("summary"); open(sys.argv[2], "w").close(); sys.exit(3)')
    r = go(['timeout', '1', *n], '3', f'{T}/ended'); assert r.returncode == 124 and 'start' in r.stderr and 'was not stopped' in r.stderr and not os.path.exists(f'{T}/ended'), r
    r = go(n, '--follow', follow(r)); assert (r.returncode, r.stdout, r.stderr) == (3, 'summary\n', '') and os.path.exists(f'{T}/ended'), r  # what was read is not said twice
    r = go(n, '0.1', f'{T}/e2'); assert (r.returncode, r.stdout, r.stderr) == (3, 'summary\n', 'start\n'), r


def each_wait():
    # each wait or stall ends the command while it lasts, so an idle thread is woken; the run goes on
    w = cmd('w', '    say(sys.argv[1]); time.sleep(2); say(sys.argv[2]); time.sleep(2); print("summary")')
    line = lambda who: runlock._waiting(dict(run=who, t=time.time(), token='z', machine='x', hb=time.time()))
    t0 = time.time(); r = go(w, line('A'), line('B')); assert r.returncode == 3 and '"A"' in r.stderr and '"B"' not in r.stderr and time.time() - t0 < 1.9, r
    r = go(w, '--follow', follow(r)); assert r.returncode == 3 and '"B"' in r.stderr and '"A"' not in r.stderr, r
    r = go(w, '--follow', follow(r)); assert (r.returncode, r.stdout, r.stderr) == (0, 'summary\n', ''), r


def lock_wait():
    # the nightly's real lock wait reaches the command's output, not only its log
    runlock.DIR, runlock.LEGACY, runlock.SETTLE, runlock.CONFIRM, runlock.POLL = f'{T}/locks', f'{T}/none', 0, 0, .1; os.makedirs(runlock.DIR); import json
    held = f'{runlock.DIR}/000000000000001-z.json'; json.dump(dict(token='z', run='other', t=1.0, pid=1, pid_start=1, machine='x', hb=time.time(), stale_s=10800), open(held, 'w'))
    class R: D = '2026-12-23'; log = staticmethod(lambda m: logged.append(m))
    logged, e = [], io.StringIO(); threading.Timer(.5, os.remove, [held]).start()
    with contextlib.redirect_stderr(e): nightly.take_lock(R, 'x')()
    assert nightly.TOLD.decode() in e.getvalue() and '"other"' in e.getvalue() and '"other"' in logged[0], (e.getvalue(), logged)


def killed():
    k = cmd('k', '    os.kill(os.getpid(), 9)'); assert go(k).returncode == 137


def own(f):  # its own folder for each case
    def go_():
        global T
        T = tempfile.mkdtemp(); runlock.NOTICES = f'{T}/waits'; f()
    return f.__name__, go_


# they mostly wait, so all of them at once
CASES = [quick_step, idle_step, busy_step, little_work, time_limit, limit_ends_all, price_pull, followed, each_wait, lock_wait, killed]
side_by_side.run([own(f) for f in CASES], len(CASES))
print('test_nightly_cut ok')

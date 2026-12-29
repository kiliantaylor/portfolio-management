"""runlock.py: a run that is over never holds the lock, a run that is going is never pushed off it, and a wait says who holds it.
Scratch folder, shortened waits. python3 test_runlock.py [PATH of another runlock.py: only the release race, to compare]"""
import importlib.util, json, os, signal, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import side_by_side
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'runlock.py')


def load(d, **k):
    sp = importlib.util.spec_from_file_location('rl', SRC); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    m.DIR, m.LEGACY = f'{d}/locks', f'{d}/nightly.lock'
    for a, b in dict(dict(SETTLE=0, CONFIRM=0, POLL=.05), **k).items(): setattr(m, a, b)
    return m


def race(m, rounds=25):
    """Release while a heartbeat is halfway through writing the ticket: the write is slowed so every round hits it."""
    d, back = os.path.dirname(m.DIR), 0
    real, mid = json.dump, threading.Event()
    def slow(o, f, *a, **k):
        if threading.current_thread() is not threading.main_thread(): mid.set(); time.sleep(.03)
        return real(o, f, *a, **k)
    exists = os.path.exists
    def seen(p):  # the old code's gap: the ticket is there when the heartbeat looks and gone when it writes
        r = exists(p)
        if str(p).startswith(m.DIR) and threading.current_thread() is not threading.main_thread(): mid.set(); time.sleep(.03)
        return r
    json.dump, os.path.exists = slow, seen
    try:
        for i in range(rounds):
            m.DIR = f'{d}/r{i}'  # the old heartbeat never stops once it has brought a ticket back
            tok = m.take('x', heartbeat=True, log=lambda s: None); mid.clear(); mid.wait(2); m.release(tok); time.sleep(.08)
            left = [n for n in os.listdir(m.DIR) if tok in n]; back += bool(left)
            for n in left: os.remove(f'{m.DIR}/{n}')
    finally: json.dump, os.path.exists = real, exists
    return back


if len(sys.argv) > 1:
    n = race(load(tempfile.mkdtemp(), HB_EVERY=.01)); print(f'{n} of 25 released tickets came back'); sys.exit(0)


def release_race():
    assert race(load(tempfile.mkdtemp(), HB_EVERY=.01)) == 0


def own(f):  # its own folder, lock and child program for each case
    def go():
        global T, m, now, CHILD
        T = tempfile.mkdtemp(); m = load(T); os.makedirs(m.DIR); now = time.time()
        CHILD = child()
        f()
    return f.__name__, go


def child():
    return f'''import sys, time, subprocess; sys.argv = ["t"]; sys.path.insert(0, {HERE!r}); import runlock as m
m.DIR, m.LEGACY, m.SETTLE, m.CONFIRM = {m.DIR!r}, {m.LEGACY!r}, 0, 0
tok = m.take("rebuild"); STEP
try: print("in", flush=True); time.sleep(60)  # inside the try: a stop signal can come right after "in"
finally: print("unwound", flush=True)'''


def start(step=''):
    p = subprocess.Popen([sys.executable, '-c', CHILD.replace('STEP', step)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert p.stdout.readline() == 'in\n', p.stderr.read()
    return p


def ticket(name, **k):
    r = dict(dict(token=name, run=name, t=now, pid=1, machine='elsewhere', pid_start=1, hb=time.time(), stale_s=10800), **k)
    json.dump(r, open(f'{m.DIR}/{int(r["t"] * 1000):015d}-{name}.json', 'w')); return r


def clear():
    for n in os.listdir(m.DIR): os.remove(f'{m.DIR}/{n}')


def cut_off():
    # cut off by a time limit (what happened 2026-12-23): finally blocks run, the lock is gone when the process is
    p = start(); q = m.queue(); assert len(q) == 1 and m.alive(q[0]) is True and 'still running on this machine' in m.describe(q[0]), q
    p.send_signal(signal.SIGTERM); out, err = p.communicate(timeout=10)
    assert p.returncode == 143 and 'unwound' in out and 'cut off (SIGTERM)' in err and os.listdir(m.DIR) == [], (p.returncode, out, err)
    # killed outright: the next look clears it, no wait
    p = start(); p.kill(); p.wait(); assert len(os.listdir(m.DIR)) == 1 and m.queue() == [] and os.listdir(m.DIR) == []


def step_outlives_its_run():
    # killed outright while a step it started still writes: held until that step ends
    p = start('c = subprocess.Popen(["sleep", "3"])'); p.kill(); p.wait(); assert len(m.queue()) == 1
    time.sleep(3.3); assert m.queue() == []


def stopped_by_a_signal():
    # stopped by a signal: its steps end before the lock is free
    p = start(f'c = subprocess.Popen(["sleep", "61.7{os.getpid()}"])'); p.terminate(); p.wait(); time.sleep(.3)
    assert m.queue() == [] and subprocess.run(['pgrep', '-f', f'sleep 61.7{os.getpid()}'], capture_output=True).returncode == 1


def step_ignores_the_signal():
    # one that ignores the signal is killed before the lock is free
    p = start(f'import signal; c = subprocess.Popen([sys.executable, "-c", "import signal,time; signal.signal(15, signal.SIG_IGN); time.sleep(62.7{os.getpid()})"]); time.sleep(.5)'); p.terminate(); p.wait()
    assert m.queue() == [] and subprocess.run(['pgrep', '-f', f'sleep.62.7{os.getpid()}'], capture_output=True).returncode == 1


def tickets():
    # a live run is never pushed off, however old or silent its ticket is
    p = start(); n = os.listdir(m.DIR)[0]; r = json.load(open(f'{m.DIR}/{n}')); r.update(t=now - 9e4, hb=now - 9e4); json.dump(r, open(f'{m.DIR}/{n}', 'w'))
    assert len(m.queue()) == 1; p.kill(); p.wait(); m.queue()
    # another machine: alive while it shows signs of life, whatever its process number is here; dead only after HB_STALE of silence
    ticket('far', hb=time.time() - m.HB_STALE + 20, pid=99999999); assert len(m.queue()) == 1 and m.alive(m.queue()[0]) is None
    assert 'another machine, last sign of life' in m.describe(m.queue()[0]); clear()
    ticket('far', hb=time.time() - m.HB_STALE - 1); assert m.queue() == []
    # a process number used again by another program is not the run
    ticket('reused', machine=m._machine(), pid=os.getpid(), pid_start=1); assert m.queue() == []
    ticket('noid', machine=None, pid=99999999); assert len(m.queue()) == 1; clear()  # no machine name: only its age and heartbeat count
    # old tickets, written before this version
    r = ticket('old'); [r.pop(k) for k in ('machine', 'pid_start')]; clear(); json.dump(r, open(f'{m.DIR}/1-old.json', 'w')); assert len(m.queue()) == 1; clear()
    # a ticket being rewritten counts as held
    open(f'{m.DIR}/{int(now * 1000):015d}-half.json', 'w').close(); assert len(m.queue()) == 1; clear()
    # handed to a thread: the process may go, the lock stays until release or its limit
    tok = m.take('publish'); m.hand_off(tok, 1200); r = m.queue()[0]
    assert m.alive(r) is None and 'waits for its thread to upload it' in m.describe(r) and m.held(tok) and not m._held
    assert m.adopt(tok) == tok and m.alive(m.queue()[0]) and m.adopt(tok) is None; m.hand_off(tok, 1200)  # a rerun keeps its place
    r = m.queue()[0]; r.pop('_path'); clear(); ticket(tok, **dict(r, token=tok, handed=time.time() - 1201)); assert m.queue() == []


def the_wait_speaks():
    # the wait says who holds it and whether it lives, once, then goes on when it is free
    ticket('first', t=now - 100, run='nightly 2026-12-23'); said = []
    threading.Timer(.4, clear_first := lambda: os.remove(f'{m.DIR}/{int((now - 100) * 1000):015d}-first.json')).start()
    tok = m.take('second', log=said.append); w = [s for s in said if s.startswith('WAITING')]
    assert len(w) == 1 and 'nightly 2026-12-23' in w[0] and 'last sign of life' in w[0], said
    m.NOTICES = f'{T}/waits'; m.notice('x'); assert json.load(open(f'{m.NOTICES}/{os.getpid()}-wait.json'))['text'] == 'x'; m.notice('y', 7); m.notice(None); assert os.listdir(m.NOTICES) == [f'{os.getpid()}-7.json']; m.notice(None, 7); assert os.listdir(m.NOTICES) == []
    assert m.release(tok) and not m.release(tok) and os.listdir(m.DIR) == []


def never_two_holders():
    # never two holders: 6 processes at once, each writes that it is in and out
    log = f'{T}/log'; code = CHILD.split('tok =')[0].replace('SETTLE, m.CONFIRM = ', 'SETTLE, m.CONFIRM, m.POLL = ').replace(', 0, 0\n', ', .5, .1, .1\n') + f'''tok = m.take("c", log=lambda s: None)
open({log!r}, "a").write("in\\n"); time.sleep(.1); open({log!r}, "a").write("out\\n"); m.release(tok)'''
    ps = [subprocess.Popen([sys.executable, '-c', code]) for _ in range(6)]; assert all(p.wait(60) == 0 for p in ps)
    assert open(log).read().split() == ['in', 'out'] * 6


def age():
    # age never ends a ticket its run keeps rewriting; a handed-over one ends at its limit; a ticket taken away by mistake is kept alive again
    old = dict(token='o', run='o', t=time.time() - 40000, pid=1, machine='elsewhere', pid_start=1, stale_s=1200)
    assert m._over(dict(old, hb=time.time()), 'x') is None and m._over(dict(old, hb=time.time() - 700), 'x') and m._over(dict(old, handed=time.time() - 1300), 'x')
    k = load(tempfile.mkdtemp(), HB_EVERY=.02); tok = k.take('kept'); h = k._held[tok]
    with h['lock']: os.remove(h['path'])
    time.sleep(.1); assert not os.path.exists(h['path'])
    with h['lock']: k._write(h)
    was = h['rec']['hb']; time.sleep(.2)
    with h['lock']: assert k._read(h['path'])['hb'] > was
    k.release(tok)


# the command says at once who holds the lock, and takes it when it is free
def cli(*a, settle=0): return subprocess.run([sys.executable, '-c', f'import runpy, sys, runlock as r; src = open(r.__file__).read().replace("SETTLE, CONFIRM, POLL = 45, 15, 15", "SETTLE, CONFIRM, POLL = {settle}, 0, 1"); sys.argv = ["runlock.py", *{list(a)!r}]; g = dict(__name__="x", __file__=r.__file__); i = src.index("if __name__ ==" + " \'__main__\'"); exec(src[:i], g); g["DIR"], g["LEGACY"] = {m.DIR!r}, {m.LEGACY!r}; g["__name__"] = "__main__"; exec(src[i:], g)'], cwd=HERE, capture_output=True, text=True)


def command_busy():
    clear(); ticket('busy'); t0 = time.time(); x = cli('take', 'publish'); assert x.returncode == 3 and '"busy"' in x.stderr and '--wait-min 90' in x.stderr and time.time() - t0 < 5, x


def command_late_holder():
    clear(); late = f'{m.DIR}/000000000000001-l.json'  # a holder whose ticket shows up only after the first look
    th = threading.Timer(1.0, lambda: json.dump(dict(token='l', run='late', t=1.0, pid=1, pid_start=1, machine='x', hb=time.time(), stale_s=10800), open(late, 'w'))); th.start()
    x = cli('take', 'publish', settle=3); th.join(); assert x.returncode == 3 and '"late"' in x.stderr and 'take "publish" --wait-min 90' in x.stderr and 'still waiting' not in x.stderr and len(os.listdir(m.DIR)) == 1, x


def command_free():
    clear(); x = cli('take', 'publish'); assert x.returncode == 0 and x.stdout.strip(), x; assert cli('release', x.stdout.strip()).stdout.strip() == 'released'


# one run at a time on one company's model
def hold(sym, secs, d, t=None): return subprocess.Popen([sys.executable, '-c', f'import sys, time; sys.path.insert(0, {HERE!r}); import runlock as r; r.DIR = {d!r}; r.SEEN_S = 1; r.turn({sym!r}, "fix"); w = r.sure(); print("in", w, time.time(), flush=True); time.sleep({secs}); print("out", time.time(), flush=True)'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def one_company():
    d = tempfile.mkdtemp(); a = hold('NVDA', 3, d); a.stdout.readline(); b, c = hold('NVDA', 0, d), hold('AMAT', 0, d); A, B, C = (x.communicate(timeout=60) for x in (a, b, c))
    assert float(B[0].split()[2]) >= float(A[0].split()[-1]) and 'WAITING' in B[1] and '"fix NVDA"' in B[1], (A, B); assert 'WAITING' not in C[1] and float(C[0].split()[2]) < float(A[0].split()[-1]), 'another company is not held up'
    assert not os.listdir(f'{d}/NVDA'), 'nothing is left behind'


def company_run_dies():
    d = tempfile.mkdtemp(); a = hold('NVDA', 60, d); a.stdout.readline(); a.kill(); a.wait(); assert os.listdir(f'{d}/NVDA'); t = time.time(); b = hold('NVDA', 0, d).communicate(timeout=60); assert 'in' in b[0] and time.time() - t < 15, b  # a run killed outright strands nobody
    os.makedirs(f'{d}/T'); far = dict(token='x', run='fix T', t=1.0, pid=1, pid_start=1, machine='elsewhere', stale_s=600)
    json.dump(dict(far, hb=time.time() - 601), open(f'{d}/T/000000000000001-x.json', 'w')); assert 'in' in hold('T', 0, d).communicate(timeout=60)[0], 'one that died elsewhere ends by its silence'
    json.dump(dict(far, hb=time.time()), open(f'{d}/T/000000000000001-x.json', 'w')); x = subprocess.run([sys.executable, '-c', f'import sys; sys.path.insert(0, {HERE!r}); import runlock as r; r.DIR = {d!r}; r.turn("T", "fix", wait_s=1)'], capture_output=True, text=True)
    assert x.returncode and 'nothing was changed' in x.stderr and '"fix T"' in x.stderr and len(os.listdir(f'{d}/T')) == 1, x


def no_room_for_a_ticket():
    d = tempfile.mkdtemp(); f = f'{d}/file'; open(f, 'w').close(); o = hold('T', 0, f).communicate(timeout=60); assert 'in False' in o[0] and 'goes on without' in o[1], o


def ticket_seen_late():
    d = tempfile.mkdtemp(); os.makedirs(f'{d}/T'); b = hold('T', 0, d)  # an earlier run elsewhere, whose ticket shows only after the first look
    while not os.listdir(f'{d}/T'): time.sleep(.02)
    time.sleep(.3); p = f'{d}/T/000000000000001-x.json'; json.dump(dict(token='x', run='fix T', t=1.0, pid=1, pid_start=1, machine='elsewhere', stale_s=600, hb=time.time()), open(p + '~', 'w')); os.rename(p + '~', p); time.sleep(3); os.remove(p); o = b.communicate(timeout=60)
    assert o[0].startswith('in True') and 'WAITING' in o[1], o


# they mostly wait, so all of them at once
CASES = [one_company, company_run_dies, no_room_for_a_ticket, ticket_seen_late, release_race, cut_off, step_outlives_its_run, stopped_by_a_signal, step_ignores_the_signal, tickets, the_wait_speaks, never_two_holders, age, command_busy, command_late_holder, command_free]
side_by_side.run([own(f) for f in CASES], len(CASES))
print('test_runlock ok')

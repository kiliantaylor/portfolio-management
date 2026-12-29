"""One run at a time on the shared folder (2026-10-21, the speedup list Kilian approved).

nightly.py holds the lock for a whole run (nightly, --after-targets, --retry-stale), so a research or earnings thread's
--after-targets waits for tonight's re-mark instead of rebuilding the same files at the same time. A thread that publishes
the Price Targets page holds it from copying report.html until the publish is done, so two threads never publish
different builds over each other:
    python3 runlock.py take "publish ABT"      # prints a token; held by another run: says by whom and exits 3 at once
                                               # (to wait: --wait-min 90 under Bash run_in_background; still held then: exits 2)
    cp report.html <scratchpad> ... publish ...
    python3 runlock.py release TOKEN
    python3 runlock.py show                    # the queue: who holds it, whether that run is still alive, who waits
    python3 runlock.py wait [--wait-min N]     # returns once nobody holds it (run it in the background)

How (v2, 2026-10-21 22:30Z): the shared folder is an rclone mount, and each session's container keeps its own view of it,
so "create only if absent" (O_EXCL) is not exclusive between sessions: at 22:23Z a run and a publish both "created"
data/nightly.lock and one overwrote the other. Now every claimant writes its own ticket, data/locks/<ms>-<token>.json
(never overwritten by anyone else), waits SETTLE seconds so tickets written elsewhere reach this view, and holds the lock once
its ticket is first in (time, token) order on two looks CONFIRM seconds apart. Release deletes the ticket.
A data/nightly.lock left by the first version still counts as the holder until it is released or stale.

When a ticket's run is over (v3, 2026-12-24, after a cut-off rebuild held up the Nvidia publish for 9 minutes):
  - A run stopped by a signal (the 10-minute limit on a foreground command sends one) ends its own steps and releases.
  - A run killed outright is seen from its own machine at once: its process is gone and nothing it started still runs.
    Every process it starts carries the token in its environment, so a step that outlives it still holds the lock.
  - From another machine only silence shows it: the ticket is rewritten every HB_EVERY s, and HB_STALE s without that is dead.
    However long the run or the wait lasts, its age never ends it.
  - A ticket handed to a thread (hand_off: a page waiting for its upload) has no process; it ends stale_s after the hand-over.
Release and heartbeat share a lock, so a heartbeat can no longer write a released ticket back.

One run at a time on one company's model (turn, sure; 2026-12-29: a trial of one Nvidia fix put every file of the round back to how it had found it, over what another thread's fix had just saved):
name_update.py fix, fixcheck and finish each write a ticket in data/locks/SYM/. The earlier ticket goes first and the other waits, saying for whom. The same rules as above end the ticket of a run that died.
"""
import atexit, datetime as dt, json, os, signal, sys, tempfile, threading, time, uuid
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, 'data', 'locks')
LEGACY = os.path.join(HERE, 'data', 'nightly.lock')
SETTLE, CONFIRM, POLL = 45, 15, 15
SEEN_S = 15  # source: another machine's new file showed up after 2 to 11.4 s in 15 measured writes (thread-guard/overlap_saves_1222/FIX.md)
HB_EVERY, HB_STALE = 60, 600  # tickets of a running process: rewritten each minute, stale after 10 min of silence
STOP_S = 2  # own choice: how long a stopped run's steps get to end by themselves before they are killed
ENV = 'RUNLOCK_TOKENS'  # the tokens a process and everything it starts hold, space separated
_held = {}  # token -> dict(path, rec, stop, lock) of the tickets this process keeps alive
CUT = []  # the signal that stopped this run, once one has


def _read(p):
    try:
        with open(p) as f: return json.load(f)
    except (OSError, ValueError): return None


def _age(rec, path):
    t = rec.get('handed') or rec.get('t')
    if t is None:  # first-version lock: started is a UTC timestamp
        try: t = dt.datetime.strptime(rec['started'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc).timestamp()
        except (KeyError, ValueError):
            try: t = os.path.getmtime(path)
            except OSError: return 0
    return time.time() - t


# ---------- is the ticket's run still alive?
def _machine():
    """A name no other machine or container shares: a random id kept in this container's own temp folder, the kernel's boot id
    and the process namespace. None when any part is missing; a ticket is then never judged by its process."""
    try:
        p = os.path.join(tempfile.gettempdir(), '.runlock_machine')
        if not os.path.exists(p):
            tmp = f'{p}.{uuid.uuid4().hex}'
            with open(tmp, 'w') as f: f.write(uuid.uuid4().hex)
            try: os.link(tmp, p)  # the first of two processes wins, the other reads its id
            except FileExistsError: pass
            os.remove(tmp)
        mid = open(p).read().strip(); boot = open('/proc/sys/kernel/random/boot_id').read().strip()
        return f"{mid}|{boot}|{os.readlink('/proc/self/ns/pid')}" if mid and boot else None
    except OSError: return None


def _proc(pid):
    """(state, start time) of a process here, None when there is none."""
    try: f = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    except (OSError, IndexError): return None
    return f[0], int(f[19])


def _carriers(tok):
    """Processes here, other than this one, that hold the token or were started by its run."""
    out = []
    for n in os.listdir('/proc'):
        if not n.isdigit() or int(n) == os.getpid(): continue
        try: env = open(f'/proc/{n}/environ', 'rb').read()
        except OSError: continue
        if any(v.startswith(ENV.encode() + b'=') and tok.encode() in v for v in env.split(b'\0')) and (_proc(n) or 'Z')[0] != 'Z': out.append(int(n))
    return out


def alive(rec):
    """True: the run's process, or a step it started, is running on this machine. False: it ran on this machine and nothing of it
    is left. None: can't be told from here (another machine, a ticket handed to a thread, or one without these fields)."""
    if rec.get('handed') or not rec.get('machine') or rec['machine'] != _machine(): return None
    p = _proc(rec['pid'])
    if p and p[0] != 'Z' and p[1] == rec.get('pid_start'): return True
    return bool(_carriers(rec['token']))


def _over(rec, path):
    """Why the ticket no longer holds anything, or None."""
    live = alive(rec)
    if live: return None
    if live is False: return 'its run has ended'
    if rec.get('hb') is not None and not rec.get('handed'):  # its run rewrites it: only silence ends it, never its age (a run or a wait may last longer than stale_s)
        return f'no sign of life for {(time.time() - rec["hb"]) / 60:.0f} min' if time.time() - rec['hb'] > HB_STALE else None  # source: minutes from seconds; the limit is HB_STALE
    if _age(rec, path) > (rec.get('stale_s') or 10800): return f'older than its {(rec.get("stale_s") or 10800) / 60:.0f}-minute limit'  # source: take()'s own default stale_s, as before
    return None


NOTICES = os.path.join(tempfile.gettempdir(), 'run_waits')  # one file per waiting process here, for the thread to pass on while it lasts


def notice(text, key='wait'):
    """A wait or a stalled step, in the open: kept in NOTICES until the process ends or notice(None, key). One file per key, so steps
    that run side by side don't clear each other's."""
    p = os.path.join(NOTICES, f'{os.getpid()}-{key}.json')
    try:
        if text is None:
            if os.path.exists(p): os.remove(p)
            return
        os.makedirs(NOTICES, exist_ok=True)
        with open(p, 'w') as f: json.dump(dict(pid=os.getpid(), pid_start=(_proc(os.getpid()) or (None, None))[1], at=round(time.time()), text=text), f)
    except OSError: pass  # telling is a help, never a reason to stop


def _et(t): return f"{dt.datetime.fromtimestamp(t, ZoneInfo('America/New_York')):%-I:%M %p} ET"


def describe(rec):
    """One plain line: who holds the lock, since when, and whether that run is still going."""
    who = f'"{rec.get("run") or "an unnamed run"}"' + (f', started {_et(rec["t"])}' if rec.get('t') else '')
    limit = (rec.get('handed') or rec.get('t') or time.time()) + (rec.get('stale_s') or 10800)
    if rec.get('unreadable'): return 'a run whose lock ticket could not be read just now; looking again'
    if rec.get('handed'): return f'{who}: its page is ready and waits for its thread to upload it and run --done; the lock frees itself at {_et(limit)}'
    if alive(rec): return f'{who}: still running on this machine (process {rec["pid"]})'
    if rec.get('hb') is not None:
        return (f'{who}: running on another machine, last sign of life {max(0, time.time() - rec["hb"]):.0f} s ago; '
                f'if it has died the lock frees itself by {_et(rec["hb"] + HB_STALE)}')
    return f'{who}: can\'t tell from here if it is still running; the lock frees itself at {_et(limit)}'


def _waiting(rec): return f'WAITING for the lock (tell Kilian now, in one plain line). Held by {describe(rec)}'


def queue(say=None, folder=None):
    """Live tickets in lock order (the first one holds the lock); those of runs that are over are removed on the way."""
    out = []
    d = folder or DIR
    try: names = os.listdir(d)
    except OSError: names = []
    paths = [os.path.join(d, n) for n in names if n.endswith('.json')]
    if not folder and os.path.exists(LEGACY): paths.append(LEGACY)
    for p in paths:
        rec = _read(p)
        if rec is None:  # being rewritten, or just removed: look again; one still there and unreadable counts as held
            time.sleep(0.5); rec = _read(p)
            if rec is None:
                try: t = os.path.getmtime(p)
                except OSError: continue
                ms, _, tok = os.path.basename(p)[:-5].partition('-')  # source: the length of '.json'
                rec = dict(token=tok, t=int(ms) / 1000 if ms.isdigit() else t, handed=t, unreadable=True)  # source: ticket names start with milliseconds
        why = _over(rec, p)
        if why and _over(_read(p) or rec, p):  # read once more: a slow run may have just rewritten it
            if say: say(f'removing the lock ticket of {rec.get("run")!r} ({why}): {rec}')
            try: os.remove(p)
            except OSError: pass
            continue
        rec['_path'] = p
        out.append(rec)
    out.sort(key=lambda r: (0 if r['_path'] == LEGACY else 1, r.get('t') or 0, r.get('token', '')))
    return out


# ---------- take, keep alive, hand over, release
def _write(h):
    with open(h['path'], 'w') as f: json.dump(h['rec'], f)


def _beat(h):
    while not h['stop'].wait(HB_EVERY):
        with h['lock']:  # release() and hand_off() hold this too, so a ticket they removed or changed is never written back
            if h['stop'].is_set(): return
            if not os.path.exists(h['path']): continue  # released by hand from another process: not written back; a waiting take() may write it again
            h['rec']['hb'] = round(time.time(), 3)
            try: _write(h)
            except OSError: pass


def _on_signal(num, frame):
    if CUT: return
    CUT.append(num)
    for sig in (signal.SIGTERM, signal.SIGKILL):  # its own steps first: nothing of this run may still write once the lock is free
        for tok in _held:
            for p in _carriers(tok):
                try: os.kill(p, sig)
                except OSError: pass
        t = time.time()
        while any(_carriers(tok) for tok in _held) and time.time() - t < STOP_S: time.sleep(0.1)
    print(f'runlock: this run was cut off ({signal.Signals(num).name}); it stops here and releases the lock', file=sys.stderr, flush=True)
    raise SystemExit(128 + num)


def on_cut():
    """Make a stop signal unwind this run (finally blocks run, the lock is released) instead of ending it on the spot."""
    if threading.current_thread() is not threading.main_thread(): return
    for s in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(s) == signal.SIG_DFL: signal.signal(s, _on_signal)


@atexit.register
def _release_all():
    try:
        for n in os.listdir(NOTICES):
            if n.startswith(f'{os.getpid()}-'): os.remove(os.path.join(NOTICES, n))
    except OSError: pass
    for tok in list(_held): release(tok)


def _own(tok, h):
    os.environ[ENV] = f'{os.environ.get(ENV, "")} {tok}'.strip()
    _held[tok] = h
    _write(h)
    threading.Thread(target=_beat, args=(h,), daemon=True).start()


def take(what, D=None, wait_s=5400, stale_s=10800, log=None, heartbeat=True):
    """Hold the lock (waits while someone else does). Returns the token that release() needs. The ticket belongs to this process:
    a daemon thread rewrites it every HB_EVERY s, and it is released when the process ends, however it ends (hand_off() keeps it).
    heartbeat is accepted for old callers; every ticket has one."""
    def say(m):  # always in the run's own output, where a wait wakes its thread; log is a second copy
        print(m, file=sys.stderr, flush=True)
        if log: log(m)
    on_cut()
    os.makedirs(DIR, exist_ok=True)
    tok, t0 = uuid.uuid4().hex, time.time()
    rec = dict(token=tok, pid=os.getpid(), pid_start=(_proc(os.getpid()) or (None, None))[1], machine=_machine(), run=what, D=D, stale_s=stale_s,
               t=round(t0, 3), hb=round(t0, 3), started=f'{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}')
    h = dict(path=os.path.join(DIR, f'{int(t0 * 1000):015d}-{tok}.json'), rec=rec, stop=threading.Event(), lock=threading.Lock())  # source: ticket names start with milliseconds
    _own(tok, h)
    time.sleep(SETTLE)
    firsts, said, first = 0, None, None
    while True:
        q = queue(say)
        if not any(r.get('token') == tok for r in q):  # removed under us (should not happen): write it again
            with h['lock']: _write(h)
            firsts = 0
        elif q[0].get('token') == tok:
            firsts += 1
            if firsts >= 2: break
            time.sleep(CONFIRM); continue
        else:
            firsts, first = 0, q[0]
            if said != first.get('token'): said = first.get('token'); line = _waiting(first); say(line); notice(line)
        if time.time() - t0 > wait_s:
            release(tok)
            if not wait_s and first: raise SystemExit(_waiting(first))  # asked not to wait: only who holds it
            raise SystemExit(f'runlock: still waiting after {wait_s / 60:.0f} min. Held by {describe(first) if first else "nobody seen; the ticket folder could not be read"}')  # source: minutes from seconds
        time.sleep(POLL)
    notice(None)
    waited = round(time.time() - t0 - SETTLE - CONFIRM)
    if waited > 1: say(f'waited {waited}s for the lock')
    return tok


TURN = {}  # this process's ticket on one company's model


def _ahead(wait_s):
    """Wait while an earlier run holds this company (RULES 34: saved data is never lost, here another run's, put back to an older copy). True when there was one."""
    t0, said = time.time(), None; h = _held[TURN['tok']]; name = TURN['name']
    while True:
        q = [r for r in queue(lambda m: print(m, file=sys.stderr, flush=True), TURN['dir']) if (r.get('t') or 0, r.get('token', '')) < (h['rec']['t'], TURN['tok'])]
        if not q: notice(None, name); return said is not None
        if said != q[0].get('token'):
            said = q[0].get('token'); line = f'WAITING: one run at a time changes {name}\'s model, or one puts old files over the other\'s. Ahead: {describe(q[0])}. This run goes on by itself.'; print(line, file=sys.stderr, flush=True); notice(line, name)
        if time.time() - t0 > wait_s: raise SystemExit(f'REFUSED, nothing was changed: another run is still changing {name}\'s model: {describe(q[0])}. Run the same command again when it is through; its ticket ends by itself if it died.')
        time.sleep(min(POLL, 5))  # own choice: look every 5 s


def turn(name, what, wait_s=540):
    """This process's turn on one company's model, until it ends, however it ends. wait_s: one minute less than a command may run here."""
    on_cut(); d = os.path.join(DIR, name); tok, t = uuid.uuid4().hex, time.time()
    try: os.makedirs(d, exist_ok=True); open(os.path.join(d, f'.{tok}'), 'w').close(); os.remove(os.path.join(d, f'.{tok}'))
    except OSError as e: print(f'runlock: no ticket could be written for {name} ({e}); this run goes on without keeping others off it', file=sys.stderr, flush=True); return  # the project folder was full on 2026-12-29
    rec = dict(token=tok, pid=os.getpid(), pid_start=(_proc(os.getpid()) or (None, None))[1], machine=_machine(), run=f'{what} {name}', stale_s=HB_STALE, t=round(t, 3), hb=round(t, 3))
    TURN.update(name=name, tok=tok, dir=d, t=t, sure=False); _own(tok, dict(path=os.path.join(d, f'{int(t * 1000):015d}-{tok}.json'), rec=rec, stop=threading.Event(), lock=threading.Lock()))  # source: ticket names start with milliseconds
    try: _ahead(wait_s)
    except SystemExit: release(tok); TURN.clear(); raise


def sure(wait_s=540):
    """Called before the first write: by now a ticket written elsewhere just before this one shows. True when this run had to wait, so what it read before is old."""
    if not TURN or TURN['sure']: return False
    time.sleep(max(0, TURN['t'] + SEEN_S - time.time())); TURN['sure'] = True
    return _ahead(wait_s)


def _forget(tok):
    h = _held.pop(tok, None)
    os.environ[ENV] = ' '.join(t for t in os.environ.get(ENV, '').split() if t != tok)
    if h: h['stop'].set()
    return h


def hand_off(tok, stale_s):
    """This process is done but its thread still holds the lock (the page waits for its upload): the ticket stays, tied to no
    process, until release(tok) or stale_s from now."""
    h = _forget(tok)
    if not h: raise SystemExit('runlock: this process does not hold that token')
    with h['lock']:
        h['rec'].update(handed=round(time.time(), 3), stale_s=stale_s); h['rec'].pop('hb', None)
        _write(h)


def adopt(tok):
    """Take a handed-over ticket back into this process: a rerun of the same publish keeps its place without waiting again."""
    on_cut()
    q = queue()[:1]
    if not q or q[0].get('token') != tok or not q[0].get('handed'): return None
    rec = q[0]; path = rec.pop('_path'); rec.pop('handed')
    rec.update(pid=os.getpid(), pid_start=(_proc(os.getpid()) or (None, None))[1], machine=_machine(), hb=round(time.time(), 3), stale_s=10800)
    _own(tok, dict(path=path, rec=rec, stop=threading.Event(), lock=threading.Lock()))
    return tok


def held(tok):
    return any(r.get('token') == tok for r in queue()[:1])


def release(tok):
    h = _forget(tok); done = False; d = os.path.dirname(h['path']) if h else DIR
    with (h['lock'] if h else threading.Lock()):  # waits for a heartbeat being written, then removes what it wrote
        try:
            for n in os.listdir(d):
                if tok in n:
                    os.remove(os.path.join(d, n)); done = True
        except OSError: pass
    try:
        if (_read(LEGACY) or {}).get('token') == tok: os.remove(LEGACY); done = True
    except OSError: pass
    return done


def wait_free(wait_s, say=None):
    """Returns once nobody holds the lock; False when wait_s passes first."""
    say = say or (lambda m: print(m, flush=True)); t0, said = time.time(), None
    while True:
        q = queue(say)
        if not q: return True
        if said != q[0].get('token'): said = q[0].get('token'); line = _waiting(q[0]); say(line); notice(line)
        if time.time() - t0 > wait_s: return False
        time.sleep(POLL)


if __name__ == '__main__':
    a = sys.argv[1:]
    asked = a[:1] in (['take'], ['wait']) and a[-2:-1] == ['--wait-min']
    if asked: mins, a = float(a[-1]), a[:-2]
    else: mins = 9  # source: a command here ends at 10 minutes; one less, so the wait can say who holds it
    if a[:1] == ['take'] and len(a) == 2:
        def held_by(line):  # said at once, never after a silent wait (Kilian 2026-12-24)
            print(f'{line}\nThis command is not waiting. To wait for it, run in the background: python3 {os.path.abspath(__file__)} take "{a[1]}" --wait-min 90', file=sys.stderr); sys.exit(3)
        if not asked and (q := queue()): held_by(_waiting(q[0]))
        try: tok = take(a[1], wait_s=60 * mins if asked else 0, stale_s=1200)  # 0: someone who came just before shows up only after SETTLE; not first then means no wait either
        except SystemExit as e:
            if not asked and not CUT: held_by(e)
            print(e, file=sys.stderr); sys.exit(e.code if CUT else 2)
        hand_off(tok, 1200); print(tok)
    elif a == ['wait']: sys.exit(0 if wait_free(60 * mins) else 2)
    elif a[:1] == ['release'] and len(a) == 2: print('released' if release(a[1]) else 'not held with that token (already released or stale-removed)')
    elif a == ['show']:
        q = queue(lambda m: print(m))
        print('\n'.join(('HOLDS  ' if i == 0 else 'waits  ') + describe(r) for i, r in enumerate(q)) or 'free')
    else: raise SystemExit(__doc__)

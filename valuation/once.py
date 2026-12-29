"""Run a long script once: the same script on the same code and inputs hands back what it saved instead of running again.

    python3 valuation/once.py python3 SCRIPT.py [ARGS]

Why (Kilian 2026-12-25, about a job rerun although its results were saved: "c'mon man stop doing this i beg"). The run is recorded: every
file read, every folder listed, every program loaded, every file written, and what it printed. Asked again on the same day (New York), it compares
all of them with now. All the same: the saved output is printed again, with where the result files are, and nothing runs. Anything changed, or a result
file missing: it runs, and says what changed. Copies of the project folder count as the project folder.
Never handed back, so always run: a run that failed, went to the network, started a program that is neither Python nor a git command that only
reads, or imports a library that reads files by itself (NATIVE; pandas opens a parquet file the ordinary way), since its inputs are then not known. A git answer is an input: it is asked again. Quick runs are kept too.
NOTHING IS THROWN AWAY (Kilian 2026-12-25: "I MEAN THE THING THAT STOPS YOU THROWING STUFF AWAY", "just clearly label shit"): when a run does start, every
function's result is saved with a label (when it was built, date and random seed used, inputs, settings, code), and one whose label is the same is loaded instead
of built, by itself: valuation/keep.py. Test scripts (test_*.py) always run their code.
Records: usage/once/. thread-guard's once_check.py sends study and scratch scripts and the long project tests here.
Tests: python3 valuation/test_once.py"""
import concurrent.futures as cf, datetime as dt, glob, hashlib, importlib.util, json, os, re, shutil, signal, subprocess, sys, tempfile, threading, time, zoneinfo

HERE = os.path.dirname(os.path.realpath(os.path.abspath(__file__)))
STORE = os.environ.get('ONCE_STORE') or '/mnt/project-files/usage/once'
NATIVE = re.compile(r'^[ \t]*(?:import|from)[ \t]+(pyarrow|duckdb|polars|h5py|tables)\b', re.M)
ALIAS = ('/mnt/attach/project-files', '/mnt/project-files')
SKIP = re.compile(r'^(?:/proc|/sys|/dev|/etc|/usr|/lib\w*|/opt)(?:/|$)|/(?:site|dist)-packages(?:/|$)|/lib/python3[\d.]*(?:/|$)')
ENV_NAME = re.compile(r'''environ(?:\.get\(|\.pop\(|\[)\s*["'](\w+)|getenv\(\s*["'](\w+)''')


def root_of(p):
    """The project folder, or the copy of it, that p lies in."""
    d = os.path.dirname(os.path.abspath(p))
    while d != '/':
        if os.path.exists(os.path.join(d, 'valuation', 'RULES.md')): return d
        d = os.path.dirname(d)
    return None


def short(p, root):
    for r in [root and os.path.realpath(root), root, *ALIAS]:
        if r and (p == r or p.startswith(r + '/')): return 'P:' + p[len(r):].lstrip('/')
    return p


def long(p, root): return os.path.join(root or ALIAS[1], p[2:]) if p.startswith('P:') else p


def state(p):
    """What is at p now: a file's hash, a folder's list of names, a git command's answer, or nothing."""
    try:
        if p.startswith('git:'):
            argv, cwd = json.loads(p[4:]); r = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True)
            return f'{r.returncode} ' + hashlib.sha256(r.stdout).hexdigest()
        if os.path.isdir(p): return 'D' + hashlib.sha256('\n'.join(sorted(n for n in os.listdir(p) if n != '__pycache__')).encode()).hexdigest()
        with open(p, 'rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()
    except OSError: return None


def states(ps, root):
    ps = list(ps)
    with cf.ThreadPoolExecutor(32) as ex: return dict(zip(ps, ex.map(lambda p: state(long(p, root)), ps)))


def today(): return dt.datetime.now(zoneinfo.ZoneInfo('America/New_York')).date().isoformat()


def script_of(cmd):
    """(place of the script in the command, its path): python3 [-u -B ...] SCRIPT ARGS"""
    if not re.fullmatch(r'python[\d.]*', os.path.basename(cmd[0])): return None
    k = next((k for k, a in enumerate(cmd) if k and not a.startswith('-')), None)
    return (k, os.path.abspath(cmd[k])) if k and cmd[k].endswith('.py') and not {'-c', '-m'} & set(cmd[1:k]) and os.path.isfile(cmd[k]) else None


def differs(rec, root):
    """What stops the saved run from standing for a new one."""
    now = states({**rec['inputs'], **rec['outputs']}, root)
    env = [f'the setting {k}' for k, v in rec['env'].items() if os.environ.get(k) != v]
    return env + [long(p, root) for p, h in rec['inputs'].items() if now[p] != h] + [f'{long(p, root)} (a result, missing or changed)' for p, h in rec['outputs'].items() if now[p] != h]


def read_trace(d, since=None, more=None):
    """(files read, files written, why the inputs are not all known). since: only what happened from then on. more: gets what else was noted, {letter: [...]}."""
    reads, writes, asked, why = set(), set(), set(), None
    for p in glob.glob(os.path.join(d, 'trace*')):
        with open(p, encoding='utf-8', errors='surrogateescape') as f:
            for ln in f:
                k, t, v = ln.rstrip('\n').split(' ', 2)
                if since and float(t) < since: continue
                if k == 'W': writes.add(v)
                elif k == 'R': reads.add(v)
                elif k == 'G': asked.add('git:' + v)
                elif k in 'CDQKLBN':
                    if more is not None: more.setdefault(k, []).append(v)
                else: why = why or v
    for p in list(reads):
        if p.endswith('.pyc') and '__pycache__' in p:
            reads.discard(p)
            try: reads.add(importlib.util.source_from_cache(p))
            except ValueError: pass
    drop = lambda s: {p for p in s if not SKIP.search(p) and '/__pycache__/' not in p and not p.startswith(d)}
    return drop(reads) | asked, {p for p in drop(writes) if os.path.isfile(p)}, why


def tally(d):
    """One line on what the run saved and loaded."""
    import keep
    m = {}; read_trace(d, None, m); S, L = ([json.loads(v) for v in m.get(k, ())] for k in 'KL'); done = {n for n, _ in S}; say = []
    B = {n: w for n, w in (json.loads(v) for v in m.get('B', ())) if n in done}
    if S: say.append(f'{len(S)} result(s) saved with their labels')
    if L: say.append(f'{len(L)} loaded instead of built, {sum(s for _, s in L):.3g} s of building')
    if B: say.append('built again: ' + ', '.join(f'{n} (this changed: {w})' for n, w in list(B.items())[:keep.MOST]) + (f' and {len(B) - keep.MOST} more' if len(B) > keep.MOST else ''))
    N = dict(json.loads(v) for v in m.get('N', ()))
    if N: say.append('will be built each time: ' + ', '.join(f'{n} ({w})' for n, w in list(N.items())[:keep.MOST]) + (f' and {len(N) - keep.MOST} more' if len(N) > keep.MOST else ''))
    if say: print('once.py: ' + '; '.join(say), file=sys.stderr)


def stop(*_): raise SystemExit(143)  # source: 128 + SIGTERM, what a shell reports


def run(cmd, rec_path, root, script):
    import kept_store
    [os.environ.pop(k, None) for k in ('ONCE_PID', 'ONCE_FD')]; d = tempfile.mkdtemp(prefix='once_'); spool = kept_store.Spool(kept_store.STORE); t0 = time.time(); out = []
    env = dict(os.environ, ONCE_TRACE=os.path.join(d, 'trace'), ONCE_AUTO='1', KEEP_SPOOL=spool.dir, PYTHONHASHSEED=os.environ.get('PYTHONHASHSEED') or '0', PYTHONPATH=os.pathsep.join([os.path.join(HERE, 'once_site')] + [x for x in [os.environ.get('PYTHONPATH')] if x]))
    try:
        signal.signal(signal.SIGTERM, stop)
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as p:
            def pass_on(src, dst, n):
                while b := src.read1(65536): dst.buffer.write(b); dst.flush(); out.append((n, b))
            T = [threading.Thread(target=pass_on, args=a) for a in ((p.stdout, sys.stdout, 1), (p.stderr, sys.stderr, 2))]
            try: [t.start() for t in T]; [t.join() for t in T]; code = p.wait()
            except BaseException: p.terminate(); raise
        secs = time.time() - t0
        if code: return code
        reads, writes, why = read_trace(d)
        env_names = set()
        for f in [script, *reads]:
            if f.endswith('.py') and os.path.isfile(f):
                with open(f, encoding='utf-8', errors='replace') as h: text = h.read()
                env_names |= {a or b for a, b in ENV_NAME.findall(text)}; why = why or next((f'{m[1]} reads files by itself' for m in NATIVE.finditer(text)), None)
        if why: print(f'once.py: not kept, so the next run starts afresh: {why}', file=sys.stderr); return 0
        ins = {short(p, root) for p in reads | {script}} - {short(p, root) for p in writes}
        inputs = states(ins, root)
        late = [p for p in ins if os.path.isfile(long(p, root)) and os.path.getmtime(long(p, root)) > t0]  # changed by someone else while it ran: which text was read is not known
        if late: print(f'once.py: not kept: {late[0]} changed while it ran', file=sys.stderr); return 0
        os.makedirs(STORE, exist_ok=True)
        rec = dict(cmd=cmd, seconds=round(secs, 1), ended=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), inputs=inputs, outputs=states({short(p, root) for p in writes}, root),
                   env={k: os.environ.get(k) for k in sorted(env_names)}, printed=[[n, b.decode('utf-8', 'surrogateescape')] for n, b in out])
        with open(rec_path + '.tmp', 'w') as f: json.dump(rec, f)
        os.replace(rec_path + '.tmp', rec_path)
        return 0
    finally:
        try: tally(d)
        except Exception as e: print(f'once.py: what was saved could not be counted ({type(e).__name__}: {e})', file=sys.stderr)
        shutil.rmtree(d, ignore_errors=True); spool.close()


def main(cmd):
    if not cmd: raise SystemExit(__doc__)
    at = script_of(cmd)
    if not at: raise SystemExit('once.py found no script to run: python3 valuation/once.py python3 SCRIPT.py [ARGS], with a script that exists in this folder')
    k, script = at; root = root_of(script)
    key = hashlib.sha256(json.dumps([cmd[1:k], short(os.path.realpath(script), root), cmd[k + 1:], short(os.path.realpath(os.getcwd()), root)]).encode()).hexdigest()[:20]
    path = os.path.join(STORE, f'{today()}_{key}.json')
    try: rec = json.load(open(path))
    except (OSError, ValueError): rec = None
    if rec:
        diff = differs(rec, root)
        if not diff:
            for n, b in rec['printed']: (sys.stdout if n == 1 else sys.stderr).buffer.write(b.encode('utf-8', 'surrogateescape'))
            sys.stdout.flush()
            files = [long(p, root) for p in rec['outputs']]
            print(f"\nonce.py: NOT RUN AGAIN. This is the saved output of the run that ended {rec['ended']} and took {rec['seconds']:g} s: same code, same inputs." +
                  (f" Its {len(files)} result file(s) are in place: {', '.join(files[:5])}" if files else ''), file=sys.stderr)
            return 0
        print(f"once.py: running, because something changed since the saved run ({len(diff)} in all), such as {diff[0]}", file=sys.stderr)
    return run(cmd, path, root, script)


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))

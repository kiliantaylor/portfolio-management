"""Starts the hooks of checks.json for tests without starting Python anew each time (Kilian 2026-12-24: "you must fix the slow test files").
The tests that run every hook as the app does start them thousands of times, and nearly all their time went into starting Python, loading its library and
compiling the same files. Here one helper process has the library loaded and forks for each hook. The hook's own code is still read from its folder and run from
its first line, in a process of its own, with the same environment, input, output and exit code; a file or a pattern compiled before is reused only for the same text.
What only the real start shows (bash, the interpreter, the paths) is kept: test_lockout.py sends one answer to Kilian both ways and compares.

    p = testwarm.Hook(command, env); out, err = p.communicate(text, timeout); p.returncode      a command of checks.json, as with subprocess.Popen(['bash', '-c', command], ...)
    testwarm.run([sys.executable, 'X.py', ...], input=..., env=...)                             any Python file, as with subprocess.run(..., capture_output=True, text=True)
What a hook itself starts with subprocess.run or Popen([sys.executable, 'X.py', ...]) goes the same way. Anything else is started as usual.
"""
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import atexit, json, os, re, selectors, signal, socket, struct, subprocess, sys, tempfile, threading, time

CMD = re.compile(r'python3 "?\$\{CLAUDE_PLUGIN_ROOT\}/hooks/([\w-]+\.py)"?((?: [\w-]+(?:\.py)?)*)')
_lock, _at = threading.Lock(), []
ALONE = [False]   # set before the first start: the hooks see no project folder


RUNS = ('TG_WARM', 'TG_WARM_ALONE')   # the addresses of the two helpers that run_tests.py starts for all its test files


def start(alone, *folder):
    """A helper: (its address, its process). It ends when its pipe closes, with the process that started it. With a folder it compiles that folder's hooks before it answers."""
    path = tempfile.mkdtemp(prefix='tg_warm_') + '/s'
    return path, _Popen([sys.executable, os.path.abspath(__file__), path, 'alone' if alone else 'open', *folder], stdin=subprocess.PIPE)


def _server():
    """The helper's address: the one of the whole run, else one started once per test process."""
    with _lock:
        if not _at:
            path, p = os.environ.get(RUNS[ALONE[0]]), None
            if not path or not os.path.isdir(os.path.dirname(path)): path, p = start(ALONE[0]); atexit.register(p.kill)
            end = time.time() + 20
            while not os.path.exists(path + '.up'):
                if time.time() > end or p and p.poll() is not None: raise RuntimeError('the warm helper did not start')
                time.sleep(.005)
            _at.extend([path, p])
    return _at[0]


class Hook:
    """Starts at once, like Popen; communicate() gives it its input and reads what it said."""
    def __init__(self, command, env, cwd=None):
        m = CMD.fullmatch(command) if isinstance(command, str) else None
        self.returncode, self.p, self.cmd = None, None, command
        if m: argv = [f"{env['CLAUDE_PLUGIN_ROOT']}/hooks/{m[1]}", *m[2].split()]
        elif isinstance(command, list): argv = [os.path.abspath(os.path.join(cwd or '', command[1])), *command[2:]]
        else: self.p = subprocess.Popen(['bash', '-c', command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env); return
        ask = json.dumps(dict(file=argv[0], args=argv[1:], env=dict(env), cwd=os.path.abspath(cwd or '.'))).encode()
        self.sock = socket.socket(socket.AF_UNIX); self.sock.connect(_server())
        (r0, w0), (r1, w1), (r2, w2) = os.pipe(), os.pipe(), os.pipe()
        self.give, self.read = w0, {r1: [], r2: []}
        socket.send_fds(self.sock, [struct.pack('I', len(ask))], [r0, w1, w2]); self.sock.sendall(ask)
        for f in (r0, w1, w2): os.close(f)

    def communicate(self, text='', timeout=120):
        if self.p: got = self.p.communicate(text, timeout=timeout); self.returncode = self.p.returncode; return got
        left, end, s = memoryview(text.encode()), time.time() + timeout, selectors.DefaultSelector()
        os.set_blocking(self.give, False); s.register(self.give, selectors.EVENT_WRITE)
        for f in self.read: s.register(f, selectors.EVENT_READ)
        while s.get_map():   # to the end of both, as the app reads them: a child that keeps them open holds the hook
            got = s.select(max(0, end - time.time()))
            if not got and time.time() >= end: raise subprocess.TimeoutExpired(self.cmd, timeout)
            for k, _ in got:
                if k.fd == self.give:
                    try: left = left[os.write(self.give, left[:65536]):] if left else left
                    except BrokenPipeError: left = left[:0]
                    if not left: s.unregister(k.fd); os.close(k.fd)
                    continue
                b = os.read(k.fd, 65536)
                if b: self.read[k.fd].append(b)
                else: s.unregister(k.fd); os.close(k.fd)
        self.sock.settimeout(max(.1, end - time.time()))
        b = self.sock.recv(4); self.sock.close()
        self.returncode = struct.unpack('i', b)[0] if len(b) == 4 else -signal.SIGKILL   # it died without a word
        return tuple(b''.join(x).decode('utf-8', 'replace') for x in self.read.values())


def python_file(a): return isinstance(a, (list, tuple)) and len(a) > 1 and a[0] == sys.executable and str(a[1]).endswith('.py')


_run_, _Popen = subprocess.run, subprocess.Popen


def run(a, *x, input=None, env=None, timeout=None, **k):
    """subprocess.run, with a Python file started from the helper."""
    if not python_file(a) or x or set(k) - {'capture_output', 'text', 'cwd'} or not (k.get('capture_output') and k.get('text')): return _run_(a, *x, input=input, env=env, timeout=timeout, **k)
    h = Hook([str(y) for y in a], os.environ if env is None else env, k.get('cwd')); out, err = h.communicate(input or '', timeout or 600)
    return subprocess.CompletedProcess(a, h.returncode, out, err)


def popen(a, *x, **k):
    """A Python file that a hook leaves running on its own with its words thrown away: started from the helper."""
    if not python_file(a) or x or not (k.get('start_new_session') and k.get('stdout') == k.get('stderr') == subprocess.DEVNULL): return _Popen(a, *x, **k)
    h = Hook([str(y) for y in a], k.get('env') or os.environ); [os.close(f) for f in h.read]
    h.stdin = open(h.give, 'w' if k.get('text') else 'wb')
    if k.get('stdin') != subprocess.PIPE: h.stdin.close()
    return h


# ---- the checks of one event, one after the other in one process ----
IN_TURN = 'TG_IN_TURN'
MARK = b"\nif __name__ == '__main__':"


def near(read):
    """shell_writes.apart without its process, which is there for a command too large to work out (test_shell_writes.py has those)."""
    import shell_writes
    try: return read()
    except BaseException as e: raise shell_writes.Unreadable(f'{type(e).__name__}: {e}')


def in_turn(run):
    """What run.py's side_by_side answers, without a process for each check: 27 of them for one Bash call took far longer to start than to run. Every check still runs, through the
    same run.main(), from the first line of its file, with its own input, output, environment and exit code. Used where a test sets TG_IN_TURN; test_lockout.py and test_every.py
    keep the separate processes of the live plugin."""
    import contextlib, io, traceback, types
    real, ours, kept = run['side_by_side'], os.path.dirname(os.path.abspath(run['__file__'])), (dict, list, set)
    mine = lambda names: {n for n in names if n != 'testwarm' and (getattr(sys.modules[n], '__file__', None) or '').startswith(ours + '/') and sys.modules[n].__dict__ is not run}

    def one(name, raw, bare, env, here):
        path, said, wrong = os.path.join(here or ours, name), io.StringIO(), io.StringIO()
        was = os.environ._data.copy(), sys.argv, sys.stdin, os.getcwd(), sys.path[:], sys.modules.get('__main__')
        try:
            if env: os.environ.update(env)
            run['T0'] = time.time(); sys.stdin = io.StringIO(raw)
            with contextlib.redirect_stdout(said), contextlib.redirect_stderr(wrong):
                try:
                    if bare or name == 'session_log.py': sys.argv = [path]; run['run_file'](path); code = 0
                    else: sys.argv = ['run.py', name]; code = run['main']()
                except SystemExit as e: code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
                except BaseException: traceback.print_exc(); code = 1
        finally:
            now = os.environ._data
            for k in now.keys() - was[0].keys(): del os.environ[os.fsdecode(k)]
            for k, v in was[0].items():
                if now.get(k) != v: os.environ[os.fsdecode(k)] = os.fsdecode(v)
            sys.argv, sys.stdin = was[1:3]; os.chdir(was[3]); sys.path[:] = was[4]; sys.modules['__main__'] = was[5]
        return name, code & 255, said.getvalue(), wrong.getvalue()

    def answer(todo, raw, bare=False, env=None, here=None):
        if not os.environ.get(IN_TURN): return real(todo, raw, bare, env, here)
        if ours not in sys.path: sys.path.insert(0, ours)
        for m in run['SHARED'] if len(todo) > 1 else ():
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): __import__(m)
            except BaseException: sys.modules.pop(m, None)
        if hasattr(sys.modules.get('shell_writes'), 'apart'): sys.modules['shell_writes'].apart = near
        stay, out, there = mine(list(sys.modules)), [], set(sys.modules)
        held = [(d, dict(d), {k: v.copy() for k, v in d.items() if type(v) in kept and not k.startswith('__')}) for d in [run] + [sys.modules[n].__dict__ for n in stay]]
        for name, _, *own in todo:
            out.append(one(name, own[0] if own else raw, bare, own[1] if own else env, here))
            for n in mine(sys.modules.keys() - there): del sys.modules[n]   # the next check loads them anew, as in a process of its own
            for d, top, inner in held:   # and finds the shared ones as they were loaded
                for k in d.keys() - top.keys(): del d[k]
                d.update(top)
                for k, v in inner.items():
                    o = d[k]
                    if o != v: (o.clear(), o.extend(v) if type(o) is list else o.update(v))
        return out
    run['side_by_side'] = answer


# ---- the helper ----
def _run(ask, code):
    """One hook, from the first line of its file: its exit code."""
    import random, traceback, types
    new, now = ask['env'], dict(os.environ)   # only what differs: setting all of it was a quarter of a hook's time
    for k in now.keys() - new.keys(): del os.environ[k]
    for k, v in new.items():
        if now.get(k) != v: os.environ[k] = v
    os.chdir(ask['cwd']); signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    tempfile.tempdir = tempfile._name_sequence = None; random.seed()
    sys.argv = [ask['file'], *ask['args']]; sys.path[0] = os.path.dirname(ask['file'])
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    if new.get('THREAD_GUARD_NO_ORDER') and os.path.exists(os.path.join(sys.path[0], 'his_order.py')):   # testenv.py: a test's made-up thread holds no order of his, so its refusals stand
        import his_order; his_order.of = lambda ev: ('none', [])
    m = types.ModuleType('__main__'); m.__file__ = ask['file']; sys.modules['__main__'] = m
    rc = 0
    try: exec(code(ask['file']), m.__dict__)
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
        if not isinstance(e.code, (int, type(None))): sys.stderr.write(str(e.code) + '\n')
    except BaseException: traceback.print_exc(); rc = 1
    try: threading._shutdown(); atexit._run_exitfuncs(); sys.stdout.flush(); sys.stderr.flush()
    except BaseException: rc = rc or 120
    return rc & 255


def _alone():
    """The hooks under test see no project folder, as on GitHub, where these tests pass too: what they find there today (a live price, a book out of step) is no part of
    the test, and reading it took most of the time that was left. Not root, or no way to mount: they go on as they are."""
    try:
        there = [d for d in ('/mnt/project-files', '/mnt/attach/project-files') if os.path.isdir(d)]
        if not there: return
        os.unshare(os.CLONE_NEWNS)
        for c in [['mount', '--make-rprivate', '/']] + [['mount', '-t', 'tmpfs', '-o', 'size=8m', 't', os.path.realpath(d)] for d in there]: subprocess.run(c, check=True, capture_output=True)
    except (OSError, AttributeError, subprocess.SubprocessError): pass


def _serve(path, alone=False, folder=None):
    import gc, glob, io, marshal, runpy
    from importlib.machinery import SourceFileLoader
    if alone: _alone()
    # library modules the hooks load; none of ours, since those read the environment as they load
    import argparse, ast, base64, bisect, calendar, collections, concurrent.futures.thread, contextlib, copy, csv, datetime, decimal, difflib, email, fcntl, fnmatch, functools, glob, heapq, hmac, html, http.client, inspect, itertools, logging, math, operator, pickle, queue, random, secrets, shlex, shutil, ssl, statistics, string, textwrap, traceback, types, unicodedata, urllib.parse, urllib.request, uuid, zlib, zoneinfo  # noqa: F401,E401
    import re._compiler as rc
    news, tell = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)   # each piece of news arrives whole
    for x in (news, tell): x.setblocking(False); x.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 20)
    real, codes, rx, patterns, sre, made = compile, {}, rc.compile, {}, rc._sre, []

    class Sre:
        """re's own compiler, which also keeps what it was last given: from that the helper makes the same pattern without working it out again."""
        def __getattr__(self, name): return getattr(sre, name)
        def compile(self, *a): made[:] = a; return sre.compile(*a)
    rc._sre, re._MAXCACHE, re._MAXCACHE2 = Sre(), 1 << 20, 1 << 20   # re's own memory holds 512, and then forgets

    def ready(t, name):
        """The code of this text. run.py gets the other way to run an event's checks put in before its last lines (in_turn)."""
        got = codes.get(t)
        if got is None:
            whole = t.replace(MARK, b'\nimport testwarm; testwarm.in_turn(globals())\n' + MARK) if os.path.basename(name) == 'run.py' else t
            got = codes[t] = real(whole, name, 'exec', dont_inherit=True)
        return got

    def build(text, name, *a, **k): return ready(text if isinstance(text, bytes) else text.encode(), name)

    def pattern(p, flags=0):
        """The same text and flags give the same pattern, so one that a hook compiled before is not compiled again."""
        if not isinstance(p, str): return rx(p, flags)
        got = patterns.get((p, int(flags)))
        if got is None:
            got = patterns[(p, int(flags))] = rx(p, flags)
            learn([int(flags), p + '', int(made[1]), [int(x) for x in made[2]], *made[3:]])
        return got

    def learn(x):
        """Tell the helper, so that the next fork has it. Told at once: run.py forks a process for each check, and those leave without a word at the end."""
        try: tell.send(marshal.dumps(x))
        except OSError: pass   # it is busy: the next fork that needs this tells it again

    def get_code(self, name, own=SourceFileLoader.get_code):
        """A module's code from its text as it is on disk now, compiled once for all forks and for every copy of the folder."""
        try:
            with open(self.path, 'rb') as f: t = f.read()
        except OSError: return own(self, name)
        if t not in codes: learn([self.path])
        return ready(t, self.path)
    runpy.compile, rc.compile, SourceFileLoader.get_code = build, pattern, get_code

    def hear():
        """Take in what the forks have told so far."""
        while True:
            try: x = marshal.loads(news.recv(1 << 20))
            except BlockingIOError: return
            if len(x) > 1:
                if (x[1], x[0]) not in patterns: patterns[(x[1], x[0])] = re._cache2[str, x[1], x[0]] = sre.compile(*x[1:])
                continue
            try:
                with open(x[0], 'rb') as f: t = f.read()
                ready(t, x[0])
            except (OSError, SyntaxError, ValueError): pass   # a check that loads it meets that itself

    if folder:   # what every hook needs as it loads, once and ahead: dozens that start at the same moment each worked all of it out
        own = [f for f in sorted(glob.glob(glob.escape(folder) + '/*.py')) if not os.path.basename(f).startswith('test')]
        for f in own:
            try:
                with open(f, 'rb') as h: ready(h.read(), f)
            except (OSError, SyntaxError, ValueError): pass
        p = os.fork()
        if not p:
            d = tempfile.mkdtemp(prefix='tg_ahead_'); signal.alarm(10); sys.path.insert(0, folder); tell.setblocking(True)
            for k in ('THREAD_GUARD_LOG_DIR', 'THREAD_GUARD_SHARED', 'FIGURE_CHECK_DIR', 'USAGE_ROOT', 'THREAD_GUARD_CODE_COPY', 'KILIAN_LOG'): os.environ[k] = d   # nothing live is read or written
            sys.stdin, sys.stdout, sys.stderr = io.StringIO(), io.StringIO(), io.StringIO()
            for f in own:
                try: __import__(os.path.basename(f)[:-3])
                except BaseException: pass   # its test says what is wrong with it
            os._exit(0)
        while not os.waitpid(p, os.WNOHANG)[0]: hear(); time.sleep(.002)
        hear()
    signal.signal(signal.SIGCHLD, signal.SIG_IGN); gc.collect(); gc.freeze(); gc.disable()   # a fork then copies less of what is loaded
    s = socket.socket(socket.AF_UNIX); s.bind(path); s.listen(256); open(path + '.up', 'w').close()
    sel, seen = selectors.DefaultSelector(), set()
    for f in (s, news, 0): sel.register(f, selectors.EVENT_READ)
    while True:
        for k, _ in sel.select():
            if k.fileobj == 0: return
            if k.fileobj == news:
                hear(); continue
            c, _ = s.accept(); head, fds, _, _ = socket.recv_fds(c, 4, 3); n, b = struct.unpack('I', head)[0], b''
            while len(b) < n: b += c.recv(n - len(b))
            ask = json.loads(b)
            for f in [ask['file']] + [os.path.join(os.path.dirname(ask['file']), a) for a in ask['args'] if a.endswith('.py')]:
                try:
                    st = os.stat(f); sig = (f, st.st_mtime_ns, st.st_size)
                    if sig in seen: continue
                    seen.add(sig)
                    with open(f, 'rb') as h: t = h.read()
                    ready(t, f)
                except (OSError, SyntaxError, ValueError): pass   # the hook meets it itself
            if os.fork():
                for f in fds: os.close(f)
                c.close(); continue
            s.close(); sel.close(); news.close(); _at[:] = [path]; subprocess.run, subprocess.Popen = run, popen
            for n, f in enumerate(fds): os.dup2(f, n); os.close(f)
            sys.stdin, sys.stdout = (io.TextIOWrapper(io.BufferedReader(io.FileIO(0, closefd=False))), io.TextIOWrapper(io.BufferedWriter(io.FileIO(1, 'w', closefd=False))))
            sys.stderr = io.TextIOWrapper(io.BufferedWriter(io.FileIO(2, 'w', closefd=False)), line_buffering=True, errors='backslashreplace')
            me = os.getpid(); code = _run(ask, lambda f: build(open(f, 'rb').read(), f))
            if os.getpid() != me: os._exit(code)   # a process the hook forked: only the hook answers
            try: c.sendall(struct.pack('i', code))
            except OSError: pass
            os._exit(code)


if __name__ == '__main__': _serve(sys.argv[1], sys.argv[2:3] == ['alone'], *sys.argv[3:4])

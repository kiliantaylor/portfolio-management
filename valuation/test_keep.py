"""keep.py: every result is saved with its label, and loaded by itself when the label is the same, never when it is not. python3 test_keep.py"""
import glob, json, os, re, shutil, signal, subprocess, sys, tempfile, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE='1'); [ENV.pop(k, None) for k in ('ONCE_TRACE', 'PYTHONPATH', 'ONCE_AUTO', 'ONCE_PID', 'ONCE_FD', 'PYTHONHASHSEED')]
put = lambda p, s: open(p, 'w').write(s)
FACTORS = 'import functools, os\nH = os.path.dirname(os.path.abspath(__file__))\nSCALE = 2\n@functools.lru_cache\ndef raw(): return int(open(H + "/data/in.txt").read())\ndef f(x): return x * SCALE * raw()\n'
# the shape of books_like_ours.py on 12-25: a model built over forked workers, a global set on the way, then draws whose number is a setting of its own
BODY = '''import multiprocessing, os, sys, time
import factors
DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 10
WIDTH = 3   # used by the model
JOB = None
def _job(t): return JOB(t)
def build_model(days, start):
    global JOB, COUNT
    factors.raw(); COUNT = len(days)
    def JOB(t): time.sleep(.5); return factors.f(t) * WIDTH
    with multiprocessing.get_context('fork').Pool(2) as p: r = p.map(_job, days[start:])
    print('built', len(r)); return {'r': r, 's': {'a', 'b'}}
def books(m): return sum(m['r']) * DRAWS
def main():
    m = build_model(list(range(6)), 1); print('answer', books(m), COUNT)
if __name__ == '__main__': main()
'''
n = 0


def go(*a, once=True, code=0, out=None, has=(), hasnt=(), script='books.py', env={}):
    global n; n += 1
    r = subprocess.run([sys.executable] + ([f'{HERE}/once.py', 'python3'] if once else []) + [f'{V}/{script}', *a], capture_output=True, text=True, env={**ENV, **env}, cwd=V)
    assert r.returncode == code, (n, r.returncode, r.stdout, r.stderr); assert out is None or r.stdout == out, (n, r.stdout, out, r.stderr)
    for w in has: assert w in r.stderr, (n, w, r.stdout, r.stderr)
    for w in hasnt: assert w not in r.stderr, (n, w, r.stderr)
    return r


def saved(step):
    """(name, label) of what is saved of a step, out of the bundles."""
    for b in sorted(glob.glob(f'{T}/kept/bundles/*.zip')):
        with zipfile.ZipFile(b) as z:
            for n in z.namelist():
                if n.endswith('.json') and os.path.dirname(n).endswith('_' + step): return n, json.loads(z.read(n))


def ready(p):
    while (l := p.stdout.readline()) != 'up\n': assert l, p.communicate()


def script(name, body, *runs, head='import sys, time\n'):
    """runs: (argument, what it prints, the steps loaded, the steps built)"""
    put(f'{V}/{name}.py', head + body)
    for arg, out, loaded, built in runs: go(arg, script=f'{name}.py', out=out, has=[f'{x} was LOADED' for x in loaded], hasnt=[f'{x} was LOADED' for x in built])


ANS = lambda k, x=21, w=3, s=2: f'built 5\nanswer {15 * s * x * w * k} 6\n'
LOAD = ('build_model was LOADED',)


def own(f):
    """f in a project folder and a store of its own, so that the groups can run side by side: one after another they took 21 s (2026-12-28)."""
    def go_():
        global T, P, V
        T = tempfile.mkdtemp(prefix='test_keep_'); P = f'{T}/live'; V = f'{P}/valuation'; os.makedirs(f'{V}/data'); ENV.update(ONCE_STORE=f'{T}/store', KEEP_STORE=f'{T}/kept')
        put(os.path.join(V, 'RULES' + '.md'), ''); put(f'{V}/data/in.txt', '21'); put(f'{V}/factors.py', FACTORS)
        try: f()
        finally: shutil.rmtree(T, ignore_errors=True)
    return f.__name__, go_


def model():
    # 1. the case of 12-25, with nothing added to the script: the first run saves the model with its label, and a run with half the draws loads it
    put(f'{V}/books.py', BODY); go('10', out=ANS(10), has=('saved with their labels',), hasnt=LOAD)
    go('5', out=ANS(5), has=LOAD + ('built ', ' ET in ', 'days=[0, 1, 2, 3, 4, 5]', 'start=1', 'WIDTH=3', 'in.txt', 'date used: none', 'random numbers: none', 'loaded instead of built'))
    go('10', out=ANS(10), has=('NOT RUN AGAIN',))                                                   # the same run is handed back whole
    put(f'{V}/books.py', BODY.replace('DRAWS = ', '# a comment\nDRAWS = 0 or ').replace("sum(m['r']) * DRAWS", "sum(m['r']) * DRAWS * 1")); go('4', out=ANS(4), has=LOAD)   # an edit elsewhere
    # 2. anything the step uses changed: built again, with the right answer, and the change is named
    put(f'{V}/books.py', BODY.replace('WIDTH = 3', 'WIDTH = 4')); go('5', out=ANS(5, w=4), hasnt=LOAD); put(f'{V}/books.py', BODY); go('6', out=ANS(6), has=LOAD)   # and the one for 3 is still there
    put(f'{V}/data/in.txt', '5'); go('5', out=ANS(5, x=5), has=('built again', 'in.txt'), hasnt=LOAD); go('3', out=ANS(3, x=5), has=LOAD)      # a file read behind a remembered answer
    put(f'{V}/factors.py', FACTORS.replace('SCALE = 2', 'SCALE = 3')); go('5', out=ANS(5, x=5, s=3), hasnt=LOAD)
    put(f'{V}/books.py', BODY.replace("* WIDTH", "* WIDTH * 1")); go('5', out=ANS(5, x=5, s=3), hasnt=LOAD); go('2', out=ANS(2, x=5, s=3), has=LOAD)
    put(f'{V}/data/in.txt', '21'); put(f'{V}/factors.py', FACTORS); put(f'{V}/books.py', BODY); go('2', out=ANS(2), has=LOAD)      # everything put back: the first model is still there
    put(f'{V}/books.py', BODY.replace('range(6)', 'range(1, 7)')); go('1', out=f'built 5\nanswer {20 * 2 * 21 * 3} 6\n', hasnt=LOAD); put(f'{V}/books.py', BODY)       # other arguments
    C = f'{T}/copy'; shutil.copytree(P, C); r = subprocess.run([sys.executable, f'{HERE}/once.py', 'python3', f'{C}/valuation/books.py', '8'], capture_output=True, text=True, env=ENV); assert LOAD[0] in r.stderr, r   # a copy of the folder


def no_cutoff():
    # 3. no cutoff: a step of under half a second is saved and loaded too, each call by its own arguments; one quicker than saving is just run
    script('fast', 'def q(i): time.sleep(.4); return i * 2\nprint([q(i) for i in (1, 2)], sys.argv[1])', ('1', '[2, 4] 1\n', '', 'q'), ('2', '[2, 4] 2\n', 'q', ''))
    script('many', 'def g(i):\n    if i % 2: raise ValueError\n    return i\ndef deep(k): return 0 if k == 0 else 1 + deep(k - 1)\ndef gen():\n    yield deep(900)\nn = 0\nfor i in range(200000):\n    try: n += g(i)\n    except ValueError: pass\nprint(n, *gen())', ('1', '9999900000 900\n', '', 'g'))


def clock():
    # 4. the date: a step that reads the clock is loaded today, and built on another day
    script('day', 'import datetime as dt\ndef price(): time.sleep(.5); return len(str(dt.date.today()))\nprint(price(), sys.argv[1])', ('1', '10 1\n', '', ('price',)), ('2', '10 2\n', ('price',), ''))
    q, rec = saved('price'); assert rec['date'], rec; rec['date'] = '2020-01-02'; q = f'{T}/kept/{q}'; os.makedirs(os.path.dirname(q), exist_ok=True); json.dump(rec, open(q, 'w')); go('3', script='day.py', has=('the date (it was built on 2020-01-02)',), hasnt=('was LOADED',))
    script('lap', 'def lap(): t = time.monotonic(); time.sleep(.5); return 1 if time.monotonic() > t else 0\ndef stamp(): time.sleep(.5); return time.time() > 5\nprint(lap(), stamp(), sys.argv[1])', ('1', '1 True 1\n', '', ('lap',)))
    assert [saved(k)[1]['date'] is None for k in ('lap', 'stamp')] == [True, False]


def random_numbers():
    # 5. random numbers: the same seed is loaded and the numbers go on from the same place; another seed is built; no seed is never loaded
    RND = 'import random\nrandom.seed(int(sys.argv[2]))\ndef draw(): time.sleep(.5); return random.random()\na = draw(); print(a, random.random())'
    put(f'{V}/rnd.py', 'import sys, time\n' + RND); a = go('1', '7', script='rnd.py').stdout; go('2', '7', script='rnd.py', out=a, has=('draw was LOADED', 'from seed state')); assert go('2', '8', script='rnd.py', hasnt=('was LOADED',)).stdout != a
    put(f'{V}/ins.py', 'import random, sys, time\ndef draw(): random.seed(5); time.sleep(.5); return random.random()\na = draw(); print(a, random.random())'); a = go('1', script='ins.py').stdout; go('2', script='ins.py', out=a, has=('seeded inside',))
    for name, x in (('un1', 'random.random()'), ('un2', 'random.Random().random()'), ('un3', '__import__("secrets").randbits(60)')):
        put(f'{V}/{name}.py', f'import random, sys, time\ndef draw(): time.sleep(.5); return {x}\nprint(draw())'); a = go('1', script=f'{name}.py').stdout
        assert go('2', script=f'{name}.py', hasnt=('was LOADED',)).stdout != a; assert go('2', script=f'{name}.py', hasnt=('was LOADED', 'NOT RUN AGAIN')).stdout != a


def side_effects():
    # 6. what a step does besides its result is done again when it is loaded: a store it fills, a list it was given that comes back in the result, a global function it sets
    script('store', 'C = {}; D = C\ndef get(k):\n    if k not in C: time.sleep(.5); C[k] = [k]\n    return C[k]\nx = get(3); x.append(1); print(C, D is C, C[3] is x, sys.argv[1])', ('1', '{3: [3, 1]} True True 1\n', '', ('get',)), ('2', '{3: [3, 1]} True True 2\n', ('get',), ''))
    script('same', 'def b(x): time.sleep(.5); return {"in": x, "n": len(x)}\nl = [1, 2]; r = b(l); l.append(3); print(r, sys.argv[1])', ('1', "{'in': [1, 2, 3], 'n': 2} 1\n", '', ('b',)), ('2', "{'in': [1, 2, 3], 'n': 2} 2\n", ('b',), ''))
    script('setsf', 'def b():\n    global M\n    def M(q): return q * 3\n    time.sleep(.5); return 1\nb()\nprint(M(2) if len(sys.argv[1]) > 1 else 0)', ('1', '0\n', '', ('b',)), ('2', '0\n', ('b',), ''), ('22', '6\n', ('b',), ''))
    script('grow', 'def b(x): time.sleep(.5); x.append(1); return len(x)\nl = [1]; print(b(l), b(l), l, sys.argv[1])', ('1', '2 3 [1, 1, 1] 1\n', '', ('b',)), ('2', '2 3 [1, 1, 1] 2\n', '', ('b',)))   # it changes what it was given: built each time
    script('wr', 'def b(): time.sleep(.5); open("data/w.txt", "w").write("x"); return 1\nprint(b(), open("data/w.txt").read(), sys.argv[1])', ('1', '1 x 1\n', '', ('b',)), ('2', '1 x 2\n', ('b',), '')); os.remove(f'{V}/data/w.txt'); go('3', script='wr.py', out='1 x 3\n', hasnt=('was LOADED',))
    script('rm', 'import os\ndef b(): time.sleep(.5); os.path.exists("data/z") and os.remove("data/z"); return 1\nopen("data/z", "w").close(); print(b(), os.path.exists("data/z"), sys.argv[1])', ('1', '1 False 1\n', '', ('b',)), ('2', '1 False 2\n', '', ('b',)))


def code_reached():
    # 7. code the step reaches through what it is given: a function, an object's class, a name made while it runs; and a helper module used by a method
    put(f'{V}/hlp.py', 'K = 2\ndef h(x): return x * K\n')
    REACH = 'import hlp\nclass A:\n    def __init__(s): s.v = 5\n    def go(s): return hlp.h(s.v)\ndef cb(x): return x + 1\ndef b(f, o): time.sleep(.5); return f(o.go())\nprint(b(cb, A()), sys.argv[1])'
    script('reach', REACH, ('1', '11 1\n', '', ('b',)), ('2', '11 2\n', ('b',), '')); script('reach', REACH.replace('x + 1', 'x + 2'), ('2', '12 2\n', '', ('b',))); put(f'{V}/hlp.py', 'K = 3\ndef h(x): return x * K\n'); go('3', script='reach.py', out='17 3\n', hasnt=('was LOADED',))
    script('byname', 'import importlib\ndef b(n): time.sleep(.5); return importlib.import_module(n).h(1)\nprint(b("hlp"), sys.argv[1])', ('1', '3 1\n', '', ('b',)), ('2', '3 2\n', ('b',), '')); put(f'{V}/hlp.py', 'K = 4\ndef h(x): return x * K\n'); go('3', script='byname.py', out='4 3\n', hasnt=('was LOADED',))
    # the shape of past_factors.py: a slow step in a module loaded inside another, which sets a global function there; the outer one changed, the inner one is still loaded
    MOD = 'import multiprocessing\nN = 3\nCACHE = {}\ndef returns(R):\n    global MONTH\n    def MONTH(q): return q * N\n    CACHE[1] = 2\n    import time; time.sleep(.5)\n    with multiprocessing.get_context("fork").Pool(2) as p: return p.map(_m, R)\ndef _m(q): return MONTH(q)\n'
    USE = 'def model(R):\n    import pf\n    r = pf.returns(R); time.sleep(.5); return r\nprint(sum(model([1, 2])) * int(sys.argv[1]))\n'
    put(f'{V}/pf.py', MOD); script('two', USE, ('1', '9\n', '', ('model',)), ('2', '18\n', ('model',), ('returns',))); script('two', USE.replace('return r', 'return r + r'), ('2', '36\n', ('returns',), ('model',))); put(f'{V}/pf.py', MOD.replace('N = 3', 'N = 4')); go('2', script='two.py', out='48\n', hasnt=('was LOADED',))


def never_loaded():
    # 8. what can't be loaded again is built, right, each time
    for name, body in (('net', 'import socket\n    try: socket.create_connection(("127.0.0.1", 9))\n    except OSError: pass\n    return 1'), ('gen', 'return (i for i in [1])'), ('sh', 'import subprocess; subprocess.run(["true"]); return 1'), ('wp', 'import os\n    if not os.fork(): print("w", flush=True); os._exit(0)\n    os.wait(); return 1')):
        put(f'{V}/{name}.py', f'import sys, time\ndef s(x):\n    time.sleep(.5); {body}\ns([1]); print("done", sys.argv[1:])\n'); a = go('1', script=f'{name}.py').stdout; go('2', script=f'{name}.py', out=a.replace("'1'", "'2'"), hasnt=('was LOADED',))


def failed_or_stopped():
    # 9. a run that fails or is stopped: the steps that were done are loaded next time, and what a cut-off step had built is there by name
    left = lambda e, k: subprocess.run([sys.executable, '-c', f'import sys; sys.path.insert(0, {HERE!r}); import keep; print(keep.left({re.findall(r"left..(/[^)]*?).[)]", e)[0]!r})[{k!r}])'], capture_output=True, text=True, env=ENV).stdout
    put(f'{V}/bad.py', BODY.replace("print('answer'", "1/0; print('answer'").replace('WIDTH = 3', 'WIDTH = 6')); go('1', script='bad.py', code=1); go('2', script='bad.py', code=1, has=LOAD)
    put(f'{V}/half.py', 'import sys, time\ndef b():\n    model = [1, 2, 3]; time.sleep(.6); print("up", flush=True); time.sleep(float(sys.argv[1])); 1 / 0\nb()')
    assert left(go('0', script='half.py', code=1).stderr, 'model') == '[1, 2, 3]\n'; put(f'{V}/half.py', open(f'{V}/half.py').read().replace('3]', '4]'))
    p = subprocess.Popen([sys.executable, f'{HERE}/once.py', 'python3', f'{V}/half.py', '30'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV); ready(p)
    p.send_signal(signal.SIGTERM); assert left(p.communicate(timeout=20)[1], 'model') == '[1, 2, 4]\n'
    put(f'{V}/top.py', 'import sys, time\nx = {"a": 7}; time.sleep(.6); 1 / 0'); assert left(go('1', script='top.py', code=1).stderr, 'x') == "{'a': 7}\n"


def other_starts():
    # 10. a test script runs its code; a script started from another one is covered; @keep.step works without once.py; the script finds its folder, name and arguments as always
    script('test_a', 'def b(): time.sleep(.5); return 1\nprint(b(), sys.argv[1])', ('1', '1 1\n', '', 'b'), ('2', '1 2\n', '', 'b'))
    put(f'{V}/kid.py', 'import time\ndef b(): time.sleep(.5); return 1\nprint(b())'); script('par', 'import subprocess\nprint(subprocess.run([sys.executable, "kid.py"], capture_output=True, text=True).stdout, sys.argv[1])', ('1', '1\n 1\n', '', '')); go('2', script='par.py', out='1\n 2\n', has=('1 loaded instead of built',))
    put(f'{V}/step.py', f'import sys, time; sys.path.insert(0, {HERE!r}); import keep\n@keep.step\ndef b(): time.sleep(.5); return 1\nprint(b(), sys.argv[1])'); go('1', script='step.py', once=False, out='1 1\n', hasnt=('was LOADED',)); go('2', script='step.py', once=False, out='1 2\n', has=('b was LOADED',)); go('3', script='step.py', out='1 3\n', has=('b was LOADED',))
    put(f'{V}/who.py', '"""doc"""\nfrom __future__ import annotations\nimport os, pickle, sys\nclass Z: pass\ndef f(a: int) -> int: return a\nprint(__doc__, __name__, os.path.basename(__file__), sys.argv[1:], os.path.basename(sys.path[0]), f.__name__, f(3), type(pickle.loads(pickle.dumps(Z()))).__name__, sys.stdout.fileno(), __spec__)\nraise SystemExit(4)')
    a = go('x', script='who.py', once=False, code=4).stdout; go('x', script='who.py', code=4, out=a)


def put_aside():
    # work put aside: its steps are neither saved nor looked at, what it reads is no input of the step around it, and after it steps are saved again
    script('asd', f'sys.path.insert(1, {HERE!r}); import keep\ndef s_in(): time.sleep(.5); return open("data/in.txt").read()\ndef s_out(): time.sleep(.5); return 1\ndef b():\n    with keep.aside(): s_in()\n    time.sleep(.5); return 1\nprint(b(), s_out(), sys.argv[1])', ('1', '1 1 1\n', '', ('b',)))
    was = open(f'{V}/data/in.txt').read(); put(f'{V}/data/in.txt', '99'); go('2', script='asd.py', out='1 1 2\n', has=('b was LOADED', 's_out was LOADED')); put(f'{V}/data/in.txt', was); assert not saved('s_in')


def quick_when_warm():
    # a step slow when it was built and instant from then on is not looked up every time: Vistra's runs of 7 s took over 2 minutes (2026-12-29)
    script('warm', "def odds():\n    if not hasattr(time, 'warm'): time.sleep(.6); time.warm = 1\n    return 7\nprint(sum(odds() for i in range(20000)), sys.argv[1])", ('1', '140000 1\n', '', ''))
    s = time.time(); go('2', script='warm.py', out='140000 2\n', has=('odds was LOADED',)); assert time.time() - s < 8, time.time() - s   # source: 0.4 ms a look, twenty thousand looks


def tables():
    # 11. tables and arrays come back the same, one saved result passed to the next step keeps that one too, and numpy's random numbers go on from the same place
    try: import numpy, pandas  # noqa: F401
    except ImportError: numpy = None
    if numpy:
        put(f'{V}/chain.py', 'import sys, time, mmap, numpy as np, pandas as pd\nnp.random.seed(3)\n'
            'def a(n):\n    time.sleep(.5); d = pd.DataFrame({"t": ["x", "y"] * n, "v": np.arange(2. * n)}); m = np.frombuffer(mmap.mmap(-1, 80), np.float32).reshape(4, 5); m[1, 2] = 7; return d, m\n'
            'def b(d, m): time.sleep(.5); return d.groupby("t").v.sum() + m.sum() + np.random.rand()\n'
            'def c(s): time.sleep(.5); return np.random.default_rng(s).random()\ndef e(): time.sleep(.5); return np.random.default_rng().random()\n'
            'd, m = a(50); print(b(d, m).to_dict(), m[1, 2], c(1), np.random.rand(), sys.argv[1:]); print(e())')
        x = go('1', script='chain.py', hasnt=('was LOADED',)).stdout.split('\n'); y = go('2', script='chain.py', has=('a was LOADED', 'b was LOADED', 'c was LOADED'), hasnt=('e was LOADED',)).stdout.split('\n'); assert x[0][:-6] == y[0][:-6] and '2457.' in x[0] and x[1] != y[1], (x, y)


import side_by_side
side_by_side.run([own(f) for f in (model, side_effects, random_numbers, code_reached, never_loaded, failed_or_stopped, other_starts, clock, no_cutoff, quick_when_warm, tables, put_aside)], 8)  # source: 8, twice this container's 4 cores: the scripts mostly wait; speed only
print('ok')

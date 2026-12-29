"""once.py: the same script on the same code and inputs is not run twice; anything changed, missing or not known runs. python3 test_once.py"""
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); T = tempfile.mkdtemp(prefix='test_once_')
P = f'{T}/live'; V = f'{P}/valuation'; os.makedirs(f'{V}/data')
ENV = dict(os.environ, ONCE_STORE=f'{T}/store', KEEP_STORE=f'{T}/kept')
put = lambda p, s: open(p, 'w').write(s)
put(os.path.join(V, 'RULES' + '.md'), '')  # what marks a project folder
put(f'{V}/helper.py', 'def f(x): return x * 2\n'); put(f'{V}/data/in.txt', '21')
put(f'{V}/job.py', '''import glob, os, sys, helper
from multiprocessing import get_context
H = os.path.dirname(os.path.abspath(__file__))
def rd(p): return int(open(p).read())
if __name__ == '__main__':
    with get_context('fork').Pool(1) as pool: x = pool.map(rd, [H + '/data/in.txt'])[0]
    open(H + '/out.txt', 'w').write(str(helper.f(x)))
    print('answer', helper.f(x), len(glob.glob(H + '/data/*')), os.environ.get('MY_SET'), *sys.argv[1:]); print('note', file=sys.stderr)
''')
n = 0


def go(script, *a, at=V, ran, env={}, out=None, code=0, why=''):
    global n; n += 1
    r = subprocess.run([sys.executable, f'{HERE}/once.py', 'python3', f'{at}/{script}', *a], capture_output=True, text=True, env={**ENV, **env}, cwd=at)
    assert r.returncode == code, (n, r); assert ('NOT RUN AGAIN' not in r.stderr) == ran, (n, r.stderr); assert out is None or r.stdout == out, (n, r.stdout); assert why in r.stderr, (n, why, r.stderr)
    return r


try:
    go('job.py', ran=True, out='answer 42 1 None\n')
    r = go('job.py', ran=False, out='answer 42 1 None\n', why='out.txt'); assert 'note' in r.stderr
    go('job.py', '--b', ran=True, out='answer 42 1 None --b\n')                          # other words
    go('job.py', ran=True, env={'MY_SET': '1'}, out='answer 42 1 1\n', why='MY_SET')      # a setting it reads
    go('job.py', ran=True, why='MY_SET'); go('job.py', ran=False, env={'OTHER': '1'})
    C = f'{T}/copy'; shutil.copytree(P, C); go('job.py', at=f'{C}/valuation', ran=False)   # a copy of the folder, same code and inputs
    put(f'{C}/valuation/helper.py', 'def f(x): return x * 30 // 10\n'); go('job.py', at=f'{C}/valuation', ran=True, out='answer 63 1 None\n', why='helper.py')
    go('job.py', ran=True, why='helper.py')
    put(f'{V}/data/in.txt', '5'); go('job.py', ran=True, out='answer 10 1 None\n', why='in.txt'); go('job.py', ran=False)   # read in a forked worker
    put(f'{V}/data/new.txt', '5'); go('job.py', ran=True, out='answer 10 2 None\n', why='data')
    os.remove(f'{V}/out.txt'); go('job.py', ran=True, why='missing'); put(f'{V}/out.txt', 'overwritten'); go('job.py', ran=True, why='missing or changed'); go('job.py', ran=False)
    put(f'{V}/unrelated.py', ''); go('job.py', ran=False)                                 # a new file it never looks at
    for name, body, why in (('net.py', 'import socket\ns = socket.socket()\ntry: s.connect(("127.0.0.1", 9))\nexcept OSError: pass', 'network'),
                            ('sh.py', 'import subprocess; subprocess.run(["true"])', 'true'), ('ossys.py', 'import os; os.system("true")', 'shell')):
        put(f'{V}/{name}', body); go(name, ran=True, why=why); go(name, ran=True, why=why)
    put(f'{V}/bad.py', 'raise SystemExit(4)'); go('bad.py', ran=True, code=4); go('bad.py', ran=True, code=4)
    put(f'{V}/child.py', 'import sys; print(open(sys.argv[1]).read())'); put(f'{V}/kid.py', 'import subprocess, sys; subprocess.run([sys.executable, "child.py", "data/in.txt"])')
    go('kid.py', ran=True, out='5\n'); go('kid.py', ran=False, out='5\n'); put(f'{V}/data/in.txt', '6'); go('kid.py', ran=True, out='6\n')
    put(f'{V}/maybe.py', 'import os\ntry: print(open("data/late.txt").read())\nexcept OSError: print("none")'); go('maybe.py', ran=True); go('maybe.py', ran=False)
    put(f'{V}/data/late.txt', 'x'); go('maybe.py', ran=True, out='x\n', why='late.txt')   # a file that was not there
    G = lambda *w: subprocess.run(['git', '-C', P, '-c', 'user.name=t', '-c', 'user.email=t@t', *w], check=True, capture_output=True)
    G('init'); G('add', 'valuation/data/in.txt'); G('commit', '-m', 'a')
    put(f'{V}/g.py', 'import subprocess; print(subprocess.run(["git", "show", "HEAD:./data/in.txt"], capture_output=True, text=True).stdout)')
    put(f'{V}/gb.py', 'import subprocess; print(subprocess.run(["git", "cat-file", "--batch"], input="HEAD:valuation/data/in.txt\\n", capture_output=True, text=True).stdout[-3:])')
    for f in ('g.py', 'gb.py'): go(f, ran=True); go(f, ran=False)
    G('commit', '--allow-empty', '-m', 'b'); go('g.py', ran=False); go('gb.py', ran=True)          # the same answer, though someone committed
    put(f'{V}/data/in.txt', '77'); G('commit', '-am', 'c'); go('g.py', ran=True, out='77\n')
    put(f'{V}/gw.py', 'import subprocess; subprocess.run(["git", "tag", "-f", "x"])'); go('gw.py', ran=True, why='more than read'); go('gw.py', ran=True)
    try: import pandas, pyarrow  # noqa: F401
    except ImportError: pandas = None
    if pandas:                                                                                 # pandas loads pyarrow by itself, and opens the file the ordinary way
        pandas.DataFrame(dict(a=[1])).to_parquet(f'{V}/data/t.parquet'); put(f'{V}/pq.py', 'import pandas; print(pandas.read_parquet("data/t.parquet").a.sum())')
        go('pq.py', ran=True, out='1\n'); go('pq.py', ran=False); pandas.DataFrame(dict(a=[2])).to_parquet(f'{V}/data/t.parquet'); go('pq.py', ran=True, out='2\n')
    put(f'{V}/nat.py', 'try:\n    import duckdb\nexcept ImportError: pass'); go('nat.py', ran=True, why='duckdb'); go('nat.py', ran=True)
    old = [f for f in os.listdir(f'{T}/store') if f.endswith('.json')]; [os.rename(f'{T}/store/{f}', f'{T}/store/2000-01-01{f[10:]}') for f in old]; go('job.py', ran=True)
    assert len([f for f in os.listdir(f'{T}/store') if f.startswith('2000')]) == len(old)    # an earlier day's output is not handed back, and not deleted
    put(f'{V}/short.py', 'print(1)'); go('short.py', ran=True); go('short.py', ran=False, out='1\n')   # a quick one is kept too
finally: shutil.rmtree(T, ignore_errors=True)
print(f'ok: {n} runs')

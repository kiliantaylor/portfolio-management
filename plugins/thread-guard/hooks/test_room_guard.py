#!/usr/bin/env python3
"""A script that floods the project folder is stopped at the write; ordinary saves go through. The folder flooded here is a scratch one.
Run: python3 plugins/thread-guard/hooks/test_room_guard.py"""
import testenv  # first: a test never touches the live thread-guard record
import glob, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import room_guard as g
N, TAG = [0], f'rgt{os.getpid()}'


def ok(c, what):
    assert c, what
    N[0] += 1


W = tempfile.mkdtemp(prefix='room_test_'); P = f'{W}/project'; os.makedirs(P); SHM = f'{W}/shm'; os.makedirs(SHM)
# the real guard with its counters in this test's own folder, and nothing started in the background
LOAD = (f'import sys; k = sys.modules.get("kilian_room_guard"); k and setattr(k, "ROOTS", ()); sys._room_guard = False   # the one installed here stands aside\n'
        f'sys.path.insert(0, {HERE!r}); import room_guard as g; g.SHM = {SHM!r}; g.LEFT = g.SHM + "/left"\n'
        f'g._spawn = lambda *a: open("{W}/spawned", "a").write(" ".join(a[:3]) + "\\n")\ng.start()\n')


def run(name, body, free=30_000, age=0):
    if free is None: shutil.rmtree(f'{SHM}/left', ignore_errors=True)
    else:
        with open(f'{SHM}/left', 'w') as f: f.write(str(free))
        os.utime(f'{SHM}/left', (time.time() - age,) * 2)
    s = f'{W}/{TAG}_{name}.py'
    with open(s, 'w') as f: f.write(LOAD + f'import os; P = {P!r}\n' + body)
    r = subprocess.run([sys.executable, '-u', s], capture_output=True, text=True, env=dict(os.environ, ROOM_ROOT_TOO=P), timeout=60)
    return r.returncode, r.stdout, r.stderr


def held(d): return sum(len(fs) + len(ds) for _, ds, fs in os.walk(f'{P}/{d}'))


FLOOD = 'os.makedirs(P + "/{d}", exist_ok=True)\nfor i in range(3000):\n    with open(P + "/{d}/%d.json" % i, "w") as f: f.write("x")\n'
c, o, e = run('flood', FLOOD.format(d='a'))
ok(c == 1 and 'FolderFlooded' in e and f'{TAG}_flood.py' in e and 'What to change' in e, 'a flood stops with the script named and the way on: ' + e[-400:])
ok(held('a') == g.CAP - 1, f'the folder got {held("a")} files and its own folder, CAP places in all')
c, o, e = run('flood', FLOOD.format(d='a2')); ok(c == 1 and held('a2') == 0, 'started again the same day it gets nothing more')
c, o, e = run('swallow', 'os.makedirs(P + "/b")\nfor i in range(3000):\n    try: open(P + "/b/%d" % i, "w").close()\n    except OSError: pass\n')
ok(c == 0 and held('b') == g.CAP - 1 and e.count('STOPPED') == 1, 'a script that swallows the error gets no file more, and it is said once')
# a helper that many scripts write through, as keep.py was, is counted over all of them
with open(f'{W}/{TAG}_saver.py', 'w') as f: f.write('import os\ndef save(d, i):\n    os.makedirs(d, exist_ok=True); open(f"{d}/{i}", "w").close()\n')
for k in range(4): c, o, e = run(f'user{k}', f'import {TAG}_saver as s\nfor i in range(400): s.save(P + "/c", "{k}_%d" % i)\n')
ok(held('c') == g.CAP - 1 and f'{TAG}_saver.py may not' in e, f'four scripts of 400 through one helper: {held("c")}')
c, o, e = run('workers', 'import multiprocessing as mp\nos.makedirs(P + "/w")\ndef one(i): open(P + "/w/%d" % i, "w").close()\nif __name__ == "__main__":\n    with mp.get_context("fork").Pool(4) as p: p.map(one, range(3000), 10)\n')
ok(c == 1 and g.CAP - 1 <= held('w') <= g.CAP + 4, f'worker processes count together: {held("w")}')
c, o, e = run('dirs', 'for i in range(3000): os.mkdir(P + "/dir%d" % i)\n'); ok(c == 1 and len(glob.glob(f'{P}/dir*')) == g.CAP, 'folders count as well')

# little room: ordinary saves go through, a writer past FEW does not; the last places are never used up
c, o, e = run('low', FLOOD.format(d='d'), free=g.RESERVE - 1); ok(c == 1 and held('d') == g.FEW - 1 and 'places are free' in e, f'little room: {held("d")}')
c, o, e = run('small', 'os.makedirs(P + "/s")\nfor i in range(50): open(P + "/s/%d" % i, "w").close()\n', free=5); ok(c == 0 and held('s') == 50, 'a small save always goes through')
open(f'{W}/spawned', 'w').close()
c, o, e = run('old', FLOOD.format(d='e').replace('3000', '300'), free=5, age=g.FRESH_S + 60)
ok(c == 0 and held('e') == 300 and open(f'{W}/spawned').read() == 'refresh\n', 'an old count stops no one, and one new count begins')

# what takes no place: files written again, temporary files renamed over, files removed
R = 'import tempfile, shutil, pathlib\nos.makedirs(P + "/{d}")\nopen(P + "/{d}/x", "w").close()\nfor i in range(1500):\n    '
for k, body in dict(again='open(P + "/{d}/x", "w").close()', renamed='t = P + "/{d}/x.%d.tmp" % i; open(t, "w").close(); os.replace(t, P + "/{d}/x")',
                    removed='t = P + "/{d}/t%d" % i; pathlib.Path(t).write_text("x"); os.remove(t)', tree='t = tempfile.mkdtemp(dir=P + "/{d}"); open(t + "/y", "w").close(); shutil.rmtree(t)',
                    outside='open("%s/o" % {w!r}, "w").close()').items():
    c, o, e = run(k, (R + body + '\n').format(d=k, w=W)); ok(c == 0 and held(k) == 1, f'{k}: takes no place: {e[-300:]}')
c, o, e = run('final', 'os.makedirs(P + "/f")\nfor i in range(3000):\n    t = P + "/f/t"; open(t, "w").close(); os.rename(t, P + "/f/%d" % i)\n'); ok(c == 1 and held('f') in (g.CAP - 1, g.CAP), f'a new file made by renaming counts once: {held("f")}')
c, o, e = run('rel', 'os.makedirs(P + "/r"); os.chdir(P + "/r")\nfor i in range(3000): open("%d" % i, "w").close()\n'); ok(c == 1 and held('r') == g.CAP - 1, 'a path from the current folder counts')

# a failure inside the guard never stops a write
c, o, e = run('broken', 'g._writers = lambda: 1 / 0\nopen(P + "/z", "w").close()\n'); ok(c == 0 and os.path.exists(f'{P}/z'), 'broken guard')

# installed, every Python started here has it, with -I and in a child too
v = f'{W}/v'; subprocess.run([sys.executable, '-m', 'venv', '--without-pip', v], check=True)
ok(g.install([f'{v}/bin/python3']), 'installs')
r = subprocess.run([f'{v}/bin/python3', '-I', '-c', 'import sys, subprocess; print(sys._room_guard); print(subprocess.run([sys.executable, "-c", "import sys; print(sys._room_guard)"], capture_output=True, text=True).stdout)'], capture_output=True, text=True)
ok(r.stdout.split() == ['True', 'True'], 'loaded by itself: ' + r.stdout + r.stderr)
for p in glob.glob(f'{v}/lib/python3*/site-packages/kilian_room_guard.py'): open(p, 'w').write('broken (')
r = subprocess.run([f'{v}/bin/python3', '-c', 'print(1)'], capture_output=True, text=True); ok(r.stdout == '1\n' and not r.stderr, 'a broken copy stops no Python')
shutil.rmtree(W); print(f'test_room_guard: {N[0]} checks passed')

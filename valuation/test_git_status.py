"""pack_repo.py's status answers what git itself answers, on a small repository with every kind of unsaved file: python3 valuation/test_git_status.py"""
import os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pack_repo as G

T = tempfile.mkdtemp()


def git(*a): return subprocess.run(['git', '-C', T, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.quotePath=false', *a], check=True, capture_output=True, text=True).stdout
def put(p, t='x\n'):
    os.makedirs(os.path.dirname(os.path.join(T, p)) or T, exist_ok=True)
    with open(os.path.join(T, p), 'w') as f: f.write(t)
def same_as_git(tops, name):
    spec = tops or ['.']
    want = sorted([(l[:2], l[3:]) for l in git('status', '--porcelain', '-uall', '--no-renames', '-z', '--', *spec).split('\0') if l], key=lambda x: x[1])
    got = G.status(T, tops); assert got == want, (name, 'only here', set(got) - set(want), 'only git', set(want) - set(got)); return got


git('init', '-q')
for p in ('a.py', 'gone.py', 'valuation/edit.py', 'valuation/same_size.py', 'valuation/touched.py', 'valuation/runs/D/x.json', 'deep/er/f.md', 'staged.py', 'back.py', 'unstaged_delete.py', 'odd näme.txt', 'forced.log'): put(p)
put('.gitignore', '*.log\nbuild/\n/only_root.txt\n!keep.log\n'); put('valuation/.gitignore', 'secret*\n')
git('add', '-f', '.'); git('commit', '-qm', 'first'); old = time.time() - 1000
for d, _, fs in os.walk(T):
    if '.git' not in d.split(os.sep):
        for f in fs: os.utime(os.path.join(d, f), (old, old))
git('update-index', '--refresh')
assert same_as_git([], 'clean') == []
put('valuation/edit.py', 'x\ny\n'); put('valuation/same_size.py', 'y\n'); os.utime(os.path.join(T, 'valuation/touched.py')); os.remove(os.path.join(T, 'gone.py')); put('new.py'); put('fresh/dir/n.py')
put('note.log'); put('keep.log'); put('build/o.txt'); put('sub/build/o.txt'); put('only_root.txt'); put('sub/only_root.txt'); put('valuation/secret.txt'); put('sub/secret.txt'); put('forced.log', 'z\n'); put('valuation/runs/D/new.json'); put('valuation/runs/D/x.json', 'q\n')
put('späce d.txt'); put('sub/.gitignore', '*.tmp\n'); put('sub/a.tmp'); put('sub/b.txt')
put('staged.py', 'st\n'); git('add', 'staged.py'); git('rm', '-q', '--cached', 'back.py'); put('added.py'); git('add', 'added.py')
got = dict((p, k) for k, p in same_as_git([], 'every kind'))
assert got['valuation/edit.py'] == got['valuation/same_size.py'] == ' M' and got['gone.py'] == ' D' and got['new.py'] == '??' and 'valuation/touched.py' not in got and 'note.log' not in got and 'keep.log' in got, got
assert got['valuation/runs/D/new.json'] == '??' and got['valuation/runs/D/x.json'] == ' M'   # a round's unsaved files show too
for tops in (['valuation'], ['valuation/runs'], ['a.py'], ['valuation/edit.py'], ['sub'], ['fresh', 'staged.py'], ['nosuch']): same_as_git(tops, tops)
put('valuation/runs/2026-01-02/A/x.json'); put('valuation/runs/2026-03-04/A/x.json'); put('valuation/runs/2026-01-02x/y.json')   # rounds before a day, left out when asked
every = G.status(T); assert G.status(T, (), '2026-02-01') == [x for x in every if not x[1].startswith('valuation/runs/2026-01-02/')] and len(every) - len(G.status(T, (), '2026-02-01')) == 1
print('test_git_status: ok')

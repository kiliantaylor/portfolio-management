"""python3 test_psearch.py"""
import io, contextlib, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import psearch as P
d = tempfile.mkdtemp(); os.makedirs(d + '/a/b'); os.makedirs(d + '/.git')
for p, t in (('a/x.json', '{"u": "Alpha"}\nbeta'), ('a/b/y.txt', 'z' * 900 + 'alpha' + 'z' * 900), ('.git/z.txt', 'alpha'), ('a/bin.xlsx', 'alpha\0')): open(f'{d}/{p}', 'w').write(t)
def run(*a):
    o, e = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e): c = P.main(list(a))
    return c, o.getvalue().replace(d, 'D').splitlines(), e.getvalue()
assert run('-l', 'alpha', d)[:2] == (0, ['D/a/b/y.txt']) and run('-i', '-l', 'ALPHA', d)[1] == ['D/a/b/y.txt', 'D/a/x.json']
c, o, _ = run('alpha', d); assert o == ['D/a/b/y.txt:1: ' + 'z' * 900 + 'alpha' + 'z' * 900], o
assert run('beta', d)[1] == ['D/a/x.json:2: beta'] and run('beta', d, '--name', '*.txt')[0] == 1 and run('nothing', d)[0] == 1
assert run('--files', '*.txt', d)[1] == ['D/a/b/y.txt'] and run('beta', d + '/a/x.json')[0] == 0
c, o, e = run('beta', d, d + '/gone'); assert c == 2 and o and 'NOT READ' in e, 'a folder nobody read is never a plain "nothing found"'
assert run('(', d)[0] == 2
g = subprocess.run(['grep', '-rlI', '--exclude-dir=.git', 'alpha', d], capture_output=True, text=True).stdout.split()
assert [x.replace(d, 'D') for x in sorted(g)] == run('-l', 'alpha', d)[1], 'the same files as grep'
print('psearch tests passed')

"""Tests for code_copy.py: python3 test_code_copy.py"""
import testenv  # first: a test never touches the live copy
import json, os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import code_copy as C

R, K = tempfile.mkdtemp(), os.path.join(tempfile.mkdtemp(), 'copy')
def put(p, t, root=R):
    os.makedirs(os.path.dirname(os.path.join(root, p)), exist_ok=True)
    with open(os.path.join(root, p), 'w') as f: f.write(t)
def git(*a): subprocess.run(['git', *a], cwd=R, check=True, capture_output=True)
def same(p): return open(os.path.join(K, p)).read() == open(os.path.join(R, p)).read()

git('init', '-q'); put('top.md', 'a'); put('v/a.py', 'one'); put('v/é b.sh', 'x'); put('v/data.json', '{}'); put('w/old.py', 'w'); git('add', '-A')
put('v/new.py', 'never saved'); put('v/n/m/only.py', 'a folder never saved'); put('v/d/x.csv', '1'); os.makedirs(R + '/v/empty')
assert C.refresh(R, K) == (6, 6) and same('v/n/m/only.py') and all(map(same, ('top.md', 'v/a.py', 'v/é b.sh', 'v/new.py', 'w/old.py')))
assert not os.path.exists(K + '/v/data.json') and json.load(open(K + '.quiet.json')) == ['v/d']
assert C.refresh(R, K) == (6, 0), 'nothing changed, nothing read'
put('v/empty/first.py', '1'); assert C.refresh(R, K) == (7, 1) and same('v/empty/first.py'), 'a folder that was empty is looked into again'
put('v/d/late.py', '1'); assert C.refresh(R, K) == (7, 0); assert C.refresh(R, K, whole=True) == (8, 1), 'a data folder is, when a session starts'
old = time.time() - 2 * C.DAY; os.utime(R + '/v/n/m/only.py', (old, old)); C.refresh(R, K); put('v/n/m/only.py', 'b'); assert C.refresh(R, K) == (8, 0); git('add', '-A'); assert C.refresh(R, K) == (8, 1) and same('v/n/m/only.py'), 'a quiet folder is, once it is saved'
put('v/a.py', 'two'); os.remove(R + '/v/new.py'); os.remove(R + '/w/old.py'); os.rmdir(R + '/w')   # a change of the same length, a file gone, a folder gone
assert C.refresh(R, K)[1] == 1 and same('v/a.py') and not os.path.exists(K + '/v/new.py') and not os.path.exists(K + '/w/old.py')
put('v/a.py', 'written into the copy', K); C.refresh(R, K); assert same('v/a.py')

# only the part a call names: that part is as the folder is now, the rest is left as it was
P = lambda c: C.parts({'command': c}, R, K)
put('v/n/m/two.py', '2'); put('p/q/r.py', 'r'); C.refresh(R, K)
assert P(f'grep x {K}/v/a.py') == {'v': False} and P(f'grep x {K}/v/*.py {K}/top.md') == {'v': False, '': False} and P(f'grep -r x {K}/v') == {'v': True}
assert P(f'cd {K}/v; grep x a.py') == {'v': True} and P(f'grep -r x {K}/v/*') == {'v': True} and P(f'grep x {K}/v/*/m/*.py {K}/v/a.py') == {'v': True} and P(f"grep x '{K}/p/'") == {'p': True}
for c in (f'cd {K}; grep x v/a.py', f'C={K}; grep x $C/v/a.py', f'cd {K}/v; grep x ../top.md', f'grep x {K}/v/a.py; ls {K}', f'grep -r x {K}/*', f'grep x {K}/gone/a.py', f'grep x {K}/$d/a.py', f'rm {K}.lock'): assert P(c) is None, c
put('v/a.py', 'three'); put('v/n/m/two.py', 'new'); put('p/q/r.py', 'new'); put('v/later.py', '1')
assert C.refresh(R, K, part={'v': False})[1] == 2 and same('v/a.py') and same('v/later.py') and not same('v/n/m/two.py') and not same('p/q/r.py') and os.path.exists(K + '/top.md')
os.remove(R + '/v/later.py'); assert C.refresh(R, K, part={'v': True})[1] == 1 and same('v/n/m/two.py') and not same('p/q/r.py') and not os.path.exists(K + '/v/later.py')
assert C.refresh(R, K)[1] == 1 and same('p/q/r.py')
put('v/a.py', 'four'); os.rename(K + '.quiet.json', K + '.q'); put('p/q/r.py', 'six'); C.refresh(R, K, part={'v': False}); assert same('p/q/r.py'), 'no whole copy known: all of it'

# the check
S = C.folder_search
assert S('Grep', {'pattern': 'x', 'path': '/mnt/project-files/valuation'}) and S('Grep', {'pattern': 'x', 'path': '/mnt/attach/project-files/'}) and S('Glob', {'pattern': '/mnt/project-files/routines/*.py'})
for t, i in (('Grep', {'pattern': 'x', 'path': '/mnt/project-files/valuation/a.py'}), ('Grep', {'pattern': 'x', 'path': '/home/user'}), ('Grep', {'pattern': 'x', 'path': '/mnt/project-files/valuation', 'glob': '*.json'}),
             ('Glob', {'pattern': '**/*.json', 'path': '/mnt/project-files/usage'}), ('Read', {'file_path': '/mnt/project-files/valuation'}), ('Grep', {'pattern': '/mnt/project-files'})): assert not S(t, i), i
G, seen = {'pattern': 'x', 'path': '/mnt/project-files/valuation'}, []
assert C.check('Grep', G, 'log1') == (None, C.NOTE) and C.check('Grep', G, 'log1') == (None, None) and C.check('Grep', G, 'log2')[1], 'once in each log'
keep, C.refresh = C.refresh, lambda part: seen.append(1)
assert C.check('Bash', {'command': f'rg x {C.COPY}/valuation'}, 'l') == (None, None) and seen == [1], 'brought up to date before each use'
def broken(part): raise OSError('mount')
C.refresh = broken; no, note = C.check('Grep', {'pattern': 'x', 'path': C.COPY}, 'l'); assert 'old text' in no and note is None
C.refresh, C.LIMIT = (lambda part: time.sleep(9)), 1; r, w = os.pipe(); pid = os.fork()   # a mount that hangs: refused before run.py's own limit
if not pid: os.dup2(w, 1); sys.stdout = open(1, 'w', closefd=False); C.check('Bash', {'command': 'rg x ' + C.COPY}, 'l'); os._exit(1)
os.close(w); said = os.read(r, 9999).decode(); assert os.waitpid(pid, 0)[1] == 0 and 'not done in 1 s' in said and '"deny"' in said, said
C.refresh = keep

# a search of a large folder one file at a time (the first two are the ones that held helpers up 123 and 126 s)
V = '/mnt/project-files/valuation'
def slow(c, cwd='/home/user'): return (C.slow_search(c, cwd) or (None, None))[1]
# a full clone of the settings repo, under both its names; a shallow one, one branch, another repo or a local copy goes through
U = 'https://github.com/kiliantaylor/portfolio-management'
assert all(C.full_clone(c) for c in (f'git clone {U}', f'cd /tmp && git clone -q {U}-settings.git x', f'git -c a=b clone -b main {U}/ x', 'git clone git@github.com:kiliantaylor/portfolio-management.git'))
assert not any(C.full_clone(c) for c in (f'git clone -q --depth 1 {U} x', f'git clone --single-branch -b main {U} x', f'git clone --filter=blob:none {U}', 'git clone https://github.com/a/b', f'git clone {U}-other', 'git clone /home/user/portfolio-management-settings x', f'echo clone {U}', f"cat > a <<'E'\ngit clone {U}\nE"))
assert 'SLOW CLONE' in C.check('Bash', {'command': f'git clone {U}'}, 'x')[0]
assert slow('cat /tmp/q3.txt | head -30; grep -rl "000169281926000025" /mnt/project-files/valuation --include=index.json | head; ls /tmp') == V
assert slow("cat /tmp/w/fixcheck* 2>/dev/null; cd /mnt/project-files/valuation; python3 a.py --help 2>&1 | head -40; find / -iname '*GOOG*10-Q*' -not -path x | head") == '/'
assert slow(f'cd {V}; cat x; grep -rn "statement" --include=*.py . | grep -i -E "dates|pick" | head') == V
for c in (f'grep -Rin "a|b" {V}', f'V={V}; grep -rn x $V/runs', f'cd {V} && timeout 60 rg -n -A 3 foo', f'rg -g "*.json" foo {V}/runs/2026-12-11/AVGO', 'find /mnt/attach/project-files -name x', f'if true; then find {V}/runs -name a; fi',
          f'grep -r -e x {V}/runs/2026-12-11', f'ls -lR {V}', f'du -sh {V}', f'x=$(find {V} -name y)', f'grep x a.py\ngrep -rA3 x {V}'): assert slow(c), c
for c in (f'grep -n x {V}/a.py', f'grep -n "find / -name x" {V}/a.py', f'cat a | grep -r x', f'cat a | rg x', f'cd {V}; grep -n rR pick.py', f'find {V} -maxdepth 1 -name "*.py"', 'find / -xdev -name x', f'find {V}/runs/2026-12-11/AVGO -name x', 'cd /tmp && grep -rn x .',
          f'grep -rn x {C.COPY}/valuation', f"python3 - <<'E'\ngrep -r x {V}\nE", f'echo "grep -r x {V}"', f'grep -rn x {V}/runs/2026-12-11/AVGO/update.json', f'grep -rl x {V}/runs/2026-12-11/AVGO/sources', f'ls {V}', f'python3 {V}/psearch.py -l x {V}/runs', f'grep -A 3 x {V}', f'git log --grep find {V}', "echo 'unclosed"): assert not slow(c), c
assert slow('rg x', V) == V and not slow('rg x', '/tmp')
no, note = C.check('Bash', {'command': f'grep -r x {V}/runs/2026-12-11/AVGO'}, 'l'); assert f'psearch.py [-i] [-l] [--name \'*.json\'] REGEX {V}/runs/2026-12-11/AVGO ' in no and note is None, no
# a session starts the first copy and the reading ahead, a test neither
from unittest import mock
with tempfile.TemporaryDirectory() as d, mock.patch.object(C.subprocess, 'Popen') as P, mock.patch.object(C, 'ROOT', d):
    with mock.patch.dict(os.environ, THREAD_GUARD_CODE_COPY=d): C.begin(); assert not P.called
    with mock.patch.dict(os.environ): os.environ.pop('THREAD_GUARD_CODE_COPY', None); C.begin()
    assert [c.args[0][-1] for c in P.call_args_list] == ['refresh', 'session'] and P.call_args_list[1].args[0][1] == f'{d}/valuation/read_ahead.py', P.call_args_list
print('code_copy tests passed')

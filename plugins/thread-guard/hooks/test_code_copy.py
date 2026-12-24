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

# the check
S = C.folder_search
assert S('Grep', {'pattern': 'x', 'path': '/mnt/project-files/valuation'}) and S('Grep', {'pattern': 'x', 'path': '/mnt/attach/project-files/'}) and S('Glob', {'pattern': '/mnt/project-files/routines/*.py'})
for t, i in (('Grep', {'pattern': 'x', 'path': '/mnt/project-files/valuation/a.py'}), ('Grep', {'pattern': 'x', 'path': '/home/user'}), ('Grep', {'pattern': 'x', 'path': '/mnt/project-files/valuation', 'glob': '*.json'}),
             ('Glob', {'pattern': '**/*.json', 'path': '/mnt/project-files/usage'}), ('Read', {'file_path': '/mnt/project-files/valuation'}), ('Grep', {'pattern': '/mnt/project-files'})): assert not S(t, i), i
G, seen = {'pattern': 'x', 'path': '/mnt/project-files/valuation'}, []
assert C.check('Grep', G, 'log1') == (None, C.NOTE) and C.check('Grep', G, 'log1') == (None, None) and C.check('Grep', G, 'log2')[1], 'once in each log'
keep, C.refresh = C.refresh, lambda: seen.append(1)
assert C.check('Bash', {'command': f'rg x {C.COPY}/valuation'}, 'l') == (None, None) and seen == [1], 'brought up to date before each use'
def broken(): raise OSError('mount')
C.refresh = broken; no, note = C.check('Grep', {'pattern': 'x', 'path': C.COPY}, 'l'); assert 'old text' in no and note is None
C.refresh, C.LIMIT = (lambda: time.sleep(9)), 1; r, w = os.pipe(); pid = os.fork()   # a mount that hangs: refused before run.py's own limit
if not pid: os.dup2(w, 1); sys.stdout = open(1, 'w', closefd=False); C.check('Bash', {'command': 'rg x ' + C.COPY}, 'l'); os._exit(1)
os.close(w); said = os.read(r, 9999).decode(); assert os.waitpid(pid, 0)[1] == 0 and 'not done in 1 s' in said and '"deny"' in said, said
C.refresh = keep
print('code_copy tests passed')

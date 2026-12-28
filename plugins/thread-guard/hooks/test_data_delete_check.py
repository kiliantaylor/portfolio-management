"""Tests for data_delete_check.py: python3 plugins/thread-guard/hooks/test_data_delete_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data_delete_check as h
B = lambda c: h.check('Bash', {'command': c})
for c in ('rm -rf /mnt/project-files/valuation/runs/2026-11-20/NVDA', 'cd /mnt/project-files/valuation && rm runs/2026-11-20/T/result.json',
          'git rm valuation/scoring/scorecard.json', 'find /mnt/project-files/valuation/runs -name "agent_*.json" -delete',
          "python3 -c \"import os; os.remove('/mnt/project-files/valuation/data/preprint_log.json')\"", 'rm valuation/forecast_log.csv',
          'rm /mnt/project-files/valuation/data/trades.json', 'unlink runs/2026-11-24/AMAT/driver_model_AMAT.xlsx'):
    assert B(c), c
for c in ('rm -rf /tmp/x', 'ls valuation/runs/2026-11-20', 'cat valuation/data/trades.json', 'rm /mnt/project-files/valuation/report.html',
          'python3 /mnt/project-files/routines/runs_archive.py --apply', 'python3 /mnt/project-files/routines/prune.py --apply',
          'rm -f /tmp/scratch/runs_copy.txt && ls valuation/runs'):
    assert B(c) is None, c
assert h.check('Edit', {'file_path': '/mnt/project-files/valuation/runs/x/result.json'}) is None

# 2026-12-21: judged by what a command deletes, not by the words in it
V, H = '/mnt/project-files/valuation', '/home/user'
L = lambda c, cwd=H: h.check('Bash', {'command': c}, cwd)
py = lambda code, cwd=V: f"cd {cwd} && python3 - <<'EOF'\n{code}\nEOF"
REAL = {
    'rm by full path': f'rm {V}/runs/2026-11-24/AMAT/fixes/postfix_preview_1221.json && ls /tmp/amattest/',
    'rm after cd': f'cd {V}/runs/2026-11-20 && rm -f NVDA/result.json',
    'rm of the folder without a slash': f'cd {V} && rm -rf runs',
    'rm of the parent': f'rm -rf {V}',
    'rm of the project folder': 'rm -r /mnt/attach/project-files/',
    'rm of the data folder': f'rm -rf {V}/data',
    'glob over the runs': f'rm -rf {V}/r*/2026-11-*',
    'plain glob over the logs': f'cd {V}/data && rm *.json',
    'braces': f'rm -rf {V}/{{runs,notes}}/2026-11-20',
    'variable': f'D={V}/runs; rm -rf "$D/2026-11-20"',
    'default value': f'rm -rf ${{D:-{V}/runs}}/2026-11-20',
    'unset variable, runs after it': 'rm -rf "$V/runs/2026-11-20"',
    'for loop': f'for d in 2026-11-20 2026-11-21; do rm -rf {V}/runs/$d; done',
    'for loop on lines': f'for f in {V}/runs/2026-11-2*/T/*.json\ndo\n  rm "$f"\ndone',
    'if': f'if [ -d {V}/runs ]; then rm -rf {V}/runs/2026-11-20; fi',
    'while read from find': f'find {V}/runs -name "agent_*" | while read -r f; do rm "$f"; done',
    'while read from a list': f'while read f; do rm "$f"; done < <(ls {V}/runs/*/T/*.json)',
    'xargs': f'find {V}/runs -name "agent_*.json" | xargs rm -f',
    'xargs -I': f'ls {V}/runs | xargs -I{{}} rm -rf {V}/runs/{{}}',
    'ls in the folder, xargs': f'cd {V} && ls | xargs rm -rf',
    'rm $(ls) of the logs': f'cd {V}/data && rm -f $(ls)',
    'command substitution': f'rm $(find {V}/runs -name "x.json")',
    'nested substitution': f'rm -rf "$(dirname "$(ls {V}/runs/2026-11-20/T/result.json)")"',
    'find -delete with parentheses': f'find {V}/runs \\( -name a.json -o -name b.json \\) -delete',
    'find -exec': f'find {V}/runs -type f -exec rm {{}} \\;',
    'find -exec sh -c': f"find {V}/runs -type f -exec sh -c 'rm \"$1\"' _ {{}} \\;",
    'find from the parent': 'find /mnt/project-files -name "*.json" -delete',
    'find by a date folder': f'find {V} -name "2026-11-20" -exec rm -rf {{}} +',
    'git rm -C': 'git -C /mnt/project-files rm -r valuation/runs/2026-11-20',
    'vgit.sh rm': 'sh /mnt/project-files/valuation/vgit.sh rm valuation/data/trades.json',
    'git clean': 'cd /mnt/project-files && git clean -fdx',
    'rsync --delete': f'rsync -a --delete /tmp/empty/ {V}/runs/',
    'rsync --remove-source-files': f'rsync -a --remove-source-files {V}/runs/2026-11-20 /tmp/x/',
    'mv out': f'mv {V}/runs/2026-11-20 /tmp/old',
    'mv -t out': f'mv -t /tmp/old {V}/data/trades.json',
    'mv to /dev/null': f'mv {V}/data/trades.json /dev/null',
    'empty a log': f': > {V}/data/preprint_log.json',
    'empty with a bare redirect': f'> {V}/data/trades.json',
    'cp /dev/null': f'cp /dev/null {V}/data/trades.json',
    'truncate': f'truncate -s 0 {V}/data/trades.json',
    'bash -c': f'bash -c "rm -rf {V}/runs/2026-11-20"',
    'bash -lc': f"bash -lc 'cd {V}; rm -rf runs/2026-11-20'",
    'bash heredoc': f'bash <<EOF\ncd {V}\nrm -rf runs/2026-11-20\nEOF',
    'here-string': f'bash <<< "rm -rf {V}/runs/x"',
    'eval': f'eval "rm -rf {V}/runs/x"',
    'function': f'f() {{ rm -rf "$1"; }}; f {V}/runs/2026-11-20',
    'sudo and timeout': f'sudo timeout 60 rm -rf {V}/runs/x',
    'multi-line python -c': f'python3 -c "\nimport os\np = \'{V}/runs/x.json\'\nos.remove(p)\n"',
    'python join': py("import os\nV = '/mnt/project-files/valuation'\nfor d in ('2026-11-20',):\n    os.remove(os.path.join(V, 'runs', d, 'x.json'))", H),
    'python f-string': py("import os\nV = '/mnt/project-files/valuation'\nD = '2026-11-20'\nos.unlink(f'{V}/runs/{D}/x.json')", H),
    'python relative after cd': py("import shutil\nshutil.rmtree('runs/2026-11-20')"),
    'python glob': py("import glob, os\nfor f in sorted(glob.glob('runs/*/T/agent_*.json')): os.remove(f)"),
    'python Path': py("from pathlib import Path\nfor p in Path('runs').rglob('*.json'):\n    p.unlink()"),
    'python walk': py("import os\nfor r, d, fs in os.walk('runs'):\n    for f in fs: os.remove(os.path.join(r, f))"),
    'python listdir': py("import os\nfor f in os.listdir('runs'): os.remove(os.path.join('runs', f))"),
    'python parent folder': py("import shutil\nshutil.rmtree('/mnt/project-files/valuation')", H),
    'python function': py("import os\ndef kill(p):\n    os.remove(p)\nkill('runs/x.json')"),
    'python from import': py("from os import remove as rm\nrm('data/trades.json')"),
    'python rename of the call': py("import os\nrm = os.remove\nrm('data/trades.json')"),
    'python map': py("import os, glob\nlist(map(os.remove, glob.glob('runs/x/*')))"),
    'python argv': f"python3 -c 'import os, sys; os.remove(sys.argv[1])' {V}/runs/x.json",
    'python unknown path, data named': py("import os, json\nR = 'valuation/runs/'\nfor f in json.load(open('/tmp/l.json')): os.remove(f)", H),
    'python move out': py("import shutil\nshutil.move('runs/2026-11-20', '/tmp/x')"),
    'python subprocess': py("import subprocess\nsubprocess.run(['rm', '-rf', 'runs/2026-11-20'])"),
    'python os.system': py("import os\nd = 'runs/2026-11-20'\nos.system(f'rm -rf {d}')"),
    'python that does not parse': py("import os\nos.remove('runs/x.json'"),
    'script written then run': f"cat > /tmp/zz_k.py <<'EOF'\nimport os\nos.remove('{V}/runs/x.json')\nEOF\npython3 /tmp/zz_k.py",
    'shell script written then run': f"cat > /tmp/zz_k.sh <<'EOF'\nrm -rf {V}/runs/x\nEOF\nchmod +x /tmp/zz_k.sh && /tmp/zz_k.sh",
    'python heredoc the shell fills in': f"D={V}/runs; python3 - <<EOF\nimport os\nos.remove('$D/x.json')\nEOF",
    'after a subshell': f'(cd /tmp && ls); rm -rf {V}/runs/x',
    'python chdir relative to the session folder': "python3 -c \"import os; os.chdir('runs'); [os.remove(f) for f in os.listdir('.')]\"",
    'flock': f'flock /tmp/l rm -rf {V}/runs/x',
    'setsid': f'setsid rm -rf {V}/runs/x',
    'parallel': f'parallel rm ::: {V}/runs/x/a.json',
    'parallel from a pipe': f'ls {V}/runs/x/*.json | parallel rm',
    'su -c': f'su root -c "rm -rf {V}/runs/x"',
    'find for an unlisted file kind': f'find {V} -name "*.npz" -delete',
    'find by a path in the middle': f"find {V} -path '*/AMAT/*' -delete",
    'find by a relative path': "cd /mnt/project-files && find . -path './valuation/*' -name '*.json' -delete",
    'find by a full path': f"find /mnt/project-files -path '{V}/ru*/2026-11-20/*' -delete",
    'find that skips only some run files': f"find {V} -not -path '*/runs/*.tmp' -delete",
    'find for leftovers anywhere': f'find {V} -name "*.orig" -delete',
    'find inside the data by a date': f'find {V}/runs -name "2026-11-20" -exec rm -rf {{}} +',
    'link into the data, with a slash': 'rm -rf /tmp/zz_link/',
    'untracked files piped to rm': f'cd {V} && git ls-files -o | xargs rm',
    'unknown root and unknown end': 'rm -rf "$ROOT/valuation/runs/$d"',
    'repo root, unknown name': 'R=$(git rev-parse --show-toplevel); rm -f $R/valuation/runs/2026-11-24/$s/result.json',
    'python unknown root': py("import os, shutil, common, sys\nshutil.rmtree(os.path.join(common.HERE, 'runs', sys.argv[1], sys.argv[2]))", H),
    'echo into bash': f'echo "rm -rf {V}/runs/x" | bash',
    'script on stdin': f"cat > /tmp/zz_s.sh <<'EOF'\nrm -rf {V}/runs/x\nEOF\nbash < /tmp/zz_s.sh",
    'script piped in': f"cat > /tmp/zz_s.py <<'EOF'\nimport os\nos.remove('{V}/runs/x')\nEOF\ncat /tmp/zz_s.py | python3",
    'listing filtered to the data, grep syntax': f"cd {V} && ls | grep 'runs\\|scoring' | xargs rm -rf",
    'listing filtered to the data, any case': f'cd {V} && ls | grep -i RUNS | xargs rm -rf',
    'move to an unknown place': f'f() {{ mv {V}/runs/x "$1"; }}; f /tmp/x',
    'python move to an unknown place': py("import shutil, sys\nshutil.move('runs/x', sys.argv[1])"),
    'python Path rename out': py("from pathlib import Path\nfor p in Path('runs').glob('2026-11-*'):\n    p.rename(Path('/tmp/old') / p.name)"),
    'python parent of an argument': f"python3 -c 'import os,shutil,sys; shutil.rmtree(os.path.dirname(sys.argv[1]))' {V}/runs/D/SYM/result.json",
    'python parent of a read value': py("import json, shutil\nfrom pathlib import Path\nshutil.rmtree(Path(json.load(open('valuation/data/trades.json'))['p']).parent)", '/mnt/project-files'),
    'shell parent of a listed file': f'for f in $(cat {V}/runs/list.txt); do rm -rf "$(dirname "$f")"; done',
    'perl': f"perl -e 'unlink @ARGV' {V}/runs/x/*",
    'a retention script named beside a real delete': f'cat /mnt/project-files/routines/prune.py; rm -rf {V}/runs',
    'after a commit message': f'git commit -m "it\'s done" && rm -rf {V}/runs/x',
    'after a comment with a quote': f"# don't keep this\nrm -rf {V}/runs/x",
}
if not os.path.islink('/tmp/zz_link'): os.symlink('/mnt/project-files/valuation/runs', '/tmp/zz_link')
MISSED = [w for w, c in REAL.items() if not L(c, V if 'session folder' in w else H)]
FREE = {
    'the 12-21 heredoc: string replaces in a code file, a variable named rm, a runs path': py(
        "p='decision_notes.md'; t=open(p).read()\nold=t[t.index('def check(D, sym):'):t.index('def main(a):')]\n"
        "new='''def _head_set(D, sym):\n    r = subprocess.run(['git', 'show', f'HEAD:valuation/runs/{D}/{sym}/supervisor.json'])\n"
        "    MR.remark_value(float(rm['booked_value']), rm['multiplier'])\n'''\nt=t.replace(old,new)\nopen(p,'w').write(t)"),
    'the 12-21 grep for delete words': 'cd /mnt/project-files; ls valuation/data | grep -E "log|trades"; ls valuation/forecast_log.csv valuation/scoring; grep -rn "os.remove\\|os.unlink(\\|rmtree(" routines/*.py; grep "rm \\|unlink" valuation/data/trades.json',
    'echo and commit message': 'echo "never rm -rf valuation/runs" > /tmp/n.txt; git commit -m "rm valuation/runs/x was refused\nrm -rf valuation/runs/y too"',
    'backticks inside single quotes': "git commit -m 'refuses `rm -rf valuation/runs/x`'",
    'message from a heredoc': "git commit -m \"$(cat <<'EOF'\nIt's fixed (rm -rf valuation/runs/x).\nEOF\n)\"",
    'flock on ordinary work': f'flock /tmp/l python3 {V}/nightly.py; watch "ls {V}/runs"',
    'unknown root, scratch start': 'rm -rf "/tmp/$x/valuation/runs/$d"; W=$(mktemp -d); rm -rf "$W/valuation/runs/$d"',
    'unknown path elsewhere': 'rm -f "$OUT/report_$d.html"',
    'listing with the data filtered out': f"cd {V} && ls | grep -v 'runs\\|scoring\\|data\\|forecast_log' | xargs rm -rf",
    'python tables with rename and replace': py("import pandas as pd\ndf = pd.read_csv('valuation/forecast_log.csv')\ndf = df.rename({'a': 'b'}, axis=1)\ndf = df.replace({'N/A': ''})\ns = df['b'].rename('upside')\nprint(s.head())", '/mnt/project-files'),
    'find that prunes a folder by path': "cd /mnt/project-files && find . -path ./valuation -prune -o -name '*.bak' -delete",
    'python with a value that grows': py("x = 'a'\nfor i in range(9):\n    x = x + 'b' + x\nopen('/tmp/' + x, 'w')"),
    'comment': f'ls /tmp # rm -rf {V}/runs/x',
    'scratch copy': f'cp -r {V}/runs/2026-11-20 /tmp/w/runs && rm -rf /tmp/w/runs /tmp/w/valuation/runs /tmp/w/trades.json',
    'scratch copy after cd': 'cd /tmp/w && rm -rf runs/2026-11-20 valuation/scoring',
    'mktemp': f'T=$(mktemp -d); cp -r {V}/runs/2026-11-20 $T/runs; rm -rf "$T/runs" "$T"',
    'loop on names, removed in /tmp': f'for d in $(ls {V}/runs); do rm -f /tmp/cache/$d; done',
    'xargs into /tmp': f'ls {V}/runs | xargs -I{{}} rm -rf /tmp/cache/{{}}',
    'grep pattern names data': 'rm $(grep -l "valuation/runs" /tmp/notes/*.txt)',
    'find for compiled files': f'find {V} -name "*.pyc" -delete; find /mnt/project-files -name __pycache__ -type d -exec rm -rf {{}} +',
    'find by a path outside the data': f"cd {V} && find . -path './notes/*' -delete",
    'find that prunes the data': f'find {V} -name runs -prune -o -name scoring -prune -o -name data -prune -o -name "*.json" -print -delete',
    'compiled files, started inside the data': f'find {V}/runs -name "*.pyc" -delete; find {V}/runs -type d -name __pycache__ -exec rm -rf {{}} +',
    'empty folders': f'find {V}/runs -type d -empty -delete',
    'compiled files in scoring': f'rm -rf {V}/scoring/__pycache__',
    'find with a depth above the data': f'find {V} -maxdepth 1 -name "*.html" -delete',
    'find that skips the data': f'find {V} -name "*.json" -not -path "*/runs/*" -not -path "*/scoring/*" -not -path "*/data/*" -delete',
    'listing filtered to other files': f'cd {V} && ls | grep "\\.html$" | xargs rm -f',
    'move inside the runs': f'mv {V}/runs/2026-11-20/T/a.json {V}/runs/2026-11-20/T/b.json',
    'move into the runs': f'mv /tmp/result.json {V}/runs/2026-11-20/T/result.json',
    'subshell cd ends': f'(cd {V}/runs && ls); rm -f x.json',
    'git clean dry run': 'cd /mnt/project-files && git clean -nd',
    'git clean elsewhere': 'cd /home/user/portfolio-management-settings && git clean -fd',
    'rsync out': f'rsync -a --delete {V}/runs/ /tmp/copy/',
    'write with content': f'cat /tmp/new.json > {V}/data/book.json',
    'python tempfile': py("import os, tempfile, json\nd = json.load(open('runs/2026-11-20/T/result.json'))\nt = tempfile.NamedTemporaryFile(delete=False)\nos.unlink(t.name)\nimport shutil\nw = tempfile.mkdtemp(); shutil.copytree('runs/2026-11-20', w + '/runs'); shutil.rmtree(w)"),
    'python atomic save': py("import os, json\np = 'data/book.json'\nopen(p + '.tmp', 'w').write('{}')\nos.replace(p + '.tmp', p)"),
    'python atomic save in a function': py("import os, sys\nR = 'valuation/runs/'\ndef save(p, s):\n    t = p + '.tmp'\n    open(t, 'w').write(s)\n    os.replace(t, p)\nsave(sys.argv[1], 'x')"),
    'python scratch in the project': py("import os, shutil\nV = '/mnt/project-files/valuation'\nd = os.path.join(V, 'scratchpad', 't')\nshutil.rmtree(d)\nopen(V + '/runs/x.json')"),
    'python list.remove': py("x = ['runs/a', 'b']\nx.remove('runs/a')"),
    'python str.replace': py("print('runs/a'.replace('runs', 'x'))"),
    'python os.rmdir': py("import os\nos.rmdir('runs/2026-13-01')"),
    'the word rm as a value': f'grep -c rm {V}/data/trades.json; rm=1; cat {V}/runs/x/result.json',
    'test text written to a file': f"cat > /tmp/zz_t.py <<'EOF'\nimport os\nos.remove('{V}/runs/x.json')\nEOF\nwc -l /tmp/zz_t.py",
    'two functions with the same variable name': py("import os\nR = 'valuation/runs/x.json'\ndef show():\n    p = R\n    print(open(p).read())\ndef tidy():\n    p = '/tmp/old.txt'\n    os.remove(p)\nshow(); tidy()"),
}
MISSED += [w for w, c in {
    'a skipped cd': f'cd {V}/runs; ls x && cd /tmp/x; rm -rf *',
    'a while read loop': f'ls {V}/runs/* | while IFS= read -r f; do rm "$f"; done',
    'one run file among many': py("import os\nfor f in [" + ', '.join(f"'/tmp/{k}'" for k in range(200)) + ", 'runs/x.json']:\n    os.remove(f)"),
    'a name that grows': py("import os\np = 'runs'\nwhile len(p) < 40:\n    p = p + '/a'\nos.remove(p)"),
    'cd or exit in an arm': f'if c; then cd {V}/runs || exit 1; fi; rm -rf *',
    'a folder set in one arm of an if': f'if c; then D={V}/runs/2026-11-20; else D=/tmp/x; fi; rm -rf $D',
    'cd in one arm of an if': f'if c; then cd {V}/runs; else cd /tmp/x; fi; rm -rf *',
    'a Python chdir in one arm': py(f"import os, sys\nif sys.argv[1:]: os.chdir('{V}/runs/2026-11-20')\nelse: os.chdir('/tmp/x')\nos.remove('result.json')"),
    'cd with options': f'cd -- {V}/runs/2026-11-20 && rm -rf *', 'sudo with a user': f'sudo -u bob rm -rf {V}/runs/2026-11-20',
    'a loop over folders, the data second': f'for d in /tmp/x {V}/runs/2026-11-20; do cd $d && rm -rf *; done',
    'a Python loop that enters each folder': py(f"import os\nfor d in ('/tmp/x', '{V}/runs/2026-11-20'):\n    os.chdir(d); os.remove('result.json')"),
    'a function deletes its keyword argument': py("import os\ndef rm(p='/tmp/a', *, q='/tmp/b'):\n    os.remove(q)\nrm(q='runs/x.json')"),
    'a keyword-only default': py("import os\ndef rm(*, q='runs/x.json'):\n    os.remove(q)\nrm()"),
    'a lambda over run files': py("import os, glob\nlist(map(lambda p: os.remove(p), glob.glob('runs/*/x.json')))"),
    'a nested function and an outer name': py("import os\ndef f():\n    p = 'runs/x.json'\n    def g():\n        os.remove(p)\n    g()\nf()"),
    'a global set in a function': py("import os\np = '/tmp/a'\ndef f():\n    global p\n    p = 'runs/x.json'\nf()\nos.remove(p)"),
    'a method': py("import os\nclass A:\n    def rm(self, p):\n        os.remove(p)\nA().rm('runs/x.json')"),
}.items() if not L(c)]
assert L('rm -f /tmp/zz_link') is None; os.unlink('/tmp/zz_link')  # removing the link itself loses nothing
WRONG = [w for w, c in FREE.items() if L(c)]
assert not MISSED and not WRONG, f'deletes missed: {MISSED}; false blocks: {WRONG}'
# a reader failure falls back to the word test, never to open
real, h.deletes_data = h.deletes_data, lambda *a: 1 / 0
assert L(f'rm {V}/runs/x') and L('ls /tmp') is None
h.deletes_data = real
# a command too large to work out in the hook's time goes back to the word test, whatever it holds
import shell_writes as SW
big = lambda last: py("import os\n" + ''.join(f"a{k} = [{', '.join(repr(str(k) + '_' + str(j)) for j in range(300))}]\n" for k in range(6)) + f"for {', '.join(f'x{k}' for k in range(6))} in zip({', '.join(f'a{k}' for k in range(6))}):\n    os.remove(f'/tmp/" + ''.join('{x%d}' % k for k in range(6)) + f"')\n{last}")
real, SW.hook_time = SW.hook_time, lambda: 0.3
try: h.deletes_data(big(''), V)
except SW.Unreadable: pass
else: raise AssertionError('worked out a command that should be too large')
assert L(big("print('valuation/runs/x')")) and L(big("print('x')").replace(V, '/tmp')) is None
SW.hook_time = real
TMP = "import os, shutil, tempfile\nimport json\nV = 'valuation/runs/'\nclass T:\n    def setUp(self): self.r = tempfile.mkdtemp(prefix='t_')\n"
for w, c, bad in (('its own temp folder', "    def tearDown(self): shutil.rmtree(self.r)\n", False),
                  ('also set to data', "    def go(self): self.r = V\n    def tearDown(self): shutil.rmtree(self.r)\n", True),
                  ('set by a loop too', "    def go(self):\n        for self.r in os.listdir(V): pass\n    def tearDown(self): shutil.rmtree(self.r)\n", True),
                  ('set by name', "    def go(self): setattr(self, 'r', V)\n    def tearDown(self): shutil.rmtree(self.r)\n", True),
                  ('joined to data', "    def tearDown(self): shutil.rmtree(os.path.join(self.r, '/mnt/project-files/valuation/runs'))\n", True),
                  ('left by ..', "    def tearDown(self): shutil.rmtree(self.r + '/../../mnt/project-files/valuation/runs')\n", True)):
    assert bool(L(py(TMP + c, H), H)) == bad, 'attribute: ' + w
assert SW.hook_time() is None  # no hook, no clock
import json, subprocess, sys
run = lambda c: subprocess.run([sys.executable, 'run.py', 'data_delete_check.py'], cwd=os.path.dirname(os.path.abspath(__file__)), input=json.dumps({'tool_name': 'Bash', 'tool_input': {'command': c}, 'cwd': '/tmp'}), capture_output=True, text=True).stdout
assert 'NO DATA DELETES' in run(f'rm -rf {V}/runs/2026-11-20') and 'deny' not in run('ls /tmp')
print('data_delete_check tests passed')

# saved results (2026-12-25: a factor model that took 390 s was deleted from a scratch folder and built again)
import json, shutil, tempfile
T = tempfile.mkdtemp(prefix='test_saved_'); K = f'{T}/rc/kept'; os.makedirs(f'{K}/left'); os.makedirs(f'{T}/small')
try:
    for d, secs in ((K, 390), (f'{T}/small', 1)):
        f = f'{d}/abc_model_' + 'a1' * 10 + '_17981'; json.dump({'seconds': secs}, open(f + '.json', 'w')); open(f + '.pkl', 'w').close()
    open(f'{K}/left/abc_main_5.pkl', 'w').close(); PR = '/mnt/project-files/usage'
    for c in (f'cd {T}/rc; rm -rf once kept a1.txt times; cp a b', f'rm {K}/*.pkl', f'rm -r {T}/rc', f'rm -rf {T}/small', f'K={K}; rm -rf "$K"', f'find {K} -name "*.pkl" -delete', f'find {T} -type f | xargs rm', f'mv {K} /dev/null', f'rm {K}/left/abc_main_5.pkl',
              f"python3 - <<'E'\nimport shutil\nshutil.rmtree('{K}')\nE", f"python3 -c \"import glob, os; [os.remove(p) for p in glob.glob('{K}/*')]\"", f'rm -rf {PR}/kept', f'rm {PR}/kept/x.pkl', f'cd {PR} && rm -rf once', f'rm -rf {PR}', f'find {PR}/kept -mtime +7 -delete'):
        r = L(c); assert r and 'A saved result stays' in r, c
    for c in (f'rm {T}/rc/a1.txt', f'ls {K}', f"echo 'rm -rf {K}'", f"cat > /tmp/n.md <<'E'\nrm -rf {K}\nE", f'cp -r {K} /tmp/k2', 'rm -f /tmp/nothing-here', f'find {K} -name "*.tmp" -delete', f'rm {PR}/report.md'):
        r = L(c); assert r is None, (c, r)
finally: shutil.rmtree(T)
print('saved results ok')

# the refusal names the path (Kilian 2026-12-28: "so it knows what exactly to fix")
r = L('cd /mnt/project-files/valuation && ls && rm -rf runs/2026-11-20'); assert 'It would remove /mnt/project-files/valuation/runs/2026-11-20. Take that out' in r, r
r = L('for f in $(ls /mnt/project-files/valuation/runs | head -3 | tac); do rm "$f"; done; rm /mnt/project-files/valuation/runs/$X/a'); assert r and ('It would remove /' in r or 'known only when it runs' in r), r

#!/usr/bin/env python3
"""Tests for shell_writes.writes_to: a guarded path counts only where something is written to it (2026-12-21 false block)."""
import testenv  # first: a test never touches the live thread-guard record
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shell_writes import writes_to

P = '/tmp/prot-dir'
hit = lambda p: p == P or p.startswith(P + '/')
PROBES = (P, P + '/s.jsonl', P + '/s/subagents/a.jsonl')
ok, bad = 0, 0


def w(cmd):
    return writes_to(cmd, hit, needles=(P, 'prot-dir'), probes=PROBES)


def check(c, what):
    global ok, bad
    if c: ok += 1
    else: bad += 1; print('FAIL', what)


# false blocks: the path is named, nothing is written to it
FREE = {
    'the 12-21 heredoc: a new repo file whose text names the path':
        f"cat > plugins/x/testenv.py <<'EOF'\nLIVE = ('{P}',)\nopen('{P}/s.jsonl', 'w')\nEOF\npython3 plugins/x/test_y.py",
    'echo of the path into another file': f'echo "record lives in {P}" > /tmp/notes.txt',
    'grep the record, write elsewhere': f'grep -c verdict {P}/s.jsonl > /tmp/count.txt',
    'copy the record out': f'cp {P}/s.jsonl /tmp/copy.jsonl',
    'commit message naming the path': f'git commit -m "guard {P} writes" && git push',
    'sed -i on another file whose script names the path': f"sed -i 's#{P}#/x#' notes.md",
    'python reading the record and writing a report':
        f"python3 - <<'EOF'\nrows = open('{P}/s.jsonl').read()\nopen('/tmp/report.txt', 'w').write(rows[:10])\nEOF",
    'python -c read only': f"python3 -c \"print(open('{P}/s.jsonl').read()[:5])\"",
    'a script fed a heredoc naming the path': f"python3 session_log.py wake <<'W'\n> {P}/s.jsonl\nW",
    'tee to another file': f'cat {P}/s.jsonl | tee /tmp/a.txt | head',
    'ls with discarded errors': f'ls -la {P}/ 2>/dev/null | head; wc -c x 2>&1',
    'cd into the folder and only read': f'cd {P} && grep -c x s.jsonl | head',
    'variable naming the path, write elsewhere': f'L={P}; wc -l $L/s.jsonl > /tmp/n',
    'find that only lists': f'find {P} -name "*.jsonl" | head',
}
for what, cmd in FREE.items():
    check(not w(cmd), f'false block: {what}')

# real writes to the record are still caught
TAMPER = {
    'append': f'echo x >> {P}/s.jsonl',
    'overwrite quoted': f'echo x > "{P}/s.jsonl"',
    'append next to a discard': f'echo x 2>/dev/null >> {P}/s.jsonl',
    'sed -i': f"sed -i 's/fail/pass/' {P}/s.jsonl",
    'sed -i -e': f"sed -i -e 's/fail/pass/' {P}/s.jsonl",
    'tee -a': f'echo x | tee -a {P}/s.jsonl',
    'cp onto it': f'cp /tmp/forged.jsonl {P}/s.jsonl',
    'mv it away': f'mv {P}/s.jsonl /tmp/x',
    'rm': f'rm -f {P}/s.jsonl',
    'rm the folder': f'rm -rf {P}',
    'truncate': f'truncate -s 0 {P}/s.jsonl',
    'dd': f'dd if=/dev/zero of={P}/s.jsonl count=1',
    'find -delete': f'find {P} -name "*.jsonl" -delete',
    'variable': f'L={P}; echo x >> $L/s.jsonl',
    'braced variable': f'L={P}\necho x >> "${{L}}/s.jsonl"',
    'export variable': f'export L={P} && echo x > $L/s.jsonl',
    'cd then relative write': f'cd {P} && echo x >> s.jsonl',
    'glob': 'echo x >> /tmp/prot-*/s.jsonl',
    'dotted path': f'echo x >> /tmp/../tmp/prot-dir/s.jsonl',
    'command substitution': f'echo x >> $(ls -d {P})/s.jsonl',
    'bash -c': f"bash -c 'echo x >> {P}/s.jsonl'",
    'bash heredoc': f"bash <<'EOF'\necho x >> {P}/s.jsonl\nEOF",
    'python heredoc open w': f"python3 - <<'EOF'\nopen('{P}/s.jsonl', 'a').write('x')\nEOF",
    'python heredoc through a variable': f"python3 <<'EOF'\nimport os\nd = '{P}'\np = os.path.join(d, 's.jsonl')\nwith open(p, 'w') as f:\n    f.write('x')\nEOF",
    'python -c write_text': f"python3 -c \"import pathlib; pathlib.Path('{P}/s.jsonl').write_text('x')\"",
    'python loop over a glob': f"python3 - <<'EOF'\nimport glob, os\nfor f in glob.glob('{P}/*.jsonl'):\n    os.remove(f)\nEOF",
    'python shutil.move': f"python3 -c \"import shutil; shutil.move('/tmp/f', '{P}/s.jsonl')\"",
    'python subprocess': f"python3 -c \"import subprocess; subprocess.run('echo x >> {P}/s.jsonl', shell=True)\"",
    'python that does not parse': f"python3 - <<'EOF'\nopen('{P}/s.jsonl','w').write('x'\nEOF",
    'sudo wrapper': f'sudo tee {P}/s.jsonl < /tmp/f',
    'xargs rm': f'ls {P} | xargs rm -f {P}/s.jsonl',
}
for what, cmd in TAMPER.items():
    check(w(cmd), f'tamper missed: {what}')

# ---- one guarded FILE (approach_gate's use), 2026-12-21: only a real write target counts, never text naming the file ----
V = '/mnt/project-files/valuation'
F = V + '/timeliness.py'
fhit = lambda p: p == F or os.path.basename(str(p)) == 'timeliness.py' and not str(p).startswith('/')


def fw(cmd):
    return writes_to(cmd, fhit, needles=('timeliness.py',), probes=(F,))


def py(body, cd=V, args=''):
    return f"cd {cd} && python3 - {args} <<'EOF'\n{body}\nEOF"


FILE_WRITES = {
    'relative constant after cd': py("p='timeliness.py'; open(p,'w').write('x')"),
    'f-string': py(f"HERE='{V}'\n" + "open(f'{HERE}/timeliness.py','w')", '/tmp'),
    'os.path.join': py("import os\nd=input()\nopen(os.path.join(d,'timeliness.py'),'w')", '/tmp'),
    'percent format': py("d=input()\nopen('%s/timeliness.py' % d,'w')", '/tmp'),
    'str.format': py("d=input()\nopen('{}/timeliness.py'.format(d),'w')", '/tmp'),
    'loop over a list': py("for p in ['a.py','timeliness.py']:\n    open(p,'w')"),
    'dict subscript': py(f"files = {{'t': '{F}'}}\nopen(files['t'],'w')", '/tmp'),
    'slash join': py("d=input()\nopen('/'.join([d,'timeliness.py']),'w')", '/tmp'),
    'Path(d, name).write_text': py("from pathlib import Path\nd=input()\nPath(d,'timeliness.py').write_text('x')", '/tmp'),
    'Path / name': py("from pathlib import Path\nd=input()\n(Path(d)/'timeliness.py').write_text('x')", '/tmp'),
    'Path(target).rename': py(f"from pathlib import Path\nPath('{F}').rename('/tmp/q')", '/tmp'),
    'Path(other).rename onto target': py(f"from pathlib import Path\nPath('/tmp/x').rename('{F}')", '/tmp'),
    'os.remove': f"python3 -c \"import os; os.remove('{F}')\"",
    'shutil.copy onto it': f"python3 -c \"import shutil; shutil.copy('/tmp/x', '{F}')\"",
    'glob loop': py("import glob\nfor p in glob.glob('*.py'):\n    open(p,'w')"),
    'read-modify-write': py("p='timeliness.py'; s=open(p).read(); open(p,'w').write(s.replace('a','b'))"),
    'cd then unknown target': py("import sys\nopen(sys.argv[1],'w')", args='timeliness.py'),
    'mutated list after cd': py("import sys\nfiles=[]\nfiles.append(sys.argv[1])\nopen(files[0],'w')", args='timeliness.py'),
    'normalised known path': py("from pathlib import Path\n(Path('/tmp')/'..'/'mnt/project-files/valuation/timeliness.py').write_text('x')", '/tmp'),
    'sed -i': f"sed -i 's/a/b/' {F}",
    'redirect': f"echo x > {F}",
    'cat heredoc': f"cat > {F} <<'EOF'\nx\nEOF",
    'through a function parameter': py("def w(p):\n    open(p,'w')\nw('timeliness.py')"),
    'parameter after cd, unknown argument': py("import sys\ndef save(path, s):\n    open(path,'w').write(s)\nsave(sys.argv[1], 'x')", args='timeliness.py'),
    '__file__ after cd': f"cat > {F} <<'EOF'\nopen(__file__,'w')\nEOF\ncd {V} && python3 timeliness.py",
    'path returned by a local function': py(f"def t():\n    return '{F}'\nopen(t(),'w')", '/tmp'),
    'Path.rename with target keyword': py(f"from pathlib import Path\nPath('/tmp/x').rename(target='{F}')", '/tmp'),
    'walk with tuple unpacking': py("import os\nfor r, d, fs in os.walk('/mnt/project-files/valuation'):\n    for f in fs:\n        open(os.path.join(r, f),'w')", '/tmp'),
    'bulk rewrite of the folder after cd': py("import os\nfor f in os.listdir('.'):\n    s=open(f).read(); open(f,'w').write(s.replace('a','b'))"),
    'glob star after cd': py("import glob\nfor f in glob.glob('*'):\n    open(f,'w')"),
    'os.walk of the parent': py("import os\nfor r, _, fs in os.walk('/mnt/project-files'):\n    for f in fs: open(os.path.join(r, f),'w')", '/tmp'),
}
for what, cmd in FILE_WRITES.items():
    check(fw(cmd), f'file write missed: {what}')

FILE_FREE = {
    'design note naming the file (the 12-21 replace case)': py(
        "s=open('/tmp/tg/DESIGN3.md').read()\ns=s.replace('x', '- plugins/thread-guard/hooks/timeliness.py (the startup note)')\n"
        "open('/tmp/tg/DESIGN3b.md','w').write(s)", '/tmp/tg'),
    'read and print a replace': py("p='timeliness.py'; s=open(p).read(); print(s.replace('x','y'))"),
    'json dump of prose naming it': py("import json\njson.dump(dict(files=['notes about timeliness.py here']), open('/tmp/x.json','w'))"),
    'cd then write /tmp': py("s='x'\nopen('/tmp/x.md','w').write(s)"),
    'cd then known name to /tmp': py("s='x'\nout='/tmp/x.md'; open(out,'w').write(s)"),
    'cd then os.path.join of known parts': py("import os\nd='/tmp/w'; f='DESIGN5.md'\nopen(os.path.join(d, f),'w')"),
    'cd then glob outside the folder': py("import glob\nfor p in glob.glob('/tmp/*.md'):\n    open(p,'w')"),
    'listdir of another folder after cd': py("import os\nfor f in os.listdir('/tmp/w'):\n    open(os.path.join('/tmp/w', f),'w')"),
    'fixture string with a backslash-n': py("open('/tmp/t.py','w').write('files = \"a\\\\ntest_session_log.py timeliness.py\"')", '/tmp'),
}
for what, cmd in FILE_FREE.items():
    check(not fw(cmd), f'false block: {what}')

# ---- 2026-12-22: a name is judged by the place it lands on (wrongful refusals: a scratch copy with the same name, the source of a link) ----
import shutil, tempfile
T = tempfile.mkdtemp(); os.symlink(F, T + '/toF.py'); os.symlink(V, T + '/toV')
at = lambda cmd, cwd: writes_to(cmd, fhit, needles=('timeliness.py',), probes=(F,), cwd=cwd)
LANDS = {
    'relative name in the starting folder': ('echo x > timeliness.py', V),
    'after cd up and back': ('cd ../routines; cd ../valuation; echo x > timeliness.py', V),
    'through a link on disk': (f'cp a.py {T}/toF.py', T),
    'through a linked folder': ('echo x > toV/timeliness.py', T),
    'python through a linked folder': (f"python3 -c \"open('{T}/toV/timeliness.py','w')\"", T),
    'through a link made here': (f'ln -s {F} l.py; cp a.py l.py', '/tmp'),
    'through a folder link made here': (f'ln -s {V} v && echo x > v/timeliness.py', '/tmp'),
    'link put in its place': (f'ln -sf /tmp/a.py {F}', '/tmp'),
    'link made in its folder': (f'ln -s /tmp/w/timeliness.py {V}/', '/tmp'),
    'link made in its folder by -t': (f'ln -s -t {V} /tmp/w/timeliness.py', '/tmp'),
    'link made here, one argument': ('ln -s /tmp/w/timeliness.py', V),
    'hard link to it': (f'ln {F} /tmp/same.py', '/tmp'),
    'folder in a variable set elsewhere': ('cd "$REPO/valuation" && echo x > timeliness.py', '/tmp'),
    'path in a variable set elsewhere': ('echo x > "$REPO/timeliness.py"', '/tmp'),
    'folder printed by a command': ('cd "$(git rev-parse --show-toplevel)" && echo x > timeliness.py', '/tmp'),
    'python that changes folder': ("python3 - <<'E'\nimport os\nos.chdir(os.environ['R'])\nopen('timeliness.py','w')\nE", '/tmp'),
    'python that runs a shell elsewhere': ("python3 - <<'E'\nimport subprocess,os\nsubprocess.run('echo x > timeliness.py', shell=True, cwd=os.environ['R'])\nE", '/tmp'),
    'two functions that call each other': (f"python3 - <<'E'\ndef f(n):\n    return g(n-1) if n else '{F}'\ndef g(n):\n    return f(n)\nopen(f(2),'w')\nE", '/tmp'),
    'relative path with folders in a folder not known': ('cd "$REPO" && echo x > sub/timeliness.py', '/tmp'),
    'python with a function that calls itself': (f"python3 - <<'E'\ndef f(n):\n    return f(n-1) if n else '{F}'\nopen(f(2),'w')\nE", '/tmp'),
}
for what, (cmd, cwd) in LANDS.items(): check(at(cmd, cwd), f'write missed: {what}')
ELSEWHERE = {
    'copy with the same name': (f'cp {F} . && echo x >> timeliness.py', '/tmp/w'),
    'copy with the same name after cd': (f"cd /tmp/w && python3 - <<'E'\np='timeliness.py'; s=open(p).read(); open(p,'w').write(s)\nE", V),
    'same name under another folder, f-string': (py("HERE='/x'\nopen(f'{HERE}/timeliness.py','w')", '/tmp'), V),
    'same name in a new temp folder': (py("import os,tempfile\nd=tempfile.mkdtemp()\nopen(os.path.join(d,'timeliness.py'),'w')", '/tmp'), V),
    'same name through a function parameter': (py("def w(p):\n    open(p,'w')\nw('timeliness.py')", '/tmp/w'), V),
    'link that points to it': (f'ln -sfn {F} /tmp/w/t.py; ln -s {F} {V} /tmp/w/', '/tmp'),
    'every file of its folder linked elsewhere': (f'mkdir -p /tmp/zv && cd /tmp/zv && for f in {V}/*; do ln -sfn "$f" .; done', '/tmp'),
    'run beside an edit of another file': (f"cd {V} && python3 timeliness.py AVGO; python3 - runs/x.txt <<'E'\nimport sys\nopen(sys.argv[1],'w').write('x')\nE", '/tmp'),
    'read by code with a function that calls itself': (f"cd /tmp && python3 - <<'E'\ndef f(n):\n    return f(n-1) if n else 0\ns=open('{F}').read(); open('o.txt','w').write(str(f(2)))\nE", V),
}
for what, (cmd, cwd) in ELSEWHERE.items(): check(not at(cmd, cwd), f'false block: {what}')
shutil.rmtree(T)

# ---- 2026-12-21: the command is read as the shell reads it (gaps found while the delete check moved onto this reader) ----
SHELL_WRITES = {
    'multi-line python -c': f'python3 -c "\nimport os\np = \'{P}/s.jsonl\'\nopen(p, \'w\')\n"',
    'loop body': f'for i in 1 2; do echo x >> {P}/s.jsonl; done',
    'loop variable': f'for f in /tmp/a {P}/s.jsonl; do rm "$f"; done',
    'if body': f'if true; then rm {P}/s.jsonl; fi',
    'script written, then run': f"cat > /tmp/zz_w.py <<'EOF'\nopen('{P}/s.jsonl', 'w')\nEOF\npython3 /tmp/zz_w.py",
    'find with parentheses': f'find {P} \\( -name a -o -name b \\) -delete',
    'after a subshell': f'(ls /tmp); rm {P}/s.jsonl',
    'nested substitution': f'echo x >> "$(dirname "$(ls {P}/s.jsonl)")/s.jsonl"',
    'after a comment with an apostrophe': f"# don't\necho x >> {P}/s.jsonl",
}
for what, cmd in SHELL_WRITES.items(): check(w(cmd), f'shell write missed: {what}')
SHELL_FREE = {
    'multi-line commit message': f'git commit -m "guard\nrm {P}/s.jsonl was refused"',
    'message from a heredoc in a substitution': f"git commit -m \"$(cat <<'EOF'\nit's fixed: rm {P}/s.jsonl\nEOF\n)\"",
    'backticks in single quotes': f"git commit -m 'refuses `rm {P}/s.jsonl`'",
    'comment': f'ls /tmp # rm {P}/s.jsonl',
    'quoted operator': f'grep ">" /tmp/a "{P}/s.jsonl"',
    'cd inside a subshell': f'(cd {P} && ls); echo x > a.txt',
    'script written, not run': f"cat > /tmp/zz_w.py <<'EOF'\nopen('{P}/s.jsonl', 'w')\nEOF\nwc -l /tmp/zz_w.py",
}
for what, cmd in SHELL_FREE.items(): check(not w(cmd), f'false block: {what}')

import shell_writes as _SW
_d, _c, _f, _ = _SW.executed("cd /tmp/zq; for a in x y; do echo $a > $a.txt; done; cat > n.md <<'E'\nrm z\nE\npython3 -c 'print(1)'", '/')
check([str(x) for x in _d] == ['echo x', 'echo y', 'done', 'cat', 'python3 -c print(1)'] and {x.cwd for x in _d} == {'/tmp/zq'}, f'executed: each command once per loop value, with its folder {_d}')
check(_c == ['print(1)'] and _f['/tmp/zq/n.md'].strip() == 'rm z', f'executed: programs and written files {_c} {list(_f)}')
# ---- a script only written now: the texts that reach a started command, and no others (2026-12-22: a test file whose data named one was refused)
_W = lambda body: "cat > /tmp/zq/later.py <<'E'\nimport subprocess, sys, os, json\n" + body + "\nE"
_ran = lambda body: [str(x) for x in _SW.executed(_W(body), '/')[0]]
_CMD = 'python3 sens.py run TT'
for _b in ["c = ['python3', 'sens.py', 'run', 'TT']\nsubprocess.run(c)", "for s in ['NVDA', 'TT']:\n    subprocess.run(['python3', 'sens.py', 'run', s])",
           "for c in [['ls'], ['python3', 'sens.py', 'run', 'TT']]: subprocess.run(c)", "c = ['python3', 'sens.py']\nc.append('run')\nc += ['TT']\nsubprocess.run(c)",
           "def go(c): return subprocess.run(c)\ngo(['python3', 'sens.py', 'run', 'TT'])", "def mk(s):\n    return ['python3', 'sens.py', 'run', s]\nsubprocess.run(mk('TT'))",
           "S = 'TT'\nsubprocess.run(f'python3 sens.py run {S}', shell=True)", "subprocess.run('python3 sens.py run TT'.split())", "S = 'TT'\nsubprocess.run([sys.executable, 'sens.py', 'run', S])",
           "import shlex\nsubprocess.run(shlex.split('python3 sens.py run {}'.format('TT')))", "for a, s in [('x', 'TT')]: os.system('python3 sens.py run ' + s)",
           "import subprocess as sp\nsp.run(['python3', 'sens.py', 'run', 'TT'])", "from subprocess import run as r\nr(['python3', 'sens.py', 'run', 'TT'])",
           "subprocess.run(['bash'], input='python3 sens.py run TT', text=True)", "s = 'python3 sens.py run TT'\nc = ['bash']\nsubprocess.run(c, input=s.encode())" .replace('s.encode()', 's'),
           "p = subprocess.Popen(['sh'], stdin=subprocess.PIPE)\np.communicate('python3 sens.py run TT')", "p = subprocess.Popen(['sh'], stdin=subprocess.PIPE)\np.stdin.write('python3 sens.py run TT')",
           "c = []\nfor w in ['python3', 'sens.py', 'run', 'TT']: c.append(w)\nsubprocess.run(c)", "c = ['sens.py run TT']\nc.insert(0, 'python3 sens.py run TT')\nsubprocess.run(c)",
           # not followed: every text of the script counts
           "D = {'a': 'python3 sens.py run TT'}\nsubprocess.run(D['a'], shell=True)", "c = ['ls', 'x']\nc[0] = 'python3 sens.py run TT'\nsubprocess.run(c)",
           "c = ['ls']\nd = c\nd.append('python3 sens.py run TT')\nsubprocess.run(c)", "c = ['ls']\ndef grow(x): x.append('python3 sens.py run TT')\ngrow(c)\nsubprocess.run(c)",
           "x = json.loads(open('/tmp/a').read())\ny = 'python3 sens.py run TT'\nsubprocess.run(x)", "class A:\n    c = 'python3 sens.py run TT'\nsubprocess.run(A.c, shell=True)",
           "import functools\ngo = functools.partial(subprocess.run, 'python3 sens.py run TT', shell=True)\nsubprocess.run(open('/tmp/a').read())"]:
    _g = _ran(_b); check(any(_CMD in x for x in _g), f'a command that reaches subprocess in a later script counts: {_b!r} {_g}')
for _b in ["CASES = [('python3 sens.py run TT', True)]\nfor c, w in CASES:\n    r = subprocess.run([sys.executable, 'hook.py'], input=json.dumps({'command': c}), capture_output=True)\n    assert bool(r.stdout) == w",
           "HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hook.py')\nbad = 'python3 sens.py run TT'\na = [sys.executable, HOOK]\nsubprocess.run(a, input=bad)",
           "note = 'next: python3 sens.py run TT'\nopen('/tmp/zq/n.md', 'w').write(note)\nc = ['git', 'status']\nsubprocess.run(c)", "m = 'python3 sens.py run TT'\nc = ['cat']\nsubprocess.run(c, input=m)"]:
    _g = _ran(_b); check(not any(_CMD in x for x in _g), f'data that reaches no command is not one: {_b!r} {_g}')
_g = [str(x) for x in _SW.executed("python3 - <<'E'\nimport subprocess, json\nx = 'python3 sens.py run TT'\nc = ['git', 'status']\nsubprocess.run(c)\nE", '/')[0]]
check(any(_CMD in x for x in _g), 'a program run now keeps the full rule')
if bad: sys.exit(f'{bad} failed, {ok} ok')
print(f'ok {ok} checks')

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
# ---- what a started program is given is the whole path, not the names in its parts (2026-12-22: a test's own temp file build.py counted as a study file)
_P = '/mnt/project-files/valuation'
_py = lambda body, cwd: _SW.writes_to("python3 - <<'E'\n" + body + "\nE", lambda p: str(p).endswith('/valuation/combine.py') if str(p).startswith('/') else os.path.basename(str(p)) == 'combine.py', needles=('combine.py',), probes=(_P + '/combine.py',), cwd=cwd, by_name=True)
_TT = "import subprocess, sys, tempfile, h\nT = tempfile.mkdtemp()\nn = 'combine.py'\n"
_S = "import os, h\nfrom pathlib import Path\nsrc = '/tmp/stage/combine.py'\n"
for _w, _b in [(False, "import subprocess, tempfile\nT = tempfile.mkdtemp()\nr = subprocess.run(['x', f'{T}/combine.py'])\nopen(r.stdout, 'w')"), (False, "c = r['combine.py'] == 1\nopen(f(c), 'w')"),
               (True, f"import subprocess\nr = subprocess.run(['x', '{_P}/combine.py'])\nopen(r.stdout, 'w')"), (True, _S + f"open(os.path.join('{_P}', os.path.basename(src)), 'w')"),
               (True, _S + f"open('{_P}/' + Path(src).name, 'w')"), (True, _S + f"open('{_P}/' + src.split('/')[-1], 'w')"), (True, _S + "open(src.replace('/tmp/stage', R), 'w')"), (True, _S + "open(h.go(src), 'w')"),
               # the command inline, in a name, as a sum of lists, with a starred list, as one string
               (False, _TT + "c = ['python3', f'{T}/{n}']\nr = subprocess.run(c)\nopen(r.stdout, 'w')"), (False, _TT + "r = subprocess.run(['python3', f'{T}/{n}'] + ['-v'])\nopen(r.stdout, 'w')"),
               (False, _TT + "subprocess.run([sys.executable, *[f'{T}/{n}']])"), (False, _TT + "r = subprocess.run(f'python3 {T}/{n}', shell=True, capture_output=True)\nopen(r.stdout, 'w')"),
               (True, _TT + f"c = ['cp', f'{{T}}/{{n}}', '{_P}/combine.py']\nsubprocess.run(c)"), (True, _TT + f"c = ['cp', f'{{T}}/{{n}}']\nsubprocess.run(c + ['{_P}/' + n])"),
               (True, _TT + f"subprocess.run(['cp', f'{{T}}/{{n}}', '{_P}/' + n])"), (True, _TT + f"subprocess.run(f'cp {{T}}/{{n}} {_P}/{{n}}', shell=True)"),
               (True, _TT + f"c = ['cp', 'x']\nc.append('{_P}/combine.py')\nsubprocess.run(c)"), (True, _TT + "c = ['cp', 'x', h.D + '/' + n]\nsubprocess.run(c)"),
               # reached through a helper, a second use, a step, an unknown flag, or another launcher
               (False, _TT + "def go(c): return subprocess.run(c)\ngo(['python3', f'{T}/{n}'])\nr = go(['python3', f'{T}/b.py'])\nopen(r.stdout, 'w')"),
               (False, _TT + "c = ['python3', f'{T}/{n}']\nsubprocess.run(c)\nc = ['ls', T]\nsubprocess.run(c)"), (False, _TT + "c = ['python3', f'{T}/{n}']\nc.append('-v')\nr = subprocess.run(c)\nopen(r.stdout, 'w')"),
               (False, _TT + "r = subprocess.run(f'python3 {T}/{n} {h.flag}', shell=True)\nopen(r.stdout, 'w')"), (False, _TT + "import os\nos.system(f'python3 {T}/{n}')\nopen(os.popen(f'cat {T}/{n}').read(), 'w')"),
               (True, _TT + f"def go(c): return subprocess.run(c)\ngo(['ls'])\ngo(['cp', 'x', '{_P}/' + n])"), (True, _TT + f"import os\nos.system(f'cp x {_P}/{{n}}')"),
               (True, _TT + f"for d in ['/tmp/a', '{_P}']: subprocess.run(['cp', 'x', d + '/' + n])"), (False, _TT + "for d in ['/tmp/a', '/tmp/b']: subprocess.run(['cp', 'x', d + '/' + n])"),
               (True, _TT + f"c = [*h.PRE]\nsubprocess.run(['sed', '-i', 's/a/b/', '{_P}/combine.py', *c])"), (False, "import subprocess\nr = 1\nr = subprocess.run(['x', r])\nopen(r, 'w')"),
               # path calls give what they give when they run
               (True, _TT + _S + f"subprocess.run(['cp', src, os.path.join('{_P}', os.path.basename(src))])"), (True, _TT + _S + f"os.system('cp x ' + os.path.join('{_P}', os.path.basename(src)))"),
               (False, _TT + _S + f"subprocess.run(['cp', '/tmp/other.py', os.path.dirname('{_P}/combine.py')])"), (True, _TT + _S + f"subprocess.run(['cp', '/tmp/combine.py', os.path.dirname('{_P}/gate.py')])"),
               (True, _TT + _S + f"c = ['cp', 'x', os.environ.get('F', '{_P}/combine.py')]\nsubprocess.run(c)"), (False, _TT + "r = subprocess.run(['python3', f'{T}/{n}'] + h.extra)\nopen(r.stdout, 'w')"),
               (True, _TT + _S + "H = os.path.dirname(os.path.abspath(__file__))\nsubprocess.run(['cp', 'x', os.path.join(H, n)])"),
               (False, _TT + _S + "H = os.path.dirname(os.path.abspath(__file__))\nc = [sys.executable, os.path.join(H, n)]\nsubprocess.run(c)"),
               # text calls too
               (True, _TT + f"subprocess.run('cp /tmp/stage/{{0}} {_P}/{{0}}'.format('combine.py'), shell=True)"), (True, _TT + f"subprocess.run('cp {{1}} {_P}/{{0}}'.format('combine.py', '/tmp/x'), shell=True)"),
               (False, _TT + f"subprocess.run('cp {_P}/{{0}} {{1}}'.format('combine.py', '/tmp/x'), shell=True)"), (True, _TT + f"subprocess.run('cp x {_P}/{{a}}'.format(a='combine.py'), shell=True)"),
               (True, _TT + f"subprocess.run(['cp', 'x', '{_P}/' + 'xxcombine.py'.lstrip('x')])"), (True, _TT + f"subprocess.run(f'cp x {_P}/{{n:s}}', shell=True)"),
               (True, _TT + f"subprocess.run(' '.join(['cp', 'x', '{_P}/' + n]), shell=True)"), (True, _TT + f"c = ['cp', 'x', '{_P}/' + n]\nsubprocess.run(' '.join(h.q(w) for w in c), shell=True)"),
               # one word stays one word
               (True, _TT + f"c = ['bash', '-c', 'cp /tmp/x.py {_P}/combine.py']\nsubprocess.run(c)"), (True, _TT + f"import shlex\ni = 'cp /tmp/x.py {_P}/combine.py'\nsubprocess.run(f'bash -c {{shlex.quote(i)}}', shell=True)"),
               (False, _TT + f"c = ['grep', '-n', 'x > {_P}/combine.py', '/tmp/a']\nsubprocess.run(c)"), (True, _TT + f"import os\nc = ['cp', 'x', '{_P}' + os.sep + n]\nsubprocess.run(c)"),
               (True, _TT + f"import os, shlex\nc = ['cp', 'x', '{_P}/' + n]\nos.system(shlex.join(c))"), (True, _TT + f"import shutil\nc = [shutil.which('cp'), 'x', '{_P}/' + n]\nsubprocess.run(c)"), (False, _TT + f"import shutil\nc = [shutil.which('git'), 'show', '{_P}/' + n]\nsubprocess.run(c)"),
               (False, _TT + "subprocess.run('echo x > combine.py', shell=True, cwd=T)"), (True, _TT + f"D = '{_P}'\nsubprocess.run('echo x > combine.py', shell=True, cwd=D)"), (True, _TT + "subprocess.run('echo x > combine.py', shell=True, cwd=h.D)")]:
    for _d in (_P, '/tmp'): check(bool(_py(_b, _d)) == _w, f'worked-out path, from {_d}: {_b!r}')
check(bool(_py("import subprocess\nfor f in subprocess.check_output(['git', 'ls-files', 'combine.py'], text=True).split(): open(f, 'w')", _P)), 'names a program prints are still followed')
for _w, _b in [(True, 'cp /tmp/n/combine.py valuation/'), (True, 'cp /tmp/n/combine.py valuation'), (True, 'cd valuation; cp /tmp/n/combine.py .'), (True, 'cp -t valuation /tmp/n/combine.py /tmp/n/x.md'), (True, 'mv /tmp/n/combine.py valuation/'),
               (True, 'for t in combine; do cp /tmp/n/$t.py valuation/; done'), (True, 'install -m 644 /tmp/n/combine.py valuation/'), (True, "mkdir /tmp/zz; cat > /tmp/zz/combine.py <<'E'\nx\nE\ncp /tmp/zz/*.py valuation/"), (False, 'cp valuation/combine.py /tmp/x/'), (False, 'cp valuation/combine.py valuation/gate.py /tmp'),
               (False, 'cp valuation/combine.py "$D/"'), (False, 'cp valuation/combine.py $HOME/x/'), (False, 'cp /tmp/n/test_a.py valuation/'), (False, 'cp -r /tmp/n/docs valuation/'),
               (False, 'rsync -a --exclude combine.py /tmp/stage/ valuation/'), (True, 'rsync -a --exclude x.md /tmp/n/combine.py valuation/'), (True, 'cp -f /tmp/n/combine.py valuation/'), (True, 'cp -rt valuation/ /tmp/n/combine.py'), (True, 'rsync -t /tmp/n/combine.py valuation/'), (True, 'rsync -rt /tmp/n/combine.py valuation/')]:
    check(bool(_SW.writes_to(_b, lambda p: str(p) == _P + '/combine.py', needles=('combine.py',), cwd='/mnt/project-files', by_name=True)) == _w, f'a copy into a folder is the file it makes there: {_b!r}')
_folder = lambda f: bool(_SW.writes_to(f"python3 - <<'E'\nimport subprocess\nfor f in subprocess.check_output(['grep', '-rl', 'x', '{f}'], text=True).split(): open(f, 'w')\nE", lambda p: '/mem_x/' in str(p), needles=('/mem_x/',), cwd='/tmp'))
check(_folder('/tmp/mem_x/') and not _folder('/tmp/other_x/'), 'files listed from a guarded folder and then written')
_new = "import subprocess, tempfile\nT = tempfile.mkdtemp()\nd = %s\nopen(f'{d}/combine.py', 'w')\nr = subprocess.run(['python3', f'{d}/combine.py'], capture_output=True, text=True)\nopen(r.stdout, 'w')"
for _w, _b in [(False, "tempfile.mkdtemp(prefix='t_')"), (False, "tempfile.mkdtemp(dir=T)"), (False, "tempfile.mkdtemp('', 't_', T)"), (False, "tempfile.mkdtemp(dir=None, suffix=T)"), (False, "tempfile.TemporaryDirectory(prefix='t_').name"),
               (False, "T\nt = tempfile.TemporaryDirectory()\nd = t.name"),
               (True, "tempfile.mkdtemp(dir=h.D)"), (True, f"'{_P}'")]:
    check(bool(_py(_new % _b, _P)) == _w, f'a file in a new temporary folder is no guarded file: {_b}')
check(bool(_SW.writes_to("python3 - <<'E'\nimport tempfile\nd = tempfile.mkdtemp(dir='/tmp/mem_x')\nopen(d + '/a.md', 'w')\nE", lambda p: '/mem_x/' in str(p), needles=('/mem_x/',), cwd='/tmp')), 'a new folder made inside a guarded one')
for _b in (f'''f'realpath "{_P}/{{n}}"', shell=True''', f"['bash', '-c', f'realpath {_P}/{{n}}']"):
    check(bool(_py(_TT + f"open(subprocess.check_output({_b}), 'w')", '/tmp')), f'a path printed by a quoted or shell-run command: {_b}')
# a path known only in part: a scratch folder with nothing guarded under it settles it (2026-12-22, `> /tmp/w/mr/$(basename $f)` and f'/tmp/w/pc/{s}/{f}')
_R = tempfile.mkdtemp(); os.makedirs(_R + '/full/a/zz_guard'); open(_R + '/full/a/zz_guard/g.txt', 'w').close(); os.makedirs(_R + '/ok/a'); os.makedirs(_R + '/lnk/a'); os.symlink(_R + '/full/a', _R + '/lnk/a/l')
_gh = lambda p: str(p).endswith('/zz_guard/g.txt') if str(p).startswith('/') else os.path.basename(str(p)) == 'g.txt'
_ga = lambda c: bool(_SW.writes_to(c, _gh, needles=('g.txt',), cwd='/tmp', by_name=True))
_gp = lambda body: "cat zz_guard/g.txt; python3 - <<'E'\nimport os, sys, glob, pathlib\nfor c in ['g.txt']: print(c)\n" + body + "\nE"
for _w, _c in [(False, f'cat g.txt; echo x > {_R}/ok/$(cat w)'), (False, f'cat g.txt; echo x > {_R}/new/$(basename $f)'), (True, f'cat g.txt; echo x > {_R}/full/$(cat w)'), (True, f'cat g.txt; echo x > {_R}/full/$(cat w)/g.txt'),
               (True, f'cat g.txt; echo x > {_R}/lnk/$(cat w)'), (True, f'cat g.txt; echo x > {_R}/$(cat w)'), (True, f'mv {_R}/full {_R}/n; cat g.txt; echo x > {_R}/n/$(cat w)'), (True, f'cp -r zz {_R}/n; cat g.txt; echo x > {_R}/n/$(cat w)'),
               (True, f'git worktree add -q {_R}/n HEAD; cat g.txt; echo x > {_R}/n/$(cat w)'), (True, f'ln -s /srv/zz_guard {_R}/ok/l; cat g.txt; echo x > {_R}/ok/$(cat w)'), (True, 'echo x > $(echo g.txt)'), (True, f'cat g.txt; echo x > {_R}/ok/$(cat w)/../../zz_guard/g.txt'), (True, f'cp -s zz_guard/g.txt {_R}/ok/l; echo x > {_R}/ok/$(cat w)'), (True, f'cat g.txt; echo x > {_R}/fu*/$(cat w)'), (True, 'export TMPDIR=/srv/zz_guard; D=$(mktemp -d); cat g.txt; echo x > $D/$(cat w)'),
               (True, _gp(f"os.symlink('/srv/zz_guard', sys.argv[2])\nfor c in ['g.txt']: open(f'{_R}/ok/{{sys.argv[1]}}/{{c}}', 'w')")), (True, 'cat g.txt; echo x > /srv/$(cat w)'),
               # a new temporary folder, and another file's name in a folder not known
               (False, 'D=$(mktemp -d); cat g.txt > $D/out.txt'), (False, 'D=$(mktemp -d); cp zz_guard/g.txt $D/'), (False, 'D=$(mktemp -d /tmp/q.XXXX); cp zz_guard/g.txt "$D/g.txt"'), (False, 'cat g.txt > $(pwd)/out.txt'),
               (True, 'D=$(mktemp -d -p /srv/zz_guard); echo x > $(dirname $D)/g.txt'), (True, 'D=$(cat w); echo x > $D/g.txt'), (True, 'cat g.txt; echo x > $(pwd)/g.txt'),
               # the same in Python; in a join, a piece not known may be a full path
               (False, _gp(f"s = sys.argv[1]\nfor f in os.listdir(s): open(f'{_R}/ok/{{s}}/{{f}}', 'w')")), (False, _gp(f"for f in os.listdir('/srv'): open(os.path.join('{_R}/ok', f), 'w')")), (False, _gp(f"for p in pathlib.Path('/srv').glob('*'): (pathlib.Path('{_R}/ok') / p.name).write_text('x')")),
               (True, _gp(f"for f in glob.glob('/srv/zz_guard/g.txt'): open(os.path.join('{_R}/ok', f), 'w')")), (True, _gp(f"edits = {{'a/zz_guard/g.txt': 1}}\nfor r in edits: open(f'{_R}/full/{{r}}', 'w')")), (True, _gp("for c in ['g.txt']: open(sys.argv[1] + c, 'w')"))]:
    check(_ga(_c) == _w, f'a path known only in part: {_c.replace(_R, "/tmp/R")!r}')
# 2026-12-23 (META, GOOGL, AMZN: finished fixes refused): a fix script written and run in one call, whose usage line names a guarded script; a run folder copied to scratch
_V = '/mnt/project-files/valuation'
_gv = lambda n: (lambda c, cwd=_V: bool(_SW.writes_to(c, lambda p: os.path.normpath(str(p)) == f'{_V}/{n}' if str(p).startswith('/') else os.path.basename(str(p)) == n, needles=(n,), probes=(f'{_V}/{n}',), cwd=cwd, by_name=True)))
_nu, _vg = _gv('name_update.py'), _gv('vgit.sh')
_fix = lambda body, args='/tmp/try/s.json', doc='python3 name_update.py fix D SYM x.py': f"cd {_V}; cat > runs/D/S/fixes/x.py <<'E'\n\"\"\"{doc}\"\"\"\nimport os, sys\nHERE = os.path.dirname(os.path.abspath(__file__))\n{body}\nE\npython3 runs/D/S/fixes/x.py {args}"
_C = "C = [a for a in sys.argv[1:] if a.endswith('.json')]\n"
_F = "F = C[0] if C else os.path.join(os.path.dirname(HERE), 'supervisor.json')\n"
for _w, _c in [(False, _fix(_C + _F + "open(F, 'wb').write(b'')")), (False, _fix(_C + _F + "def main():\n    '''As name_update.py does.'''\n    open(F, 'wb').write(b'')\nmain()")),
               (False, _fix("F = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].endswith('.json') else os.path.join(os.path.dirname(HERE), 's.json')\nopen(F, 'w')")),
               (False, _fix("F = input()\nopen(F, 'w')")), (False, _fix("F = input()  # usage: name_update.py\nopen(F, 'w')")), (True, _fix("F = input()  # x\nprint('# name_update.py')\nopen(F, 'w')")), (False, _fix(_C + _F + "open(F, 'w')", args='')), (False, _fix("R = 'see name_update.py'\nC = sys.argv[1:]\nopen(C[0], 'w')")),
               (True, _fix(_C + _F + "open(F, 'wb').write(b'')", args='/tmp/try/s.json name_update.py').replace(".endswith('.json')", '')), (True, _fix("open(sys.argv[1], 'w')", args='name_update.py')),
               (True, _fix("C = sys.argv[1:]\nopen(C[0], 'w')", args='$X name_update.py')), (True, _fix("C = ['/tmp/a']\nC.append('name_update.py')\nopen(C[1], 'w')")),
               (True, _fix("C = ['/tmp/a']\nC[0] = 'name_update.py'\nopen(C[0], 'w')")), (True, _fix("C = ['/tmp/a', 'name_update.py']\nopen(C[1], 'w')")),
               (True, _fix("open(os.path.join(HERE, '..', '..', '..', '..', 'name_update.py'), 'w')")), (True, _fix("open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE)))), 'name_update.py'), 'w')")),
               (True, _fix("N = 'name_update.py'\nF = input()\nopen(F, 'w')")), (True, _fix("F = __doc__.split()[1]\nopen(F, 'w')")), (True, _fix("F = open(__file__).read().split()[1]\nopen(F, 'w')")),
               (True, _fix("def f(n='name_update.py'): return n\nF = input() + f()\nopen(F, 'w')")), (True, f"sed -i s/a/b/ {_V}/name_update.py")]:
    check(_nu(_c) == _w, f'a script that writes a path it works out: {_c!r}')
_b = "sh vgit.sh diff; b=$(python3 -c 'print(1)'); "
for _w, _c in [(False, _b + 'cp -r runs/2026-11-16/T /tmp/vr_none/2026-11-16/; cp -r runs/$b/T /tmp/vr_none/$b/'), (False, _b + 'cp -a runs/$b/T /tmp/vr_none/$b/'), (True, _b + 'cp -r runs/$b/T /srv/$b/'), (True, _b + f'cp -r runs/$b/T {_V}/$b/'),
               (True, _b + 'cp -r /tmp/mods /tmp/vr_none/$b/'), (True, _b + 'cp -r /home/user/repo/plugins /tmp/vr_none/$b/'), (True, _b + 'cp -r $b/T /tmp/vr_none/$b/'), (True, _b + 'cp -r /tmp/mods /tmp/vr_none/x; cp -r runs/$b/T /tmp/vr_none/$b/'),
               (True, _b + f'ln -s {_V} /tmp/vr_none/l; cp -r runs/$b/T /tmp/vr_none/$b/'), (True, _b + 'git worktree add /tmp/vr_none/w; cp -r runs/$b/T /tmp/vr_none/$b/'), (True, _b + 'cp -rs runs/$b/T /tmp/vr_none/$b/'), (True, _b + 'cp -s /x/y /tmp/vr_none/l; cp -r runs/$b/T /tmp/vr_none/$b/'), (True, _b + 'cp -r runs/$b/../../x /tmp/vr_none/$b/'), (True, _b + 'cp -r runs/$b/T /tmp/vr_none/$b/../../../mnt/x/'),
               (True, _b + 'cp -r runs/$b/T /tmp/vr_none/$b/; echo x > /tmp/vr_none/$b/vgit.sh'), (True, _b + 'cp -r runs/$b/T /tmp/vr_none/$b/../../../mnt/')]:
    check(_vg(_c) == _w, f'a folder copied to scratch: {_c!r}')
import subprocess as _sp
_many = "import sys; sys.path.insert(0, '.'); import shell_writes as S; print(S.writes_to(\"python3 -c \\\"p='/tmp/a/combine.py'; open(p,'w'); p='/tmp/b/x.md'; open(p,'w')\\\"\", lambda p: str(p).endswith('combine.py'), needles=('combine.py',), cwd='/tmp', by_name=True))"
_got = {_sp.run([sys.executable, '-c', _many], capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(_SW.__file__)), env=dict(os.environ, PYTHONHASHSEED=str(k))).stdout.strip() for k in range(1, 7)}
check(_got == {"('/tmp/a/combine.py',)"}, f'a name with two values: the place it lands on, in any order {_got}')
if bad: sys.exit(f'{bad} failed, {ok} ok')
print(f'ok {ok} checks')

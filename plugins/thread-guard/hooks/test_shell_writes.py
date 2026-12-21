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

if bad: sys.exit(f'{bad} failed, {ok} ok')
print(f'ok {ok} checks')

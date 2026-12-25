"""Tests for rules_primer.py: python3 plugins/thread-guard/hooks/test_rules_primer.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, re, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import rules_primer as h
assert len(h.PRIMER) <= h.PRIMER_MAX, len(h.PRIMER)
out = json.loads(subprocess.run([sys.executable, os.path.join(here, 'rules_primer.py')], input='{}', capture_output=True, text=True).stdout)
assert out['hookSpecificOutput']['hookEventName'] == 'SessionStart' and 'edgar_filings.py check' in out['hookSpecificOutput']['additionalContext']
# every script the primer names exists in the project (skipped where the project folder is not mounted)
V = '/mnt/project-files/valuation/'
if os.path.isdir(V):
    for s in set(re.findall(r'\b(\w+)\.py\b', h.PRIMER)):
        assert any(os.path.exists(os.path.join(d, s + '.py')) for d in (V, V + 'routines', '/mnt/project-files/routines', os.path.dirname(os.path.abspath(__file__)))), s  # thread-guard's own scripts too
print('rules_primer tests passed')
# token lessons: whole '- ' lines only, capped at LESSONS_MAX
f = os.path.join(__import__('tempfile').mkdtemp(), 'lessons.md')
open(f, 'w').write('# Token lessons\n- one\nnot a bullet\n' + ''.join(f'- {"x" * 100}\n' for _ in range(20)))
t = h.lessons(f)
assert t.startswith('Token log lessons') and '- one' in t and 'not a bullet' not in t and len(t) <= h.LESSONS_MAX + 40, t
assert h.lessons(f + '.missing') == ''
print('rules_primer lesson tests passed')
# a plain git fetch leaves out the branch with the big study files and still brings the others; a second start changes nothing
def git(d, *a): return subprocess.run(['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], capture_output=True, text=True, check=True).stdout
for name in ('portfolio-management-settings', 'portfolio-management'):   # the repo's name before and after Kilian's rename
    T = __import__('tempfile').mkdtemp(); O, C = f'{T}/up/{name}', f'{T}/home/copy'
    os.makedirs(O); git(O, 'init', '-q', '-b', 'main'); git(O, 'commit', '-q', '--allow-empty', '-m', 'x')
    os.makedirs(C); git(C, 'init', '-q'); git(C, 'remote', 'add', 'origin', O); git(C, 'fetch', '-q', 'origin', 'main')
    git(O, 'branch', 'study-archive'); git(O, 'branch', 'other')
    h.leave_archive(f'{T}/home'); once = open(f'{C}/.git/config').read(); h.leave_archive(f'{T}/home'); assert open(f'{C}/.git/config').read() == once
    git(C, 'fetch', '-q'); git(C, 'fetch', '-q', 'origin', 'main'); git(C, 'fetch', '-q', 'origin', '+refs/heads/main:refs/remotes/origin/main')
    b = git(C, 'branch', '-r').split(); assert 'origin/other' in b and 'origin/main' in b and 'origin/study-archive' not in b, b
print('rules_primer study archive tests passed')

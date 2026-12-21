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

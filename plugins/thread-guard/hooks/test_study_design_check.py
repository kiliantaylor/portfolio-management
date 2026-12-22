"""Tests for study_design_check.py: python3 plugins/thread-guard/hooks/test_study_design_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import study_design_check as s

WAKE = dict(type='user', message=dict(role='user', content='<wake reason="spawn"><message from="human">go</message></wake>'))
def post(text): return dict(type='assistant', message=dict(role='assistant', content=[dict(type='tool_use', name=s.POST, input=dict(text=text))]))
def tr(*entries):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False); f.write('\n'.join(json.dumps(e) for e in entries)); f.close(); return f.name
B = lambda c: {'command': c}
RUNS = ['cd /mnt/project-files && python3 wrds/code/ito_book_replay.py', 'python3 -u /mnt/project-files/audit/x_1209/replay.py --all',
        'python3 valuation/scoring/analyze_ito_llm_view.py', 'timeout 600 python3 adhoc/y/run.py | tail', 'python3 sizing_backtest/bt.py']
silent = tr(WAKE, post('Status: reading the reports'))
for c in RUNS:
    r = s.check('Bash', B(c), silent); assert r and r.startswith('STUDY DESIGN FIRST'), c
# named with the word design: allowed, and stays allowed for later runs
ok = tr(WAKE, post('Design for ito_book_replay: prior findings audit/pt_phack_1208 ...'), post('Status: running it'))
assert s.check('Bash', B('python3 wrds/code/ito_book_replay.py'), ok) is None
assert s.check('Bash', B('python3 wrds/code/other_replay.py'), ok).startswith('STUDY DESIGN FIRST')   # other script
assert s.check('Bash', B('python3 wrds/code/ito_book_replay.py'), tr(WAKE, post('Running ito_book_replay now'))).startswith('STUDY DESIGN FIRST')  # no design word
# not studies or not runs: tests, production code, reading the file, the commit check, no thread
for c in ['python3 routines/test_study_design.py', 'python3 audit/x/test_y.py', 'python3 valuation/review.py', 'sed -n 1,40p wrds/code/ito_book_replay.py',
          'python3 routines/study_design.py wrds/code/ito_book_replay.py', 'grep -n N wrds/code/ito_book_replay.py']:
    assert s.check('Bash', B(c), silent) is None, c
assert s.check('Bash', B(RUNS[0]), tr(post('x'))) is None   # no wake: not a thread
assert s.check('Write', {'file_path': 'wrds/code/a.py'}, silent) is None
assert s.check('Bash', B("cat > /tmp/zq/n.md <<'E'\n" + RUNS[0] + "\nE"), silent) is None and s.check('Bash', B('bash -c "' + RUNS[0] + '"'), silent)  # a note naming the run is no run (2026-12-22)
assert s.check('Bash', B("cat > /tmp/zq/n.sh <<'E'\n" + RUNS[0] + "\nE"), silent)  # a script for a later run
print('study_design_check tests passed')

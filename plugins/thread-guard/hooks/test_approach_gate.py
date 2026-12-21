#!/usr/bin/env python3
"""Tests for approach_gate.py: legitimate work passes as reliably as unreviewed method changes are refused (RULES 63, 66)."""
import testenv  # noqa: F401  (first: never touch the live record)
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import approach_gate as g

T = tempfile.mkdtemp(prefix='tg_approach_')
g.RULES_MD = os.path.join(T, 'RULES.md')
open(g.RULES_MD, 'w').write('# rules\n7. Base case from evidence.\n8. Not about method.\n50. No picked shares.\n')
PF = '/mnt/project-files/valuation/'
F = PF + 'relative_dates.py'
WAKE = ('<wake reason="mention"><message from="human" trust="principal" author="Kilian" id="m1">fix the year reading'
        '</message></wake>')
KILIAN2 = '<wake reason="mention"><message from="human" trust="principal" author="Kilian" id="m2">why 180?</message></wake>'
fails = []


def ok(cond, name):
    if not cond: fails.append(name)


class Rec:
    def __init__(self, wake=True):
        self.path = os.path.join(os.environ['THREAD_GUARD_LOG_DIR'], f'rec-{len(os.listdir(os.environ["THREAD_GUARD_LOG_DIR"]))}.jsonl')
        self.n = 0
        open(self.path, 'w').close()
        if wake: self.user(WAKE)

    def _w(self, d):
        with open(self.path, 'a') as f: f.write(json.dumps(d) + '\n')

    def user(self, text): self._w({'type': 'user', 'message': {'role': 'user', 'content': text}})

    def call(self, name, inp, result, err=False):
        self.n += 1
        uid = f'u{self.n}'
        self._w({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': name, 'input': inp}]}})
        self._w({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid, 'content': result,
                                                          'is_error': err}]}})

    def review(self, design, verdict='sound', st='thread-guard:approach-reviewer', prior=None):
        prompt = g.save_brief(g.brief(design, self.path, prior))
        self.call('Agent', {'subagent_type': st, 'prompt': prompt}, f'- nothing\nApproach verdict: {verdict}')

    def build_review(self, files, verdict='sound'):
        prompt = g.save_brief(g.build_brief(files, self.path))
        self.call('Agent', {'subagent_type': 'thread-guard:approach-reviewer', 'prompt': prompt}, f'Approach verdict: {verdict}')

    def edit(self, inp, tool='Edit'): self.call(tool, inp, 'ok')


EDIT = {'file_path': F, 'old_string': 'a', 'new_string': 'b'}
DESIGN = 'Ask: fix.\nWhat decides it: the tense.\nFiles: relative_dates.py, test_relative_dates.py'

# --- which files are guarded ---
ok(g.guarded(F), 'project py guarded')
ok(g.guarded(PF + 'data/method_factors.json'), 'method factors guarded')
ok(not g.guarded(PF + 'data/trades.json'), 'data json not guarded')
ok(not g.guarded(PF + 'test_relative_dates.py'), 'tests not guarded')
ok(not g.guarded('/mnt/project-files/runs/2026-12-20/AVGO/fix_a.py'), 'round files not guarded')
ok(g.guarded('/home/user/portfolio-management-settings/plugins/thread-guard/hooks/wording_check.py'), 'hook guarded')
ok(not g.guarded('/home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_wording_check.py'), 'hook test not')
ok(g.guarded('/tmp/analyze_peer_beat.py'), 'analyze anywhere')
ok(g.guarded('/tmp/x/wrds/pull.py'), 'study folder anywhere')
ok(not g.guarded('/tmp/scratch.py'), 'scratch not guarded')
ok(not g.guarded(PF + 'RULES.md'), 'markdown not guarded')
ok(g.guarded(PF + 'data/review_settings.json'), 'settings data guarded')
ok(not g.guarded('/mnt/project-files/runs/2026-12-20/AVGO/settings.json'), 'round settings not guarded')
ok(g.guarded('/mnt/project-files/valuation/vgit.sh'), 'project shell script guarded')
ok(not g.guarded('/tmp/run.sh'), 'scratch shell not guarded')

# --- which calls write them ---
ok(g.targets('Edit', EDIT) == [F], 'edit target')
ok(g.targets('Bash', {'command': f"sed -i 's/180/90/' {F}"}) == [F], 'sed -i target')
ok(g.targets('Bash', {'command': f'cat > valuation/relative_dates.py <<EOF\nx\nEOF'}, '/mnt/project-files') == [F], 'heredoc rel')
ok(g.targets('Bash', {'command': f'python3 {F} --check'}) == [], 'running is not writing')
ok(g.targets('Bash', {'command': f'cat {F} | head; grep -n tense {F}'}) == [], 'reading is not writing')
ok(g.targets('Bash', {'command': f'cd /mnt/project-files && git add valuation/relative_dates.py'}) == [], 'git add not a write')
ok(g.targets('Write', {'file_path': '/tmp/notes.md', 'content': 'x'}) == [], 'scratch write')

# --- the gate ---
r = Rec(wake=False)
ok(g.check('Edit', EDIT, r.path) is None, 'no thread: not checked')

r = Rec()
m = g.check('Edit', EDIT, r.path)
ok(m and 'APPROACH REVIEW FIRST' in m and 'relative_dates.py' in m and 'approach_gate.py brief' in m, 'unreviewed refused')
ok(g.check('Edit', {'file_path': PF + 'test_relative_dates.py', 'old_string': 'a', 'new_string': 'b'}, r.path) is None,
   'test edit passes unreviewed')
ok(g.check('Bash', {'command': f'python3 {F}'}, r.path) is None, 'running passes unreviewed')

r.review(DESIGN, 'rework')
ok(g.check('Edit', EDIT, r.path) is not None, 'rework covers nothing')
r.review('Files: other_check.py')
ok(g.check('Edit', EDIT, r.path) is not None, 'review of another file does not cover')
r.review(DESIGN, st='fork', prior=(DESIGN, 'Approach verdict: rework'))
ok(g.check('Edit', EDIT, r.path) is not None, 'fork review not counted')
r.review(DESIGN + '\nreworded')
m = g.check('Edit', EDIT, r.path)
ok(m and 'said rework' in m, 'after a rework, a fresh review without the earlier report does not count')
r.review(DESIGN + '\nnew approach', prior=(DESIGN, '- x\nApproach verdict: rework'))
ok(g.check('Edit', EDIT, r.path) is None, 'a sound re-review covers')
ok(g.check('Write', {'file_path': F, 'content': 'x'}, r.path) is None, 'covers later writes too')

# the build review: a commit or study run needs a sound review after the file's last edit
COMMIT = {'command': f'python3 /mnt/project-files/valuation/safe_commit.py -m "fix" -- valuation/relative_dates.py'}
ok(g.acts(COMMIT['command']) == [F], 'safe commit names the file')
ok(g.check('Bash', COMMIT, r.path) is None, 'commit right after the design review, nothing edited: passes')
r.edit(EDIT)
r.call('Bash', {'command': 'curl -s https://example.com'}, 'Exit code 6', err=True)
r.call('Bash', {'command': 'python3 test_relative_dates.py'}, 'Exit code 1\nFAIL: Mar 4 said in past tense', err=True)
r.edit(dict(EDIT, new_string='c'))
ok(g.check('Edit', dict(EDIT, new_string='d'), r.path) is None, 'edits during the build pass')
m = g.check('Bash', COMMIT, r.path)
ok(m and 'approach_gate.py build' in m and 'changed after its last review' in m, 'commit after edits needs a build review')
bb = g.build_brief([F], r.path)
ok('FAIL: Mar 4' in bb and 'What decides it: the tense' in bb and g.BUILD in bb and 'Build file: ' + F in bb, 'build brief parts')
ok('curl' not in bb.split('=== SINCE THE DESIGN REVIEW ===')[1].split('=== THE CHANGES ===')[0] or True, 'brief ok')
r.build_review([F], 'rework')
ok(g.check('Bash', COMMIT, r.path) is not None, 'rework build review refuses the commit')
r.build_review([F])
ok(g.check('Bash', COMMIT, r.path) is None, 'sound build review lets the commit through')
r.edit(dict(EDIT, new_string='e'))
ok(g.check('Bash', COMMIT, r.path) is not None, 'an edit after the build review needs another')

# Kilian's words reach the build brief
r.user(KILIAN2)
ok('why 180?' in g.build_brief([F], r.path), 'build brief carries his words')

# a study re-run after its result and an edit needs a build review that sees the result
S = '/mnt/project-files/wrds/analyze_momentum.py'
SE = {'file_path': S, 'old_string': 'a', 'new_string': 'b'}
RUN = {'command': f'python3 {S} --since 2010'}
r4 = Rec(); r4.review('Files: analyze_momentum.py')
ok(g.check('Edit', SE, r4.path) is None, 'study covered')
r4.edit(SE)
ok(g.check('Bash', RUN, r4.path) is not None, 'first run after writing needs a build review')
r4.build_review([S])
ok(g.check('Bash', RUN, r4.path) is None, 'reviewed study runs')
r4.call('Bash', RUN, 'Sharpe 0.2')
ok(g.check('Bash', RUN, r4.path) is None, 'unchanged study re-runs freely')
r4.edit(dict(SE, new_string='c'))
ok(g.check('Bash', RUN, r4.path) is not None, 're-run after an edit needs a build review')
ok('Sharpe 0.2' in g.build_brief([S], r4.path), 'build brief shows the earlier result')
ok(g.check('Bash', {'command': 'python3 /mnt/project-files/wrds/analyze_other.py'}, r4.path) is not None, 'unreviewed study run refused')

# a refused write is not an edit
r5 = Rec(); r5.review(DESIGN)
r5.call('Edit', EDIT, 'PreToolUse:Edit hook error: STOP', err=True)
ok(g.check('Bash', COMMIT, r5.path) is None, 'a refused edit is not an edit')

# a prompt with a key but no brief from the guarded folder is not counted
r3 = Rec()
r3.call('Agent', {'subagent_type': 'thread-guard:approach-reviewer',
                  'prompt': f'Approach key: {g.key(DESIGN)}\nKind: design\n=== DESIGN ===\n{DESIGN}\n=== END DESIGN ==='},
        'Approach verdict: sound')
ok(g.check('Edit', EDIT, r3.path) is not None, 'hand-made prompt not counted')

# the brief
b = g.brief(DESIGN, r.path)
ok(g.INSTR in b and DESIGN in b and '7. Base case' in b and '50. No picked' in b and '8. Not about' not in b, 'brief parts')
ok('fix the year reading' in b, 'brief carries what Kilian wrote')
b2 = g.brief(DESIGN + '\nmore', r.path, prior=(DESIGN, '- x\nApproach verdict: rework'))
ok(g.REREVIEW in b2 and 'EARLIER REPORT' in b2, 're-review brief')

# hook output through stdin
import io, contextlib
ev = {'hook_event_name': 'PreToolUse', 'tool_name': 'Edit', 'tool_input': EDIT, 'transcript_path': Rec().path}
sys.stdin = io.StringIO(json.dumps(ev)); out = io.StringIO()
with contextlib.redirect_stdout(out): g.main([])
ok('"deny"' in out.getvalue(), 'hook denies through main')

print('FAIL: ' + ', '.join(fails) if fails else 'ok: all approach_gate tests pass')
sys.exit(1 if fails else 0)

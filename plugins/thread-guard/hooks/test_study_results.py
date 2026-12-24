#!/usr/bin/env python3
"""Tests for study_results.py and its places in approach_gate.py and audit_gate.py: no unreviewed result is saved, and nothing else is held."""
import testenv  # noqa: F401  (first: never touch the live record)
import contextlib, io, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix='tg_results_')
os.environ['STUDY_RUNS_DIR'] = os.path.join(T, 'study_runs')
os.environ['ROUTINES_DIR'] = os.path.join(T, 'routines')
import approach_gate as g, study_results as s, audit_gate
import functools, book_check; book_check.live_section = functools.lru_cache(None)(book_check.live_section)   # the book is read once for this file, not again for each brief
audit_gate.SETTINGS_REPO = testenv.small_repo()

fails = []
def ok(c, name):
    if not c: fails.append(name)

ROOT = os.path.join(T, 'valuation'); X = os.path.join(ROOT, 'adhoc', 't_x')
os.makedirs(X); os.makedirs(os.path.join(ROOT, 'data'))
def put(p, t): open(p, 'w').write(t)
A, B, OUT, D = (os.path.join(X, n) for n in ('long_daily.py', 'pull.py', 'results.txt', 'DESIGN.md'))
put(A, 'print(1)\n'); put(B, 'print(2)\n'); put(D, 'design\n'); put(os.path.join(ROOT, 'live.py'), 'x=1\n')

# --- what ran, however it is named ---
for cmd, cwd, want, name in [
        (f'python3 {A} --p 1', '/', [A], 'full path'), (f'cd {X} && python3 long_daily.py', '/', [A], 'after a cd'), ('python3 adhoc/t_x/long_daily.py', ROOT, [A], 'relative'),
        ('python3 long_daily.py | tee r.txt', X, [A], 'already in the folder'), ('for p in 1 2; do timeout 9 python3 -u long_daily.py $p; done', X, [A], 'loop'),
        ('python3 -m adhoc.t_x.long_daily', ROOT, [A], 'as a module'), (f'cd {X}; nohup python3 pull.py > o.txt 2>&1 &', '/', [B], 'in the background'),
        (f'cd {X}; python3 pull.py && python3 long_daily.py', '/', [B, A], 'two'), (f'grep -n x {A}', '/', [], 'read only'), (f'echo "python3 {A}"', '/', [], 'printed only'),
        ('python3 live.py', ROOT, [], 'no study'), (f'python3 /x/thread-guard/hooks/approach_gate.py try python3 {A}', '/', [], 'a trial'), (f'python3 {X}/gone.py', '/', [], 'no such file')]:
    ok(sorted(s.ran(cmd, cwd)) == sorted(want), f'ran: {name}')
ok(A in g.runs(f'cd {X} && python3 long_daily.py', '/') and g.acts(f'cd {X} && python3 long_daily.py', '/') == [A], 'the run gate sees a run after a cd')


def run(cmd, sid, uid, out='done', cwd='/', wrote=(), **inp):
    s.before(cmd, cwd, uid)
    for p, t in wrote: put(p, t)
    return s.after(dict(tool_name='Bash', tool_input=dict(command=cmd, **inp), tool_response={'stdout': out, 'stderr': ''}, session_id=sid, tool_use_id=uid, cwd=cwd))


class Rec:
    def __init__(self, sid):
        self.sid, self.n = sid, 0; self.path = os.path.join(os.environ['THREAD_GUARD_LOG_DIR'], sid + '.jsonl')
        self._w({'type': 'user', 'message': {'role': 'user', 'content': '<wake reason="mention"><message from="human" trust="principal" author="Kilian" id="m1">test it</message></wake>'}})
    def _w(self, d):
        with open(self.path, 'a') as f: f.write(json.dumps(d) + '\n')
    def call(self, name, inp, result):
        self.n += 1; u = f'{self.sid}{self.n}'
        self._w({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': u, 'name': name, 'input': inp}]}})
        self._w({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': u, 'content': result}]}})
    def agent(self, prompt, report): self.call('Agent', {'subagent_type': 'thread-guard:approach-reviewer', 'prompt': prompt}, report)


F = os.path.join(T, 'FINDINGS.md'); put(F, 'Growth does not differ.')
def results(rec, *a):
    b = io.StringIO()
    with contextlib.redirect_stdout(b): rc = s.brief([F, *a], rec.path)
    return rc, b.getvalue()
N = 0
def verdict(rec, v, *a):
    rc, p = results(rec, *a); ok(rc == 0, 'brief built: ' + p[:200]); global N; N += 1; rec.agent(p, f'Finding 1: x{N}\nAnswers: yes\nProblems: none\nApproach verdict: {v}'); s.note_reviews(rec.path)


r1 = Rec('s1')
ok(s.held([A, OUT], 's1') is None, 'nothing ran: nothing is held')
ok(results(r1, A)[0] == 1, 'no run: no brief')
ok(run(f'cd {X} && python3 long_daily.py', 's1', 'u1', 'growth 7.2 7.3', wrote=[(OUT, 'growth')]) == [A], 'run recorded')
ok('RESULTS NOT REVIEWED' in (s.held([A], 's1') or ''), 'the script waits')
ok(s.held([OUT], 's1'), 'its output waits')
ok(s.held([OUT], 'other'), 'in another thread too')
ok(s.held([D], 's1') is None, 'a file the run did not touch does not')
ok(s.held([os.path.join(ROOT, 'live.py')], 's1') is None, 'other work does not')
put(os.path.join(X, 'REPORT.md'), 'penalties grow the same'); ok(s.held([os.path.join(X, 'REPORT.md')], 's1'), 'a report written after the run waits')
FD = os.path.join(ROOT, 'data', 'study_findings.json'); put(FD, '{}')
ok(s.held([FD], 's1', FD) and s.held([FD], 'other', FD) is None, 'the findings file waits in the thread that ran it')
ok(s.held([os.path.join(X, 'never_there.txt')], 's1') is None, 'a file that is not there holds no result')

rc, p = results(r1, A, '--out', OUT); b = open(g.BRIEF_LINE.search(p)[1]).read()
ok(rc == 0 and 'growth 7.2 7.3' in b and 'Growth does not differ.' in b and s.RESULTS in b and 'print(1)' in b and 'Kind: results' in b, 'brief parts')
verdict(r1, 'rework', A); ok(s.held([A], 's1'), 'rework covers nothing')
rc, p = results(r1, A); ok('THE LAST RESULTS REPORT' in open(g.BRIEF_LINE.search(p)[1]).read(), 'the last report goes along')
verdict(r1, 'sound', A); ok(s.held([A, OUT], 's1') is None and s.held([OUT], 'other') is None, 'a sound review frees it, for every thread')
run(f'python3 {A}', 's2', 'u2'); ok(s.held([A], 's1'), 'a later run by another thread or a helper waits again')
put(A, 'print(3)\n'); ok(results(r1, A)[0] == 1 and 'changed after its last run' in results(r1, A)[1], 'changed code: run again first')
run(f'python3 {A}', 's1', 'u3', '', run_in_background=True); ok('ran in the background' in results(r1, A)[1], 'background: its output has to be named')
verdict(r1, 'sound', A, '--out', OUT); ok(s.held([A], 's1') is None, 'background run reviewed with its output')

# --- a code review that says the work states no findings ---
run(f'cd {X}; python3 pull.py', 's1', 'u4'); ok(s.held([B], 's1'), 'default: results are reviewed')
r1.agent(g.save_brief(f'Approach key: 0123456789ab\nKind: build\nBuild file: {B}\nLook: 1\n\n{g.INSTR}'), 'Findings: none\nApproach verdict: sound'); s.note_reviews(r1.path)
ok(s.held([B], 's1') is None, 'no findings: no results review')
ok(B not in s.waiting(), 'one rule for the commit and the message')

# --- the message audit ---
run(f'python3 {A}', 's1', 'u5', wrote=[(OUT, 'growth 2')])
sec = s.section(r1.path, 's1'); ok('RESULTS NOT REVIEWED' in sec and 'states no findings' in sec, 'the audit is told')
r3 = Rec('s3'); ok(s.section(r3.path, 's3') == '', 'a thread with no study gets no section')
r3.call('Read', {'file_path': OUT}, 'growth'); ok('RESULTS NOT REVIEWED' in s.section(r3.path, 's3'), 'a thread that read its folder does')
ok('=== STUDY RUNS ===' in audit_gate.brief('Growth is the same.', log=r3.path, later=''), 'in the live brief')
ok('=== STUDY RUNS ===' not in audit_gate.brief('Growth is the same.', log=r3.path, later='', replies=[], asks='', case='', book='', own=''), 'not in a replayed one')

# --- through the gate ---
c = {'command': f'cd /mnt/project-files && python3 valuation/safe_commit.py -m "x" -- {OUT}'}
m = g.check('Bash', c, r3.path, '/', 'u9'); ok(m and 'RESULTS NOT REVIEWED' in m, 'the commit of an output is refused')
ok(g.check('Bash', {'command': f'cat {OUT}'}, r3.path, '/', 'u10') is None, 'reading it is not')
verdict(r1, 'sound', A); ok(g.check('Bash', c, r3.path, '/', 'u11') is None, 'after the review it goes through')
r1.agent(results(r1, A)[1], 'Approach verdict: sound'); ok(g.state(r1.path, A)[0] == 'none', 'a results review is no design or code review')

verdict(r1, 'rework', A); n = len(s.rows()[1])
rc, p = results(r1, A); r1.agent(p, 'Problems: none\nApproach verdict: sound (again)\nApproach verdict: sound')
s.note_if_ended(r1.path); ok(len(s.rows()[1]) == n, 'no review ended by the hook: the record is not walked')
import subprocess
subprocess.run([sys.executable, os.path.join(g.HERE, 'study_results.py')], input=json.dumps(dict(hook_event_name='PostToolUse', tool_name='Agent', tool_input={'prompt': p})), text=True, env=dict(os.environ))
g.check('Bash', {'command': 'ls'}, r1.path, '/', 'u12'); ok(len(s.rows()[1]) == n + 1, 'a review that ended is on the shared record at the next call')
o = subprocess.run([sys.executable, os.path.join(g.HERE, 'study_results.py')], input=json.dumps(dict(hook_event_name='PostToolUse', tool_name='Bash', tool_input={'command': f'python3 {A}'}, tool_response={'stdout': 'x'}, session_id='s1', tool_use_id='u13', cwd='/')), text=True, capture_output=True, env=dict(os.environ)).stdout
ok('not to be told to Kilian' in o, 'the note after a run')

# --- what the review passed is all that may be told or saved ---
verdict(r1, 'sound', A); sec = s.section(r1.path, 's1'); ok('PASSED FINDINGS' in sec and 'Growth does not differ.' in sec, 'the audit gets the passed text')
def git(*a): subprocess.run(['git', '-C', ROOT, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', *a], capture_output=True)
put(FD, json.dumps({'topics': [{'finding': 'old one'}]})); git('init'); git('add', 'data'); git('commit', '-m', 'x')
verdict(r1, 'sound', A)
put(FD, json.dumps({'topics': [{'finding': 'old one'}, {'finding': 'Growth does  not differ.'}]})); ok(s.held([FD], 's1', FD) is None, 'a passed finding is saved')
put(FD, json.dumps({'topics': [{'finding': 'old one'}, {'finding': 'Risk parity adds 0.60%.'}]})); ok('0.60%' in (s.held([FD], 's1', FD) or ''), 'a finding no reader passed is not')

# --- each file waits for its own run: a later reviewed run does not free an earlier one's output ---
Y = os.path.join(ROOT, 'adhoc', 't_y'); os.makedirs(Y); E, O1, O2 = (os.path.join(Y, n) for n in ('e.py', 'full.txt', 'smoke.txt')); put(E, 'print(1)\n')
r4 = Rec('s4'); run(f'python3 {E}', 's4', 'v1', wrote=[(O1, 'full table')]); put(E, 'print(2)\n'); run(f'python3 {E} --smoke', 's4', 'v2', wrote=[(O2, 'smoke')])
rc, p = results(r4, E); b = open(g.BRIEF_LINE.search(p)[1]).read(); w = b.split('ALSO WRITTEN in')[-1].split('=== THE CODE')[0]
ok(O2 in w and O1 not in w, 'the files these runs wrote are listed for the reader')
verdict(r4, 'sound', E); ok(s.held([E, O2], 's4') is None and s.held([O1], 's4'), 'the smoke run frees its own output only')
verdict(r4, 'sound', E, '--out', O1); ok(s.held([O1], 's4') is None, 'shown to a reader who passed it: free')

# --- a rerun, or a later rework, ends what was passed ---
def told(rec): return s.section(rec.path, rec.sid)
put(F, 'Risk parity adds 0.60%.'); verdict(r4, 'sound', E); ok('0.60%' in told(r4), 'passed on the last run')
put(FD, json.dumps({'topics': [{'finding': 'Risk parity adds 0.60%.'}]})); ok(s.held([FD], 's4', FD) is None, 'and saved')
verdict(r4, 'rework', E); ok('0.60%' not in told(r4) and s.held([FD], 's4', FD), 'a later rework takes it back')
verdict(r4, 'sound', E); ok('0.60%' in told(r4), 'passed again')
put(E, 'print(3)\n'); run(f'python3 {E}', 's4', 'v2b'); ok('0.60%' not in told(r4) and s.held([FD], 's4', FD), 'the rerun of fixed code ends it')
put(F, 'This test cannot answer.'); verdict(r4, 'sound', E); ok('0.60%' not in told(r4) and '0.60%' in (s.held([FD], 's4', FD) or ''), 'and the new pass does not bring it back')

# --- a report is read before it is saved ---
RP = os.path.join(Y, 'report.md'); put(RP, 'Risk parity adds 0.60%.'); ok(s.held([RP], 's4'), 'a report written after the review waits')
verdict(r4, 'sound', E); ok(s.held([RP], 's4') is None, 'read along with the findings: free'); put(RP, 'Risk parity adds 0.70%.'); ok(s.held([RP], 's4'), 'changed since: waits again')
put(os.path.join(Y, 'DESIGN.md'), 'v2'); ok(s.held([os.path.join(Y, 'DESIGN.md')], 's4') is None, 'a design is no report'); os.remove(RP)

# --- a run that ends in an error is a run ---
def hook(ev): return subprocess.run([sys.executable, os.path.join(g.HERE, 'study_results.py')], input=json.dumps(ev), text=True, capture_output=True, env=dict(os.environ)).stdout
o = hook(dict(hook_event_name='PostToolUseFailure', tool_name='Bash', tool_input={'command': f'python3 {E}; grep -c Error log'}, error='Exit code 1\ngrowth 9.9', session_id='s4', tool_use_id='v3', cwd='/'))
ok('not to be told' in o and '"PostToolUseFailure"' in o and s.held([E], 's4'), 'a failed command is recorded')
rc, p = results(r4, E); ok('growth 9.9' in open(g.BRIEF_LINE.search(p)[1]).read(), 'with what it printed')
r4.agent(p, 'Findings: none\nProblems: none\nApproach verdict: sound'); s.note_reviews(r4.path); run(f'python3 {E}', 's4', 'v4')
ok(s.held([E], 's4') is None, 'a results review can say it states no findings, once for all')

# --- one review of two scripts in two folders: a rerun or a rework of one ends all of it ---
Z = os.path.join(ROOT, 'adhoc', 't_z'); os.makedirs(Z); G1, G2, TB, RZ = os.path.join(Y, 'g1.py'), os.path.join(Z, 'g2.py'), os.path.join(Z, 'table.csv'), os.path.join(Z, 'report.md')
r7 = Rec('s7'); put(G1, 'a=1\n'); put(G2, 'b=1\n'); run(f'python3 {G1}', 's7', 'x1'); run(f'python3 {G2}', 's7', 'x2', wrote=[(TB, '1,2')]); put(RZ, 'Both add 1.5%.'); put(F, 'Both add 1.5%.')
def free(): return ['1.5%' in told(r7), s.held([RZ], 's7') is None, s.held([TB], 's7') is None, s.held([G1], 's7') is None]
verdict(r7, 'sound', G1, G2); ok(free() == [True] * 4, f'both passed: {free()}')
verdict(r7, 'rework', G2); ok(free() == [False, False, False, True], f'a rework on one: {free()}')
verdict(r7, 'sound', G1, G2); ok(free() == [True] * 4, 'passed again together')
run(f'python3 {G1}', 's7', 'x3'); ok(free() == [False, False, True, False], f'a rerun of one: {free()}')
verdict(r7, 'sound', G1, '--out', RZ); ok(s.held([RZ], 's7') is None and s.held([G1], 's7') is None, 'an older report shown to a new reader is free')

# --- a test that cannot answer: kept on record, never shown to him ---
put(F, 'This test cannot rank the penalties: it trades a tenth as often as our book.'); N += 1
rc, p = results(r7, G1, G2); r7.agent(p, f'x{N}\nAnswers: no, it trades a tenth as often\nProblems: none\nApproach verdict: sound'); s.note_reviews(r7.path)
sec = told(r7); ok('CANNOT ANSWER ITS QUESTION\n' in sec and 'a tenth as often as our book.' not in sec and '(none)' in sec, 'the audit is told to leave it out, and not given its text as passed')
ok(s.held([G1, G2], 's7') is None, 'its code and output can be saved')
ok(s.STAY in sec, 'a correction and an answer to him stay')
r7.agent(results(r7, G1, G2)[1], '**Answers:** no, it hardly acts\nProblems: x\nApproach verdict: rework'); s.note_reviews(r7.path); sec = told(r7)
ok('CANNOT ANSWER ITS QUESTION\n' in sec and 'NOT REVIEWED\n' not in sec and s.held([G1], 's7'), 'sent back and unfit: marked too, and not saved')
r7.agent(results(r7, G1, G2)[1], 'Problems: none, no such line\nApproach verdict: sound'); s.note_reviews(r7.path); ok(s.held([G1], 's7') and 'CANNOT ANSWER ITS QUESTION\n' not in told(r7), 'no line on whether it can answer: nothing is passed')
r7.agent(results(r7, G1, G2)[1], 'Answers: not yet, line 9 never lets it act\nProblems: line 9\nApproach verdict: rework'); s.note_reviews(r7.path); sec = told(r7)
ok(s.rows()[1][-1]['answers'] == 'not yet' and 'CANNOT ANSWER ITS QUESTION\n' not in sec and 'a fault in it is being repaired' in sec, 'a bug under repair may be told')
r7.agent(results(r7, G1, G2)[1], 'Answers: not yet, line 9\nProblems: none\nApproach verdict: sound'); s.note_reviews(r7.path); ok(s.held([G1], 's7') and '(none)' in told(r7), 'not yet passes nothing, whatever the verdict says')
U = 'The 2008 to 2024 test still trades far less often than our book does, so it can\'t rank the levels.'
r8 = Rec('s8'); head = '=== A TEST THAT CANNOT ANSWER ==='
LIVE_OR_NOT = ({}, dict(replies=[], asks='', case='', book='', own=''))
for a in LIVE_OR_NOT: ok(head not in audit_gate.brief(U, log=r8.path, later='', **a), 'a thread that never touched a study keeps its brief as it was')
r8.call('Read', {'file_path': '/mnt/project-files/valuation/adhoc/t_old/long.txt'}, 'growth')
for a in LIVE_OR_NOT:
    for t in (U, 'The own/peer blend at 1 year does best.'): ok(head in audit_gate.brief(t, log=r8.path, later='', **a), 'a thread that read one is asked, with no run on record, whatever words the draft uses, live or replayed')

# --- a tool of the scheduled jobs is no study ---
os.makedirs(os.environ['ROUTINES_DIR']); M = os.path.join(ROOT, 'adhoc', 'move_watch.py'); put(M, 'print(1)\n'); run(f'python3 {M}', 's5', 'w1'); ok(M in s.waiting(), 'an unnamed script waits')
put(os.path.join(os.environ['ROUTINES_DIR'], 'HOURLY.md'), 'run python3 adhoc/move_watch.py each hour'); ok(M not in s.waiting() and s.held([M], 's5') is None, 'a job\'s own tool does not')
for c in (f'python3 {M}', f'python3 -W ignore {M} > /tmp/mw.json', f'cd {ROOT} && python3 -W ignore adhoc/move_watch.py > /tmp/mw.json', f'cd {ROOT}/adhoc; python3 move_watch.py'):
    ok(g.acts(c, '/') == [] and s.ran(c, '/') == [], 'the job may run it: ' + c)
for c in (f'python3 {A}', f'python3 -W ignore {A}', f'cd {X}; python3 -X dev -u long_daily.py'): ok(g.acts(c, '/') == [A], 'a study is still seen: ' + c)
ok(M in g.saves(f'cd /mnt/project-files && python3 valuation/safe_commit.py -m "x" -- {M}', '/'), 'saving a change to the tool is still checked')
r5 = Rec('s5'); ok('no study' in s.section(r5.path, 's5'), 'and the audit is told so')
H = json.load(open(os.path.join(g.HERE, 'checks.json')))['hooks']
for e in ('PostToolUse', 'PostToolUseFailure'): ok(any('study_results.py' in h['command'] for x in H[e] for h in x['hooks']), f'registered on {e}')

if fails: print('FAILED:\n- ' + '\n- '.join(fails)); sys.exit(1)
print('ok')

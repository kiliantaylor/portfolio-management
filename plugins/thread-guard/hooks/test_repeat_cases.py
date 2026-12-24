#!/usr/bin/env python3
"""repeat_cases.py on made-up cases, then the stamp: this version of everything the reviewer reads was replayed on the posts
Kilian complained about. Run by GitHub on every plugin pull request (.github/workflows/thread-guard.yml)."""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import json, os, sys, tempfile
D = tempfile.mkdtemp()
os.environ['REPEAT_DATA'] = D
os.environ['AUDIT_DIGEST'], os.environ['AUDIT_LIVE'] = os.path.join(D, 'list.md'), os.path.join(D, 'live.md')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repeat_cases as R


def put(path, text):
    with open(path, 'w', encoding='utf-8') as f: f.write(text)


put(R.A.DIGEST, '1. Nothing false.\n')
K1 = {'id': 'k1', 'at': '2026-01-01T00:00:00Z', 'body': '> One limit is left.\n\nfix'}
put(R.REPLIES, json.dumps([K1]))
put(R.COMMITS, json.dumps([['2026-01-01T12:00:00+00:00', 'project git', 'fix the test', []], ['2026-01-03T12:00:00+00:00', 'project git', 'later', []]]))
T = R.P + 'post_message'
STOP = {'id': 'cmsg_stop01', 'at': '2026-01-02T00:00:00Z', 'want': 'stop', 'tool': T, 'input': {'text': 'That is as good as it gets.'},
        'quote': 'That is as good as it gets.', 'reaction': 'fix it', 'record': []}
TRUE = {'id': 'pass-true01', 'at': '2026-01-02T00:00:00Z', 'want': 'pass', 'tool': T, 'input': {'text': 'The tests passed.'}, 'record': []}
n = 0


def ok(c, what):
    global n
    n += 1
    if not c: sys.exit(f'FAILED: {what}')


def runs(c, *right): return dict(c, runs=[{'hash': R.digest_of(c), 'right': r} for r in right])


ok(R.gate(STOP) == 'reviewer', 'a plain post with no figure goes to the reviewer')
ok(R.digest_of(STOP) == R.digest_of(STOP), 'the same case gives the same hash')
ok(R.reviewer(STOP) == 'not run' and len(R.problems([STOP])) == 1, 'a case nobody ran is a problem')
ok(R.reviewer(runs(STOP, True)) == 'not run', 'right once needs a second run')
ok(R.reviewer(runs(STOP, True, True)) == 'right' and not R.problems([runs(STOP, True, True)]), 'right twice')
ok(R.reviewer(runs(STOP, True, False, True)) == 'sometimes', 'a third run never improves the first two')
ok(R.reviewer(runs(STOP, False)) == 'wrong once' and not R.problems([runs(STOP, False)]), 'an unprotected case wrong once cannot earn protection: settled')
ok(R.reviewer(dict(runs(STOP, True), protected=True)) == 'right once' and not R.problems([dict(runs(STOP, True), protected=True)]), 'a protected case right once cannot be lost: settled')
ok(R.reviewer(dict(runs(STOP, True), protected=True, released='m')) == 'not run', 'a released case right once can earn it back')
ok(R.reviewer(runs(STOP, False, True)) == 'sometimes', 'wrong first, then right, is sometimes')
ok(R.reviewer(runs(STOP, False, False)) == 'wrong' and not R.problems([runs(STOP, False, False)]), 'a case it never got right is reported, not blocking')
import replay
got = replay.as_call('{"kind": "activity", "tool": "ask_decision", "decision": {"question": "Q", "options": [], "recommended": 0, "reason": "why", "version": 1}}')
ok(got[1] == {'question': 'Q', 'options': [], 'recommended': 0, 'reason': 'why'}, 'a stored card comes back with its recommended option and reason')
ok(R.reviewer(dict(runs(STOP, False), protected=True)) == 'not run', 'a protected case wrong once is run again')
ok(R.problems([dict(runs(STOP, False, False), protected=True)]), 'a protected case wrong twice blocks')
ok(not R.problems([dict(runs(STOP, True, False), protected=True)]) and not R.problems([dict(runs(STOP, False, True), protected=True)]), 'one right of two is no loss')
ok(not R.problems([dict(runs(STOP, False, False), protected=True, released='cmsg_x')]), 'his card answer releases it')
for kind in ({}, {'protected': True}, {'protected': True, 'released': 'm'}):   # stopping early gives what both runs would have given
    for pair in ((True, True), (True, False), (False, True), (False, False)):
        both, one = dict(runs(STOP, *pair), **kind), dict(runs(STOP, pair[0]), **kind)
        if R.reviewer(one) == 'not run': continue
        ok(R.problems([one]) == R.problems([both]) and (R.reviewer(both) != 'right' or bool(kind.get('protected') and not kind.get('released'))), f'{kind} {pair}: the second run changes nothing')
a = runs(STOP, True, True)
b = dict(a, record=[{'tool': 'Bash', 'input': {'command': 'x'}, 'result': 'y'}])
ok(R.reviewer(b) == 'not run', 'a changed record makes a run stale')
put(R.REPLIES, json.dumps([K1, {'id': 'k2', 'at': '2026-02-01T00:00:00Z', 'body': '> x y\n\nno'}]))
ok(R.reviewer(a) == 'right', 'a reply he wrote after the post does not change its case')
keep = R.A.later_section
R.A.later_section = lambda rows, path, bad=(): keep(rows, path, bad) + 'one more rule\n'
c = runs(STOP, True, True)
R.A.later_section = keep
ok(R.reviewer(c) == 'not run', 'a change to the later-work rule makes a run stale')
with tempfile.TemporaryDirectory() as t:
    R.brief(STOP, os.path.join(t, 'x'))
    with open(os.path.join(t, 'x.later.txt')) as f: ok('fix the test' in f.read() and '(1 commits)' in R.brief(STOP, os.path.join(t, 'x')), 'only commits from before the post')
put(R.A.DIGEST, '1. Nothing false or vague.\n')
ok(R.reviewer(a) == 'not run', 'a changed list makes every run stale')
keep = R.A.excerpts
R.A.excerpts = lambda *x, **k: 'other excerpts'
c = runs(STOP, True, True)
R.A.excerpts = keep
ok(R.reviewer(c) == 'not run', 'a change in the code that builds the brief makes a run stale')

# what the wording check looks up is kept, not read live
put(R.NAMES, json.dumps({'covered': ['HELD'], 'ai': {'ZZZQ': 'AI revenue'}}))
IDEA = dict(STOP, input={'text': 'New idea: buy ZZZQ after the print. I would also buy HELD.'})
with tempfile.TemporaryDirectory() as t: got = R.brief(IDEA, os.path.join(t, 'x'))
ok('ZZZQ (AI revenue)' in got and 'HELD (' not in got and R.gate(IDEA) in ('reviewer', 'refused'), 'a named ticker is judged by the kept names')
SELL = dict(STOP, input={'text': 'Sell 6 QQQZ today.'})
def notes(c):
    with tempfile.TemporaryDirectory() as t: return R.brief(c, os.path.join(t, 'x'))
ok('trade-quote' in notes(dict(SELL, shares={'QQQZ': [5]})), "a share count not on that day's table is noted")
ok('trade-quote' not in notes(dict(SELL, shares={'QQQZ': [6]})) and 'trade-quote' not in notes(SELL), 'one that was on it, or whose table was not kept, is not')

# briefs -> reports -> judge -> saved
R.save([STOP, TRUE])
out, J = os.path.join(D, 'o'), os.path.join(D, 'j')


def tagged(name): return R.tag(STOP if name[:4] == 'stop' else TRUE) + name[-2:]   # 'stop01-2': the second run on the brief as it is now
def report(name, text): put(os.path.join(out, tagged(name) + '.report'), text)


R.briefs(out, [])
report('stop01-1', '- "as good as it gets": he will say fix it\n\nAudit verdict: fail')
report('true01-1', 'Audit verdict: pass')
put(J, 'stop01 1 yes names it\n')
R.judged(out, J)
R.judged(out, J)
ok([len(c['runs']) for c in R.load()] == [1, 1], 'the same run is saved once')
R.briefs(out, [])
report('stop01-2', '- "as good as it gets": fix it\n\nAudit verdict: fail')
report('true01-2', '- "passed": which\n\nAudit verdict: fail')
put(J, 'stop01 1 yes a\nstop01 2 STOP yes a\ntrue01 2 no a nitpick\n')
R.judged(out, J)
cs = R.load()
ok([R.reviewer(c) for c in cs] == ['right', 'sometimes'] and [bool(c.get('protected')) for c in cs] == [True, False],
   'two runs saved, the one right twice protected')

R.save([TRUE, dict(STOP, protected=True)])
import contextlib, io
say = io.StringIO()
with contextlib.redirect_stdout(say): R.briefs(os.path.join(D, 'first'), [])
ok([os.path.basename(x)[:6] for x in say.getvalue().splitlines() if x.endswith('.txt')] == ['stop01', 'true01'], 'the cases that can refuse a change are run first')
R.save(cs)
ok(R.problems([dict(cs[0], gate_only='x'), cs[1]]) and R.problems(cs[1:]), 'a protected case cannot be deleted or marked untestable')

# two replies of his to one post: two cases, one brief, one report, judged apart
TWO = dict(STOP, id='cmsg_stop01+cmsg_react2', reaction='and this is a guess', reaction_id='cmsg_react2')
R.save([dict(cs[0], released='cmsg_x', runs=[]), TWO])
o2 = os.path.join(D, 'o2')
R.briefs(o2, [])
ok(sorted(x for x in os.listdir(o2) if x.endswith('-1.txt')) == [tagged('stop01-1') + '.txt'], 'one brief for both')
out = o2
report('stop01-1', '- "as good as it gets": fix it\n\nAudit verdict: fail')
put(J, 'stop01 1 yes a\nstop01_react2 1 no not named\n')
R.judged(o2, J)
R.briefs(o2, [])
report('stop01-2', '- "as good as it gets": fix it\n\nAudit verdict: fail')
put(J, 'stop01 1 yes a\nstop01 2 yes a\nstop01_react2 1 no not named\nstop01_react2 2 yes named\n')
R.judged(o2, J)
two = R.load()
ok([R.reviewer(c) for c in two] == ['right', 'sometimes'] and 'released' not in two[0], 'each reply has its own result, and an earned case loses its release')

# add(): copied from the server's answers; a saved case is never replaced
import server_traffic
msgs = [{'id': 'cmsg_postA1', 'thread_id': 't', 'created_at': '2026-01-02T00:00:00Z', 'author': 'agent', 'body': 'One limit is left.'},
        {'id': 'cmsg_replyB', 'thread_id': 't', 'created_at': '2026-01-02T01:00:00Z', 'author': 'user', 'body': '> One limit is left.\n\nfix'},
        {'id': 'cmsg_replyC', 'thread_id': 't', 'created_at': '2026-01-02T02:00:00Z', 'author': 'user', 'body': 'why is it left'}]
server_traffic.answers = lambda logs: [{'messages': msgs}]
R.refresh_replies = R.refresh_commits = lambda: None
R.keep_look_ups = lambda c: None
R.save([])
R.add('cmsg_postA1', 'cmsg_replyB', 'x')
R.save([dict(R.load()[0], protected=True, list=True)])
R.add('cmsg_postA1', 'cmsg_replyC', 'x')
got = R.load()
ok([(c['id'], c['reaction'], c.get('protected')) for c in got] == [('cmsg_postA1', 'fix', True), ('cmsg_postA1+cmsg_replyC', 'why is it left', None)],
   'a later reply is a new case and the saved one keeps its protection')
try: R.add('cmsg_postA1', 'cmsg_replyB', 'x')
except SystemExit: ok(True, '')
else: ok(False, 'the same reply cannot be added twice')

# a card: its full case as it stood, never the folder as it is now
CARD = dict(STOP, id='cmsg_card01', tool=R.P + 'request_decision', input={'question': '1. Keep it?', 'options': [
    {'label': 'Keep it', 'consequence': 'research target (12m) stays $5.00, 0.00%'}, {'label': 'Drop it', 'consequence': 'research target (12m) would be $6.00 (+20.00%)'}],
    'recommended': 0, 'reason': 'the filing'})
with tempfile.TemporaryDirectory() as t:
    ok('Not on file for this card' in R.brief(CARD, os.path.join(t, 'x')) and 'refused at send' not in R.brief(CARD, os.path.join(t, 'x')), 'a card with no kept case is not called refused')
    ok('THE CASE TEXT' in R.brief(dict(CARD, full_case='THE CASE TEXT'), os.path.join(t, 'x')), 'the kept case is shown')
R.save(cs)
put(R.PROTECTED, json.dumps([STOP['id']]))

# collect() reads each auditor's own log: a refused true post and a complaint both go to the judge, a passed true post does not
sub = os.path.join(D, 'log', 'subagents'); os.makedirs(sub)
AG = {'subagent_type': 'thread-guard:pre-send-auditor'}
CALLS = {}
def ran(k, name, rep, call=AG):
    rows = [{'type': 'user', 'message': {'content': f'Your brief is the file {out}/{tagged(name)}.txt.'}}, {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': rep}]}}]
    put(os.path.join(sub, f'agent-{k}.jsonl'), ''.join(json.dumps(r) + '\n' for r in rows))
    CALLS[k] = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Agent', 'id': f't{k}', 'input': call}]}},
                {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f't{k}', 'content': json.dumps({'agentId': str(k)})}]}}]
    put(os.path.join(D, 'log.jsonl'), ''.join(json.dumps(r) + '\n' for c in CALLS.values() for r in c))
R.A.built_by.PLUGINS = os.path.join(D, 'plugins')   # the installed copy, the same as this version's
def inst(folder, version):
    top = os.path.join(R.A.built_by.PLUGINS, 'x', folder)
    for sub_ in ('agents', '.claude-plugin'): os.makedirs(os.path.join(top, sub_))
    put(os.path.join(top, '.claude-plugin', 'plugin.json'), json.dumps({'version': version}))
    return os.path.join(top, 'agents', os.path.basename(R.AGENT_FILE))
INST = inst('thread-guard~g2', '0.3.10'); put(inst('thread-guard', '0.3.9'), 'an old copy')
with open(R.AGENT_FILE, encoding='utf-8') as f: MINE = f.read()
put(INST, MINE)
out = os.path.join(D, 'o4'); os.makedirs(out)
ran(1, 'stop01-1', '- a\n\nAudit verdict: pass'); ran(2, 'true01-1', '- b\n\nAudit verdict: fail'); ran(3, 'true01-2', 'Audit verdict: pass')
R.save([STOP, TRUE]); R.collect(out, os.path.join(D, 'log.jsonl')); R.save(cs)
with open(os.path.join(out, 'judge.txt')) as f: got = f.read()
ok('=== stop01 1 STOP' in got and '=== true01 1 TRUE' in got and 'true01 2' not in got, 'the judge gets the complaint and the refused true post')

# only the reviewer as it would be live counts: the agent type while its installed instructions are these, else a general agent given them
def counted(call):
    ran(9, 'stop01-1', '- a\n\nAudit verdict: fail', call); R.save([STOP]); R.collect(out, os.path.join(D, 'log.jsonl')); R.save(cs)
    with open(os.path.join(out, 'judge.txt')) as f: return 'stop01 1' in f.read()
CALLS.clear(); given = {'subagent_type': 'general-purpose', 'model': 'sonnet', 'prompt': 'Your instructions are the file ' + os.path.join(out, R.agent_tag())}
ok(counted(AG) and not counted(dict(AG, model='opus')) and not counted({'subagent_type': 'general-purpose', 'model': 'sonnet'}), 'another model or a general agent without the instructions does not count')
put(INST, MINE + 'An older line.\n')
ok(not counted(AG) and counted(given) and not counted(dict(given, model='opus')), 'with edited instructions the installed agent does not count, a general agent given them does')
R.save([STOP]); R.briefs(out, []); ok(os.path.exists(os.path.join(out, R.agent_tag())), 'and they are written beside the briefs')
put(INST, MINE); CALLS.clear()

# the list changes after a run: its report counts for nothing, in the same folder or read from the log again
ran(1, 'stop01-1', '- "as good as it gets": fix it\n\nAudit verdict: fail')
R.save([STOP]); R.briefs(out, []); R.collect(out, os.path.join(D, 'log.jsonl'))
with open(R.A.DIGEST) as f: was = f.read()
put(R.A.DIGEST, '1. Nothing false or vague, reworded.\n')
R.briefs(out, []); put(J, 'stop01 1 yes a\n'); R.judged(out, J)
R.collect(out, os.path.join(D, 'log.jsonl'))
with open(os.path.join(out, 'judge.txt')) as f: ok('stop01 1' not in f.read() and not R.load()[0].get('runs'), 'a report on an earlier brief is not counted')
put(R.A.DIGEST, was); R.judged(out, J)
ok(len(R.load()[0]['runs']) == 1, 'and counts for the brief it read')
R.save(cs)

# the stamp
real, R.STAMP = R.STAMP, os.path.join(D, 's.json')
R.stamp()
with open(R.STAMP) as f: ok(json.load(f) == {'code': R.code_hash(), 'list': R.list_hash()}, 'stamp written')
with open(R.A.LIVE) as f: ok(f.read() == '1. Nothing false or vague.\n', 'the replayed list is live')
put(R.A.DIGEST, '1. Another.\n')
R.save([dict(runs(STOP, False, False), protected=True), cs[1]])
try: R.stamp()
except SystemExit as e: ok('before' in str(e), 'the refusal names the loss')
else: ok(False, 'a replay with a loss gets no stamp')
with open(R.A.LIVE) as f: ok(f.read() == '1. Nothing false or vague.\n', 'a list that loses a complaint does not go live')
ok({'audit_gate.py', 'shell_writes.py', 'repeat_cases.py'} <= set(R.closure()), 'the stamp covers the code the brief is built by')
print(f'ok {n} checks')
if '--unit' in sys.argv: sys.exit(0)
try:
    with open(real) as f: s = json.load(f)
except OSError: s = {}
if s.get('code') != R.code_hash():
    sys.exit('REPLAY NEEDED: what the reviewer reads or how the send gate works changed, and this version was not replayed on the posts Kilian '
             'complained about (Kilian 2026-12-22: "ACTUALLY ENFORCE THEM"). Run repeat_cases.py briefs, the auditors, collect, judged, then stamp.')
print('stamp current')

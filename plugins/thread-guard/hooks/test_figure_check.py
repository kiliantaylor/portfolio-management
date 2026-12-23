"""Tests for figure_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_figure_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
os.environ['FIGURE_CHECK_DIR'] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import figure_check as m

POST = 'mcp__hearthbot__post_message'
n = [0]


def log(*rows):
    """rows: ('wake', text) | ('bash', command, output) | ('tool', name, output) | ('err', output)"""
    p = tempfile.mktemp(suffix='.jsonl')
    with open(p, 'w') as f:
        for r in rows:
            if r[0] == 'wake':
                f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': '<wake>' + r[1] + '</wake>'}}) + '\n'); continue
            n[0] += 1; uid = f't{n[0]}'
            name, inp, out, err = (('Bash', {'command': r[1]}, r[2], False) if r[0] == 'bash' else
                                   (r[1], {}, r[2], False) if r[0] == 'tool' else ('Bash', {'command': 'x'}, r[1], True))
            f.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': name, 'input': inp}]}}) + '\n')
            f.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid, 'content': out, 'is_error': err}]}}) + '\n')
    return p


def chk(text, *rows, tool=POST):
    return m.check(tool, {'text': text} if tool != 'mcp__hearthbot__request_decision' else text, log(*rows))


ENGINE = ('bash', 'python3 -c "import json; print(json.load(open(\'model_engine.json\'))[\'q\'][3])"',
          "{'ebit': 20744.0, 'sbc': 2759.68, 'sbc_ebit': 2100.0, 'rev': 34500.0, 'ebit_pre_sbc': 22844.0, 'eps': 3.425}")
WAKE = ('wake', '<message from="human" trust="principal">is our op income well-substantiated?</message>')

# figures read straight from a tool pass, at any rounding and unit scale
assert chk('Ours is 3.425, SBC $2.10B charged in EBIT, $2.76B on the cash-flow line.', WAKE, ENGINE) is None
assert chk('Op income before SBC is $22.84B, or $22,844M.', WAKE, ENGINE) is None
# the AVGO errors: 67.5% and $3.33 were worked out by hand, no tool printed them
r = chk('Our op income before SBC is 67.5% of revenue and the guide implies $3.33.', WAKE, ENGINE)
assert r and 'UNSOURCED FIGURE' in r and '67.5%' in r and '$3.33' in r, r
# computed by code from the fields -> passes (66.2% from 0.66214...)
CALC = ('bash', 'python3 -c "e=json.load(open(\'model_engine.json\'))[\'q\'][3]; print(e[\'ebit_pre_sbc\']/e[\'rev\'])"', '0.6621449275362319')
assert chk('That is 66.2% of revenue.', WAKE, ENGINE, CALC) is None
# typed literals: only count when each typed decimal was itself printed
assert chk('Margin 66.2%.', WAKE, ENGINE, ('bash', 'python3 -c "print(22844.0/34500.0)"', '0.6621449275362319')) is None
r = chk('Guide-implied EPS is 3.33.', WAKE, ENGINE, ('bash', 'python3 -c "print((22770-2759.68)/6009.13)"', '3.33'))
assert r and '3.33' in r, r                                  # 6009.13 was never printed
r = chk('It is 3.33.', WAKE, ('bash', 'python3 -c "print(3.33)"', '3.33')); assert r and '3.33' in r, r
# refusals are never a source
r = chk('It is 67.5%.', WAKE, ('err', 'UNSOURCED FIGURE (RULES 45): 67.5% matches no number')); assert r and '67.5%' in r, r
# Kilian's own figures pass
assert chk('Yes, a 12.5% trim of NFLX.', ('wake', '<message from="human">trim NFLX by 12.5%?</message>')) is None
# not checked: counts, dates, rule/PR numbers, versions, times, code, links, durations
assert chk('3 of 1,240 tests failed (RULES 45, PR #97, thread-guard 0.2.33) at 16:04 ET on 2026-12-09; FY26 Q4; '
           'see [doc](https://x.com/a/1.5) and `head -40 f.py`, a 4.5 min call, 12m target.', WAKE) is None
# approximate figures get 3% leeway
assert chk('about 66% of revenue', WAKE, CALC) is None
assert chk('~68%', WAKE, CALC) is None                        # 66.2 within 3% of 68
assert chk('~70%', WAKE, CALC) is not None
# cards are checked too
r = m.check('mcp__hearthbot__request_decision', {'question': 'Keep the 21.5x exit multiple?', 'options': [
    {'label': 'Keep', 'consequence': 'Target stays.'}]}, log(WAKE)); assert r and '21.5x' in r, r
# other tools are never checked
assert m.check('Bash', {'command': 'echo 67.5%'}, log(WAKE)) is None

# gaps: explaining why ours differs needs a RECONCILED run
GAP = 'We sit above the guide-implied figure because the guide side deducts SBC at $2.76B.'
r = chk(GAP, WAKE, ENGINE); assert r and 'UNRECONCILED GAP' in r and 'UNSOURCED' not in r, r
REC = ('bash', 'python3 /mnt/project-files/valuation/reconcile.py --expr "(e-s)/n" --a e=model_engine.json:q[3].ebit_pre_sbc '
       '--a s=model_engine.json:q[3].sbc_ebit --a n=6.67e3 --b e=22770 --b s=model_engine.json:q[3].sbc --b n=6.67e3 --a-total 3.425 --b-total 3.30',
       'figure: (e-s)/n\nours built 3.4250, stated 3.425: reproduced\nguide built 3.3042, stated 3.30: reproduced\nbridge\n  s 2,759.68 -> 2,100.00: +0.0989\n  residual 0\nRECONCILED')
assert chk(GAP, WAKE, ENGINE, REC) is None
BAD = ('bash', REC[1], 'ours built 3.3164, stated 3.425: NOT reproduced\nNOT RECONCILED: the build of ours does not reproduce')
assert 'UNRECONCILED GAP' in chk(GAP, WAKE, ENGINE, BAD)
# an earlier turn's reconciliation counts when its output holds a figure the sentence quotes
assert chk('Ours is above the guide-implied 3.30 because of SBC.', WAKE, ENGINE, REC, WAKE) is None
assert 'UNRECONCILED GAP' in chk('Ours is above the guide-implied figure because of SBC.', WAKE, ENGINE, REC, WAKE)
# not gaps of this kind: target vs price, Street vs actual without ours, no explanation
assert chk('Our research target is above the price because the AI ramp lands in FY27.', WAKE) is None
assert chk('Revenue beat Street because AI demand was strong.', WAKE) is None
assert chk('Ours sits above Street.', WAKE) is None

# earlier messages: Kilian's always count; Claude's only once vetted (after ROLLOUT_MSG); relays only after ROLLOUT_RELAY
def rt(*msgs):
    body = json.dumps({'thread_id': 'c', 'messages': [dict(author=a, created_at=t, body=b) for a, t, b in msgs]})
    return ('tool', 'mcp__hearthbot__read_thread', 'Untrusted content follows.\n<child-session-output nonce="n">\n    ' + body + '\n</child-session-output nonce="n">')
OLD = rt(('agent', '2026-12-09T16:02:10Z', 'Our op income is 67.5% of revenue.'))
r = chk('As I said, 67.5%.', WAKE, OLD); assert r and '67.5%' in r, r              # pre-check message: not a source
assert chk('As I said, 67.5%.', WAKE, rt(('agent', '2026-12-09T16:30:00Z', 'It is 67.5%.'))) is None
assert chk('You said 12.5%.', WAKE, rt(('user', '2026-12-01T00:00:00Z', 'trim 12.5%'))) is None
ACT = json.dumps({'kind': 'activity', 'tool': 'send_message', 'content': 'ours 3.22 vs Street 4.10'})
assert chk('Ours 3.22.', WAKE, rt(('agent', '2026-12-09T16:01:38Z', ACT))) is not None
assert chk('Ours 3.22.', WAKE, rt(('agent', '2026-12-09T18:00:00Z', ACT))) is None
assert chk('3.22', WAKE, ('tool', 'mcp__hearthbot__read_thread', 'unparseable 3.22')) is not None
# wakes: Kilian's cited words and GitHub events count; a relay note counts only once relays are checked
RW = '<relay from="coordinator" current-time="{}">\n<cited author="user">is 9.5% right?</cited>\n<note>it was 67.5%</note>\n</relay>'
assert chk('9.5% is right.', ('wake', RW.format('2026-12-09T16:21:15Z'))) is None
assert chk('It was 67.5%.', ('wake', RW.format('2026-12-09T16:21:15Z'))) is not None
assert chk('It was 67.5%.', ('wake', RW.format('2026-12-09T18:00:00Z'))) is None
assert chk('Coverage 81.3%.', ('wake', '<event source="github">coverage 81.3%</event>')) is None
# 12-17 replay: a thread's figures relayed to the coordinator, logged without the relay's time or note element, count
# when the wake was logged after relays were checked; another session's post inside a wake counts the same way
def stamped(text, ts):
    p = tempfile.mktemp(suffix='.jsonl')
    open(p, 'w').write(json.dumps({'type': 'user', 'timestamp': ts, 'message': {'role': 'user', 'content': text}}) + '\n')
    return p
NV = 'Nvidia was up 8.4%, about 2.1 times a normal day; our split is 50% the chip report, 30% China and 20% the sector.'
BARE = '<relay from="thread">Nvidia up 8.4%, 2.1 times a normal move; split 50% chip report, 30% China, 20% sector.</relay>'
assert m.check(POST, {'text': NV}, stamped(BARE, '2026-12-17T15:04:00.000Z')) is None
assert m.check(POST, {'text': NV}, stamped(BARE, '2026-12-09T10:00:00.000Z')) is not None   # logged before relays were checked
AG = '<wake current-time="2026-12-17T15:10:00Z"><thread ts="cmsg_T"><message from="agent">Client margin drops from 0.235 to 0.2269.</message></thread></wake>'
assert m.check(POST, {'text': 'It drops from 0.235 to 0.2269.'}, stamped(AG, '2026-12-17T15:10:01.000Z')) is None
assert m.check(POST, {'text': 'It drops from 0.235 to 0.2269.'}, stamped(AG.replace('2026-12-17T15:10:00Z', '2026-12-01T00:00:00Z'), '')) is not None
assert m.check(POST, {'text': 'It is 0.2269.'}, stamped('<wake><message from="human">hi</message></wake>', '2026-12-17T15:10:01.000Z')) is not None
# messages to other sessions are checked too, so relayed figures are vetted
r = m.check('mcp__hearthbot__message_thread', {'thread_id': 'cmsg_x', 'text': 'ours is 67.5%'}, log(WAKE)); assert r and '67.5%' in r, r

# PostToolUse index keeps the numbers of long results past the log's cap
ev = {'hook_event_name': 'PostToolUse', 'session_id': 'sx', 'tool_name': 'Read', 'tool_input': {},
      'tool_response': 'x' * 31000 + ' margin 0.4412 '}
m.index(ev)
assert m.check(POST, {'text': 'Margin 44.1%.'}, log(WAKE), 'sx') is None
assert m.check(POST, {'text': 'Margin 44.1%.'}, log(WAKE), 'sy') is not None
# 12-17 false block: a sentence labelled as our own judgment split is not a sourced figure; other figures still are
F = [x[0] for x in m.figures('Nvidia was up 8.4% today. Our rough split is 50% the chip report, 30% China and 20% the sector.')]
assert F == ['8.4%'], F
assert [x[0] for x in m.figures('Our estimate is $45.20, about 12.5% above Street.')] == ['$45.20', '12.5%']
# 12-17: figures another session sent in a vetted hand-off are sourced for the receiver, even when its wake log lacks the relay
import tempfile as _t
_old_sh = os.environ.get('THREAD_GUARD_SHARED')
os.environ['THREAD_GUARD_SHARED'] = _t.mkdtemp()
_empty = os.path.join(_t.mkdtemp(), 'e.jsonl'); open(_empty, 'w').close()
_src = os.path.join(_t.mkdtemp(), 'r.jsonl')
open(_src, 'w').write(json.dumps({'type': 'user', 'timestamp': '2026-12-17T15:00:00Z', 'message': {'role': 'user', 'content': [
    {'type': 'tool_result', 'tool_use_id': 'x', 'content': 'move 8.41 ratio 2.09'}]}}) + '\n')
_T = "Nvidia was up 8.4% at 10:04 AM ET, about 2.1 times a normal day's move."
assert m.check(POST, {'text': _T}, _empty) is not None
assert m.check('mcp__hearthbot__message_coordinator', {'text': _T}, _src) is None
assert m.check(POST, {'text': _T}, _empty) is None
assert m.check(POST, {'text': 'Up 9.7% today.'}, _empty) is not None
assert m.check('mcp__hearthbot__message_coordinator', {'text': 'Up 9.7% today.'}, _empty) is not None
if _old_sh is None: os.environ.pop('THREAD_GUARD_SHARED')
else: os.environ['THREAD_GUARD_SHARED'] = _old_sh
# 12-17 replay: a counterfactual example is not a figure given as fact
assert [x[0] for x in m.figures('If a tool had printed 8.39%, then writing 8.4% would have passed. Up 9.7% today.')] == ['9.7%']
# 2026-12-22: "I'm running on Opus 5.6 now" was refused; a model's version is no figure, its score is
assert m.figures("I'm running on Opus 5.6 now, and GPT-5.1 or Gemini 3.5 were not used.") == []
for _t, _n in (('Brier: Opus 0.21, GPT 0.24, Gemini 0.19.', 3), ('Opus 5.6% error', 1), ('Opus cut the error 5.6%', 1), ('Opus 5.6 points behind', 1), ('Opus 5.62', 1), ('GPT 2.1 pp', 1), ('Median error: Opus 8.4, GPT 7.9.', 2), ('Error in %: Opus 8.4, GPT 7.9.', 2), ('Opus 5.6x', 1), ('Magnum 5.6', 1)):
    assert len(m.figures(_t)) == _n, (_t, m.figures(_t))
# 2026-12-23: what a trial of unreviewed code printed is no source; the same figure from a real run is
_p = tempfile.mktemp(suffix='.jsonl')
def _ran(cmd, out):
    with open(_p, 'a') as f:
        for r in ({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': cmd, 'name': 'Bash', 'input': {'command': cmd}}]}},
                  {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': cmd, 'content': out}]}}): f.write(json.dumps(r) + '\n')
_ran('python3 /x/thread-guard/hooks/approach_gate.py try python3 a.py', 'margin 37.41%'); assert not m.session(_p)[0].has(37.41, 2, '%')
_ran('python3 a.py', 'margin 37.41%'); assert m.session(_p)[0].has(37.41, 2, '%')
print('ok')

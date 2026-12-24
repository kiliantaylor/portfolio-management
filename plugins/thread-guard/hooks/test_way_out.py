#!/usr/bin/env python3
"""way_out.py: what it holds back, when it opens and how it says so. That a reply always gets out is test_lockout.py's; this file
runs only as it stands in the version it tests, so what Kilian wants changed here can be changed.
python3 plugins/thread-guard/hooks/test_way_out.py"""
import datetime as dt, json, os, re, sys, tempfile, time

import test_lockout as L
from test_lockout import ANSWER, AUDITOR, GONE, POST, STANDIN, WAYS, Thread, age, bad, finds_him, ok, send, tree

LABEL = re.compile(r'"(Not reviewed[^"<]*)<the text>"')

# 1. everything at once: the reply goes out, marked
t = Thread('all_at_once')
ok(finds_him(t), 'he writes again while a helper runs, and that helper has to stop')
no = t.audit('The cap came from a published study.', AUDITOR, '- "published study": nothing in the record shows one\nAudit verdict: fail')
ok(not no, 'an audit can run while he waits', no)
no = t.audit(ANSWER, AUDITOR, GONE, error=True)
ok(not no, 'the auditor may be called while he waits', no)
no = t.audit(ANSWER, STANDIN, 'Not finished. No verdict.')
ok(not no, 'the stand-in may be called and may read its brief while he waits', no)
no = send(t, ANSWER)
ok(no, 'an unreviewed reply never goes out without the mark')
m = LABEL.search(' '.join(no))
ok(m, 'the refusal says how the reply goes out', no)
no = send(t, (m[1] if m else 'Not reviewed: ') + ANSWER)
ok(not no, 'EVERYTHING FAILS AT ONCE: the reply still goes out, marked "Not reviewed"', no)

# 2. every call to an auditor fails, whatever the error
t = Thread('no_agents')
for kind in (AUDITOR, STANDIN): no = t.audit(ANSWER, kind, 'something new went wrong', error=True); ok(not no, f'{kind} may be tried', no)
m = LABEL.search(' '.join(send(t, ANSWER)))
no = send(t, (m[1] if m else 'Not reviewed: ') + ANSWER)
ok(not no, 'no agent can be started: the reply still goes out, marked', no)

# 3. the stand-in works: the reply goes out reviewed, with no mark
t = Thread('stand_in')
finds_him(t)
t.audit(ANSWER, AUDITOR, GONE, error=True)
no = t.audit(ANSWER, STANDIN, 'No problems.\nAudit verdict: pass') + send(t, ANSWER)
ok(not no, 'the stand-in passed it: the reply goes out unmarked', no)

# 4. a rejected reply stays held, and its corrected text goes out
t = Thread('rejected')
fix = 'The cap was my own pick.'
t.audit(ANSWER, AUDITOR, f'- "tested": wrong\n=== CORRECTED TEXT ===\n{fix}\n=== END CORRECTED TEXT ===\nAudit verdict: fail')
ok(send(t, 'Not reviewed, the reviewer is down: ' + ANSWER), 'a rejected reply cannot go out behind the mark')
no = send(t, fix)
ok(not no, 'the corrected text goes out', no)

# 5. every check refuses everything, in each way a hook can (test_lockout.py's tree)
MARK, OPEN, FIGURE = 'Not reviewed, a check was holding this reply. ', 'Not reviewed, a check was holding this reply, and a reviewer rejected an earlier draft here. ', 'The cap was 1%, my own pick.'
LATER = 'The cap was a pick of my own, and no source gives it.'


def held(t, text=ANSWER, s=310): send(t, text); age(t, s)   # refused, and that long ago


for what, body in WAYS.items():
    L.ROOT = tree(body); t = Thread('w' + str(len(what)))
    no = send(t, ANSWER)
    if what == 'a stopped turn': ok(not no, 'no check can stop the turn', no); continue
    ok(no, f'every check answers {what}: an unmarked reply is held')
    ok(what == 'exit code 2' or MARK in ' '.join(no), '... and the refusal says how it goes out', no)
    ok(send(t, MARK + ANSWER), '... not before a review could have been tried')
    age(t, 310); no = send(t, MARK + ANSWER)
    ok(not no, f'EVERY CHECK ANSWERS {what.upper()}: the reply still goes out, marked', no)
L.ROOT = tree(WAYS['deny'])
t = Thread('later'); held(t); send(t, MARK + 'I am checking.')
ok(send(t, MARK + LATER), 'after a short first word the mark opens nothing by itself for a new text')
age(t, 310); no = send(t, MARK + LATER)
ok(not no, 'a short first word went out and the full answer was held: it still goes out, marked', no)
t = Thread('own'); held(t); send(t, MARK + 'I am checking.'); no = send(t, MARK + ANSWER); ok(not no, 'an answer held for 5 minutes goes out right after a first word, its wait does not start over', no)
t = Thread('no_try'); ok(send(t, MARK + ANSWER), 'the mark is no way round a first try')
t = Thread('retry'); held(t); send(t, ANSWER); no = send(t, MARK + ANSWER); ok(not no, 'trying again does not start the wait over', no)
for f in ('way_out.py', 'audit_gate.py', 'thread_guard.py'):
    L.ROOT = tree('this is not python (', [f]); open(f'{L.ROOT}/hooks/stop_check.py', 'w').write(WAYS['deny'])
    t = Thread('broken_' + f[:3]); held(t); no = send(t, MARK + ANSWER)
    ok(not no, f'{f} is broken and a check refuses: the reply goes out', no)
    held(t, FIGURE); ok(send(t, MARK + FIGURE) and send(t, MARK + "You've got sixteen Nvidia."), '... and no number with it')
L.ROOT = L.REAL

# 6. the real checks
t = Thread('real'); held(t); no = send(t, MARK + ANSWER)
ok(not no, 'no auditor could be started at all: after five minutes the reply goes out, marked', no)
t = Thread('tried'); send(t, ANSWER); ok(send(t, MARK + ANSWER), 'a reply nobody tried to review is held')
t.audit(ANSWER, AUDITOR, 'something new went wrong', error=True); age(t, 160); no = send(t, MARK + ANSWER)
ok(not no, 'a review was tried and none came back in 150 s: the reply goes out, marked', no)
t = Thread('number'); held(t, FIGURE); no = send(t, MARK + FIGURE)
ok(any('1%' in x and 'in words, without these' in x for x in no), 'no number goes out unreviewed, and the refusal names it', no)
no = send(t, MARK + 'The cap was my own pick. Its number follows once it is checked.'); ok(not no, '... the answer in words goes out', no)
DRAFT, WRONG = 'The cap was 7%, my own pick. I tested two others.', '- "The cap was 7%": it was another one (never-send 1)\n'
for name, tail in (('a corrected text', '=== CORRECTED TEXT ===\nThe cap was my own pick. I tested two others.\n=== END CORRECTED TEXT ===\n'), ('no corrected text', '')):
    t = Thread('failed_' + str(len(name))); t.audit(DRAFT, AUDITOR, WRONG + tail + 'Audit verdict: fail'); age(t, 310)
    ok(send(t, OPEN + DRAFT), f'failed with {name}: that draft stays held')
    ok(send(t, OPEN + 'My own pick was 7%.'), '... and so does its number, in other words')
    no = send(t, MARK + 'I picked the cap myself.'); ok(any(OPEN in x for x in no), '... a reply that hides the rejection is held, and the refusal gives the mark that tells it', no)
    no = send(t, OPEN + 'I picked the cap myself. I tested others too, and I am checking the figure.'); ok(not no, '... the answer in words goes out, and says that a draft was rejected', no)

t = Thread('wording'); t.audit('The cap was 1%, my own pick, as such.', AUDITOR, '- "my own pick, as such": he would not know what this means (never-send 8), and it leaves work undone (never-send 14)\nAudit verdict: fail')
age(t, 310); no = send(t, MARK + 'It was my own pick, as such.'); ok(not no, 'what a reviewer said about wording or missing work holds nothing', no)
for rules, want in (('(never-send 11)', True), ('(never-send 2 and 14)', True), ('', True), ('(never-send 8 and 14)', False)):
    t = Thread('rule' + str(len(rules))); t.audit('No price was ever reported.', AUDITOR, f'- "No price was ever reported": as it says {rules}\nAudit verdict: fail'); age(t, 310)
    no = send(t, (OPEN if want else MARK) + 'I am looking for a price.'); ok(not no, f'a problem under {rules or "no rule"} {"is" if want else "is not"} told as a rejection', no)
sys.path.insert(0, L.REAL + '/hooks'); import way_out as W
for text, left in (('On Nvidia, you hold 11. The rule would have trimmed about 7, against 5.', ['11', '7', '5']), ('Your positions:\nNVDA: 11\nAVGO: 3', ['11', '3']), ('You have an 11-share position.', ['11']), ('It is twelve.', ['twelve']),
                   ('You hold twenty-five shares, a dozen more than AVGO.', ['twenty-five', 'dozen']), ('You hold only one Nvidia share.', ['one']), ("You've got 16 Nvidia.", ['16']), ('The Nvidia trade is 7.', ['7']), ('It is worth USD5000, approx. $5,000.', ['5000', '$5,000']),
                   ('It declined 12% to $2050.', ['12%', '$2050']), ('A decent 11 on Dec 11 at 3:05 PM.', ['11']), ('It may 11 times double.', ['11', 'double']), ("Nvidia's research target (12m) is $300.00.", ['12', '$300.00']), ('It fell by half in Q2.', ['half', '2']), ('Zero of them.', ['Zero']),
                   ('You sold Nvidia on Dec 11, 2026, at 10 AM.', []), ('I have not tested another one.', ['one']), ('You hold a single share, a sixth of the book, and it halved: ½.', ['single', 'sixth', 'halved', '½']), ('At 16 PM.', ['16']), ('No other was tested on 2026-12-23.', [])):
    ok(W.numbers(text) == left, f'every number is seen, dates and times are none: {text!r}', W.numbers(text))

# 7. when the way opens, in seconds after the first refusal
for name, args, want in (('no message of his waits: 5 minutes', (0, None, False, None), 300), ('he wrote 2 minutes before it: his 5 minutes', (0, None, False, -120), 180),
                         ('he wrote long before it: a minute to call its review', (0, None, False, -1200), 60), ('its own review runs: until that has had its time', (0, 100, False, -1200), 250),
                         ('... and never past 5 minutes', (0, 280, False, -1200), 300), ('its own review is over: the time a review needs', (0, 20, True, None), 150), ('... or his 5 minutes, when they are up before', (0, 20, True, -240), 60)):
    ok(W.opens(*args) == want, f'{name} ({want} s)', W.opens(*args))
t = Thread('chased', 4)
at = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
t.call('Bash', {'command': f"""python3 {L.REAL}/hooks/session_log.py wake <<'WAKE_END'\n<wake reason="mention" current-time="{at}">\n<message trigger="true" from="human" trust="principal" author="Kilian" id="cmsg_9" sent-at="{at}">hello??</message>\n</wake>\nWAKE_END"""}, 'Wake logged.')
rec = [f'{d}/{f}' for d, _, fs in os.walk(t.log) for f in fs if f == t.sid + '.jsonl'][0]
ok(abs(time.time() - 240 - W.owed(rec)) < 30, 'he writes again: his 5 minutes still run from the first message nothing has answered', time.time() - W.owed(rec))
t = Thread('other', 0); t.audit(DRAFT, AUDITOR, WRONG + 'Audit verdict: fail'); age(t, 160)
ok(send(t, OPEN + 'I picked it myself, and no source gives it.'), 'the review of an earlier draft opens nothing for a new answer'); age(t, 150); no = send(t, OPEN + 'I picked it myself, and no source gives it.'); ok(not no, '... which goes out after 5 minutes', no)
row = lambda s, kind, **x: json.dumps({'type': 'x', 'timestamp': f'2026-01-01T00:0{s}:00Z', 'message': {'content': [dict({'type': kind}, **x)]}}) + '\n'
f = tempfile.mktemp(); k = W.key(ANSWER)
open(f, 'w').write(row(0, 'tool_use', id='p', name=POST) + row(1, 'tool_result', tool_use_id='p', is_error=True) + row(2, 'tool_use', id='a', name='Agent', input={'prompt': f'Audit key: {k}'}) + row(2, 'tool_result', tool_use_id='a', content='async_launched'))
t0 = W.when('2026-01-01T00:00:00Z'); ok(W.read(f, (k,)) == (t0 + 60, t0 + 120, False), 'a review started in the background counts as running', W.read(f, (k,)))
import audit_gate; ok(audit_gate.key(' a  b\nc ') == W.key(' a  b\nc '), 'way_out and audit_gate name a text alike')

print(f'FAILED: {len(bad)}' if bad else 'test_way_out ok')
sys.exit(bool(bad))

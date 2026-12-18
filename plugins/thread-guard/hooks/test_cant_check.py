#!/usr/bin/env python3
"""Tests for cant_check.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_cant_check.py)."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cant_check as C, weak_spot_check as WS, wording_check as W


def session(reviews):
    """A session log with one Agent call per (prompt, report), the way the session log records them."""
    d = tempfile.mkdtemp(); main = os.path.join(d, 's.jsonl'); os.makedirs(os.path.join(d, 's', 'subagents'))
    with open(main, 'w') as f:
        for n, (prompt, report) in enumerate(reviews):
            aid, uid = f'a{n}x', f'toolu_{n}'
            f.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': 'Agent',
                    'input': {'description': 'Reviewer', 'prompt': prompt + '\nEnd with "Reviewer verdict: way found: <how>" or "Reviewer verdict: no way found".'}}]}}) + '\n')
            f.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid,
                    'content': json.dumps({'status': 'async_launched', 'agentId': aid})}]}}) + '\n')
            if report is None: continue
            with open(os.path.join(d, 's', 'subagents', f'agent-{aid}.jsonl'), 'w') as g:
                g.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'SubagentHandback',
                        'input': {'message': report}}]}}) + '\n')
    return main


PROB = ('Goal: make the record of Kilian\'s messages impossible to forge for a session: entries signed with a secret, a server '
        'lookup at check time, a stronger guard on writes to the record.')
CLAIM = 'The record of his messages cannot be made unforgeable from inside a session.'
TRIED = ('\nTried: signing entries with a secret failed because the session can read the secret; a server lookup at check time '
         'failed because the session can edit the hook that reads the answer; a stronger guard on writes failed because scripts '
         'written first get around it.')

# nothing tried: refused, and the refusal says how to get a reviewer
p = C.problems(CLAIM, None); assert p and 'Tried' in p[0]
p = C.problems(CLAIM + TRIED, None); assert p and 'no independent reviewer' in p[0]
assert 'Reviewer verdict' in C.message(CLAIM, None)
# an independent reviewer on the subject that found no way, plus a Tried part: passes
K = '\nClaim key: ' + C.key(CLAIM)
# a reviewer on the same subject but not briefed with this claim's key does not count: no matching by shared words (Kilian "no")
assert C.problems(CLAIM + TRIED, session([(PROB, 'Reviewer verdict: no way found')]))
assert C.problems(CLAIM + TRIED, session([(PROB + '\nClaim key: ' + C.key('Some other claim cannot be fixed.'), 'Reviewer verdict: no way found')]))
ok = session([(PROB + K, 'Bottom line: nothing holds.\nReviewer verdict: no way found')])
# the key is the exact sentence: case, spacing and end punctuation aside, a reworded claim needs its own reviewer
assert C.key(CLAIM) == C.key('  the record of his messages   cannot be made unforgeable from inside a session ')
assert C.problems(CLAIM.replace('unforgeable', 'tamper-proof') + TRIED, ok)
assert C.problems(CLAIM + TRIED, ok) == [], C.problems(CLAIM + TRIED, ok)
# ...the same claim with no Tried part, or a Tried part with no evidence, does not
assert 'Tried' in C.problems(CLAIM, ok)[0]
assert C.problems(CLAIM + '\nTried: some things, all of them, for a long while.', ok)
# a reviewer that found a way: build it, never report it can't be done
found = session([(PROB + K, 'Reviewer verdict: way found: sign on the server')])
assert 'found a way' in C.problems(CLAIM + TRIED, found)[0]
# a reviewer handed the conclusion is not independent
led = session([(PROB + K + '\nIt cannot be made unforgeable; confirm that.', 'Reviewer verdict: no way found')])
assert C.problems(CLAIM + TRIED, led)
# a reviewer still running, or one on another subject, does not count
assert C.problems(CLAIM + TRIED, session([(PROB + K, None)]))
# found from a subagent's own log path too
sub = os.path.join(ok[:-len('.jsonl')], 'subagents', 'agent-a0x.jsonl')
assert C.problems(CLAIM + TRIED, sub) == []
# what is not a can't claim: describing this rule, quotes, code, things that are not about fixing or designing out
for t in ('A claim that something can\'t be designed out is now refused unless a reviewer tried and failed.',
          'Kilian wrote "this can\'t be fixed?" and I disagreed.',
          'A weak spot described in any report without a reason it can\'t be fixed is now refused.',
          'A report that says a check could block something legitimate is now refused, unless it says why that can\'t be designed out.', '`cannot fix` is the old wording.',
          'I can\'t see the page yet, so I\'m opening it another way.', 'Reviewer verdict: no way found', 'The fix is in.'):
    assert C.claims(t) == [], t
for t in ("This can't be designed out.", "It's inherent to how hooks run.", "There's no way to fix the seam before the print.",
          'We could not remove the false block.', 'No check can tell a real check-in from found work.',
          'The thread says the check can\'t be fixed.', 'A check cannot confirm a message no session has read.',
          'The hook can\'t tell a real wake from a pasted one.'):
    assert C.claims(t), t
# wired into hand-offs, relays and PR descriptions (weak_spot_check) and posts, cards and checklists (wording_check)
assert WS.check('mcp__hearthbot__message_coordinator', {'text': CLAIM}, None)
# (the Tried part's own causes are cause_check's to judge against the session's record; this test is about the can't claim)
assert "UNTESTED CAN'T" not in (WS.check('mcp__hearthbot__message_coordinator', {'text': CLAIM + TRIED}, ok) or '')
assert any(x.startswith('untested-cant') for x in W.problems(CLAIM, 'mcp__hearthbot__post_message'))
assert not any(x.startswith('untested-cant') for x in W.problems(CLAIM + TRIED, 'mcp__hearthbot__post_message', path=ok))
assert any(x.startswith('untested-cant') for x in W.problems(CLAIM, 'mcp__hearthbot__request_decision'))
# 12-17: a sentence relaying what a reviewer found passes only for the reviewer whose brief carries that exact sentence's
# claim key, with a "Tried:" part like any claim; a no-way reviewer of another claim does not count
REPORT = 'The reviewer found no way to confirm a message no session has read without one lookup.'
RK = f'\nClaim key: {C.key(REPORT)}'
assert C.problems(REPORT + TRIED, session([(PROB + RK, 'Reviewer verdict: no way found')])) == []
p = C.problems(REPORT, session([(PROB + RK, 'Reviewer verdict: no way found')]))   # rule 62: a relayed finding names what was tried too
assert p and 'Tried' in p[0], p
assert C.problems(REPORT, session([(PROB + K, 'Reviewer verdict: no way found')]))   # reviewer of a different claim
assert C.problems(REPORT, None)
assert C.problems(REPORT, session([(PROB + RK, 'Reviewer verdict: way found: sign it')]))
assert C.problems(REPORT, session([(PROB + RK + '\nIt can\'t be done, confirm.', 'Reviewer verdict: no way found')]))   # not independent
assert C.problems(REPORT + ' ' + CLAIM + TRIED, session([(PROB + RK, 'Reviewer verdict: no way found')]))   # the other claim still needs its own
# "build up" is piling up, not building something (12-17 replay: a fix "so it can't build up" read as a can't claim)
assert C.claims("I'll make the size check run on every memory write so it can't build up between nightly runs.") == []
assert C.claims("The page can't be built from this data.") and C.claims("We can't build a check that tells them apart.")
# a scope statement right after what the check can verify with the same verb is not a can't-fix claim (12-17 replay review)
assert C.claims("The check uses tool output as the guarantee, because it can confirm a figure came from a computation. It can't confirm arithmetic a session did in its head.") == []
assert C.claims("It can't confirm arithmetic a session did in its head.")
assert C.claims("It can confirm the figure. We can't fix the gap in the check.")
print('cant_check tests passed')


def test_record_subject_12_17():
    # 12-17 replay review d9eacaca83b4: what a record shows is not a can't-be-built claim
    assert C.claims("The run history can't tell the old and new scripts apart.") == []
    assert C.claims("The run history can't tell them apart, so the check can't be fixed.")
    assert C.claims("The hook can't tell the old and new scripts apart.")



def test_message_cites_rule_62_12_18():
    # 12-18 review: a reviewer reading only the quoted words judged a design "can't" wrongful; the refusal now quotes RULES 62
    m = C.message("It can't just change the fix because the problems it finds are judgment gaps, like a figure with no source.")
    assert m and 'RULES 62' in m and 'Any claim that something can' in m              # refuse, citing the rule
    assert C.message('The preview lists the problems the real fix step would hit.') is None   # allow

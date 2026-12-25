#!/usr/bin/env python3
"""Exact-word wording rules refuse; every other wording match holds the post for the pre-send auditor; nothing can lock a
session out (Kilian 2026-12-21: "why are you allowed to ignore the notes, that defeats the exercise!!!", "but you'll ignore
these!!", "i don't want false blocks or the crazy shit where you blocked yourself entirely last week!!").

The cases come from the 12-21 replay of 1,152 real posts (shared refusal history, replay review batches, project traffic read
from the server): every exact-word refusal there was a real use, and the false-block shapes found there are below.
Run: python3 plugins/thread-guard/hooks/test_binding_wording.py
"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wording_check as W, audit_gate as A, run
import functools, book_check; book_check.live_section = functools.lru_cache(None)(book_check.live_section)   # the book is read once for this file, not again for each brief
A.SETTINGS_REPO = testenv.small_repo()

POST = 'mcp__hearthbot__post_message'
LOGS = os.environ['THREAD_GUARD_LOG_DIR']
N = [0]


def ok(cond, what):
    assert cond, what
    N[0] += 1


def binding(text, tool=POST): return W.split(W.problems(text, tool))[0]
def held(text, tool=POST): return W.split(W.problems(text, tool))[1]


CARD = 'mcp__hearthbot__request_decision'
def card(t): return {'question': t, 'options': [{'label': 'Yes', 'consequence': 'It runs.'}, {'label': 'No', 'consequence': 'Nothing changes.'}], 'reason': 'It passed.'}


def through_run(tool, inp, log_rows=''):
    """The decision the live hook chain makes: run.py wording_check.py, as hooks.json calls it."""
    sid = 'bindtest%d' % N[0]
    path = os.path.join(LOGS, sid + '.jsonl')
    open(path, 'w').write(log_rows)
    ev = {'hook_event_name': 'PreToolUse', 'tool_name': tool, 'tool_input': inp, 'session_id': sid, 'transcript_path': path,
          'tool_use_id': 't1', 'cwd': HERE}
    r = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'wording_check.py'], input=json.dumps(ev),
                       capture_output=True, text=True, env=dict(os.environ, THREAD_GUARD_NO_SELF_UPDATE='1'))
    for line in r.stdout.splitlines():
        try: h = (json.loads(line) or {}).get('hookSpecificOutput') or {}
        except ValueError: continue
        if h.get('permissionDecision') == 'deny': return 'deny', h.get('permissionDecisionReason', '')
        if h.get('additionalContext'): return 'note', h['additionalContext']
    return 'none', ''


# 1. Real uses refuse (12-21 replay; each line is from a post that reached Kilian)
USES = {
    'upside-downside': ['An AVGO round printout with base, bull and bear values.',      # the post Kilian objected to 12-21
                        'Fair is above the target whenever research is more bullish than the market.',
                        'We recommend logging bear and bull cases at weight 0.'],
    'research-target': ['No held name\'s fair value moves by more than 2%.', 'FV moves to 98.'],
    'times-et': ['The thread will check the call after 13:00 UTC.', 'At 18:45Z prices, the trades are buy NFLX.'],
    'no-lint': ['**Lint overrides logged:** these are coincidences.', 'Three lint hits remain.'],
    'close-enough': ['The gap is close enough.', 'That difference is immaterial.'],
    'no-fees': ['Trading fees would eat the edge.'],
    'tolerance-match': ['The two figures match to within 0.1%.'],
}
for rule, texts in USES.items():
    for t in texts:
        b = binding(t)
        ok(b and W.tag(b[0]) == rule, (rule, t, W.problems(t, POST)))
        d, why = through_run(CARD, card(t))
        ok(d == 'deny' and why.startswith(W.BINDING_MARK), (rule, t, d, why[:200]))
        ok(rule in why and 'double quotes' in why, why[:300])

# 2. Named, not used: never refused; held for the auditor instead (the false-block shapes from the replay)
NAMED = [
    'A real false-block case: my message named "close enough" in quotes, as an example of a banned word.',
    'Only rules that match an exact word refuse, like the market-mood labels or "close enough".',
    'The wording check flagged bull and bear in my message and I sent it anyway.',
    'The bull/bear note fired on my message and I sent it anyway.',
    'Calling them bull and bear breaks your wording rule.',
    'Starting the rename of "fair value" to "research target (12m)" across the pages.',
    'This is the refusal I got at 10:42 AM ET (15:42Z).',
]
for t in NAMED:
    ok(not binding(t), (t, binding(t)))
    d, _ = through_run(CARD, card(t))
    ok(d != 'deny', (t, d))
for t in NAMED[2:5] + NAMED[6:]:                        # a named word the older mention filter does not drop: the auditor judges it
    ok(any(W.tag(x).endswith('-named') for x in held(t)), (t, held(t)))
    ok(A.needs_audit(POST, t), t)                      # held for the auditor
for t in ('Keep that in mind and bear in mind the print date.', 'It will bear out over the quarter.'):
    ok(not W.problems(t, POST), t)                     # the verb is not a label

# 3. Fuzzy rules: the hook only notes, the audit gate holds the post until an auditor passes that text
FUZZY = 'I put the fix in multiple_remark.json and step 2h3.'          # plain-english
ok(held(FUZZY) and not binding(FUZZY), W.problems(FUZZY, POST))
d, _ = through_run(CARD, card(FUZZY))
ok(d == 'note', d)
ok(A.check(POST, {'text': FUZZY}, None) and 'PRE-SEND AUDIT' in A.check(POST, {'text': FUZZY}, None), 'fuzzy post held')
# a chat message, a checklist and a title are not checked for wording (Kilian 2026-12-25: "but i told you to get rid of message checks")
for tool in (POST, 'mcp__hearthbot__edit_message'):
    for t in (FUZZY, USES['upside-downside'][0], USES['times-et'][0]): ok(through_run(tool, {'text': t}) == ('none', ''), (tool, t))
ok(A.check('mcp__hearthbot__update_progress_checklist', {'text': 'Status\n\n✓ ' + FUZZY}, None) is None, 'nor is a checklist')
ok(A.check('mcp__hearthbot__rename_thread', {'title': 'Want me to fix the guide?'}, None) is None, 'nor a title')
CLEAN = 'Starting on the fix now. I will post the result here.'
ok(A.check(POST, {'text': CLEAN}, None), 'a clean status line is audited too (Kilian 2026-12-22)')
ok(not binding('Option B: market-only sizing.') and A.needs_audit(POST, 'Option B: market-only sizing.'), 'agent-views is audited')
ok(A.check('mcp__hearthbot__update_progress_checklist', {'text': 'Fix\n\n✓ Step 1 done\n✱ Step 2'}, None) is None,
   'a checklist with digits and no wording match needs no audit')
ASK = 'I can rerun the model on the new guide. Want me to start that?'                # obvious-question (any tool)
DOC = {'container': {'kind': 'project', 'id': 'd1'}, 'batch': [{'op': 'replace', 'markdown': ASK}]}
for tool, inp in (('mcp__Claude_Docs__batch', DOC),):
    ok(A.check(tool, inp, None), 'doc edits are held too')
    draft = json.dumps({'tool': tool, 'input': inp})
    ok(A.tool_and_input(draft) == (tool, inp), tool)
    ok(A.key(A.text_of(tool, inp)) in A.brief(draft, log=os.path.join(LOGS, 'none.jsonl')), 'brief keyed on the held text')
ok(A.check('mcp__Claude_Docs__batch', {'batch': [{'op': 'replace', 'markdown': 'Q3 revenue rose 4% (10-Q).'}]}, None) is None,
   'a doc edit with no wording match needs no audit')
b = A.brief(FUZZY, log=os.path.join(LOGS, 'none.jsonl'))
ok('WORDING RULE MATCHES' in b and 'plain-english' in b, 'the brief hands the matches to the auditor')

# 4. No lockout
for rule, rx, fix in W.RULES:                           # repeating a refusal back never trips an exact-word rule
    if rule in W.BINDING: ok(not binding(fix), (rule, fix, binding(fix)))
for rule, texts in USES.items():
    _, why = through_run(CARD, card(texts[0]))
    why = re.sub(r'=== GOES OUT AS IT STANDS ===.*?=== END ===', '', why, flags=re.S)   # the post's own words, to be sent marked (way_out.py)
    ok(not binding(why), (rule, binding(why)))
ok(not binding(A.HOW) and not binding(A.WORDING_HEAD), 'audit instructions')
for tool, inp in (('Bash', {'command': 'echo "fair value 13:00 UTC bull lint"'}),
                  ('Read', {'file_path': '/tmp/fair_value_bull.md'}),
                  ('Agent', {'prompt': 'Audit this: the bull case at 13:00 UTC', 'description': 'audit'}),
                  ('mcp__hearthbot__message_coordinator', {'text': 'The bull case broke at 13:00 UTC.'}),
                  ('mcp__hearthbot__react', {'emoji': 'eyes', 'message_id': 'cmsg_x'})):
    ok(through_run(tool, inp)[0] != 'deny', tool)       # only posts, cards, checklists and docs are ever refused
ok(through_run(POST, {'text': CLEAN})[0] == 'none', 'a post without the words always goes through')
rows = ''.join(json.dumps({'message': {'content': [b]}}) + '\n' for b in (
    {'type': 'tool_use', 'id': 'c0', 'name': 'Bash',
     'input': {'command': 'python3 /x/wording_check.py allow-next --why "quoting Kilian verbatim: the bull case"'}},
    {'type': 'tool_result', 'tool_use_id': 'c0', 'content': 'Logged.', 'is_error': False}))
ok(through_run(CARD, card('Kilian wrote: the bull case is fine.'), rows)[0] != 'deny', 'quote override still works')
_p = W.problems
W.problems = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('broken'))
ok(A.wording_notes(POST, FUZZY) == [], 'a broken wording check notes nothing')
W.problems = _p
ok('wording_check.py' in run.ADVISORY and run.BINDING_MARKS['wording_check.py'] == W.BINDING_MARK, 'runner keeps only marked refusals')
deny = lambda r: json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                    'permissionDecisionReason': r}})
ok('"deny"' in run.soften('wording_check.py', deny(W.BINDING_MARK + ' REFUSED: x')), 'marked refusal kept')
ok('"deny"' not in run.soften('wording_check.py', deny('REFUSED: plain-english: x ' + W.BINDING_MARK)), 'mark must lead')
ok('"deny"' not in run.soften('card_check.py', deny(W.BINDING_MARK + ' REFUSED: x')), 'mark only counts for the wording check')

# 5. A held post costs an audit, so a rule must not fire on honest state (12-21 coordinator: no-park on running work)
for t in ('Not checked yet, while work is still going.', 'The trace is not checked yet; the check round is still running.'):
    ok(not W.parked(t), t)
for t in ('The AVGO driver is not checked yet.', 'Not done yet, we can do it in the next update.'):
    ok(W.parked(t) and A.needs_audit(POST, t), t)

# 6. 12-21 "what day was this project started" (about 7 minutes, Kilian: "fix whatever caused this"): each false hit cost a
# rewrite or an audit pass. A day of the month before UTC, or a UTC time given beside its ET time, is never refused; an owned-up
# unchecked claim is not parked work; a clock word dated to a past day is not a deferral. Real uses still fire.
for t in ('The threads start Nov 30 UTC, late on the night of Nov 29 ET.', 'The first message is Sept 26, 16:26 UTC (12:26 PM ET).',
          'Sept 26, 2026, which is 16:26 UTC, 12:26 PM ET.'):
    ok(not binding(t), t)
for t in ('The refresh ran at 14:05 UTC.', 'Update lands 9:30 UTC.', 'It posted at 3pm UTC on Nov 30.', 'Nov 30 at 18:00 UTC.'):
    ok(binding(t), t)
for t in ("I didn't verify that against the full thread list, so treat it as unchecked.",
          "Earlier I said Nov 30, but I didn't verify it.", "My first answer said Nov 30. I didn't check it against the record."):
    ok(not W.parked(t), t)
for t in ("I didn't verify the AVGO figure yet.", "Earlier I said Nov 30; I'll check it at the next update.",
          "I haven't sized that yet; it's logged for T's next update."):
    ok(W.parked(t), t)
import datetime
D = datetime.date(2026, 12, 21)
ok(W._past_date('It started the night of Nov 29, at 11pm ET.', D) and not W._past_date('The round runs at 4:25pm ET on Dec 30.', D)
   and not W._past_date('Due Jan 5.', D) and W._past_date('Jan 5, 2026 at 9am.', D), 'past calendar days')
ok(not W.deferrals('The round started the night of Nov 29, at 11pm ET.'), 'a past day is not a deferral')
for t in ('The round starts at 4:25pm ET.', "I'll run it tomorrow.", "I'll start it at 4pm on Nov 29 next year, after the close."):
    ok(W.deferrals(t), t)

# 12-21: describing the rule is not parking
ok(not W.parked('It only affects one wording check, the one that stops me from putting work off to a later time.'), 'rule named')
ok(W.parked("The check stops me, so I'm leaving it for the next update."), 'parking beside a rule word still fires')

# 12-21 (Kilian "what" on the 180-day window): a no-year date months back is read as ahead, so a delay dated to it stays flagged
# Kilian 12-21: "IF IT'S PRESENT TENSE IT'S NEXT YEAR AND IF IT'S PAST TENSE IT'S THIS YEAR"
for t in ('The round runs at 4:25pm ET on Jun 30.', 'The round runs on Jul 1.', 'It starts Nov 1 at 9am.',
          'It starts the night of Nov 29, at 11pm ET.', 'The round is scheduled for Nov 29 at 4pm.', 'I will run it Nov 2 at 9am.'):
    ok(not W._past_date(t, D), 'present or future tense, no year: next year: ' + t)
for t in ('It started Jun 30 at 9am.', 'The round ran on Nov 29 at 4pm.', 'It was Sep 26 at 12:26pm.', 'It started Jun 30, 2026.'):
    ok(W._past_date(t, D), 'past tense, no year: this year: ' + t)
ok(W.deferrals('It starts the night of Nov 29, at 11pm ET.') and W.deferrals('The round runs at 4:25pm ET on Jun 30.'),
   'present tense with a clock time stays flagged')
for t in ('The round runs at 4:25pm ET on Jun 30.', 'It starts the night of Nov 29, at 11pm ET.'):
    ok(A.needs_audit(POST, t), 'every dated sentence reaches the audit: ' + t)
print(f'ok {N[0]} checks')

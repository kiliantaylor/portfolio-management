#!/usr/bin/env python3
"""card_kind.py: only a card that chooses a model input or a trade is held to the card rules. The cards are real ones (questions and labels
as Kilian got them, or as they were refused) and made-up traps. python3 plugins/thread-guard/hooks/test_card_kind.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import json, os, sys, tempfile
os.environ.pop('THREAD_GUARD_ALL_CARDS', None)
import card_kind as K, testwarm

HERE = os.path.dirname(os.path.abspath(__file__)); CARD = 'mcp__hearthbot__request_decision'
bad = []
def ok(c, what, got=''):
    if not c: bad.append(what); print('FAIL', what, str(got)[:1500])


def card(q, *opts, reason='The files show it.'):
    return {'question': q, 'options': [dict(zip(('label', 'consequence'), o if isinstance(o, tuple) else (o, 'It is done.'))) for o in opts], 'recommended': 0, 'reason': reason, 'update_type': 'needs_you'}


# Refused 2026-12-27 and 12-28, word for word
FINISH = card('1. Finish the Intel draft on your Dec 26 data-center sales picks?',
              ('Finish the Intel draft', 'I finish the build, run the checks and save it: round research target (12m) $86.22 (+4.3%). Price Targets stays unpublished.'),
              ('Leave Intel stopped', 'No model change: research target (12m) stays $82.68, 0.00%. The draft stays unfinished.'),
              reason='The Dec 26 picks name this draft and both sales figures; the trial copy with them moves the research target (12m) +4.3%.')
ALLOW = card("1. Allow the blocked edit to Intel's build script, draft_1227.py, and its trial run?",
             ('Allow edit to draft_1227.py', 'I add the Street earnings-gap notes and current source figures to draft_1227.py, run it on a trial copy, and finish Intel. No forecast input changes, and nothing is published.'),
             ('Leave Intel unfinished', 'No model change: the live Intel model stays as it is, and the draft stays unsaved.'),
             reason='You already approved Intel. The permission check refused this same edit twice, and your yes here names the exact file.')
PLAIN = [FINISH, ALLOW,
    card("1. Allow the blocked edit to Intel's build script, and its trial run?", 'Allow it', 'Leave Intel unfinished'),
    card('Resume Intel?', 'Resume Intel', 'Leave it stopped'), card('Stop the Nvidia thread?', 'Stop it', 'Carry on'),
    card('Allow my edit to the approach reviewer, in a test copy?', 'Allow the reviewer edit', "Don't allow it"),
    card("Let me edit Broadcom's draft update and run its checker round?", 'Yes, finish the draft', 'No, leave it'),
    card("Save the option targets script in this study's project folder?", 'Save the script', 'Leave it unsaved'),
    card("Should ticking the thread's checklist count as the status update?", 'Checklist counts', 'Keep chat lines', 'Faster review'),
    card('Rename the repo to project-management on GitHub?', 'Both steps are done', 'Leave the old name'),
    card('Get the plugin updating again: which step worked?', 'Check for updates worked', 'I added it again', 'Neither worked'),
    card('Move the 87 big study files to GitHub, locked with a key?', 'Move them to GitHub', 'Only shrink them here')]
CHOICE = [
    card('Cut Nvidia for the limits on renting its chips to Chinese firms?', 'Keep as is', 'Cut by $44B'),
    card("Fix Credo's peer yields: keep Lumentum at its pre-deal price, or drop it?", 'Lumentum at pre-deal price', 'Drop Lumentum'),
    card('CRDO: how fast does ZeroFlap optics ramp?', 'Keep your Nov 16 ramp', "CEO's April quarter"),
    card('INTC: how fast does the foundry loss shrink?', 'Loss follows revenue', 'Breakeven at end of 2028'),
    card('META: how should its P/E be set, now its peer median is wrong?', 'Exit rule, like 12 other names', "Count peers' gains"),
    card('Which volatility should sizing use for each stock?', 'Past year', 'Option prices'),
    card('Pick the trading penalty for the stocks you hold', '1%', '2%', 'No penalty'),
    card('Pick how much of a short rally to keep out of the targets', 'Keep out 70%', "Keep today's rule"),
    card("Put Broadcom's December 11 draft live?", 'Put the draft live', 'Keep the live model'),
    # a choice of how, asked as a yes or no
    card("Finish the Intel draft with data-center growth at 40%?", 'Finish it', 'Leave it'),
    card("Finish the Intel draft on Street's sales instead of ours?", 'Finish it', 'Leave it'),
    card('Finish the Intel draft?', 'Finish on WARC', 'Finish on WPP', 'Leave it'),
    card('Approve the Intel update?', ('Approve', 'Data-center growth goes to 30% from 22%.'), ('Not now', 'Nothing changes.')),
    card('Allow the new trading penalty?', 'Allow it', 'Leave it'),
    card('Go ahead with Nvidia?', ('Go ahead', 'I sell 40 shares at the open.'), ('Wait', 'Nothing changes.')),
    card('Sell half of Nvidia?', 'Yes', 'No')]
for c in PLAIN: ok(not K.model_choice(c), 'chooses no model: ' + c['question'])
for c in CHOICE: ok(K.model_choice(c), 'chooses a model input or a trade: ' + c['question'])

# The checks themselves, as the app runs them, in a thread that posted nothing before the card
def refused(c, check=None):
    d = tempfile.mkdtemp(); log = d + '/s.jsonl'; open(log, 'w').write('{}\n')
    ev = {'hook_event_name': 'PreToolUse', 'tool_name': CARD, 'tool_input': c, 'session_id': 's', 'transcript_path': log, 'tool_use_id': 'u', 'cwd': d}
    p = testwarm.run([sys.executable, HERE + '/' + check], input=json.dumps(ev), capture_output=True, text=True, env=dict(os.environ, THREAD_GUARD_LOG_DIR=d))
    ok(not p.returncode or p.returncode == 2, f'{check} runs', p.stderr)
    return p.stdout + (p.stderr if p.returncode == 2 else '')
for check in ('card_check.py', 'rec_guard.py', 'audit_gate.py'):
    for c in (ALLOW, PLAIN[2], PLAIN[5]): no = refused(c, check); ok('"deny"' not in no, f'{check} lets it go: {c["question"]}', no)
    no = refused(CHOICE[0], check); ok('"deny"' in no, f'{check} still holds a model choice', no)
no = refused(PLAIN[8], 'audit_gate.py'); ok('"deny"' in no and 'CARD AND CONTEXT' not in no, 'a choice between ways a tool works needs no context, and is still read by itself', no)   # Kilian 2026-12-22 on this very card: "should not even reach me"
no = refused(PLAIN[8], 'card_check.py') + refused(PLAIN[8], 'rec_guard.py'); ok('"deny"' not in no, '... and meets no card rule', no)
no = refused(FINISH, 'audit_gate.py') + refused(FINISH, 'rec_guard.py'); ok('"deny"' not in no, 'the first Intel card goes out', no)

d = tempfile.mkdtemp(); open(d + '/c.md', 'w').write('Context.'); json.dump(dict(ALLOW, reason='You already approved Intel. Auto mode refused this same edit twice, as a destructive action.'), open(d + '/c.json', 'w'))   # one that names no auto mode is settled_check.py's
p = testwarm.run([sys.executable, HERE + '/card_pair.py', 'pair', d + '/c.md', d + '/c.json'], capture_output=True, text=True)
ok('NO PAIR NEEDED' in p.stdout, 'the pair command says to send it alone', p.stdout + p.stderr)
print('FAILED: %d' % len(bad) if bad else 'ok'); sys.exit(bool(bad))

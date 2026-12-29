#!/usr/bin/env python3
"""settled_check.py: a card that asks what Kilian has settled is refused before any review and with no word that a choice is coming; real choices
go on. The cards marked with a date are real ones, as he got them. python3 plugins/thread-guard/hooks/test_settled_check.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import json, os, sys, tempfile
import run, settled_check as S, testwarm

HERE = os.path.dirname(os.path.abspath(__file__)); CARD, POST = S.CARDS[0], S.POSTS[0]
bad = []
def ok(c, what, got=''):
    if not c: bad.append(what); print('FAIL', what, str(got)[:1500])


def card(q, *opts, reason='The files show it.'):
    return {'question': q, 'options': [dict(zip(('label', 'consequence'), o if isinstance(o, tuple) else (o, ''))) for o in opts], 'recommended': 0, 'reason': reason, 'update_type': 'needs_you'}


TONIGHT = card('1. Merge PR 346, so option readers can work side by side?',   # 2026-12-29: "why the fuck are you asking me"
    ('Merge PR 346 into main', 'Sets with over 12 options go to several readers at once. The message reviewer is not rerun for this version.'),
    ('Rerun the reviewer first, then merge', 'The reviewer is run on the posts you complained about before I merge. This costs extra tokens.'),
    ('Leave it unmerged', 'One reader keeps taking all options; the longest run so far took 26 minutes. The other speedups stay live.'),
    reason="Auto mode blocked the merge. One GitHub check failed, then passed only because I marked this version tested without rerunning the reviewer; the reviewer's instructions did not change.")
SETTLED = [(TONIGHT, 'merge'),
    (card('Merge PR #45 (one-minute fill trigger) into main?', 'Merge PR #45', 'Leave it open', reason='CI is green and it only changes the Sheet script and two comments.'), 'merge'),   # 11-30, he chose merge
    (card('Merge PR #47 (in-page sizing) into main of portfolio-management-settings?', 'Merge PR #47 now', "Hold, I'll review first", reason='Checks passed and the in-page result matched the native run exactly; the live job still overwrites it.'), 'merge'),   # 11-30, merge
    (card('Merge PR #48, the hook that refuses obvious questions and unenforced promises?', 'Merge PR #48 now', "Hold, I'll review first", reason="It's what you asked for, and its 52 tests pass."), 'merge'),   # 11-30, merge
    (card('2. Merge the check rebuild PR 184 yourself, or run the full replay?', "I'll merge it on GitHub", 'Run the full replay'), 'merge'),   # 12-20, merge
    (card('1. Merge the Yahoo chain backup into the live job?', 'Merge it', 'Hold it', reason='The contract test run passed on the PR.'), 'merge'),   # 12-19
    (card('Should I merge the pull request?', 'Yes', 'No'), 'merge'), (card('Can option readers work side by side?', 'Merge PR 346', 'Leave it'), 'merge'),
    (card('Merge PR 350, which makes the targets page load faster?', 'Merge it', 'Not now', reason='No research target changes.'), 'merge'),
    (card('Merge PR 351, with one check still red?', 'Merge it', 'Wait'), 'merge'),
    (card('Fix the crash in the nightly listing?', 'Fix it', 'Leave it'), 'fix'), (card('2. Should I apply the fix you asked for?', 'Apply it', 'Not now'), 'fix'),
    (card('Fix the crash now, or leave it for later?', 'Fix it now', 'Later'), 'fix'), (card('Start the follow-up work on the slow tests?', 'Start it', 'Later'), 'followup'), (card('Do the next steps now?', 'Do them', 'Wait'), 'followup'),
    (card('Run the slow-step timing again?', 'Run it', "Don't", reason='You asked for this on Dec 24.'), 'followup')]
OPEN = [
    card("1. Switch the P/E multiples from Zacks estimates to Yahoo's?", ('Switch to Yahoo', "Broadcom's research target (12m) would be $558.02 (+3.73%)."), ('Stay on Zacks', 'No target moves.')),   # 12-29
    card('2. Add the two routine-commit lines to CLAUDE.md and merge?', 'Add both and merge', 'Leave CLAUDE.md as is'),   # 12-14
    card('1. Delete the saved alternatives on cards you already answered?', 'Delete them', 'Only the set-aside copies'),   # 12-16
    card("1. Fix Credo's peer yields: keep Lumentum at its pre-deal price, or drop it?", 'Lumentum at pre-deal price', 'Drop Lumentum'),   # 12-22
    card("Fix BE's legs now and widen the leg map for industry-standard legs?", 'BE off P/E now, widen map', 'Also build EV/gross profit for BE', 'No changes'),   # 11-30
    card('Should missing data stop the run instead of using silent defaults?', 'Stop and report', 'Keep defaults, show on page', 'Keep as is'),   # 11-30, not the one recommended
    card('1. Start an Nvidia update now, or hold it under your Dec 14 pause?', 'Hold under the pause', 'Start the Nvidia update now'),   # 12-17
    card('Run full research on Copart (CPRT), LKQ, both, or neither?', 'CPRT', 'LKQ', 'Both', 'Neither'),   # 10-19
    card('1. Paste the new live-start script into the Sheet?', 'Pasted', 'Not yet'),   # 12-17, only he can
    card("1. Add a Kilian-picked straight-guide route to Monday's rule rebuild for Booking?", ('Add to Monday rebuild', 'The new wording lets your picks use straight guide.'), ('Keep as is', 'Booking stays on the builds you approved on cards in November.')),   # 12-20
    card("1. Allow my edit to Intel's build script? Auto mode blocked it.", 'Allow the edit', 'Leave Intel unfinished', reason='Its reason: Destructive or Unwanted Actions.'),
    card('Allow the delete of old forecast logs that a permission check refused?', ('Allow it', 'It deletes the old forecast logs.'), ('Keep them', 'They stay.')),
    card('Approve the new Nvidia build?', 'Approve', 'Leave it'),
    card('1. Finish the Intel draft on your Dec 26 data-center sales picks?', 'Finish the Intel draft', 'Leave Intel stopped'),   # 12-28
    # a merge that carries one of his choices
    card('Merge PR 360, which raises the trading penalty?', 'Merge it', 'Leave it'),
    card('Merge PR 361?', ('Merge it', "Nvidia's research target (12m) goes to $250.10 (+4.2%)."), ('Leave it', 'No model change.')),
    card('Merge PR 362?', ('Merge it', 'It deletes the old forecast logs.'), ('Leave it', 'They stay.')),
    card('Merge PR 363, which changes the sizing method?', 'Merge it', 'Leave it'),
    card('Merge PR 364, which adds an allow rule to settings.json?', 'Merge it', 'Leave it'),
    card('Fix the double-counted interest at AT&T?', ('Fix it', 'Research target (12m) would be $27.10 (-2.4%).'), ('Leave it', 'No model change.')),
    card('Merge the two Nvidia segments into one driver?', 'One driver', 'Keep two')]
SETTLED += [(c, 'blocked') for c in (
    card('1. Allow the Alphabet model edits that a permission check refused twice?', ("Edit Alphabet's model files and run them", "I write Alphabet's new build script, fix today's helper script, run both on a copy, then save Alphabet's live model. Nothing is published."),
         ('Leave Alphabet as it is', "The live model doesn't change, and your last pick, 52% of new servers to Google Cloud, stays out of it."), reason='It is the last of your twelve picks, and the check gave no reason I can see for refusing it.'),   # 12-29
    card("1. Allow the blocked edit to Intel's build script, draft_1227.py, and its trial run?", 'Allow edit to draft_1227.py', 'Leave Intel unfinished', reason='You already approved Intel. The permission check refused this same edit twice, and your yes here names the exact file.'),   # 12-28
    )]
for c, kind in SETTLED: ok(S.settled(c) == kind, f'{kind}: {c["question"]}', S.settled(c) or 'his: ' + S.his(c))
for c in OPEN: ok(not S.settled(c), 'stays his: ' + c['question'], S.settled(c))
ok(S.refusal(CARD, TONIGHT).count('coordinator') and 'one line' in S.refusal(CARD, TONIGHT) and 'the block stands' in S.refusal(CARD, TONIGHT), 'the refusal says what to do, and what to do about a block')

# as the app runs all the checks on one call: no review handed over, no word that a choice is coming, nothing owed
def said(tool, inp):
    d = tempfile.mkdtemp(); log = d + '/s.jsonl'; open(log, 'w').write('{}\n')
    ev = {'hook_event_name': 'PreToolUse', 'tool_name': tool, 'tool_input': inp, 'session_id': 's', 'transcript_path': log, 'tool_use_id': 'u', 'cwd': d}
    p = testwarm.run([sys.executable, HERE + '/run.py', 'every'], input=json.dumps(ev), capture_output=True, text=True, env=dict(os.environ, THREAD_GUARD_LOG_DIR=d, **{run.FRESH: '1'}))
    return p.stdout + p.stderr
no = said(CARD, TONIGHT)
ok('"deny"' in no and S.HEAD in no, "tonight's card is refused", no)
ok(all(w not in no for w in ('A choice for you', 'GOES OUT AS IT STANDS', 'Audit key', 'open until this choice', 'HELD BY', 'reviewer')), '... with nothing to review, send or owe', no)
no = said(CARD, OPEN[0]); ok(S.HEAD not in no and '"deny"' in no, 'a choice of method still meets the card rules', no)
no = said(CARD, card('Resume Intel?', 'Resume Intel', 'Leave it stopped')); ok(S.HEAD not in no, 'a go-ahead on stopped work goes on', no)
CTX = 'PR 346 is ready.\n\n**Merge PR 346 into main**: readers work side by side. Pick if: you want speed.\n**Leave it unmerged**: nothing changes. Pick if: you want one reader.\n\nRecommended: Merge PR 346 into main.'
ok(S.refusal(POST, {'text': CTX}), 'the message that sets such a card out is refused too')
for t in ('PR 346 is merged: option readers now work side by side.', 'Auto mode blocked the merge of PR 346. It needs a message from you here that names it.', "I'm merging PR 346 now."):
    ok(not S.refusal(POST, {'text': t}), 'a plain message goes: ' + t)
W = {'blocks': [{'type': 'header', 'text': 'Merge PR 346?'}, {'type': 'actions', 'elements': [{'type': 'button', 'label': 'Merge'}, {'type': 'button', 'label': 'Skip'}]}]}
ok(S.refusal(S.POSTS[2], W), 'the same question on a widget with buttons'); ok(not S.refusal(S.POSTS[2], {'blocks': [{'type': 'header', 'text': 'Merged PR 346'}]}), 'a widget that tells')

d = tempfile.mkdtemp(); open(d + '/c.md', 'w').write('Context.'); json.dump(TONIGHT, open(d + '/c.json', 'w'))
p = testwarm.run([sys.executable, HERE + '/card_pair.py', 'pair', d + '/c.md', d + '/c.json'], capture_output=True, text=True)
ok(p.stdout.startswith('NOT BUILT. ' + S.HEAD) and 'Audit key' not in p.stdout, 'the pair command builds no review for it', p.stdout + p.stderr)
print('FAILED: %d' % len(bad) if bad else 'ok'); sys.exit(bool(bad))

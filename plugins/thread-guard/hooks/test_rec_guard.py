#!/usr/bin/env python3
"""Tests for rec_guard.py, RULES 53 (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_rec_guard.py).
Builds fake transcripts and runs the hook; the text checks come from valuation/rec_check.py (ESTIMATE_CHECK_DIR)."""
import testenv  # first: a test never touches the live thread-guard record
import json, os, subprocess, sys, tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rec_guard.py')
LABELS = ['Keep 11-25 basis', 'Last full year less fuel']
CTX = ('DY shares: the share of revenue the guessed split books.\n\n**Keep 11-25 basis**: 11.9% of revenue. Pick if: fuel stays in the '
       'base. $228.10 (+2.1%)\n**Last full year less fuel**: 12.88% of revenue from the FY2026 10-K less fuel. Pick if: fuel is pass-through. '
       '$235.87 (+5.35%) https://www.sec.gov/dy-10k')
GOOD_REASON = 'FY2026 10-K split less fuel fits 3 years best; $235.87 (+5.35%)'


def card(rec=1, reason=GOOD_REASON, uid='c1', labels=LABELS, q='1. Pick the DY share basis'):
    return {'type': 'tool_use', 'id': uid, 'name': 'mcp__hearthbot__request_decision',
            'input': {'question': q, 'options': [{'label': l, 'consequence': 'x'} for l in labels], 'recommended': rec, 'reason': reason}}


def msg(text, uid='m1'):
    return {'type': 'tool_use', 'id': uid, 'name': 'mcp__hearthbot__post_message', 'input': {'text': text}}


def res(uid, err=False):
    return {'type': 'tool_result', 'tool_use_id': uid, 'content': 'ok', 'is_error': err}


def run(blocks, pending):
    with tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False) as f:
        for b in blocks + [pending]:
            role = 'user' if b['type'] == 'tool_result' else 'assistant'
            f.write(json.dumps({'type': role, 'message': {'role': role, 'content': [b]}}) + '\n')
    ev = {'tool_name': pending['name'], 'tool_input': pending['input'], 'transcript_path': f.name}
    env = dict(os.environ, ESTIMATE_CHECK_DIR=os.environ.get('ESTIMATE_CHECK_DIR', '/mnt/project-files/valuation'))
    out = subprocess.run([sys.executable, HOOK], input=json.dumps(ev), capture_output=True, text=True, env=env).stdout
    os.unlink(f.name)
    return out


def refused(out): return '"deny"' in out


POSTED = [msg(CTX, 'm0'), res('m0'), card(1, uid='c0'), res('c0')]


def test_good_card_passes():
    assert not refused(run([msg(CTX, 'm0'), res('m0')], card())), 'evidence-and-sizing reason passes'


def test_missing_reason_refused():
    out = run([msg(CTX, 'm0'), res('m0')], card(reason=''))
    assert refused(out) and 'no recommendation reason' in out


def test_unsized_valuation_reason_refused():
    out = run([msg(CTX, 'm0'), res('m0')], card(reason='the FY2026 10-K split less fuel fits best'))
    assert refused(out) and 'no sizing' in out


def test_prior_pick_reason_refused():
    out = run([msg(CTX, 'm0'), res('m0')], card(rec=0, reason='Keeps your 11-25 pick; $228.10 (+2.1%) per the 10-K'))
    assert refused(out) and 'earlier pick' in out


def test_prior_pick_in_context_message_refused():
    ctx = CTX + '\n\nI recommend Keep 11-25 basis because you picked it on 11-25.'
    out = run([msg(ctx, 'm0'), res('m0')], card(rec=0, reason='10-K base holds; $228.10 (+2.1%)'))
    assert refused(out) and 'context message' in out


def test_message_flip_on_question_refused():
    # the DY case: the card recommended one option, Kilian asked why, the reply switched with no new evidence
    out = run(POSTED[:2] + [card(0, reason='10-K base holds; $228.10 (+2.1%)', uid='c0'), res('c0')],
              msg('Mostly because you picked it on 11-25, and I deferred to that pick. On the evidence, I\'d recommend Last full year less fuel (12.88%, $235.87, +5.35%).'))
    assert refused(out) and 'question is not new evidence' in out


def test_message_keeps_recommendation_passes():
    out = run(POSTED, msg('I still recommend Last full year less fuel: the FY2026 10-K split less fuel fits 3 years best.'))
    assert not refused(out), out


def test_message_flip_with_new_evidence_passes():
    t = ('I now recommend Keep 11-25 basis. New evidence: the Q3 10-Q (https://www.sec.gov/dy-10q) moves fuel into the base, '
         'sized $229.40 (+2.7%).')
    assert not refused(run(POSTED, msg(t)))


def test_new_evidence_must_be_new():
    t = 'I now recommend Keep 11-25 basis. New evidence: https://www.sec.gov/dy-10k shows $228.10.'
    out = run(POSTED, msg(t))
    assert refused(out), 'a link and figure the old recommendation already held are not new'


def test_card_flip_refused_and_allowed_with_new_evidence():
    out = run(POSTED, card(0, reason='10-K base holds; $228.10 (+2.1%)', uid='c1'))
    assert refused(out) and 'same card recommended' in out
    ok = card(0, reason='New evidence: Q3 10-Q https://www.sec.gov/dy-10q; $229.40 (+2.7%)', uid='c1')
    assert not refused(run(POSTED, ok))


def test_flip_after_allowed_flip_compares_to_latest():
    t = 'I now recommend Keep 11-25 basis. New evidence: the Q3 10-Q https://www.sec.gov/dy-10q, sized $229.40 (+2.7%).'
    hist = POSTED + [msg(t, 'm2'), res('m2')]
    assert not refused(run(hist, msg('I still recommend Keep 11-25 basis on that 10-Q.'))), 'keeping the new call passes'
    assert refused(run(hist, msg('I recommend Last full year less fuel after all.'))), 'switching back needs new evidence'


def test_refused_earlier_card_is_no_anchor():
    hist = [msg(CTX, 'm0'), res('m0'), card(0, reason='x', uid='c0'), res('c0', err=True)]
    assert not refused(run(hist, msg('I recommend Last full year less fuel: the 10-K fit, $235.87 (+5.35%).')))


def test_process_card_needs_no_sizing():
    labs = ['Ship the hook now', 'Wait for review']
    c = card(0, reason='the tests cover both refusals and pass', labels=labs, q='1. Ship the plugin hook')
    assert not refused(run([msg('Plugin hook PR.\n\n**Ship the hook now**: tests pass.\n**Wait for review**: one more look.', 'm0'), res('m0')], c))


def test_unrelated_message_passes():
    assert not refused(run(POSTED, msg('Booked Last full year less fuel and republished the page.')))


if __name__ == '__main__':
    fails = 0
    for n, f in sorted(globals().items()):
        if n.startswith('test_') and callable(f):
            try: f(); print('ok  ', n)
            except AssertionError as e: fails += 1; print('FAIL', n, e)
    sys.exit(1 if fails else 0)

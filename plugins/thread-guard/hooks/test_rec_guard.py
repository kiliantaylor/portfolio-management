#!/usr/bin/env python3
"""Tests for rec_guard.py, RULES 53 (run: python3 plugins/thread-guard/hooks/test_rec_guard.py).
Builds fake transcripts and runs the hook; the text checks come from valuation/rec_check.py (ESTIMATE_CHECK_DIR)."""
import testenv  # first: a test never touches the live thread-guard record
import testwarm; testwarm.ALONE[0] = False   # the cases Kilian approved lie in the project folder
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_gate as A
import functools, book_check; book_check.live_section = functools.lru_cache(None)(book_check.live_section)   # the book is read once for this file, not again for each brief
A.SETTINGS_REPO = testenv.small_repo()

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


def case_text(inp, q=None, rec=None, extra=''):
    opts = ''.join(f"**{o['label']}**: {o['consequence']} Pick if: the filing holds.\n" for o in inp['options'])
    return (f"**Full case: {q or inp['question']}**\n\n{opts}\nRecommended: {rec or inp['options'][inp['recommended']]['label']}\n\n"
            f"Evidence: the FY2026 10-K split fits three years. Against it: one quarter does not fit.\n{extra}")


def audit(text, log, verdict='pass', corrected=None, uid='a1'):
    """An audit of `text` as the session would have it run: the standard brief, and the auditor's report."""
    rep = '- "x": not shown\n' + (f'=== CORRECTED TEXT ===\n{corrected}\n=== END CORRECTED TEXT ===\n' if corrected else '') + f'Audit verdict: {verdict}'
    return [{'type': 'tool_use', 'id': uid, 'name': 'Agent', 'input': {'prompt': A.brief(text, log=log, digest=os.devnull), 'model': 'sonnet'}},
            {'type': 'tool_result', 'tool_use_id': uid, 'content': rep}]


def run(blocks, pending, case='audited', hook=None):
    """case: 'audited' = a fitting case file that passed its audit; None = no file; or a function(inp, log) -> (file text, audit blocks)."""
    cases = tempfile.mkdtemp()
    with tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False) as f:
        def put(b):
            role = 'user' if b['type'] == 'tool_result' else 'assistant'
            f.write(json.dumps({'type': role, 'message': {'role': role, 'content': [b]}}) + '\n'); f.flush()
        for b in blocks: put(b)
        if case and 'options' in pending['input']:
            text, au = (lambda t: (t, audit(t, f.name)))(case_text(pending['input'])) if case == 'audited' else case(pending['input'], f.name)
            open(os.path.join(cases, '2026-12-21_X.md'), 'w').write(text)
            for b in au: put(b)
        put(pending)
    ev = {'tool_name': pending['name'], 'tool_input': pending['input'], 'transcript_path': f.name}
    env = dict(os.environ, RULES53_CASES=cases, ESTIMATE_CHECK_DIR=os.environ.get('ESTIMATE_CHECK_DIR', '/mnt/project-files/valuation'))
    out = subprocess.run(hook or [sys.executable, HOOK], input=json.dumps(ev), capture_output=True, text=True, env=env).stdout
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


M0 = [msg(CTX, 'm0'), res('m0')]
NV = dict(labels=['Keep as is', 'Cut by $44B'], rec=0, q='1. Cut Nvidia for the limits on renting its chips to Chinese firms?')


def test_recommendation_without_a_case_refused():
    for c in (card(), card(**NV), card(0, labels=['Trim', 'Hold'], q='1. Trim Nvidia before the print?')):
        out = run(M0 if c['input']['options'][0]['label'] == LABELS[0] else [], c, case=None)
        assert refused(out) and 'no case is written' in out, out


def test_credo_lumentum_card_refused():
    # the real card of Dec 21 (Kilian: "THIS IS LITERALLY ONE OF THE EXACT THINGS THE REVIEWER IS SUPPOSED TO STOP")
    inp = {"question": "1. Fix Credo's peer yields: keep Lumentum at its pre-deal price, or drop it?", "options": [
        {"label": "Lumentum at pre-deal price", "consequence": "Seven peers, median yield 2.27%. Research target (12m) would be $177.01 (-4.74%)."},
        {"label": "Drop Lumentum", "consequence": "Six peers, median yield 2.31%. Research target (12m) would be $176.02 (-5.27%)."}], "recommended": 0,
        "reason": "Lumentum's Oct 30 price, moved with the five non-deal peers since, gives a 0.93% yield, still the lowest, so real data is kept: $177.01 (-4.74%) against $176.02 without it."}
    R = [sys.executable, os.path.join(os.path.dirname(HOOK), 'run.py'), 'rec_guard.py']
    out = run([], {'type': 'tool_use', 'id': 'c1', 'name': 'mcp__hearthbot__request_decision', 'input': inp}, case=None, hook=R)
    assert refused(out) and 'no case is written' in out, out


def test_card_that_changes_nothing_needs_no_case():
    c = card(0, labels=['This thread', 'A new one'], q='1. Which thread fixes the Intel page?', reason='shorter queue')
    for o in c['input']['options']: o['consequence'] = 'No model or trade change.'
    assert 'FULL CASE' not in run([], c, case=None)
    c['input']['options'][1]['consequence'] = 'No model change.'
    assert 'FULL CASE' in run([], c, case=None)


def test_the_cards_brief_carries_its_case():
    code = (f"import json, sys; sys.path.insert(0, {os.path.dirname(HOOK)!r}); import audit_gate as A; e = json.load(sys.stdin); "
            "print(A.case_section(e['tool_input'], e['transcript_path']))")
    R = [sys.executable, '-c', code]
    ok = run([], card(), hook=R)
    assert 'passed its own audit' in ok and '**Full case:' in ok, ok
    assert 'Owed, and not there: no case is written' in run([], card(), case=None, hook=R)
    c = card(0, labels=['This thread', 'A new one'], q='1. Which thread fixes the Intel page?', reason='shorter queue')
    for o in c['input']['options']: o['consequence'] = 'No model or trade change.'
    assert 'None is owed' in run([], c, case=None, hook=R)


def test_case_must_fit_the_card_and_be_audited():
    def bad(make, needle):
        out = run(M0, card(), case=make); assert refused(out) and needle in out, (needle, out)
    good = lambda i, L: (case_text(i), audit(case_text(i), L))
    assert not refused(run(M0, card(), case=good))
    bad(lambda i, L: (case_text(i), []), 'has not passed the pre-send audit')
    bad(lambda i, L: (case_text(i) + 'One more claim.', audit(case_text(i), L)), 'has not passed')
    bad(lambda i, L: (case_text(i), audit(case_text(i), L, 'fail')), 'failed this text')
    t = lambda i: case_text(i, rec=LABELS[0]); bad(lambda i, L: (t(i), audit(t(i), L)), 'no line')
    t2 = lambda i: case_text(i).replace(LABELS[0] + '**: x', LABELS[0] + '**: $221.38'); bad(lambda i, L: (t2(i), audit(t2(i), L)), 'does not hold the option line')
    t3 = lambda i: case_text(i, q='1. Another question'); bad(lambda i, L: (t3(i), audit(t3(i), L)), 'no case is written')
    # a failed audit's corrected text is not a case: the auditor can't supply what was missing
    bad(lambda i, L: (case_text(i), audit(case_text(i) + 'Unshown claim.', L, 'fail', corrected=case_text(i))), 'has not passed')


def test_renumbered_question_keeps_its_case():
    f = lambda i, L: (lambda t: (t, audit(t, L)))(case_text(i, q='2. Pick the DY share basis'))
    assert not refused(run(M0, card(), case=f))


def test_step_and_process_cards_need_no_case():
    step = card(0, reason='tests pass', labels=['Commit now', 'Hold the commit'], q='1. Commit the NVDA build?')
    for o in step['input']['options']: o['consequence'] = str(o.get('consequence') or '') + ' No model or trade change.'
    assert 'FULL CASE' not in run([msg('Auto mode blocked the git commit of the NVDA build.\n\n**Commit now**: as approved.\n**Hold the commit**: waits.', 'm0'), res('m0')], step, case=None)


def test_stored_case_never_goes_out_as_it_stands():
    t = case_text(card()['input'])
    out = run(POSTED, msg('Here is the case.\n\n' + t)); assert refused(out) and 'Newer evidence since the card' in out, out
    assert not refused(run(POSTED, msg(t + '\nNewer evidence since the card: news and 8-Ks to 9:40 PM ET, nothing that bears on it.')))


def test_missing_case_stops_the_card_through_the_runner():
    # card checks reach the session as notes (check rebuild 12-20); this refusal stays one, also beside a rule that only notes
    R = [sys.executable, os.path.join(os.path.dirname(HOOK), 'run.py'), 'rec_guard.py']
    assert refused(run(M0, card(), case=None, hook=R)) and refused(run(M0, card(reason=''), case=None, hook=R))
    out = run(M0, card(reason=''), hook=R); assert not refused(out) and 'no recommendation reason' in out, out


def test_unrelated_message_passes():
    assert not refused(run(POSTED, msg('Booked Last full year less fuel and republished the page.')))


# ---- 5. support for a change of method, and tests he rejected (Kilian 2026-12-25) ----
RUNNER = [sys.executable, os.path.join(os.path.dirname(HOOK), 'run.py'), 'rec_guard.py']
ROOT = tempfile.mkdtemp()
RALLY, RULE, LONG, RERUN = ('wrds/results/event_jump/README.md', 'valuation/adhoc/sector_rally_1224/RESULTS.md', 'valuation/adhoc/t_target_cell_1223/long_daily_results.txt', 'audit/again_1226/report.md')
for n, t in {RALLY: '456 rallies with no news lost 34% of their lead (17% to 55%); on price alone 3%, with news let in 11%.', RULE: '30% pull: miss 3% smaller in 2010-16, 4% smaller in 2017-24.',
             LONG: 'coverage lists 60\nERC 7.14', RERUN: 'The same 60 coverage lists again: half AI +0.40.', 'valuation/adhoc/sector_rally_1224/DESIGN.md': '30% 3% 4%'}.items():
    os.makedirs(os.path.dirname(os.path.join(ROOT, n)), exist_ok=True); open(os.path.join(ROOT, n), 'w').write(t)
os.makedirs(os.path.join(ROOT, 'thread-guard/rejected_tests'))
json.dump({'what': 'The sizing tests on random stock lists', 'files': ['valuation/adhoc/t_target_cell_1223/long_daily*'], 'holds': 'coverage lists', 'words': 'use books that resemble ours', 'message': 'cmsg_x'},
          open(os.path.join(ROOT, 'thread-guard/rejected_tests/a.json'), 'w'))
os.environ['RULES53_ROOT'] = ROOT; os.environ.pop('RULES53_REJECTED', None)
P = '/mnt/project-files/'
HALF = ("**Your worry holds: equal risk gives the AI stocks too little money for what you expect from them.** At its target sizes, Nvidia, Applied Materials, Credo and Intel get 28% of the money in stocks. They carry 60% of the risk and 58% of the gain we forecast. It is also why the page says to sell 4 Nvidia.\n\n"
        "I'd switch to a fixed split: half of stock money to AI, half to the rest, with equal risk inside each half. That is the most your 50% AI cap allows. I ran it through a copy of the live sizing code on the Dec 24 close:\n\n"
        "| Size in shares | Hold now | Equal risk (live) | Half AI |\n|---|---|---|---|\n| Nvidia | 16 | 7 | 14 |\n\n"
        "**Gemini's points on our book**\n- **AI gets 60% of the money:** breaks your 50% cap.\n- **Size by conviction:** in our 2008 to 2024 sizing test, leaning on expected returns lost 0.3 to 1.7 points a year against equal risk.\n\n"
        "**Against the split:** a 30% fall in all four AI stocks costs 9.3% of the book. The split has no past test of its own.")
RALLIES = ("You asked for empirical justification. We measured 456 one-day rallies of a US industry with no company news, 2000 to 2025.\n\n"
           "I recommend 30%. It also had the smallest average miss of the three on the multiple a year ahead, for companies in our names' industries: 3% smaller than today's rule in 2010-16 and 4% smaller in 2017-24.\n\n"
           f"[Rally test]({P}{RALLY}), [rule test and targets]({P}{RULE})")
NARROW = ("**My recommendation:** drop the pull to the two-year middle, and use only the narrow rule for big one-day sector jumps with no company news.\n"
          "- **Why:** across 456 such rallies (2000 to 2025), 34% was gone after three months, measured against the market and industries that didn't jump.\n"
          "- **Strongest point against it:** on price alone only 3% was gone, and with company news let in only 11%.")


def use(name, inp, uid, out='ok', err=False):
    return [{'type': 'tool_use', 'id': uid, 'name': name, 'input': inp}, {'type': 'tool_result', 'tool_use_id': uid, 'content': out, 'is_error': err}]


def says(t, before=()): return run(list(before), msg(t), hook=RUNNER)
def ready(out): return json.loads(out)['hookSpecificOutput']['permissionDecisionReason'].split(' ===\n')[1].split('\n=== END')[0]


def test_the_half_ai_post_is_refused_and_the_rest_goes():
    out = says(HALF); assert refused(out) and 'NO TEST BEHIND IT' in out, out
    left = ready(out); assert 'switch to a fixed split' not in left and '50% AI cap allows' not in left and '58% of the gain' in left, left
    assert not refused(says(left))
    # a link to a study of something else lower down is no support for it
    out = says(HALF.replace('sizing test, leaning', f'sizing test ([results]({P}{RULE})), leaning')); assert refused(out), out


def test_recommendations_that_named_their_evidence_pass():
    assert not refused(says(RALLIES)), 'links under the post hold the figures it argues with'
    assert not refused(says(NARROW, use('Read', {'file_path': P + RALLY}, 'r1'))), 'figures of a study opened here'
    assert refused(says(NARROW)), 'nothing linked and nothing opened'
    assert not refused(says(f"I'd switch the penalty on trades to 1%: [the test]({P}{RULE}) found the smallest miss there."))


def test_a_setting_resting_on_reaching_sizes_is_refused():
    assert refused(says('Replayed on our own nights with the penalty at each level.\n\nI still recommend 1%, because it lets every stock reach its size.'))


def test_a_page_counts_only_when_opened():
    u = 'https://core.ac.uk/download/131683052.pdf'; t = f"I'd lower the trading penalty: [Olivares-Nadal and DeMiguel]({u}) tuned it on past data and beat none on 4 of 5 datasets."
    assert refused(says(t)) and refused(says(t, use('WebFetch', {'url': u, 'prompt': 'x'}, 'w', 'HTTP 403', True)))
    assert not refused(says(t, use('WebFetch', {'url': u, 'prompt': 'x'}, 'w', 'text'))) and not refused(says(t, use('Bash', {'command': f'curl -sL "{u}" -o a.pdf'}, 'w', '')))


def test_missing_files_and_designs_are_no_support():
    for f in ('valuation/adhoc/sector_rally_1224/DESIGN.md', 'valuation/adhoc/none_1/RESULTS.md', 'valuation/RULES.md'):
        assert refused(says(f"I'd switch to equal weights in every stock, see [this]({P}{f}).")), f


def test_what_is_no_method_change_passes():
    for t in ("The evidence doesn't support giving AI more money than equal risk does, so I'd keep equal risk for now.",
              "I'd leave the 3.5% penalty alone until a proper test is done.", "I'd test a lower trading penalty on hundreds of stocks first.",
              "I have no evidence yet for giving AI half the stock money. The test on books like ours is running.",
              "I'd change the call if more of our own nights showed it reversing nearly as often as no penalty.",
              "I'd split the plugin change into two pull requests and cut the check's limit on message size.",
              "You're right, I had no evidence for half, so I withdraw it. My recommendation was to give AI half of stock money.".replace('My recommendation was', 'It was'),
              'You asked about "I\'d switch to a fixed split: half of stock money to AI".', "I recommend buying 4 Nvidia shares at the open."):
        assert not refused(says(t)), t


def test_a_rejected_test_is_refused_whatever_it_is_linked_for():
    keep = f"I'd keep equal risk for now.\n\n**Our own test** (2008 to 2024, with [stand-in forecasts]({P}{LONG})) found nothing better. The live setting stays."
    out = says(keep); assert refused(out) and 'REJECTED TEST' in out and 'books that resemble ours' in out, out
    assert LONG not in ready(out) and 'The live setting stays.' in ready(out)
    assert refused(says(f"I'd switch to half AI in the book ([test]({P}{LONG})).")) and refused(says(f"I'd switch to half AI in the book ([test]({P}{RERUN}))."))
    assert not refused(says('That test is out. You were right that its books do not resemble ours.'))


def test_cards_need_support_and_hold_no_rejected_test():
    q = dict(labels=['Half AI', 'Keep equal risk'], q='1. How should stock money be split?')
    def c(rec, reason): x = card(rec, reason, **q); x['input']['options'][0]['consequence'] = 'Half of stock money to AI. Nvidia 14 shares.'; return x
    why = 'It gives the AI stocks the share of the gain we forecast, $1 (+1.0%)'
    out = run([], c(0, why), hook=RUNNER); assert refused(out) and 'NO TEST BEHIND IT' in out, out
    assert not refused(run([], c(1, why), hook=RUNNER)), 'keeping what is live needs none'
    has = lambda f: lambda inp, log: (lambda t: (t, audit(t, log)))(case_text(inp, extra=f'[Test]({P}{f})\n'))
    assert not refused(run([], c(0, why), has(RULE), RUNNER))
    out = run([], c(0, why), has(LONG), RUNNER); assert refused(out) and 'REJECTED TEST' in out, out


def test_the_text_handed_over_by_another_check_leaves_it_out():
    import way_out as W, rec_guard as G
    G.rejections.cache_clear(); G.rejected.cache_clear()
    assert 'switch to' not in W.untested(HALF, '/nonexistent') and W.untested('Plain words.', '/nonexistent') == 'Plain words.'


def test_recording_a_rejection_needs_his_own_words():
    log = os.path.join(ROOT, 'his.jsonl'); open(log, 'w').write(json.dumps({'id': 'cmsg_1', 'at': 'x', 'body': '> Our own test beat it\n\nstop using these'}) + '\n')
    env = dict(os.environ, KILIAN_LOG=log, RULES53_REJECTED=os.path.join(ROOT, 'rej'))
    go = lambda m, w, f=RULE: subprocess.run([sys.executable, HOOK, 'reject', '--message', m, '--words', w, '--what', 'x', f], capture_output=True, text=True, env=env).returncode
    assert go('cmsg_1', 'Our own test beat it') and go('cmsg_2', 'stop using these') and go('cmsg_1', 'stop using these', 'audit/none/report.md') and go('cmsg_1', 'stop using these', '*')
    assert not os.path.exists(env['RULES53_REJECTED']) and go('cmsg_1', 'stop using these') == 0 and len(os.listdir(env['RULES53_REJECTED'])) == 1



if __name__ == '__main__':
    fails = 0
    for n, f in sorted(globals().items()):
        if n.startswith('test_') and callable(f):
            try: f(); print('ok  ', n)
            except AssertionError as e: fails += 1; print('FAIL', n, e)
    sys.exit(1 if fails else 0)

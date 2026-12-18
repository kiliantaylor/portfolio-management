#!/usr/bin/env python3
"""Tests for wording_check.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_wording_check.py)."""
import json, os, subprocess, sys, tempfile
KLOG = os.environ['KILIAN_LOG'] = os.path.join(tempfile.mkdtemp(), 'kilian_messages.jsonl')  # never the live record
FIX = os.path.join(tempfile.mkdtemp(), 'ai_fixture.json')  # ai-name: ai_cap.py verdicts and coverage, injected (real data: see main)
json.dump({'ai': {'ANET': 'semis_ai loading 0.38 >= 0.30', 'AMD': 'watchlist semi', 'MU': 'watchlist semi', 'VRT': 'corr 0.47 to AI basket >= 0.30',
                  'KEYS': 'corr 0.50 to AI basket >= 0.30', 'NVDA': 'named list', 'AVGO': 'named list', 'AMAT': 'named list',
                  'CRDO': 'watchlist semi', 'INTC': 'watchlist semi', 'TSM': 'watchlist semi'},
           'covered': ['ABT', 'AMAT', 'AVGO', 'CRDO', 'INTC', 'NFLX', 'NVDA', 'T', 'DY', 'TT', 'BE']}, open(FIX, 'w'))
os.environ['WORDING_AI_FIXTURE'] = FIX
LADDER = os.path.join(os.path.dirname(FIX), 'ladder.jsonl'); open(LADDER, 'w').close()
os.environ['LADDER_LOG'] = LADDER  # unopenable: source_ladder.py rows go to a temp log
EDGAR = os.path.join(os.path.dirname(FIX), 'edgar.jsonl'); open(EDGAR, 'w').close()
os.environ['EDGAR_LOG'] = EDGAR  # filing-claim: edgar_filings.py answers go to a temp log
ABSENCE = os.path.join(os.path.dirname(FIX), 'absence.jsonl'); open(ABSENCE, 'w').close()
os.environ['ABSENCE_LOG'] = ABSENCE  # absence: absence_search.py rows go to a temp log
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wording_check as W
HOOK = W.__file__

BAD = {
    # plain-english (RULES 52): Kilian 2026-12-10 AVGO thread, "don't say this stuff i have no context for what it is"
    # Kilian 2026-12-16 "i have no clue what this means": file names, paths and step codes in the text
    'plain-english': ['multiple_remark.json (step 2h3).', 'Run `python3 valuation/name_update.py fix U AVGO` next.', 'NIGHTLY 6a writes it.',
                      '(pick_check 61b5c35b92; also xpu_share eca89c849c and hs_self_funded 383d94a7f6)',
                      'The check flagged hit 61b5c35b92.', 'Row `xpu_share` moved.', 'Fixed in commit 3eba46e.',
                      'The dc_mor row is now 0.2494 (data/x.json).', 'Card 1 is on STD_MODEL_MEAN_CENTRE.',
                      'Session 4f2a91c0-1b2c-4d3e-8f90-a1b2c3d4e5f6 ended.'],
    'research-target': ['Our fair value is 120.', 'FV moves to 98.'],
    'upside-downside': ['The bull case is 140.', 'bear scenario at 80', 'Bullish on AMAT'],
    'times-et': ['Ran at 14:05 UTC.', 'filed 13:28Z', 'by 9am UTC'],
    'no-lint': ['The lint flagged two rows.', 'it passed linting'],
    'no-fees': ['Trading fees eat the gain.', 'after fees the trade is worse', 'commission per trade'],
    'agent-views': ['Option B: 0x research weight', 'set research weight 0', 'drop the agent forecasts', 'market-only sizing'],
    'obvious-question': ['Should I fix it in a new thread?', 'Found a bug. Want me to fix it?', 'Do you want me to rebuild AMAT?',
                         'Would you like me to republish the page?', 'Shall I go ahead?', 'OK to merge PR #47?',
                         'I can rerun it now, or should I wait for the nightly?', 'Proceed?',
                         'If you want, I\u2019ll test no step against 0.10 on the matched books and bring you the result.',
                         'I can rebuild AMAT if you\u2019d like.', 'Let me know if you want the full table.',
                         'Happy to rerun it if you say so.', 'Should I fix it',
                         # Kilian 2026-12-16 "that's supposed to be a card btw": the two text asks that got through
                         'The Google Sheets move needs one click from you. Please [turn on the Drive API](https://console.developers.google.com/apis/api/drive.googleapis.com/overview?project=131309117577) and tell me when it\'s on. [PR 133](https://github.com/kiliantaylor/portfolio-management-settings/pull/133) still needs your merge too.',
                         '**Needs you:** please merge [PR 133](https://github.com/kiliantaylor/portfolio-management-settings/pull/133). Auto mode blocked me from merging it.',
                         'PR 140 still needs your merge.', 'Can you merge PR 12?', 'Let me know when the API is on.'],
    'tolerance-match': ['The recomputed path matches the stored one within 0.01M.', 'It ties out to within a cent.',
                        'Sheet and engine agree within 1e-7.', 'the two builds are within 0.2% of each other',
                        'the shares match to within 0.01M of the schedule'],
    'close-enough': ['The gap is close enough to leave.', 'An immaterial 0.2% difference.', 'that is a rounding error'],
    'upside-label': ['Target 120 (+12% upside).', 'upside of 15% on the new target', 'NVDA: 8% downside.'],
    'no-promise': ["Understood. From now on I'll just act when the answer is obvious.", 'Going forward I will check first.',
                   "This won't happen again.", "I'll make sure the page is right.", 'I will always rebuild the Sheet.',
                   'From now on I\u2019ll say which number actually sets a value and where it comes from.',
                   'Going forward, every value names its source.', 'Next time I\u2019ll check.', 'I\u2019ll make sure to cite it.',
                   'Saved as a standing rule: check live impact before starting found work.', 'I added this to memory so it never happens again.',
                   "Noted as a lesson.", "I'll check whether it touches a live number before starting any thread.",
                   "I'll stop starting threads on old rounds.", "We won't start a thread on a superseded round again.",
                   'Recorded it in project memory as a rule.'],
    'fix-known-false-blocks': ['It could wrongly block a routine check-in.', 'Risk: a false block on a legitimate thread start.',
                               'It might falsely refuse a task you asked for whose text does not quote you.',
                               'On my own: a task marked as your request passes in any session you wrote in.',
                               'What it still needs: the check does not cover scheduled tasks.', 'Limitation: the hook only checks posts.'],
    'untested-cant': ['It could wrongly block a scheduled task whose prompt hides found work behind "continue", which no check can tell from a real check-in.',
                      "This can't be designed out.", 'The record cannot be made unforgeable from inside a session.',
                      "It's inherent to how hooks run.", "There's no way to fix the seam before the print."],
    'value-source': ['The lot band floor is 1%.', 'Research weight stays at 0.75 for now.'],
    'ai-name': ['New idea: ANET for the watchlist.', 'Consider AMD as a swap-in for NFLX.', 'MU looks like a good pick.',
                'Worth researching VRT next.', 'KEYS is worth a look.', '`ANET` is a strong candidate.', 'Buy $MU here.',
                'We could add another AI play to the watchlist.', 'I suggest a new data-center name for the bench.',
                'Consider AMD, an INTC peer, as a swap-in.', 'Swap NFLX into VRT.'],
    'own-view': ["11 prints with near-zero correlation, so it doesn't tell us much.", 'The whisper is unconfirmed, so we ignore it.',
                 'Too few prints to act on, so we stay put.', 'Our view is not substantiated yet; we give it no weight.',
                 'The beat pattern is probably just noise.', 'I would set aside our own forecast here.',
                 'With only 6 quarters we should not lean on it and wait for confirmation.',
                 'The read is unproven, so we default to consensus.', 'It does not really tell us much yet.'],
    # filing-claim (RULES 42): the 2026-12-07 NVDA thread line and other filing-existence claims with no edgar_filings.py answer
    'filing-claim': ["I couldn't confirm whether a separate 8-K under Item 4.02 (non-reliance on financial statements) was filed, "
                     "because EDGAR's 8-K list refused the fetch.", 'We could not verify if NVDA filed an 8-K.',
                     'It is unclear whether an Item 4.02 notice went in.', 'NVIDIA filed no 8-K with Item 4.02 in November.',
                     'There was no 8-K after the NT 10-Q.', 'AMAT has not filed its 10-Q.', 'NVDA filed an NT 10-Q on Dec 4.',
                     'EDGAR blocked the 8-K lookup.', 'They may have filed an 8-K/A.'],
    # no-defer: the 2026-12-02 CRDO thread lines and other ways of putting approved work off (RULES 33)
    'no-defer': ["The update round has to be dated on today's close, so it starts at 4:25pm ET.",
                 '\u25cb Start the update round on today\u2019s close (4:25pm ET)', "I'll start the round after the close.",
                 'It goes live at the nightly.', "I'll rebuild the Sheet tomorrow.", "We'll wait for the close to run it.",
                 'The new target goes live tonight.', 'The fix lands with the next nightly.', 'I will publish it this evening.'],
    # no-park: the 2026-12-08 T thread lines and other ways of leaving found work for a later round (Kilian 12-08)
    'no-park': ['One open point: the slower fiber pace may argue for a lower 2027 fiber take rate than the 5.5% now in the model.',
                "I haven\u2019t sized that yet; it\u2019s logged for T\u2019s next update.", 'It is logged for the next update.',
                'I will look at the take rate at the next run.', 'Noted for a later pass.', 'We can revisit the margin later.',
                'The capex line is not modeled yet.', 'Leaving the buyback as a follow-up.', 'That still needs to be sized.',
                '\u25cb Size the 2027 take rate at T\u2019s next update', "I didn't check the peer set."],
    # no-offer: the 2026-12-09 Itô design thread line, the coordinator's relay of it, and other conditional study offers
    'no-offer': ['Test plan, if you want it run.', 'The doc has a test plan if you want it.', "Say the word and I'll test the k rule.",
                 'The backtest is ready to run whenever you are.', 'A study of the lag is in the doc, if useful.',
                 'I can run the OOS split on your go.', 'Test plan (awaiting your go): three windows.',
                 'Should you want it, the grid sweep is set up.'],
    # absence (RULES 43): the 2026-12-09 Modine recap lines and other none-exists claims with no logged search
    'absence': ["We never had our own target on this name (it has no runs), so there\u2019s no model figure to compare against.",
                'There was no bid level to measure it against, so nothing was obviously wrong.', 'No price was reported for the Samsung talks.',
                'The deal value was not disclosed.', 'MOD has no research target of our own.', "We don't have a model on Modine.",
                'No bid was reported.', 'There is no target on record for MOD.', 'The terms were undisclosed.'],
    # unopenable (RULES 40): the GOOGL review thread lines and other ways of saying a page did not open, with no ladder logged
    'unopenable': ["The Goldman, Benzinga and Beth Kindig pages wouldn't open.", 'The Benzinga article failed to load.',
                   'The I/O Fund post is paywalled.', 'The page was dead when I tried.','The Goldman note returns a real 404.', 'Medium blocked the fetch of that piece.',
                   'Could not access https://www.goldmansachs.com/insights/x.', 'The source is behind a login wall.',
                   'The PDF timed out twice.', 'Seeking Alpha page was inaccessible.'],
}
GOOD = ['The recomputed path is identical to the stored one.', 'The print lands within the next two weeks.', 'It matches within the quarter we booked.', 
        'The check that re-reads changed rows flagged the XPU share row.', 'Fixed in [this commit](https://github.com/o/r/commit/3eba46e1).',
        'See [the brief](/mnt/project-files/runs/2026-12-10/AVGO/gate/brief_pick_check.md) and the update script.', 'Revenue was 1234567 in 2025.',
        'The decade-long facade held; deadbeef added.', 'Plans are in [plan.md](/mnt/project-files/notes/plan.md); and/or buy/sell.', '_Edited: fixed the date._',
        'Research target (12m) 120, upside 140, downside 80.', 'Target 120 (+4% change); +12% upside vs the last price.',
        'Upside of 15% from the last close.', 'The gap is 1.1B (5%); fixing it now.', 'Filed at 8:28am ET.', 'These risks bear on the multiple.',
        'Fees are not shown.', 'NFLX ad fees rise' , 'research weight 0.5-1x', 'The forecast checks stay.',
        'See [doc](https://x.com/fair-value-bull) for analyses.', '```\nSTD_MODEL_MEAN_CENTRE = 0.75\n```', 'license, labeled, modeled',
        'Which of the two would you pick: 20% or 25%?', 'What price did the fill get?', 'I fixed it and republished.', 'The hook refuses it from now on (commit abc123).', 'The live job runs next at 1pm ET.',
        'Next I\'ll commit and push the hook.', 'I will always rebuild the Sheet (the wording check, PR #53).',
        'A claim that something can\'t be designed out is now refused unless a reviewer tried and failed.',
        'I added your rule as rule 63.', "That refusal is fixed in the pending change. The record lives in each container now, so the guard won't cover the shared folder at all.", 'Checklist steps and fresh findings about false alarms were being read as leftover weak spots.', 'Your new rule is written up as rule 63, enforced by the new merge gate.',
        'Kilian wrote "this can\'t be fixed?" and I disagreed.', 'I can\'t see the page yet, so I\'m opening it another way.',
        'The false block on check-ins is fixed: they pass now.', 'Scheduled tasks are now covered.',
        'A session where you never wrote must attach your message, because the check cannot see other sessions.',
        'The INTC round does not cover FY2030.', 'Nothing is left out.',
        "The test doesn't cover FY2030 yet, so I'm adding that year now.".replace("doesn't cover FY2030 yet, so I'm adding", 'covers FY2030 after I added'),
        'The model falls back to the industry median for margin.',
        '✓ Let check-ins on work already running pass without a live-impact line', "I'm fixing every weak spot I know of in these checks now.",
        'The check now catches any weak spot, either a false block or a gap a check lets through, however labelled: risk, caveat, limitation, still needs.', 'A false alarm was refused yesterday.',
        'Saved the CRDO customer facts to memory.', 'Added the AVGO round to the queue.', 'The check refuses it; saved as a rule in PR #142.',
        "I'll check the filing before posting the number.", 'I stopped the run.', 'Noted, starting now.',
        'The lot band floor is 1% ([review settings](/mnt/project-files/valuation/data/review_settings.json)).', 'Vol target stays 20% (Kilian card 11-30).',
        'NFLX is at 61.45 and the trim is at 68.52.', 'Width floor 0.8 measured on WRDS 2005-24.',
        'He asked "should we ship this" earlier.'.replace('should we', 'did we'),
        # ai-name: held/covered AI names, peers, read-throughs, news, the ban itself, non-AI ideas
        'NVDA add is on the page.', 'AVGO is a good buy here.', 'AMAT and CRDO are held AI names; the AI cap holds back buys of new AI names.',
        'TSM is a peer for INTC.', 'AMD and MU are in the INTC peer set; their read-through lifts the target.', 'AMD fell 4% today.',
        'Pregate REFUSED ANET: AI name.', 'No new AI names (RULES 1).', 'PLTR is a good idea to research next.', 'HRMY swap for NFLX is pending.',
        'The GPU supplier TSM reported; that reads through to NVDA.', 'AI 39% of stocks (cap 50%).', 'VRT is a customer of NVDA.',
        'MU raised its HBM guide; that reads through to AMAT.', 'There will be no more AI ideas.',
        # own-view: acting on a view in proportion to its evidence, the rule itself, plain sample-size facts
        'Our view is unconfirmed after 11 prints, so it gets a smaller tilt in proportion to its evidence.',
        'Unconfirmed is not wrong: we still size it at half the full tilt.', 'We never dismiss our own view because it is unproven.',
        'The study has 11 prints and a 0.04 correlation across them.',
        'The whisper is above the guide, so we lean on it.', 'Consensus moved 2% after the print.',
        # no-defer: work started now, past tense, outside events, automated job schedules
        'Starting the CRDO round now.', 'I started it at 10:38am ET.', 'Credo reports tomorrow after the close.',
        "I'll run the post-print update once Credo reports after the close.", 'The nightly re-marks the close.',
        'The live job runs next at 1pm ET.', 'Run the gate',
        # no-park: work under way now, a handoff to a new thread, code behavior at a next run, outside events, quotes
        "I haven't sized that yet; sizing it now.", "I haven't sized that yet, so I asked the coordinator for a new thread.",
        "The guided-quarter cap applies at each name's next run.", "The gate refuses at each name's next update.",
        'I sized it: 5.1% take rate, target 27.40.', 'Kilian said "logged for the next update" is not allowed.',
        'We never leave work logged for the next update.', 'I will rerun it once AT&T reports in January.', 'The next print is Jan 28.',
        # no-offer: a study under way, handed to a new thread, already run, Kilian's own action, the rule quoted
        'Test plan: running it now.', 'The test plan is in the doc; I asked the coordinator for a new thread to run it.',
        'I ran the test; results are in the doc.', 'If you want to read the doc, it is linked above.', 'The study finished: IC 0.06.',
        'Kilian said "if you want it run" should never be written.', 'Your call on the k rule: card below.',
        # absence: no claim of absence, conditional or future, the rule itself, a figure stated
        'No new target until Kilian says.', 'BE and TT get no update round.', 'No changes to the book today.', 'There is no print until Jan 28.',
        'Samsung bid $7.5-8B per Seoul Economic Daily.', 'There was no reply from the coordinator.',
        'Never say there was no bid unless the full search ran (RULES 43).',
        # unopenable: pages that opened, non-page blocks, the rule itself
        'Every page opened.', 'The Benzinga article opened via its node URL.', 'The PR is blocked on review.',
        'Never say a page would not open unless every route failed (RULES 40).',
        'None of the pages were blocked.', 'The forecast checks refuse a stale source.',
        # 12-17 review: a removed rule "is gone", not a page
        'The hour of leeway on the page check is gone: any page change now flags a republish right away.',
        'The engine re-run refusal is gone: an edited model stays live on its last engine values.',
        # filing-claim: future filings, figures quoted from a filing, a linked filing, the rule itself
        'The 10-Q is due Dec 14.', "I'll run the post-print update once the 10-Q files.", 'Gross margin was 70% in the 10-Q.',
        'AMAT filed its 10-Q [here](https://www.sec.gov/Archives/edgar/data/6951/000000695126000012/x.htm).',
        'Never say a filing is missing unless the filing search answered (RULES 42).']


_LOGS = tempfile.mkdtemp()   # never the running session's own record


def run(ev):
    r = subprocess.run([sys.executable, HOOK], input=json.dumps(ev), capture_output=True, text=True,
                       env=dict(os.environ, THREAD_GUARD_LOG_DIR=_LOGS, THREAD_GUARD_SHARED=_LOGS))
    return json.loads(r.stdout) if r.stdout.strip() else None


def ladder_flow():
    """unopenable end to end: refused until every route is logged and each logged search / fetch is in the transcript."""
    import importlib
    sys.path.insert(0, W.VAL); L = importlib.import_module('source_ladder')
    n, U = 0, 'https://www.goldmansachs.com/insights/articles/gone-note'
    claim = f'The Goldman note ({U}) returns a real 404.'
    # readability review removed (Kilian 2026-12-16 "dude fix whatever you implemented"): an AI prompt hook's refusal ends the turn
    # and it refused plain words; no PreToolUse prompt hook may judge posts, the pattern check above stays
    hj = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hooks.json')))
    assert not [e for e in hj['hooks']['PreToolUse'] if any(h.get('type') == 'prompt' for h in e['hooks'])]; n += 1
    d = tempfile.mkdtemp(); tp = os.path.join(d, 't.jsonl'); open(tp, 'w').close()
    # plain-english skips Claude Docs payloads: the Sheet importFile asset id (AMZN thread 2026-12-13) and workbook keys pass
    imp = {'tool_name': 'mcp__Claude_Docs__update', 'transcript_path': tp, 'tool_input': {'engine': 'workbook', 'opId': 'import-AMZN-2026-12-13',
           'ref': {'object': 'node', 'id': 'n1'}, 'payload': {'kind': 'importFile', 'asset': '4f2a91c0-1b2c-4d3e-8f90-a1b2c3d4e5f6'}}}
    assert run(imp) is None, run(imp); n += 1
    assert not any(p.startswith('plain-english') for p in W.problems('cell xpu_share 61b5c35b92', 'mcp__Claude_Docs__update')); n += 1
    assert any(p.startswith('plain-english') for p in W.problems('row xpu_share', 'mcp__hearthbot__post_message')); n += 1
    # 12-17 replay: a Markdown link in a sentence about something else being unreachable is not a page claim
    assert not W.unopenable_claims("The fix is merged ([PR 166](https://github.com/o/r/pull/166)), but I can't reach that Sheet's script editor from here.", None); n += 1
    # a brief addressed to the fix thread hands its gap over as the work
    assert not W.fixable_risks('False block for the check-fix thread: the wording check refused a post for a split. A split like 60/40 should pass.', brief=True); n += 1
    # 12-17 false block: a split of numbers written with slashes is not a path; real paths still are
    assert not any(p.startswith('plain-english') for p in W.problems('Our rough split is 50/30/20, a 60/40 book.', 'mcp__hearthbot__post_message')); n += 1
    assert any(p.startswith('plain-english') for p in W.problems('Saved to /tmp/a/b and ./x/y.', 'mcp__hearthbot__post_message')); n += 1
    def tx(*uses):
        with open(tp, 'w') as f:
            for i, (name, inp) in enumerate(uses):
                f.write(json.dumps({'message': {'content': [{'type': 'tool_use', 'id': f'u{i}', 'name': name, 'input': inp}]}}) + '\n')
    P = W.unopenable_claims(claim, tp); assert P and 'no route was tried' in P[0], P; n += 1
    gone = lambda url, timeout=40: (404, 'text/html', b'<html><title>Not found</title></html>', url)
    L.exhaust(U, get=gone, run=lambda url: dict(status=404, text='', title='404'))
    P = W.unopenable_claims(claim, tp); assert P and 'fetch_tool' in P[0] and 'syndicated' in P[0], P; n += 1
    L.log_agent(U, 'fetch_tool', 'WebFetch got HTTP 404 Not Found page')
    L.log_agent(U, 'syndicated', 'no Yahoo, Nasdaq, Finviz or MarketBeat copy in the results', query='goldman gone note yahoo finance')
    L.log_agent(U, 'author_original', 'no companion post on the author page or Substack', query='goldman gone note substack')
    P = W.unopenable_claims(claim, tp); assert P and 'fetch_tool' in P[0], P; n += 1        # logged, but not in this thread's tool calls
    tx(('WebFetch', {'url': U, 'prompt': 'x'}), ('WebSearch', {'query': 'goldman gone note yahoo finance'}))
    P = W.unopenable_claims(claim, tp); assert P and 'author_original' in P[0], P; n += 1   # one search still missing
    tx(('WebFetch', {'url': U, 'prompt': 'x'}), ('WebSearch', {'query': 'goldman gone note yahoo finance'}),
       ('WebSearch', {'query': 'Goldman gone note Substack'}))
    assert W.unopenable_claims(claim, tp) == []; n += 1
    assert any(r.get('kind') == 'verified' for r in L.rows(U)); n += 1
    assert W.unopenable_claims(claim, None) == []; n += 1                                  # verified rows count in other threads
    U2 = 'https://en.wikipedia.org/wiki/Example'
    ok = lambda url, timeout=40: (200, 'text/html', ('<html><title>Example</title><body>' + 'text ' * 400 + '</body></html>').encode(), url)
    L.exhaust(U2, get=ok, run=lambda url: dict(status=200, text='text ' * 400, title='Example'))
    P = W.unopenable_claims(f'The page {U2} would not open.', tp); assert P and 'opens' in P[0], P; n += 1
    out = run({'tool_name': 'mcp__hearthbot__post_message', 'transcript_path': tp,
               'tool_input': {'text': "The Goldman, Benzinga and Beth Kindig pages wouldn't open."}})
    assert out and 'unopenable' in out['hookSpecificOutput']['permissionDecisionReason'], out; n += 1
    return n


def absence_flow():
    """absence end to end: refused with no search, refused while the search has unread hits, passes once cleared; a deal claim
    also needs a figure search and a non-English search, each in this thread's own WebSearch calls."""
    import importlib
    sys.path.insert(0, W.VAL); A = importlib.import_module('absence_search')
    n, d = 0, tempfile.mkdtemp()
    val = os.path.join(d, 'valuation'); os.makedirs(os.path.join(val, 'data')); os.makedirs(os.path.join(val, 'runs', '2026-11-05', 'NVDA'))
    json.dump({'MOD': {'symbol': 'MOD', 'round': '2026-11-05', 'research_target': 183.43}}, open(os.path.join(val, 'data', 'assumption_grades.json'), 'w'))
    json.dump({'NVDA': 1}, open(os.path.join(val, 'runs', '2026-11-05', 'conviction.json'), 'w'))
    git = lambda cmd, **k: type('R', (), dict(returncode=0, stdout='', stderr=''))()
    tp = os.path.join(d, 't.jsonl'); open(tp, 'w').close()
    def tx(*qs):
        with open(tp, 'w') as f:
            for i, q in enumerate(qs):
                f.write(json.dumps({'message': {'content': [{'type': 'tool_use', 'id': f'u{i}', 'name': 'WebSearch', 'input': {'query': q}}]}}) + '\n')
    tgt = "We never had our own target on MOD (it has no runs)."
    P = W.absence_claims(tgt, tp); assert P and 'no store search' in P[0], P; n += 1
    A.search('MOD', 'Modine', val=val, root=d, run=git)
    P = W.absence_claims(tgt, tp); assert P and 'assumption_grades.json' in P[0], P; n += 1      # the Nov 5 target is found
    P = W.absence_claims('We never had a target on this name.', tp); assert P and 'MOD' in P[0], P; n += 1   # "this name" = last searched
    P = W.absence_claims("Modine never had a model of ours.", tp); assert P and 'hits' in P[0], P; n += 1    # company name maps to MOD
    fail = lambda cmd, **k: type('R', (), dict(returncode=128, stdout='', stderr='fatal: detected dubious ownership'))()
    A.search('ZZZ', val=val, root=d, run=fail)
    P = W.absence_claims('ZZZ has no target of our own.', tp); assert P and 'dubious' in P[0], P; n += 1      # git failing is not a clean search
    A.search('ZZZ', val=val, root=d, run=git)
    assert W.absence_claims('ZZZ has no target of our own.', tp) == []; n += 1                             # clean search on every store
    deal = 'There was no bid level for ZZZ to measure it against.'
    P = W.absence_claims(deal, tp); assert P and 'figure' in P[0] and 'language' in P[0], P; n += 1
    A.log_press('ZZZ', 'Samsung ZZZ acquisition billion', 'en', 'Bloomberg: talks, no figure')
    A.log_press('ZZZ', '\uc0bc\uc131 ZZZ \uc778\uc218 \uc5b5', 'ko', 'none')
    P = W.absence_claims(deal, tp); assert P and 'not in this thread' in P[0], P; n += 1                    # logged, never searched here
    tx('Samsung ZZZ acquisition billion')
    P = W.absence_claims(deal, tp); assert P and 'language' in P[0], P; n += 1
    tx('Samsung ZZZ acquisition billion', '\uc0bc\uc131 ZZZ \uc778\uc218 \uc5b5')
    assert W.absence_claims(deal, tp) == []; n += 1
    try: A.clear('MOD', 'short'); raise AssertionError('short --why passed')
    except ValueError: n += 1
    A.clear('MOD', 'read assumption_grades.json: the Nov 5 target is the dropped-name round, claim reworded to cite it')
    assert W.absence_claims('MOD has no research target of our own.', tp) == []; n += 1
    out = run({'tool_name': 'mcp__hearthbot__post_message', 'tool_input': {'text': 'No price was reported for the QQQQ talks.'}})
    assert out and 'absence' in out['hookSpecificOutput']['permissionDecisionReason'], out; n += 1         # coordinator posts too (no transcript)
    return n


def filing_flow():
    """filing-claim end to end: refused with no answer, refused when the claim contradicts the answer, passes on a match."""
    n = 0
    def put(**kw):
        row = dict(utc=W.dt.datetime.now(W.dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), sym='NVDA', cik=1045810, name='NVIDIA CORP',
                   form='8-K', item='', since='2026-11-01', until='2026-12-07', answer='NO', filings=[], routes=[])
        row.update(kw)
        with open(EDGAR, 'a') as f: f.write(json.dumps(row) + '\n')
    open(EDGAR, 'w').close()
    unsure = "I couldn't confirm whether NVDA filed an 8-K under Item 4.02, because EDGAR's 8-K list refused the fetch."
    neg, pos = 'NVIDIA filed no 8-K with Item 4.02 since Nov 1.', 'NVDA filed an 8-K with Item 4.02 on Dec 3.'
    for c in (unsure, neg, pos): P = W.filing_claims(c); assert P and 'no edgar_filings.py answer' in P[0], P; n += 1
    put(item='4.02', answer='NO')
    P = W.filing_claims(unsure); assert P and 'answered NO' in P[0] and 'never "could not confirm"' in P[0], P; n += 1
    assert W.filing_claims(neg) == []; n += 1
    P = W.filing_claims(pos); assert P and 'not YES' in P[0], P; n += 1
    P = W.filing_claims('AMAT filed no 8-K with Item 4.02 since Nov 1.'); assert P and 'no edgar_filings.py answer' in P[0], P; n += 1  # other company
    open(EDGAR, 'w').close(); put(item='4.02', answer='FAILED')
    assert W.filing_claims("Every route failed, so I couldn't confirm whether NVDA filed an 8-K under Item 4.02.") == []; n += 1
    open(EDGAR, 'w').close()
    put(item='4.02', answer='NO', utc='2026-01-01T00:00:00Z')  # stale: a NO answer counts for 24 hours
    P = W.filing_claims(neg); assert P and 'no edgar_filings.py answer' in P[0], P; n += 1
    out = run({'tool_name': 'mcp__hearthbot__post_message', 'transcript_path': '',
               'tool_input': {'text': "I couldn't confirm whether a separate 8-K under Item 4.02 was filed, because EDGAR's 8-K list refused the fetch."}})
    assert out and 'filing-claim' in out['hookSpecificOutput']['permissionDecisionReason'], out; n += 1
    open(EDGAR, 'w').close()
    return n


def brief_cases():
    """fixable_risks on hand-off briefs: a gap passes only where the brief orders its fix (coordinator 12-17, exact per gap)."""
    F = lambda t: W.fixable_risks(t, brief=True)
    assert F('Build it. Known gap: the hook only checks posts.')                  # an order nearby, but not for this gap
    assert F('Known gap: the hook only checks posts. Thanks.')
    assert not F('Known gap: the hook only checks posts. Fix that too.')
    assert not F('Fix the hook: it only checks posts.')
    assert not F('Make the hook also check cards; today the hook only checks posts.')
    assert not F('Kilian: "the hook only checks posts, a known gap". Done.')       # a quote reports nothing of ours
    assert not F("The can't check now also treats \"impossible\" as a can't claim.")
    assert not F("The 12-11 round still needs its gate before it goes live.")
    assert F('The merge gate still needs a test for cards.')
    assert not F('That was fixed. The hook now checks cards too.')
    assert F('That was fixed. The hook still only checks posts.')
    # 12-17 replay: a check's refusal in the passive, and Kilian's question reported, are not our weak spots
    assert not F('The weak-spot check now lets a hand-off through when it asks for the fix, and a plain report of a leftover weak spot is still refused.')
    assert not F('Kilian asked whether counting only new refusals of messages that went out undercounts false positives.')
    assert F('The check still only checks posts, a known gap.')
    # no-park: the next sentence says the work is under way now (however long), or "I'm <doing> it"
    assert not W.parked("I assumed scheduled tasks only carry recurring work, but they can set found work up for later just like a thread start can. I'm extending the check to scheduled tasks, reminders and later wake-ups now.")
    assert not W.parked("The other is the check on putting work off, which waves through any delay once you've named any later time. I'm tightening both.")
    assert W.parked("That is logged for the next update. I'm leaving it there.")
    assert W.parked("That is logged for the next update.")
    return 18


def main():
    n = brief_cases()
    for rule, xs in BAD.items():
        for x in xs:
            P = W.problems(x); assert any(p.startswith(rule) for p in P), (rule, x, P); n += 1
    for x in GOOD:
        assert not W.problems(x), (x, W.problems(x)); n += 1
    d = tempfile.mkdtemp(); tp = os.path.join(d, 't.jsonl'); open(tp, 'w').close()
    ev = {'tool_name': 'mcp__hearthbot__post_message', 'tool_input': {'text': 'fair value 120'}, 'transcript_path': tp}
    out = run(ev); assert out and out['hookSpecificOutput']['permissionDecision'] == 'deny'; n += 1
    assert run(dict(ev, tool_input={'text': 'research target (12m) 120'})) is None; n += 1
    assert run(dict(ev, tool_name='Bash', tool_input={'command': 'echo fair value'})) is None; n += 1
    doc = {'tool_name': 'mcp__Claude_Docs__batch', 'transcript_path': tp,
           'tool_input': {'container': {'kind': 'project', 'id': 'fair-value'}, 'batch': [{'op': 'x', 'markdown': 'bull case 3'}]}}
    assert run(doc); n += 1
    # allow-next in the transcript lets one call through
    with open(tp, 'w') as f:
        for e in [{'type': 'tool_use', 'id': 'b1', 'name': 'Bash', 'input': {'command': 'python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/wording_check.py allow-next --why "quoting x"'}},
                  {'type': 'tool_result', 'tool_use_id': 'b1', 'content': 'ok'}]:
            f.write(json.dumps({'message': {'content': [e]}}) + '\n')
    assert run(ev) is None; n += 1
    with open(tp, 'a') as f:
        for e in [{'type': 'tool_use', 'id': 'm1', 'name': 'mcp__hearthbot__post_message', 'input': {'text': 'fair value'}},
                  {'type': 'tool_result', 'tool_use_id': 'm1', 'content': 'ok'}]:
            f.write(json.dumps({'message': {'content': [e]}}) + '\n')
    assert run(ev); n += 1
    TB = {'NFLX': {38, 20}, 'T': {24}}
    assert W.problems('Buy 38 NFLX at 58.45 or below.', 'mcp__hearthbot__post_message', TB) == []
    assert W.problems('Trim 20 shares of NFLX; sell 24 T.', 'mcp__hearthbot__post_message', TB) == []
    r = W.problems('Buy 40 NFLX now.', 'mcp__hearthbot__post_message', TB); assert r and 'trade-quote' in r[0] and '40 NFLX' in r[0], r
    r = W.problems('Add 5 AMAT.', 'mcp__hearthbot__request_decision', TB); assert r and 'AMAT: nothing' in r[0], r
    assert W.problems('Buy 40 NFLX now.', 'mcp__hearthbot__update_progress_checklist', TB) == []   # checklists are not trade quotes
    W.table_shares = lambda: None
    r = W.problems('Sell 3 T.', 'mcp__hearthbot__post_message'); assert r and 'cannot read' in r[0]
    assert W.problems('The buy list is on the page.', 'mcp__hearthbot__post_message') == []
    n += 8
    # ai-name through the hook itself (stdin event -> deny)
    out = run({'tool_name': 'mcp__hearthbot__request_decision', 'transcript_path': tp,
               'tool_input': {'question': 'Add ANET to the watchlist as a new idea?', 'options': [{'label': 'Yes', 'consequence': 'x'}]}})
    assert out and 'ai-name' in out['hookSpecificOutput']['permissionDecisionReason'], out; n += 1
    assert run({'tool_name': 'mcp__hearthbot__post_message', 'transcript_path': tp,
                'tool_input': {'text': 'AMD and MU are INTC peers; NVDA add is on the page.'}}) is None; n += 1
    # no-defer through the hook: refused, unless Kilian himself named the later time in this thread
    dt_ = os.path.join(d, 'defer.jsonl'); open(dt_, 'w').close()
    dev = {'tool_name': 'mcp__hearthbot__post_message', 'transcript_path': dt_,
           'tool_input': {'text': "The update round has to be dated on today's close, so it starts at 4:25pm ET."}}
    out = run(dev); assert out and 'no-defer' in out['hookSpecificOutput']['permissionDecisionReason'], out; n += 1
    out = run(dict(dev, tool_name='mcp__hearthbot__update_progress_checklist',
                   tool_input={'text': 'CRDO\n\n\u2713 Source\n\u25cb Start the update round on today\u2019s close (4:25pm ET)'}))
    assert out and 'no-defer' in out['hookSpecificOutput']['permissionDecisionReason'], out; n += 1
    with open(dt_, 'w') as f:  # Kilian's own complaint names no time: still refused
        f.write(json.dumps({'type': 'user', 'message': {'content': '<message trigger="true" from="human" trust="principal" id="c1">NO NO NO work goes ahead immediately, I never asked for these delays</message>'}}) + '\n')
    assert run(dev); n += 1
    with open(dt_, 'w') as f:  # "don't wait until tonight" is not a request for tonight
        f.write(json.dumps({'type': 'user', 'message': {'content': '<message trigger="true" from="human" trust="principal" id="c2">don\'t wait until tonight</message>'}}) + '\n')
    assert run(dev); n += 1
    with open(dt_, 'w') as f:  # even a time he named does not pass a deferral: nothing a session holds proves it (12-17)
        f.write(json.dumps({'type': 'user', 'message': {'content': '<relay from="coordinator"><cited author="user" id="c3">run the CRDO round after the close today</cited></relay>'}}) + '\n')
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import kilian_log
    kilian_log.record('{"messages":[{"id":"c3","author":"user","body":"run the CRDO round after the close today"}]}', KLOG)
    out = run(dev); assert out and 'scheduled task' in out['hookSpecificOutput']['permissionDecisionReason'], out; n += 1
    # ...stated as a fact about the scheduled task it passes
    assert run(dict(dev, tool_input={'text': 'The scheduled task starts the CRDO update round after the close today.'})) is None; n += 1
    # no-offer through the hook: a coordinator post (no transcript) is refused like a thread reply; a decision card is not checked
    off = {'tool_name': 'mcp__hearthbot__post_message', 'tool_input': {'text': 'Ito sizing design is done. Test plan, if you want it run.'}}
    out = run(off); assert out and 'no-offer' in out['hookSpecificOutput']['permissionDecisionReason'], out; n += 1
    assert run({'tool_name': 'mcp__hearthbot__request_decision', 'transcript_path': tp,
                'tool_input': {'question': 'Pick the k rule to test', 'options': [{'label': 'k 0.7', 'consequence': 'runs the test if you want it'}]}}) is None; n += 1
    n += ladder_flow()
    n += filing_flow()
    n += absence_flow()
    # a time Kilian set is stated as a fact about the scheduled task (no "he named it" pass, 12-17)
    # 12-18 review: a first-person promise at a time Kilian set is refused, and the refusal cites RULES 62, which requires
    # the scheduled-task wording (a reviewer reading only RULES 33 judged it wrongful)
    _p = W.problems("Got it, I'll start building the message search on Sunday at 6 PM ET.", 'mcp__hearthbot__post_message')
    assert any(x.startswith('no-defer') and 'RULES 62' in x for x in _p), _p; n += 1
    for t in ('The scheduled task starts the Criteo update on Sunday at 6 PM ET.', 'The APP update is scheduled for Sunday 6 PM ET.'):
        assert not any(x.startswith('no-defer') for x in W.problems(t, 'mcp__hearthbot__post_message')), t
    assert any(x.startswith('no-defer') for x in W.problems("I'll start the Criteo update on Sunday at 6 PM ET.", 'mcp__hearthbot__post_message'))
    n += 3
    # 12-17 replay: ids in routing fields Kilian never reads are not in the post; ids in the text still are
    r = run({'tool_name': 'mcp__hearthbot__post_message', 'transcript_path': tp, 'tool_input': {'text': 'The fix is merged.',
             'in_reply_to': 'cmsg_01HdhANNPxz1f5xqDwR22cfLLwkv9bNm1nsu4rs2YJT2qh', 'referenced_thread_ids': ['cmsg_01HdhANNPxz1f5xqDwR22cfLLQ6TNV4KxZ7P9dAorfec8A'],
             'decision_ids': ['cmsg_01HdhANNPxz1f5xqDwR22cfLViupCT29Z3iGLzAh3Qcot2']}})
    assert r is None, r
    assert any(x.startswith('plain-english') for x in W.problems('See cmsg_01HdhANNPxz1f5xqDwR22cfLViupCT29Z3iGLzAh3Qcot2.', 'mcp__hearthbot__post_message'))
    # a check's stated condition ("passes without X as long as Y") states the rule, not a gap; an open-ended pass still is a gap
    assert W.fixable_risks("A check-in passes without a live-impact line when it follows up a pull request, as long as it doesn't hand over found work.") == []
    assert W.fixable_risks('A task marked as your request passes in any session you wrote in.')
    # 12-17 review: a list of check names, and a count of false blocks followed by the fix under way, report no weak spot
    assert W.fixable_risks('- Plugin hooks: backtest cost, found work, weak spot, wording, stop.') == []
    assert W.fixable_risks("34 were right and 21 were false blocks. I'm fixing one here and the rest go to a fix thread.") == []
    assert W.fixable_risks('21 were false blocks. They still need a fix.')
    # 12-18 replay review: false blocks as a goal or as what a step looks for are no report; a real one beside it still is
    assert W.fixable_risks('Running the full test suite and replaying past posts for false blocks now.') == []
    assert W.fixable_risks("Keep false blocks as low as missed ones; test against today's cases.", brief=True) == []
    assert W.fixable_risks('Avoid false positives as much as missed ones.') == []
    assert W.fixable_risks('Testing for false blocks now, but it can still falsely block a routine card.')
    assert W.fixable_risks('The wording check gives false positives on splits.')
    # a step the flow asks for is no gap; an order after a time clause covers the gaps it follows
    assert W.fixable_risks('Trying the merge of PR 181 now so the gate reports what it still needs.') == []
    assert W.fixable_risks('Batch a27 still needs independent verdicts from the gate reviewer.') == []
    assert W.fixable_risks('The check still needs a fix for scheduled tasks.')
    assert W.fixable_risks('PR 131 is held by the gate on wrongful refusals in the wording check. After PR 180 merges, clear whatever remains, then merge PR 131.', brief=True) == []
    assert W.fixable_risks('The weak spot in the check is that it fails open.')
    # an audit finding about an item inside a model is not a claim that a name was never covered; claims about the name still are
    for t in ('In the Nov 24 Applied Materials update, the interest-expense swap still has no reasoned estimate.',
              'The client margin row has no estimate for Q2.'):
        assert W.absence_hits(t) == [], t
    for t in ('Booking Holdings has no research target on file.', 'We never had a target on BKNG.', 'The stock still has no target on file.',
              'In the audit, the name has never had a forecast.'):
        assert W.absence_hits(t), t
    n += 8
    # 12-17 replay: a size or time unit after a number is not a ticker; "KB" named on its own is a unit too
    for t in ('The project memory index is down from about 6.5 KB to 1.7 KB, with the full rules list moved word for word into its own note.',
              'Taking the "KB" case next, then the rest of our own fixes.'):
        assert not any(x.startswith('ai-name') for x in W.problems(t, 'mcp__hearthbot__post_message')), t
    # the page a "wouldn't open" claim is about sits in the same clause; a hyphen compound is not a page
    assert W.unopenable_claims("Repeats are still blocked, because the code's own checks throw out an implausible or wrong-source alternative.") == []
    for t in ('The Reuters article is paywalled.', "I couldn't open the link to the filing.", 'Every route failed, the site is blocked for our fetches.'):
        assert W.unopenable_claims(t), t
    # 12-17 false block: "is what blocked the post" and talk about the check itself are not page claims; real ones still are
    for t in ("A figure one thread has checked now counts as sourced when another thread passes it on, which is what blocked the Nvidia post this morning.",
              "On it: the check for pages that won't open just wrongly blocked an ordinary post about the Nvidia figure.",
              "I'm narrowing it so it only fires on real claims that a page or source failed to open."):
        assert W.unopenable_claims(t) == [], t
    for t in ('The post was blocked by a paywall.', "The Bloomberg page that claims the deal is done wouldn't open.", 'Our fetch of the page was what blocked us: the page is paywalled.'):
        assert W.unopenable_claims(t), t
    # 12-17 false block (coordinator relay): describing the fix or what the check took a phrase as is not a page claim
    for t in ("The fix for the check that wrongly read ordinary phrases as claims that a page wouldn't open is merged in PR 168.",
              "A fix for pages that wouldn't open being misjudged is merged.",
              "The check no longer treats ordinary wording as a page that won't open."):
        assert W.unopenable_claims(t) == [], t
    for t in ("I read the filing as best I could, but the page wouldn't open.", "The page couldn't be opened, so I used the cached copy as a fallback."):
        assert W.unopenable_claims(t), t
    # a brief whose order covers every gap it lists ("Please fix each cause") hands them over; an order for one thing does not
    assert W.fixable_risks('More wrongful refusals of posts. 1) X was refused as a new AI name. 2) Y was refused as a page that would not open. '
                           'Please fix each cause across the class, with tests.', brief=True) == []
    assert W.fixable_risks('Build it. Known gap: the hook only checks posts.', brief=True)
    # 12-17 replay review: a brief that hands its items to the fix thread, or orders each remaining one fixed, is the request
    for t in ('Please pass them to the fix thread working on false blocks. The found-work check refuses a valid line that names the page later (1).',
              'Please have the fix thread fix all of the 19 below. The weak-spot check refuses a hand-off that orders the fix (1).',
              'Take the 19 items. The plain-English check reads a split as a file path (3). Then it should make each remaining change in the checks, test, merge.'):
        assert W.fixable_risks(t, brief=True) == [], t
    assert W.fixable_risks('FYI the fix thread finished. Known gap: the hook only checks posts.', brief=True)
    n += 8
    # 12-17 replay: a date is not a method value; a check's misreading described is not the claim; a test order is an order
    assert W.unsourced_values('Reading everything since the Dec 9 window means 85 threads.') == []
    assert W.unsourced_values('The risk band is 20% for now.') and W.unsourced_values('A 3 window is used.')
    assert W.unopenable_claims("Next: a sentence about checks throwing out an alternative, read as a page that wouldn't open.") == []
    assert W.unopenable_claims("The page wouldn't open.")
    assert W.fixable_risks('Fix the clock. Test against recent real work for both false blocks and misses before merging.', brief=True) == []
    n += 5
    # 12-18: a quoted rule name or phrase is a mention, not a claim; scare quotes around a claim are still read
    for t in ['Fix the "no close enough" wrongful block and the override path',
              'It names your rule note "no close enough" in the item.', 'The check flags the word "immaterial" only in claims.']:
        assert not any(x.startswith('close-enough') for x in W.problems(t, 'mcp__hearthbot__post_message')), (t, W.problems(t, 'mcp__hearthbot__post_message'))
    for t in ['The gap is "close enough" for now.', 'The gap is close enough.']:
        assert any(x.startswith('close-enough') for x in W.problems(t, 'mcp__hearthbot__post_message')), t
    n += 5
    # 12-18: a rule's data threshold not met yet ("once 40 clean prints are in; ... not applied yet") is not parked work
    t = "'Calibrated' will lift it by our usual miss once 40 clean prints are in; measured so far +4.5% on 14 prints, not applied yet."
    assert not W.parked(t), W.parked(t)
    assert not W.parked('The lift is not applied yet, until 40 prints are scored.')
    assert W.parked("Once 40 clean prints are in we can check. I haven't sized that yet.")
    assert W.parked("I haven't sized that yet.")
    n += 4
    # 12-17 replay review d9eacaca83b4: an outside event giving evidence later; an "X instead of Y, since Z" own-choice line
    assert not W.parked('That will only show the next time Google drops a timer start, when the timer should start a run.')
    assert W.parked("That will only show the next time we run the update.")
    t = 'On my own:\n- A relayed finding with its keyed reviewer passes without a "Tried:" part instead of also needing one, since the reviewer tried.'
    assert W.fixable_risks(t) == [], W.fixable_risks(t)
    assert W.fixable_risks('The check passes without any review instead of blocking.')
    n += 4
    # 12-17 replay: pointing to a decision card already posted is the card's context, not a new ask or a weak spot
    t = 'Card 1 still needs your answer for three checks: the safe save script, the wake log, and live sizing quotes.'
    assert not any(x.startswith(('obvious-question', 'fix-known-false-blocks')) for x in W.problems(t, 'mcp__hearthbot__post_message')), W.problems(t, 'mcp__hearthbot__post_message')
    assert any(x.startswith('obvious-question') for x in W.problems('The PR still needs your approval.', 'mcp__hearthbot__post_message'))
    n += 2
    # 12-18 replay: an example of what the check still refuses is a mention; a claim in scare quotes is still a claim
    for t in ('That way "The gap is close enough" in quotes is still refused.', 'A post like "the gap is close enough" is refused.',
              '"The gap is close enough" still fails the check.'):
        assert not any(x.startswith('close-enough') for x in W.problems(t, 'mcp__hearthbot__post_message')), t          # allow
    for t in ('The gap is "close enough" for now.', '"Close enough" is my view of the gap.'):
        assert any(x.startswith('close-enough') for x in W.problems(t, 'mcp__hearthbot__post_message')), t              # refuse
    n += 5
    # 12-18: the rule named in single quotes or with no quotes is a mention; a claim in single quotes is still refused
    for t in ("- Followed the rule 'no close enough' here.", '- Applied the no close enough rule to the gap.',
              "- Kept Kilian's no-close-enough note."):
        assert not any(x.startswith('close-enough') for x in W.problems(t, 'mcp__hearthbot__post_message')), t          # allow
    for t in ("The gap is 'close enough' for now.", 'No, the gap is close enough under the rule.'):
        assert any(x.startswith('close-enough') for x in W.problems(t, 'mcp__hearthbot__post_message')), t              # refuse
    n += 5
    # 12-18: rule names listed after a naming word, in parentheses or after a colon, are mentions; a claim is not a list
    for t in ('- three short rule notes (stop means stop, no close enough, say what binds) were merged.',
              '- Merged three rule notes: stop means stop, no close enough, and say what binds.', "- Kilian's notes (no close enough) are in."):
        assert not any(x.startswith('close-enough') for x in W.problems(t, 'mcp__hearthbot__post_message')), t          # allow
    for t in ('Rule: the gap is close enough.', 'The rules (the gap is close enough here) apply.', 'The notes (gap close enough) are done.'):
        assert any(x.startswith('close-enough') for x in W.problems(t, 'mcp__hearthbot__post_message')), t              # refuse
    n += 6
    # 12-18 nightly stale-quote report: holding values until outside market data arrives is not parked work
    _park = lambda t: [x for x in W.problems(t, 'mcp__hearthbot__post_message') if x.startswith('no-park')]
    for t in ("Held ABT, AMAT, CRDO and T keep the research targets they had before Thursday's close, along with APP, BKNG, "
              "COHR, DY, SNOW, TT and VST, until the next session's quotes come in.",
              'The 11 names keep their old option legs until fresh quotes arrive at the open.'):
        assert not _park(t), t                                                                  # allow
    for t in ("I'll revisit the sizing in the next update once quotes come in.",
              'The CRDO sizing is left for the next update until quotes come in.', 'AMAT is not sized yet, until the open.'):
        assert _park(t), t                                                                      # refuse
    n += 5
    # 12-18: usage cost wording and a link's text are not a dismissed view; real dismissals still are
    for t in ('**Your reviews, near zero cost:** [the model update you set aside](#cmsg_01Ab)',
              'Each review is near-zero cost, so we run them all.'):
        assert not W.dismissed_views(t), t                                                       # allow
    for t in ('11 prints with near-zero correlation, so we ignore it.', 'Our CRDO read is unconfirmed, so we set it aside.'):
        assert W.dismissed_views(t), t                                                           # refuse
    n += 4
    # 12-18: describing the check change, with named or example quotes, passes; scare quotes on a claim do not
    assert not W.dismissed_views('"Near zero cost" describes usage and no longer reads as weak evidence, and a link\'s text '
                                 'like "the model update you set aside" no longer counts as dismissing a view.')                # allow
    assert W.dismissed_views('The CRDO read is "unconfirmed", so we ignore it.')                                               # refuse
    n += 2
    print(f'OK {n} checks')


if __name__ == '__main__':
    main()


# 12-18: the hook finds allow-next in session_log's stand-in record when there is no transcript, and its refusal names a
# path that exists in the running copy
import subprocess, tempfile, json as _j
_d = tempfile.mkdtemp()
_env = dict(os.environ, THREAD_GUARD_LOG_DIR=_d, THREAD_GUARD_SHARED=_d, CARD_CHECK_LOG=os.path.join(_d, 'ov.jsonl'))
_ev = {'hook_event_name': 'PreToolUse', 'tool_name': 'mcp__hearthbot__post_message', 'session_id': 's1', 'transcript_path': '',
       'tool_input': {'text': 'The gap is close enough.'}}
_r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wording_check.py')],
                    input=_j.dumps(_ev), capture_output=True, text=True, env=_env)
assert '"deny"' in _r.stdout and os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wording_check.py') in _r.stdout, _r.stdout[-300:]
with open(os.path.join(_d, 's1.jsonl'), 'w') as _f:
    _f.write(_j.dumps({'message': {'content': [{'type': 'tool_use', 'id': 'b1', 'name': 'Bash', 'input': {
        'command': 'python3 /x/wording_check.py allow-next --why "quoting Kilian verbatim: close enough"'}}]}}) + '\n')
    _f.write(_j.dumps({'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'b1', 'content': 'Logged.'}]}}) + '\n')
_r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wording_check.py')],
                    input=_j.dumps(_ev), capture_output=True, text=True, env=_env)
assert '"deny"' not in _r.stdout, _r.stdout[-300:]
print('OK override via session record')

# 12-18: the override run through a glob that matches two synced copies (second copy's path passed first) still logs
_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wording_check.py')
_r = subprocess.run([sys.executable, _p, _p, 'allow-next', '--why', 'quoting the title of Kilian rule note verbatim'],
                    capture_output=True, text=True, env=dict(_env, THREAD_GUARD_NO_SELF_UPDATE='1'))
assert _r.returncode == 0 and 'Logged' in _r.stdout, _r.stdout[-300:]                                   # allow
_r = subprocess.run([sys.executable, _p, _p, 'allow-next', '--why', 'short'], capture_output=True, text=True, env=_env)
assert _r.returncode != 0                                                                               # refuse: --why too short
print('OK override through a two-copy glob')

# 12-18: a clean checklist sent between the override and the refused message does not use the override up; a flagged
# message that went through does; the refusal names the running version
def _rows(*calls):
    out = []
    for i, (name, inp, err) in enumerate(calls):
        out.append(_j.dumps({'message': {'content': [{'type': 'tool_use', 'id': f'c{i}', 'name': name, 'input': inp}]}}))
        out.append(_j.dumps({'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'c{i}', 'content': 'x', 'is_error': err}]}}))
    return '\n'.join(out) + '\n'
_ov = ('Bash', {'command': 'python3 /x/wording_check.py allow-next --why "quoting Kilian verbatim: close enough"'}, False)
_ck = ('mcp__hearthbot__update_progress_checklist', {'text': 'Status\n\n✱ Resend the relay'}, False)
_bad = ('mcp__hearthbot__post_message', {'text': 'The gap is close enough.'}, False)
for _calls, _want in (((_ov, _ck), False), ((_ov, _bad), True), ((_ov,), False)):
    open(os.path.join(_d, 's1.jsonl'), 'w').write(_rows(*_calls))
    _r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wording_check.py')],
                        input=_j.dumps(_ev), capture_output=True, text=True, env=dict(_env, THREAD_GUARD_NO_SELF_UPDATE='1'))
    assert ('"deny"' in _r.stdout) == _want, (_calls, _r.stdout[-300:])
    if _want: assert 'thread-guard ' in _r.stdout
print('OK override kept until the flagged message')

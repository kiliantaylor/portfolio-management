#!/usr/bin/env python3
"""Tests for rec_check.py, RULES 53 (run: python3 valuation/test_rec_check.py)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rec_check as R

PRIOR = ['Mostly because you picked it on 11-25', 'and I deferred to that pick', 'Recommend Keep: matches your 11-25 pick.',
         'Kilian already picked Keep on 11-25, so I recommend Keep.', 'Recommend Keep since it is the existing pick.',
         'Keeps what is booked.', 'I recommend sticking with your original choice.', 'Same as before.',
         'Recommend Keep, consistent with the earlier decision.', 'Recommend Keep as you picked last week.']
CLEAN = ['I recommend Last full year: FY2026 10-K fuel line, +5.35%.', 'Switch from the earlier pick because the Q3 10-Q shows 12.88%.',
         'Recommend Keep: three years of filed history fit it best, $228.10 (+2.1%).',
         'answer stands: Floor as a level (booked, your pick)']


def test_prior_pick():
    for t in PRIOR: assert R.prior_pick(t), t
    for t in CLEAN: assert not R.prior_pick(t), t


def test_reason():
    assert R.reason_problems('FY2026 10-K split fits 3 years best; $235.87 (+5.35%)') == []
    assert any('no sizing' in p for p in R.reason_problems('FY2026 10-K split fits best'))
    assert R.reason_problems('FY2026 10-K split fits best', valuation=False) == []
    # 12-17: a dated past incident is evidence
    assert R.reason_problems('Each blocks a failure that already happened (the Dec 15 fallback to an older model set)', valuation=False) == []
    assert R.reason_problems('45 days has set every tranche date since 11-04 with no wrong one found', valuation=False) == []
    # 12-17: observed clock times and run records are evidence
    assert R.reason_problems("No run came within a minute of the paste, and the 2:25 and 2:55 PM ET runs started at the old timer's exact second, not a minute early as the new one would.", valuation=False) == []
    assert R.reason_problems('It is simpler and I like it.', valuation=False)
    assert any('names no evidence' in p for p in R.reason_problems('it is better, +5%'))
    assert any('earlier pick' in p for p in R.reason_problems('keeps your 11-25 pick; +2.1% per the 10-K'))
    assert R.reason_problems('')


def test_recommended_label():
    labs = ['Keep', 'Last full year less fuel']
    assert R.recommended_label("On the evidence, I'd recommend Last full year less fuel (12.88%)", labs) == 'Last full year less fuel'
    assert R.recommended_label('I still recommend Keep over Last full year less fuel', labs) == 'Keep'
    assert R.recommended_label('Booked Keep.', labs) is None


def test_rec_sentences():
    s = R.rec_sentences('Booked it. I recommend Keep: the 10-K. Done.')
    assert s == ['I recommend Keep: the 10-K.'], s


def test_new_evidence():
    old = 'Keep: $228.10 (+2.1%) https://www.sec.gov/dy-10k'
    assert R.new_evidence('New evidence: Q3 10-Q https://www.sec.gov/dy-10q', old)
    assert R.new_evidence('New sizing: $229.40 (+2.7%)', old)
    assert not R.new_evidence('New evidence: https://www.sec.gov/dy-10k shows $228.10', old)
    assert not R.new_evidence('you asked why, so I switch to Keep', old)


def test_judgment_check_reads_open_cards_only():
    import judgment_check as J
    rec = 'answer stands: Floor as a level (booked, your pick)'
    assert J.rec_prior({'status': 'decided', 'recommendation': rec}) == [], 'an answered card is his answer, not a recommendation'
    assert J.rec_prior({'status': 'open', 'recommendation': 'Floor: matches your 11-18 pick'}), 'an open card is checked'
    assert J.rec_prior({'status': 'open', 'why': 'Q3 10-Q floor fits 3 years; +1.2%'}) == []


def test_method_changes():
    found = lambda t: [t[a:b] for a, b, _, _ in R.method_changes(t)]
    half = "I'd switch to a fixed split: half of stock money to AI, half to the rest, with equal risk inside each half."
    assert found('Gemini is right.\n\n' + half + ' That is the most your 50% AI cap allows.') == [half]
    assert found('The penalty on trades.\n\nI still recommend 1%, because it lets every stock reach its size.')
    for t in ("I'd keep equal risk for now.", "I'd test a lower trading penalty first.", 'Correction to what I said I\'d change.', "I'd change the call on the penalty if more nights showed it.",
              "I'd cut the card check's limit on message size.", '> ' + half, "I'd put in Monday's draft what cuts mistakes in the book."):
        assert not found(t), t


def test_figures_and_what_is_left():
    assert R.figures('On Dec 24, 456 rallies lost 34% and $1,080 in 60 lists, t 1.9') == {'456', '34%', '1080', '1.9'}
    t = "It holds. I'd switch to equal weights in the book. That is the most your cap allows. Nothing live changed."
    spots = R.method_changes(t); assert R.without(t, spots) == 'It holds. Nothing live changed.', R.without(t, spots)


if __name__ == '__main__':
    fails = 0
    for n, f in sorted(globals().items()):
        if n.startswith('test_') and callable(f):
            try: f(); print('ok  ', n)
            except AssertionError as e: fails += 1; print('FAIL', n, e)
    sys.exit(1 if fails else 0)

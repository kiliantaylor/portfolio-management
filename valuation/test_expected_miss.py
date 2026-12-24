"""Synthetic checks for expected_miss.py's basis handling (no network, nothing written to data/). Run: python3 test_expected_miss.py
2026-12-01 CRDO (RULES 27 one EPS, one basis): on a name whose Zacks bridge deducts stock comp, ours on the Zacks measure set against the
Zacks consensus (which mixes bases) showed a -10% expected miss; on the company basis it is +1.0%. The hold must not fire on the basis."""
import os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import expected_miss as xm, preprint_log as pl

ok = 0
def check(cond, msg):
    global ok
    assert cond, msg; ok += 1; print('ok ', msg)

ZACKS = dict(source='Zacks via Nasdaq.com earnings forecast', mean=1.03, n=6)
LSEG = dict(source='Yahoo Finance earningsTrend (LSEG)', mean=1.2835, n=18)
SBC = [dict(item='sbc', amount=74.4, tax=0.01, per_share=-0.3684)]

def run(ours, items, street, zacks=1.03, blocking=()):
    det = dict(bridge=dict(items=items), checks=dict(street=street, flags=[], blocking=list(blocking)))
    pl.our_quarter = lambda s, row, hist: (ours, 'synthetic', det)
    xm.model_quarter = lambda s: ('Oct 2026', '2026-10-31')
    xm.street_q = lambda s, fq: (zacks, 'synthetic Zacks')
    return xm.one('XYZ', '2026-12-01', dict(next_report=dict(date='2026-12-01'), history=[]))

# CRDO as of 2026-12-01: engine 1.2968 company non-GAAP, less SBC 0.3684 -> 0.9284 on the Zacks measure
r, w = run(0.9284, SBC, [ZACKS, LSEG])
check(not r.get('expected_miss'), 'CRDO: the -9.9% Zacks-basis gap is the basis, no hold (refused before the fix)')
check(r['basis'] == 'company' and same.float_eq(r['ours_eps'], 1.2968) and r['street_eps'] == 1.2835 and r['gap_pct'] == 1.0,
      'CRDO: compared on the company basis, ours 1.297 vs LSEG 1.2835 = +1.0%')
check(r['zacks_gap_pct'] == -9.9 and r['zacks_street_eps'] == 1.03, 'the Zacks-basis pair stays in the record for reference')
# a real miss on the company basis still holds
r, w = run(1.20 - 0.3684, SBC, [ZACKS, LSEG])
check(r.get('expected_miss') and r['gap_pct'] == -6.5 and r['block_until'] == '2026-12-02', 'a real company-basis miss (1.20 vs 1.2835, -6.5%) still holds adds')
# no company-basis Street: no like-for-like comparison, so no hold
r, w = run(0.80, SBC, [ZACKS])
check(not r.get('expected_miss') and r['gap_pct'] is None and 'no company-basis Street' in r['basis_check'], 'no LSEG number on a stock-comp name: no hold, flagged')
# SNOW-like: Zacks consensus negative (less SBC, basic shares), company basis positive -> still compared
r, w = run(0.6544 - 1.0014 - 0.0325, [dict(item='sbc', per_share=-1.0014), dict(item='basic_shares', per_share=-0.0325)],
           [dict(source='Zacks', mean=-0.32), dict(source='Yahoo Finance earningsTrend (LSEG)', mean=0.5976)], zacks=-0.32)
check(r is not None and same.float_eq(r['ours_eps'], 0.6544) and r['gap_pct'] == 9.5, 'SNOW-like loss quarter: SBC and basic-share rows both come off, compared to LSEG')
# names whose Zacks measure is the model basis (no SBC row) are unchanged: Zacks consensus, hold at -5%
r, w = run(2.2183, [], [dict(source='Zacks', mean=2.47)], zacks=2.47)
check(r.get('expected_miss') and r['gap_pct'] == -10.2 and 'basis' not in r, 'no SBC row (AMZN-like): unchanged, Zacks consensus, holds at -10.2%')
r, w = run(0.5, [], [], zacks=-0.1)
check(r is None, 'no SBC row and a negative Zacks consensus: no record, as before')
# blocking basis checks still win
r, w = run(0.80, SBC, [ZACKS, LSEG], blocking=['perimeter_event'])
check(not r.get('expected_miss') and 'perimeter_event' in r['basis_check'], 'a blocking perimeter check still stops the hold')
# 52/53-week quarter labels (2026-12-01 AVGO): a quarter ending in the first days of a month is the previous month's on Zacks
import importlib; xm2 = importlib.reload(xm); pl.model_set = lambda s: ('R', 'f', dict(quarters=dict(ends=['2026-08-02', '2026-11-01'], actual=1)))
check(xm2.model_quarter('AVGO') == ('Oct 2026', '2026-11-01'), "a quarter ending 2026-11-01 is labelled 'Oct 2026', so the Zacks row is found")
pl.model_set = lambda s: ('R', 'f', dict(quarters=dict(ends=['2026-12-26'], actual=0)))
check(xm2.model_quarter('INTC') == ('Dec 2026', '2026-12-26'), "a quarter ending 2026-12-26 stays 'Dec 2026'")
print(f'{ok} checks passed')

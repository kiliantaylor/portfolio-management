"""Synthetic checks for whisper.py's one-basis rule (no network, nothing written). Run: python3 test_whisper.py
2026-12-01 (RULES 27): on stock-comp names the Zacks consensus mixes bases, so the whisper is built on the company basis (LSEG Street,
company-basis beats) and put on our filed basis with the bridge's own stock-comp rows; no LSEG Street -> no whisper, never the mixed one.
Fails on the old code (which built CRDO's whisper from the mixed Zacks pair)."""
import os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'routines')]
import whisper as wh
wh.month_end_close = lambda sym, date: 100.0  # every beat in share-of-price units at a 100 price

ok = 0
def check(cond, msg):
    global ok
    assert cond, msg; ok += 1; print('ok ', msg)

ZB = {'_meta': {}, 'X': {'items': [{'item': 'sbc', 'tax': 'quarter'}]}, 'A': {'items': [{'item': 'sbc'}, {'item': 'da'}]},
      'V': {'items': [{'item': 'marks'}, {'item': 'sbc'}, {'item': 'transition'}]}, 'G': {'items': []}}
SBC = wh.sbc_names(ZB)
check(SBC == {'X', 'A'}, "stock-comp names: an 'sbc' bridge item and nothing but sbc/da (VST-like GAAP bridges are not, nor names without one)")

# X: Zacks reported 'company less SBC' from Jul 2026 on while its consensus stayed on the company basis (CRDO's pattern)
HIST = {'X': {'2025-12-01': dict(date_reported='2025-12-01', fiscal_quarter='Oct 2025', eps=0.44, consensus=0.31),
              '2026-03-02': dict(date_reported='2026-03-02', fiscal_quarter='Jan 2026', eps=0.82, consensus=0.69),
              '2026-06-01': dict(date_reported='2026-06-01', fiscal_quarter='Apr 2026', eps=0.92, consensus=0.77),
              '2026-09-01': dict(date_reported='2026-09-01', fiscal_quarter='Jul 2026', eps=0.78, consensus=0.93)}}
CH = {'X': {'2025-10-31': dict(eps=0.67, consensus=0.50), '2026-01-31': dict(eps=1.07, consensus=0.94),
            '2026-04-30': dict(eps=1.16, consensus=1.04), '2026-07-31': dict(eps=1.20, consensus=1.17)}}
R = wh.reports('X', HIST, {}, CH, SBC)
check([r['date'] for r in R] == ['2025-12-01', '2026-03-02', '2026-06-01', '2026-09-01'] and R[-1]['eps'] == 1.20 and R[-1]['consensus'] == 1.17,
      'stock-comp name: beats from the company-basis rows, dated from the Zacks row of the same quarter (not the mixed Zacks pair)')
check(same.float_eq(R[-1]['s'], 0.0003), 'Jul 2026 beat is +0.03 on the company basis (the mixed Zacks pair showed -0.15)')
check(wh.qlabel('2026-11-01') == 'Oct 2026' and wh.qlabel('2026-10-31') == 'Oct 2026', '52/53-week quarter ending early in a month = the month before')

DET = dict(bridge=dict(items=[dict(item='sbc', per_share=-0.3684)]),
           checks=dict(street=[dict(source='Zacks via Nasdaq.com earnings forecast', mean=1.03), dict(source='Yahoo Finance earningsTrend (LSEG)', mean=1.2835)]))
w = wh.filed('X', 1.03, 100.0, '2026-11-30', ours=0.9284, det=DET, hist=HIST, excl={}, chist=CH, sbc=SBC)
beat = w['beat']
check(w['street_company_eps'] == 1.2835 and same.float_eq(w['whisper_company_eps'], round(1.2835 + beat * 100, 4)),
      'whisper on the company basis = LSEG Street + beat x spot')
check(same.float_eq(w['whisper_eps'], round(w['whisper_company_eps'] - 0.3684, 4)),
      "then on the filed basis with the bridge's stock comp (ours - whisper is the same on either basis)")
check(same.same_rounded(w['whisper_eps'] + wh.Z50[0] * w['spread'] * 100, repr(float(w['range50'][0]))), 'ranges move with the whisper')
check(not any(x['date'] == '2026-09-01' and x['s'] < 0 for x in [dict(date=d, s=s) for d, s in w['own_reports']]), 'no mixed-basis beat in own_reports')

no = wh.filed('X', 1.03, 100.0, '2026-11-30', ours=0.9284, det=dict(bridge=DET['bridge'], checks=dict(street=[DET['checks']['street'][0]])),
              hist=HIST, excl={}, chist=CH, sbc=SBC)
check(no['whisper_eps'] is None and 'LSEG' in no['whisper_note'], 'no company-basis Street: no whisper (refused), never the mixed Zacks consensus')
check(wh.filed('X', 1.03, 100.0, '2026-11-30', hist=HIST, excl={}, chist=CH, sbc=SBC)['whisper_eps'] is None, 'no bridge yet (before we file): no whisper')
ov = wh.filed('X', 1.03, 100.0, '2026-11-30', hist=HIST, excl={}, chist=CH, sbc=SBC, company_street=1.2835, sbc_adj=-0.3684)
check(ov['whisper_eps'] == w['whisper_eps'], 'scored rows filed before the bridge: LSEG consensus and reported SBC gap given explicitly')

HIST['G'] = {d: dict(date_reported=d, fiscal_quarter=q, eps=1.10, consensus=1.00) for d, q in (('2026-03-01', 'Jan 2026'), ('2026-06-01', 'Apr 2026'), ('2026-09-01', 'Jul 2026'))}
g = wh.filed('G', 2.00, 100.0, '2026-11-30', hist=HIST, excl={}, chist=CH, sbc=SBC)
check(g['eps_basis'] == 'zacks' and same.float_eq(g['own_beat'], 0.001) and g['whisper_eps'] == round(2.00 + g['beat'] * 100, 4), 'other names: Zacks consensus + usual beat, unchanged')

print(f'{ok} checks passed')

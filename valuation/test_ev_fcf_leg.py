"""EV/FCF leg (Kilian 2026-11-17 'yes apply it to tech and software as suggested'): python3 test_ev_fcf_leg.py. A copy of a filed
quarterly set (NVDA 2026-12-04); nothing is written. The Sheet tie is checked by model_sheet.py verify when a set is built."""
import copy, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import model_engine as ME, same
sup = ME.load(f'{HERE}/runs/2026-12-04/NVDA/supervisor.json'); mi, a = ME.extract(sup), sup.get('as_of', '2026-12-04')
def val(m=13.0, sbc=True, deltas=None, **k):
    x = copy.deepcopy(mi); h = next(h for h in x['horizon_multiples'] if h['metric'] in ('FCF yield', 'EV/FCF')); h.pop('levered', None)
    h.pop('sbc_expensed', None); h.update(metric='EV/FCF', value=m, **({} if sbc is None else {'sbc_expensed': sbc}), **k); return ME.value(x, a, deltas=deltas)
leg = lambda r: next(v for v in r['legs'].values() if v.get('metric') == 'EV/FCF')['value']
def refused(word, **k):
    try: val(**k)
    except ME.ModelError as e: assert word in str(e), e; return
    raise SystemExit(f'FAIL: no refusal ({word})')
refused('sbc_expensed', sbc=None); refused('fcf_per_share', fcf_per_share=5.0)
r = val(); H = r['horizon']; q = lambda k: ME.ntm_q(r['quarters'], H, k); close = same.float_eq  # one formula, rebuilt here and in the engine
assert close(leg(val(26.0)) - leg(r), 13.0 * (q('fcff') + q('sbc') + q('tax_deferral')) / r['shares_H']), 'the multiple applies to unlevered cash flow + stock comp + tax timing'
assert close(leg(r) - leg(val(sbc=False)), 13.0 * q('sbc') / r['shares_H']), 'stock comp is added back only where EBIT is after it'
x = copy.deepcopy(mi); x['horizon_multiples'].append(dict(metric='EV/EBIT', value=1.0, weight=0.0, basis='ntm')); e = ME.value(x, a)
ebit = next(v for v in e['legs'].values() if v.get('metric') == 'EV/EBIT')['value'] - q('ebit') / r['shares_H']                      # what the bridge adds to any EV leg
assert close(leg(r), 13.0 * (q('fcff') + q('sbc') + q('tax_deferral')) / r['shares_H'] + ebit), 'the bridge of the other EV legs'
z = val(deltas={'multiple_pct': -0.1}); assert close(leg(z), leg(val(13.0 * 0.9))), 'a case moves the leg by multiple_pct'
assert leg(val(deltas={'multiple': -2.0})) == leg(r), 'multiple is in P/E turns: not this leg'
print('test_ev_fcf_leg: ok')

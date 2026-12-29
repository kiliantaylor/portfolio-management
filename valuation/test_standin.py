"""A made-up company's model set for tests that need an engine set and must not touch a real name's (RULES 31: BE and TT are never valued,
in tests too). annual(sym, revenue) gives a full supervisor.json that model_engine values. python3 test_standin.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def annual(sym='QQA', revenue=1000.0):
    seg = lambda n, share, g: dict(name=n, base_revenue=revenue * share, years=[dict(revenue_growth=g, ebit_margin=0.2) for _ in range(3)])
    mi = dict(unit='$M', base=dict(fy_end='2025-12-31', revenue=revenue),
              years=[dict(label=f'FY{y}', end=f'{y}-12-31', revenue_growth=0.1, ebit_margin=0.2, tax_rate=0.2, da_pct_rev=0.03, capex_pct_rev=0.04, sbc_pct_rev=0.02, nwc_pct_rev_change=0.05) for y in (2026, 2027, 2028)],
              segment_build=[seg(f'{sym} machines', 0.75, 0.1), seg(f'{sym} service', 0.25, 0.12)],
              drivers=[dict(id='price', label=f'{sym} price per machine', base=revenue / 10, years=[revenue / 10 * 1.02 ** k for k in (1, 2, 3)])],
              driver_build=dict(years=dict(capex_pct_rev='0.04 * price / price')),
              balance=dict(as_of='2026-09-30', net_debt=revenue / 5, interest_rate=0.05), shares=dict(diluted_now=100.0, annual_change=-0.01),
              horizon_multiples=[dict(metric='P/E', value=20.0, weight=0.5, basis='NTM'), dict(metric='EV/EBITDA', value=12.0, weight=0.5, basis='NTM')],
              scenarios=dict(downside=dict(deltas=dict(ebit_margin=-0.03)), base=dict(deltas={}), upside=dict(deltas=dict(ebit_margin=0.03))))
    return dict(symbol=sym, as_of='2026-10-30', horizon='2027-10-30', model=dict(reconciled_inputs=mi))


if __name__ == '__main__':
    import model_engine as me
    d = annual(); v = me.run_set(me.extract(d), d['as_of']); b = v['base']
    assert b['horizon_value'] > 0 and v['scenarios']['downside']['value'] < b['horizon_value'] < v['scenarios']['upside']['value'], b
    print('test_standin: ok', round(b['horizon_value'], 2))

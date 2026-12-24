"""Tests for preprint_figures.py: python3 valuation/test_preprint_figures.py"""
import os, sys, tempfile, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import preprint_figures as pf

L = dict(last_run=dict(utc='2026-12-08T23:15Z'),
         rows={'XYZ 2026-12-09': dict(symbol='XYZ', date='2026-12-09', fiscal_quarter='Oct 2026', street_eps=2.0, whisper_eps=2.1,
                                      whisper_range50=[2.0, 2.2], ours_eps=1.9, ours_real_eps=2.05, implied_move=0.08, expiry='2026-12-11',
                                      spot=100.0, ours_utc='2026-12-08T23:11Z', ours_real=dict(guided=dict(q1_rev=1010.0)))},
         forward={'XYZ Oct 2026': dict(symbol='XYZ', fiscal_quarter='Oct 2026', date='2026-12-09', flags=['basis_open'], blocking=[]),
                  'OLD Jul 2026': dict(symbol='OLD', fiscal_quarter='Jul 2026', date='2026-09-01')})
MI = dict(quarters=dict(labels=['Q3 FY2026', 'Q4 FY2026']),
          drivers=[dict(id='core', label='Core revenue', unit='$M per quarter', quarters=[600, 640]),
                   dict(id='core_share', label='Share of core revenue', unit='fraction', quarters=[0.6, 0.62])],
          guidance_check=[dict(metric='revenue', fy='Q4 FY2026', guide_low=990, guide_high=1010, guide_as_of='2026-09-02',
                               track_record=dict(granularity='quarterly', periods=[dict(period=f'P{i}', actual_vs_mid_pct=0.02) for i in range(4)])),
                          dict(metric='core revenue', fy='Q4 FY2026', guide_low=650, guide_high=650)])
QS = [dict(label='Q3 FY2026', end='2026-08-02', revenue=900.0, eps=1.7, segments={'A': dict(revenue=900.0)}),
      dict(label='Q4 FY2026', end='2026-11-01', revenue=980.0, eps=1.9, segments={'A': dict(revenue=980.0)})]


def setup():
    pf.model_quarters = lambda s: ('2026-11-20', 'runs/2026-11-20/XYZ/supervisor.json', MI, QS)
    pf.street_rev = lambda s, e: dict(revenue=1000.0, n=10, source='S&P', url='u', as_of='2026-12-07')
    pf.DATA = tempfile.mkdtemp()


def test_eps_and_revenue():
    setup(); r = pf.figures('xyz', '2026-12-09', L, {})
    assert r['eps']['ours'] == 1.9 and r['eps']['ours_vs_street'] == -0.05 and r['eps']['ours_vs_whisper'] == round(1.9 / 2.1 - 1, 4)
    assert r['source'] == 'night-before row' and r['flags'] == ['basis_open'] and r['implied_move']['move'] == 0.08
    rv = r['revenue']
    assert rv['ours'] == 980.0 and rv['street'] == 1000.0 and rv['guide_mid'] == 1000 and rv['usual_beat'] == 0.02
    assert rv['guide_x_beat'] == 1020.0 and rv['real'] == 1010.0 and rv['ours_vs_street'] == -0.02


def test_driver_guide_match_is_prefix_only():
    setup(); r = pf.figures('XYZ', '2026-12-09', L, {})
    d = {x['id']: x for x in r['drivers']}
    assert d['core']['guide_mid'] == 650 and d['core']['prev'] == 600
    assert 'guide_mid' not in d['core_share']  # 'core revenue' appears inside its label but is not its metric
    assert r['guides'] == []


def test_past_print_not_picked_and_missing_name():
    setup()
    assert pf.figures('OLD', '2026-12-09', L, {}).get('error')
    assert 'XYZ: prints 2026-12-09' in pf.text(pf.figures('XYZ', '2026-12-09', L, {}))


def test_build_window():
    setup(); out = os.path.join(pf.DATA, 'pf.json'); pf.OUT = out
    lp, gp = os.path.join(pf.DATA, 'l.json'), os.path.join(pf.DATA, 'g.json')
    json.dump(L, open(lp, 'w')); json.dump({}, open(gp, 'w')); pf.LOG, pf.GCL = lp, gp
    o = pf.build('2026-12-08', 7)
    assert list(o['names']) == ['XYZ'] and os.path.exists(out[:-5] + '.md')
    assert pf.build('2026-12-09', 7)['names'] == {}  # the print day itself is past the window's start


def test_et():
    assert pf.et('2026-12-08T23:11Z') == '2026-12-08 6:11 PM ET'


if __name__ == '__main__':
    n = 0
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); n += 1
    print(f'ok {n} tests')

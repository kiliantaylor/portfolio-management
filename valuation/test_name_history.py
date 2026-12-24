"""Offline tests for name_history.py (python3 valuation/test_name_history.py)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import name_history as nh

LOG = """MOD    spot 135.66  target 148.37 (+9.4%)  TP 165.10  SL 85.76 [noise floor (2 x 1M IV)]  P(gain) 72%  mkt tgt 138.06  llm tgt 147.11  agents [203.38, 194.08, 179.04, 194.88, 193.97]  sup=low  research leg: standard model 147.30
MODX   spot 1.00  target 2.00 (+100.0%)  mkt tgt 1  llm tgt 1  agents [1]  sup=low  research leg: standard model 1
MOD    n=  9 eff=  7.9 flat=   242.17 weighted=    228.4 spot=135.66
MOD    buy   0 sh = $      0 ( 0.0% of wealth,  0.0% of risk)  Autos  binding=below_beta_return mu=+0.153 sigma=0.420 cap=0.000 w*=0.000
MOD    score +0.0087 at 8 sh  mu_ens +0.151   BLOCKED
MOD    Dec 2026 ours 1.2361 street 1.21 gap +2.2%
MOD    score +0.0080 at 8 sh  mu_ens +0.151   BLOCKED
"""


def test_parse():
    d = nh.parse_log(LOG, 'MOD')
    assert d['target'] == 148.37 and d['spot'] == 135.66 and d['upside'] == 9.4, d
    assert (d['mkt'], d['llm'], d['model']) == (138.06, 147.11, 147.30), d
    assert d['agents'] == 194.08 and d['street'] == 228.4 and d['street_n'] == 9
    assert d['buy'] == 0 and d['binding'] == 'below_beta_return' and d['status'] == 'BLOCKED' and d['score'] == 0.008
    assert d['eps'] == 1.2361 and d['eps_street'] == 1.21
    assert nh.parse_log(LOG, 'MO') == {}


def test_in_force_and_table():
    logs = {'2026-11-12': LOG.replace('148.37', '114.89'), '2026-11-13': LOG}
    rows = nh.history('MOD', '2026-11-01', '2026-11-30', read=lambda d, s, n: logs[d].encode(), logs=sorted(logs))
    assert nh.in_force(rows, '2026-11-13')['target'] == 114.89
    assert nh.in_force(rows, '2026-11-12') is None
    t = nh.table(rows, [dict(date='2026-11-13', side='sell', shares=11, price=138.89)])
    assert 'sell 11@138.89' in t and '148.37' in t


def test_explain_split_adds_up():
    """The one-input-at-a-time split of a target change adds to the change and recomputes the stored targets (12-21)."""
    import json, combine
    def res(S, mean, med, tilt, md5, file='runs/2026-11-18/MOD/model_engine.json'):
        x = dict(market=dict(kind='lognormal', mean=mean, vol=0.6, T=1.0), research=dict(kind='lognormal', mean=med * 1.1, vol=0.5, T=1.0),
                 analysts=None, w_market=0.5, w_llm=0.5, w_analyst=0.0, tilt_log=tilt)
        t = combine.quantile(combine.pool_sf(x), .5, S * 0.01, S * 20)
        return dict(spot=S, target=t, exact=x, market_only=dict(target=mean * 0.9), short_interest=dict(log_shift=tilt),
                    research_leg=dict(model_target=med, file=file, engine_md5=md5))
    files = {('2026-12-16', 'MOD'): res(100, 105, 150, 0.01, 'a'), ('2026-12-17', 'MOD'): res(110, 116, 160, 0.02, 'b'),
             ('2026-12-17', ''): dict(names=dict(MOD=dict(target_now=150, target_at_close=160,
                                                  legs={'P/E#0': dict(booked=20, value=21.5, own_ratio=1.1, peer_ratio=1.05)})))}
    files = {k: v for k, v in files.items()}
    read = lambda d, s, n: (json.dumps(files[(d, s)]).encode() if (d, s) in files and (n == 'result.json') == bool(s) else None)
    res_, L = nh.explain('MOD', '2026-12-01', '2026-12-31', ['2026-12-16', '2026-12-17'], read=read)
    txt = '\n'.join(L)
    assert len(res_) == 2 and '12-month target' in txt and 'Research target (12m): 150.00 -> 160.00' in txt, txt
    assert 'exit-multiple re-mark 150.00 -> 160.00' in txt and 'P/E 20 as booked -> 21.5' in txt, txt
    t0, t1 = files[('2026-12-16', 'MOD')]['target'], files[('2026-12-17', 'MOD')]['target']
    assert f'parts add to {t1 - t0:+.2f}' in txt and 'moves the 12-month target' in txt and 'off the stored targets by +0.000' in txt, txt
    # a new round is named as such
    files[('2026-12-17', 'MOD')]['research_leg']['file'] = 'runs/2026-12-17/MOD/model_engine.json'
    assert 'new research round' in '\n'.join(nh.explain('MOD', '2026-12-01', '2026-12-31', ['2026-12-16', '2026-12-17'], read=read)[1])


if __name__ == '__main__':
    test_parse(); test_in_force_and_table(); test_explain_split_adds_up(); print('ok')

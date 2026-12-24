"""Turnover penalty in every held-name sizing path, and a full exit freeing its slot in the swap test (2026-12-01, thread
'Fix swap test ignoring freed slots'; Kilian card 2026-11-30 'lambda = 3.5%', applied to held-name sizing).
python3 test_turnover_band.py"""
import json, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)


def test_band_carries_lambda():
    # definition: a held name trades only when its marginal value is beyond the tax band plus lambda, the same soft
    # threshold ms_weights puts on the target; GOOGL 11-30: g = -1.4%/yr, loss sale (tax band 0), lambda 3.5% -> hold
    src = open(os.path.join(HERE, 'review.py')).read()
    assert "LAMB = float(cfg.get('turnover_lambda') or 0.0) if MS else 0.0" in src
    assert 'cs, cb = cs + LAMB, cb + LAMB' in src                                    # solve_one_: trades and today's action
    assert '(sell_cost(s, P)[0] + LAMB) / (GSTAR * sig[s] ** 2)' in src            # target_shares: next-share trim rungs
    assert 'n = max(n - LAMB / (GSTAR * sig[s] ** 2) * W_ / P, held[s][\'shares\'])' in src  # and add rungs
    g, cs, lam = -0.014, 0.0, 0.035
    assert not g < -(cs + lam)   # inside the band: hold (before: g < -cs, a sale)



def test_page_says_why_buy_stops_short():
    # Kilian 2026-12-09 "why buy 1 amat when target is 5 with 3 held": the band in shares is exported and the page's target
    # cell and the review reason both say when the turnover penalty, not another test, keeps the buy below the target
    src = open(os.path.join(HERE, 'review.py')).read(); page = open(os.path.join(HERE, 'report_template.html')).read()
    assert "sizing['add_band_shares'] = {s: round(LAMB / (GSTAR * sig[s] ** 2) * W / S[s], 2) for s in held}" in src
    assert 'a further add needs the target less the turnover penalty' in src
    assert 'add_band_shares' in page and '(turnover band ${band.toFixed(1)} sh)' in page

def test_full_exit_frees_slot():
    import swap_test as S
    tmp = tempfile.mkdtemp(); D = '2026-11-30'
    for sym, rv in {'GOOGL': dict(shares=2, trade_shares=-2, action='trim', reason='sell all'),
                    'NVDA': dict(shares=17, trade_shares=0, action='hold'), 'INTC': dict(shares=16, trade_shares=-4, action='trim')}.items():
        os.makedirs(f'{tmp}/runs/{D}/{sym}'); json.dump(rv, open(f'{tmp}/runs/{D}/{sym}/review.json', 'w'))
    h0 = S.HERE; S.HERE = tmp
    try: fx = S.full_exits(D, ['GOOGL', 'NVDA', 'INTC', 'T'])   # T has no review file: not an exit
    finally: S.HERE = h0
    assert fx == {'GOOGL': 'sell all'}, fx
    src = open(os.path.join(HERE, 'swap_test.py')).read()
    assert re.search(r"HP \+= \[h for h in FX", src)   # an exited holding is the swapped-out side, as a harvest is


def test_risk_trims_skip_band():
    # 2026-12-09 thread 'Stop the band blocking vol-target trims' (audit/band_lambda_1209: a band that also held risk trims
    # left the replay book at ~2% cash, max DD -44% vs -29%): caps trim in full at every x (was x < 1 only), a vol-target step
    # down at x >= 1 sells back to held x new / old (not below the target), the cash reserve line trims in proportion, and
    # the next-share rungs take the same ceilings; below them the band still governs
    src = open(os.path.join(HERE, 'review.py')).read()
    i = src.index('def solve_one(s, w, price=None, mu_s=None):'); body = src[i:src.index('def solve_one_(', i)]
    assert "if VT['x'] < 1 and out[1] != 'exit'" not in body and 'c_ = caps(s, price or S[s]); cx = min(c_.values())' in body
    assert 'if s in RCEIL and out[0] > RCEIL[s][0] + 1e-12' in body
    assert "nw = min(nw, min(caps(s, S[s]).values()), RCEIL[s][0] if s in RCEIL else 1.0)" in src   # descend: every x
    assert 'if s in RCEIL: n = min(n, RCEIL[s][1])' in src                                          # target_shares rungs
    assert 'vol_target.set_trimback(date, VTT)' in src and 'vol_target.trimback_owed(date)' in src
    assert 'f_ = max(w0[j] * _line / _hw, wT[j])' in src                                            # reserve: not below target
    # definition: held 16 sized at x 1.55, new x 1.14, target 6.6 sh -> sells back to round(16 x 1.14 / 1.55) = 12
    held, xo, xn, tgt = 16, 1.5545, 1.1419, 6.62
    import math
    assert max(int(round(held * xn / xo)), int(math.ceil(tgt - 1e-9))) == 12


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)

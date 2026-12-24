"""Turnover penalty in every held-name sizing path, and a full exit freeing its slot in the swap test (2026-12-01, thread
'Fix swap test ignoring freed slots'; Kilian card 2026-11-30 'lambda = 3.5%', applied to held-name sizing).
python3 test_turnover_band.py"""
import json, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)


def dry(lam, out):
    """review.py on the newest finished run with turnover_lambda = lam: sizing_dry.py, so nothing live is written."""
    import subprocess
    D = max(d for d in os.listdir(os.path.join(HERE, 'runs')) if re.fullmatch(r'\d{4}-\d\d-\d\d', d) and os.path.exists(os.path.join(HERE, 'runs', d, 'review_summary.json')))
    r = subprocess.run([sys.executable, os.path.join(HERE, 'sizing_dry.py'), D, '--out', out, '--set', f'turnover_lambda={lam}'], capture_output=True, text=True, cwd=HERE)
    d = os.path.join(out, 'valuation', 'runs', D); assert os.path.exists(os.path.join(d, 'review_summary.json')), r.stdout[-800:] + r.stderr[-800:]
    z = json.load(open(os.path.join(d, 'review_summary.json')))['sizing']; return d, z


def test_band_carries_lambda():
    # the result, not the wording of review.py. Orders that only move a held name toward its size (buys under the last price, part sales) must thin out as the
    # penalty rises: with one no trade can beat, no such buy is left and part sales are fewer. Vol-target buy-backs (due at the last price) and cap sales skip it by rule.
    def orders(lam):
        d, z = dry(lam, tempfile.mkdtemp()); buys, sales = [], []
        for s in z['target_shares']:
            m = json.load(open(os.path.join(d, s, 'decider.json'))).get('marginal') or {}
            buys += [(s, x['price'], x['shares']) for x in m.get('add') or [] if x['pct_from_last'] < 0 and not x.get('now')]
            sales += [(s, x['price'], x['shares']) for x in m.get('trim') or [] if x['total_after'] > 0]
        assert z.get('turnover_lambda') == lam, z.get('turnover_lambda'); return buys, sales
    (b0, s0), (b9, s9) = orders(0.0), orders(9.0)
    assert not b9, f'buys under the last price that no penalty should let through: {b9}'
    if not b0 and not s0: return print('  no held name is off its size on the newest run: nothing for the penalty to stop, only the first half checked')
    assert len(b9) + len(s9) < len(b0) + len(s0), (b0, s0, b9, s9)
    assert sum(n for *_, n in s9) <= sum(n for *_, n in s0), (s0, s9)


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

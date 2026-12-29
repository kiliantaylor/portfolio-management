import math, statistics as st
import holdings_stats as H, same
eq = lambda a, b: same.same_printed(a, b, 9)  # source: 9 decimals, finer than any printed figure
r = [.01, -.02, .015, .003, -.004]; rf = [.0001] * 5; x = [a - .0001 for a in r]
w = H.wstats([100] * 5, r, rf); hand = st.mean(x) / st.stdev(x) * math.sqrt(252)
assert eq(w['sharpe'], hand) and eq(w['vol'], st.stdev(r) * math.sqrt(252))          # equal capital = ordinary sample Sharpe
assert eq(w['sharpe_se'], math.sqrt((1 + (hand / math.sqrt(252)) ** 2 / 2) / 5 * 252))
c = [100, 300, 200, 50, 400]; a, b = H.wstats(c, r, rf), H.wstats([2 * v for v in c], r, rf)
assert eq(a['sharpe'], b['sharpe']) and eq(b['gain'], 2 * a['gain'])                  # scale-free
assert eq(H.wstats(c, r, rf, r)['beta'], 1)
assert H.wstats([0, 0], [0, 0], [0, 0]) is None and H.wstats([0, 100], [0, .1], [0, 0])['days'] == 1
assert eq(H.wstats([100, 100, 100], [.1, -.2, .05], [0] * 3)['drawdown'], -20)
assert H.sessions('2026-11-24', '2026-11-30') == ['2026-11-24', '2026-11-25', '2026-11-27', '2026-11-30']
# replay: buy 2 at 10 (close 11), hold (12), sell 1 at 13 (close 12.5)
D = ['2026-10-01', '2026-10-02', '2026-10-05']; T = [dict(symbol='A', side='buy', shares=2, price=10, date=D[0]), dict(symbol='A', side='sell', shares=1, price=13, date=D[2])]
px = {'A': {'2026-09-30': 9, D[0]: 11, D[1]: 12, D[2]: 12.5}}; R, need = H.replay(T, {}, D, '2026-09-30', px, lambda *a: 0, D[0])
assert R['A'] == [(20, 2), (22, 2), (24, 1.5)] and ('A', '2026-09-30') not in need


def stops(word, px, spy, splits=lambda s, d: []):
    R, need = H.replay(T, {}, D, '2026-09-30', px, lambda *a: 0, D[0]); held = {'A': [D[0], D[2]]}
    try: H.check(need, px, D, spy, '2026-09-30', held, splits)
    except H.Stop as e: assert word in str(e), e; return
    assert word is None, f'should have stopped: {word}'


S = dict.fromkeys(['2026-09-30'] + D, 1); hole = {'A': {k: v for k, v in px['A'].items() if k != D[1]}}
stops(None, px, S)
stops(f'A {D[1]}', hole, S)                                                      # held name's own row missing
stops(f'SPY {D[1]}', hole, {k: 1 for k in S if k != D[1]})                       # missing from both
stops('split while held', px, S, lambda s, d: [(D[1], '10:1')])
stops(None, px, S, lambda s, d: [('2026-09-20', '10:1')])                        # before the first purchase
def bad(s, d): raise H.Stop('cannot read split')
stops('cannot read', px, S, bad)
P = {'2026-09-30': dict(rf=.04, names={'A': [.14, .2]}, corr={}), '2026-10-01': dict(rf=.04, names={'A': [.24, .2], 'B': [.04, .4]}, corr={'A|B': .5}),
     '2026-10-02': dict(rf=.04, names={'B': [.04, .4]}, corr={}), '2026-10-05': dict(rf=.04, names={'A': [9, 9]}, corr={})}
Q = {'A': [(100, 1), (100, 2), (100, -3)], 'B': [(0, 0), (100, -1), (300, 6)], 'Z': [(50, 5), (0, 0), (0, 0)]}
q = H.predicted(D, Q, [0] * 3, [.04] * 3, {d: P[d] for d in P if d != '2026-10-02'})
v = [.04, .25 * .04 + .25 * .16 + 2 * .25 * .2 * .4 * .5, .0625 * .04 + .5625 * .16 + 2 * .1875 * .2 * .4 * .5]; e = [.1, .1, .05]; c = [100, 200, 400]   # by hand; 10-05's own forecast is never used
assert eq(q['excess'], sum(a * b for a, b in zip(c, e)) / 700) and eq(q['vol'], math.sqrt(sum(a * b for a, b in zip(c, v)) / 700))
assert q['days'] == 3 and q['left_out'] == {'Z': dict(days=1, gain=5.0)}                                # never forecast: out of both sides
w = H.wstats(c, [.01, .005, .0075], [0] * 3); assert eq(q['realized']['sharpe'], w['sharpe']) and eq(q['realized']['gain'], 5)
print('ok')

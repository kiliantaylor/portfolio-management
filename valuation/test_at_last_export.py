"""review.at_last, waits_for and rules_check.size_flags on made-up chains (Kilian 2026-12-23 'the sizing math on $t looks absurd'):
the count after today's orders, the next order toward the risk-parity size, and when no order can reach it.
python3 test_at_last_export.py"""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import review, rules_check as rc
END = 'the scan range ends (60% from the last price)'; THREE = 'three rungs shown'


def rung(price, shares, after, pct=-0.1, now=False, **k): return dict(price=price, shares=shares, total_after=after, pct_from_last=pct, now=now, **k)


def run(h, size, chains, out_t=(), out_a=(), lot=1, mg=None, free=None, pen=True):
    """chains: {count: (rungs, end)} for the live penalty; free: {count: rungs} with the penalty at zero."""
    asked = []
    def chain(side, n, cost, penalty):
        asked.append((n, penalty, round(cost, 2)))
        return ((free or {}).get(n, []), END) if penalty == 0 else chains.get(n, ([], END))
    r = review.at_last(h, size, 10.0 * h, lot, list(out_t), list(out_a), mg or {}, chain, pen); r['asked'] = asked; return r


# T on 2026-12-22: no add at any price, the penalty is why
r = run(98, 153.96, {}, lot=5, free={98: [rung(23.50, 59, 157)]})
assert (r['n0'], r['reach'], r['unreachable'], r['next_price'], r['without_penalty']) == (98, 98, True, None, dict(price=23.50, shares=59)), r
# the same with no buy even without the penalty: flagged, cause not known; and with the penalty off nothing names it
r = run(98, 153.96, {}, lot=5); assert r['unreachable'] and r['without_penalty'] is None, r
r = run(98, 153.96, {}, lot=5, free={98: [rung(1, 1, 99)]}, pen=False); assert r['unreachable'] and r['without_penalty'] is None and all(p is None for _, p, _ in r['asked']), r
# three one-lot buys and nothing after them, size far off: flagged from the last count, with the cost of the shares bought on the way
three = [rung(9, 1, 11), rung(8, 1, 12), rung(7, 1, 13)]
r = run(10, 40, {10: (three, THREE)}, free={13: [rung(9, 27, 40)]})
assert (r['reach'], r['unreachable'], r['next_price'], r['next_shares']) == (13, True, 9, 1) and r['asked'][1] == (13, None, 124.0), r
# a chain that goes on past the three rungs shown and closes the gap: not flagged
r = run(10, 14.5, {10: (three, THREE), 13: ([rung(6, 1, 14)], END)}); assert r['reach'] == 14 and not r['unreachable'], r
# one rung and nothing after it, the size many lots further: flagged from the count that rung reaches
r = run(10, 40, {10: ([rung(9, 5, 15)], END)}, free={15: [rung(9, 25, 40)]}); assert r['reach'] == 15 and r['unreachable'] and r['without_penalty']['shares'] == 25, r
# lower-price buys pass the size at the last price: not flagged
r = run(16, 18.8, {16: ([rung(32, 8, 24)], END)}, lot=2); assert r['reach'] == 24 and not r['unreachable'], r
# a sale side: today's due sale counts, the next sale is named, cost basis falls with the shares
r = run(16, 6.9, {11: ([rung(144, 1, 10, .07), rung(160, 1, 9, .2), rung(190, 1, 8, .4)], THREE), 8: ([], END)}, out_t=[rung(134.9, 5, 11, 0.0, True)], free={8: [rung(134.9, 1, 7, 0.0)]})
assert (r['n0'], r['side'], r['next_price'], r['reach'], r['unreachable']) == (11, 'sell', 144, 8, True) and r['asked'][0] == (11, None, 110.0) and r['asked'][1][2] == 80.0, r
# a due sale held for news: the count stays at the shares held and the held sale is the named next order
held_sale = rung(134.9, 5, 11, 0.0, False, held_for_rerun='the agents re-research the material news of Dec 21')
r = run(16, 7, {16: ([rung(134.9, 9, 7, 0.0, True)], END)}, out_t=[held_sale]); assert r['n0'] == 16 and r['next_now'] and r['waits_for'].startswith('the agents') and not r['unreachable'], r
# a hold with no rung at all is still flagged; a hold with rungs is not
r = run(10, 20, {}, mg=dict(news_hold={}), free={10: [rung(9, 10, 20)]}); assert r['unreachable'], r
r = run(10, 20, {10: ([rung(9, 10, 20)], END)}, mg=dict(news_hold={})); assert not r['unreachable'] and r['next_price'] == 9, r
# the AI cap cut a 9-share buy to 1 and it was dropped as under a lot; then a buy cut in part; then dropped whole by the cap's own hold
now9 = {20: ([rung(100, 9, 29, 0.0, True)], END)}
r = run(20, 29, now9, lot=2, mg=dict(ai_cap=dict(held_back=8), sub_lot_dropped=[dict(side='add', shares=1)])); assert r['waits_for'] == 'the AI cap, which leaves room for 1 of 9 today', r
r = run(20, 29, {24: ([rung(100, 5, 29, 0.0, True)], END)}, out_a=[rung(100, 4, 24, 0.0, True, ai_cap_cut=5)], lot=2, mg=dict(ai_cap=dict(held_back=5)))
assert r['n0'] == 24 and r['waits_for'] == 'the AI cap, which leaves room for 4 of 9 today', r
r = run(20, 29, now9, out_a=[rung(100, 9, 29, 0.0, False, held_for_rerun='the AI cap (AI names at most 50% of the money in stocks; buys wait, nothing is trimmed)')], lot=2, mg=dict(ai_cap=dict(held_back=9)))
assert r['n0'] == 20 and r['waits_for'].startswith('the AI cap ('), r
# a vol-target buy-back that stops short of the size: counted, and the next buy is named
r = run(10, 20, {14: ([rung(9, 6, 20)], END)}, out_a=[rung(10, 4, 14, 0.0, True, vol_buyback=True)]); assert (r['n0'], r['next_price'], r['unreachable']) == (14, 9, False), r
# nothing touched the order at today's price: no reason is given (the page says 'at the next run')
r = run(10, 20, {10: ([rung(10, 10, 20, 0.0, True)], END)}); assert r['next_now'] and r['waits_for'] is None, r
# a gap under one lot: nothing is scanned; a wash-sale warning changes nothing
r = run(20, 21.5, {}, lot=2); assert not r['unreachable'] and r['asked'] == [], r
a_ = rung(10, 4, 14, 0.0, True); assert run(10, 14, {}, out_a=[a_])['n0'] == run(10, 14, {}, out_a=[dict(a_, wash_sale='2026-12-30')])['n0'] == 14
# a staged add is not in the count, and its date is the reason
r = run(10, 14, {10: ([rung(10, 4, 14, 0.0, True)], END)}, out_a=[a_], mg=dict(staged_after='2027-01-28', staged_event='the Q4 report')); assert r['n0'] == 10 and r['waits_for'] == 'Jan 28, after the Q4 report', r
# every share sold today: no next order, no flag
r = run(10, 5, {}, out_t=[rung(50, 10, 0, 0.0, True)]); assert r['n0'] == 0 and not r['unreachable'] and r['asked'] == [], r

# size_flags: the flagged names only, a swapped-out name and an old run without at_last skipped
T = tempfile.mkdtemp(); rc.HERE = T; D = '2026-12-22'
L = dict(size=153.96, reach=98, side='buy', unreachable=True, without_penalty=dict(price=23.5, shares=59))
for s, x in dict(AAA=L, BBB=dict(L, without_penalty=None), CCC=dict(L, unreachable=False), DDD=None, EEE=L).items():
    os.makedirs(f'{T}/runs/{D}/{s}'); json.dump(dict(decider=dict(marginal=dict(at_last=x) if x else {})), open(f'{T}/runs/{D}/{s}/review.json', 'w'))
json.dump(dict(swap=dict(sell='EEE', buy='FFF')), open(f'{T}/runs/{D}/swap_test.json', 'w'))
f = {x['symbol']: x['why'] for x in rc.size_flags(D)}
assert sorted(f) == ['AAA', 'BBB'] and 'penalty blocks it (without it: buy 59 at 23.5)' in f['AAA'] and 'cause not known' in f['BBB'], f

# page_sizes: the same on the page's own data; rec_log.size_flags: every page version, first and last time seen, the last reason
import rec_log
P = lambda **k: dict(results=[dict(symbol=s, decider=dict(marginal=dict(at_last=x) if x else {})) for s, x in k.items()] + [dict(symbol='NEW')])
z = rc.page_sizes(P(AAA=L, BBB=dict(L, without_penalty=None), CCC=dict(L, unreachable=False), DDD=None, EEE=L), {'EEE'})
assert {s: x['why'] for s, x in z.items() if isinstance(x, dict)} == f and z['CCC'] == 'reached' and z['EEE'] == 'selling' and 'DDD' not in z and rc.page_sizes(dict(results=[])) == {}
no = P(AAA=dict(L, unreachable=False)); V = lambda *x: [(t, d, o[0] if o else []) for t, d, *o in x]; S = lambda F, *x: [tuple(y[k] for k in ('symbol', 'first', 'last', 'told', 'end')) for y in rec_log.size_flags(F, V(*x))]
g = rec_log.size_flags([], V(('2026-12-21T15:00:00Z', P(AAA=L)), ('2026-12-22T15:00:00Z', P(AAA=dict(L, reach=99))))); assert len(g) == 1 and 'orders stop at 99' in g[0]['why']
A, OK, GONE = ('AAA', '2026-12-21T15:00:00Z', '2026-12-22T15:00:00Z', False, None), ['2026-12-23T15:00:00Z', 'orders can reach it'], ['2026-12-23T15:00:00Z', 'no longer sized']
# another reader adds versions: an untold spell stays with how it ended, and a later one is its own spell with its own dates
assert S(g, ('2026-12-23T15:00:00Z', no), ('2026-12-24T15:00:00Z', no)) == [A[:4] + (OK,)] and S(g, ('2026-12-23T15:00:00Z', no), ('2026-12-24T15:00:00Z', P(AAA=L))) == [A[:4] + (OK,), ('AAA', '2026-12-24T15:00:00Z', '2026-12-24T15:00:00Z', False, None)]
# a name sold or not sized is not called reachable; one swapped out today is not judged
assert S(g, ('2026-12-23T15:00:00Z', P(BBB=dict(L, unreachable=False)))) == [A[:4] + (GONE,)] and S(g, ('2026-12-23T15:00:00Z', P(AAA=L), [['AAA', -98, 0]])) == [A] and S(g, ('2026-12-23T15:00:00Z', P(AAA=L), [['AAA', -9, 89]])) == [A[:2] + ('2026-12-23T15:00:00Z', False, None)]
Z = lambda d, w=None: (d, P(AAA=L if w is None else dict(L, without_penalty=None)), [])
h_ = rec_log.size_flags([], [Z('2026-12-24T15:00:00Z')], dict(AAA='2026-12-24')); assert h_[0]['hold'] == '2026-12-24' and not h_[0]['told']  # told earlier today: waits for tomorrow, then is told
assert rec_log.size_flags([], [Z('2026-12-24T15:00:00Z')], dict(AAA='2026-12-23'))[0]['hold'] is None and rec_log.size_flags(h_, [('2026-12-24T16:00:00Z', no, [])]) == []
assert rec_log.size_flags([], [Z('2026-12-24T15:00:00Z', 1)], dict(AAA='2026-12-24'))[0]['hold'] is None and not rec_log.size_flags([dict(h_[0], told=True, hold=None)], [Z('2026-12-24T16:00:00Z', 1)])[0]['told']  # cause not known: told now
u_, rec_log.update = rec_log.update, lambda: dict(size_flags=[dict(h_[0], hold='2000-01-01'), dict(h_[0], symbol='BBB', hold='2999-01-01')]); assert [x['symbol'] for x in rec_log.untold()] == ['AAA']; rec_log.update = u_
# the page's own choice of swap: the price update's over the close's
held_ = lambda s: dict(symbol=s, spot=100.0, review=dict(shares=98, decider=dict(marginal=dict(add=[], trim=[]))), decider=dict(marginal=dict(add=[], trim=[], at_last=L)))
W_ = lambda s: dict(buy='ZZZ', sell=s, buy_shares=7, sharpe=1.0, vs_planned_adds=0.9)
for live, out in ((dict(checked=dict(ZZZ=1), swap=W_('BBB')), 'BBB'), (dict(checked=dict(ZZZ=1), swap=None), None), (None, 'AAA'), (dict(failed='x', checked={}), 'AAA')):
    D_ = dict(as_of='2026-12-24', results=[held_('AAA'), held_('BBB'), dict(symbol='ZZZ', spot=100.0, target=130.0, req_return=0.2)], swap_test=dict(swap=W_('AAA')), live_swaps=live)
    o_ = rec_log.page_due([D_], open('/mnt/project-files/valuation/report_template.html').read())[0]
    assert {x['symbol'] for x in rec_log.size_flags([], [('2026-12-24T15:00:00Z', D_, o_)])} == {'AAA', 'BBB'} - {out}, (live, o_)
# told: quiet while it lasts, gone when it ends, and a new spell is untold; a name not on the list is passed over
rec_log.LOG = f'{T}/log.json'; rec_log.save(dict(rows=[], size_flags=g)); rec_log.told(['AAA', 'ZZZ']); k = rec_log.load()['size_flags']
assert S(k, ('2026-12-23T15:00:00Z', P(AAA=L))) == [('AAA', '2026-12-21T15:00:00Z', '2026-12-23T15:00:00Z', True, None)] and S(k, ('2026-12-23T15:00:00Z', no)) == [] and S(k, ('2026-12-23T15:00:00Z', no), ('2026-12-24T15:00:00Z', P(AAA=L))) == [('AAA', '2026-12-24T15:00:00Z', '2026-12-24T15:00:00Z', False, None)]
rec_log.save(dict(rows=[], size_flags=rec_log.size_flags(g, V(('2026-12-23T15:00:00Z', no))))); rec_log.told(['AAA']); assert rec_log.load()['size_flags'] == []
import nightly
Q = dict(size_flags=[dict(symbol='AAA', why='own')]); U = [dict(symbol='AAA', first='a', last='b', why='w', end=None, spells=1), dict(symbol='AAA', first='c', last='d', why='w', spells=2, end=['e', 'orders can reach it']), dict(symbol='BBB', first='a', last='b', why='w', end=None, spells=1)]
nightly.live_size_flags(Q, U); assert [x['why'] for x in Q['size_flags']] == ['own', 'w (on the page on and off from c to d, orders can reach it since e)', 'w (on the page from a to b, still so)'], Q
print('test_at_last_export: ok')

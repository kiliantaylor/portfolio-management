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
print('test_at_last_export: ok')

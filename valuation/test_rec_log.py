"""Tests for rec_log.py (the recommendation record and the followed book). python3 test_rec_log.py"""
import json, rec_log as R

D1, D2, D3, D4 = '2026-10-28', '2026-10-29', '2026-10-30', '2026-11-02'
DAYS = [R.START, D1, D2, D3, D4]
def T(d, s, side, n, p, **k): return dict(date=d, symbol=s, side=side, shares=n, price=p, **k)
def B(**k): return {s: {d: v for d in DAYS} for s, v in k.items()}
def row(d, hm, due, px, kind='live', held=dict(X=10)):  # hm in ET (EDT = UTC-4 in October)
    h, m = hm.split(':'); return [f'{d}T{int(h) + 4:02d}:{m}:00Z', kind, due, px, held]
def run(rows, real=(), bars=None, cash=10000.0, v=None):
    F, note = R.follow(rows, list(real), bars or B(X=[100, 110, 90, 105], Y=[50, 55, 45, 50]), DAYS, lambda d: cash, v)
    return [(t['date'], t['symbol'], t['side'], t['shares'], t['price']) for t in F], note
HAS = [T('2026-10-20', 'X', 'buy', 10, 100)]

# a repeat trades once; a sell to 4 from 10 sells 6; the followed book already below it does nothing
r = [row(D1, '10:00', [['X', -4, 6]], {'X': 101}), row(D1, '10:30', [['X', -4, 6]], {'X': 102}), row(D2, '10:00', [['X', -4, 6]], {'X': 103}), row(D3, '10:00', [['X', -1, 9]], {'X': 103})]
assert run(r, HAS)[0] == [(D1, 'X', 'sell', 4, 101)]
# drift: he holds 10, the followed book 6; "buy 2 to 12" takes it to 12
r2 = r[:1] + [row(D2, '10:00', [['X', 2, 12]], {'X': 95})]
assert run(r2, HAS)[0] == [(D1, 'X', 'sell', 4, 101), (D2, 'X', 'buy', 6, 95)]
assert run(r2, HAS, v='share_count')[0][1] == (D2, 'X', 'buy', 2, 95)
# evening recommendation: the next open's price, and only if still standing at 9:30
e = [row(D1, '18:00', [['Y', 5, 5]], {'Y': 52}, 'build')]
assert run(e)[0] == [(D2, 'Y', 'buy', 5, 50)]
assert run(e + [row(D2, '09:26', [], {})])[0] == []
# a mid-session build does not trade; its live patch does
assert run([row(D1, '11:00', [['Y', 5, 5]], {'Y': 52}, 'build'), row(D1, '11:01', [], {})])[0] == []
# a price outside the day's range waits for the next good one
s = [row(D1, '10:00', [['Y', 5, 5]], {'Y': 80}), row(D1, '10:30', [['Y', 5, 5]], {'Y': 51})]
f, n = run(s); assert f == [(D1, 'Y', 'buy', 5, 51)] and n['stale'] == {(D1, 'Y')}
# cash: cut to whole shares; the sell in the same version pays for the buy
f, n = run([row(D1, '10:00', [['Y', 5, 5]], {'Y': 50})], cash=120.0); assert f == [(D1, 'Y', 'buy', 2, 50)] and n['cut'][0] == (D1, 'Y', 5, 2)
assert run([row(D1, '10:00', [['Y', 5, 5], ['X', -10, 0]], {'Y': 50, 'X': 100})], HAS, cash=1000.0)[0] == [(D1, 'X', 'sell', 10, 100), (D1, 'Y', 'buy', 5, 50)]
# his later fills are ignored; shares brought in from outside cost no cash
assert run([], HAS + [T(D2, 'Y', 'buy', 5, 50)])[0] == []
assert run([row(D1, '10:00', [['Y', 2, 2]], {'Y': 50})], [T('2020-04-13', 'X', 'buy', 10, 100, funding='external')], cash=100.0)[0] == [(D1, 'Y', 'buy', 2, 50)]
# "sell all" the day after a small buy waits out Reg T, then sells at the open because he sold that day; the page still counted his old
# shares, listed a smaller sell on them and then nothing (11-13 MOD). On the page's count alone the sale is withdrawn.
m = [row(D1, '10:00', [['X', 2, 12]], {'X': 100}), row(D2, '10:00', [['X', -10, 0]], {'X': 109}), row(D2, '10:30', [['X', -3, 7]], {'X': 108}), row(D2, '12:00', [], {}), row(D2, '18:00', [], {}, 'build', held={})]
SOLD = HAS + [T(D2, 'X', 'sell', 10, 109)]
assert run(m, SOLD)[0] == [(D1, 'X', 'buy', 2, 100), (D3, 'X', 'sell', 12, 100)]
assert run(m, SOLD, v='page_count')[0] == [(D1, 'X', 'buy', 2, 100)]
assert run(m, SOLD, v='no_lock')[0][-1] == (D2, 'X', 'sell', 12, 109)
# the page has caught up with his fills and lists the name again: its latest order counts
assert run(m[:2] + [row(D2, '10:30', [['X', 1, 5]], {'X': 108}, held=dict(X=4))], HAS + [T(D2, 'X', 'sell', 6, 109)])[0] == [(D1, 'X', 'buy', 2, 100)]
# he still holds the same shares and the page goes silent: the trade was withdrawn
assert run(m[:2] + [row(D2, '12:00', [], {})], HAS)[0] == [(D1, 'X', 'buy', 2, 100)]
# the page's later order for the name replaces the held one
assert run(m[:3], HAS)[0][1:] == [(D3, 'X', 'sell', 5, 100)]
# a stale price: withdrawn, done by him (a sell, then a buy), replaced by the other way
q = [row(D1, '10:00', [['X', -4, 6]], {'X': 80})]
assert run(q + [row(D1, '10:30', [], {'X': 104})], HAS)[0] == []
assert run(q + [row(D1, '10:30', [], {'X': 104}, held=dict(X=6))], HAS + [T(D1, 'X', 'sell', 4, 104)])[0] == [(D1, 'X', 'sell', 4, 104)]
assert run(s[:1] + [row(D1, '10:30', [], {'Y': 51}, held=dict(X=10, Y=5))], HAS + [T(D1, 'Y', 'buy', 5, 51)])[0] == [(D1, 'Y', 'buy', 5, 51)]
assert run(s[:1] + [row(D1, '10:30', [], {'Y': 51})], HAS)[0] == []
assert run(q + [row(D1, '10:30', [['X', 1, 11]], {'X': 104})], HAS)[0] == [(D1, 'X', 'buy', 1, 104)]
# variants
assert run(s[1:] + [row(D1, '11:00', [['Y', 5, 5]], {'Y': 53})], v='next_price')[0] == [(D1, 'Y', 'buy', 5, 53)]
assert run(s[1:] + [row(D1, '11:00', [], {})], v='next_price')[0] == [(D1, 'Y', 'buy', 5, 50)]  # gone from the page, no price: the close
assert run(s[1:], v='open_only')[0] == [(D2, 'Y', 'buy', 5, 50)]
assert run(s[1:] + [row(D2, '09:00', [], {'Y': 54}), row(D2, '10:00', [], {'Y': 54})], v='drop')[0][-1] == (D3, 'Y', 'sell', 5, 50)  # bought D1: sellable D3
assert run(s[1:], v='his_names')[0] == []

# the page's due list
def page(res, **k): return dict(as_of=D1, results=res, **k)
def held(s, n, add=None, trim=None, **m): return dict(symbol=s, spot=100.0, review=dict(shares=n, decider=dict(marginal=dict(add=add or [], trim=trim or [], **m))))
now = lambda n, a: dict(now=True, shares=n, total_after=a)
assert R.due(page([held('X', 10, trim=[now(4, 6)]), held('Y', 5, add=[now(1, 6)])])) == [['X', -4, 6], ['Y', 1, 6]]
assert R.due(page([held('X', 10, trim=[dict(shares=4, total_after=6, price=120)])])) == []
assert R.due(page([held('X', 10, trim=[now(4, 6)], zero_target_hold=dict(until=D3))])) == []
assert R.due(page([held('X', 10, add=[now(4, 14)], staged_after=D3)])) == []
Z = dict(symbol='Z', spot=100.0, target=130.0, req_return=0.2)
sw = dict(swap=dict(buy='Z', sell='X', buy_shares=7))
assert R.due(page([held('X', 10, trim=[now(4, 6)]), Z], swap_test=sw)) == [['X', -10, 0], ['Z', 7, 7]]
assert R.due(page([held('X', 10), dict(Z, spot=110.0)], swap_test=sw)) == []                       # above Entry below: waits
assert R.due(page([held('X', 10), held('Z', 7, add=[now(1, 8)])], swap_test=sw)) == [['X', -10, 0], ['Z', 1, 8]]  # already bought
assert R.due(page([held('X', 10), Z], portfolio=dict(shares={'Z': 3}, max_positions=2))) == [['Z', 3, 3]]
assert R.due(page([held('X', 10), Z], portfolio=dict(shares={'Z': 3}, max_positions=1))) == []      # no free slot
# the page's own script lists the same trades; a trade only it lists ends at the holding plus or minus its shares
Q = [page([held('X', 10, trim=[now(4, 6)]), held('Y', 5, add=[now(1, 6)])]), page([held('X', 10), Z], swap_test=dict(swap=dict(buy='Z', sell='X', buy_shares=7, sharpe=1.0, vs_planned_adds=0.9))), page([held('X', 10)])]
assert [sorted(x) for x in R.page_due(Q, open(R.os.path.join(R.HERE, 'report_template.html')).read())] == [[['X', -4, 6], ['Y', 1, 6]], [['X', -10, 0], ['Z', 7, 7]], []]
try: R.page_due(Q, tpl='no script'); assert 0, 'a page without the list must stop'
except RuntimeError: pass
# each version is read with the script in force at its time
V = [(0, 'old'), (1797000000, 'mid'), (1798000000, 'new')]
assert [R.template_at(V, t) for t in ('2026-12-01T00:00:00Z', '2026-12-13T00:00:00Z', '2026-12-30T00:00:00Z')] == ['old', 'mid', 'new']
assert R.swap_price(Q[1]) == {} and R.swap_price(page([], swap_test=dict(sw, checked=dict(Z=dict(price=99.5))))) == {'Z': 99.5}
# patches
b = R.slim(dict(as_of=D1, results=[dict(held('X', 10), memo='long')])); assert 'memo' not in b['results'][0]
b = R.apply(b, dict(set=[[['results', '@X', 'spot'], 99.0], [['results', '@X', 'memo'], 'q'], [['results', '@Z'], Z]], **{'del': [['results', '@X', 'news']]}))
assert b['results'][0]['spot'] == 99.0 and 'memo' not in b['results'][0] and b['results'][1]['symbol'] == 'Z'
# the record on disk: in time order, one format
L = R.load(); assert L['rows'] == sorted(L['rows'], key=lambda r: r[0]) and all(len(r) == 5 and r[1] in ('live', 'build') for r in L['rows'])
print('rec_log: all tests pass')

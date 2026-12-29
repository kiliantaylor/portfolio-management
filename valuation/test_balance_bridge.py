"""balance_bridge.py on Vistra's filed figures of September 30, 2026 (offline)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import balance_bridge as B
AT = '2026-09-30'
F = lambda **k: dict(facts={'us-gaap': {t: dict(units=dict(USD=[dict(end=AT, val=v * 1e6, filed='2026-11-09')])) for t, v in k.items()}})
CF = F(LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities=21146, LongTermDebtNoncurrent=18269, DebtInstrumentRepurchaseAmount=622, OtherLongTermDebt=50, CashAndCashEquivalentsAtCarryingValue=2743)
SUB = dict(cik=1692819, filings=dict(recent=dict(form=['8-K', '8-K', '10-Q', '8-K'], filingDate=['2026-11-05', '2026-10-20', '2026-11-09', '2026-09-01'], items=['2.01,2.03', '7.01', '', '2.03'], accessionNumber=['0001140361-26-042013', 'a-1', 'a-2', 'a-3'])))
debt, cash = dict(item='debt', amount=21146, tag='LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities'), dict(item='cash', amount=-2743, tag='CashAndCashEquivalentsAtCarryingValue')
stake = dict(item='stake', amount=622, tag='DebtInstrumentRepurchaseAmount'); deal = dict(item='Cogentrix', amount=5083, source='https://www.sec.gov/Archives/edgar/data/1692819/000114036126042013/x.htm')
def run(nd, bridge, out=(), least=200, cf=CF): return B.find(dict(net_debt=nd, as_of=AT, bridge=list(bridge), left_out=list(out)), cf, SUB, '2026-11-19', least)
def has(P, w): assert len(P) == 1 and w in P[0], P

has(run(21793, []), 'stands without its lines')
assert run(24108, [debt, cash, stake, deal]) == []
has(run(23486, [debt, cash, deal]), 'an obligation to buy back a stake or shares: 622')          # the debt Vistra's build missed
assert run(23486, [debt, cash, deal], [dict(stake, why='paid from the escrow')]) == []
has(run(19025, [debt, cash, stake]), '8-K of 2026-11-05')                                        # the deal closed after the balance date
has(run(24108, [debt, cash, stake, dict(deal, amount=5000)]), '+83 has no line')
has(run(24108, [dict(debt, amount=20146), cash, stake, dict(deal, amount=6083)]), '21,146 filed as')
has(run(24108, [debt, cash, stake, dict(deal, source='')]), 'tag or source')
has(run(24108, [debt, cash, stake, deal], [dict(item='x', amount=1, source='s')]), 'without a why')
has(run(24108, [debt, cash, stake, dict(deal, tag='NoSuch')]), 'hold no NoSuch')
assert run(23486, [debt, cash, deal], least=700) == []                                           # under the line it is not asked about
N = F(NotesPayable=15132, LongTermDebtNoncurrent=12658, ShortTermBorrowings=2474); assert set(B.kinds(N, AT)) == {'borrowings'}  # Netflix: the current part is in the total
two = dict(item='a', amount=12658, tag='LongTermDebtNoncurrent'); P = B.find(dict(net_debt=12658, as_of=AT, bridge=[two], left_out=[]), F(NotesPayable=15132, LongTermDebtNoncurrent=12658), {}, '2026-11-19', 200); has(P, 'only 12,658 of it named')
S = lambda nd, **k: dict(as_of='2026-11-19', model=dict(reconciled_inputs=dict(balance=dict(net_debt=nd, as_of=AT, **k))))
B.least = lambda *a: 200; assert B.problems('U', 'X', S(5), S(5), False) == [] and B.problems('U', 'X', S(6), S(5), False) and B.problems('U', 'X', S(5), S(5), True)  # a small fix elsewhere in a live set is asked nothing
has(B.problems('U', 'X', S(305, net_debt_horizon=9), S(5, net_debt_horizon=9), True), 'still says 9'); has(B.problems('U', 'X', S(305, net_debt_horizon=309), S(5, net_debt_horizon=9), True), 'without its lines')  # today's debt mended, the horizon's forgotten
def Z(nd, f): x = S(nd, net_debt_horizon=9 + nd); x['model']['reconciled_inputs']['driver_build'] = dict(set={'balance.net_debt_horizon': f}); return x
has(B.problems('U', 'X', Z(305, '4 + eb'), Z(5, '4 + eb'), True), 'still says'); has(B.problems('U', 'X', Z(305, '304 + eb'), Z(5, '4 + eb'), True), 'without its lines'); has(B.problems('U', 'X', Z(305, 'net_debt + eb'), Z(5, 'net_debt + eb'), True), 'without its lines')
B.least = lambda *a: float('inf'); assert B.problems('U', 'X', S(5), S(5), True) == []  # valued on earnings alone, as Netflix is: debt moves nothing
print('test_balance_bridge ok')

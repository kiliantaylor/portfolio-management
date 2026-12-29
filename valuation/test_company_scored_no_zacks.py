"""Company-scored names (data/zacks_basis.json score 'company': AVGO CRDO SNOW) get no Zacks work (Kilian 2026-12-21: "why are
you still tracking it if they are on a diff basis ... why are you wasting my compute on this"): no Zacks Street fetch, a
company-basis whisper, and RULES 25 consensus rows on the company basis from COMPANY_BASIS_FROM."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines'))
import consensus_gap as cg, eps_path, whisper as wh, eps_checks as ec

n = 0
def check(ok, what):
    global n
    if not ok: print('FAIL', what); sys.exit(1)
    n += 1; print('ok ', what)

S = [dict(url='https://api.nasdaq.com/api/analyst/AVGO/earnings-forecast'), dict(url='https://finance.yahoo.com/quote/AVGO/analysis'),
     dict(url='https://www.zacks.com/stock/quote/SNOW/detailed-earning-estimates')]
check(cg.zacks_row(dict(metric='EPS (Zacks)', fy='FY2027', value=17.31, source_ids=[1]), S), 'a Nasdaq / Zacks feed EPS row is on Zacks\' measure')
check(not cg.zacks_row(dict(metric='eps', fy='FY2027', value=16.0, basis='LSEG mean', source_ids=[2]), S), 'a Yahoo / LSEG row is not')
check(not cg.zacks_row(dict(metric='eps', fy='FY2027', value=2.23, basis='company non-GAAP (Zacks page, SBC added back)', source_ids=[3]), S),
      'a row whose words say company non-GAAP counts as company basis')
check(cg.zacks_row(dict(metric='eps', fy='FY2029', value=0.45, basis='Zacks basis (SBC expensed)', source_ids=[1]), S), 'an SBC-expensed Zacks row does not')

check(eps_path.company_scored('AVGO') and eps_path.company_scored('CRDO') and eps_path.company_scored('SNOW'), 'AVGO CRDO SNOW are company-scored')
check(not cg.company_basis('2026-12-20', 'AVGO'), 'rounds before the cutover keep their old comparison')
check(cg.company_basis(cg.COMPANY_BASIS_FROM, 'CRDO'), 'rounds from the cutover compare on the company basis')
check(not cg.company_basis(cg.COMPANY_BASIS_FROM, 'NVDA'), 'Zacks-scored names are unchanged')

# best row: a company-basis row beats a Zacks-feed row of the same year for a company-scored round, not otherwise
RI = dict(reference=dict(consensus=[dict(metric='EPS (Zacks)', fy='FY2027', value=17.31, as_of='2026-12-14', source_ids=[1]),
                                    dict(metric='eps', fy='FY2027', value=16.0, basis='LSEG mean', as_of='2026-12-14', source_ids=[2])]))
check(cg.consensus(RI, S, company=True)[('eps', 2027)]['value'] == 16.0, 'company-scored round reads the company-basis row')
check(cg.consensus(RI, S)[('eps', 2027)]['value'] == 17.31, 'other rounds still read the Zacks row first')

# eps_checks.street: no Nasdaq / Zacks call for a company-scored name
calls = []
ec._json = lambda u, *a, **k: calls.append(u) or {'data': {'quarterlyForecast': {'rows': []}}}
ec._yahoo = lambda sym, qend: dict(source='Yahoo Finance earningsTrend (LSEG)', mean=1.5, low=None, high=None, n=10)
ec._cached = lambda key, kind, fn: fn()
import datetime as dt
out = ec.street('CRDO', 'Jan 2027', dt.date(2027, 1, 31))
check(not calls and [x['source'] for x in out] == ['Yahoo Finance earningsTrend (LSEG)'], 'company-scored Street: LSEG only, no Zacks fetch')
ec.street('NVDA', 'Jan 2027', dt.date(2027, 1, 31))
check(len(calls) == 1, 'a Zacks-scored name still fetches the Zacks consensus')

# whisper.filed: company basis, LSEG Street, company-basis beats (sym passed as a company-rows name)
got = {}
def fake(sym, street, spot, D=None, hist=None, excl=None, chist=None, sbc=None):
    got.update(street=street, sbc=set(sbc)); return dict(whisper_eps=1.6, range50=None, range80=None, beat_pct_of_street=None)
wh.whisper = fake
det = dict(checks=dict(street=[dict(source='Zacks via Nasdaq.com earnings forecast', mean=1.03), dict(source='Yahoo Finance earningsTrend (LSEG)', mean=1.28)]))
w = wh.filed('CRDO', 1.03, 100.0, '2026-12-21', det=det, sbc=set())
check(got['street'] == 1.28 and 'CRDO' in got['sbc'] and w['eps_basis'] == 'company' and 'street_zacks_eps' not in w,
      'company-scored whisper: LSEG Street, company-basis beats, no Zacks figure')
print(f'{n} checks passed')

"""Synthetic checks for expected_miss.py's basis handling (no network, nothing written to data/). Run: python3 test_expected_miss.py
2026-12-01 CRDO (RULES 27 one EPS, one basis): on a name whose Zacks bridge deducts stock comp, ours on the Zacks measure set against the
Zacks consensus (which mixes bases) showed a -10% expected miss; on the company basis it is +1.0%. The hold must not fire on the basis."""
import os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import expected_miss as xm, preprint_log as pl

import eps_checks as ec
REAL = ec.street, ec.street_failed  # tested at the end; before that nothing answers unless a case says so (2026-12-28: they asked Nasdaq and Yahoo for XYZ, 22 to 30 s)
ec.street, ec.street_failed = (lambda *a: []), (lambda *a: ['Zacks', 'Yahoo'])
MQ = xm.model_quarter
ok = 0
def check(cond, msg):
    global ok
    assert cond, msg; ok += 1; print('ok ', msg)

ZACKS = dict(source='Zacks via Nasdaq.com earnings forecast', mean=1.03, n=6)
LSEG = dict(source='Yahoo Finance earningsTrend (LSEG)', mean=1.2835, n=18)
SBC = [dict(item='sbc', amount=74.4, tax=0.01, per_share=-0.3684)]

def run(ours, items, street, zacks=1.03, blocking=(), old=None):
    det = dict(bridge=dict(items=items), checks=dict(street=street, flags=[], blocking=list(blocking)))
    pl.our_quarter = lambda s, row, hist: (ours, 'synthetic', det)
    xm.model_quarter = lambda s: ('Oct 2026', '2026-10-31')
    xm.street_q = lambda s, fq: (zacks, 'synthetic Zacks')
    return xm.one('XYZ', '2026-12-01', dict(next_report=dict(date='2026-12-01'), history=[]), old)

# CRDO as of 2026-12-01: engine 1.2968 company non-GAAP, less SBC 0.3684 -> 0.9284 on the Zacks measure
r, w = run(0.9284, SBC, [ZACKS, LSEG])
check(not r.get('expected_miss'), 'CRDO: the -9.9% Zacks-basis gap is the basis, no hold (refused before the fix)')
check(r['basis'] == 'company' and same.float_eq(r['ours_eps'], 1.2968) and r['street_eps'] == 1.2835 and r['gap_pct'] == 1.0,
      'CRDO: compared on the company basis, ours 1.297 vs LSEG 1.2835 = +1.0%')
check(r['zacks_gap_pct'] == -9.9 and r['zacks_street_eps'] == 1.03, 'the Zacks-basis pair stays in the record for reference')
# a real miss on the company basis still holds
r, w = run(1.20 - 0.3684, SBC, [ZACKS, LSEG])
check(r.get('expected_miss') and r['gap_pct'] == -6.5 and r['block_until'] == '2026-12-02', 'a real company-basis miss (1.20 vs 1.2835, -6.5%) still holds adds')
# 2026-12-25 Kilian: no 35% limit; a gap of any size below the Street holds buys, and the session's judgement goes in the reason
r, w = run(0.60 - 0.3684, SBC, [ZACKS, LSEG]); check(r['expected_miss'] and r['gap_pct'] == -53.3, 'a 53% gap holds buys')
r, w = run(0.60 - 0.3684, SBC, [ZACKS, LSEG], blocking=['perimeter_event']); check(not r.get('expected_miss'), 'a 53% gap on another perimeter is no hold')
import json, tempfile; RD = xm.READS; xm.READS = os.path.join(tempfile.mkdtemp(), 'reads.json')
G = {'XYZ': dict(fiscal_quarter='Oct 2026', gap_pct=-53.3, ours_model=None), 'ABC': dict(fiscal_quarter='Oct 2026', gap_pct=26.0, ours_model='m1'), 'DEF': dict(fiscal_quarter='Oct 2026', gap_pct=-4.9), '_meta': {}}
check(xm.unread(G) == ['ABC +26.0%', 'XYZ -53.3%'], 'gaps of 5% or more either way wait for a judgement')
json.dump({'XYZ': dict(fiscal_quarter='Oct 2026', ours_model=None, date='2026-12-25', verdict='our model is probably wrong', why='below its guide'), 'ABC': dict(fiscal_quarter='Oct 2026', ours_model='m0')}, open(xm.READS, 'w'))
check(xm.unread(G) == ['ABC +26.0%'], 'a judged gap is not asked for again until the model changes')
r, w = run(0.60 - 0.3684, SBC, [ZACKS, LSEG]); check(r['reason'].endswith('Judged 2026-12-25: our model is probably wrong. below its guide'), 'the judgement is in the reason'); xm.READS = RD
# 2026-12-25 INTC: the engine is after stock comp, the company and LSEG before it
I = dict(tax=0.11, shares=5506.0, bridge=dict(items=[dict(item='sbc', amount=600.0, tax=0.89, per_share=-0.012)]), checks=dict(street=[dict(source='Yahoo Finance earningsTrend (LSEG)', mean=0.2489)]))
check(round(xm.sbc_basis(I, 0.176, ['sbc'])[0], 4) == 0.285 and round(xm.sbc_basis(I, 0.176)[0], 4) == 0.188, 'INTC: 0.188 after stock comp is 0.285 on the company basis')
check(xm.company_add('INTC') == ['sbc'] and 'sbc' not in xm.company_add('COHR'), 'which names it applies to is read from zacks_basis.json')
# no company-basis Street: no like-for-like comparison, so no hold
r, w = run(0.80, SBC, [ZACKS])
check(not r.get('expected_miss') and r['gap_pct'] is None and 'no company-basis Street' in r['basis_check'], 'no LSEG number on a stock-comp name: no hold, flagged')
# SNOW-like: Zacks consensus negative (less SBC, basic shares), company basis positive -> still compared
r, w = run(0.6544 - 1.0014 - 0.0325, [dict(item='sbc', per_share=-1.0014), dict(item='basic_shares', per_share=-0.0325)],
           [dict(source='Zacks', mean=-0.32), dict(source='Yahoo Finance earningsTrend (LSEG)', mean=0.5976)], zacks=-0.32)
check(r is not None and same.float_eq(r['ours_eps'], 0.6544) and r['gap_pct'] == 9.5, 'SNOW-like loss quarter: SBC and basic-share rows both come off, compared to LSEG')
# names whose Zacks measure is the model basis (no SBC row) are unchanged: Zacks consensus, hold at -5%
r, w = run(2.2183, [], [dict(source='Zacks', mean=2.47)], zacks=2.47)
check(r.get('expected_miss') and r['gap_pct'] == -10.2 and 'basis' not in r, 'no SBC row (AMZN-like): unchanged, Zacks consensus, holds at -10.2%')
r, w = run(0.5, [], [], zacks=-0.1)
check(r is None, 'no SBC row and a negative Zacks consensus: no record, as before')
# blocking basis checks still win
r, w = run(0.80, SBC, [ZACKS, LSEG], blocking=['perimeter_event'])
check(not r.get('expected_miss') and 'perimeter_event' in r['basis_check'], 'a blocking perimeter check still stops the hold')
# 2026-12-24 AVGO: a hold ends with its inputs. The Street's source answered without a valid figure -> no hold; it did not answer -> the
# last figure read for that quarter stands in, against our EPS now
import eps_checks as ec
CO = dict(fiscal_quarter='Oct 2026', basis='company', expected_miss=True, block_from='2026-11-20', block_until='2026-12-02', ours_eps=1.10,
          street_eps=1.2835, street_source='Yahoo Finance earningsTrend (LSEG)', street_as_of='2026-11-30', computed_D='2026-11-30')
import eps_path
def co_run(ours, old, answer, failed):
    pl.our_quarter = lambda s, row, hist: (ours, 'synthetic', dict(checks=dict(flags=[], blocking=[])))
    eps_path.company_scored = lambda s: True
    ec.street = lambda *a: answer; ec.street_failed = lambda *a: failed
    return xm.one('XYZ', '2026-12-01', dict(next_report=dict(date='2026-12-01'), history=[]), old)
sv = eps_path.company_scored, *REAL
r, w = co_run(1.10, CO, [], [])
check(r is None and 'NO VALID STREET' in w[0], 'source answered with no valid figure for the quarter: no comparison, no hold')
r, w = co_run(1.10, CO, [], ['Yahoo'])
check(r['expected_miss'] and r['street_eps'] == 1.2835 and r['street_as_of'] == '2026-11-30', 'source did not answer: the last figure read stands in and a real miss still holds')
r, w = co_run(1.28, CO, [], ['Yahoo'])
check(not r.get('expected_miss') and r['ours_eps'] == 1.28, 'source did not answer, our EPS was rebooked higher: worked out on our EPS now, the hold ends')
r, w = co_run(1.10, {k: v for k, v in CO.items() if k != 'street_as_of'}, [], ['Yahoo'])
check(r is None, 'a figure kept before its quarter label was checked (the AVGO one) is not used again')
r, w = co_run(1.10, dict(CO, fiscal_quarter='Jul 2026'), [], ['Yahoo'])
check(r is None, "another quarter's figure is not used")
r, w = co_run(1.10, dict(CO, street_source='Nasdaq.com', basis=None), [], ['Yahoo'])
check(r is None, "a figure from a source that was not the one down, or on the other basis, is not used")
r, w = co_run(None, CO, [LSEG], [])
check(r is None and 'no hold' in w[0], 'no EPS of ours by design (no live model): no comparison, no hold')
# our EPS could not be worked out: the last one stands in while its round is the live one
ms = pl.model_set; pl.model_set = lambda s: ('2026-11-24', 'f', {})
def fails(crash, old, answer=(LSEG,), failed=()):
    def oq(s, row, hist):
        if crash: raise OSError('mount')
        return None, 'model 2026-11-24 did not value', dict(model_date='2026-11-24')
    pl.our_quarter = oq; ec.street = lambda *a: list(answer); ec.street_failed = lambda *a: list(failed)
    return xm.one('XYZ', '2026-12-01', dict(next_report=dict(date='2026-12-01'), history=[]), old)
M = dict(CO, ours_model='2026-11-24')
for crash in (True, False):
    r, w = fails(crash, M); check(r['expected_miss'] and r['ours_eps'] == 1.10 and r['ours_model'] == '2026-11-24' and r['basis'] == 'company', f'our model failed ({"crash" if crash else "did not value"}): the hold stands on our last EPS from the live round')
r, w = fails(True, M, [dict(LSEG, mean=1.12)]); check(not r.get('expected_miss'), 'the same, and the Street came down to us: the hold ends')
r, w = fails(True, M, [], []); check(r is None, 'the same, and the Street has no valid figure: no hold')
r, w = fails(True, M, [], ['Yahoo']); check(r['expected_miss'], 'both sides failed: both last figures, the hold stands')
r, w = fails(True, dict(M, ours_model='2026-12-11')); check(r is None, "our last EPS is from a round that is not live (the AVGO one): not used")
r, w = fails(True, CO); check(r is None, 'our last EPS has no round on record: not used')
r, w = fails(True, dict(M, basis_check='basis checks perimeter_event: x', expected_miss=None)); check(r is None, 'not like-for-like then: not used now')
def nobasis(s): raise OSError('mount')
eps_path.company_scored = nobasis
def st_raise(*a): raise OSError('mount')
r, w = fails(True, M); check(r['expected_miss'] and r['gap_pct'] == -14.3, 'the basis file could not be read either: the basis on record is used')
r, w = fails(True, None); check(r is None, 'no basis and no record: no check')
eps_path.company_scored = lambda s: False
xm.street_q = lambda s, fq: (1.03, 'synthetic Zacks')
r, w = fails(True, dict(M, zacks_ours_eps=0.73)); check(r['expected_miss'] and r['street_eps'] == 1.2835 and r['basis'] == 'company', 'a stock-comp name: our kept company-basis EPS meets the company-basis Street, never the Zacks figure')
r, w = fails(True, dict(M, zacks_ours_eps=0.73), [], []); check(r is None, 'the same with no company-basis figure: no hold')
pl.model_set = ms
r, w = co_run(1.10, None, [LSEG], [])
check(r['expected_miss'] and r['street_as_of'] == '2026-12-01', 'source answers: the day the figure was read is kept')
eps_path.company_scored = lambda s: False; ec.street, ec.street_failed = (lambda *a: [ZACKS]), (lambda *a: [])
r, w = run(1.20 - 0.3684, SBC, [ZACKS]); check(not r.get('expected_miss'), 'stock-comp name, no LSEG figure and no record: no hold, as before')
ec.street = lambda *a: [ZACKS, LSEG]
r, w = run(1.20 - 0.3684, SBC, []); check(r['expected_miss'] and r['gap_pct'] == -6.5, 'the basis checks failed after the fetch: the LSEG figure is still used')
ec.street = lambda *a: [ZACKS]; ec.street_failed = lambda *a: ['Yahoo']
r, w = run(1.20 - 0.3684, SBC, [ZACKS], old=CO)
check(r['expected_miss'] and r['gap_pct'] == -6.5 and r['street_as_of'] == '2026-11-30', 'stock-comp name, LSEG did not answer: its last company-basis figure stands in')
ec.street = lambda *a: []; ec.street_failed = lambda *a: ['Zacks', 'Yahoo']
r, w = run(1.20 - 0.3684, SBC, [], zacks=None, old=CO)
check(r['expected_miss'] and r['gap_pct'] == -6.5, 'stock-comp name, nothing answered: the same')
r, w = run(1.20, [], [], zacks=None, old=CO)
check(r is None, 'nothing answered and the kept figure is on a basis ours has left: no hold')
Z = dict(CO, basis=None, street_eps=2.47, street_source='https://api.nasdaq.com/api/analyst/XYZ/earnings-forecast')
r, w = run(2.2183, [], [], zacks=None, old=Z); check(r['expected_miss'] and r['gap_pct'] == -10.2, 'Zacks name, nothing answered: its last Zacks figure stands in')
eps_path.company_scored, ec.street, ec.street_failed = sv

# eps_checks.street says whether a source was down or answered without the quarter, and does not keep a failure for 12 hours
import datetime as dt, time
ec._C = {}; ec._json = lambda u, *a, **k: {'data': {'quarterlyForecast': {'rows': []}}}; sl, time.sleep = time.sleep, lambda s: None; n = []
def down(*a): n.append(1); raise OSError('429')
ec._yahoo = down
check(ec.street('XYZ', 'Jan 2027', dt.date(2027, 1, 31)) == [] and ec.street_failed('XYZ', 'Jan 2027') == ['Yahoo'], 'Yahoo down: named as not answering')
ec._yahoo = lambda *a: n.append(1); k = len(n)
check(ec.street('XYZ', 'Jan 2027', dt.date(2027, 1, 31)) == [] and ec.street_failed('XYZ', 'Jan 2027') == [] and len(n) == k + 1, 'asked again at once (DY 12-23: a failure was kept 12 hours); answered without the quarter')
ec.street('XYZ', 'Jan 2027', dt.date(2027, 1, 31)); check(len(n) == k + 1, 'an answer without the quarter is kept, not asked again')
time.sleep = sl

# a run for some names keeps the others' records
import json, tempfile, model_engine as me
sv = xm.OUT, xm.one, pl.calendar, pl.names, me.dcf_policy, me.width_floor
xm.OUT = os.path.join(tempfile.mkdtemp(), 'em.json'); me.dcf_policy = me.width_floor = lambda *a: None; pl.calendar = lambda syms, out: {}
OLD = dict(AAA=dict(CO), BBB=dict(CO), CCC=dict(CO), _meta=dict(D='2026-11-30', warnings=['AAA: old', 'BBB: old']))
json.dump(OLD, open(xm.OUT, 'w')); xm.one = lambda s, D, c, o=None: (dict(CO, computed_D=D), [f'{s}: new'])
xm.build('2026-12-01', ['AAA']); R = json.load(open(xm.OUT))
check(R['AAA']['computed_D'] == '2026-12-01' and R['BBB'] == CO and R['CCC'] == CO and R['_meta']['only'] == ['AAA'], 'a one-name run writes that name and keeps every other hold')
check(R['_meta']['warnings'] == ['AAA: new', 'BBB: old'], "the other names' warnings stay beside the new one")
xm.one = lambda s, D, c, o=None: (None, [f'{s}: NO VALID STREET FIGURE']); xm.build('2026-12-02', ['BBB']); R = json.load(open(xm.OUT))
check('BBB' not in R and 'AAA' in R and any('BBB: the Oct 2026 hold' in w and 'ends' in w for w in R['_meta']['warnings']), 'an ended hold leaves the file and is named; nothing is carried')
def names(D, out): out.setdefault('failed', []).append('universe not read'); return ['AAA'], set()
pl.names = names; xm.one = lambda s, D, c, o=None: (dict(CO, computed_D=D), []); xm.build('2026-12-03'); check('CCC' in json.load(open(xm.OUT)), 'a full run that could not read its list of names keeps the ones it misses')
pl.names = lambda D, out: (['AAA'], set()); xm.build('2026-12-03'); R = json.load(open(xm.OUT)); check(set(R) == {'AAA', '_meta'} and 'only' not in R['_meta'], 'a full run writes its own list only')
open(xm.OUT, 'w').write('{'); bad = False
try: xm.build('2026-12-03', ['AAA'])
except ValueError: bad = True
check(bad and open(xm.OUT).read() == '{', 'an unreadable file: a one-name run stops and leaves it')
xm.build('2026-12-03'); check('AAA' in json.load(open(xm.OUT)), 'a full run writes it again')
xm.OUT, xm.one, pl.calendar, pl.names, me.dcf_policy, me.width_floor = sv

# 52/53-week quarter labels (2026-12-01 AVGO): a quarter ending in the first days of a month is the previous month's on Zacks
xm2 = xm; xm.model_quarter = MQ; pl.model_set = lambda s: ('R', 'f', dict(quarters=dict(ends=['2026-08-02', '2026-11-01'], actual=1)))
check(xm2.model_quarter('AVGO') == ('Oct 2026', '2026-11-01'), "a quarter ending 2026-11-01 is labelled 'Oct 2026', so the Zacks row is found")
pl.model_set = lambda s: ('R', 'f', dict(quarters=dict(ends=['2026-12-26'], actual=0)))
check(xm2.model_quarter('INTC') == ('Dec 2026', '2026-12-26'), "a quarter ending 2026-12-26 stays 'Dec 2026'")
print(f'{ok} checks passed')

"""multiple_remark: spec_problems refuses a round whose data/multiple_remark.json entry is stale (name_update.py finish), and
the re-mark arithmetic follows its docstring (k-rule, yield inverse, offset, follow). python3 test_multiple_remark.py"""
import os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import multiple_remark as mr, json as js_, tempfile as tf_
mr.SCAN = os.path.join(tf_.mkdtemp(), 's.json'); js_.dump(dict(first_look=dict(P1='d', P2='d', P3='d')), open(mr.SCAN, 'w'))

MI = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}, {'metric': 'FCF yield', 'value': 0.05}],
      'segments': [{'name': 'Cloud: x peers', 'multiple': 25.0}]}
SPEC = {'rounds': {'ZZZ': '2026-12-01'},
        'names': {'ZZZ': [dict(metric='P/E', mode='k_rule', k=0.8, x='px', own='ZZZ', peers=['P1', 'P2', 'P3'], level0=dict(P1=10, P2=20, P3=30), struck='2026-11-02'),
                          dict(metric='FCF yield', mode='follow', follow='P/E#0', struck='2026-11-02')]},
        'held': {'ZZZ': {'Cloud': 'judgment multiple'}}}
assert mr.spec_problems('2026-12-01', 'ZZZ', MI, SPEC) == []                                  # current spec: passes
p = mr.spec_problems('2026-12-15', 'ZZZ', MI, SPEC); assert p and 'not this round' in p[0], p  # new round, old spec: refused
s2 = dict(SPEC, held={}); p = mr.spec_problems('2026-12-01', 'ZZZ', MI, s2)
assert any('Cloud' in x and 'neither re-marked' in x for x in p), p                           # unclassified leg: refused
mi2 = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}], 'segments': MI['segments']}
p = mr.spec_problems('2026-12-01', 'ZZZ', mi2, SPEC); assert any('FCF yield#0 is not in' in x for x in p), p  # spec leg gone: refused
assert mr.spec_problems('2026-12-01', 'NEW', MI, SPEC)                                         # a name with no entry: refused

# arithmetic: prices own 100 -> 110, peers 10/20/30 -> 11/20/36 (median 20 -> 20), k 0.8
px = {('ZZZ', '2026-11-02'): 100, ('ZZZ', '2026-12-01'): 110, ('P1', '2026-11-02'): 10, ('P1', '2026-12-01'): 11,
      ('P2', '2026-11-02'): 20, ('P2', '2026-12-01'): 20, ('P3', '2026-11-02'): 30, ('P3', '2026-12-01'): 36}
mr.close = lambda t, D, exact=True: px[(t, D)]
import copy
mi = copy.deepcopy({'horizon_multiples': MI['horizon_multiples']})
rep = mr.remark_set('ZZZ', '2026-12-01', SPEC['names']['ZZZ'], mi)
m = 1.1 ** 0.8 * (20 / 20) ** 0.2
assert same.same_rounded(20 * m, repr(float(mi['horizon_multiples'][0]['value']))), rep                         # k-rule on the booked value
assert same.same_rounded(0.05 / m, repr(mi['horizon_multiples'][1]['value'])), rep  # stored at 6 places                       # a yield divides
assert mi['horizon_multiples'][0]['remark']['booked_value'] == 20.0
rep2 = mr.remark_set('ZZZ', '2026-12-01', SPEC['names']['ZZZ'], mi)                           # rerun: same value, booked kept
assert same.same_rounded(20 * m, repr(float(mi['horizon_multiples'][0]['value']))) and mi['horizon_multiples'][0]['remark']['booked_value'] == 20.0
mo = {'horizon_multiples': [{'metric': 'EV/EBITDA', 'value': 8.9 * 0.98}]}                   # peer median less a fixed discount
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/EBITDA', mode='peers', x='px', peers=['P1', 'P2', 'P3'], level0=dict(P1=10, P2=20, P3=30), offset=1.1, growth=0.98, struck='2026-11-02')], mo)
assert same.same_rounded(((8.9 + 1.1) * 1.0 - 1.1) * 0.98, repr(float(mo['horizon_multiples'][0]['value']))), mo
mk = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}]}                                  # booked at k 0.8, exit_k 0.9
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='P/E', mode='k_rule', k_booked=0.8, gap_struck=1.5, x='px', own='ZZZ', peers=['P1', 'P2', 'P3'], level0=dict(P1=10, P2=20, P3=30), struck='2026-11-02')], mk, exit_k=0.9)
assert same.same_rounded(20 * 1.5 ** 0.1 * 1.1 ** 0.9, repr(float(mk['horizon_multiples'][0]['value']))), mk
# coupled: a loss add-back capitalised at a segment multiple moves with it (GOOGL Waymo / Other Bets, 2026-12-02)
mc = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}], 'segments': [{'name': 'Bets: loss x P/E peers', 'multiple': 20.0, 'ntm_metric': -100.0}],
      'adjustments': [{'name': 'Bets loss add-back', 'value': 500.0 + 100.0 * 20.0}]}
CP = [dict(target='Bets loss add-back', fixed=500.0, terms=[dict(leg='Bets', coef=100.0)])]
legs = [dict(metric='P/E', mode='peers', x='px', peers=['P1', 'P2', 'P3'], level0=dict(P1=10, P2=20, P3=30), struck='2026-11-02'), dict(segment='Bets', mode='follow', follow='P/E#0', struck='2026-11-02')]
px[('P2', '2026-12-01')] = 18  # peer median 20 -> 18: multiplier 0.9
rep = mr.remark_set('ZZZ', '2026-12-01', legs, mc, coupled=CP)
assert same.same_rounded(18.0, repr(float(mc['segments'][0]['multiple']))), rep
assert same.same_rounded((500 + 100 * 18.0), repr(float(mc['adjustments'][0]['value']))), rep                    # add-back follows the segment it cancels
assert mc['adjustments'][0]['remark']['booked_value'] == 2500.0
mr.remark_set('ZZZ', '2026-12-01', legs, mc, coupled=CP)                                      # rerun: booked kept, same value
assert same.same_rounded(2300.0, repr(float(mc['adjustments'][0]['value']))) and mc['adjustments'][0]['remark']['booked_value'] == 2500.0
bad = [dict(CP[0], fixed=400.0)]                                                               # spec does not reproduce the booked item: refused
mb = copy.deepcopy(mc); r = mr.remark_set('ZZZ', '2026-12-01', legs, mb, coupled=bad)
assert 'error' in r['coupled:Bets loss add-back'] and mb['adjustments'][0]['value'] == mc['adjustments'][0]['value'], r
SC = {'rounds': {'ZZZ': '2026-12-01'}, 'names': {'ZZZ': legs}, 'held': {}}
p = mr.spec_problems('2026-12-01', 'ZZZ', mc, SC); assert any('loss add-back' in x for x in p), p  # unlisted add-back: refused
assert mr.spec_problems('2026-12-01', 'ZZZ', mc, dict(SC, coupled={'ZZZ': CP})) == []
p = mr.spec_problems('2026-12-01', 'ZZZ', mc, dict(SC, coupled={'ZZZ': bad})); assert any('re-state' in x for x in p), p
# AMZN (2026-12-02): a kind 'segment' coupled item on two legs (venture basis correction 3,064 x (Stores - P/E)), and a
# driver_build formula that names a segment multiple (segmult_WORD, model_drivers.seg_mults) instead of typing it
ma = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}], 'segments': [{'name': 'Stores: x 40', 'multiple': 40.0}, {'name': 'Venture: basis', 'multiple': 1.0, 'ntm_metric': 3064.0 * 20.0}]}
CA = [dict(target='Venture', kind='segment', terms=[dict(leg='Stores', coef=3064.0), dict(leg='P/E#0', coef=-3064.0)])]
la = [dict(metric='P/E', mode='own', x='px', own='ZZZ', struck='2026-11-02'), dict(segment='Stores', mode='peers', x='px', peers=['P1', 'P2', 'P3'], level0=dict(P1=10, P2=20, P3=30), struck='2026-11-02')]
mr.remark_set('ZZZ', '2026-12-01', la, ma, coupled=CA)
assert same.same_rounded(3064.0 * (40.0 * 0.9 - 20.0 * 1.1), repr(float(ma['segments'][1]['ntm_metric']))), ma
import model_drivers as MD
sm = MD.seg_mults(ma); assert sm == {'segmult_Stores': 36.0, 'segmult_Venture': 1.0}, sm
assert MD._ev('0.5*segmult_Stores', sm, 't') == 18.0
assert 'segmult_A' not in MD.seg_mults({'segments': [{'name': 'A x', 'multiple': 1.0}, {'name': 'A y', 'multiple': 2.0}]})  # shared first word: no name

# alternatives follow the re-mark (2026-12-02, COHR f82cf2d): a typed alternative multiple was struck on the booked basis; left as
# typed it sizes the re-mark itself. follow_alts re-bases it with the leg's own map; alt_problems refuses any mismatch.
mx = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}]}
px[('P2', '2026-12-01')] = 20
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='P/E', mode='own', x='px', own='ZZZ', struck='2026-11-02')], mx)   # 20 -> 22 (x1.1)
D = {'model': {'reconciled_inputs': mx}, 'judgment_alternatives': [{'item': 'P/E', 'alternatives': [
    {'aid': 'a1', 'patch': [{'path': 'horizon_multiples[0].value', 'value': 18.0}]},
    {'aid': 'a2', 'patch': [{'path': 'horizon_multiples[metric=P/E].value', 'value': 21.0}]},
    {'aid': 'a3', 'patch': [{'path': 'horizon_multiples[0].value', 'scale': 0.9}]}]}]}
P = lambda a: D['judgment_alternatives'][0]['alternatives'][a]['patch'][0]
v = mr.alt_problems(D); assert len(v) == 2 and all(x['rule'] == 'alt-remark' and 'sizes the re-mark' in x['why'] for x in v), v  # unstamped typed: refused
mv = mr.follow_alts(D); assert len(mv) == 2, mv
assert same.same_rounded(19.8, repr(float(P(0)['value']))) and P(0)['struck_value'] == 18.0 and P(0)['struck_on'] == 20.0, P(0)   # 18 x 1.1
assert same.same_rounded(23.1, repr(float(P(1)['value']))) and 'value' not in P(2), (P(1), P(2))                                       # selector path; scale untouched
assert mr.alt_problems(D) == []                                                                                     # placed: passes
assert mr.follow_alts(D) == [] and same.same_rounded(19.8, repr(float(P(0)['value'])))                                                 # idempotent
P(0)['value'] = 18.0                                                                                                # back to the typed figure: refused
v = mr.alt_problems(D); assert len(v) == 1 and 'not the struck 18.0' in v[0]['why'], v
mr.follow_alts(D); P(0)['struck_on'] = 19.0                                                                         # struck on another booked figure: refused, not moved
v = mr.alt_problems(D); assert len(v) == 1 and 'struck on a booked 19.0' in v[0]['why'], v
was = P(0)['value']; mr.follow_alts(D); assert P(0)['value'] == was
P(0)['struck_on'] = 20.0
mx['horizon_multiples'][0]['value'] = 21.5                                                                          # a fix books a new figure (re-mark not live)
v = mr.alt_problems(D); assert any('leg now books 21.5' in x['why'] for x in v), v
mx['horizon_multiples'][0]['value'] = 22.0
# a yield divides by the multiplier: the alternative takes the same ratio
my = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.05}]}
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='FCF yield', mode='own', x='px', own='ZZZ', struck='2026-11-02')], my)
DY_ = {'model': {'reconciled_inputs': my}, 'judgment_alternatives': [{'item': 'y', 'alternatives': [{'aid': 'a1', 'patch': [{'path': 'horizon_multiples[0].value', 'value': 0.04}]}]}]}
mr.follow_alts(DY_); assert same.same_rounded(0.04 / 1.1, repr(float(DY_['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'])))
# offset leg: ((v / g + o) x m - o) x g, as the leg
mo2 = {'horizon_multiples': [{'metric': 'EV/EBITDA', 'value': 8.9 * 0.98}]}
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/EBITDA', mode='own', x='px', own='ZZZ', offset=1.1, growth=0.98, struck='2026-11-02')], mo2)
DO = {'model': {'reconciled_inputs': mo2}, 'judgment_alternatives': [{'item': 'e', 'alternatives': [{'aid': 'a1', 'patch': [{'path': 'horizon_multiples[0].value', 'value': 9.8}]}]}]}
mr.follow_alts(DO); assert same.same_rounded(((9.8 / 0.98 + 1.1) * 1.1 - 1.1) * 0.98, repr(float(DO['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'])))
# coupled item: the alternative's own capitalised amount at the re-marked leg (fixed held)
mc2 = copy.deepcopy(mc)   # Bets segment 20 -> 18, add-back 500 + 100 x leg
DC = {'model': {'reconciled_inputs': mc2}, 'judgment_alternatives': [{'item': 'c', 'alternatives': [{'aid': 'a1', 'patch': [{'path': 'adjustments[0].value', 'value': 500.0 + 150.0 * 20.0}]}]}]}
mr.follow_alts(DC); assert same.same_rounded((500.0 + 150.0 * 18.0), repr(float(DC['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'])))
assert mr.alt_problems(DC) == []
# judgment_check.check carries the refusal
import judgment_check as JC
assert 'multiple_remark.alt_problems' in open(JC.__file__).read() and 'multiple_remark.follow_alts' in open(JC.__file__).read()

# ---- peer FCF revisions (Kilian 2026-12-07 "can you automate this"): x 'pfcf' = price / (filed TTM FCF margin x consensus revenue)
import peer_fcf_feed as PF, secfacts as SF
FEED = {}  # (ticker, date) -> NTM FCF
mr.PF.ntm_fcf = lambda t, D: dict(fcf=FEED[(t, D)], margin=0.2, rev=FEED[(t, D)] / 0.2, rev_fy='2027-12-31') if (t, D) in FEED else dict(error='none')
for t, f in (('P1', 1.0), ('P2', 4.0), ('P3', 3.0)): FEED[(t, '2026-11-02')] = f; FEED[(t, '2026-12-01')] = f
px.update({('P1', '2026-12-01'): 10, ('P2', '2026-12-01'): 20, ('P3', '2026-12-01'): 30})
PFL = [dict(metric='FCF yield', mode='peers', x='pfcf', peers=['P1', 'P2', 'P3'], level0=dict(P1=10, P2=5, P3=10), struck='2026-11-02')]
mp = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.04}]}
r = mr.remark_set('ZZZ', '2026-11-02', PFL, mp)                                               # at the struck close: the booked value exactly
assert mp['horizon_multiples'][0]['value'] == 0.04 and r['FCF yield#0']['multiplier'] == 1.0, r
FEED[('P2', '2026-12-01')] = 4.0 * 1.25; FEED[('P3', '2026-12-01')] = 3.0 * 1.25                # consensus / margin up 25%, prices flat
mp = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.04}]}
r = mr.remark_set('ZZZ', '2026-12-01', PFL, mp)                                               # P/FCF 10/1, 20/4, 30/3 -> 10, 4, 8: median 10 -> 8
assert same.same_rounded(0.04 / 0.8, repr(float(mp['horizon_multiples'][0]['value']))), r                        # the yield rises with the peers' FCF revision
FEED.pop(('P3', '2026-12-01'))                                                                 # a peer's feed fails tonight: its FCF held at the reference
mp2 = copy.deepcopy(mp); r = mr.remark_set('ZZZ', '2026-12-01', PFL, mp2)
assert any('P3' in f for f in r['FCF yield#0']['flags']) and same.same_rounded(0.04, repr(float(mp2['horizon_multiples'][0]['value']))), r  # P/FCF 10, 4, 30/3: median 10 -> 10
FEED[('P3', '2026-12-01')] = 3.0 * 1.25
mq = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.05}]}                           # x changed on a leg re-marked last night: re-struck on its booked value
mr.remark_set('ZZZ', '2026-12-01', [dict(PFL[0], x='px')], mq)
assert mq['horizon_multiples'][0]['remark']['booked_value'] == 0.05
mr.remark_set('ZZZ', '2026-12-01', PFL, mq)
assert mq['horizon_multiples'][0]['remark']['booked_value'] == 0.05 and mq['horizon_multiples'][0]['remark']['x'] == 'pfcf'
assert same.same_rounded(0.05 / 0.8, repr(float(mq['horizon_multiples'][0]['value']))), mq
# feed parsers: Stock Analysis consensus table, the fiscal year covering most of the NTM, TSM's FS 6-K, filings as of a date
H = ('stats:{annual:{epsNext:{last:1,this:2,growth:3},epsThis:{last:1,this:2,growth:3},revenueNext:{last:100,this:150,growth:50},'
     'revenueThis:{last:80,this:100,growth:25}},quarterly:{}},table:{annual:{eps:[1,"[PRO]"],dates:["2024-12-31","2025-12-31","2026-12-31","2027-12-31","2028-12-31"],'
     'revenue:[60,80,100,"[PRO]","[PRO]"]},quarterly:{}} Financial currency is TWD. lastUpdated:1796403481423,')
sa = PF.parse_sa(H); ys = {y['end']: (y['revenue'], y['kind']) for y in sa['years']}
assert ys == {'2024-12-31': (60, 'actual'), '2025-12-31': (80, 'actual'), '2026-12-31': (100, 'estimate'), '2027-12-31': (150, 'estimate')}, ys
assert sa['currency'] == 'TWD'
assert PF.fy_majority(sa['years'], '2026-12-04')['end'] == '2027-12-31' and PF.fy_majority(sa['years'], '2026-05-01')['end'] == '2026-12-31'
assert PF.fy_majority(sa['years'], '2027-09-01') is None                                       # majority year past the last estimate: no figure
T6 = ('NET REVENUE (Notes 20 and 31) $ 1,494 100 $ 990 100 $ 3,899 100 $ 2,763 100 COST ... Net cash generated by operating activities 2,402 1,549 '
      '(Continued) CASH FLOWS FROM INVESTING ACTIVITIES Acquisitions of&#58; Financial assets (5) (6) Property, plant and equipment (1,290) (916) Right')
assert PF.parse_tsm_fs(T6) == dict(rev=3899, rev_prior=2763, ocf=2402, ocf_prior=1549, capex=1290, capex_prior=916)
CF = {'facts': {'us-gaap': {'X': {'units': {'USD': [{'val': 1, 'filed': '2026-11-01'}, {'val': 2, 'filed': '2026-12-03'}]}}}}}
assert [e['val'] for e in SF.asof_facts(CF, '2026-11-30')['facts']['us-gaap']['X']['units']['USD']] == [1]  # a 10-Q filed later is not in the struck margin
# mode 'market' (Kilian card 2026-12-07 'Market median, k 0.9'): yield = M x (own / M)^0.9, M the top-1000 median FCF yield
import market_fcf_feed as MF
SER = {'2026-11-02': 0.040, '2026-12-01': 0.044, '2026-11-20': 0.050}
MF.median_on = lambda D, exact=False, ev=False, lst=None: (D, SER[D]) if D in SER else (None if exact else max(((k, v) for k, v in SER.items() if k <= D), default=None))
mm = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.06}]}                           # own held (null): only the anchor moves
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='FCF yield', mode='market', x='pfcf', own=None, struck='2026-11-02')], mm, exit_k=0.9)
mult = (0.040 / 0.044) ** 0.1                                                                    # median multiple ratio^(1 - k)
assert same.same_rounded(0.06 / mult, repr(float(mm['horizon_multiples'][0]['value']))), mm                        # a yield divides: 0.06 x (0.044/0.040)^0.1
assert mm['horizon_multiples'][0]['remark']['market']['median_yield_now'] == 0.044
mo2 = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.06}]}                          # own re-marked too (k on own, 1 - k on the median)
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='FCF yield', mode='market', x='px', own='ZZZ', struck='2026-11-02')], mo2, exit_k=0.9)
assert same.same_rounded(0.06 / (1.1 ** 0.9 * (0.040 / 0.044) ** 0.1), repr(float(mo2['horizon_multiples'][0]['value']))), mo2
mx = {'horizon_multiples': [{'metric': 'FCF yield', 'value': 0.06}]}                            # no entry for the struck close: refused, left as is
r = mr.remark_set('ZZZ', '2026-12-01', [dict(metric='FCF yield', mode='market', x='pfcf', own=None, struck='2026-11-03')], mx)
assert 'error' in r['FCF yield#0'] and mx['horizon_multiples'][0]['value'] == 0.06, r
SER.pop('2026-12-01'); SER['2026-11-02'] = 0.040                                                 # D missing: latest on or before it, flagged; too old: refused
r = mr.remark_set('ZZZ', '2026-11-25', [dict(metric='FCF yield', mode='market', x='pfcf', own=None, struck='2026-11-02')], copy.deepcopy(mx))
assert any('market median from 2026-11-20' in f for f in r['FCF yield#0']['flags']), r
r = mr.remark_set('ZZZ', '2026-12-10', [dict(metric='FCF yield', mode='market', x='pfcf', own=None, struck='2026-11-02')], copy.deepcopy(mx))
assert 'error' in r['FCF yield#0'] and 'days before' in r['FCF yield#0']['error'], r
# feed row validity (market_fcf_feed.row): the study's filters
C = dict(currency='USD', last_updated='x', years=[dict(end='2026-12-31', revenue=100.0, kind='estimate', eps=2.0), dict(end='2027-12-31', revenue=120.0, kind='estimate', eps=None)])
assert MF.row('A', 1000.0, 1, dict(margin=0.10), C, '2026-12-04')['yld'] == round(0.10 * 120 / 1000, 6)
assert MF.row('A', 1000.0, 1, dict(margin=0.01), C, '2026-12-04')['why'] == 'FCF margin < 2%'
C2 = dict(C, years=[dict(C['years'][0], eps=-1.0), C['years'][1]]); assert not MF.row('A', 1000.0, 1, dict(margin=0.1), C2, '2026-12-04')['valid']
assert not MF.row('A', 1000.0, 1, dict(margin=0.1), dict(C, currency='EUR'), '2026-12-04')['valid']
# 'ev' with the own w stated in the spec (DY's pro-forma EV basis, 2026-12-10): own EV ratio = 0.7 x 110/100 + 0.3 = 1.07, not ev_weight's
mw = {'horizon_multiples': [{'metric': 'EV/EBITDA', 'value': 10.0}]}
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/EBITDA', mode='own', x='ev', own='ZZZ', w={'ZZZ': 0.7}, struck='2026-11-02')], mw)
assert same.same_rounded(10.0 * 1.07, repr(float(mw['horizon_multiples'][0]['value']))) and mw['horizon_multiples'][0]['remark']['ref']['ZZZ']['w'] == 0.7, mw
# a SOTP part following a leg (META's Family of Apps, 2026-12-10): moves by the leg's multiplier; spec_problems counts it covered
ms = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}], 'sotp': {'parts': [{'name': 'Apps', 'method': 'multiple', 'multiple': 16.0}]}}
SL = [dict(metric='P/E', mode='own', x='px', own='ZZZ', struck='2026-11-02'), dict(sotp='Apps', mode='follow', follow='P/E#0', struck='2026-11-02')]
mr.remark_set('ZZZ', '2026-12-01', SL, ms)
assert same.same_rounded(16.0 * 1.1, repr(float(ms['sotp']['parts'][0]['multiple']))) and same.same_rounded(22.0, repr(float(ms['horizon_multiples'][0]['value']))), ms
assert mr.spec_problems('2026-12-01', 'ZZZ', ms, {'rounds': {'ZZZ': '2026-12-01'}, 'names': {'ZZZ': SL}}) == []
# coupled item booked at an exact tie (AMZN Leo 1,915 x 22.75 = 43,566.25 booked as 43,566.2 by round()): passes; a real 0.1 gap does not
mc = {'horizon_multiples': [{'metric': 'P/E', 'value': 22.75}], 'adjustments': [{'name': 'Leo add-back', 'value': 43566.2}]}
cc = dict(target='Leo add-back', kind='adjustment', fixed=0.0, terms=[dict(leg='P/E#0', coef=1915.0)])
assert mr.coupled_check(mc, cc) is None, mr.coupled_check(mc, cc)
mc['adjustments'][0]['value'] = 43566.3; assert mr.coupled_check(mc, cc) is None   # half-up print of the tie
mc['adjustments'][0]['value'] = 43566.1; assert mr.coupled_check(mc, cc)            # off by 0.1: refused
mc['adjustments'][0]['value'] = 43566.4; assert mr.coupled_check(mc, cc)
# a median compares companies, so every peer in it is in one true unit (2026-12-22: Credo, Applied Materials, Vistra and others
# took a median of price per share over a company total, 2026-12-01 to 12-21)
import json, tempfile
LG = dict(metric='P/E', mode='peers', x='px', peers=['P1', 'P2', 'P3'], struck='2026-11-02')
px.update({('P1', '2026-12-01'): 11, ('P2', '2026-12-01'): 24, ('P3', '2026-12-01'): 36, ('P1', '2026-11-02'): 10, ('P2', '2026-11-02'): 20, ('P3', '2026-11-02'): 30})
one_ = lambda **k: mr.remark_set('ZZZ', '2026-12-01', [dict(LG, **k)], M1)['P/E#0']
M1 = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}]}
r = one_(); assert 'mixes units' in r['error'] and M1['horizon_multiples'][0]['value'] == 20.0, r                    # raw prices in a median: refused, leg kept
r = one_(level0=dict(P1=40, P2=12, P3=25)); assert (r['median_struck'], r['median_now']) == (25, 30.0), r             # 44 / 14.4 / 30: the middle MULTIPLE, not the middle price
assert same.same_rounded(24.0, repr(float(M1['horizon_multiples'][0]['value']))), M1
r = one_(level0=dict(P1=40, P2=12)); assert any('P3: no booked multiple' in f for f in r['flags']) and r['median_struck'] == 26.0, r  # a peer with no level0 leaves both medians
r = one_(peers=['P2']); assert r['peer_ratio'] == 1.2, r                                       # one ticker's own change needs no unit
T0 = mr.TARGETS; mr.TARGETS = os.path.join(tempfile.mkdtemp(), 't.json')
def deals(*rows): json.dump(dict(deals=list(rows)), open(mr.TARGETS, 'w'))
L0 = dict(P1=40, P2=12, P3=25); D1 = {'symbol': 'P1', 'class': 'target', 'announced': '2026-11-20'}
deals(D1); r = one_(level0=L0); assert r['median_struck'] == 18.5 and any('P1: under a signed takeover since 2026-11-20' in f for f in r['flags']), r  # out of BOTH medians
deals(dict(D1, announced='2026-12-02')); assert one_(level0=L0)['median_struck'] == 25          # not announced yet on this close: in
deals(dict(D1, ended='2026-11-30')); assert one_(level0=L0)['median_struck'] == 25              # the deal broke: back in
deals(dict(D1, **{'class': 'buyer'})); assert one_(level0=L0)['median_struck'] == 25            # a buyer stays a peer
deals(D1); p = mr.spec_problems('2026-12-01', 'ZZZ', M1, dict(rounds={'ZZZ': '2026-12-01'}, names={'ZZZ': [dict(LG, level0=L0)]})); assert any('P1 is under a signed takeover' in x for x in p), p
deals()
js_.dump(dict(first_look=dict(P1='d', P2='d'), peer_candidates=[dict(symbol='P2', key='k9', form='8-K')]), open(mr.SCAN, 'w'))
p = mr.spec_problems('2026-12-01', 'ZZZ', M1, dict(rounds={'ZZZ': '2026-12-01'}, names={'ZZZ': [dict(LG, level0=L0)]})); assert any('P3 has had no first look' in x for x in p) and any('P2 has an unread takeover lead' in x for x in p) and len(p) == 2, p
mr.TARGETS = T0
# EV / unlevered FCF: (price x shares + net debt + claims) / (FCF + after-tax net interest), currency converted, never on a missing figure
I = dict(fcf=100.0, awards=0, shares=10.0, net_debt=500.0, net_interest=20.0)
e = PF.ev_fcf('X.T', '2026-12-01', 200.0, inputs=I, struck='2026-11-02'); assert e['x'] == (2000 + 500) / 120, e
e = PF.ev_fcf('X.T', '2026-12-01', 200.0, inputs=dict(I, awards=1.0), struck='2026-11-02'); assert e['x'] == (2200 + 500) / 120 and (e['shares'], e['awards']) == (10.0, 1.0), e   # staff awards are in the value
assert 'no staff awards' in PF.ev_fcf('X.T', '2026-12-01', 200.0, inputs={k: v for k, v in I.items() if k != 'awards'}, struck='2026-11-02')['note'] and 'note' not in e
assert PF.ev_fcf('X.T', '2026-12-01', 200.0, inputs=dict(I, fx='EURUSD=X'), struck='2026-11-02', fx=lambda p: 1.25)['x'] == (1600 + 500) / 120
assert 'error' in PF.ev_fcf('X.T', '2026-12-01', 200.0, inputs=dict(I, fcf=-5.0), struck='2026-11-02')
F = lambda v, end='2026-09-30', start=None, form='10-Q': dict(dict(val=v, end=end, form=form, filed='2026-11-01', accn='a'), **({'start': start} if start else {}))
wa = lambda n, **k: {'units': {'shares': [dict(dict(val=v, start=a, end=b, filed='2026-11-01', accn='a', form='10-Q'), **k) for v, a, b in n]}}
AWF = lambda d, b, **t: {'facts': {'us-gaap': {'WeightedAverageNumberOfDilutedSharesOutstanding': wa(d), 'WeightedAverageNumberOfSharesOutstandingBasic': wa(b), **{k: wa(v) for k, v in t.items()}}}}
Q_, Y_ = ('2026-07-01', '2026-09-30'), ('2026-01-01', '2026-09-30')
f_ = AWF([(112, *Q_), (130, *Y_)], [(100, *Q_), (100, *Y_)], IncrementalCommonSharesAttributableToConversionOfDebtSecurities=[(5, *Q_)])
assert PF.S.awards(f_)['value'] == 7 and PF.S.awards(AWF([(100, *Q_)], [(100, *Q_)]))['value'] == 0 and PF.S.awards({'facts': {}}) is None   # the quarter, not the year to date; converts are in net debt
f_['facts']['dei'] = {'EntityCommonStockSharesOutstanding': {'units': {'shares': [dict(val=100000, end='2026-10-20', filed='2026-11-01', accn='a')]}}}; assert PF.S.awards(f_) is None   # a filer that tags thousands
def filer(**t): return {'facts': {'us-gaap': {k: {'units': {'USD': v}} for k, v in t.items()}}}
Y = lambda v: [F(v, '2025-12-31', '2025-01-01', '10-K')]
B_ = dict(StockholdersEquity=[F(900)], CashAndCashEquivalentsAtCarryingValue=[F(100)], LongTermDebtNoncurrent=[F(400)], LongTermDebtCurrent=[F(50)], MinorityInterest=[F(7)])
e = PF.ev_inputs(filer(**B_, InterestExpense=Y(30), InvestmentIncomeInterest=Y(10))); assert (e['net_debt'], e['claims'], e['net_interest'], e['flags']) == (350, 7, 20 * (1 - 0.21), []), e
e = PF.ev_inputs(filer(**B_, InterestExpense=Y(30))); assert e['net_interest'] == 30 * (1 - 0.21) and e['flags'], e   # no interest income filed: none taken, said
assert PF.ev_inputs(filer(**B_))['error'] == 'debt with no interest tag'
nd = {k: v for k, v in B_.items() if 'Debt' not in k}
assert PF.ev_inputs(filer(**nd))['net_debt'] == -100                                            # evidence of no debt: 0
assert 'error' in PF.ev_inputs(dict(filer(**nd), partial=True))                                 # only some tags were read: not evidence of no debt
# a typed figure stands on its own balance date; a newer filing's own tag replaces it, and a newer filing without the tag says so
O_ = dict(debt=0, interest_expense=0, interest_income=100, as_of='2026-09-30')
e = PF.ev_inputs(filer(**B_), O_); assert (e['net_debt'], e['net_interest'], e['flags']) == (-100, -79.0, []), e
O_['as_of'] = '2026-06-30'; e = PF.ev_inputs(filer(**B_), O_); assert e['net_debt'] == 350 and any('interest_income: typed figure of 2026-06-30 held' in f for f in e['flags']), e
# the round's own row moves with every later filing: net debt 350 -> 650, shares 100 -> 110
def cfs(new): 
    q = filer(**{k: v + ([F(v[0]['val'] + (300 if k == 'LongTermDebtNoncurrent' else 0), '2026-12-31')] if new else []) for k, v in B_.items()}, InterestExpense=Y(30))
    q['facts']['dei'] = {'EntityCommonStockSharesOutstanding': {'units': {'shares': [F(100)] + ([dict(F(110, '2026-12-31'), filed='2027-01-20')] if new else [])}}}
    for t_ in q['facts']['us-gaap'].values():
        for e_ in t_['units']['USD']:
            if e_['end'] == '2026-12-31': e_['filed'] = '2027-01-20'
    return q
S0 = (PF.S.companyfacts, PF.S.cik_of, PF.ntm_fcf); PF.S.companyfacts = lambda c: cfs(True); PF.S.cik_of = lambda s: (s, 1, s)
NF = {}; PF.ntm_fcf = lambda s, D: dict(fcf=NF.get(D, 100.0))
RW = dict(fcf=100.0, awards=1.0, shares=10.0, net_debt=0.0, net_interest=0.0, as_of='2026-09-30')
a_, b_ = PF.ev_fcf('US', '2027-01-10', 50.0, inputs=RW, struck='2026-11-02'), PF.ev_fcf('US', '2027-01-25', 50.0, inputs=RW, struck='2026-11-02')
assert (a_['net_debt'], a_['shares']) == (0.0, 10.0) and same.float_eq(b_['shares'], 11.0) and same.float_eq(b_['awards'], 1.1) and b_['net_debt'] == 300 / 1e6, (a_, b_)
NF['2027-01-25'] = -5.0; assert PF.ev_fcf('US', '2027-01-25', 50.0, inputs=RW, struck='2026-11-02').get('nonpositive')
PF.S.companyfacts, PF.S.cik_of, PF.ntm_fcf = S0
# a filer whose cover counts shares by class, or whose capex has no tag: the typed figure fills it, a filed one of that date or later wins, an old one says so
S1 = (PF.S.companyfacts, PF.S.cik_of, PF.ntm_fcf, PF.consensus_rev); PF.S.cik_of = lambda s: (s, 1, s); NOSH = filer(**B_, InterestExpense=Y(0)); PF.S.companyfacts = lambda c: NOSH
PF.ntm_fcf = lambda s, D: dict(error='no filed FCF margin'); PF.consensus_rev = lambda s, D: dict(rev=1000.0)
TY = dict(shares=100, awards=0, margin=0.2, as_of='2026-09-30'); us = lambda **k: PF.ev_fcf('US', '2026-12-22', 50.0, inputs=k)
e = us(**TY); assert same.float_eq(e['x'], (5000 + 350 + 7) / 200) and 'note' not in e, e
assert us(**dict(TY, pref_shares=10))['x'] == (5500 + 350 + 7) / 200                                       # preferred that ranks as common: in the value
assert us(margin=0.2, as_of='2026-09-30')['error'] == 'no filed share count' and us(shares=100, as_of='2026-09-30')['error'] == 'no filed FCF margin'
e = us(**dict(TY, as_of='2026-06-30')); assert 'FCF margin, share count, staff awards: typed figure of 2026-06-30 held' in e['note'], e
for as_of, said in (('2026-06-30', True), ('2026-09-30', False)):                                     # and the nightly's own leg report says it, every night
    r = mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/FCF', mode='peers', x='evfcf', peers=['P1', 'P2', 'P3'], struck='2026-11-02', inputs={t: dict(TY, as_of=as_of) for t in ('P1', 'P2', 'P3')})], {'horizon_multiples': [{'metric': 'EV/FCF', 'value': 20.0}]})['EV/FCF#0']
    assert r['peers_used'] == ['P1', 'P2', 'P3'] and any('P1: FCF margin, share count, staff awards: typed figure' in f for f in r['flags']) == said, r
PF.ntm_fcf = lambda s, D: dict(error='filed margin: HTTP 500'); assert 'HTTP 500' in us(**TY)['error']  # a failed read is not a missing tag
PF.ntm_fcf = lambda s, D: dict(fcf=100.0); PF.S.companyfacts = lambda c: cfs(False); e = us(**dict(TY, shares=7)); assert (e['shares'], e['fcf']) == (100, 100.0), e  # filed count of the same date
assert us(**dict(TY, shares=7, as_of='2026-12-01'))['shares'] == 7                                  # a stale single-figure tag does not beat a later cover
PF.S.companyfacts, PF.S.cik_of, PF.ntm_fcf, PF.consensus_rev = S1
# a peer with no multiple (a loss or negative cash flow) leaves both medians; a failed read tonight is carried on price; neither stops the leg
EV = {('P1', '2026-11-02'): 40, ('P2', '2026-11-02'): 12, ('P3', '2026-11-02'): 25, ('P1', '2026-12-01'): 44, ('P2', '2026-12-01'): 15, ('P3', '2026-12-01'): 30}
E0 = PF.ev_fcf; PF.ev_fcf = lambda t, D, p, **k: dict(x=EV[(t, D)]) if isinstance(EV[(t, D)], (int, float)) else EV[(t, D)]
ev_ = lambda: mr.remark_set('ZZZ', '2026-12-01', [dict(metric='P/E', mode='peers', x='evfcf', peers=['P1', 'P2', 'P3'], struck='2026-11-02')], {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}]})['P/E#0']
r = ev_(); assert (r['median_struck'], r['median_now']) == (25, 30), r
EV[('P1', '2026-12-01')] = dict(error='NTM FCF not positive', nonpositive=True); r = ev_(); assert (r['median_struck'], r['median_now']) == (18.5, 22.5) and any('P1' in f and 'out of both medians' in f for f in r['flags']), r
EV[('P1', '2026-12-01')] = dict(error='HTTP 500'); r = ev_(); assert (r['median_struck'], r['median_now']) == (25, 30) and any('price-chained' in f for f in r['flags']), r
EV[('P1', '2026-11-02')] = dict(error='debt not in standard tags'); r = ev_(); assert r['median_struck'] == 18.5 and 'error' not in r, r
EV[('P2', '2026-12-01')] = dict(error='x', nonpositive=True); assert 'only 1 of 3 peers' in ev_()['error']
PF.ev_fcf = E0
XR = mr.X; mr.X = lambda t, D, kind, *a, **k: dict(x=20.0, price=20.0, basis='px', flag='no positive EPS') if t == 'P1' else dict(x={'P2': 10.0, 'P3': 14.0}[t], price=1.0, basis='pe')
r = mr.remark_set('ZZZ', '2026-12-01', [dict(metric='P/E', mode='peers', x='pe', peers=['P1', 'P2', 'P3'], struck='2026-11-02')], {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}]})['P/E#0']
assert r['median_struck'] == 12.0 and any('P1' in f and 'out of both medians' in f for f in r['flags']), r  # a loss-making peer on a P/E leg: out, the leg goes on
mr.X = XR
# an EV multiple following a P/E takes the move on the equity part of EV only
me_ = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}, {'metric': 'EV/FCF', 'value': 30.0}]}
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='P/E', mode='own', x='px', own='ZZZ', struck='2026-11-02'), dict(metric='EV/FCF', mode='follow', follow='P/E#0', equity_share=0.8, struck='2026-11-02')], me_)
assert same.same_rounded(30.0 * 1.08, repr(float(me_['horizon_multiples'][1]['value']))), me_
# market anchor on EV/FCF: a multiple multiplies
SER.clear(); SER.update({'2026-11-02': 1 / 20, '2026-12-01': 1 / 22}); mv = {'horizon_multiples': [{'metric': 'EV/FCF', 'value': 13.0}]}
mr.remark_set('ZZZ', '2026-12-01', [dict(metric='EV/FCF', mode='market', x='evfcf', own=None, struck='2026-11-02')], mv, exit_k=0.9)
assert same.same_rounded(13.0 * 1.1 ** 0.1, repr(float(mv['horizon_multiples'][0]['value']))), mv
R = MF.row('A', 1000.0, 1, dict(margin=0.10, ev=dict(net_debt=200.0, claims=0.0, net_interest=8.0, unit='USD')), C, '2026-12-04'); assert R['ev_fcf'] == round(1200 / 20, 4), R
R = MF.row('A', 1000.0, 1, dict(margin=0.10, ev=dict(error='debt not in standard tags')), C, '2026-12-04'); assert R['valid'] and 'ev_fcf' not in R and R['ev_why'], R
# the live spec: no leg takes a median across units
for sym_, legs_ in json.load(open(mr.SPEC))['names'].items():
    for l_ in legs_:
        if len(l_.get('peers') or []) > 1 and l_['mode'] in ('k_rule', 'peers'):
            assert l_.get('level0') or l_['x'].split('@')[0] in mr.TRUE_UNIT, (sym_, l_)
            assert set(l_.get('level0') or l_['peers']) <= set(l_['peers']), (sym_, l_)
# his own k for one company's leg outranks the k for all names while it is his latest answer covering the leg (2026-12-23, SNOW EV/sales)
GK = dict(exit_k=0.9, exit_k_set='2026-12-02T05:05Z', market_k=0.9, market_k_set='2026-12-07T03:06Z')
leg_ = lambda **kw: dict(dict(metric='P/E', mode='k_rule', k_booked=0.8, gap_struck=1.5, x='px', own='ZZZ', peers=['P1', 'P2', 'P3'], level0=dict(P1=10, P2=20, P3=30), struck='2026-11-02'), **kw)
pick_ = lambda k, utc='2026-12-03T15:21Z': dict(pick=dict(card='c1', label='x', utc=utc, k=k))
px[('P2', '2026-12-01')] = 20
def marked_(leg, booked=20.0, spec=GK):
    m_ = {'horizon_multiples': [{'metric': 'P/E', 'value': booked}]}; mr.remark_set('ZZZ', '2026-12-01', mr.with_k(spec, [leg]), m_, exit_k=0.9); return m_['horizon_multiples'][0]
h = marked_(leg_(**pick_(0.8))); assert same.same_rounded(20 * 1.1 ** 0.8, repr(float(h['value']))) and h['remark']['k'] == 0.8 and h['remark']['k_card'] == 'c1', h   # kept, no carry
h = marked_(leg_()); assert same.same_rounded(20 * 1.5 ** 0.1 * 1.1 ** 0.9, repr(float(h['value']))) and 'k_card' not in h['remark'], h                                      # no pick: the old default still moves to 0.9
h = marked_(leg_(**pick_(0.8, '2026-12-01T00:00Z'))); assert h['remark']['k'] == 0.9, h                                                                                    # a later card for all names covers it
assert marked_(leg_(**pick_(0.8)), spec=dict(GK, exit_k=0.95, exit_k_set='2026-12-20T00:00Z'))['remark']['k'] == 0.95
assert [l['k'] for l in mr.with_k(GK, [dict(metric='P/E', mode='market'), dict(metric='P/E', mode='market', **pick_(0.8, '2026-12-08T00:00Z')), dict(metric='P/E', mode='market', **pick_(0.8))])] == [0.9, 0.8, 0.9]
assert mr.with_k(GK, [dict(metric='P/E', mode='own')]) == [dict(metric='P/E', mode='own')]
bp_ = lambda l, lab, k, c='c2', u='2026-12-05T00:00Z': (mr.book_pick(GK, 'ZZZ', l, lab, k, c, u), l)[1]
l_ = bp_(leg_(**pick_(0.8)), 'k = 0.9: 13.18x', 0.9); assert marked_(l_)['remark']['k'] == 0.9 and l_['k_booked'] == 0.9                              # back to 0.9: no older k left on it
l_ = bp_(leg_(k_booked=0.9), 'k = 0.7: 9.1x', 0.7); assert marked_(l_)['remark']['k'] == 0.7 and l_['k_booked'] == 0.7
for l0_ in (leg_(), leg_(**pick_(0.8))): assert bp_(copy.deepcopy(l0_), 'Astera out of the peers: 10.4x', None) == l0_ == bp_(copy.deepcopy(l0_), '11.0x', None)  # not about k: carry and his pick stay
for lab_, k_, gap_ in (('k = 0.8: 11.94x', None, 1.5), ('shrink faster: 11.94x', 0.8, 1.5), ('k = 0.8: 11.94x', 0.7, 1.5), ('k-rule 13.18x', None, 1.5), ('k = 0.8: 11.94x', 0.8, None)):
    try: bp_(leg_(gap_struck=gap_), lab_, k_); raise SystemExit(f'not refused: {lab_} {k_}')
    except ValueError: pass
assert [mr.stated_k(x) for x in ('k = 0.8: 11.94x', 'k 0.9', 'k 1.0 (own multiple)', 'Booked: default rule 16.83x', 'k-rule 13.18x (booked)', '11.0x haircut', 'k 1.2x', 'Market median, k 0.9')] == [0.8, 0.9, 1.0, None, None, None, None, 0.9]
def said(*rs): return dict(judgment_calls_for_kilian=[dict(item=i, decided=dict(by=b, chose=c, utc=u)) for i, b, c, u in rs])
S08 = ('horizon_multiples[P/E]', 'Kilian', 'k = 0.8: 11.94x', '2026-12-03T15:21Z'); sp_ = lambda leg: dict(GK, names={'ZZZ': [leg]})
assert len(mr.pick_problems(said(S08), 'ZZZ', sp_(leg_()))) == 1 and mr.pick_problems(said(S08), 'ZZZ', sp_(leg_(**pick_(0.8)))) == []                                     # his k not on the leg: named
after_ = lambda lab: said(S08, ('horizon_multiples[P/E].value', 'Kilian (card tap)', lab, '2026-12-09T00:00Z'))
assert len(mr.pick_problems(after_('k = 0.9: 13.2x'), 'ZZZ', sp_(leg_(**pick_(0.8))))) == 1 and mr.pick_problems(after_('11.0x'), 'ZZZ', sp_(leg_(**pick_(0.8)))) == []  # a newer answer on k; one about something else
for r_ in (('horizon_multiples[P/E]', 'thread under Kilian', 'k = 0.8', '2026-12-09T00:00Z'), ('horizon_multiples[EV/sales]', 'Kilian', 'k = 0.8', '2026-12-09T00:00Z'), ('horizon_multiples[P/E].weight', 'Kilian', 'k = 0.8', '2026-12-09T00:00Z'), ('Horizon P/E (NTM GAAP)', 'Kilian card tap', 'Booked: default rule 16.83x', '2026-11-18T15:58Z')):
    assert mr.pick_problems(said(r_), 'ZZZ', sp_(leg_())) == [], r_
import decision_proof as dp_  # before a card is posted, an option writing a multiple with a k says what it decides about k
D_ = {'model': {'reconciled_inputs': {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}, {'metric': 'EV/sales', 'value': 12.0}]}}}
SB = dict(GK, names={'ZZZ': [leg_(k_booked=0.9), leg_(metric='EV/sales', k_booked=0.9)]}); A_ = dict(patch=[dict(path='horizon_multiples[metric=EV/sales].value', value=11.0)])
assert mr.k_legs(SB, D_, 'ZZZ', A_) == [SB['names']['ZZZ'][1]] and mr.k_legs(SB, D_, 'ZZZ', dict(patch=[dict(path='horizon_multiples[metric=EV/sales].weight', value=0.5)])) == []
keep_ = mr.SPEC; import tempfile; mr.SPEC = tempfile.mkstemp()[1]; json.dump(SB, open(mr.SPEC, 'w'))
C_ = lambda **k: dict(D_, judgment_alternatives=[dict(item='i', alternatives=[dict(A_, aid='a1', **k)])]); c_ = lambda lab: dict(item='i', options=[dict(label=lab, alt='a1')])
assert [bool([x for x in dp_.builds(C_(**k), 'ZZZ', c_(lab))[1] if 'k' in x and 'writes ZZZ EV/sales' in x]) for lab, k in (('11.0x', {}), ('k = 0.8: 11.0x', dict(k=0.8)), ('11.0x', dict(k=0.8)), ('k = 0.8: 11.0x', {}))] == [False, False, True, True]
mr.SPEC = keep_
# what a card prints for an option == what its pick books == what that night's re-mark gives (2026-12-23)
import pick_write as pw_
FB = dict(segment='Apps', mode='follow', follow='P/E#0', struck='2026-11-02'); FE = dict(metric='EV/FCF', mode='follow', follow='P/E#0', equity_share=0.9, struck='2026-11-02')
FC = [dict(target='Loss add-back', fixed=0.0, terms=[dict(leg='Apps', coef=2.0)])]
pw_._record = lambda *a: None
for leg0, k_, lab_ in ((leg_(), None, '11.0x'), (leg_(), 0.8, 'k = 0.8: 11.0x'), (leg_(k_booked=0.9), 0.7, 'k = 0.7: 11.0x'), (leg_(**pick_(0.8)), 0.9, 'k = 0.9: 11.0x'), (leg_(**pick_(0.8)), None, 'peers: 11.0x')):
    mi_ = {'horizon_multiples': [{'metric': 'P/E', 'value': 20.0}, {'metric': 'EV/FCF', 'value': 25.0}], 'segments': [{'name': 'Apps', 'multiple': 15.0}], 'adjustments': [{'name': 'Loss add-back', 'value': 30.0}]}
    S_k = dict(GK, names={'ZZZ': [leg0, FB, FE]}, coupled={'ZZZ': FC}); night_ = lambda mi, l: mr.remark_set('ZZZ', '2026-12-01', mr.with_k(GK, [l, FB, FE]), mi, exit_k=0.9, coupled=FC)
    live_ = lambda mi: [mi['horizon_multiples'][0]['value'], mi['horizon_multiples'][1]['value'], mi['segments'][0]['multiple'], mi['adjustments'][0]['value']]
    night_(mi_, leg0); was_ = live_(mi_); al_ = dict(aid='a1', patch=[dict(path='horizon_multiples[0].value', value=11.0, struck_value=11.0, struck_on=20.0)], **({'k': k_} if k_ else {}))
    d_ = dict(model=dict(reconciled_inputs=mi_), judgment_alternatives=[dict(item='i', alternatives=[al_])]); mr.follow_alts(d_, 'ZZZ', S_k); assert mr.alt_problems(d_, 'ZZZ', S_k) == []
    b_ = copy.deepcopy(d_); pw_.place(b_, 'U', 'ZZZ', al_, S_k); card_ = live_(b_['model']['reconciled_inputs']); assert card_[0] == al_['patch'][0]['value'] and (card_[1:] == was_[1:]) == (k_ is None), (lab_, card_, was_)
    night_(b_['model']['reconciled_inputs'], bp_(copy.deepcopy(leg0), lab_, k_)); assert card_ == live_(b_['model']['reconciled_inputs']), (lab_, card_, live_(b_['model']['reconciled_inputs']))
_o = dict(a=1, now=dict(p=1, x=2), l=[dict(u=1, v=2)]); _n = mr.as_before(dict(l=[dict(v=3, u=4), dict(z=1)], new=5, now=dict(x=6, p=7), a=8), _o)
assert _n == dict(l=[dict(v=3, u=4), dict(z=1)], new=5, now=dict(x=6, p=7), a=8) and list(_n) == ['a', 'now', 'l', 'new'] and list(_n['now']) == ['p', 'x'] and list(_n['l'][0]) == ['u', 'v'] and mr.as_before(_o, None) == _o  # the saved order stays, whatever order the code builds
print('test_multiple_remark: ok')

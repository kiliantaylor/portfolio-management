"""Synthetic checks for forecast_lint.py guide_anchor past-beat anchors (no network, nothing written). Run: python3 test_forecast_lint.py
Track records store actual_vs_mid_pct / median_vs_mid_pct in percent in most sets (AMAT 1.49 = +1.49%) but as fractions in some
(MOD, SPCX, VST 0.019); before 2026-11-09 the lint read percent as a fraction, so 'midpoint x (1 + past beat)' never fired."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forecast_lint as fl

ok = 0
def check(cond, msg):
    global ok
    if not cond: sys.exit(f'FAIL: {msg}')
    ok += 1


def ri(our, per, med=None, lo=9750.0, hi=10750.0, fy='Q4 FY2026', rag=None):
    tr = dict(periods=per)
    if med is not None: tr['median_vs_mid_pct'] = med
    return dict(guidance_check=[dict(metric='revenue', fy=fy, guide_low=lo, guide_high=hi, our_value=our, record_adjusted_guide=rag, track_record=tr)])


def P(period, lo, hi, actual, b): return dict(period=period, first_guide_low=lo, first_guide_high=hi, actual=actual, actual_vs_mid_pct=b)

MID = 10250.0
# percent units, read off the periods (6,800 vs 6,700 mid = +1.49%)
pct = [P('Q4 FY2025', 6200, 7200, 6800, 1.49), P('Q1 FY2026', 6350, 7350, 7012, 2.36), P('Q2 FY2026', 6600, 7600, 7300, 2.82)]
check(fl._pct_unit(dict(periods=pct)) == 'pct', 'percent units read from periods')
h = fl.guide_anchor(ri(round(MID * 1.0236, 1), pct))
check(len(h) == 1 and 'Q1 FY2026 beat +2.36%' in h[0]['why'], f'mid x (1 + 2.36%) fires: {h}')
spread = [P('Q1 FY2026', 6350, 7350, 6917, 1.0), P('Q2 FY2026', 6600, 7600, 7455, 5.0)]
h = fl.guide_anchor(ri(round(MID * 1.03, 1), spread))
check(len(h) == 1 and 'mean beat' in h[0]['why'], f'mid x (1 + mean beat) fires: {h}')
h = fl.guide_anchor(ri(round(MID * 1.034, 1), pct, med=3.4))
check(len(h) == 1 and 'median beat +3.40%' in h[0]['why'], f'mid x (1 + median 3.4%) fires: {h}')
check(fl.guide_anchor(ri(MID * 1.05, pct, med=3.4)) == [], 'a value away from every anchor passes')
check(fl.guide_anchor(ri(MID * 3.36, pct)) == [], 'percent is not read as a fraction (mid x 3.36 no longer an anchor)')

# fraction units, read off the periods (MOD style)
frac = [P('FY2025', 370, 380, 392.1, round(392.1 / 375 - 1, 4)), P('FY2026', 430, 440, 471.0, round(471 / 435 - 1, 4))]
check(fl._pct_unit(dict(periods=frac)) == 'frac', 'fraction units read from periods')
h = fl.guide_anchor(ri(MID * (1 + frac[1]['actual_vs_mid_pct']), frac))
check(len(h) == 1 and 'FY2026 beat +8.28%' in h[0]['why'], f'fraction beat fires: {h}')
check(fl.guide_anchor(ri(MID * (1 + frac[1]['actual_vs_mid_pct'] / 100) * 1.004, frac)) == [], 'fraction not read as percent')

# no derivable period: >1 in size is percent; small values are unclear, so both readings are checked (VST 8,100 x 1.019 case)
bare = [dict(period='FY2025', actual_vs_mid_pct=4.2)]
check(fl._pct_unit(dict(periods=bare)) == 'pct', 'size > 1 with no derivable period = percent')
check(len(fl.guide_anchor(ri(MID * 1.042, bare))) == 1, 'bare percent fires')
vst = [dict(period='FY2025', actual_vs_mid_pct=0.019)]
check(fl._pct_unit(dict(periods=vst)) is None, 'small bare value is unclear')
h = fl.guide_anchor(ri(8100 * 1.019, vst, lo=7600, hi=8600, fy='FY2027'))
check(len(h) == 1 and 'if fraction' in h[0]['why'], f'VST guide x 1.019 fires: {h}')
check(len(fl.guide_anchor(ri(8100 * 1.00019, vst, lo=7600, hi=8600, fy='FY2027'))) == 1, 'percent reading also checked (near mid anyway)')

# closed period skipped; midpoint and record-adjusted guide still fire
check(fl.guide_anchor(ri(MID * 1.0236, pct + [P('Q4 FY2026', 9750, 10750, 10500, 2.44)])) == [], 'closed period skipped')
check(len(fl.guide_anchor(ri(MID, pct))) == 1, 'midpoint fires')
check(len(fl.guide_anchor(ri(10401.0, pct, rag=10401.0))) == 1, 'record-adjusted guide fires')
# no significant-digit floor (Kilian 2026-12-21 "GET RID OF THEM"); a copy rounded coarser than units is read at the rounding
# habit the guide's own figures share (design review 2026-12-21: same.is_copy), so the tens-rounded record-adjusted guide fires
check(len(fl.guide_anchor(ri(10400.0, pct, rag=10401.0))) == 1, 'a tens rounding of the record-adjusted guide fires (guides written in tens)')
# --- 2026-11-17 carry-forward (Kilian: "project economic reality, not just blindly project forward past data") ---
def drv(der, q=None, A=None):
    R = dict(drivers=[dict(id='capex', basis='estimate', derivation=der, **({'quarters': q} if q else {}))])
    if q: R['quarters'] = dict(labels=[f'Q{i % 4 + 1} FY{2025 + i // 4}' for i in range(len(q))], actual=A)
    return R
rules = lambda R: [f['rule'] for f in fl.lint(R)]
check('carry-forward' in rules(drv('Q4 FY2026 = Q3 $77.3B x 1.013, the lowest Q4/Q3 ratio of 2022-2025 (XBRL) = $78.3B.')), 'AMZN Q4/Q3 ratio fires')
check('carry-forward' in rules(drv('Q4 AWS EBITDA margin held at Q3\'s 58.72%.')), 'held at Q3 fires')
check('carry-forward' in rules(drv('FY2029: FY2028 quarters x 1.035: the FY2028 rate held.')), 'the FY2028 rate held fires')
check('carry-forward' in rules(drv('Q4 FY26 5,216.8 = Q4 FY25 4,764.2 x 1.095 (9M pace +9.5% y/y).')), 'past quarter x the 9M pace fires')
check(rules(drv('Q4 FY26 = Q4 FY25 4,764 x 1.06: 18 new chiller lines at 40 units a quarter (slide 7, src 76).')) == [], 'past quarter x a driver-built rate passes')
check(rules(drv('Q4 capex was $78.3B on a Q4/Q3 ratio; now built from the commitments table (src 4).')) == [], 'superseded wording skipped')
check(rules(drv("CFO: 'a higher than average step up in our Q1 operating expenses' (src 110).")) == [], 'a quoted step-up is evidence, not our method')
check(rules(drv('Q1-Q4 split by the FY2023-FY2025 mean quarter shares so the year\'s total is the driver build.')) == [], 'multi-year quarter split passes (rule 8)')
check(rules(drv('Built from backlog conversion (src 3). | BEFORE: Q4 = Q3 x 1.05, the average Q4/Q3 ratio.')) == [], 'history after BEFORE: skipped')
R = dict(drivers=[], driver_build=dict(quarters=dict(constants_note=dict(capex_q=dict(derivation='Q4 = Q3 x the mean Q4/Q3 ratio 1.02 of FY23-25.')))))
check('carry-forward' in rules(R), 'driver_build constants_note is checked')
# numbers: flat at last actual, next quarter = last actual x a past same-quarter q/q
check('carry-num' in rules(drv('Built from contracts (src 1).', [1, 2, 3, 4, 5, 6, 6, 6, 6, 6], 6)), 'last actual held flat fires')
q = [100, 110, 120, 150, 130, 140, 150]; q += [q[-1] * 150 / 120, 200, 210, 220]
check('carry-num' in rules(drv('Built from contracts (src 1).', q, 7)), 'next quarter at the past Q4/Q3 ratio fires')
check('carry-num' not in rules(drv('Built from contracts (src 1).', [100, 110, 120, 150, 130, 140, 150, 171, 164, 170, 180, 190], 7)), 'a driver-built next quarter passes')
# 160 there is 130 x the last actual y/y 1.25 = 162.5 at its own rounding, tens: a repeat (Kilian 2026-12-21 "just keep same rounding")
check('carry-num' in rules(drv('Built from contracts (src 1).', [100, 110, 120, 150, 130, 140, 150, 171, 160, 170, 180, 190], 7)), 'a past ratio written in tens fires')
# shares.path on the buyback schedule (Kilian 2026-12-14): same function as the build, exact equality
import share_schedule as _ss
def _sched(edit=None):
    ends = ['2025-03-31', '2025-06-30', '2025-09-30', '2025-12-31', '2026-03-31', '2026-06-30', '2026-09-30', '2026-12-31']
    R = dict(shares=dict(diluted_now=1000.0, as_of='2026-07-01', path='sh', buyback=dict(ref_price=20.0, issuance_per_year=10.0,
             retired=[{'from': '2026-07-01', 'to': '2026-12-31', 'shares': 50.0}])),
             quarters=dict(labels=[f'Q{i % 4 + 1} FY{2025 + i // 4}' for i in range(8)], ends=ends, actual=6))
    q = [1100.0, 1080.0, 1060.0, 1040.0, 1030.0, 1020.0] + _ss.path_quarters(R)[6:]
    R['drivers'] = [dict(id='sh', basis='estimate', derivation='Buyback schedule.', agg='mean', quarters=q)]
    if edit: edit(R)
    return R
check(_ss.is_path(_sched(), 'sh') and 'carry-num' not in rules(_sched()), 'a path computed by share_schedule passes')
def _off(R): R['drivers'][0]['quarters'][7] += 1e-9
check(not _ss.is_path(_sched(_off), 'sh'), 'a path off the schedule by any amount is not the schedule')
def _flat(R): R['drivers'][0]['quarters'][6:] = [1020.0, 1020.0]
check('carry-num' in rules(_sched(_flat)), 'a held-flat typed path still fires carry-num')
def _noiss(R): R['shares']['buyback'].pop('issuance_per_year')
check(not _ss.is_path(_sched(_noiss), 'sh'), 'no issuance_per_year: not the schedule')

# --- guide use as a last resort, flagged (Kilian 2026-11-17) ---
GU = dict(kind='guide', why_nothing_better='The company gives no segment or customer split of this line and no outside forecast covers it: '
          'the only forward information for the quarter is the company guide itself, so a driver build would be invented.',
          tried=[dict(build='customer capex budgets for the quarter', why_not='no customer discloses spend on this product line by quarter')],
          source='src 4')
g = ri(MID, pct); g['guidance_check'][0]['guide_use'] = GU
check(fl.lint(g) == [] and [x['rule'] for x in fl.guide_uses(g)] == ['guide-use'], 'declared guide use is a flag, not a failure')
g['guidance_check'][0]['guide_use'] = dict(GU, kind='guide_x_beat')
check([x['rule'] for x in fl.lint(g)] == ['guide-use-unexplained'], 'kind must match what the value sits on')
g['guidance_check'][0]['guide_use'] = dict(GU, why_nothing_better=' ')
check([x['rule'] for x in fl.lint(g)] == ['guide-use-unexplained'], 'empty explanation fails')
g['guidance_check'][0]['guide_use'] = dict(GU, why_nothing_better='no segment data')
check([x['rule'] for x in fl.guide_uses(g)] == ['guide-use'], 'a short explanation passes: no minimum length (Kilian 2026-12-21)')
g['guidance_check'][0]['guide_use'] = dict(GU, tried=[])
check([x['rule'] for x in fl.lint(g)] == ['guide-use-unexplained'], 'no tried alternative fails')
check(rules(drv('Q4 capex = $220B guide - 9M $175.67B = $44.33B.')) == ['guide-residual'], 'guide less 9M is a guide use')
R = drv('Q4 capex = $220B guide - 9M $175.67B = $44.33B.'); R['drivers'][0]['guide_use'] = GU
check(fl.lint(R) == [] and len(fl.guide_uses(R)) == 1, 'declared guide residual is a flag')
check(rules(drv('Building Systems H2 855 sits at the top of its 1.58-1.65B guide less H1 792.9.')) == [], 'a cross-check against the guide passes')

# Kilian 2026-12-10 (APP ad_rev): quarters spread on a seasonal pattern to a decided card's annual total pass, nothing else does
G = ("GAMING from Q4 FY2026 1,959.7: each quarter's q/q growth as a multiple of its year's mean, averaged over FY2023-FY2025 revenue "
     "(Q1 / Q2 / Q3 / Q4 = 1.10 / 0.60 / 1.15 / 1.16; src 64), one mean rate a year solved to the total.")
C = ("CONSUMER from Q4 FY2026 467.0: U.S. e-commerce seasonal factors (Census NSA, detrended q/q, 2022-2025, src 56: "
     "Q1 / Q2 / Q3 / Q4 = 0.81 / 1.05 / 1.00 / 1.18) times one trend rate a year solved to the total.")
def qd(text, did='ad_rev'): return dict(drivers=[dict(id=did, basis='estimate', derivation='Built from the two engines (src 3).', quarter_derivation=text)])
def card(item='ad_rev', status='decided', by='Kilian', cid='cmsg_X'):
    return dict(judgment_calls_for_kilian=[dict(item=item, status=status, decided=dict(by=by, card=cid, option='Gaming at the 20% floor'))])
PK = fl.decided_items(card())
check(PK == {'ad_rev'}, 'decided card read')
check(fl.decided_items(card(status='open')) == set() and fl.decided_items(card(cid='')) == set() and fl.decided_items(card(by='supervisor')) == set(),
      'open, unposted or non-Kilian cards are not picks')
check(sorted(x['rule'] for x in fl.lint(qd(G + ' ' + C))) == ['back-solve', 'back-solve', 'carry-forward'], 'without a pick the spread fails as before')
check(fl.lint(qd(G + ' ' + C), PK) == [], 'spread to a decided pick passes')
check([x['rule'] for x in fl.wording(qd(G + ' ' + C), PK)] == ['pick-spread', 'pick-spread'], 'each accepted spread is a flag')
check(fl.guide_uses(qd(G)) == [], 'a pick-spread is not listed as a guide use')
check(fl.lint(qd(G, did='other_rev'), PK) != [], 'a pick on another driver does not cover this one')
R = qd(G); R['drivers'][0]['derivation'] = G; R['drivers'][0]['quarter_derivation'] = 'Two engines.'
check([x['rule'] for x in fl.lint(R, PK)] == ['back-solve'], 'only the quarter_derivation is covered, not the year derivation')
for bad, what in ((G.replace('solved to the total', 'solved to the guide midpoint'), 'the guide'),
                  (G.replace('solved to the total', 'solved to the total, consensus $12.9B'), 'consensus'),
                  (G.replace('solved to the total', 'solved to the prior round total'), 'an old value'),
                  (G.replace('one mean rate a year solved to the total', 'Q4 is the plug, one mean rate a year solved to the total'), 'a plug'),
                  (G.replace('one mean rate a year solved to the total', 'one mean rate a year solved to the total, Q4 set to hit it'), 'to hit'),
                  (G.replace('one mean rate a year solved to the total', 'Q1 held at Q4 FY2026 level, the rest solved to the total'), 'a held level'),
                  ('Q4 FY2027 = FY27 total less Q1-Q3, solved to the total.', 'a year less its reported quarters'),
                  (G.replace('one mean rate a year solved to the total', 'one mean rate a year, the rate that reaches the FY2031 figure'), 'a later-year figure')):
    check(fl.lint(qd(bad), PK) != [], f'spread to {what} still fails')
print(f'ok {ok} checks')

# 2026-12-14 (Kilian, CRDO exempt share): the forecast check runs at save. Fit detection, round naming, commit refusals.
CRDO_FIT = """U = '2026-12-11'; SYM = 'CRDO'
pts = [(0, 0.815), (1, 0.786), (4, 0.639), (5, 0.49)]
mx = sum(k for k, _ in pts) / 4; my = sum(math.log(v) for _, v in pts) / 4
b = sum((k - mx) * (math.log(v) - my) for k, v in pts) / sum((k - mx) ** 2 for k, _ in pts); a = my - b * mx
s = {k: math.exp(a + b * k) for k in range(6, 16)}
"""
check(set(fl.fit_hits(CRDO_FIT)) == {'log-linear fit', 'hand-rolled regression'}, f'CRDO 12-11 exponential fit is found: {fl.fit_hits(CRDO_FIT)}')
check(fl.fit_hits('c = np.polyfit(x, y, 1)') == ['polyfit'], 'np.polyfit is found')
check(fl.fit_hits('from scipy.optimize import curve_fit') == ['curve_fit'], 'curve_fit is found')
check(fl.fit_hits('beta = np.linalg.lstsq(A, y)[0]') == ['least squares'], 'lstsq is found')
check(fl.fit_hits('v = math.log(x)\nprint(v)') == [], 'a log alone is no fit')
check(fl.fit_hits('r = math.log(1 + y)\npv = cf * math.exp(-r * t)') == [], 'discounting is no fit')
check(fl.fit_hits('b = np.log(v)\np = np.exp(a + b * k)') == ['log-linear fit'], 'a fitted path still is')
check(fl.fit_hits('S["x"] = 0.42  # src 3\nlog("done")') == [], 'a plain build is no fit')
check(fl.script_rounds('valuation/driver_models/CRDO/hs_1214/build.py', CRDO_FIT) == {('2026-12-11', 'CRDO')}, 'U/SYM assignments name the round')
check(fl.script_rounds('valuation/runs/2026-12-11/CRDO/fixes/f.py', '') == {('2026-12-11', 'CRDO')}, 'a runs/ path names the round')
check(fl.script_rounds('valuation/driver_models/CRDO/x/b.py', "U = '2026-12-11'") == {('2026-12-11', 'CRDO')}, 'driver_models path gives the name')

BAD = [dict(rule='trend-only', where='drivers.hs_exempt Q3 FY2027', why='fit to past shares', key='trend-only|hs_exempt')]
fail = lambda D, s: BAD if (D, s) == ('2026-12-11', 'CRDO') else []
SUP = 'valuation/runs/2026-12-11/CRDO/supervisor.json'
P = fl.commit_problems([('M', SUP)], read=lambda p: '', fail=fail)
check(len(P) == 1 and 'trend-only' in P[0] and 'RULES 7' in P[0], f'saving a round with a forecast failure is refused: {P}')
check(fl.commit_problems([('M', 'valuation/runs/2026-12-11/NVDA/supervisor.json')], read=lambda p: '', fail=fail) == [], 'a clean round saves')
check(fl.commit_problems([('D', SUP)], read=lambda p: '', fail=fail) == [], 'a delete is judged by RULES 34, not here')
FX = 'valuation/driver_models/CRDO/hs_1214/build.py'
P = fl.commit_problems([('A', FX)], read=lambda p: CRDO_FIT, added=lambda p: CRDO_FIT, fail=fail)
check(len(P) == 1 and 'fits a path' in P[0], f'a fit script for a failing round is refused even without its supervisor.json: {P}')
check(fl.commit_problems([('A', FX)], read=lambda p: CRDO_FIT, added=lambda p: CRDO_FIT, fail=lambda D, s: []) == [], 'a fit on a clean round passes')
check(fl.commit_problems([('M', FX)], read=lambda p: CRDO_FIT, added=lambda p: 'print(1)', fail=fail) == [], 'only added fit lines count')
P = fl.commit_problems([('A', 'valuation/driver_models/CRDO/x/f.py')], read=lambda p: 'c = np.polyfit(x, y, 1)', fail=fail)
check(len(P) == 1 and 'names no round' in P[0], f'a fit script that names no round is refused: {P}')
check(fl.commit_problems([('A', 'valuation/audit/x/analyze_fit.py')], read=lambda p: 'np.polyfit(x, y, 1)', fail=fail) == [], 'studies are not fix scripts')
def boom(D, s): raise ValueError('bad set')
P = fl.commit_problems([('M', SUP)], read=lambda p: '', fail=boom)
check(len(P) == 1 and 'could not run' in P[0], 'a check that cannot run refuses (fails closed)')
# a failure already in the committed copy (a rule added after the round's gate) does not block a narrow fix's save; a new one does
OLDJ = '{"model": {"reconciled_inputs": {"drivers": {}}}}'
failk = lambda D, s, sup=None: BAD if sup is None else ([] if sup.get('fresh') else BAD)
check(fl.commit_problems([('M', SUP)], read=lambda p: '', fail=failk, old=lambda p: OLDJ) == [], 'a failure open at HEAD does not block the save')
P = fl.commit_problems([('M', SUP)], read=lambda p: '', fail=failk, old=lambda p: '{"fresh": 1}')
check(len(P) == 1 and 'trend-only' in P[0], f'a failure the save adds is refused: {P}')
P = fl.commit_problems([('A', SUP)], read=lambda p: '', fail=failk, old=lambda p: '')
check(len(P) == 1, 'a new round is judged in full')
P = fl.commit_problems([('M', SUP), ('A', FX)], read=lambda p: CRDO_FIT, added=lambda p: CRDO_FIT, fail=failk, old=lambda p: OLDJ)
check(len(P) == 1 and 'fits a path' in P[0], f'a fit script in the same commit judges the whole round: {P}')
print(f'ok {ok} checks (with save-time checks)')
# KILIAN PICKED STRAIGHT GUIDE (check rebuild, Kilian card 2026-12-20): his own pick replaces why_nothing_better / tried
import tempfile as _tf
_km = _tf.NamedTemporaryFile('w', suffix='.jsonl', delete=False); _km.write('{"id": "cmsg_01KILIANPICKAAAAAAAAAAAAA", "body": "x"}\n'); _km.close()
fl.KILIAN_MESSAGES = _km.name
KP = {'kind': 'guide', 'source': 'https://example.com/guide', 'kilian_picked': {'where': 'https://claude.ai/artifact/PRb9ciAqVF1DK22S4zbrDr', 'quote': 'BKNG marketing + buybacks straight guide'}}
check(fl.guide_use_problems(KP, 'guide') == [], 'a guide Kilian picked in the Key drivers doc passes without why_nothing_better / tried')
check(fl.guide_use_problems(dict(KP, kilian_picked={'where': 'cmsg_01KILIANPICKAAAAAAAAAAAAA', 'quote': 'straight guide please'})) == [], 'a pick on a logged card of his passes')
check(fl.guide_use_problems(dict(KP, kilian_picked={'where': 'cmsg_01NOTKILIANBBBBBBBBBBBBB', 'quote': 'straight guide please'})) != [], 'a message id that is not his is refused')
check(fl.guide_use_problems(dict(KP, kilian_picked={'where': 'he said so', 'quote': 'straight guide please'})) != [], 'a pick with no card id or link is refused')
check(fl.guide_use_problems(dict(KP, kilian_picked={'where': 'cmsg_01KILIANPICKAAAAAAAAAAAAA', 'quote': ''})) != [], 'a pick without his words is refused')
check(fl.guide_use_problems(dict(KP, source='no guide: Booking gives no marketing or buyback figure')) == [], 'no guide figure: said so in source')
check(fl.guide_use_problems(dict(KP, source='')) != [], 'no source and no "no guide:" reason is refused')
check(fl.guide_use_problems({'kind': 'guide', 'source': 'src 1'}) != [], 'without kilian_picked the full declaration is still needed')
print(f'ok {ok} checks (with Kilian-picked guide)')
# every declared guide use is listed, also a Kilian-picked one no value check hit (BKNG mkt / sh, 12-20)
RIg = {'drivers': [{'id': 'mkt', 'guide_use': KP}, {'id': 'rn'}], 'guidance_check': []}
G = fl.guide_uses(RIg)
check(any(g['where'].startswith('driver mkt') for g in G) and not any('rn' in g['where'] for g in G), f'a driver guide_use is listed: {G}')
check('Kilian picked it' in fl._gu_why(G[0]['decl']) and 'straight guide' in fl._gu_why(G[0]['decl']), 'the list shows his pick and words')
RIc = {'drivers': [], 'driver_build': {'constants_note': {'sh_rate': {'guide_use': KP}}}}
check([g['where'] for g in fl.guide_uses(RIc)] == ['driver_build constant sh_rate '], 'a constant guide_use is listed')
check(fl.guide_uses({'drivers': [{'id': 'x'}]}) == [], 'no declaration, nothing listed')

# ---- 2026-12-22: the save knows an old finding by its whole sentence, not by its position
import json as _js
_d = _tf.mkdtemp(); _rd = f'{_d}/valuation/runs/2026-12-02/SNW'; os.makedirs(_rd); _k = fl.RUNS, fl.HERE; fl.RUNS, fl.HERE = f'{_d}/valuation/runs', f'{_d}/valuation'
_b1, _b2 = 'Revenue is back-solved to the FY2027 guide.', 'Volume is back-solved to the FY2027 guide.'
_S = lambda *s: _js.dumps(dict(model=dict(reconciled_inputs=dict(drivers=[dict(id='rev', quarters=[1.0], derivation=' '.join(s))]))))
open(f'{_rd}/supervisor.json', 'w').write(_S('Orders rose in May.', _b1)); _p = [('M', 'valuation/runs/2026-12-02/SNW/supervisor.json')]
check(fl.commit_problems(_p, read=None, old=lambda p: _S(_b1)) == [] and fl.commit_problems(_p, read=None, old=lambda p: _S(_b2)) != [], 'the save tells old from new the same way')
fl.RUNS, fl.HERE = _k
print(f'ok {ok} checks (with declared guide uses)')

"""Tests for rule_drivers.py, judgment_check.apply_patches / link_cards and the card rules (Kilian 2026-11-25, NVDA / DY out of
gate rounds). Synthetic set, nothing written outside a temp folder. Run: python3 test_rule_drivers.py"""
import copy, json, os, sys, tempfile
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import rule_drivers as RD, judgment_check as JC

N = [0]
def ok(c, m):
    N[0] += 1
    if not c: print('FAIL', m); sys.exit(1)

L = [f'Q{q} FY{y}' for y in (2026, 2027, 2028, 2029) for q in (1, 2, 3, 4)]
E_ = [f'{y}-{m}-28' for y in (2025, 2026, 2027, 2028) for m in ('04', '07', '10', '12')]
def RI0():
    return dict(base=dict(revenue=440.0), years=[{}, {}, {}],
                segment_build=[dict(name='DC', base_revenue=400.0, years=[]), dict(name='Edge', base_revenue=40.0, years=[])],
                quarters=dict(labels=L, ends=E_, actual=4),
                drivers=[dict(id='build', agg='sum', base=400.0, years=[400.0, 400.0, 600.0], quarters=[100.0] * 12 + [150.0] * 4),
                         dict(id='edge', agg='sum', base=40.0, years=[40.0, 40.0, 40.0], quarters=[10.0] * 16),
                         dict(id='gm', agg='mean', base=0.7, years=[0.7, 0.7, 0.7], quarters=[0.7] * 16),
                         dict(id='k', agg='mean', base=1.0, years=[1.0, 1.0, 1.0], quarters=[1.0] * 16,
                              rule=dict(kind='fy_floor', segment='DC', year='FY2028', first='Q1 FY2028', last='Q4 FY2029', neutral=1.0,
                                        expr='max(1, (1000 - other)/seg)'))],
                driver_build=dict(quarters=dict(segments={'DC': dict(revenue='build*k', ebit_margin='gm'), 'Edge': dict(revenue='edge', ebit_margin='gm')})))

R = RI0(); x = R['drivers'][3]
ok(RD.span(R, x['rule']) == (8, 16, 2), f"span {RD.span(R, x['rule'])}")
k, tr = RD.value(R, x)
ok(same.same_rounded(2.4, repr(float(k))) and tr['seg'] == 400.0 and tr['other'] == 40.0, f'rule value (1000 - 40) / 400 = 2.4, got {k} {tr}')
ok([s[0] for s in RD.stale(R)] == ['k'], 'stored 1.0 is stale against the rule')
ok(RD.apply(R) == {'k': 2.4} and x['quarters'] == [1.0] * 8 + [2.4] * 8 and x['years'] == [1.0, 2.4, 2.4], f"apply writes quarters and years: {x['quarters']} {x['years']}")
ok(RD.stale(R) == [], 'synced set is not stale')
# the rule is measured with the factor at neutral, so applying twice does not compound
ok(RD.apply(R) == {'k': 2.4}, 'idempotent')

# an alternative that moves the build: the factor follows, never stored
t = copy.deepcopy(R); dv = JC.apply_patches(t, [dict(path='drivers[id=build].quarters[8:12]', value=[200.0] * 4)])
ok(dv == {'k': 1.2} and t['drivers'][3]['quarters'][8:16] == [1.2] * 8, f'k recomputed for the alternative build: {dv}')
t = copy.deepcopy(R); dv = JC.apply_patches(t, [dict(path='drivers[id=build].quarters[12:16]', value=[300.0] * 4)])
ok(dv == {'k': 2.4}, f'a FY29-only change leaves the FY28 rule value: {dv}')
# a timing shift (40 moved from FY28 into FY29, put back by rule.shift_back, Kilian 2026-12-07 "fix"): FY28 re-pins, FY29 keeps the factor measured with the
# shifted demand counted back in, so the move is not counted twice (once moved, once through a higher k)
sh = [dict(path='drivers[id=build].quarters[8:12]', value=[90.0] * 4), dict(path='drivers[id=build].quarters[12:16]', value=[160.0] * 4)]
t = copy.deepcopy(R); dv = JC.apply_patches(t, sh)
ok(same.same_rounded(960 / 360, repr(float(t['drivers'][3]['quarters'][12]))), 'without shifted the FY29 factor rises with the FY28 shortfall (old behaviour)')
t = copy.deepcopy(R); dv = JC.apply_patches(t, sh + [dict(path='drivers[id=k].rule.shift_back', value=dict(driver='build', add=[10.0] * 4))])
q = t['drivers'][3]['quarters']
ok(all(same.same_rounded(960 / 360, repr(float(v))) for v in q[8:12]) and all(v == 2.4 for v in q[12:16]), f'shift_back: FY28 k 2.666667, FY29 k 2.4: {q[8:16]}')
ok(RD.values(R, R['drivers'][3])[0] == [2.4] * 8, 'no shifted key: one value on every rule quarter')
# carry_neutral (Kilian 2026-12-14, NVDA moratorium): a rule-year haircut re-pins FY28 but never lifts FY29's factor
Rm = copy.deepcopy(R); Rm['drivers'].append(dict(id='mor', agg='mean', base=0.0, years=[0.0, 0.0, 0.0], quarters=[0.0] * 8 + [0.2] * 4 + [0.0] * 4))
Rm['driver_build']['quarters']['segments']['DC']['revenue'] = 'build*(1-mor)*k'
t = copy.deepcopy(Rm); JC.apply_patches(t, [])
q = t['drivers'][3]['quarters']
ok(q[8] == 960 / 320 and q[12] == 960 / 320, f'without carry_neutral the haircut lifts FY29 k to 3.0 (old behaviour): {q[8:16]}')
t = copy.deepcopy(Rm); JC.apply_patches(t, [dict(path='drivers[id=k].rule.carry_neutral', value={'mor': 0.0})])
q = t['drivers'][3]['quarters']
ok(all(v == 3.0 for v in q[8:12]) and all(v == 2.4 for v in q[12:16]), f'carry_neutral: FY28 k 3.0 (floor re-pinned), FY29 k 2.4: {q[8:16]}')
ok('quarters after FY2028 take 2.400000' in RD.trace_text(RD.value(t, t['drivers'][3])[1]), 'carry_neutral trace states the later-year factor')
t = copy.deepcopy(R); dv = JC.apply_patches(t, [dict(path='drivers[id=build].quarters[8:12]', value=[300.0] * 4)])
ok(dv == {'k': 1.0}, f'max(1, ...) binds when the build passes the floor: {dv}')
# the factor set directly (the rule driver's own "no floor" alternative): the patch wins
t = copy.deepcopy(R); dv = JC.apply_patches(t, [dict(path='drivers[id=k].quarters[8:16]', value=[1.0] * 8)])
ok(dv == {} and t['drivers'][3]['quarters'][8:16] == [1.0] * 8, 'explicit factor patch kept')
# a different rule is a rule patch: FY28 only, and a higher floor
t = copy.deepcopy(R); dv = JC.apply_patches(t, [dict(path='drivers[id=k].rule.last', value='Q4 FY2028'), dict(path='drivers[id=k].quarters[12:16]', value=[1.0] * 4)])
ok(dv == {'k': 2.4} and t['drivers'][3]['quarters'][8:16] == [2.4] * 4 + [1.0] * 4, f"rule range patched: {t['drivers'][3]['quarters'][8:16]}")
t = copy.deepcopy(R); dv = JC.apply_patches(t, [dict(path='drivers[id=k].rule.expr', value='max(1, (1240 - other)/seg)')])
ok(dv == {'k': 3.0}, f'rule expr patched: {dv}')
# driver aggregates are names in the expr
t = copy.deepcopy(R); dv = JC.apply_patches(t, [dict(path='drivers[id=k].rule.expr', value='max(1, (300/(1-gm) - other)/seg)')])
ok(same.same_rounded((300 / 0.3 - 40) / 400, repr(float(dv['k']))), f'gm aggregate in the rule: {dv}')
# _touch
ok(RD._touch(dict(path='drivers[id=k].quarters[8:16]'), 'k', R, x) == 'value' and RD._touch(dict(path='drivers[id=k].quarters[0:8]'), 'k', R, x) == 'outside'
   and RD._touch(dict(path='drivers[id=k].rule.expr'), 'k', R, x) == 'rule' and RD._touch(dict(path='drivers[id=build].quarters[8:16]'), 'k', R, x) is None, '_touch classes')
# bad rule forms
for bad, msg in [(dict(x['rule'], year='FY2026'), 'base year'), (dict(x['rule'], first='Q1 FY2031'), 'label'), ({k_: v for k_, v in x['rule'].items() if k_ != 'expr'}, 'missing expr')]:
    try: RD.span(R, bad); ok(False, f'bad rule accepted ({msg})')
    except ValueError: ok(True, msg)

# problems(): a hand factor outside the driver's own item is refused; inside it is fine; a stale stored factor is refused
def doc(ri, alts):
    return dict(model=dict(reconciled_inputs=ri), judgment_alternatives=alts)
A = [dict(item='build', alternatives=[dict(build='higher build', patch=[dict(path='drivers[id=build].quarters[8:12]', value=[200.0] * 4), dict(path='drivers[id=k].quarters[8:16]', value=[1.2] * 8)])]),
     dict(item='k', alternatives=[dict(build='no floor', patch=[dict(path='drivers[id=k].quarters[8:16]', value=[1.0] * 8)])])]
P = RD.problems(doc(copy.deepcopy(R), A))
ok([p['rule'] for p in P] == ['rule-hardcoded'] and P[0]['where'].startswith('build:'), f'hand factor refused outside the own item only: {P}')
P = RD.problems(doc(RI0(), []))
ok([p['rule'] for p in P] == ['rule-stale'], f'stale stored factor refused: {P}')
ok(RD.problems(doc(dict(drivers=[dict(id='a', quarters=[1.0])]), A)) == [], 'no rule drivers, no problems')

# install from the registry: rule added, hand patches stripped outside the own item, listed alternatives converted, synced
with tempfile.TemporaryDirectory() as td:
    ri = RI0(); ri['drivers'][3].pop('rule')
    alts = [dict(item='build', alternatives=[dict(build='higher build', k_note='hand', patch=[dict(path='drivers[id=build].quarters[8:12]', value=[200.0] * 4), dict(path='drivers[id=k].quarters[8:16]', value=[1.25] * 8)])]),
            dict(item='gm', alternatives=[dict(build='gm 0.75, floor re-set at this margin', patch=[dict(path='drivers[id=gm].quarters[8:12]', value=[0.75] * 4), dict(path='drivers[id=k].quarters[8:16]', value=[9.9] * 8)])]),
            dict(item='k', alternatives=[dict(build='no floor', patch=[dict(path='drivers[id=k].quarters[8:16]', value=[1.0] * 8)]),
                                         dict(build='Floor on FY28 only: ...', patch=[dict(path='drivers[id=k].quarters[8:16]', value=[2.3] * 4 + [1.0] * 4)])])]
    os.makedirs(f'{td}/runs/D/SYM'); json.dump(doc(ri, alts), open(f'{td}/runs/D/SYM/supervisor.json', 'w'))
    json.dump({'SYM': {'k': dict(rule=x['rule'], convert=[
        dict(item='k', build_starts='Floor on FY28 only', patch=[dict(path='drivers[id=k].rule.last', value='Q4 FY2028'), dict(path='drivers[id=k].quarters[12:16]', value=[1.0] * 4)]),
        dict(item='gm', build_has='floor re-set at this margin', add=[dict(path='drivers[id=k].rule.expr', value='max(1, (300/(1-0.75) - other)/seg)')])])}}, open(f'{td}/reg.json', 'w'))
    RD.REG, RD.RUNS = f'{td}/reg.json', f'{td}/runs'
    rep = RD.install('D', 'SYM'); d = json.load(open(f'{td}/runs/D/SYM/supervisor.json')); ri = d['model']['reconciled_inputs']
    ok(rep['k'] == dict(installed=True, hand_patches_removed=2, converted=2), f'install report {rep}')
    ok(ri['drivers'][3]['quarters'][8:16] == [2.4] * 8 and 'rule_trace' in ri['drivers'][3], 'installed set synced, trace written')
    a0, g0, k0, k1 = d['judgment_alternatives'][0]['alternatives'][0], d['judgment_alternatives'][1]['alternatives'][0], *d['judgment_alternatives'][2]['alternatives']
    ok(len(a0['patch']) == 1 and 'k_note' not in a0 and len(a0['patch_before_rule']) == 2, f'hand factor stripped, note dropped, old patch kept: {a0}')
    ok([p['path'] for p in g0['patch']] == ['drivers[id=gm].quarters[8:12]', 'drivers[id=k].rule.expr'], f'own-rule build converted to a rule patch: {g0["patch"]}')
    ok(k0['patch'][0]['value'] == [1.0] * 8 and k1['patch'][0]['path'] == 'drivers[id=k].rule.last', 'own item: explicit kept, listed one converted')
    ok(RD.problems(d) == [], f'installed set passes: {RD.problems(d)}')
    ok(RD.install('D', 'SYM') == {}, 'install is idempotent')
    t = copy.deepcopy(ri); ok(JC.apply_patches(t, g0['patch'])['k'] == round((300 / 0.25 - 40) / 400, 6), 'converted gm build sizes on its own rule')

# ---- quarter-path kinds (Kilian 2026-12-03, SNOW: "near quarters should inform the forward path")
def RI2():
    r = RI0(); r['drivers'][3].pop('rule')
    r['drivers'].append(dict(id='opx', agg='wmean:build*k+edge', base=0.5, years=[0.5, 0.5, 0.5], quarters=[0.5] * 16,
                             rule=dict(kind='q_level_growth', first='Q1 FY2028', last='Q4 FY2028', g=0.05, denominator='revenue')))
    r['drivers'].append(dict(id='pgm', agg='mean', base=0.7, years=[0.7, 0.7, 0.7], quarters=[0.7] * 7 + [0.72] + [0.7] * 8,
                             rule=dict(kind='q_glide', first='Q1 FY2028', last='Q4 FY2028', to='Q1 FY2029')))
    return r
R2 = RI2(); xo, xg = R2['drivers'][4], R2['drivers'][5]
ok(RD.span(R2, xo['rule']) == (8, 12, None), f"q span {RD.span(R2, xo['rule'])}")
vs, tr = RD.values(R2, xo)  # revenue 110 a quarter (DC 100 + Edge 10): level 0.5 x 110 = 55 at Q4 FY27, x 1.05 a quarter
ok(all(same.same_rounded(55 * 1.05 ** (i + 1) / 110, repr(float(v))) for i, v in enumerate(vs)) and tr['level0'] == 55.0, f'q_level_growth values {vs} {tr}')
vg, tg = RD.values(R2, xg)
ok(all(same.same_rounded(w, repr(float(v))) for v, w in zip(vg, [0.716, 0.712, 0.708, 0.704])), f'q_glide: equal steps from Q4 FY27 0.72 to Q1 FY29 0.70: {vg}')
ok(sorted(RD.apply(R2)) == ['opx', 'pgm'] and same.same_rounded(55 * 1.05 ** 4 / 110, repr(xo['quarters'][11]))  # stored at 6 places
   and xo['quarters'][12:] == [0.5] * 4
   and xg['quarters'][7] == 0.72 and xg['quarters'][12] == 0.7, 'apply writes the rule quarters only')
ok(RD.stale(R2) == [] and RD.apply(R2) == RD.apply(R2), 'synced, idempotent (the start quarter is outside the rule)')
ok('55.0' in RD.trace_text(tr) and '5.0000%' in RD.trace_text(tr) and '-0.004000' in RD.trace_text(tg), RD.trace_text(tr) + ' | ' + RD.trace_text(tg))
# a Q4 FY27 change propagates into FY28: the opex ratio patch, a revenue patch (opex $ = ratio x revenue), the GM level
t = copy.deepcopy(R2); dv = JC.apply_patches(t, [dict(path='drivers[id=opx].quarters[7:8]', value=[0.6])])
ok(RD._touch(dict(path='drivers[id=opx].quarters[7:8]'), 'opx', R2, xo) == 'outside', 'the Q4 patch is outside the rule quarters')
ok(same.same_rounded(66 * 1.05 / 110, repr(float(t['drivers'][4]['quarters'][8]))) and same.same_rounded(round(66 * 1.05 ** 4 / 110, 6), repr(float(dv['opx']))), f'Q4 ratio 0.6 carries into FY28: {dv}')
t = copy.deepcopy(R2); JC.apply_patches(t, [dict(path='drivers[id=build].quarters[7:8]', value=[200.0])])
ok(same.same_rounded(0.5 * 210 * 1.05 / 110, repr(float(t['drivers'][4]['quarters'][8]))), f"Q4 revenue 210 lifts the Q4 opex $ and so FY28: {t['drivers'][4]['quarters'][8]}")
t = copy.deepcopy(R2); JC.apply_patches(t, [dict(path='drivers[id=pgm].quarters[7:8]', value=[0.75])])
ok(all(same.same_rounded(w, repr(float(v))) for v, w in zip(t['drivers'][5]['quarters'][8:12], [0.74, 0.73, 0.72, 0.71])), f"Q4 GM 0.75 re-starts the FY28 glide: {t['drivers'][5]['quarters'][8:12]}")
t = copy.deepcopy(R2); dv = JC.apply_patches(t, [dict(path='drivers[id=opx].rule.g', value=0.0)])
ok(t['drivers'][4]['quarters'][8:12] == [0.5] * 4 and dv['opx'] == 0.5, 'rule g patched: flat dollars on flat revenue hold the ratio')
t = copy.deepcopy(R2); dv = JC.apply_patches(t, [dict(path='drivers[id=opx].quarters[8:20]', value=[0.45] * 12)])
ok('opx' not in dv and t['drivers'][4]['quarters'][8:12] == [0.45] * 4, "the driver's own direct patch wins")
# weighted-mean years follow the quarters (sync); bad forms refused
RD._wmean_years(R2); ok(same.same_rounded(sum(xo['quarters'][8:12]) / 4, repr(float(xo['years'][1]))), f"wmean years from quarters: {xo['years']}")
for bad, msg in [(dict(xo['rule'], first='Q4 FY2026'), 'reported start'), (dict(xo['rule'], g='x'), 'g not a number'), (dict(xg['rule'], to='Q2 FY2028'), 'to inside'),
                 (dict(xo['rule'], kind='nope'), 'unknown kind'), ({k_: v for k_, v in xg['rule'].items() if k_ != 'to'}, 'missing to')]:
    try: RD.span(R2, bad); ok(False, f'bad rule accepted ({msg})')
    except ValueError: ok(True, msg)
P = RD.problems(doc(RI2(), []))
ok(sorted(p['where'] for p in P) == ['driver opx', 'driver pgm'] and all(p['rule'] == 'rule-stale' for p in P), f'stale quarter-path refused: {P}')

# ---- card figures copied by code (judgment_check.link_cards)
def alt(aid, b, rt, fe): return dict(aid=aid, build=b, research_target=rt, fv_effect_pct=fe, sized=dict(by='judgment_check.py'))
d = dict(judgment_alternatives=[dict(item='x', alternatives=[alt('a1', 'Window 0.5 half', 110.0, 10.0), alt('a2', 'Window 0.25 quarter', 110.0, 10.0), alt('a3', 'Start Jan', 94.0, -6.0)])],
         judgment_calls_for_kilian=[dict(item='x', question='q', fv_effect_pct=10.0, context='What it is. [Base $100.00 now (was $98.00)] More. [2026-11-24: the re-sized option(s) show the current set (base $100.00)]',
                                         options=[dict(label='Booked', research_target=100.0, fv_effect_pct=0.0), dict(label='Window 0.5', research_target=110.0, fv_effect_pct=10.0),
                                                  dict(label='Start Jan', research_target=94.0, fv_effect_pct=-6.0), dict(label='Old option', research_target=91.0, fv_effect_pct=-7.1),
                                                  dict(label='By build text', alt_build='Window 0.25'), dict(label='No figure')])])
was = {('x', 'a1'): (110.0, 10.0), ('x', 'a2'): (110.0, 10.0), ('x', 'a3'): (94.0, -6.0)}
for a, (rt, fe) in zip(d['judgment_alternatives'][0]['alternatives'], [(111.1, 10.0), (112.2, 11.09), (95.0, -5.94)]): a['research_target'], a['fv_effect_pct'] = rt, fe
rep = JC.link_cards(d, was, 100.0, 101.0, 'h', 'utc'); c = d['judgment_calls_for_kilian'][0]; O = {o['label']: o for o in c['options']}
ok(O['Booked'].get('booked') is True and (O['Booked']['research_target'], O['Booked']['fv_effect_pct']) == (101.0, 0.0), f"booked option follows the base: {O['Booked']}")
ok(O['Window 0.5'].get('alt') == 'a1' and O['Window 0.5']['research_target'] == 111.1, f"same figures on two alternatives: the label picks: {O['Window 0.5']}")
ok(O['Start Jan'].get('alt') == 'a3' and (O['Start Jan']['research_target'], O['Start Jan']['fv_effect_pct']) == (95.0, -5.94), 'linked option re-sized')
ok('alt' not in O['Old option'] and O['Old option']['research_target'] == 91.0, 'an option on older figures keeps them')
ok(O['By build text'].get('alt') == 'a2' and O['By build text']['fv_effect_pct'] == 11.09, 'alt_build resolved and filled')
ok(c['fv_effect_pct'] == 10.0 and c.get('alt') == 'a1', f"card number follows its alternative: {c['fv_effect_pct']} {c.get('alt')}")
# RULES 54: a card number that is not a sized effect at its printed rounding (9.9 vs a sized 10.0) links to nothing: no nearest-within
d9 = dict(judgment_alternatives=[dict(item='x', alternatives=[alt('a1', 'Window 0.5 half', 110.0, 10.0)])],
          judgment_calls_for_kilian=[dict(item='x', question='q', fv_effect_pct=9.9, context='c', options=[dict(label='No figure')])])
JC.link_cards(d9, {('x', 'a1'): (110.0, 10.0)}, 100.0, 101.0, 'h', 'utc')
ok(d9['judgment_calls_for_kilian'][0].get('alt') is None, 'a card number 9.9 is not the sized 10.0: refused, never linked by nearness (RULES 54)')
ok('[' not in c['context'] and c['context'] == 'What it is. More.' and len(c['base_notes_removed']) == 2, f"hand base notes removed: {c['context']!r}")
ok(c['sizing']['base_target'] == 101.0 and c['sizing']['as_answered'] == ['Old option'] and len(c['sizing']['current']) == 4, f"sizing stamp: {c['sizing']}")
rep2 = JC.link_cards(d, {k_: (a['research_target'], a['fv_effect_pct']) for k_, a in zip(was, d['judgment_alternatives'][0]['alternatives'])}, 101.0, 101.0, 'h', 'utc')
ok(rep2['updated'] == 0 and rep2['base_notes_removed'] == 0, f'second run changes nothing: {rep2}')
ok(JC.BASE_CLAIM.search('the options are sized on base $284.11') and JC.BASE_CLAIM.search('[Base $273.44]') and not JC.BASE_CLAIM.search('Pre-pick base $212.86; booked base $269.15'), 'base-claim wording')
print(f'OK {N[0]} checks')

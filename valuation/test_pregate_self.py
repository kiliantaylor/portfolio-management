"""Tests for pregate_self.py and consensus_gap.prune (Kilian 2026-11-25, NVDA / DY out of gate rounds). Synthetic, temp folders
only. Run: python3 test_pregate_self.py"""
import copy, datetime, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pregate_self as P, consensus_gap as C

N = [0]
def ok(c, m):
    N[0] += 1
    if not c: print('FAIL', m); sys.exit(1)

L = [f'Q{q} FY{y}' for y in (2026, 2027, 2028, 2029) for q in (1, 2, 3, 4)]
E_ = [f'{y}-{m}-28' for y in (2025, 2026, 2027, 2028) for m in ('04', '07', '10', '12')]
rep = {l: dict(revenue=110.0, ebit=77.0, segments={'DC': dict(revenue=100.0, ebit=70.0), 'Edge': dict(revenue=10.0, ebit=7.0)}) for l in L[4:7]}
def RI0():
    return dict(base=dict(revenue=440.0), years=[{}, {}, {}],
                segment_build=[dict(name='DC', base_revenue=400.0, years=[]), dict(name='Edge', base_revenue=40.0, years=[])],
                quarters=dict(labels=L, ends=E_, actual=7),
                drivers=[dict(id='build', agg='sum', base=400.0, years=[400.0, 440.0, 600.0], quarters=[100.0] * 8 + [110.0] * 4 + [150.0] * 4),
                         dict(id='edge', agg='sum', base=40.0, years=[40.0, 40.0, 40.0], quarters=[10.0] * 16),
                         dict(id='gm', agg='mean', base=0.7, years=[0.7, 0.66, 0.7], quarters=[0.7] * 16)],
                driver_build=dict(quarters=dict(segments={'DC': dict(revenue='build', ebit_margin='gm'), 'Edge': dict(revenue='edge', ebit_margin='gm')}, reported=rep)),
                inputs_detail=[dict(input='driver:build', value='Build $M: 400 / 400 / 440 / 600', basis='estimate'),
                               dict(input='driver:edge', value='Edge: 40 -> 40 / 40 / 40'), dict(input='driver:gm', value='gm 0.70 -> 0.70 / 0.66 / 0.70')],
                reference=dict(consensus=[
                    dict(metric='EPS', fy='FY2027', value=9.31, basis='street', as_of='2026-10-05', source_ids=[2]),
                    dict(metric='EPS', fy='FY2027', value=9.28, basis='Zacks consensus', as_of='2026-11-17', source_ids=[7]),
                    dict(metric='EPS', fy='FY2027', value=9.60, basis='Zacks consensus', as_of='2026-11-25', source_ids=[9]),
                    dict(metric='revenue', fy='FY2028', value=678570.0, basis='Zacks consensus, $M', as_of='2026-11-17', source_ids=[7]),
                    dict(metric='revenue', fy='FY2028', value=711500.0, basis='Zacks consensus, $M', as_of='2026-11-25', source_ids=[9]),
                    dict(metric='EPS', fy='Q3 FY2027', value=2.5, basis='Zacks consensus', as_of='2026-11-17', source_ids=[8]),
                    dict(metric='EPS', fy='Q4 FY2027', value=2.73, basis='street', as_of='2026-09-30', source_ids=[11]),
                    dict(metric='EPS', fy='Q4 FY2027', value=2.95, basis='Zacks consensus', as_of='2026-11-25', source_ids=[9]),
                    dict(metric='revenue', fy='FY2029', value=None, basis='none published', as_of='2026-11-25', none_found=dict(date='2026-11-25', publishers=['Zacks'])),
                    dict(metric='gross margin', fy='FY2027', value=0.72, as_of='2026-10-05', source_ids=[2]),
                    dict(metric='EPS', fy='FY2028', value=15.0, basis='Zacks consensus', as_of='2026-11-01', source_ids=[5], basis_bridge=dict(booked_adjust=0.1, why='x'))]))

# ---- consensus_gap.prune
ri = RI0(); out = C.prune(ri)
drop = {(c['metric'], c['fy'], c['value']): w for c, w in out}
ok(set(drop) == {('EPS', 'FY2027', 9.31), ('EPS', 'FY2027', 9.28), ('revenue', 'FY2028', 678570.0), ('EPS', 'Q3 FY2027', 2.5), ('EPS', 'Q4 FY2027', 2.73)}, f'dropped rows: {sorted(drop)}')
ok('superseded by the 2026-11-25' in drop[('EPS', 'FY2027', 9.31)] and 'reported' in drop[('EPS', 'Q3 FY2027', 2.5)], f'reasons: {drop}')
keep = [(c['metric'], c['fy'], c['value']) for c in ri['reference']['consensus']]
ok(keep == [('EPS', 'FY2027', 9.6), ('revenue', 'FY2028', 711500.0), ('EPS', 'Q4 FY2027', 2.95), ('revenue', 'FY2029', None), ('gross margin', 'FY2027', 0.72), ('EPS', 'FY2028', 15.0)],
   f'kept: latest per period, none_found, other metrics, bridged rows: {keep}')
ok(C.prune(ri) == [], 'second prune drops nothing')
# a row whose figure the set still quotes beside its source stays (it is an input there)
ri = RI0(); doc = dict(model=dict(reconciled_inputs=ri), judgment_calls_for_kilian=[dict(item='growth_term', context='Growth term from consensus EPS 9.28 in FY27 [src 7]. Other text 9.31 without a cite.')],
                       disagreements=[dict(evidence='pre-print consensus 2.50 [src 8]')])
out = C.prune(ri, None, doc); kept = [c['value'] for c, w in out if w.startswith('KEPT')]
ok(kept == [9.28], f'quoted row kept, uncited mention and ungated text do not keep a row: {kept}')
ok(any(c.get('value') == 9.28 for c in ri['reference']['consensus']) and not any(c.get('value') == 9.31 for c in ri['reference']['consensus']), 'kept row still in the set')
ok('411,560' in C._forms(411560.0) and '411.6' in C._forms(411560.0) and '9.31' in C._forms(9.31), 'figure forms')
# annual set (no quarters): superseded rows only
ri = dict(reference=dict(consensus=[dict(metric='revenue', fy='FY2027', value=10.0, as_of='2026-10-01'), dict(metric='revenue', fy='FY2027', value=11.0, as_of='2026-11-20')]))
ok([c['value'] for c, _ in C.prune(ri)] == [10.0], 'annual set')

# ---- sync_years / driver_rows
ri = RI0(); ri['drivers'][0]['years'] = [400.0, 455.0, 610.0]  # typed totals the quarters do not hold (NVDA ACIE)
ri['inputs_detail'][0]['value'] = 'Build $M: 400 / 400 / 455 / 610'
fixed, warned = P.sync_years(ri)
ok(len(fixed) == 1 and fixed[0].startswith('build:') and ri['drivers'][0]['years'] == [400.0, 440.0, 600.0], f'flow driver years set to the quarter sums: {fixed} {ri["drivers"][0]["years"]}')
ok(len(warned) == 1 and warned[0].startswith('gm:') and ri['drivers'][2]['years'] == [0.7, 0.66, 0.7], f'rate driver only listed: {warned}')
V = P.driver_rows(dict(model=dict(reconciled_inputs=ri)))
ok([v['rule'] for v in V] == ['driver-row'] and '455, 610' in V[0]['why'] and '440, 600' in V[0]['why'], f'row with stale year figures flagged: {V}')
ri['inputs_detail'][0]['value'] = 'Build $B: 0.4 / 0.4 / 0.44 / 0.6 (9 of 12 programs; 2 / 3 / 4 sites)'
ok(P.driver_rows(dict(model=dict(reconciled_inputs=ri))) == [], 'a row showing the engine figures at another scale passes; unrelated chains ignored')
ri['inputs_detail'][0]['value'] = 'growth 5% / 7% / 9%; margin 30 / 31 / 32'
ok(P.driver_rows(dict(model=dict(reconciled_inputs=ri))) == [], 'a chain that is not the series is not read as one')
ri['inputs_detail'][0]['value'] = 'Build: 4.0e+02 -> 400/440/600'
ok(P.driver_rows(dict(model=dict(reconciled_inputs=ri))) == [], 'base in e-notation is ignored (projected years only)')
ok(P._chain('69,956 / 172,638 / 272,531 / 373,322')[0][2] == (272531.0, 0) and P._chain('0.3019 -> 0.2923 / 0.2814')[0][0] == (0.3019, 4), 'chain parse')

# ---- snapshot / rollback, stale_known, preflight
with tempfile.TemporaryDirectory() as td:
    P.RUNS = f'{td}/runs'; rd = f'{td}/runs/D/SYM'; os.makedirs(f'{rd}/gate')
    json.dump(dict(gate_rounds=[]), open(f'{rd}/update.json', 'w')); json.dump([1], open(f'{rd}/gate/pregate_diff.json', 'w'))
    snap = P.snapshot('D', 'SYM')
    json.dump(dict(gate_rounds=[dict(utc='x')]), open(f'{rd}/update.json', 'w')); json.dump({}, open(f'{rd}/gate/rows_r1.json', 'w')); os.remove(f'{rd}/gate/pregate_diff.json')
    P.rollback('D', 'SYM', snap)
    ok(json.load(open(f'{rd}/update.json')) == dict(gate_rounds=[]) and sorted(os.listdir(f'{rd}/gate')) == ['pregate_diff.json'], 'rollback restores update.json and the gate folder')
    today = datetime.date.today(); old = (today - datetime.timedelta(days=200)).isoformat(); new = (today - datetime.timedelta(days=5)).isoformat()
    act = dict(series='industry actuals', through='x', released=(today - datetime.timedelta(days=100)).isoformat())  # age alone never refuses (Kilian 2026-12-21)
    S = dict(model=dict(reconciled_inputs=dict(drivers=[dict(id='a', derivation='market forecast [src 1], newer [src 2], guessed [src 3]')])),
             sources=[dict(title='Industry forecast 2027 outlook', url='https://ex.com/old', kind='industry_forecast', published=old, actuals=act),
                      dict(title='Industry forecast 2027 outlook', url='https://ex.com/new', kind='industry_forecast', published=new),
                      dict(title='Spring 2026 construction forecast outlook', url='https://ex.com/guess')])
    json.dump(S, open(f'{rd}/supervisor.json', 'w'))
    json.dump(dict(sources=[dict(title='Industry forecast outlook', url='https://ex.com/agent', kind='industry_forecast', published=old, actuals=act),
                            dict(title='Industry forecast outlook', url='https://ex.com/outofscope', kind='industry_forecast', published=old, actuals=act)]), open(f'{rd}/agent_2.json', 'w'))
    ok(P.stale_known('D', 'SYM') == [], 'no prep yet (no gate/timeliness.json): nothing to say')
    json.dump(dict(scope_urls=['https://ex.com/old', 'https://ex.com/new', 'https://ex.com/guess', 'https://ex.com/agent']), open(f'{rd}/gate/timeliness.json', 'w'))
    V = P.stale_known('D', 'SYM'); W = sorted(v['where'].split(' ')[0] + ' ' + v['where'].split(' ')[2] for v in V)
    ok(W == ['agent_2 1', 'supervisor 1'], f'stale by a recorded date: the supervisor source and the in-scope forecaster source; title-guessed and out-of-scope ones left to the checkers: {[v["where"] for v in V]}')
    json.dump(dict(gate_rounds=[dict(utc='r1')]), open(f'{rd}/update.json', 'w'))
    snap = P.snapshot('D', 'SYM'); json.dump(dict(gate_rounds=[dict(utc='r1'), dict(utc='r2')]), open(f'{rd}/update.json', 'w')); json.dump({}, open(f'{rd}/gate/rows_r2.json', 'w'))
    try: P.preflight('D', 'SYM', 2, snap); ok(False, 'preflight must refuse')
    except SystemExit as e:
        ok('was NOT started and does not count' in str(e) and 'agent_2' in str(e) and 'do NOT rerun' in str(e), f'preflight message: {str(e)[:300]}')
    ok(len(json.load(open(f'{rd}/update.json'))['gate_rounds']) == 1 and not os.path.exists(f'{rd}/gate/rows_r2.json'), 'the refused round is rolled back and not counted')
    S['sources'].append(dict(title='Industry forecast outlook', url='https://ex.com/agent', kind='industry_forecast', published=new)); json.dump(S, open(f'{rd}/supervisor.json', 'w'))
    W = sorted(v['where'].split(' ')[0] for v in P.stale_known('D', 'SYM'))
    ok(W == ['supervisor'], f'forecaster source cleared by the current copy in the set (no rerun, Kilian 2026-11-30): {W}')
    S['sources'].pop(); S['sources'][0]['timeliness'] = dict(newer_forecast=[2]); json.dump(S, open(f'{rd}/supervisor.json', 'w')); os.remove(f'{rd}/agent_2.json')
    ok(P.stale_known('D', 'SYM') == [], 'a newer forecast cited clears it')
    P.preflight('D', 'SYM', 2, P.snapshot('D', 'SYM')); ok(True, 'clean preflight passes')
# Kilian 2026-11-30 "make sure this doesn't happen again" (NVDA: fair_value.value 284.11, P/E row 12.903366 left behind): engine fields
with tempfile.TemporaryDirectory() as td:
    P.RUNS = f'{td}/runs'; rd = f'{td}/runs/D/SYM'; os.makedirs(rd)
    S = dict(fair_value=dict(value=284.11), model=dict(reconciled_inputs=dict(horizon_multiples=[dict(metric='P/E', value=13.328408), dict(metric='FCF yield', value=0.061595)],
             years=dict(tax_rate=0.17), inputs_detail=[dict(input='horizon_multiples[P/E].value', value='12.903366'), dict(input='horizon_multiples[FCF yield].value', value=0.063624),
             dict(input='years.tax_rate', value=0.17), dict(input='Horizon roll (bridge values)', value='1.5')])))
    json.dump(S, open(f'{rd}/supervisor.json', 'w'))
    import model_engine as ME
    json.dump(dict(model_fair_value=288.2231, inputs_set_hash={'supervisor.json': 'other'}), open(f'{rd}/model_engine.json', 'w'))
    W = sorted(v['where'] for v in P.engine_fields('D', 'SYM', S))
    ok(W == ['fair_value.value', 'inputs_detail horizon_multiples[FCF yield].value', 'inputs_detail horizon_multiples[P/E].value'], f'engine fields: stale target and multiple rows flagged, matching / prose rows not: {W}')
    L = P.sync_engine_fields('D', 'SYM', S)
    ok(len(L) == 2 and S['fair_value']['value'] == 284.11, f'rows written from their paths; target not written while the engine ran on another set: {L}')
    json.dump(dict(model_fair_value=288.2231, inputs_set_hash={'supervisor.json': ME.set_hash(f'{rd}/supervisor.json')}), open(f'{rd}/model_engine.json', 'w'))
    S = json.load(open(f'{rd}/supervisor.json')); L = P.sync_engine_fields('D', 'SYM', S, rows=False)
    ok(S['fair_value']['value'] == 288.22 and P.engine_fields('D', 'SYM', S) == [], f'target written from the engine run on this set: {L}')
import pregate_diff as PD  # the 2026-11-30 misses: a far 'actual' excused forecast years; a "($B" header unit was ignored
t = "edge_rev ($M): 30,635 / 31,272 / 31,981 (Q3 8,218 actual; Q4 14 weeks)"
ok([PD.is_actual(t, x, (2027, 3), []) for x in PD.tokens(t)] == [False, False, False, True], 'a filing word excuses only its own figure')
t = "acie ($B, before moratorium): FY27 172.6 / FY28 277.7"
ok(PD._shows(277747, PD.tokens(t)[1]), 'a ($B header gives bare figures after it the $B scale')
print(f'OK {N[0]} checks')

"""Checks for gate_rounds.py (the gate-round cap (gate_rounds.py)): run `python3 test_gate_rounds.py` (copies one round folder to a temp dir)."""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); os.chdir(HERE)
import run_digest as RD, gate_rounds as GR, source_snap as SS, consensus_fetch as CFE
# no network (2026-12-10): the sample round's cited pages go stale or 502 over time; source opening is tested in test_source_snap.py,
# feeds in consensus_fetch's own checks. Here every cited source counts as opened and no consensus row is auto-checked.
SS.gate = lambda rd, groups, fc_urls=(), **k: ({}, []); CFE.auto = lambda groups: (groups, [], {})
SRC = sys.argv[1] if len(sys.argv) > 1 else 'runs/2026-11-16/META'
tmp = tempfile.mkdtemp(); D, S_ = SRC.split('/')[-2:]; rd = f'{tmp}/{D}/{S_}'; gd = rd + '/gate'
shutil.copytree(SRC, rd); RD.RUNS = GR.RUNS = tmp; up = rd + '/update.json'; n = 0
def ok(c, m):
    global n; n += 1
    if not c: sys.exit(f'FAIL {n}: {m}')
# sweep before round 1 of an update round starts at the base round's corrections (Kilian 2026-12-10 VST "fix this")
_cor = [dict(item='old tax', **{'from': 'rate 20.5%', 'to': 'rate 24.1%'})]
for _d, _x in (('2000-01-01', []), ('2000-01-02', [dict(item='new fix', **{'from': '$777.7M', 'to': '$888.8M'})])):
    os.makedirs(f'{tmp}/{_d}/ZZZ')
    json.dump(dict(citation_audit=dict(corrections=_cor + _x), note='rate 20.5% and $777.7M'), open(f'{tmp}/{_d}/ZZZ/supervisor.json', 'w'))
json.dump(dict(base='2000-01-01'), open(f'{tmp}/2000-01-02/ZZZ/update.json', 'w'))
_st, _nc, _h = GR.sweep('2000-01-02', 'ZZZ')
ok(_st == 1 and _nc == 2 and [x[0] for x in _h] == ['new fix'], f'update-round sweep starts at the base count: {_st} {_nc} {_h}')
ok(len(GR.sweep('2000-01-02', 'ZZZ', True)[2]) == 2, 'sweep --all still checks every correction')
def set_rounds(k):
    u = json.load(open(up)); u['gate_rounds'] = [dict(utc=str(i), why='t') for i in range(k)]; json.dump(u, open(up, 'w'))
def agents(C, text, fail_first=False):
    for i in range(1, C['shards'] + 1):
        us = list(C['groups'])[(i - 1) * 10:i * 10]
        rows = [dict(it, source_url=u, result='ok') for u in us for it in C['groups'][u]]
        if fail_first and i == 1 and rows: rows[0]['result'] = 'not_found'
        json.dump(dict(results=rows), open(f'{gd}/shard_{i}.json', 'w'))
    for tp in C.get('text_parts') or []:  # text parts (2026-11-30): the given rows go to the main part, the others return none
        if tp['name'] == 'main' and (not os.path.exists(f'{gd}/shard_text.json') or text is not None): json.dump(dict(results=text or []), open(f'{gd}/shard_text.json', 'w'))
        elif tp['name'] != 'main': json.dump(dict(results=[]), open(f"{gd}/{tp['out']}", 'w'))
def merge():
    try: RD.gate_merge(D, S_)
    except SystemExit: pass
set_rounds(1); RD.gate_prep(D, S_, update=True); C1 = json.load(open(gd + '/checklist.json'))
drv = json.load(open(rd + '/supervisor.json'))['model']['reconciled_inputs']['drivers'][0]['id']
F1 = next((u, it) for u in C1['groups'] for it in C1['groups'][u]); agents(C1, [dict(origin=f'supervisor driver {drv}', item='a', value='1', result='unsupported'),
            dict(origin='supervisor fair_value', item='reason', value='x', result='ok'),
            dict(origin='supervisor uncited claim', item='zzz', value='qqq', result='not_found')], fail_first=True)
merge(); ok(os.path.exists(gd + '/merged_r1.json') and os.path.exists(gd + '/rows_r1.json'), 'round 1 saves rows_r1 + merged_r1')
ok(not os.path.exists(gd + '/must_card.json'), 'no must-card list in round 1')
# after the one round no agent is started: code holds the fixes (Kilian 2026-12-29 "i told you one round and done what is this")
R1 = [dict(origin=f'supervisor driver {drv}', item='a', value='1', result='unsupported')]
def again():
    set_rounds(2)
    try: RD.gate_prep(D, S_, update=True)
    except SystemExit: pass
    return json.load(open(gd + '/merged_r2.json')), json.load(open(rd + '/supervisor.json'))
M2, S = again(); bad = {(x['origin'], x['item']) for x in M2['failures']}
ok(not [f for f in os.listdir(gd) if f.startswith(('brief_shard', 'brief_text', 'brief_fixcheck')) and os.path.getmtime(f'{gd}/{f}') > os.path.getmtime(gd + '/rows_r2.json')], 'no checker brief is written')
ok((f'supervisor driver {drv}', 'a') in bad and any(x[1] == F1[1]['item'] for x in bad), f'nothing mended: every failure stays open {bad}')
ok(any(m['result'] == 'unsupported' for m in json.load(open(gd + '/must_card.json'))['items']) and 'MUST-CARD ROWS' in open(gd + '/brief_fix.md').read(), 'what stays open goes to him as a card')
S['model']['reconciled_inputs']['drivers'][0]['label'] = 'changed'; json.dump(S, open(rd + '/supervisor.json', 'w')); M2, S = again()
ok((f'supervisor driver {drv}', 'a') in {(x['origin'], x['item']) for x in M2['failures']}, 'a changed word alone closes nothing')
S.setdefault('citation_audit', {}).setdefault('corrections', []).append({'item': f'driver {drv}', 'from': '1', 'to': '2', 'source': 's'}); json.dump(S, open(rd + '/supervisor.json', 'w')); M2, S = again()
x = next(x for x in M2['results'] if (x['origin'], x['item']) == (f'supervisor driver {drv}', 'a')); ok(x['result'] == 'ok' and 'was unsupported' in x['note'], 'its part changed and the correction names it: closed by code')
ok(any(x.get('origin') == 'supervisor fair_value' and x['result'] == 'ok' for x in M2['results']), 'an unchanged part keeps its result')
rows = {'u': [dict(F1[1], value='another figure'), dict(F1[1])]}; m1 = json.load(open(gd + '/merged_r1.json')); f_ = next(x for x in m1['failures'] if x['item'] == F1[1]['item'] and x.get('_src') == 'shard')
A_, T_, N_ = GR.code_check(rd, 2, {f_['source_url']: rows['u']}, [], set(), {}, S); ok([a['result'] for a in A_] == ['ok', 'not_found'] and len(N_) == 1, f'another figure is held by code and named as unread; the same one stays open {A_}')
# the code check starts no agent, so it has no cap
set_rounds(3); GR.save_rows(gd, dict(json.load(open(gd + '/rows_r1.json')), round=3)); ok(GR.check_round(D, S_, '') == 4, 'as often as fixes need')
set_rounds(1)
ok(GR.check_round(D, S_, '') == 2, 'the code check needs no --why')
try: GR.check_round(D, S_, f"trigger: applied Kilian's card picks on driver {drv}"); ok(False, "Kilian's picks as trigger refused")
except SystemExit as e: ok("Kilian's picks" in str(e), 'picks refusal says why')
e = GR.entry(D, S_, 2, '')
ok(e['trigger'].startswith('code check') and any(drv in c for c in e['changed']), 'entry logs the code check and changed parts')
u = json.load(open(up)); u['gate_rounds'] = [dict(utc='t1', why='first round'), dict(utc='t2', why='w', **e)]; json.dump(u, open(up, 'w'))
ok('changed since round 1' in GR.history(rd), 'history shows changed parts')
# nothing changed since round 1: the code check is refused
S = json.load(open(rd + '/supervisor.json')); GR.save_rows(gd, dict(json.load(open(gd + '/rows_r1.json')), round=1,
    sections={k: v['fp'] for k, v in GR.sections(S).items()}))
set_rounds(1)
try: GR.check_round(D, S_, ''); ok(False, 'unchanged set refused')
except SystemExit as e: ok('nothing in supervisor.json changed' in str(e), 'nothing changed since round 1: refused')
GR.snapshot(D, S_, 2, 't'); ok(os.path.exists(gd + '/values_r2.json'), 'snapshot saves gate/values_r2.json')
shutil.rmtree(tmp); print(f'test_gate_rounds: {n} checks ok')

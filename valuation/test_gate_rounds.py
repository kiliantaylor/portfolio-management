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
# round 2, nothing changed: everything carries, no text agent
set_rounds(2); RD.gate_prep(D, S_, update=True); C2 = json.load(open(gd + '/checklist.json'))
ok(C2['shards'] <= 1 and os.path.exists(gd + '/brief_fixcheck.md') and 'project_rules_text.md' in open(gd + '/brief_fixcheck.md').read(), 'RULES 56: fix check = one shard, one agent brief')
# Kilian 2026-11-23 (CRDO round 3 re-merged round-2 fixes): only passed results carry; earlier failures go back to their checker
op = [(u, it) for u in C2['groups'] for it in C2['groups'][u]]
ok(list(C2['groups']) == [F1[0]] and len(op) == 1 and op[0][1]['item'] == F1[1]['item'] and not C2['arith'],
   'unchanged set: only the URL with an earlier failure is re-opened, and only its failed figure')
car = json.load(open(gd + '/carried.json'))['results']
ok(not any(x.get('result') not in ('ok',) for x in car), 'no earlier failure carries by script')
ok(f'[supervisor driver {drv}] a = 1: was unsupported' in open(gd + '/brief_text.md').read(), 'earlier text failure goes back to the text agent')
ok(not os.path.exists(gd + '/shard_text.json') or 'zzz' in open(gd + '/brief_text.md').read(), 'unplaced earlier failure goes back to the text agent')
# change one driver: only that part is in the text scope, its earlier result is not carried
S = json.load(open(rd + '/supervisor.json')); S['model']['reconciled_inputs']['drivers'][0]['label'] = 'changed'; json.dump(S, open(rd + '/supervisor.json', 'w'))
RD.gate_prep(D, S_, update=True); bt = open(gd + '/brief_text.md').read(); car = json.load(open(gd + '/carried.json'))['results']
ok('RE-GATE SCOPE' in bt and f'driver {drv}' in bt, 'changed driver listed in the text scope')
ok(not any(x.get('origin') == f'supervisor driver {drv}' for x in car), 'changed driver result not carried')
ok(any(x.get('origin') == 'supervisor fair_value' for x in car), 'unchanged part carries')
agents(json.load(open(gd + '/checklist.json')), [dict(origin=f'supervisor driver {drv}', item='a', value='1', result='trend_only')])
merge(); mc = json.load(open(gd + '/must_card.json'))
ok(mc['round'] == 2 and any(m['result'] == 'trend_only' for m in mc['items']), 'round 2 lists trend_only as must-card')
ok('MUST-CARD ROWS' in open(gd + '/brief_fix.md').read(), 'fix brief carries the must-card list')
# round cap (RULES 56, Kilian 2026-12-14): round 1 full, round 2 = one-agent fix check, round 3 refused
set_rounds(2)
try: GR.check_round(D, S_, 'x'); ok(False, 'round 3 refused')
except SystemExit as e: ok('no override' in str(e) and 'Round history' in str(e), 'round 3 refused with no override, history printed')
set_rounds(1)
ok(GR.check_round(D, S_, '') == 2, 'fix check needs no --why')
try: GR.check_round(D, S_, f"trigger: applied Kilian's card picks on driver {drv}"); ok(False, "Kilian's picks as trigger refused")
except SystemExit as e: ok("Kilian's picks" in str(e), 'picks refusal says why')
e = GR.entry(D, S_, 2, '')
ok(e['trigger'].startswith('fix check') and any(drv in c for c in e['changed']), 'entry logs the fix check and changed parts')
u = json.load(open(up)); u['gate_rounds'] = [dict(utc='t1', why='first round'), dict(utc='t2', why='w', **e)]; json.dump(u, open(up, 'w'))
ok('changed since round 1' in GR.history(rd), 'history shows changed parts')
# nothing changed since round 1: the fix check is refused
S = json.load(open(rd + '/supervisor.json')); GR.save_rows(gd, dict(json.load(open(gd + '/rows_r1.json')), round=1,
    sections={k: v['fp'] for k, v in GR.sections(S).items()}))
set_rounds(1)
try: GR.check_round(D, S_, ''); ok(False, 'unchanged set refused')
except SystemExit as e: ok('nothing in supervisor.json changed' in str(e), 'nothing changed since round 1: refused')
GR.snapshot(D, S_, 2, 't'); ok(os.path.exists(gd + '/values_r2.json'), 'snapshot saves gate/values_r2.json')
shutil.rmtree(tmp); print(f'test_gate_rounds: {n} checks ok')

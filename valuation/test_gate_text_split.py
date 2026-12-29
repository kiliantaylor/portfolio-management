"""Checks for gate_text_split.py (text checker in parallel parts, 2026-11-30): `python3 test_gate_text_split.py [runs/D/SYM]`
(copies one round folder to a temp dir; never touches the real one)."""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); os.chdir(HERE)
import run_digest as RD, gate_rounds as GR, gate_text_split as GTS, source_snap
_gate = source_snap.gate; source_snap.gate = lambda *a, **k: (_gate(*a, **k)[0], [])  # whether a cited page opens today is source_snap's own check: a site that was down failed this test (2026-12-29)
SRC = sys.argv[1] if len(sys.argv) > 1 else 'runs/2026-11-16/META'
tmp = tempfile.mkdtemp(); D, S_ = SRC.split('/')[-2:]; rd = f'{tmp}/{D}/{S_}'; gd = rd + '/gate'
shutil.copytree(SRC, rd, ignore=shutil.ignore_patterns('gate')); RD.RUNS = GR.RUNS = tmp; up = rd + '/update.json'; n = 0
def ok(c, m):
    global n; n += 1
    if not c: sys.exit(f'FAIL {n}: {m}')
def set_rounds(k):
    u = json.load(open(up)); u['gate_rounds'] = [dict(utc=str(i), why='t') for i in range(k)]; json.dump(u, open(up, 'w'))
def answer(C, rows_by_part=None):
    for i in range(1, C['shards'] + 1):
        us = list(C['groups'])[(i - 1) * 10:i * 10]
        json.dump(dict(results=[dict(it, source_url=u, result='ok') for u in us for it in C['groups'][u]]), open(f'{gd}/shard_{i}.json', 'w'))
    for tp in C['text_parts']: json.dump(dict(results=(rows_by_part or {}).get(tp['name'], [])), open(f"{gd}/{tp['out']}", 'w'))
S = json.load(open(rd + '/supervisor.json')); NI = len(GTS._items(S)); NC = len(S.get('judgment_calls_for_kilian') or [])
# synthetic large set: every item and card lands in exactly one part, parts stay near their size
big = dict(judgment_alternatives=[dict(item=f'i{k}', alternatives=[{}] * (k % 7)) for k in range(40)],
           judgment_calls_for_kilian=[dict(item=f'c{k}') for k in range(30)])
P = GTS.split(big)
ok(sorted(i for p in P for i in p['ja']) == list(range(40)) and sorted(i for p in P for i in p['jc']) == list(range(30)), 'each item and card in exactly one part')
ok(all(sum(1 + len(big['judgment_alternatives'][i]['alternatives']) for i in p['ja']) <= GTS.ALT_PER_PART for p in P if p['kind'] == 'alt'), 'alt parts within size')
ok(sum(p['kind'] == 'cards' for p in P) == 3 and P[0]['name'] == 'main' and P[1]['name'] == 'calc', 'cards split 13/13/4; main and calc first')
ok(len(GTS.split(big, calc_has_work=False)) == len(P) - 1, 'no calc part when steps 2-4 have nothing')
# round 1 on the real round: briefs per part, each with only its own step
set_rounds(1); RD.gate_prep(D, S_, update=True); C = json.load(open(gd + '/checklist.json')); TP = C['text_parts']
ok(TP and TP[0]['out'] == 'shard_text.json', 'main part keeps brief_text.md / shard_text.json')
ok(sorted(i for p in TP for i in p['ja']) == list(range(NI)) and sorted(i for p in TP for i in p['jc']) == list(range(NC)), 'round 1: every item and card checked')
for tp in TP:
    b = open(f"{gd}/{tp['brief']}").read()
    ok(b.startswith(f"TEXT PART {tp['name']}") and tp['out'] in b and '{{' not in b, f"{tp['brief']}: header, own output, no open placeholder")
    if tp['kind'] != 'calc': ok('(text part calc checks these)' in b or not any(q['kind'] == 'calc' for q in TP), f"{tp['brief']}: steps 2-4 lists only in calc")
ok(all(os.path.exists(f"{gd}/{tp['brief']}") for tp in TP), 'all part briefs written')
# merge needs every part
answer(C); os.remove(f"{gd}/{TP[-1]['out']}")
try: RD.gate_merge(D, S_); ok(False, 'merge without a part refused')
except SystemExit: ok(True, '')
alt = next((tp for tp in TP if tp['kind'] == 'alt'), None)
rows = {'main': [dict(origin='supervisor fair_value', item='reason', value='x', result='ok')]}
if alt: rows[alt['name']] = [dict(origin='supervisor judgment_alternatives ' + str(GTS._items(S)[alt['ja'][0]]['item']), item='alt', value='y', result='wrong')]
answer(C, rows)
try: RD.gate_merge(D, S_)
except SystemExit: pass
M = json.load(open(gd + '/merged.json'))
ok(any(r.get('_src') == 'text' and r.get('result') == 'wrong' for r in M['failures']) or not alt, 'a part failure reaches merged failures, tagged text')
ok(any(r.get('_src') == 'text' and r.get('origin') == 'supervisor fair_value' for r in M['results']), 'main part rows merged, tagged text')
# round 2: change only one alternative item -> one alt part with that item, its earlier failure re-checked there, no cards part
if alt:
    i0 = alt['ja'][0]; S2 = json.load(open(rd + '/supervisor.json')); GTS._items(S2)[i0]['note_test'] = 'changed'; json.dump(S2, open(rd + '/supervisor.json', 'w'))
    import gate_rounds as GR
    secs = GR.sections(S2); key = next(k for k in secs if k.startswith(f'ja:{i0}:')); rc = [x for x in json.load(open(gd + '/merged_r1.json'))['failures'] if x.get('_src') == 'text']
    TP2 = GTS.split(S2, {key}, rc, secs, GR.place); a2 = [tp for tp in TP2 if tp['kind'] == 'alt']
    ok(len(a2) == 1 and a2[0]['ja'] == [i0] and len(a2[0]['recheck']) == 1, 'a changed item alone, with its earlier failure')
    set_rounds(2)
    try: RD.gate_prep(D, S_, update=True)
    except SystemExit: pass
    ok([tp['brief'] for tp in json.load(open(gd + '/checklist.json'))['text_parts']] == [None], 'after the one round no brief is written (Kilian 2026-12-29)')
    ok(os.path.exists(f'{gd}/prev/shard_text_alt_1.json'), "round 1's part results moved to prev/")
# legacy: a checklist from before the split (no text_parts) still merges on shard_text.json alone
C = json.load(open(gd + '/checklist.json')); C.pop('text_parts'); json.dump(C, open(gd + '/checklist.json', 'w'))
ok(GTS.out_files(C) == ['shard_text.json'], 'old checklist reads shard_text.json only')
# explanations of pre-gate diff hits go to an independent checker (Kilian 2026-11-30)
pd = dict(stale=[dict(id=f'h{k}', path='key_drivers[0]', figure='1,080', snippet='capex 1,080', old_of=[dict(path='p', old=[1080], new=1009.8)],
                      explained=dict(why='outside figure', utc=f'2026-11-30T0{k % 10}:00Z')) for k in range(40)] + [dict(id='open', path='x', figure='1', old_of=[{}])])
json.dump(pd, open(gd + '/pregate_diff.json', 'w'))
ex = GTS.explanations(rd); ok(len(ex) == 40 and all(e['why'] == 'outside figure' for e in ex), 'every explained hit listed, open ones not')
ok(len(GTS.explanations(rd, '2026-11-30T05:00Z')) == 20, 'only explanations since the last round')
set_rounds(1); RD.gate_prep(D, S_, update=True); C = json.load(open(gd + '/checklist.json'))
main = C['text_parts'][0]; ok(main['kind'] == 'main' and main['explains'] == 40 and not any(tp['kind'] == 'explain' for tp in C['text_parts']), 'explanations are checked in the main part (RULES 56)')
ok(all(f'[h{k}]' in open(f"{gd}/{main['brief']}").read() for k in range(40)) and 'EXPLANATION: outside figure' in open(f"{gd}/{main['brief']}").read(), 'the main brief carries each explanation')
answer(C, {main['name']: [dict(origin='pregate_diff explanation h1', item='key_drivers[0]', value='1,080', result='stale_explained')]})
try: RD.gate_merge(D, S_)
except SystemExit: pass
ok(any(r.get('result') == 'stale_explained' for r in json.load(open(gd + '/merged.json'))['failures']), 'a wrong explanation fails the gate')
shutil.rmtree(tmp); print(f'test_gate_text_split: {n} checks ok')

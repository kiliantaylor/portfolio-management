"""Checks for card_refresh.py (answered cards re-rendered from the booked set by code, Kilian 2026-12-02 CRDO):
`python3 test_card_refresh.py [runs/D/SYM]` (the real-round part copies that folder to a temp dir; never touches the real one).
Fails on the code before card_refresh.py: answered cards kept their typed pre-print prose, went to a text agent every round,
and an earlier failure on one could only close on Kilian's word."""
import copy, json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); os.chdir(HERE)
import card_refresh as CR, gate_text_split as GTS, judgment_check as JC
n = 0
def ok(c, m):
    global n; n += 1
    if not c: sys.exit(f'FAIL {n}: {m}')

# --- synthetic set: one answered card written before a print, one open card ---
S = dict(
    sources=[dict(id=1, url='https://example.com/a'), dict(id=2, url='https://example.com/b'), dict(id=3, url='https://example.com/c')],
    judgment_alternatives=[dict(item='opex', booked='Opex = revenue x intensity: FY27 $467.3M, FY28 $779.8M, FY29 $962.7M (src 1, 2).',
                                alternatives=[dict(aid='a1', build='Company plan intensity 17.51% held through FY29', source='src 3', research_target=215.0, fv_effect_pct=2.82)]),
                           dict(item='dc_mor', booked='Shared timing (src 2).', alternatives=[dict(aid='a1', build='Start Jan 2027', source='src 1')])],
    judgment_alternatives_sized=dict(base_target=209.11),
    judgment_calls_for_kilian=[
        dict(item='opex', question='DECIDED: opex path', answered="Kilian chose 'TTM intensity to Marvell's' (2026-11-16 16:06Z); booked.",
             context='Booked: $472.7M / $783.5M / $956.4M on the 2026-11-23 revenue; options sized on the 209.34 set.' * 2,
             why='Pre-print: opex 472.7 in FY27.', sizing=dict(base_target=209.11),
             options=[dict(label="TTM intensity to Marvell's", reasoning='Old case: 472.7 / 783.5 / 956.4 (src 1).', sources=['src 1'], booked=True, research_target=209.11, fv_effect_pct=0.0),
                      dict(label='Company-plan intensity', reasoning='Old case: 17.9% held (src 3), FY27 431.0.', sources=['src 3'], alt='a1', research_target=215.0, fv_effect_pct=2.82),
                      dict(label="Astera Labs' 26.6%", reasoning="Old case: Astera's 26.6% guide (src 2).", sources=['src 2'], research_target=190.1, fv_effect_pct=-9.19)]),
        dict(item='dc_mor', question='Moratorium timing?', status='open', context='Open card context ' * 10, why='Open: 0.7295.',
             options=[dict(label='Keep', reasoning='Keep the shared timing as booked (src 2).', sources=['src 2'], booked=True),
                      dict(label='Start Jan 2027', reasoning='Start Jan 2027 instead of the shared timing (src 1).', sources=['src 1'], alt='a1')])])
before = copy.deepcopy(S)
ok(not CR.ok(S['judgment_calls_for_kilian'][0], S), 'a typed answered card is not a render')
ok([v['rule'] for v in CR.problems(S)] == ['card-render-stale'], 'check refuses a typed answered card')
r = CR.refresh(S, 'h1', '2026-12-02T03:00Z'); c, o = S['judgment_calls_for_kilian']
ok(r == dict(rendered=1, frozen=1), f'one answered card rendered and frozen: {r}')
live = json.dumps({k: v for k, v in c.items() if k != 'text_frozen'})
for old in ('472.7', '783.5', '956.4', '209.34', '431.0'): ok(old not in live, f'pre-print figure {old} gone from the live card')
ok('$467.3M' in c['context'] and '$209.11' in c['context'] and 'TTM intensity' in c['context'], 'context = his answer + base + booked text')
ok(c['options'][0]['reasoning'].startswith('The booked build: Opex') and c['options'][0]['sources'] == ['src 1', 'src 2'], 'booked option = booked text and its sources')
ok(c['options'][1]['reasoning'] == 'Re-built on this set: Company plan intensity 17.51% held through FY29' and c['options'][1]['sources'] == ['src 3'], 'linked option = its alternative')
ok('not re-sized' in c['options'][2]['reasoning'] and '$190.10' in c['options'][2]['reasoning'] and c['options'][2]['sources'] == ['src 2'], 'unlinked option keeps his figures, labelled')
ok(c['options'][2]['research_target'] == 190.1 and c['options'][1]['research_target'] == 215.0, 'figures are not touched (link_cards owns them)')
ok(c['text_frozen']['context'] == before['judgment_calls_for_kilian'][0]['context'] and c['text_frozen']['options'][0]['reasoning'].startswith('Old case'), 'typed text kept under text_frozen')
ok(o == before['judgment_calls_for_kilian'][1], 'open card untouched')
ok(CR.ok(c, S) and not CR.problems(S), 'rendered card passes the check')
ok(not [v for i, x in enumerate(S['judgment_calls_for_kilian']) for v in JC.card_problems(i, x, S) if i == 0], 'rendered card meets card_problems (context, reasoning, links)')
# a second print: the booked text moves; the render follows and text_frozen stays the first one
S['judgment_alternatives'][0]['booked'] = 'Opex = revenue x intensity: FY27 $470.0M (src 1).'; S['judgment_alternatives_sized']['base_target'] = 212.0; c['sizing']['base_target'] = 212.0
ok(not CR.ok(c, S), 'a moved booked text makes the card stale until refresh')
r = CR.refresh(S, 'h2'); ok(r == dict(rendered=1, frozen=0) and '$470.0M' in c['context'] and '$212.00' in c['context'], 'refresh follows the set')
ok(c['text_frozen']['context'] == before['judgment_calls_for_kilian'][0]['context'], 'text_frozen is written once')
c['context'] = c['context'].replace('$470.0M', '$472.7M'); ok([v['rule'] for v in CR.problems(S)] == ['card-render-stale'], 'a hand edit is refused')
CR.refresh(S)

# --- gate: rendered answered cards go to no text agent; earlier failures on them close by script ---
P = GTS.split(S)
ok(sorted(i for p in P for i in p['jc']) == [1], f'only the open card goes to a cards part: {[(p["name"], p["jc"]) for p in P]}')
place = lambda x, secs: {x['_at']}
rows = [dict(origin='supervisor card', item='opex context', value='472.7', result='mislabelled', _at='jc:0:opex'),
        dict(origin='supervisor card', item='dc_mor context', value='0.7295', result='wrong', _at='jc:1:dc_mor'),
        dict(origin='supervisor prose', item='summary', value='x', result='wrong', _at='main')]
P = GTS.split(S, None, rows, secs={'x': 1}, place=place)
ok(sum(len(p['recheck']) for p in P) == 2 and not any(x['_at'] == 'jc:0:opex' for p in P for x in p['recheck']), 'row on the rendered card leaves the agent parts')
cl = GTS.closed_by_render(S, rows, {'x': 1}, place)
ok(len(cl) == 1 and cl[0]['result'] == 'ok' and cl[0]['checked_by'] == 'card_refresh.py (script)' and cl[0]['item'] == 'opex context', 'and is closed by script')
P = GTS.split(S, {'jc:0:opex', 'jc:1:dc_mor'}); ok(sorted(i for p in P for i in p['jc']) == [1], 'changed scope also skips rendered cards')
S2 = copy.deepcopy(before); ok(sorted(i for p in GTS.split(S2) for i in p['jc']) == [0, 1], 'unrendered (older) rounds keep every card in a part')

# --- rounds started before RENDER_FROM are left alone; later ones render ---
tmp = tempfile.mkdtemp(); os.makedirs(f'{tmp}/D/X'); up = f'{tmp}/D/X/update.json'
json.dump(dict(created_utc='2026-12-01T23:18Z'), open(up, 'w')); ok(not CR.applies('D', 'X', tmp), 'a round started before the cutoff is not rendered')
json.dump(dict(created_utc=CR.RENDER_FROM), open(up, 'w')); ok(CR.applies('D', 'X', tmp), 'a round started at the cutoff is rendered')
os.remove(up); ok(CR.applies('D', 'X', tmp), 'a full run is rendered')

# --- real round through judgment_check.py size (the step the gate and after_fix.py already run) ---
SRC = sys.argv[1] if len(sys.argv) > 1 else 'runs/2026-12-01/CRDO'
if os.path.exists(f'{SRC}/supervisor.json'):
    D, s = SRC.rstrip('/').split('/')[-2:]; rd = f'{tmp}/{D}/{s}'
    shutil.copytree(SRC, rd, ignore=shutil.ignore_patterns('gate'))
    if os.path.exists(f'{rd}/update.json'):
        u = json.load(open(f'{rd}/update.json')); u['created_utc'] = CR.RENDER_FROM; json.dump(u, open(f'{rd}/update.json', 'w'))
    out = subprocess.run([sys.executable, 'judgment_check.py', 'size', D, s], env=dict(os.environ, VAL_RUN_ROOT=tmp), capture_output=True, text=True)
    ok(out.returncode == 0, f'size runs: {out.stderr[-400:]}')
    d = json.load(open(f'{rd}/supervisor.json')); dec = [i for i, x in enumerate(d.get('judgment_calls_for_kilian') or []) if CR._decided(x)]
    ok(set(dec) == CR.rendered_cards(d), f'size renders every answered card ({len(dec)})')
    ok(not CR.problems(d), 'and they pass the check')
    ok(not set(dec) & {i for p in GTS.split(d) for i in p['jc']}, 'no answered card goes to a text agent')
shutil.rmtree(tmp)
print(f'ok: {n} checks')

"""RULES 12 and the citation gate: run_digest.gate_merge writes a clean citation_audit.json only when no row failed; a failed
row leaves no audit and writes the fix brief; a finding Kilian's decided card closes (gate_accept.auto_owner) does not block;
a missing shard refuses (exit 1). Scratch run folder; the other gate checks are stubbed to add no rows.
python3 test_run_digest.py"""
import contextlib, io, json, os, sys, tempfile, types
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = T
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_digest as RD
S = lambda n, **k: sys.modules.__setitem__(n, types.SimpleNamespace(**k))
S('gate_text_split', out_files=lambda C: [])
S('timeliness', gate_check=lambda rd, agent_rows=None: []); S('speaker', gate_check=lambda rd, agent_rows=None: [])
S('forecast_lint', gate_rows=lambda d, s: []); S('consensus_gap', gate_rows=lambda d, s: [])
S('gate_rounds', must_card=lambda rd, f: (None, []), fix_note=lambda rn, m: '', MAX_ROUNDS=3)
S('project_rules', text=lambda **k: 'RULES')
CLOSED = set()
S('gate_accept', auto_owner=lambda rd, s, d, f: ([x for x in f if x['item'] not in CLOSED],
                                                  [dict(x, owner_override={'card': 'cmsg_x', 'quote': 'q'}) for x in f if x['item'] in CLOSED]))
H = tempfile.mkdtemp(); os.makedirs(f'{H}/agents'); RD.HERE = H
with open(f'{H}/agents/gate_fix.md', 'w') as f: f.write('header\n---\nfix {{SYMBOL}} {{DATE}} {{N_FAIL}}/{{N_ALL}}\n')
D, SY = '2026-12-01', 'ZZZ'; rd = f'{T}/{D}/{SY}'; gd = f'{rd}/gate'; os.makedirs(gd)
W = lambda p, d: json.dump(d, open(f'{gd}/{p}', 'w'))
row = lambda item, res: dict(origin='supervisor inputs_detail', item=item, value='1', basis='filing', source_url='u', result=res)
W('auto.json', [row('revenue', 'ok')]); W('checklist.json', dict(shards=1))


def merge():
    o = io.StringIO()
    try:
        with contextlib.redirect_stdout(o): RD.gate_merge(D, SY)
        return 0, o.getvalue()
    except SystemExit as e: return e.code, o.getvalue()


assert merge()[0] == 1 and not os.path.exists(f'{rd}/citation_audit.json')                    # shard missing: refused
W('shard_1.json', dict(results=[row('capex', 'unsupported')]))
c, out = merge(); assert c == 0 and not os.path.exists(f'{rd}/citation_audit.json'), out       # a failure: no audit
assert open(f'{gd}/brief_fix.md').read().strip() == f'fix {SY} {D} 1/2'
CLOSED.add('capex')
c, out = merge(); a = json.load(open(f'{rd}/citation_audit.json'))                              # Kilian's decided card closes it
assert a['clean'] and a['accepted_carried'][0]['owner_override']['card'] == 'cmsg_x', a
os.remove(f'{rd}/citation_audit.json'); CLOSED.clear()
W('shard_1.json', dict(results=[row('capex', 'ok')]))
c, out = merge(); assert json.load(open(f'{rd}/citation_audit.json'))['clean']                   # all ok: clean
print('test_run_digest: ok')

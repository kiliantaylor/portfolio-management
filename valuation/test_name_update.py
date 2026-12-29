"""RULES 11 and 17: name_update.link takes only a Google Sheets URL (model Sheets are Google Sheets since 2026-12-16), refuses a
second Sheet for a name that has one (edit in place), lets a name's Claude Sheet move to Google once, and refuses a workbook
that is not the verified build of the current engine (sheet_sync.json). Scratch folder.
python3 test_name_update.py"""
import json, os, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.modules['model_freeze'] = types.SimpleNamespace(check=lambda *a: None, guard=lambda *a, **k: None, frozen=lambda: set())   # RULES 31 freeze is tested in test_model_freeze.py
import name_update as NU
import sheet_sync

T = tempfile.mkdtemp(); NU.HERE, NU.RUNS, sheet_sync.HERE = T, f'{T}/runs', T
os.makedirs(f'{T}/data')


def round_(sym, verified=True):
    rd = f'{T}/runs/2026-12-01/{sym}'; os.makedirs(rd, exist_ok=True)
    open(f'{rd}/driver_model_{sym}.xlsx', 'w').write('x')
    json.dump({'sets': {'supervisor': {'median': 1.0}}}, open(f'{rd}/model_engine.json', 'w'))
    sheet_sync.record('2026-12-01', sym, verified)


round_('ZZZ')
C = 'https://claude.ai/artifact/aaa'
G1, G2 = 'https://docs.google.com/spreadsheets/d/g1/edit', 'https://docs.google.com/spreadsheets/d/g2/edit'
json.dump({'2026-11-20': {'ZZZ': C}}, open(f'{T}/data/model_sheets.json', 'w'))


def refused(*a, **k):
    try: NU.link(*a, **k)
    except SystemExit as e: return str(e)
    return None


r = refused('2026-12-01', 'ZZZ', C); assert r and 'not a Google Sheets URL' in r, r        # Claude Sheets links: refused (RULES 17)
assert refused('2026-12-01', 'ZZZ', G1) is None                                          # Claude -> Google once: ok
assert json.load(open(f'{T}/data/model_sheets.json'))['2026-12-01']['ZZZ'] == G1
r = refused('2026-12-01', 'ZZZ', G2); assert r and 'REFUSED (RULES 11)' in r, r           # a second Google Sheet: refused
assert refused('2026-12-01', 'ZZZ', G1) is None                                          # same Sheet again: ok
round_('OLD', verified=False)
r = refused('2026-12-01', 'OLD', G2); assert r and 'not the verified build' in r, r       # unverified workbook: refused
# a live set changed in place takes the short route by itself, whatever command was typed; so does an update with nothing new to read (RULES 28)
import subprocess, step_check
root = tempfile.mkdtemp(); NU.HERE = f'{root}/valuation'; NU.RUNS = f'{NU.HERE}/runs'; rd = f'{NU.RUNS}/D/ZZZ'; os.makedirs(rd); sp = f'{rd}/supervisor.json'
for f, x in ((sp, {'a': 1}), (f'{rd}/update.json', {}), (f'{rd}/citation_audit.json', {'clean': True})): json.dump(x, open(f, 'w'))
g = lambda *a: subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=t', *a], cwd=root, capture_output=True, check=True)
g('init', '-q'); g('add', '.'); g('commit', '-qm', 'x')
got = []; was = NU.fix, step_check.finished, step_check._saved; live = [True]
NU.fix = lambda U, s, b, args=(): got.append((json.load(open(sp)), subprocess.run([sys.executable, b], cwd=os.path.dirname(b), check=True) and json.load(open(sp))))
step_check.finished, step_check._saved = lambda U, s: live[0], lambda U, s: {'a': 1}
try:
    assert NU._short_route('D', 'ZZZ') is False and not got                               # nothing changed: the command goes on as typed
    json.dump({'a': 2}, open(sp, 'w')); NU.finish('D', 'ZZZ')
    assert got == [({'a': 1}, {'a': 2})], got                                              # put back, then the same change as one build
    json.dump({'a': 3}, open(sp, 'w')); NU.gate('D', 'ZZZ'); assert got[-1] == ({'a': 1}, {'a': 3})
    json.dump({'a': 4}, open(sp, 'w')); live[0] = False; assert NU._short_route('D', 'ZZZ') is False   # an unfinished update keeps its own route
    live[0] = True; json.dump({'clean': False}, open(f'{rd}/citation_audit.json', 'w')); assert NU._short_route('D', 'ZZZ') is False and json.load(open(sp)) == {'a': 4}
finally: NU.fix, step_check.finished, step_check._saved = was
os.makedirs(f'{NU.HERE}/priors/2026-12-28'); open(f'{NU.HERE}/priors/2026-12-28/ZZZ.json', 'w').write('{}'); filed = []
NU._state = lambda: {'names': {}}; NU.rounds = lambda s, before=None: ['2026-12-01']; NU.filings_since = lambda s, d: filed; NU.mode_for = lambda s, U, fl: ('update', 'r', []); NU.driver_model = lambda s, before=None, rs=None: True
import contextlib, io
out = io.StringIO()
with contextlib.redirect_stdout(out): NU.start('ZZZ', '2026-12-28')
assert 'SHORT ROUTE' in out.getvalue() and not os.path.exists(f'{NU.RUNS}/2026-12-28'), out.getvalue()
for kw, f in ((dict(), [dict(form='10-Q')]), (dict(mode='update'), [])):                   # a new filing, or a refresh asked for: a new round
    filed[:] = f; out = io.StringIO(); NU.own_model_refusal = lambda *a: 'went on'
    try:
        with contextlib.redirect_stdout(out): NU.start('ZZZ', '2026-12-28', **kw)
        assert False
    except SystemExit as e: assert 'went on' in str(e) and 'SHORT' not in out.getvalue()
print('OK')

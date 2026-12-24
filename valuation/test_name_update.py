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
print('OK')

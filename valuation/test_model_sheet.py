"""RULES 11: model_sheet.verify (LibreOffice recalculation) passes a Sheet that equals the engine exactly and fails one whose
model target differs from the engine's, or that holds an error cell. Scratch workbooks. python3 test_model_sheet.py"""
import contextlib, io, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openpyxl, model_sheet as MS
T = tempfile.mkdtemp(); MS.HERE = T; D, S = '2026-12-01', 'ZZZ'; rd = f'{T}/runs/{D}/{S}'; os.makedirs(rd)
ENG = dict(median=101.25, mean=104.0, quantiles=dict(q25=90.5, q75=112.75, q10=80.0, q90=125.0), base=dict(horizon_value=103.5), scenarios={})
json.dump({'sets': {'supervisor': ENG}}, open(f'{rd}/model_engine.json', 'w'))


def book(mt=101.25, err=False):
    wb = openpyxl.Workbook(); s = wb.active; s.title = 'Summary'
    for r, (k, v) in enumerate([('Model target (12-month median)', mt), ('Research target (12m) (no scenario deltas)', '=B4+0'),
                                ('', 103.5), ('25th percentile', 90.5), ('75th percentile', 112.75)], 3):
        s.cell(r, 1, k); s.cell(r, 2, v)
    s['B4'] = '=B5'
    if err: s['C3'] = '=1/0'
    wb.create_sheet('Distribution'); p = f'{rd}/driver_model_{S}.xlsx'; wb.save(p); return p


def verify(p):
    with contextlib.redirect_stdout(io.StringIO()): return MS.verify(D, S, p)


assert verify(book()) is True                                   # equals the engine
assert verify(book(mt=101.26)) is False                         # one cent off: fails
assert verify(book(err=True)) is False                          # an error cell: fails
print('test_model_sheet: ok')

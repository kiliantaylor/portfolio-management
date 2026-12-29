"""Sheet floors come from the engine run, not live files (2026-12-16 CRDO 12-11 refused at verify): a daily price row landing between
the engine run and the Sheet build must not move the Sheet off the engine. Run: python3 test_sheet_floor_race.py (about a minute, LibreOffice)."""
import contextlib, io, os, sys, tempfile
sys.path.insert(0, '/mnt/project-files/valuation'); os.chdir('/mnt/project-files/valuation')
import model_engine as ME, model_sheet as MS
_wf = ME.width_floor
def moved(sym):
    w = dict(_wf(sym)); w['down'] += 0.0013; return w   # a daily row landed after the engine run
ME.width_floor = moved
out = os.path.join(tempfile.mkdtemp(), 'driver_model_CRDO.xlsx')
with contextlib.redirect_stdout(io.StringIO()): MS.build('2026-12-11', 'CRDO', out)
buf = io.StringIO()
with contextlib.redirect_stdout(buf): ok = MS.verify('2026-12-11', 'CRDO', out)
assert ok, buf.getvalue()[-1500:]
print('sheet floor race test passed')

"""A logged forecast stays as first made once its day is frozen (combine.py _write_log), and the scorers read the frozen figures
(scoring/target_ic.py signals). Run: python3 valuation/test_forecast_freeze.py"""
import contextlib, csv, datetime as dt, io, json, os, shutil, subprocess, sys, tempfile, unittest
SRC = os.environ.get('FREEZE_SRC') or os.path.dirname(os.path.abspath(__file__))  # the code under test (a scratch copy before it is live)
LIVE = '/mnt/project-files/valuation'
sys.path[:0] = [SRC, os.path.join(SRC, 'scoring'), LIVE, os.path.join(LIVE, 'scoring')]
import combine as C, target_ic as T
COLS = ['as_of', 'horizon', 'symbol', 'spot', 'K', 'p_market', 'p_llm_mean', 'p_llm_platt', 'p_analyst', 'p_final', 'supervisor_used']
TODAY = dt.datetime.now(dt.timezone.utc).date().isoformat()


def rows(d, s, p, hz=None): return [dict(as_of=d, horizon=hz or str(int(d[:4]) + 1) + d[4:], symbol=s, spot=100.0, K=k, p_market=.5, p_llm_mean=.5, p_llm_platt=.5,
                                         p_analyst=None, p_final=q, supervisor_used=False) for k, q in ((90.0, p), (110.0, p - .3))]
def op(r): return ((r[0]['as_of'], r[0]['symbol'], r[0]['horizon']), COLS, r)
def table(p): return list(csv.DictReader(open(p))) if os.path.exists(p) else []


class Freeze(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); os.makedirs(f'{self.d}/scoring'); self.log = f'{self.d}/forecast_log.csv'; self.rev = f'{self.d}/scoring/forecast_log_revisions.csv'
        self.here, C.HERE = C.HERE, self.d
        with open(self.log, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(rows('2026-11-24', 'NFLX', .8) + rows(TODAY, 'NFLX', .8) + rows('2026-11-24', 'META', .7))
    def tearDown(self): C.HERE = self.here; shutil.rmtree(self.d)
    def write(self, *ops):
        with contextlib.redirect_stdout(io.StringIO()) as o: C._write_log(list(ops))
        return o.getvalue()

    def test_past_forecast_stays_and_later_version_is_kept(self):
        b = open(self.log, 'rb').read(); self.write(op(rows('2026-11-24', 'NFLX', .6)))
        self.assertEqual(open(self.log, 'rb').read(), b)
        self.assertEqual([r['p_final'] for r in table(self.rev)], ['0.6', '0.3']); self.assertEqual({r['why'] for r in table(self.rev)}, {'changed after the freeze'})
        self.write(op(rows('2026-11-24', 'NFLX', .6))); self.assertEqual(len(table(self.rev)), 2)   # the same version again adds nothing
        self.write(op(rows('2026-11-24', 'NFLX', .5))); self.assertEqual(len(table(self.rev)), 4)

    def test_same_values_add_nothing(self):
        self.write(op(rows('2026-11-24', 'NFLX', .8))); self.assertEqual(table(self.rev), [])

    def test_open_day_is_replaced(self):
        self.write(op(rows(TODAY, 'NFLX', .6)), op(rows('2026-11-24', 'META', .1)))
        got = {(r['as_of'], r['symbol'], r['K']): r['p_final'] for r in table(self.log)}
        self.assertEqual((got[(TODAY, 'NFLX', '90.0')], got[('2026-11-24', 'META', '90.0')], len(got)), ('0.6', '0.7', 6))
        self.assertEqual({r['symbol'] for r in table(self.rev)}, {'META'})

    def test_first_logged_late_is_not_scored(self):
        b = open(self.log, 'rb').read(); self.write(op(rows('2026-11-24', 'T', .6)))
        self.assertEqual(open(self.log, 'rb').read(), b); self.assertEqual({r['why'] for r in table(self.rev)}, {'first logged after the freeze'})

    def test_one_month_rows_freeze_too(self):
        b = open(self.log, 'rb').read(); self.write(op(rows('2026-11-24', 'NFLX', .8)), ((('2026-11-24', 'NFLX', '2026-12-24')), None, rows('2026-11-24', 'NFLX', .4, '2026-12-24')))
        self.assertEqual(open(self.log, 'rb').read(), b); self.assertEqual({r['horizon'] for r in table(self.rev)}, {'2026-12-24'})

    def test_cutoff_is_the_target_logs(self):
        C.HERE = LIVE
        self.assertEqual((C._log_cutoff('2026-11-24'), C._log_cutoff('2026-11-25'), C._log_cutoff('2026-12-18')), ('2026-11-25T13:30Z', '2026-11-27T13:30Z', '2026-12-21T13:30Z'))


class Scorers(unittest.TestCase):
    def test_target_rank_uses_the_frozen_target(self):
        d = tempfile.mkdtemp(); H, SIG = T.H, T.SIG; T.H, T.SIG = d, f'{d}/sig.json'
        try:
            json.dump({'2026-11-24|NFLX': True, '2026-11-24|META': True}, open(f'{d}/driver_forecasts.json', 'w'))
            v = lambda s: dict(as_of='2026-11-24', symbol=s, horizon='2027-11-24', spot=60.0, target=65.74, model_target=70.0)
            json.dump({'2026-11-24|NFLX': v('NFLX'), '2026-11-24|META': v('META')}, open(T.SIG, 'w'))
            with open(f'{d}/std_model_log.csv', 'w') as f: f.write('run_date,symbol,spot,std_target,blended_target,on_time\n2026-11-24,NFLX,60.0,68.0,62.67,1\n2026-11-24,META,60.0,1,1,0\n')
            S = T.signals()
            self.assertEqual((S['2026-11-24|NFLX']['target'], S['2026-11-24|NFLX']['model_target'], S['2026-11-24|META']['target']), (62.67, 68.0, 65.74))
        finally: T.H, T.SIG = H, SIG; shutil.rmtree(d)


class SavedWhenWritten(unittest.TestCase):
    """A combine run saves the log it wrote, so the next nightly finds it clean instead of leaving it out as another thread's."""
    def setUp(self):
        import nightly, safe_commit
        self.nightly, self.sc = nightly, safe_commit; self.r = tempfile.mkdtemp(); g = lambda *a: subprocess.run(['git', '-C', self.r, *a], check=True, capture_output=True)
        g('init', '-q'); g('config', 'user.name', 't'); g('config', 'user.email', 't@t'); g('config', 'commit.gpgsign', 'false'); os.makedirs(f'{self.r}/valuation/scoring')
        for f in ('forecast_log.csv', 'other.py'): open(f'{self.r}/valuation/{f}', 'w').write('a\n')
        g('add', '-A'); g('commit', '-qm', 'base'); self.check, safe_commit.check = safe_commit.check, lambda *a, **k: []
        for f in ('forecast_log.csv', 'other.py', 'scoring/forecast_log_revisions.csv'): open(f'{self.r}/valuation/{f}', 'a').write('b\n')
    def tearDown(self): self.sc.check = self.check; shutil.rmtree(self.r)

    def test_both_files_saved_and_nothing_else(self):
        self.assertEqual(self.nightly.dirty_data_paths(self.r), {'valuation/forecast_log.csv', 'valuation/scoring/forecast_log_revisions.csv'})
        self.assertTrue(C._save_log('2026-12-11 AVGO', root=self.r)); self.assertEqual(self.nightly.dirty_data_paths(self.r), set())
        self.assertIn('other.py', subprocess.run(['git', '-C', self.r, 'status', '--short'], capture_output=True, text=True).stdout)
        self.assertTrue(C._save_log('2026-12-11 AVGO', root=self.r))   # nothing new to save is fine

    def test_a_refused_save_is_flagged(self):
        self.sc.check = lambda *a, **k: ['no']
        with contextlib.redirect_stdout(io.StringIO()) as o: self.assertFalse(C._save_log('2026-12-11 AVGO', root=self.r))
        self.assertIn('NOT SAVED', o.getvalue())

    def test_the_command_line_run_saves_even_when_a_name_fails(self):
        src = open(os.path.join(SRC, 'combine.py')).read(); main = src[src.index("if __name__ == '__main__':"):]
        i, j = main.index('_write_log(ops); _save_log('), main.index('if failed: raise SystemExit(1)'); self.assertLess(i, j)


if __name__ == '__main__': unittest.main()

"""Tests for the nightly's data save (nightly.data_commit, save_units, start_record, resave): one refused file is held back alone, the
save repeats from its own record, another thread's unsaved work is never taken. Real git repos and the real format check; the
2026-12-21 case (one reordered AVGO entry refused all 69 files) is test_the_1221_case. Usage: python3 valuation/test_nightly_save.py"""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decision_proof, format_check, keep_order, nightly, safe_commit as sc
from test_safe_commit import g, w, show, tree

R = 'valuation/runs/2026-12-21/'
LOG = 'valuation/data/preprint_log.json'
dump = lambda x: json.dumps(x, indent=1)


class Save(unittest.TestCase):
    def setUp(self):
        self.r = tempfile.mkdtemp(prefix='nightly_save_test_'); self.checks = []
        g(self.r, 'init', '-q', '-b', 'master')
        w(self.r, 'valuation/a.py', 'a\n'); w(self.r, LOG, dump({'forward': {'AVGO': {'a': 1, 'sbc': 2, 'z': 3}}}))
        for s in 'ABCD': w(self.r, f'{R}{s}/supervisor.json', dump({'v': 1, 'k': 1}))
        g(self.r, 'add', '-f', '-A'); g(self.r, 'commit', '-qm', 'init')
        self.keep = sc.check, decision_proof.unproven_sets
        self.unproven, self.extra = [], lambda ch: []
        decision_proof.unproven_sets = lambda root=None: self.unproven

        def check(root, ch, paths, deletes, env, base, verify=True):
            self.checks.append(sorted(p for _, p in ch)); P = []
            for _, p in ch:
                old = subprocess.run(['git', '-C', root, 'show', f'{base}:{p}'], capture_output=True)
                P += format_check.problems(p, old.stdout if old.returncode == 0 else None, open(os.path.join(root, p), 'rb').read())
            return P + self.extra(self.checks[-1])
        sc.check = check

    def tearDown(self): sc.check, decision_proof.unproven_sets = self.keep

    def start(self): return nightly.start_record('2026-12-21', self.r)

    def run_(self, rec, files, commit=True):
        """The run: writes files, records the writes, saves."""
        for p, t in files.items(): w(self.r, p, t)
        log = os.path.join(self.r, 'writes.log')
        with open(log, 'w') as f: f.writelines(os.path.join(os.path.realpath(self.r), p) + '\n' for p in files)
        if not commit: shutil.copy(log, rec[:-len('.json')] + '.writes'); return
        self.err = io.StringIO()
        with contextlib.redirect_stderr(self.err): nightly.data_commit('2026-12-21', root=self.r, written_log=log, record=rec)
        return json.load(open(rec))

    def again(self, rec, *named):
        with contextlib.redirect_stderr(io.StringIO()): return nightly.resave(rec, named, root=self.r, lock=False)

    def saved(self, p): return show(self.r, p) == open(os.path.join(self.r, p)).read()

    BAD = dump({'forward': {'AVGO': {'a': 1, 'z': 3, 'sbc': 2}}})
    GOOD = dump({'forward': {'AVGO': {'a': 5, 'sbc': 2, 'z': 3}}})

    def files(self):
        return {f'{R}{s}/supervisor.json': dump({'v': 2, 'k': 1}) for s in 'ABCD'} | {f'{R}{s}/result.json': dump({'r': s}) for s in 'ABCD'}

    def test_the_1221_case(self):
        rec = self.start(); d = self.run_(rec, self.files() | {LOG: self.BAD})
        self.assertEqual(list(d['held']), [LOG]); self.assertIn('key order', d['held'][LOG]); self.assertIn('HELD BACK 1', self.err.getvalue())
        self.assertTrue(all(self.saved(p) for p in self.files())); self.assertFalse(self.saved(LOG))
        self.assertEqual(open(os.path.join(self.r, LOG)).read(), self.BAD)
        # corrected by hand since: not taken silently, saved when named
        w(self.r, LOG, dump(keep_order.like(json.loads(show(self.r, LOG)), json.loads(self.BAD) | {'n': 1})))
        x = self.again(rec); self.assertEqual((x['saved'], x['changed_since']), ([], [LOG]))
        x = self.again(rec, LOG); self.assertEqual((x['ok'], x['saved']), (True, [LOG])); self.assertTrue(self.saved(LOG))

    def test_bad_set_holds_its_round_only(self):
        f = self.files() | {f'{R}B/supervisor.json': dump({'k': 1, 'v': 2})}
        d = self.run_(self.start(), f)
        self.assertEqual(sorted(d['held']), [f'{R}B/result.json', f'{R}B/supervisor.json'])
        self.assertTrue(all(self.saved(p) for p in f if '/B/' not in p)); self.assertNotIn(f'{R}B/result.json', tree(self.r))

    def test_quoted_good_file_is_saved(self):
        """A refusal's text quotes other files: the text never decides a hold."""
        bad = f'{R}C/result.json'
        self.extra = lambda ch: [f'{bad}: its sentence cites {R}A/result.json and {R}B/supervisor.json'] if bad in ch else []
        d = self.run_(self.start(), self.files())
        self.assertEqual({nightly.unit_of(p) for p in d['held']}, {f'{R}C'}); self.assertTrue(self.saved(f'{R}A/result.json'))

    def test_unnamed_refusals_are_found_by_halving(self):
        self.extra = lambda ch: ['a forecast is not sourced'] if any('/B/' in p or '/D/' in p for p in ch) else []
        d = self.run_(self.start(), self.files())
        self.assertEqual({nightly.unit_of(p) for p in d['held']}, {f'{R}B', f'{R}D'}); self.assertTrue(self.saved(f'{R}A/supervisor.json'))

    def test_unproven_round_set_stays_whole(self):
        self.unproven = [f'{R}A/supervisor.json']; self.run_(self.start(), self.files())
        self.assertNotIn(f'{R}A/result.json', tree(self.r)); self.assertFalse(self.saved(f'{R}A/supervisor.json')); self.assertTrue(self.saved(f'{R}B/result.json'))

    def test_other_threads_work_and_carried_files(self):
        other = f'{R}D/supervisor.json'
        w(self.r, other, dump({'v': 'theirs', 'k': 1}))
        self.run_(self.start(), {LOG: self.BAD, f'{R}A/result.json': '{}'})
        self.assertFalse(self.saved(other))
        # next run: the held file is untouched since, so it is ours again, rewritten in order and saved; the other thread's is not
        d = self.run_(self.start(), {LOG: self.GOOD, other: dump({'v': 'both', 'k': 1})})
        self.assertIn(LOG, d['carried']); self.assertTrue(self.saved(LOG)); self.assertIn(other, d['left_out']); self.assertFalse(self.saved(other))

    def test_carried_file_edited_since_is_theirs(self):
        self.run_(self.start(), {LOG: self.BAD}); w(self.r, LOG, self.BAD + ' ')
        d = self.run_(self.start(), {LOG: self.GOOD})
        self.assertEqual((d['carried'], d['left_out']), ({}, [LOG]))

    def test_held_set_corrected_by_another_thread_stays_whole(self):
        sup, res = f'{R}B/supervisor.json', f'{R}B/result.json'
        self.run_(self.start(), self.files() | {sup: dump({'k': 1, 'v': 2})})
        w(self.r, sup, dump({'v': 2, 'k': 1}))  # corrected by hand, not committed
        d = self.run_(self.start(), {f'{R}A/result.json': '{"n": 1}'})
        self.assertNotIn(res, tree(self.r)); self.assertEqual(d['left_out'], [sup, res]); self.assertTrue(self.saved(f'{R}A/result.json'))
        g(self.r, 'add', '-f', sup); g(self.r, 'commit', '-qm', 'their save')
        self.run_(self.start(), {}); self.assertTrue(self.saved(res))  # still ours: saved once the set is whole

    def test_resave_never_splits_a_set_another_thread_is_editing(self):
        sup, res = f'{R}B/supervisor.json', f'{R}B/result.json'
        w(self.r, sup, dump({'v': 'theirs', 'k': 1})); rec = self.start()
        self.run_(rec, {res: '{}', f'{R}A/result.json': '{}'}); self.assertNotIn(res, tree(self.r)); self.assertTrue(self.saved(f'{R}A/result.json'))
        for named in ((), (res,)):
            x = self.again(rec, *named); self.assertEqual((x['ok'], x['saved'], x['left_with_them']), (False, [], [res]))
        g(self.r, 'add', '-f', sup); g(self.r, 'commit', '-qm', 'their save')
        self.unproven = [f'{R}D/supervisor.json']  # someone else's unproven set does not make a complete re-save fail
        x = self.again(rec); self.assertEqual((x['ok'], x['saved']), (True, [res]))

    def test_resave_after_a_failed_save(self):
        rec = self.start(); f = self.files(); commit = sc.commit

        def boom(*a, **k): raise OSError('mount')
        sc.commit = boom
        try: self.run_(rec, f)
        finally: sc.commit = commit
        w(self.r, f'{R}A/result.json', '{"someone": "else"}')
        x = self.again(rec); self.assertEqual((x['ok'], x['changed_since']), (False, [f'{R}A/result.json']))
        self.assertEqual(len(x['saved']), len(f) - 2); self.assertEqual(x['left_with_them'], [f'{R}A/supervisor.json'])  # never half a round set
        self.assertFalse(self.saved(f'{R}A/supervisor.json'))
        x = self.again(rec, f'{R}A/result.json'); self.assertEqual((x['ok'], len(x['saved'])), (True, 2))
        with self.assertRaises(SystemExit): self.again(rec, 'valuation/forecast_log.csv')

    def test_run_that_died_before_its_save(self):
        rec = self.start(); self.run_(rec, self.files(), commit=False)
        x = self.again(rec); self.assertEqual((x['ok'], x['saved'], len(x['no_sha256'])), (False, [], 8))  # listed, never reported ok
        A = [f'{R}A/result.json', f'{R}A/supervisor.json']; x = self.again(rec, *A)
        self.assertEqual((x['saved'], x['ok']), (A, False)); self.assertTrue(self.again(rec)['write_list_incomplete'])

    def test_carried_file_rewritten_by_a_run_that_died_is_listed(self):
        self.run_(self.start(), {LOG: self.BAD}); rec = self.start(); self.run_(rec, {LOG: self.GOOD}, commit=False)
        x = self.again(rec); self.assertEqual((x['ok'], x['no_sha256']), (False, [LOG]))

    def test_git_failing_at_the_end_keeps_the_save_repeatable(self):
        rec = self.start(); keep = nightly.dirty_data_paths; nightly.dirty_data_paths = lambda root=None: None
        try: d = self.run_(rec, self.files())
        finally: nightly.dirty_data_paths = keep
        self.assertEqual(sorted(d['kept']), sorted(self.files())); x = self.again(rec); self.assertEqual((x['ok'], len(x['saved'])), (True, 8))

    def test_is_data_matches_git(self):
        ps = [f'{R}A/result.json', f'{R}A/x/result.json', f'{R}A/agent_3.json', f'{R}A/agent_x.json', f'{R}A/driver_model_A.xlsx', LOG,
              'valuation/scoring/a.csv', 'valuation/scoring/b/a.csv', 'valuation/data/other.json', f'{R}portfolio.json']
        for p in ps: w(self.r, p, 'x')
        self.assertEqual({p for p in ps if nightly.is_data(p)}, set(ps) & nightly.dirty_data_paths(self.r))

    def test_unsaved_list_matches_git_status(self):
        """The whole-tree `git status` the listing replaced (2026-12-23) is the reference."""
        def old():
            r = subprocess.run(['git', '-C', self.r, 'status', '--porcelain', '-z', '--no-renames', '--untracked-files=all', '--'] + nightly.DATA_PATHS, capture_output=True, text=True)
            return {e[3:] for e in r.stdout.split('\0') if len(e) > 3 and e[:2] != ' D' and e[0] != 'D' and os.path.isfile(os.path.join(self.r, e[3:]))}
        self.assertEqual(nightly.dirty_data_paths(self.r), set())
        w(self.r, '.gitignore', 'IGN/\n*.csv\n!forecast_log.csv\n')
        for p in (f'{R}A/supervisor.json', f'{R}N/result.json', f'{R}N/deep/result.json', f'{R}IGN/result.json', f'{R}result.json', f'{R}N/agent_2.json', f'{R}N/agent_12.json',
                  f'{R}sp ace é/result.json', f'{R}.dot/result.json', 'valuation/runs/2026-12-22/A/sheet_route.json', 'valuation/runs/2026-12-22/A/driver_model_A B.xlsx',
                  'valuation/forecast_log.csv', 'valuation/scoring/x.csv', 'valuation/scoring/x.json', 'valuation/data/trades.json', 'valuation/data/other.json', 'valuation/data/market_fcf/median.json'): w(self.r, p, 'new')
        os.remove(f'{self.r}/{R}B/supervisor.json'); g(self.r, 'rm', '-q', f'{R}C/supervisor.json'); g(self.r, 'rm', '-q', '--cached', f'{R}D/supervisor.json')
        w(self.r, f'{R}S/result.json', 'staged'); g(self.r, 'add', '-f', f'{R}S/result.json'); os.symlink('/tmp', f'{self.r}/{R}LINK'); os.symlink('/no/such/file', f'{self.r}/{R}N/supervisor.json')
        want = old(); self.assertEqual(nightly.dirty_data_paths(self.r), want)
        for p in (f'{R}A/supervisor.json', f'{R}N/result.json', f'{R}S/result.json', f'{R}sp ace é/result.json', 'valuation/data/market_fcf/median.json'): self.assertIn(p, want)
        for p in (f'{R}B/supervisor.json', f'{R}IGN/result.json', 'valuation/scoring/x.csv', 'valuation/data/other.json'): self.assertNotIn(p, want)

    def test_unsaved_list_is_unknown_when_git_fails(self):
        self.assertIsNone(nightly.dirty_data_paths(tempfile.mkdtemp()))
        keep = nightly.untracked_data; nightly.untracked_data = lambda *a: 1 / 0
        try: self.assertIsNone(nightly.dirty_data_paths(self.r))
        finally: nightly.untracked_data = keep

    def test_unknown_start_saves_nothing(self):
        keep = nightly.dirty_data_paths; nightly.dirty_data_paths = lambda root=None: None
        try: rec = self.start()
        finally: nightly.dirty_data_paths = keep
        self.assertIsNone(json.load(open(rec))['unsaved_before'])
        self.run_(rec, self.files()); self.assertNotIn(f'{R}A/result.json', tree(self.r)); self.assertIn('unknown', self.err.getvalue())


if __name__ == '__main__':
    unittest.main()

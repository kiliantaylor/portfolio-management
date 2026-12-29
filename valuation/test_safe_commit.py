"""Refusal tests for valuation/safe_commit.py and the commit paths that use it (nightly.data_commit, book_sync.commit,
precommit.py --hook, vgit.sh). Each test builds a scratch repo on local disk; nothing touches the project's git.
  python3 valuation/test_safe_commit.py
"""
import os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import safe_commit as sc


def g(root, *a, env=None):
    r = subprocess.run(['git', '-C', root, '-c', 'safe.directory=*', '-c', 'user.name=t', '-c', 'user.email=t@t', *a],
                       capture_output=True, text=True, env=env)
    return r


def w(root, path, text):
    p = os.path.join(root, path); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f: f.write(text)


def rb(p):
    with open(p, 'rb') as f: return f.read()


def wb(p, b):
    with open(p, 'wb') as f: f.write(b)


def tree(root, rev='HEAD'):
    return set(g(root, 'ls-tree', '-r', '--name-only', rev).stdout.split())


def show(root, path, rev='HEAD'):
    return g(root, 'show', f'{rev}:{path}').stdout


class SafeCommit(unittest.TestCase):
    def setUp(self):
        self.r = tempfile.mkdtemp(prefix='safe_commit_test_')
        g(self.r, 'init', '-q', '-b', 'master')
        w(self.r, 'valuation/a.py', 'a1\n'); w(self.r, 'valuation/b.py', 'b1\n'); w(self.r, '.gitignore', 'ignored/\n')
        g(self.r, 'add', '-A'); g(self.r, 'commit', '-qm', 'init')

    def tearDown(self):
        shutil.rmtree(self.r, ignore_errors=True)

    def sc(self, paths, msg='m', **k):
        k.setdefault('verify', False)
        return sc.commit(paths, msg, root=self.r, **k)

    def test_exclude_narrows_globs_and_named_files_never_stages_alone(self):
        """2026-12-21 nightly: an unproven round set is left out (':(exclude)'), the rest saves; a lone exclude stages nothing."""
        w(self.r, 'valuation/runs/D1/AAA/supervisor.json', '{"x": 1}\n'); w(self.r, 'valuation/runs/D1/BBB/supervisor.json', '{"x": 2}\n')
        w(self.r, 'valuation/a.py', 'a2\n')
        x = ':(exclude)valuation/runs/D1/AAA/supervisor.json'
        self.assertTrue(self.sc([':(glob)valuation/runs/*/*/supervisor.json', x])['ok'])
        t = tree(self.r)
        self.assertEqual(('valuation/runs/D1/BBB/supervisor.json' in t, 'valuation/runs/D1/AAA/supervisor.json' in t), (True, False))
        self.assertEqual(show(self.r, 'valuation/a.py'), 'a1\n')
        h = g(self.r, 'rev-parse', 'HEAD').stdout
        self.sc([x])
        self.assertEqual((g(self.r, 'rev-parse', 'HEAD').stdout, 'valuation/runs/D1/AAA/supervisor.json' in tree(self.r)), (h, False))
        self.assertTrue(self.sc(['valuation/runs/D1/AAA/supervisor.json', 'valuation/a.py', x])['ok'])
        self.assertEqual(('valuation/runs/D1/AAA/supervisor.json' in tree(self.r), show(self.r, 'valuation/a.py')), (False, 'a2\n'))

    def test_stale_shared_index_does_not_drop_other_threads_files(self):
        """12-03 COHR case: thread A adds files; the shared index never learns of them; thread B commits its own file."""
        w(self.r, 'audit/m/x.py', 'x\n'); w(self.r, 'audit/m/y.py', 'y\n')
        stale = rb(os.path.join(self.r, '.git', 'index'))
        self.assertTrue(self.sc(['audit/m'])['ok'])
        wb(os.path.join(self.r, '.git', 'index'), stale)  # shared index back to before A's commit
        w(self.r, 'valuation/a.py', 'a2\n')
        r = self.sc(['valuation/a.py'])
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['changed'], [('M', 'valuation/a.py')])
        self.assertTrue({'audit/m/x.py', 'audit/m/y.py'} <= tree(self.r))
        # control: a plain commit from that stale index is what dropped them
        wb(os.path.join(self.r, '.git', 'index'), stale)
        g(self.r, 'add', 'valuation/b.py'); w(self.r, 'valuation/b.py', 'b2\n'); g(self.r, 'add', 'valuation/b.py')
        g(self.r, 'commit', '-qm', 'plain')
        self.assertFalse({'audit/m/x.py'} <= tree(self.r))

    def test_unfinished_merge_in_the_shared_index_still_saves_only_the_named_file(self):
        """The quick fill refuses an index that holds an unfinished merge; the plain read of HEAD takes over (2026-12-22)."""
        g(self.r, 'checkout', '-qb', 'o'); w(self.r, 'valuation/b.py', 'theirs\n'); g(self.r, 'commit', '-qam', 'o')
        g(self.r, 'checkout', '-q', 'master'); w(self.r, 'valuation/b.py', 'ours\n'); g(self.r, 'commit', '-qam', 'm'); g(self.r, 'merge', 'o')
        self.assertTrue(g(self.r, 'ls-files', '-u').stdout)
        w(self.r, 'valuation/a.py', 'a2\n')
        self.assertTrue(self.sc(['valuation/a.py'])['ok'])
        self.assertEqual((show(self.r, 'valuation/a.py'), show(self.r, 'valuation/b.py')), ('a2\n', 'ours\n'))

    def test_same_second_same_size_rewrite_is_committed(self):
        """12-09 flake: the shared index's stat cache copied with a fresh mtime hid a same-second rewrite of equal size."""
        S, p = 1_000_000_000, os.path.join(self.r, 'valuation/a.py')
        g(self.r, 'config', 'core.trustctime', 'false')
        os.utime(p, (S, S)); g(self.r, 'add', 'valuation/a.py'); os.utime(os.path.join(self.r, '.git', 'index'), (S, S))
        w(self.r, 'valuation/a.py', 'a2\n'); os.utime(p, (S, S))
        r = self.sc(['valuation/a.py'])
        self.assertEqual(r['changed'], [('M', 'valuation/a.py')], r)
        self.assertEqual(show(self.r, 'valuation/a.py'), 'a2\n')

    def test_stale_shared_index_does_not_revert_other_threads_edits(self):
        """11-30 ade16d7 case: a stale index entry would re-commit old text of a file this commit never named."""
        stale = rb(os.path.join(self.r, '.git', 'index'))
        w(self.r, 'valuation/b.py', 'b2 newer\n'); self.assertTrue(self.sc(['valuation/b.py'])['ok'])
        wb(os.path.join(self.r, '.git', 'index'), stale)
        w(self.r, 'valuation/a.py', 'a2\n')
        self.assertTrue(self.sc(['valuation/a.py'])['ok'])
        self.assertEqual(show(self.r, 'valuation/b.py'), 'b2 newer\n')

    def test_other_threads_staged_work_is_not_taken(self):
        w(self.r, 'valuation/b.py', 'half done\n'); g(self.r, 'add', 'valuation/b.py')  # another thread staged it
        w(self.r, 'valuation/a.py', 'a2\n')
        r = self.sc(['valuation/a.py'])
        self.assertTrue(r['ok']); self.assertEqual(show(self.r, 'valuation/b.py'), 'b1\n')

    def test_refuses_foreign_paths(self):
        """check() refuses a built change that holds a path the caller did not name."""
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(self.r, '.git', 'x.index'))
        base = g(self.r, 'rev-parse', 'HEAD').stdout.strip()
        g(self.r, 'read-tree', base, env=env)
        w(self.r, 'valuation/a.py', 'a2\n'); w(self.r, 'valuation/b.py', 'b2\n')
        g(self.r, 'add', 'valuation/a.py', 'valuation/b.py', env=env)
        ch = sc._changes(self.r, env, base)
        P = sc.check(self.r, ch, ['valuation/a.py'], [], env, base, verify=False)
        self.assertTrue(any('did not name' in p and 'valuation/b.py' in p for p in P), P)

    def test_refuses_unnamed_delete(self):
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(self.r, '.git', 'x.index'))
        base = g(self.r, 'rev-parse', 'HEAD').stdout.strip()
        g(self.r, 'read-tree', base, env=env); g(self.r, 'rm', '-q', '--cached', 'valuation/b.py', env=env)
        P = sc.check(self.r, sc._changes(self.r, env, base), ['valuation'], [], env, base, verify=False)
        self.assertTrue(any('delete' in p and 'valuation/b.py' in p for p in P), P)

    def test_file_off_disk_is_never_a_deletion(self):
        """runs_archive takes old run files off disk; a folder commit must not record that as a delete."""
        os.remove(os.path.join(self.r, 'valuation/b.py')); w(self.r, 'valuation/a.py', 'a2\n')
        r = self.sc(['valuation'])
        self.assertTrue(r['ok'], r); self.assertIn('valuation/b.py', tree(self.r))

    def test_ref_race_rebuilds_on_new_head(self):
        """Another commit lands between the build and the HEAD swap: retried on the new HEAD, both changes kept."""
        w(self.r, 'valuation/a.py', 'a2\n')
        def race(attempt):
            if attempt == 0:
                w(self.r, 'valuation/b.py', 'b-other\n')
                self.assertTrue(sc.commit(['valuation/b.py'], 'other thread', root=self.r, verify=False)['ok'])
        r = self.sc(['valuation/a.py'], _between=race)
        self.assertTrue(r['ok'], r); self.assertEqual(r['attempts'], 2)
        self.assertEqual(show(self.r, 'valuation/a.py'), 'a2\n'); self.assertEqual(show(self.r, 'valuation/b.py'), 'b-other\n')
        self.assertEqual(g(self.r, 'rev-list', '--count', 'HEAD').stdout.strip(), '3')

    def two_machines(self):
        """Run a save as machine A or B. Each keeps seeing its own HEAD, as two containers do on the shared folder; `land` makes one machine's HEAD the shared one."""
        from unittest import mock
        ref = os.path.join(self.r, '.git', 'refs', 'heads', 'master'); see = {k: rb(ref) for k in 'AB'}
        def on(k, f):
            wb(ref, see[k])
            with mock.patch.object(sc, '_me', lambda: k): out = f()
            see[k] = rb(ref); return out
        return on, see, ref

    def test_a_save_dropped_by_another_machine_comes_back(self):
        """2026-12-29 16:32Z: Nvidia's save was built on the commit before Vistra's and replaced it; Vistra's had answered ok."""
        on, see, ref = self.two_machines()
        def save(p, t): w(self.r, p, t); r = self.sc([p], msg=p); self.assertTrue(r['ok'], r); return r['sha']
        quiet = lambda: sc._rejoin_quietly(self.r)
        from unittest import mock
        with mock.patch.object(sc, '_rejoin_quietly', lambda root: []):   # neither can see the other yet
            v = on('A', lambda: save('valuation/a.py', 'vistra\n')); n = on('B', lambda: save('valuation/b.py', 'nvidia\n'))
        self.assertNotEqual(g(self.r, 'merge-base', '--is-ancestor', v, 'HEAD').returncode, 0)   # dropped
        lists = os.path.join(self.r, '.git', 'saves'); was = {f: rb(os.path.join(lists, f)) for f in os.listdir(lists)}
        a = on('A', quiet)
        for f, t in was.items(): wb(os.path.join(lists, f), t)
        b = on('B', quiet)   # both look at the same moment: B can't see A's join
        self.assertEqual(see['A'], see['B'])   # and make the same commit, so neither drops the other's
        self.assertEqual((a[0]['back'], b[0]['back'], a[0]['both']), (['valuation/a.py'], ['valuation/a.py'], []))
        for c in (v, n): self.assertEqual(g(self.r, 'merge-base', '--is-ancestor', c, 'HEAD').returncode, 0)
        self.assertEqual(show(self.r, 'valuation/a.py') + show(self.r, 'valuation/b.py'), 'vistra\nnvidia\n')
        self.assertEqual(g(self.r, 'status', '--porcelain').stdout, ''); self.assertEqual(sc.rejoin(self.r), [])

    def test_the_next_save_brings_a_dropped_one_back(self):
        """The machine whose save was dropped is gone: any later save on any machine brings it back, removed files included."""
        on, see, ref = self.two_machines(); from unittest import mock
        with mock.patch.object(sc, '_rejoin_quietly', lambda root: []):
            os.remove(os.path.join(self.r, 'valuation/b.py')); w(self.r, 'valuation/new.py', 'n\n')
            on('A', lambda: self.sc(['valuation/new.py'], deletes=['valuation/b.py'])); w(self.r, 'valuation/a.py', 'a2\n'); on('B', lambda: self.sc(['valuation/a.py']))
        self.assertIn('valuation/b.py', tree(self.r)); w(self.r, 'valuation/c.py', 'c\n'); self.assertTrue(on('B', lambda: self.sc(['valuation/c.py']))['ok'])
        self.assertEqual(tree(self.r), {'.gitignore', 'valuation/a.py', 'valuation/c.py', 'valuation/new.py'})

    def test_a_file_both_saved_keeps_the_later_version(self):
        on, see, ref = self.two_machines(); from unittest import mock
        def at(t, k, text):
            w(self.r, 'valuation/a.py', text)
            with mock.patch.dict(os.environ, {'GIT_COMMITTER_DATE': f'{t} +0000'}), mock.patch.object(sc, '_rejoin_quietly', lambda root: []): on(k, lambda: self.sc(['valuation/a.py']))
        at(1900000200, 'A', 'later\n'); at(1900000100, 'B', 'earlier\n')
        d = on('B', lambda: sc.rejoin(self.r)); self.assertEqual(d[0]['both'], ['valuation/a.py']); self.assertEqual(show(self.r, 'valuation/a.py'), 'later\n')

    def test_an_old_view_of_head_moves_forward_without_a_join(self):
        on, see, ref = self.two_machines(); w(self.r, 'valuation/a.py', 'a2\n'); on('A', lambda: self.sc(['valuation/a.py']))
        self.assertEqual(on('B', lambda: sc.rejoin(self.r)), []); self.assertEqual(see['A'], see['B'])

    def test_a_refused_or_unreadable_save_is_never_joined(self):
        """A build that lost the race was never a save; a list line cut short, or one whose commit has not arrived, waits and stops nothing."""
        os.makedirs(os.path.join(self.r, '.git/saves')); w(self.r, '.git/saves/X', f'1900000000 {"ab" * 20}\n1900000000 {"cd" * 9}')
        def race(k):
            if k == 0: w(self.r, 'valuation/b.py', 'other\n'); sc.commit(['valuation/b.py'], 'other', root=self.r, verify=False)
        w(self.r, 'valuation/a.py', 'a2\n'); self.assertTrue(self.sc(['valuation/a.py'], _between=race)['ok'])
        self.assertEqual(sc.rejoin(self.r), []); self.assertEqual(g(self.r, 'rev-list', '--count', '--all').stdout.strip(), '3')

    def test_trailer_and_nothing_to_commit(self):
        w(self.r, 'valuation/a.py', 'a2\n')
        r = self.sc(['valuation/a.py'], msg='a.py: change')
        self.assertIn(sc.TRAILER, g(self.r, 'log', '-1', '--format=%B').stdout)
        r2 = self.sc(['valuation/a.py'])
        self.assertTrue(r2['ok']); self.assertEqual(r2['changed'], [])

    def test_requires_paths_and_message(self):
        self.assertFalse(self.sc([], msg='m')['ok'])
        self.assertFalse(self.sc(['valuation/a.py'], msg='  ')['ok'])

    def test_precommit_runs_and_refuses_data_delete(self):
        """verify=True runs routines/precommit.py on the private index: a named delete of run data is still RULES 34."""
        w(self.r, 'valuation/runs/2026-12-01/ABC/result.json', '{}\n'); g(self.r, 'add', '-A'); g(self.r, 'commit', '-qm', 'run')
        r = self.sc([], deletes=['valuation/runs/2026-12-01/ABC/result.json'], verify=True)
        self.assertFalse(r['ok']); self.assertTrue(any('RULES 34' in p for p in r['problems']), r)
        self.assertIn('valuation/runs/2026-12-01/ABC/result.json', tree(self.r))

    def test_binary_file_is_committed(self):
        """12-16 INTC 11-24 case: a driver-model xlsx (bytes that are not UTF-8) crashed the own-choices read of HEAD and
        precommit's blob read. Added and then changed, through the CLI check and precommit."""
        p = 'valuation/runs/2026-11-24/INTC/driver_model_INTC.xlsx'
        for blob in (b'PK\x03\x04\xff\xfe\x00\x80binary', b'PK\x03\x04\xfa\x00\x9c\xffchanged'):
            w(self.r, p, ''); wb(os.path.join(self.r, p), blob)
            self.assertEqual(sc.own_choices_problems('m\n\nOwn choices: none', [p], root=self.r), [])
            r = self.sc([p], verify=True)
            self.assertTrue(r['ok'], r)
            self.assertEqual(subprocess.run(['git', '-C', self.r, 'show', f'HEAD:{p}'], capture_output=True).stdout, blob)

    def test_ignored_named_file_is_committed(self):
        """book_sync names data/trades.json, which .gitignore skips: a named file is still committed."""
        w(self.r, 'ignored/trades.json', '[]\n')
        self.assertTrue(self.sc(['ignored/trades.json'])['ok']); self.assertIn('ignored/trades.json', tree(self.r))

    def test_data_commit_uses_safe_commit(self):
        import nightly
        w(self.r, 'valuation/runs/2026-12-02/ABC/result.json', '{"t": 1}\n')
        w(self.r, 'valuation/b.py', 'other thread staged\n'); g(self.r, 'add', 'valuation/b.py')
        nightly.data_commit('2026-12-02', root=self.r)
        self.assertIn('valuation/runs/2026-12-02/ABC/result.json', tree(self.r))
        self.assertEqual(show(self.r, 'valuation/b.py'), 'b1\n')
        self.assertIn(sc.TRAILER, g(self.r, 'log', '-1', '--format=%B').stdout)

    def test_data_commit_saves_only_files_the_run_wrote(self):
        """2026-12-17: the save takes exactly the files the run recorded writing (write_log), never another thread's unsaved
        round edit (dirty when the run started) nor a changed file the run did not write."""
        import nightly
        w(self.r, 'valuation/runs/2026-12-02/OLD/result.json', '{"t": 0}\n'); g(self.r, 'add', '-f', '.'); g(self.r, 'commit', '-qm', 'base')
        w(self.r, 'valuation/runs/2026-12-02/OLD/result.json', '{"t": "other thread"}\n')  # unsaved before the run
        before = nightly.dirty_data_paths(self.r)
        self.assertIn('valuation/runs/2026-12-02/OLD/result.json', before)
        log = os.path.join(self.r, 'writes.log')
        w(self.r, 'valuation/runs/2026-12-02/OTHER/result.json', '{"t": 1}\n')  # written meanwhile by someone else
        w(self.r, 'valuation/runs/2026-12-02/OLD/result.json', '{"t": "other thread + nightly"}\n')  # run wrote on top of it
        w(self.r, 'valuation/runs/2026-12-02/NEW/result.json', '{"t": 2}\n')  # the run's own file
        real = os.path.realpath(self.r)
        with open(log, 'w') as f:
            f.write(''.join(os.path.join(real, p) + '\n' for p in ('valuation/runs/2026-12-02/OLD/result.json', 'valuation/runs/2026-12-02/NEW/result.json')))
        nightly.data_commit('2026-12-02', root=self.r, written_log=log, unsaved_before=before)
        t = tree(self.r)
        self.assertIn('valuation/runs/2026-12-02/NEW/result.json', t)
        self.assertNotIn('valuation/runs/2026-12-02/OTHER/result.json', t)
        self.assertEqual(show(self.r, 'valuation/runs/2026-12-02/OLD/result.json'), '{"t": 0}\n')
        self.assertEqual(rb(os.path.join(self.r, 'valuation/runs/2026-12-02/OLD/result.json')), b'{"t": "other thread + nightly"}\n')

    def test_named_path_that_holds_no_file_refuses(self):
        """2026-12-22: paths that matched no file answered ok, "nothing to commit", so the work looked saved."""
        w(self.r, 'valuation/a.py', 'a2\n'); w(self.r, 'ignored/x.txt', 'x\n'); w(self.r, 'deep/ignored/x.txt', 'x\n'); os.makedirs(os.path.join(self.r, 'empty'))
        h = g(self.r, 'rev-parse', 'HEAD').stdout
        for bad, why in (('a.py', 'no such file'), ('empty', 'holds no file'), ('deep', 'holds no file'), (':(glob)valuation/runs/*/*.json', 'holds no file'), ('valuation/*.txt', 'holds no file')):
            for paths, dry in (([bad], False), (['valuation/a.py', bad], False), (['valuation/a.py', bad], True)):
                r = self.sc(paths, named=True, dry=dry)
                self.assertFalse(r['ok'], (paths, r)); self.assertIn(why, r['problems'][0]); self.assertIn(repr(bad), r['problems'][0])
        self.assertIn('no such file', self.sc(['valuation/a.py'], deletes=['valuation/gone.txt'], named=True)['problems'][0])
        os.remove(os.path.join(self.r, 'valuation/b.py'))
        self.assertIn('--rm', self.sc(['valuation/b.py'], named=True)['problems'][0])
        self.assertEqual(g(self.r, 'rev-parse', 'HEAD').stdout, h)
        self.assertTrue(self.sc(['valuation/b.py'], deletes=['valuation/b.py'], named=True)['ok'])
        self.assertTrue(self.sc(['valuation'], named=True)['changed'])
        for same in (['valuation/a.py'], ['valuation'], [':(glob)valuation/*.py']): self.assertEqual(self.sc(same, named=True)['note'], 'nothing to commit')
        self.assertTrue(self.sc(['ignored/x.txt'], named=True)['changed'])
        self.assertTrue(self.sc([':(glob)valuation/runs/*/*.json'])['ok'])  # the nightly's globs may be empty

    def test_cli_refuses_a_path_that_does_not_exist(self):
        r = subprocess.run([sys.executable, os.path.join(HERE, 'safe_commit.py'), '--dry-run', '-m', 'x\n\nOwn choices: none', 'valuation/not_there.txt'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout); self.assertIn('no such file', r.stderr)

    def test_cli_refuses_commit_all(self):
        self.assertEqual(sc.main(['-am', 'msg']), 2)
        self.assertEqual(sc.main(['-a', '-m', 'msg']), 2)


class Hook(unittest.TestCase):
    def test_plain_commit_refused_by_hook(self):
        env = dict(os.environ); env.pop('SAFE_COMMIT', None)
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'routines', 'precommit.py'), '--hook'], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 1); self.assertIn('safe_commit.py', r.stderr)

    def test_hook_text_passes_flag(self):
        sys.path.insert(0, os.path.join(ROOT, 'routines')); import git_hooks
        self.assertIn('precommit.py" --hook', git_hooks.HOOK)

    def test_pack_later(self):
        """After a save of the project itself the pack starts in the background; a save elsewhere starts none, and a pack that can't start stops nothing."""
        import tempfile, safe_commit as S
        from unittest import mock
        with mock.patch.object(S.subprocess, 'Popen') as P:
            S._pack_later(tempfile.mkdtemp()); P.assert_not_called()
            S._pack_later(S.ROOT); self.assertEqual(P.call_args[0][0][1:], [os.path.join(S.HERE, 'pack_repo.py'), '--at-least']); self.assertTrue(P.call_args[1]['start_new_session'])
            P.side_effect = OSError('no'); S._pack_later(S.ROOT)

    def test_own_test_first(self):
        """A script whose own test fails, or hangs, is not saved; one with a passing test or none is."""
        import tempfile, safe_commit as S
        d = tempfile.mkdtemp(); os.mkdir(os.path.join(d, 'v'))
        for n, body in (('good', 'print(1)'), ('bad', "print('case 3 failed'); raise SystemExit(1)"), ('slow', 'import time; time.sleep(9)')): open(f'{d}/v/{n}.py', 'w').close(); open(f'{d}/v/test_{n}.py', 'w').write(body)
        self.assertEqual(S.test_problems(['v/good.py', 'v/test_good.py', 'v/none.py', 'v/data.json', ':(glob)v/*.py'], d), [])
        for p in ('v/bad.py', 'v/test_bad.py'): P = S.test_problems(['v/good.py', p], d); self.assertEqual(len(P), 1); self.assertIn('case 3 failed', P[0])
        w = lambda n, x: open(f'{d}/v/{n}.py', 'w').write(x); g = lambda *a: subprocess.run(['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True); g('init', '-q')
        w('user', 'import os, good'); w('test_user', "print('user broke'); raise SystemExit(1)"); w('bare', 'x = 1'); w('test_bare', 'def test_x(): assert False'); g('add', '.'); g('commit', '-qm', 'x')
        P = S.test_problems(['v/good.py'], d); self.assertEqual(len(P), 1); self.assertIn('v/test_user.py, the test of a script that uses this one', P[0]); self.assertIn('user broke', P[0])  # pick_check.py and decision_proof.py, 2026-12-29
        w('user', 'import os, good  # mid-edit'); self.assertEqual(S.test_problems(['v/good.py'], d), [])  # someone is changing it: theirs
        self.assertIn('assert False', S.test_problems(['v/bare.py'], d)[0])  # a file of bare test functions runs them
        was, S.TEST_S = S.TEST_S, .5
        try: self.assertIn('still running', S.test_problems(['v/slow.py'], d)[0])
        finally: S.TEST_S = was

    def test_vgit_refuses_add(self):
        r = subprocess.run(['sh', os.path.join(HERE, 'vgit.sh'), 'add', 'valuation/x.py'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1); self.assertIn('refused', r.stderr)

    def test_vgit_commit_all_refused(self):
        r = subprocess.run(['sh', os.path.join(HERE, 'vgit.sh'), 'commit', '-am', 'x'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2); self.assertIn('COMMIT REFUSED', r.stderr)


if __name__ == '__main__':
    import side_by_side
    def own(t):  # each test has its own repository, so its own process too
        def go():
            r = unittest.TextTestRunner(verbosity=0).run(t); sys.exit(not (r.wasSuccessful() and r.testsRun == 1))
        return t.id(), go
    T = [t for c in (SafeCommit, Hook) for t in unittest.defaultTestLoader.loadTestsFromTestCase(c)]
    side_by_side.run([own(t) for t in T]); print(f'{len(T)} tests passed')

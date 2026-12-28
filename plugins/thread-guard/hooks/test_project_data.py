"""Tests for a project's own data in data_delete_check.py (project_cfg.py data_paths, data_roots): python3 plugins/thread-guard/hooks/test_project_data.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import importlib, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)

with tempfile.TemporaryDirectory() as T:
    os.environ.update(THREAD_GUARD_SHARED=T, THREAD_GUARD_LOG_DIR=T + '/logs')
    import project_cfg as C, data_delete_check as D
    no = lambda cmd, tool='Bash', cwd='/home/claude': D.check(tool, {'command': cmd}, cwd)
    DEV = 'mcp__remote-devices__device_bash'

    # no settings: nothing of this is data, and his computer's shell is not read (Portfolio Management as before)
    assert D.data_paths() == [] and D.data_roots() == [] and D.OWN == []
    assert not no('rm -rf /home/claude/jayhawk-ff/archive/2026/w3') and not no('rm -rf $HOME/mnt/jayhawk-ff/archive', DEV, None)
    assert no('rm -rf /mnt/project-files/valuation/runs/2026-12-01'), 'the built-in data stays guarded'
    assert D.check('Write', {'file_path': '/home/claude/x.json', 'content': ''}) is None

    json.dump({'data_paths': ['jayhawk-ff/archive', 'jayhawk-ff/backend/data', 'kalshi-prop-bot/data', 'book-odds-*', 'book-odds/*.json', '*', '/', 'a b', 7],
               'data_roots': ['jayhawk-ff', 'kalshi-prop-bot', 'bad/name']}, open(C.path(), 'w'))
    D = importlib.reload(D)
    assert D.data_paths() == ['jayhawk-ff/archive', 'jayhawk-ff/backend/data', 'kalshi-prop-bot/data', 'book-odds-*', 'book-odds/*.json'], D.data_paths()
    assert D.data_roots() == ['jayhawk-ff', 'kalshi-prop-bot']

    refused = ['rm /home/claude/jayhawk-ff/archive/2026/w3/candles.json', 'rm -rf /home/claude/jayhawk-ff/archive', 'rm -rf /home/claude/jayhawk-ff',
               'rm -r /home/claude/jayhawk-ff/backend', 'cd /home/claude/jayhawk-ff && rm -rf archive/2026/w3', 'cd /home/claude/jayhawk-ff/archive && rm -rf *',
               'find /home/claude/jayhawk-ff/backend/data -name "*.csv" -delete', 'truncate -s 0 /home/claude/kalshi-prop-bot/data/x.db',
               'mv /home/claude/jayhawk-ff/archive/2026/w3 /tmp/gone', ': > /home/claude/kalshi-prop-bot/data/x.json',
               'python3 -c "import shutil; shutil.rmtree(\'/home/claude/jayhawk-ff/archive/2026\')"',
               'rm /mnt/project-files/book-odds/nba_drift_rows.json', 'git -C /home/claude/jayhawk-ff clean -fdx']
    for c in refused: assert no(c), c
    passes = ['rm /home/claude/jayhawk-ff/backend/app/old.py', 'rm /mnt/project-files/book-odds/books_nba.txt', 'rm -rf /tmp/scratch/jayhawk-ff/archive',
              'ls /home/claude/jayhawk-ff/archive', 'cat /home/claude/jayhawk-ff/archive/2026/w3/candles.json > /tmp/copy.json',
              'cp /home/claude/jayhawk-ff/archive/2026/w3/candles.json /tmp/', 'python3 fetch.py >> /home/claude/jayhawk-ff/archive/2026/w3/log.txt',
              'rm -rf /home/claude/portfolio-management/x', 'grep -r "rm -rf archive" /home/claude/jayhawk-ff/backend/app']
    for c in passes: assert not no(c), c

    # his computer: the same names behind a folder this machine does not know
    for c in ('rm -rf $HOME/mnt/jayhawk-ff/archive/2026/w3', 'rm ~/book-odds-2026-12-28/espn_props.json', 'cd $HOME/mnt/jayhawk-ff && rm -rf backend/data/kalshi/ingame',
              'truncate -s 0 "$HOME/mnt/kalshi-prop-bot/data/market_recorder.db"', 'rm -rf $HOME/mnt/jayhawk-ff'):
        assert no(c, DEV, None), c
    for c in ('ls $HOME/mnt/jayhawk-ff/archive', 'rm $HOME/mnt/jayhawk-ff/.git/index.lock', 'cd $HOME/mnt/jayhawk-ff && git status'):
        assert not no(c, DEV, None), c
    assert no('python3 f.py > $HOME/mnt/jayhawk-ff/archive/2026/w3/c.json', DEV, None), 'on his computer a > may write over a file'
    assert not no('set -o noclobber; python3 f.py > $HOME/mnt/jayhawk-ff/archive/2026/w3/c.json', DEV, None), 'the shell itself refuses to write over'
    assert no('set -o noclobber; python3 f.py >| $HOME/mnt/jayhawk-ff/archive/2026/w3/c.json', DEV, None)
    assert 'download for studies' in no('rm -rf /home/claude/jayhawk-ff/archive')

    # Write over a data file that is there; a new file beside it passes
    old = T + '/jayhawk-ff/archive/2026/w1'; os.makedirs(old); open(old + '/candles.json', 'w').write('[]')
    assert D.check('Write', {'file_path': old + '/candles.json', 'content': '[]'}) and not D.check('Write', {'file_path': old + '/candles_v2.json', 'content': '[]'})
    assert not D.check('Write', {'file_path': T + '/notes.md', 'content': 'x'})
    assert no(f'python3 fetch.py > {old}/candles.json'), 'written over, not only emptied'
    assert not no(f'python3 fetch.py > {old}/candles_v2.json'), 'a new file in the data folder'
print('ok')

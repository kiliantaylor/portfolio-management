"""Tests for settings_repo.py: python3 plugins/thread-guard/hooks/test_settings_repo.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import settings_repo as S

OLD, NEW = 'portfolio-management-settings', 'portfolio-management'


def copy(home, folder, url):
    d = f'{home}/user/{folder}'; os.makedirs(d)
    subprocess.run(['git', 'init', '-q', d], check=True); subprocess.run(['git', '-C', d, 'remote', 'add', 'origin', url], check=True)
    return d


with tempfile.TemporaryDirectory() as T:
    assert S.folders(T) == [] and S.repo(T) == 'kiliantaylor/' + OLD, 'no copy: the name GitHub sends on'
    for n, (folder, url, want) in enumerate([(OLD, f'https://github.com/kiliantaylor/{OLD}', OLD), (NEW, f'https://github.com/kiliantaylor/{NEW}', NEW),
                                             (NEW, f'https://x:y@github.com/kiliantaylor/{NEW}.git', NEW), (OLD, f'git@github.com:kiliantaylor/{NEW}.git', NEW),
                                             (NEW, f'https://github.com/kiliantaylor/{OLD}', OLD),   # the project still lists the old name
                                             ('project-management', 'https://github.com/kiliantaylor/project-management', 'project-management'),
                                             (NEW, 'https://github.com/someone/portfolio-management', OLD)]):   # not his
        h = f'{T}/h{n}'; d = copy(h, folder, url)
        assert S.folders(h) == [d] and S.name(h) == want, (folder, url, S.name(h))
        assert S.url(h) == f'https://github.com/kiliantaylor/{want}'
    os.makedirs(f'{T}/bare/user/{NEW}'); assert S.folders(f'{T}/bare') == [], 'a folder that is no copy'

# no check names the repo by itself: under the other name it would stop working without a word
bad = [f'{f}:{i}' for f in sorted(os.listdir(HERE)) if f.endswith('.py') and not f.startswith('test_') and f not in ('settings_repo.py', 'audit_eval.py')
       for i, l in enumerate(open(os.path.join(HERE, f), encoding='utf-8'), 1) if re.search(S.ANY, l)]
assert not bad, 'use settings_repo.py: ' + ', '.join(bad)
# the project's scripts use their own copy of the file
P = '/mnt/project-files/valuation/settings_repo.py'
if os.path.isfile(P): assert open(P).read() == open(S.__file__).read(), P + ' differs from the plugin\'s'
print('settings_repo tests passed')

"""The settings repo's name and its folder on this machine, in one place.

Kilian renamed the repo to portfolio-management (2026-12-24; he had asked for project-management first, so that name is known too). A thread that started before the rename keeps the old name: its folder is called that and its
GitHub access is granted under it, while a later thread has the new one. So the name is read from the thread's own copy, never written into a check.
The plugin (hooks/settings_repo.py) and the project (valuation/settings_repo.py) hold the same file; the test fails when the two differ.
Tests: python3 plugins/thread-guard/hooks/test_settings_repo.py
"""
import glob, os, re

OWNER = 'kiliantaylor'
NAMES = ('portfolio-management', 'portfolio-management-settings', 'project-management')
ANY = '(?:' + '|'.join(map(re.escape, NAMES)) + ')'   # either name, for a pattern
URL = re.compile(rf'github\.com[/:]{OWNER}/({ANY})(?:\.git)?/?\s*$', re.M | re.I)


def folders(home='/home'):
    """This machine's copies of the repo, under either name."""
    return [d for n in NAMES for d in sorted(glob.glob(f'{home}/*/{n}')) if os.path.isdir(os.path.join(d, '.git'))]


def name(home='/home'):
    """The name this thread's copy came under. With no copy, the old one: GitHub sends it on to the new, and not the other way round."""
    for d in folders(home):
        try:
            with open(os.path.join(d, '.git', 'config'), encoding='utf-8') as f: m = URL.search(f.read())
        except OSError: continue
        if m: return m[1].lower()
    return NAMES[1]


def repo(home='/home'): return f'{OWNER}/{name(home)}'
def url(home='/home'): return 'https://github.com/' + repo(home)

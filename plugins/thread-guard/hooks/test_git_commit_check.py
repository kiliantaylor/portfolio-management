"""Tests for git_commit_check.py.  python3 plugins/thread-guard/hooks/test_git_commit_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from git_commit_check import check

B = lambda c, cwd='/home/user': check('Bash', {'command': c}, cwd)

REFUSED = [
    'cd /mnt/project-files && git add -A && git commit -m x',
    'git -C /mnt/project-files commit -am "x"',
    'git -c safe.directory=* -C /mnt/project-files add valuation/a.py',
    'cd /mnt/project-files/valuation; git commit -m x -- a.py',
    'git -C /mnt/attach/project-files commit-tree abc -p HEAD',
    'git -C /mnt/project-files update-ref HEAD abc',
    'git -C /mnt/project-files reset --hard HEAD',
    'git -C /mnt/project-files stash',
]
ALLOWED = [
    'git -C /mnt/project-files log --oneline -5',
    'git -C /mnt/project-files status --short',
    'git -C /mnt/project-files diff HEAD -- valuation/a.py',
    'python3 /mnt/project-files/valuation/safe_commit.py -m "x" valuation/a.py',
    'sh /mnt/project-files/valuation/vgit.sh commit -m "x" -- valuation/a.py',
    'cd /home/user/portfolio-management-settings && git add -A && git commit -m x',
    'git -C /mnt/project-files reset -q HEAD -- valuation/a.py',
    'git -C /mnt/project-files stash list',
]


def test():
    for c in REFUSED: assert B(c), c
    for c in ALLOWED: assert not B(c), c
    assert B('git commit -m x', cwd='/mnt/project-files/valuation')  # shell already inside the folder
    assert not B('git commit -m x', cwd='/home/user/portfolio-management-settings')
    assert not check('Edit', {'command': 'git -C /mnt/project-files commit'})
    print('git_commit_check tests passed')


if __name__ == '__main__':
    test()

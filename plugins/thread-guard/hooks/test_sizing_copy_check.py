"""Tests for sizing_copy_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_sizing_copy_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sizing_copy_check as h
B = lambda c, cwd='/home/user': h.check('Bash', {'command': c}, cwd)
for c in ('cp -r /mnt/project-files /tmp/pf', 'cp -a /mnt/project-files/valuation /tmp/x/valuation',
          'mkdir -p /tmp/s && cp -R /mnt/project-files/valuation/ /tmp/s/', 'rsync -a /mnt/project-files/ /tmp/copy/',
          'rsync -a --exclude runs /mnt/project-files/valuation /tmp/copy', 'cd /mnt/project-files && cp -r valuation /tmp/v',
          'cd /mnt/project-files/valuation && cp -r runs/2026-11-30 /tmp/r', 'cp -r /mnt/project-files/valuation/data /tmp/d',
          'tar cf - -C /mnt/project-files valuation | tar xf - -C /tmp/x', 'tar -czf /tmp/v.tgz /mnt/project-files/valuation',
          'git clone /mnt/project-files /tmp/pf', 'cd /mnt/project-files && git worktree add /tmp/wt',
          'cp -r /mnt/attach/project-files/live /tmp/live',
          "python3 -c \"import shutil; shutil.copytree('/mnt/project-files/valuation', '/tmp/v')\"",
          'cd /tmp/pf/valuation && python3 review.py 2026-11-30', 'python3 /tmp/scratch/copy/valuation/allocate.py 2026-11-30',
          'VT_X=1.2 python3 /tmp/s/valuation/review.py 2026-12-01', 'python3 /tmp/x/valuation/vol_target.py'):
    assert B(c), c
for c in ('python3 /mnt/project-files/valuation/sizing_dry.py 2026-12-01 --x 1.2 --diff',
          'python3 /mnt/project-files/valuation/review.py 2026-12-01', 'cd /mnt/project-files/valuation && python3 review.py 2026-12-01',
          'cp /mnt/project-files/valuation/data/review_settings.json /tmp/rs.json',
          'cp -r /mnt/project-files/valuation/runs/2026-11-30/NVDA /tmp/nvda', 'cp -r /tmp/a /tmp/b',
          'cat /mnt/project-files/valuation/review.py | head', 'grep -n x /mnt/project-files/valuation/allocate.py',
          'cd /home/user/portfolio-management-settings && git clone https://github.com/x/y', 'ls /mnt/project-files/valuation',
          'rsync -a /tmp/overlay/ /tmp/other/'):
    assert B(c) is None, c
assert h.check('Edit', {'file_path': '/tmp/x/valuation/review.py'}) is None
_x = 'cp -r /mnt/project-files/valuation /tmp/v'
assert B(_x) and B('(cd /mnt/project-files && cp -r valuation /tmp/v)') and B("python3 - <<'E'\nimport shutil\nshutil.copytree('/mnt/project-files/valuation', '/tmp/v')\nE")
assert B("cat > /tmp/zq/n.md <<'E'\n" + _x + "\nshutil.copytree('/mnt/project-files/valuation', '/tmp/v')\nE") is None  # a note that names the copy (2026-12-22)
assert B("cat > /tmp/zq/c.py <<'E'\nimport shutil\nshutil.copytree('/mnt/project-files/valuation', '/tmp/v')\nE") and B("cat > /tmp/zq/c.sh <<'E'\n" + _x + "\nE")  # a script for a later run
print('sizing_copy_check tests passed')

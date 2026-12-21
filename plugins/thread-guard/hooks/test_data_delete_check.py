"""Tests for data_delete_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_data_delete_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data_delete_check as h
B = lambda c: h.check('Bash', {'command': c})
for c in ('rm -rf /mnt/project-files/valuation/runs/2026-11-20/NVDA', 'cd /mnt/project-files/valuation && rm runs/2026-11-20/T/result.json',
          'git rm valuation/scoring/scorecard.json', 'find /mnt/project-files/valuation/runs -name "agent_*.json" -delete',
          "python3 -c \"import os; os.remove('/mnt/project-files/valuation/data/preprint_log.json')\"", 'rm valuation/forecast_log.csv',
          'rm /mnt/project-files/valuation/data/trades.json', 'unlink runs/2026-11-24/AMAT/driver_model_AMAT.xlsx'):
    assert B(c), c
for c in ('rm -rf /tmp/x', 'ls valuation/runs/2026-11-20', 'cat valuation/data/trades.json', 'rm /mnt/project-files/valuation/report.html',
          'python3 /mnt/project-files/routines/runs_archive.py --apply', 'python3 /mnt/project-files/routines/prune.py --apply',
          'rm -f /tmp/scratch/runs_copy.txt && ls valuation/runs'):
    assert B(c) is None, c
assert h.check('Edit', {'file_path': '/mnt/project-files/valuation/runs/x/result.json'}) is None
print('data_delete_check tests passed')

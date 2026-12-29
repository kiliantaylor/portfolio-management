"""Sizing scripts run only from the project folder (RULES 37, Kilian 2026-12-01: "don't let this happen ever again", after a
thread copied the project folder to scratch for a slow sizing dry run instead of the 5-second sizing_dry.py).

The 2026-12-01 settings-repo hook (sizing_copy_check.py) never ran in project threads (repo hooks don't load there), so the
check lives in the scripts themselves: allocate, review, vol_target, swap_test, fill_intake, tax_harvest, optimize and
build_report call check(__file__) at import, and refuse when the file is not the one /mnt/project-files/valuation/ points to,
i.e. a copy, however the copy was made. The live job (GitHub Actions links /mnt/project-files to its slice) and
sizing_dry.py (runs the real files) pass. Dry runs: python3 /mnt/project-files/valuation/sizing_dry.py D ...
Tests: python3 test_home_guard.py
"""
import os, sys

HOME = '/mnt/project-files/valuation'


def ok(path):
    """True when path is the project copy of its script (same file as HOME/<name>)."""
    real = os.path.realpath(path)
    return real == os.path.realpath(os.path.join(HOME, os.path.basename(path)))


def check(path):
    if ok(path): return
    sys.exit(f'REFUSED (RULES 37): {path} is not the project folder\'s {os.path.basename(path)} (a copy). Sizing dry runs use '
             f'python3 {HOME}/sizing_dry.py D [--set KEY=VALUE ...] [--x X] [--allocate] [--live] [--diff]; if it cannot do '
             'what you need, extend sizing_dry.py. No override.')

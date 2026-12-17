#!/usr/bin/env python3
"""Tests for check_change_gate.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_check_change_gate.py)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_change_gate as G

R = 'kiliantaylor/portfolio-management-settings'
MERGE = f'gh api -X PUT repos/{R}/pulls/7/merge -f merge_method=squash'
REPLAY = 'Replay: 100 items replayed; 92 went out at the time; 5 of those refused now'


def fake(files, body):
    def gh(path):
        return files if '/files' in path else {'body': body}
    return gh


chk = {'filename': 'plugins/thread-guard/hooks/found_work_check.py', 'patch': '+x = 1'}
allow = {'filename': 'plugins/thread-guard/hooks/test_found_work_check.py', 'patch': "+assert c.check(MC, ok, V) is None"}
refuse_only = {'filename': 'plugins/thread-guard/hooks/test_found_work_check.py', 'patch': "+assert c.check(MC, bad, V)"}
readme = {'filename': 'README.md', 'patch': '+docs'}
# refused: a check change with no allow-tests, or no replay in the description
assert 'no allow-tests' in G.check('Bash', {'command': MERGE}, fake([chk, refuse_only], REPLAY))
assert 'no replay' in G.check('Bash', {'command': MERGE}, fake([chk, allow], 'Tests pass.'))
# allowed: allow-tests plus the replay line; a PR that changes no check; other commands
assert G.check('Bash', {'command': MERGE}, fake([chk, allow], 'What\n\n' + REPLAY)) is None
assert G.check('Bash', {'command': MERGE}, fake([readme], '')) is None
assert G.check('Bash', {'command': MERGE}, fake([allow], '')) is None          # tests alone are not a check change
assert G.check('Bash', {'command': 'gh api repos/x/y/pulls/7'}, fake([chk], '')) is None
assert G.check('Bash', {'command': 'ls'}) is None and G.check('Read', {'file_path': 'x'}) is None
# a PR read failure says so instead of passing silently
def boom(path): raise RuntimeError('network')
assert 'could not read PR 7' in G.check('Bash', {'command': MERGE}, boom)
# project commits: a check script travels with its test file
assert G.check('Bash', {'command': 'sh valuation/vgit.sh commit -m "x" -- valuation/carry_check.py'})
assert G.check('Bash', {'command': 'sh valuation/vgit.sh commit -m "x" -- valuation/carry_check.py valuation/test_carry_check.py'}) is None
assert G.check('Bash', {'command': 'sh valuation/vgit.sh commit -m "x" -- valuation/RULES.md'}) is None
assert G.check('Bash', {'command': 'python3 valuation/safe_commit.py -m "x" valuation/test_carry_check.py'}) is None
assert G.check('Bash', {'command': 'python3 valuation/carry_check.py CRDO'}) is None   # running a check is not a commit
print('check_change_gate tests passed')

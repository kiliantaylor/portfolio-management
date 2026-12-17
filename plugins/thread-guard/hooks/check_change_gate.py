#!/usr/bin/env python3
"""A check change ships with proof that it lets legitimate work through, not only that it refuses bad work (Kilian 2026-12-17:
"for all fixes that i ask you to implement by the way it is also important that you avoid false positives as much as false
negatives, hitting blocks unnecessarily slows down work for no reason").

PreToolUse on Bash, no override:
  - merging a pull request (gh api ... /pulls/N/merge) that changes a thread-guard check (plugins/thread-guard/hooks/*.py other
    than tests) is refused unless the same PR
      1. adds allow-assertions to a test file (an added line in a test_*.py asserting that something passes: "is None",
         "assert not ", "== []" or a check(...) named for passing), and
      2. its description carries the replay of real project traffic: a line "Replay: N items replayed; M went out at the time;
         K of those refused now" as replay.py prints it, so the number of legitimate items it would refuse is on record.
  - a project-folder commit (vgit.sh commit / safe_commit.py) that names a check script (valuation/*_check.py) is refused
    unless it also names a test file for it (test_*.py), so allow-tests travel with the change.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_check_change_gate.py
"""
import json, re, subprocess, sys

MERGE = re.compile(r'\bgh\s+api\b[^\n]*?\brepos/([\w.-]+/[\w.-]+)/pulls/(\d+)/merge\b')
CHECK_FILE = re.compile(r'^plugins/thread-guard/hooks/(?!test_)[\w-]+\.py$')
TEST_FILE = re.compile(r'(?:^|/)test_[\w-]+\.py$')
ALLOW_LINE = re.compile(r'^\+(?!\+).*(?:\bis None\b|\bassert not\b|==\s*\[\]|\ballow|\bpasses\b|\bpass\b)', re.M)
REPLAY = re.compile(r'Replay:\s*\d+ items replayed; \d+ went out at the time; \d+ of those refused now', re.I)
COMMIT = re.compile(r'(?:vgit\.sh\s+commit|safe_commit\.py)\b')
VAL_CHECK = re.compile(r'(?:^|[\s/])(?:valuation/)?(?!test_)([\w-]+_check)\.py\b')


def _gh(path):
    r = subprocess.run(['gh', 'api', path], capture_output=True, text=True, timeout=20)
    if r.returncode: raise RuntimeError(r.stderr.strip()[:200])
    return json.loads(r.stdout)


def merge_problem(repo, n, gh=_gh):
    files, page = [], 1
    while True:
        batch = gh(f'repos/{repo}/pulls/{n}/files?per_page=100&page={page}')
        files += batch
        if len(batch) < 100: break
        page += 1
    if not any(CHECK_FILE.match(f.get('filename', '')) for f in files): return None
    miss = []
    if not any(TEST_FILE.search(f.get('filename', '')) and ALLOW_LINE.search(f.get('patch') or '') for f in files):
        miss.append('no allow-tests: add test lines asserting that legitimate inputs pass (is None, assert not ..., == [])')
    body = (gh(f'repos/{repo}/pulls/{n}') or {}).get('body') or ''
    if not REPLAY.search(body):
        miss.append('no replay of real traffic in the description: run python3 plugins/thread-guard/hooks/replay.py on recent '
                    'session logs, fix each wrongful refusal, and paste its "Replay: ..." summary line into the PR description')
    if not miss: return None
    return ('ALLOW-TESTS FIRST (Kilian 2026-12-17 "avoid false positives as much as false negatives, hitting blocks unnecessarily '
            f'slows down work for no reason"): PR {n} changes a check but has ' + '; '.join(miss) + '. No override.')


def commit_problem(cmd):
    if not COMMIT.search(cmd): return None
    names = set(VAL_CHECK.findall(cmd))
    if not names: return None
    tests = set(re.findall(r'test_([\w-]+)\.py', cmd))
    lacking = sorted(n for n in names if n not in tests and n.replace('_check', '') not in tests)
    if not lacking: return None
    return ('ALLOW-TESTS FIRST (Kilian 2026-12-17 "avoid false positives as much as false negatives"): this commit changes '
            + ', '.join(f'{n}.py' for n in lacking) + ' without its test file. Add tests that legitimate inputs pass (and bad ones '
            'are refused) and commit them in the same commit. No override.')


def check(tool, inp, gh=_gh):
    if tool != 'Bash': return None
    cmd = str(inp.get('command') or '')
    m = MERGE.search(cmd)
    if m:
        try: return merge_problem(m.group(1), m.group(2), gh)
        except Exception as e:
            return f'ALLOW-TESTS FIRST: could not read PR {m.group(2)} to check its tests and replay ({e}); try again.'
    return commit_problem(cmd)


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'check_change_gate error: {e}\n')

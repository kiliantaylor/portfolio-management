#!/usr/bin/env python3
"""A check change ships with proof that it lets legitimate work through, not only that it refuses bad work (Kilian 2026-12-17:
"for all fixes that i ask you to implement by the way it is also important that you avoid false positives as much as false
negatives, hitting blocks unnecessarily slows down work for no reason").

PreToolUse on Bash, no override:
  - merging a pull request (gh api ... /pulls/N/merge) that changes a thread-guard check (plugins/thread-guard/hooks/*.py other
    than tests) runs the proof itself, on the PR's own code (downloaded at its head commit, and at its base for comparison):
      1. every check file the PR changes has its test file (test_<name>.py) changed in the same PR;
      2. every test file of the plugin passes at the head commit (allow and refuse cases alike; a test file another test runs
         by name is run through that test); any failure refuses the merge;
      3. replay.py replays real traffic through the head's checks and the base's: this session's record (posts, cards,
         hand-offs, commands) and the project-wide traffic since the old checks went live, which the merging session reads
         from the server first (every active thread and the project chat; server_traffic.py says what counts as read, and
         the gate lists what is still unread): a check that errors refuses the merge, and every item that went out at the time and the head now refuses but
         the base did not is a new refusal. The PR description must carry "Replay new refusals: K" with K exactly that count,
         so its author has seen and kept each one (the refusal message lists them).
  - a project-folder commit (vgit.sh commit / safe_commit.py) that names a check script (valuation/*_check.py) is refused
    unless it also names a test file for it (test_*.py), so allow-tests travel with the change.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_check_change_gate.py
"""
import glob, io, json, os, re, subprocess, sys, tarfile, tempfile

MERGE = re.compile(r'\bgh\s+api\b[^\n]*?\brepos/([\w.-]+/[\w.-]+)/pulls/(\d+)/merge\b')
CHECK_FILE = re.compile(r'^plugins/thread-guard/hooks/(?!test_)[\w-]+\.py$')
TEST_FILE = re.compile(r'(?:^|/)test_[\w-]+\.py$')
NEW_LINE = re.compile(r'Replay new refusals:\s*(\d+)', re.I)
HOOKS = 'plugins/thread-guard/hooks'
LOGS = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')
COMMIT = re.compile(r'(?:vgit\.sh\s+commit|safe_commit\.py)\b')
VAL_CHECK = re.compile(r'(?:^|[\s/])(?:valuation/)?(?!test_)([\w-]+_check)\.py\b')


def _gh(path):
    r = subprocess.run(['gh', 'api', path], capture_output=True, text=True, timeout=30)
    if r.returncode: raise RuntimeError(r.stderr.strip()[:200])
    return json.loads(r.stdout)


def _fetch(repo, sha, dest):
    """The repository at commit sha, unpacked into dest; returns its hooks folder."""
    r = subprocess.run(['gh', 'api', f'repos/{repo}/tarball/{sha}'], capture_output=True, timeout=60)
    if r.returncode: raise RuntimeError(r.stderr.decode(errors='replace').strip()[:200])
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        t.extractall(dest, filter='data')
    top = [d for d in os.listdir(dest) if os.path.isdir(os.path.join(dest, d))]
    return os.path.join(dest, top[0], HOOKS) if len(top) == 1 else None


def _env(tmp):
    e = dict(os.environ, THREAD_GUARD_LOG_DIR=os.path.join(tmp, 'logs'), THREAD_GUARD_GATE='1')   # tests never write this session's log
    e.pop('PYTHONPATH', None)
    return e


def run_tests(hooks, tmp):
    """Names of the plugin's test files that fail at this commit (a test file another test file runs by name is left to it)."""
    tests = sorted(glob.glob(os.path.join(hooks, 'test_*.py')))
    src = {t: open(t, encoding='utf-8', errors='replace').read() for t in tests}
    inner = {t for t in tests if any(os.path.basename(t) in v for u, v in src.items() if u != t)}
    bad = []
    for t in tests:
        if t in inner: continue
        try:
            r = subprocess.run([sys.executable, t], cwd=hooks, capture_output=True, text=True, timeout=240, env=_env(tmp))
            if r.returncode: bad.append(f'{os.path.basename(t)} ({(r.stderr or r.stdout).strip().splitlines()[-1][:120] if (r.stderr or r.stdout).strip() else "exit " + str(r.returncode)})')
        except subprocess.TimeoutExpired: bad.append(f'{os.path.basename(t)} (timed out)')
    return bad


def _replay(hooks, replay_py, logs, tmp, tag):
    out = os.path.join(tmp, f'replay-{tag}.json')
    script = os.path.join(hooks, '_gate_replay.py')
    with open(replay_py, encoding='utf-8') as f, open(script, 'w', encoding='utf-8') as g: g.write(f.read())
    r = subprocess.run([sys.executable, script, *logs, '--json', out], cwd=hooks, capture_output=True, text=True, timeout=240, env=_env(tmp))
    if r.returncode: raise RuntimeError(f'replay at {tag} failed: {(r.stderr or r.stdout).strip()[-200:]}')
    return json.load(open(out))


def replay_diff(head_hooks, base_hooks, tmp, logs=None):
    """(errors at head, new refusals): items that went out, that the head refuses and the base did not."""
    logs = logs if logs is not None else _local_logs()
    if not logs: return [], []
    rp = os.path.join(head_hooks, 'replay.py')
    head = _replay(head_hooks, rp, logs, tmp, 'head')
    base = _replay(base_hooks, rp, logs, tmp, 'base') if base_hooks and os.path.isdir(base_hooks) else [dict(r, refused=[]) for r in head]
    errors = sorted({k for r in head for k in r['why'] if k.endswith('-error')})
    new = [h for h, b in zip(head, base) if h['went_out'] and set(h['refused']) - set(b['refused']) - {k for k in h['refused'] if k.endswith('-error')}]
    return errors, new


class _Stop(Exception): pass


def _local_logs():
    return sorted(glob.glob(os.path.join(LOGS, '*.jsonl')) + glob.glob(os.path.join(LOGS, '*', 'subagents', '*.jsonl')))


def merge_problem(repo, n, gh=_gh, fetch=_fetch, logs=None, server=None):
    try: return _merge_problem(repo, n, gh, fetch, logs, server)
    except _Stop: return _message(n, _merge_problem.miss)


def _message(n, miss):
    return ('CHECK CHANGE GATE (Kilian 2026-12-17 "avoid false positives as much as false negatives, hitting blocks unnecessarily '
            f'slows down work for no reason"): PR {n} changes a check and ' + '; '.join(miss) + '. No override.')


def _merge_problem(repo, n, gh, fetch, logs, server):
    files, page = [], 1
    while True:
        batch = gh(f'repos/{repo}/pulls/{n}/files?per_page=100&page={page}')
        files += batch
        if len(batch) < 100: break
        page += 1
    names = {f.get('filename', '') for f in files}
    checks = sorted(x for x in names if CHECK_FILE.match(x))
    if not checks: return None
    pr = gh(f'repos/{repo}/pulls/{n}') or {}
    miss = _merge_problem.miss = []
    untested = [os.path.basename(c) for c in checks if os.path.basename(c) not in ('replay.py', 'run.py')
                and f'{HOOKS}/test_{os.path.basename(c)}' not in names]
    if untested: miss.append('no test change for ' + ', '.join(untested) + ' (add allow and refuse cases to its test_ file)')
    with tempfile.TemporaryDirectory(prefix='gate-') as tmp:
        head = fetch(repo, (pr.get('head') or {}).get('sha'), os.path.join(tmp, 'head'))
        base = fetch(repo, (pr.get('base') or {}).get('sha'), os.path.join(tmp, 'base'))
        if not head or not os.path.isdir(head): raise RuntimeError('head commit has no plugin hooks folder')
        failed = run_tests(head, tmp)
        if failed: miss.append('failing tests at the head commit: ' + '; '.join(failed[:6]))
        local = logs if logs is not None else _local_logs()
        import server_traffic as ST
        start = ST.window_start(repo, (pr.get('base') or {}).get('sha'), checks, gh) if server is None else server[0]
        unread, threads, chat = ST.coverage(ST.answers(local) if server is None else server[1], start)
        if unread:
            miss.append(f'the replay needs the project-wide traffic since {start} (when the old checks went live), read from the '
                        'server in this session: ' + '; '.join(unread[:12]) + (f' (and {len(unread) - 12} more)' if len(unread) > 12 else ''))
            raise _Stop()
        errors, new = replay_diff(head, base, tmp, local + ST.write_answers(threads, chat, os.path.join(tmp, 'server')))
        if errors: miss.append('the replay hit check errors: ' + ', '.join(errors))
        m = NEW_LINE.search(pr.get('body') or '')
        if not m or int(m.group(1)) != len(new):
            listed = ''.join(f'\n  - [{",".join(r["refused"])}] {r["tool"].split("__")[-1]}: {r["text"][:150]}' for r in new[:15])
            miss.append(f'the replay finds {len(new)} new refusal(s) of items that went out (vs the base){listed}\n'
                        f'Fix each wrongful one; then put "Replay new refusals: {len(new)}" in the PR description'
                        + (f' (it says {m.group(1)})' if m else ''))
    return _message(n, miss) if miss else None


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
            return f'CHECK CHANGE GATE: could not run PR {m.group(2)}\'s tests and replay ({e}); try again.'
    return commit_problem(cmd)


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'check_change_gate error: {e}\n')

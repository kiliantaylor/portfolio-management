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
      3. replay.py replays, through the head's checks, every attempt it can see: this session's record (attempts that went
         out and attempts refused at the time), every session's refused attempts kept in the shared folder since the window
         start, and the project-wide traffic since the old checks went live, which the merging session reads from the
         server first (server_traffic.py; the gate lists what is still unread). A check error refuses the merge. Every
         refusal the head's checks make, old or new, needs an independent verdict, and a wrongful one still refused blocks
         the merge (replay_verdicts.py; the gate writes the unjudged ones as a batch for a reviewer).
  - a project-folder commit (vgit.sh commit / safe_commit.py) that names a check script (valuation/*_check.py) is refused
    unless it also names a test file for it (test_*.py), so allow-tests travel with the change.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_check_change_gate.py
"""
import glob, io, json, os, re, subprocess, sys, tarfile, tempfile

MERGE = re.compile(r'\bgh\s+api\b[^\n]*?\brepos/([\w.-]+/[\w.-]+)/pulls/(\d+)/merge\b')
CHECK_FILE = re.compile(r'^plugins/thread-guard/hooks/(?!test_)[\w-]+\.py$')
TEST_FILE = re.compile(r'(?:^|/)test_[\w-]+\.py$')
HOOKS = 'plugins/thread-guard/hooks'
LOGS = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')
COMMIT = re.compile(r'(?:^|[;&|(]\s*|\bthen\s+)(?:\w+=\S+\s+)*(?:cd\s+\S+\s*&&\s*)?(?:(?:ba)?sh\s+|python3?\s+)?[\w./-]*(?:vgit\.sh\s+commit|safe_commit\.py)\b', re.M)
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
    e = dict(os.environ, THREAD_GUARD_LOG_DIR=os.path.join(tmp, 'logs'), THREAD_GUARD_SHARED=os.path.join(tmp, 'shared'), THREAD_GUARD_GATE='1')   # tests never write this session's log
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


def _replay(hooks, replay_py, logs, tmp, tag, since):
    out = os.path.join(tmp, f'replay-{tag}.json')
    script = os.path.join(hooks, '_gate_replay.py')
    with open(replay_py, encoding='utf-8') as f, open(script, 'w', encoding='utf-8') as g: g.write(f.read())
    r = subprocess.run([sys.executable, script, *logs, '--json', out, '--since', since], cwd=hooks, capture_output=True, text=True, timeout=240, env=_env(tmp))
    if r.returncode: raise RuntimeError(f'replay at {tag} failed: {(r.stderr or r.stdout).strip()[-200:]}')
    return json.load(open(out))


class _Stop(Exception): pass


def refused_attempts(start, shared_dir=None):
    """Every session's refused-attempt files that can hold attempts made since the window start (session_log keeps them in
    the shared folder, one folder per UTC day). The day folder only picks the files; the replay keeps only attempts made at
    or after the exact start time."""
    d = os.path.join(shared_dir or os.environ.get('THREAD_GUARD_SHARED', '/mnt/project-files/thread-guard'), 'refusals')
    import replay
    day = replay.when(start).strftime('%Y-%m-%d')
    return sorted(p for p in glob.glob(os.path.join(d, '*', '*.jsonl')) if os.path.basename(os.path.dirname(p)) >= day)


def kilian_messages(local, answers, log_dir):
    """Give the replay the Kilian messages the live checks could see: this container's own record of them and every one in the
    server answers the gate reads (12-17 replay: the replay ran with an empty record, so a hand-off quoting his attached
    message was refused although the server checks the attachment)."""
    import kilian_log
    dest = os.path.join(log_dir, kilian_log.NAME)
    os.makedirs(log_dir, exist_ok=True)
    rows = list(kilian_log.load().values())
    if rows:
        with open(dest, 'a', encoding='utf-8') as f:
            for r in rows: f.write(json.dumps(r) + '\n')
    for _, _, o in answers: kilian_log.record(o, dest)
    return dest


def _local_logs():
    return sorted(glob.glob(os.path.join(LOGS, '*.jsonl')) + glob.glob(os.path.join(LOGS, '*', 'subagents', '*.jsonl')))


def merge_problem(repo, n, gh=_gh, fetch=_fetch, logs=None, server=None, shared_dir=None, ledger_path=None, pending_dir=None):
    try: return _merge_problem(repo, n, gh, fetch, logs, server, shared_dir, ledger_path, pending_dir)
    except _Stop: return _message(n, _merge_problem.miss)


def _message(n, miss):
    return ('CHECK CHANGE GATE (Kilian 2026-12-17 "avoid false positives as much as false negatives, hitting blocks unnecessarily '
            f'slows down work for no reason"): PR {n} changes a check and ' + '; '.join(miss) + '. No override.')


def _merge_problem(repo, n, gh, fetch, logs, server, shared_dir, ledger_path, pending_dir):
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
        if not head or not os.path.isdir(head): raise RuntimeError('head commit has no plugin hooks folder')
        failed = run_tests(head, tmp)
        if failed: miss.append('failing tests at the head commit: ' + '; '.join(failed[:6]))
        local = logs if logs is not None else _local_logs()
        import server_traffic as ST, replay_verdicts as RV
        start = ST.window_start(repo, (pr.get('base') or {}).get('sha'), checks, gh) if server is None else server[0]
        head_at = ((gh(f'repos/{repo}/commits/{(pr.get("head") or {}).get("sha")}') or {}).get('commit') or {}).get('committer', {}).get('date', '') if server is None else ''
        server_answers = ST.answers(local, head_at) if server is None else server[1]
        import replay as RP
        judged = RV.reach(RP.SERVER_JUDGED, head, stop=('replay', 'run'))
        on_server = [c for c in checks if os.path.basename(c)[:-3] in judged]
        sstart = (ST.window_start(repo, (pr.get('base') or {}).get('sha'), on_server, gh) if server is None else start) if on_server else None
        if on_server:
            unread, threads, chat = ST.coverage(server_answers, sstart)
        else:   # no changed check judges server traffic: nothing to read from the server
            unread, threads, chat = [], {}, []
        if unread:
            miss.append(f'the replay needs the project-wide traffic since {sstart} (when the old checks that judge it went live), read from the '
                        'server in this session after the head commit: ' + '; '.join(unread[:12]) + (f' (and {len(unread) - 12} more)' if len(unread) > 12 else ''))
            raise _Stop()
        shared = refused_attempts(start, shared_dir)
        kilian_messages(local, server_answers, os.path.join(tmp, 'logs'))
        rows = _replay(head, os.path.join(head, 'replay.py'), local + shared + ST.write_answers(threads, chat, os.path.join(tmp, 'server')), tmp, 'head', start)
        errors = sorted({k for r in rows for k in r['why'] if k.endswith('-error')})
        if errors: miss.append('the replay hit check errors: ' + ', '.join(errors))
        found = RV.refusals(rows, head)
        known = RV.ledger(ledger_path)
        fresh = {k: v for k, v in RV.reviewed(local, pending_dir).items() if known.get(k) != v}
        RV.record(fresh, ledger_path)
        known.update(fresh)
        wrong = [(k, c, r) for k, c, r in found if known.get(k) == 'wrongful']
        todo = [(k, c, r) for k, c, r in found if k not in known]
        if wrong:
            miss.append(f'{len(wrong)} refusal(s) judged wrongful are still refused; fix the check so each passes: '
                        + ''.join(f'\n  - {k} [{c}] {r["tool"].split("__")[-1]}: {r["text"][:150]}' for k, c, r in wrong[:12]))
        if todo:
            batch, path = RV.write_batch(todo, pending_dir)
            miss.append(f'{len(todo)} of the {len(found)} refusal(s) the replay finds have no verdict yet. Give an independent '
                        f'reviewer Agent the items in {path} (the attempts and refusal texts, not your view of them), with the line '
                        f'"Replay review key: {batch}" in its brief, asking it to write one line per item "<key>: rightful" or "<key>: '
                        f'wrongful" with the reason, with the Write tool to {path[:-5]}.verdicts.txt (its own record is what counts); '
                        'then fix every wrongful one and merge again')
    return _message(n, miss) if miss else None


def commit_problem(cmd):
    import kilian_log
    if not COMMIT.search(kilian_log.command_text(cmd)): return None   # 12-17 replay: a script or file text naming a commit was refused
    cmd = re.sub(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2\s*(?:\n|$)", '\n', cmd, flags=re.S)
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

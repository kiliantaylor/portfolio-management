#!/usr/bin/env python3
"""Tests for check_change_gate.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_check_change_gate.py)."""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_change_gate as G

R = 'kiliantaylor/portfolio-management-settings'
MERGE = f'gh api -X PUT repos/{R}/pulls/7/merge -f merge_method=squash'
H = 'plugins/thread-guard/hooks/'


def fake(files, body):
    def gh(path):
        return files if '/files' in path else {'body': body, 'head': {'sha': 'h'}, 'base': {'sha': 'b'}}
    return gh


chk = {'filename': H + 'found_work_check.py'}
tst = {'filename': H + 'test_found_work_check.py'}
readme = {'filename': 'README.md'}

# a PR that changes no check, other commands, and other tools pass without any download
assert G.check('Bash', {'command': MERGE}, fake([readme], '')) is None
assert G.check('Bash', {'command': MERGE}, fake([tst], '')) is None          # tests alone are not a check change
assert G.check('Bash', {'command': 'gh api repos/x/y/pulls/7'}, fake([chk], '')) is None
assert G.check('Bash', {'command': 'ls'}) is None and G.check('Read', {'file_path': 'x'}) is None
# a failure to read or download says so instead of passing silently
def boom(path): raise RuntimeError('network')
assert 'could not run PR 7' in G.check('Bash', {'command': MERGE}, boom)

# project commits: a check script travels with its test file
assert G.check('Bash', {'command': 'sh valuation/vgit.sh commit -m "x" -- valuation/carry_check.py'})
assert G.check('Bash', {'command': 'sh valuation/vgit.sh commit -m "x" -- valuation/carry_check.py valuation/test_carry_check.py'}) is None
assert G.check('Bash', {'command': 'sh valuation/vgit.sh commit -m "x" -- valuation/RULES.md'}) is None
assert G.check('Bash', {'command': 'python3 valuation/safe_commit.py -m "x" valuation/test_carry_check.py'}) is None
assert G.check('Bash', {'command': 'python3 valuation/carry_check.py CRDO'}) is None   # running a check is not a commit

# The merge gate runs the PR's tests and the replay for real. Fake commits are copies of this hooks folder with tiny test
# files (the real suite is run by the gate itself, not by this test) and, at the head, a wording check that refuses "banana".
if not os.environ.get('THREAD_GUARD_GATE'):
    root = tempfile.mkdtemp(prefix='gate-test-')

    def make(tag, banana=False, failing=False):
        d = os.path.join(root, tag, 'repo', 'plugins', 'thread-guard', 'hooks')
        shutil.copytree(HERE, d, ignore=shutil.ignore_patterns('test_*.py', '__pycache__'))
        open(os.path.join(d, 'test_ok.py'), 'w').write('assert 1 + 1 == 2\n')
        open(os.path.join(d, 'test_inner.py'), 'w').write('raise SystemExit(1)\n')          # run only through test_runner.py
        open(os.path.join(d, 'test_runner.py'), 'w').write("print('test_inner.py is run by hand elsewhere')\n")
        if failing: open(os.path.join(d, 'test_found_work_check.py'), 'w').write('assert False, "refuse case broke"\n')
        if banana:
            w = os.path.join(d, 'wording_check.py')
            src = open(w).read()
            src = src.replace('def problems(', 'def _problems(', 1) + '\n\ndef problems(text, *a, **k):\n    return ["banana"] if "banana" in text else _problems(text, *a, **k)\n'
            open(w, 'w').write(src)
        return d

    variants = {'base': make('base'), 'head': make('head', banana=True), 'bad': make('bad', failing=True)}

    def fetcher(head_tag):
        def fetch(repo, sha, dest):
            return variants[head_tag if sha == 'h' else 'base']
        return fetch

    log = os.path.join(root, 's.jsonl')
    with open(log, 'w') as f:
        for i, t in enumerate(['A banana status.', 'Plain status.']):
            f.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f'u{i}', 'name': 'mcp__hearthbot__post_message', 'input': {'text': t}}]}}) + '\n')
            f.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'u{i}', 'content': 'ok'}]}}) + '\n')

    START = '2026-12-17T00:00:00Z'
    T = 'mcp__hearthbot__'
    SERVER = [(T + 'list_threads', {'since': START}, {'sessions': [{'thread_id': 'cmsg_A', 'title': 'Fix A'}], 'total': 1}),
              (T + 'read_project_chat', {}, {'messages': [{'id': 'c1', 'created_at': '2026-12-16T23:00:00Z', 'author': 'agent', 'body': 'Old post.'},
                                                          {'id': 'c2', 'created_at': '2026-12-17T01:00:00Z', 'author': 'agent', 'body': 'A banana in chat.'}], 'has_more': False}),
              (T + 'read_thread', {'thread_id': 'cmsg_A'}, {'messages': [{'id': 'm1', 'created_at': '2026-12-17T02:00:00Z', 'author': 'agent', 'body': 'Plain reply.'}], 'has_more': False})]

    def run(files, body, head='head', server=SERVER):
        return G.merge_problem(R, 7, fake(files, body), fetcher(head), logs=[log], server=(START, server))

    # refused: the project-wide traffic was not read from the server (the gate names what is unread)
    r = run([chk, tst], 'Replay new refusals: 2', server=SERVER[:2])
    assert r and 'thread Fix A (cmsg_A)' in r, r
    r = run([chk, tst], 'Replay new refusals: 2', server=SERVER[1:])
    assert r and 'the thread list since' in r, r

    # refused: the head refuses one item that went out and the base passed, and the description does not say so
    r = run([chk, tst], 'Tests pass.')
    assert r and '2 new refusal' in r and 'A banana status' in r and 'A banana in chat' in r and 'Replay new refusals: 2' in r, r
    r = run([chk, tst], 'Replay new refusals: 0')
    assert r and '(it says 0)' in r, r
    # refused: the check changed without its test file
    r = run([chk], 'Replay new refusals: 2')
    assert r and 'no test change for found_work_check.py' in r, r
    # refused: a test fails at the head commit (refuse cases count as much as allow cases)
    r = run([chk, tst], 'Replay new refusals: 0', head='bad')
    assert r and 'failing tests' in r and 'test_found_work_check.py' in r, r
    # allowed: tests pass, the test file changed, and the description states the exact count of new refusals
    assert run([chk, tst], 'Why\n\nReplay new refusals: 2') is None
    # allowed: a test run only through another test file is left to that file (test_inner.py exits 1 on its own)
    assert run([chk, tst], 'Replay new refusals: 2', head='head') is None
    shutil.rmtree(root, ignore_errors=True)
print('check_change_gate tests passed')

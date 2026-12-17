#!/usr/bin/env python3
"""Tests for check_change_gate.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_check_change_gate.py)."""
import json, os, re, shutil, sys, tempfile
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
# 12-17 replay: a heredoc script or a file's text that names a commit command is not a commit
assert G.check('Bash', {'command': "cd x && python3 - <<'EOF'\nt = 'sh valuation/vgit.sh commit -m x -- valuation/carry_check.py'\nEOF\ngit log -1"}) is None
assert G.check('Bash', {'command': "cat > /tmp/m.py <<'EOF'\nrule = 'valuation/safe_commit.py and hooks/relay_choices_check.py'\nEOF\necho ok"}) is None
assert G.check('Bash', {'command': 'cd /mnt/project-files && sh valuation/vgit.sh commit -m "fix" -- valuation/carry_check.py'})

# The merge gate runs the PR's tests and the replay for real. Fake commits are copies of this hooks folder with tiny test
# files (the real suite is run by the gate itself, not by this test) and, at the head, a wording check that refuses "banana".
if not os.environ.get('THREAD_GUARD_GATE'):
    import replay_verdicts as RV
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

    variants = {'head': make('head', banana=True), 'plain': make('plain'), 'bad': make('bad', failing=True)}
    variants['changed'] = make('changed', banana=True)
    open(os.path.join(variants['changed'], 'wording_check.py'), 'a').write('\n# a later change to the check\n')

    def fetcher(tag):
        return lambda repo, sha, dest: variants[tag]

    def post(f, i, t, refused=False):
        f.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f'u{i}', 'name': 'mcp__hearthbot__post_message', 'input': {'text': t}}]}}) + '\n')
        f.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'u{i}', 'content': 'refused' if refused else 'ok', 'is_error': refused}]}}) + '\n')

    log = os.path.join(root, 's.jsonl')
    with open(log, 'w') as f:
        post(f, 0, 'A banana status.'); post(f, 1, 'Plain status.')
    shared = os.path.join(root, 'shared')
    os.makedirs(os.path.join(shared, 'refusals', '2026-12-17'))
    with open(os.path.join(shared, 'refusals', '2026-12-17', 'other.jsonl'), 'w') as f:
        post(f, 0, 'Another banana, refused at the time in another session.', refused=True)
    # attempts made before the exact window start are not replayed, even when they sit in a day folder the window reaches
    # (coordinator 12-17: no rounding the window to the day)
    def dated(path, i, t, ts):
        with open(path, 'a') as f:
            post(f, i, t, refused=True)
        rows = [json.loads(l) for l in open(path)]
        for r in rows[-2:]: r['timestamp'] = ts
        open(path, 'w').write(''.join(json.dumps(r) + '\n' for r in rows))
    dated(os.path.join(shared, 'refusals', '2026-12-17', 'early.jsonl'), 5, 'A banana just before the window.', '2026-12-16T23:59:59.900Z')
    dated(log, 9, 'A banana in this session before the window.', '2026-12-16T22:00:00.000Z')
    START = '2026-12-17T00:00:00Z'
    T = 'mcp__hearthbot__'
    SERVER = [(T + 'list_threads', {'since': START}, {'sessions': [{'thread_id': 'cmsg_A', 'title': 'Fix A'}], 'total': 1}),
              (T + 'read_project_chat', {}, {'messages': [{'id': 'c1', 'created_at': '2026-12-16T23:00:00Z', 'author': 'agent', 'body': 'Old post.'},
                                                          {'id': 'c2', 'created_at': '2026-12-17T01:00:00Z', 'author': 'agent', 'body': 'A banana in chat.'}], 'has_more': False}),
              (T + 'read_thread', {'thread_id': 'cmsg_A'}, {'messages': [{'id': 'm1', 'created_at': '2026-12-17T02:00:00Z', 'author': 'agent', 'body': 'Plain reply.'}], 'has_more': False})]
    LEDGER, PEND = os.path.join(root, 'ledger.jsonl'), os.path.join(root, 'pending')

    def run(files, head='head', server=SERVER, logs=None):
        return G.merge_problem(R, 7, fake(files, ''), fetcher(head), logs=logs or [log], server=(START, server),
                               shared_dir=shared, ledger_path=LEDGER, pending_dir=PEND)

    # a change only to a check the replay never runs on server traffic (the figure check judges against a session's own
    # history) needs no server reads: here no server answers at all, and the gate gets past coverage to the verdicts
    fig, ftst = {'filename': H + 'figure_check.py'}, {'filename': H + 'test_figure_check.py'}
    r = run([fig, ftst], head='plain', server=[])
    assert r is None or 'project-wide traffic' not in r, r
    # refused: the project-wide traffic was not read from the server (the gate names what is unread)
    r = run([chk, tst], server=SERVER[:2])
    assert r and 'thread Fix A (cmsg_A)' in r, r
    # refused: the check changed without its test file; a test fails at the head commit
    assert 'no test change for found_work_check.py' in run([chk])
    r = run([chk, tst], head='bad')
    assert r and 'failing tests' in r and 'test_found_work_check.py' in r, r
    # refused: every refusal the head makes needs a verdict, whether it went out (the session's post, the chat post) or was
    # refused at the time in another session; the gate writes them as one batch for a reviewer
    r = run([chk, tst])
    assert r and '3 of the 3 refusal(s)' in r and 'Replay review key:' in r, r
    batch = re.search(r'Replay review key: ([0-9a-f]{12})', r).group(1)
    items = json.load(open(os.path.join(PEND, batch + '.json')))['items']
    assert sorted(i['attempt']['text'] for i in items) == ['A banana in chat.', 'A banana status.', 'Another banana, refused at the time in another session.']
    keys = [i['key'] for i in items]

    def reviewer(brief, answer, name='Agent'):
        n = len(os.listdir(root))
        f = os.path.join(root, f'review-{n}.jsonl')
        with open(f, 'w') as h:
            h.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'a1', 'name': name, 'input': {'prompt': brief}}]}}) + '\n')
            h.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'a1', 'content': f'done\nagentId: rv{n}'}]}}) + '\n')
        os.makedirs(os.path.join(root, f'review-{n}', 'subagents'))
        with open(os.path.join(root, f'review-{n}', 'subagents', f'agent-rv{n}.jsonl'), 'w') as h:
            h.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'w', 'name': 'Write', 'input': {'file_path': '/x/v.txt', 'content': answer}}]}}) + '\n')
        return f

    # a reviewer without the batch key, or verdicts for keys outside its batch, count for nothing
    r = run([chk, tst], logs=[log, reviewer('Judge these.', '\n'.join(k + ': rightful' for k in keys))])
    assert r and '3 of the 3' in r, r
    # refused: a wrongful verdict on an attempt the head still refuses
    rv = reviewer(f'Replay review key: {batch}\nJudge each item.', f'{keys[0]}: wrongful, a status line\n{keys[1]}: rightful\n{keys[2]}: rightful')
    r = run([chk, tst], logs=[log, rv])
    assert r and '1 refusal(s) judged wrongful' in r and 'no verdict' not in r, r
    # the verdicts are kept: a later run needs no new review; once the check is fixed (the plain head refuses nothing), it passes
    assert RV.ledger(LEDGER)[keys[1]] == 'rightful'
    assert 'judged wrongful' in run([chk, tst])
    assert run([chk, tst], head='plain') is None
    # allowed: every refusal judged rightful
    open(LEDGER, 'a').write(json.dumps({'key': keys[0], 'verdict': 'rightful'}) + '\n')
    assert run([chk, tst]) is None
    # the verdicts hold only for the check code that made the refusals: a changed check (here only a comment) is reviewed again
    r = run([chk, tst], head='changed')
    assert r and '3 of the 3 refusal(s)' in r and 'Replay review key:' in r, r
    # a test run only through another test file is left to that file (test_inner.py exits 1 on its own): covered above
    shutil.rmtree(root, ignore_errors=True)
# the replay sees Kilian's messages from the server answers the gate read (12-17 replay: an empty record refused a hand-off
# quoting his attached message)
import kilian_log
kd = tempfile.mkdtemp()
ans = [('mcp__hearthbot__read_thread', {}, {'messages': [{'id': 'cmsg_K', 'author': 'user', 'created_at': '2026-12-17T16:21:19Z', 'body': 'why'},
                                                       {'id': 'cmsg_B', 'author': 'agent', 'created_at': '2026-12-17T16:22:00Z', 'body': 'Looking.'}]})]
dest = G.kilian_messages([], ans, os.path.join(kd, 'logs'))
got = kilian_log.load(dest)
assert 'cmsg_K' in got and got['cmsg_K']['body'] == 'why' and 'cmsg_B' not in got, got
shutil.rmtree(kd, ignore_errors=True)
# the replay itself learns Kilian's messages from the server answers it replays, but only inside a gate's scratch folder
import subprocess
for gate, expect in (('gate-x', True), ('other', False)):
    kd = tempfile.mkdtemp(); logs = os.path.join(kd, gate, 'logs'); os.makedirs(logs)
    ans = os.path.join(kd, 'chat.json')
    json.dump({'messages': [{'id': 'cmsg_K2', 'author': 'user', 'created_at': '2026-12-17T16:21:19Z', 'body': 'why'}]}, open(ans, 'w'))
    env = dict(os.environ, THREAD_GUARD_GATE='1', THREAD_GUARD_LOG_DIR=logs, THREAD_GUARD_SHARED=os.path.join(kd, 'shared'))
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'replay.py'), ans, '--json', os.path.join(kd, 'o.json')],
                   env=env, capture_output=True, timeout=60)
    assert ('cmsg_K2' in kilian_log.load(os.path.join(logs, kilian_log.NAME))) == expect, gate
    shutil.rmtree(kd, ignore_errors=True)
# the replay runs the figure check on a session's own record (its history is the figure's source), never on a shared
# refused-attempt file, which holds no history
import replay as RP
fd = tempfile.mkdtemp(); rec = os.path.join(fd, 's.jsonl')
open(rec, 'w').write(json.dumps({'type': 'user', 'timestamp': '2026-12-17T10:00:00.000Z', 'message': {'role': 'user', 'content': 'hi'}}) + '\n')
assert 'figure' in RP.verdicts('mcp__hearthbot__post_message', {'text': 'The margin is 44.1%.'}, rec)
assert 'figure' not in RP.verdicts('mcp__hearthbot__post_message', {'text': 'The margin is 44.1%.'}, rec, context=False)
shutil.rmtree(fd, ignore_errors=True)
print('check_change_gate tests passed')

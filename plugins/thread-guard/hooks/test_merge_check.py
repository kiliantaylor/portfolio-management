#!/usr/bin/env python3
"""Tests: python3 test_merge_check.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import base64, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import merge_check as M, run_tests as RT, tempfile
RT.RESULT = os.path.join(tempfile.mkdtemp(), 'suite.json')
def ran(**k):
    with open(RT.RESULT, 'w') as f: json.dump(dict(dict(code='c', blobs={'hooks/a.py': '1'}, failed=[]), **k), f)
ran()
R, S, n = 'repos/' + M.REPO, 'a' * 40, 0
PLUGIN, OTHER = [{'filename': 'plugins/thread-guard/hooks/run.py'}], [{'filename': 'README.md'}]


def ok(c, m):
    global n
    n += 1
    if not c: sys.exit('FAIL ' + m)


asked = []
def github(files=PLUGIN, runs=(('completed', 'success'),), main=OTHER, fail=(), reply=(('completed', 'success'),), job='x', main_job='x'):
    """GitHub's answers; fail: what cannot be read."""
    asked.clear()
    def ask(path):
        asked.append(path)
        kind = 'tree' if '/git/trees/' in path else 'files' if '/files' in path else 'flow' if '/contents/' in path else 'reply' if 'check_name=can-reply' in path else 'runs' if 'check-runs' in path else 'main'
        if kind in fail: raise OSError('no answer')
        if kind == 'files': return files[100 * (int(path.split('&page=')[1]) - 1):][:100]
        if kind == 'tree': return {'tree': [{'path': 'hooks', 'type': 'tree', 'sha': '0'}, {'path': 'hooks/a.py', 'type': 'blob', 'sha': '1'}]}
        if kind == 'runs': return {'check_runs': [{'name': 'replay', 'status': a, 'conclusion': b} for a, b in runs]}
        if kind == 'reply': return {'check_runs': [{'name': 'can-reply', 'status': a, 'conclusion': b} for a, b in reply]}
        if kind == 'flow':
            j = main_job if path.endswith('ref=main') else job
            return {'content': base64.b64encode(('jobs:\n' + (f'  can-reply:\n    steps:\n      - run: {j}\n\n' if j else '') + '  replay:\n    needs: can-reply\n').encode()).decode()}
        return {'files': main}
    M.ask = ask


def said(cmd): return M.check('Bash', {'command': cmd}, '/tmp')
def no(cmd, word, m): r = said(cmd)[0]; ok(r and word in r, f'{m}: {r}')
def yes(cmd, m): r = said(cmd); ok(r == (None, None), f'{m}: {r}')


GO = f'gh api -X PUT {R}/pulls/7/merge -f merge_method=squash -f sha={S}'
real_ask = M.ask
github(); yes(GO, 'a green replay on the named commit'); ok(any(S in a for a in asked), 'asked for that commit')
yes(f"R={R}\ngh api -X PUT $R/pulls/7/merge -f sha={S} --jq '[.merged,.sha[:7]]|@tsv' | cat", 'the usual form, repository in a variable')
no(f'gh api -X PUT {R}/pulls/7/merge -f merge_method=squash', 'exact commit', 'no commit named')
no(f'git push && gh api -X PUT {R}/pulls/7/merge -f sha=$(git rev-parse HEAD)', 'exact commit', 'a commit known only after a push')
no(f'gh api -X PUT {R}/pulls/7/merge -f sha=aaaaaaa', 'exact commit', 'a short commit id')
no(f'gh api -X PUT {R}/pulls/7/ccr/auto_merge -f merge_method=squash -f sha={S}', 'automatic merge', 'auto-merge of a plugin change')
no('gh pr merge 7 --squash --auto', 'automatic merge', 'the porcelain form')
yes(f'gh pr merge 7 --squash --match-head-commit {S}', 'the porcelain form at a green commit')
no(f"curl -XPUT https://api.github.com/{R}/pulls/7/merge -d '{{\"merge_method\": \"squash\"}}'", 'exact commit', 'curl')
no(f'curl -sSX PUT https://api.github.com/{R}/pulls/7/merge', 'exact commit', 'curl with bundled options'); no(f'curl -sXPUT https://api.github.com/{R}/pulls/7/merge', 'exact commit', '... joined')
no(f'bash -c "gh api -X PUT {R}/pulls/7/merge"', 'exact commit', 'inside bash -c')
no(f'X=$(gh api -X PUT {R}/pulls/7/merge)', 'exact commit', 'inside $( )')
no(f'K=$(gh api -X POST {R}/pulls -f head=b --jq .number); cd /tmp/w/ship; gh api -X PUT {R}/pulls/$K/merge -f sha={S}', 'second command', 'opened and merged in one go, from any folder')
no(f'gh api -X PUT $WHERE/pulls/7/merge -f sha={S}', 'repository', 'a repository that cannot be read')
no('gh api -X PUT repos/{owner}/{repo}/pulls/7/merge', 'exact commit', "gh's own placeholders"); no('gh api -X PUT repos/:owner/:repo/pulls/7/merge', 'exact commit', '... the older form')
no('gh api -X PUT repos/{owner}/x/pulls/7/merge', 'repository', 'half a placeholder')
no(f'gh pr merge https://github.com/{M.REPO}/pull/7 --squash', 'exact commit', 'a pull request by its address'); yes('gh pr merge https://github.com/a/b/pull/7', '... of another repository')
no('gh pr merge --squash', 'second command', 'no number: the branch checked out')
asked.clear(); no('gh pr merge -t "thread-guard 0.3" -b 12 7', 'exact commit', "an option's value is not the number"); ok('/pulls/7/' in asked[0], asked)
no(f'{GO}; gh api -X PUT {R}/pulls/8/merge -f sha={S}', 'both change the plugin', 'two plugin changes in one command')
no(f'gh api -X PUT repos/{{owner}}/{{repo}}/pulls/7/merge -f sha={S}; gh api -X PUT repos/{{owner}}/{{repo}}/pulls/8/merge -f sha={S}', 'both change the plugin', '... with placeholders')
no(f'gh -R {M.REPO} pr merge 7', 'exact commit', 'the repository before the command'); yes('gh pr merge 7 --disable-auto', 'turning an automatic merge off')
for runs, word, m in (((('completed', 'failure'),), 'failed', 'a red replay'), ((('in_progress', None),), 'still running', 'an unfinished replay'), ((), 'no replay', 'a missing replay'),
                      ((('completed', 'success'), ('completed', 'cancelled')), 'failed', 'one of two not green')):
    github(runs=runs); no(GO, word, m)
github(main=PLUGIN); no(GO, 'main changed the plugin', 'main moved on')
github(fail=('runs',)); no(GO, 'could not be read', 'an unreadable replay of a plugin change')
github(fail=('main',)); no(GO, 'could not be read', 'an unreadable main')
github(files=OTHER * 100 + PLUGIN, runs=()); no(GO, 'no replay', 'a plugin file on the second page')
github(files=[{'filename': 'x.py', 'previous_filename': 'plugins/thread-guard/hooks/x.py'}], runs=()); no(GO, 'no replay', 'a file moved out of the plugin')
github(files=[{'filename': '.github/workflows/thread-guard.yml'}], runs=()); no(GO, 'no replay', 'the replay\'s own workflow')
github(main=OTHER * 300); no(GO, 'main changed the plugin', 'more changes on main than GitHub lists')
github(files=OTHER, runs=()); yes(f'for k in 7 8; do gh api -X PUT {R}/pulls/$k/merge; done', 'a loop of merges without plugin files')
no(f'for k in 8 $(cat n); do gh api -X PUT {R}/pulls/$k/merge; done', 'second command', 'one number of a loop that cannot be read')
# every test has passed on exactly these files, a slow one counting as failed (12-24)
github(); ran(failed=['test_x.py']); no(GO, 'test_x.py failed or took too long', 'a failed test'); ran(blobs={'hooks/a.py': '2'}); no(GO, 'no full run', 'tests of other code')
ran(code=None); no(GO, 'no full run', 'code that changed while the tests ran'); os.unlink(RT.RESULT); no(GO, 'no full run', 'no run at all'); ran()
github(fail=('tree',)); no(GO, 'could not be read', 'unreadable files'); github(files=OTHER); ran(failed=['test_x.py']); yes(GO, 'a change outside the plugin needs none'); ran()
_b = RT.blobs(); ok(_b['hooks/run_tests.py'] == subprocess.run(['git', 'hash-object', '--no-filters', RT.__file__], capture_output=True, text=True).stdout.strip(), "the ids are git's")
# a thread can always answer Kilian: the check can-reply, run as main runs it (12-23)
for k, word, m in ((dict(reply=(('completed', 'failure'),)), 'no passed check', 'a red one'), (dict(reply=()), 'no passed check', 'a missing one'), (dict(reply=(('completed', 'skipped'),)), 'no passed check', 'a skipped one'),
                   (dict(reply=(('queued', None),)), 'still running', 'an unfinished one'), (dict(job=''), 'no passed check', 'its job taken out of the workflow'), (dict(job='true'), 'changes how the check', 'its job changed to pass'),
                   (dict(fail=('reply',)), 'could not be read', 'an unreadable one'), (dict(fail=('flow',)), 'could not be read', 'an unreadable workflow')):
    github(**k); no(GO, word, 'can-reply: ' + m)
github(main_job=''); yes(GO, 'can-reply: the version that brings it in')
_y = os.path.join(HERE, '..', '..', '..', '.github', 'workflows', 'thread-guard.yml')
if os.path.exists(_y):
    _t = open(_y).read(); M.ask = lambda p: {'content': base64.b64encode(_t.encode()).decode()}
    _j = M.job('main'); ok('test_lockout.py' in _j and 'FETCH_HEAD' in _j and 'repeat_cases' not in _j, 'the real workflow has the job, and it is read whole'); ok('needs: [can-reply, way-out]' in _t and 'hooks/test_way_out.py' in _t and 'test_way_out' not in _j, 'the replay waits for it and for test_way_out.py')
# never in the way
github(files=OTHER, runs=(('completed', 'failure'),))
yes(f'gh api -X PUT {R}/pulls/7/merge', 'no plugin file: any checks, no commit named'); yes(f'gh api -X PUT {R}/pulls/7/ccr/auto_merge', '... and auto-merge')
github(runs=(), fail=('files',))
for c in (f'gh api {R}/pulls/7/merge', f"echo 'gh api -X PUT {R}/pulls/7/merge'", f"cat > x.md <<'Q'\ngh api -X PUT {R}/pulls/7/merge\nQ", f'git commit -m "gh api -X PUT {R}/pulls/7/merge"',
          f'grep -rn "gh api -X PUT {R}/pulls/7/merge" .', f'gh api -X PUT {R}/pulls/7/update-branch', 'git merge origin/main && gh api user', 'gh api -X PUT repos/a/b/pulls/$K/merge', f'gh api {R}/pulls/7/files --jq .merge'):
    yes(c, c[:60]); ok(not asked, 'and GitHub is not asked')
r = said(GO); ok(r[0] is None and 'not checked' in r[1], 'GitHub unreachable: through, with a note')
# the hook itself, and its place in hooks.json
out = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'merge_check.py'], input=json.dumps({'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'cwd': '/tmp',
                     'tool_input': {'command': f'gh api -X PUT {R}/pulls/$K/merge'}}), capture_output=True, text=True, env=dict(os.environ, THREAD_GUARD_LOG_DIR='/tmp/none-merge-check')).stdout
ok('"deny"' in out and 'second command' in out, 'the hook refuses: ' + out[:200])
if '--live' in sys.argv:
    M.ask = real_ask
    print(M.judge(M.REPO, '243', '53eb85a9f5495c1faa29f26ae665d32330d49a49', False, []), M.ours(M.pull_files('243')), said(f'gh api -X PUT {R}/pulls/999999/merge'))
print(f'ok {n} checks')

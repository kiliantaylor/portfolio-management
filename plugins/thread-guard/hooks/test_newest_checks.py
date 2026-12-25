#!/usr/bin/env python3
"""Tests for run.asked_newest: a check removed on main stops nobody.
Run: python3 plugins/thread-guard/hooks/test_newest_checks.py"""
import testenv  # noqa: F401  (first: a test never touches the live thread-guard record)
import json, os, shutil, subprocess, tempfile, unittest
import run, session_log

CALL = dict(hook_event_name='PreToolUse', tool_name='Bash', tool_input={'command': 'ls'})
DENY = json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': 'REVIEW FIRST'}}) + '\n'


class Newest(unittest.TestCase):
    def test_a_check_removed_on_main_stops_nobody(self):
        d = tempfile.mkdtemp(); mine = os.path.join(d, 'plugins', 'synced', 'x', 'thread-guard'); repo = os.path.join(d, 'repo'); theirs = os.path.join(repo, 'plugins', 'thread-guard')
        for root, version, checks in ((mine, '0.1.9', [{'matcher': '.*', 'hooks': [{'command': 'data_delete_check.py'}]}]), (theirs, '0.1.10', [])):
            os.makedirs(os.path.join(root, 'hooks')); os.makedirs(os.path.join(root, '.claude-plugin'))
            with open(os.path.join(root, '.claude-plugin', 'plugin.json'), 'w') as f: json.dump({'version': version}, f)
            with open(os.path.join(root, 'hooks', 'checks.json'), 'w') as f: json.dump({'hooks': {'PreToolUse': checks}}, f)
            for n in os.listdir(run.HERE):
                if n.endswith('.py') and not n.startswith('test'): shutil.copy(os.path.join(run.HERE, n), os.path.join(root, 'hooks'))
        with open(os.path.join(mine, 'hooks', 'data_delete_check.py'), 'w') as f:   # one of the few that still refuse a step he ordered
            f.write(f'print({DENY.strip()!r})\n')
        g = ['git', '-C', repo, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false']
        for a in (['init', '-q', '-b', 'main'], ['add', '-A'], ['commit', '-q', '-m', 'x']): subprocess.run(g + a, check=True, capture_output=True)
        hooks = os.path.join(mine, 'hooks')
        env = {k: v for k, v in os.environ.items() if k != 'THREAD_GUARD_NO_SELF_UPDATE'}
        ask = lambda **k: subprocess.run(['python3', os.path.join(hooks, 'run.py'), 'every'], input=json.dumps(dict(CALL, session_id='s')), capture_output=True, text=True, env=dict(env, **k)).stdout
        self.assertTrue(run.refuses(ask(THREAD_GUARD_NO_SELF_UPDATE='1')))
        url = 'https://github.com/' + session_log_repo()
        self.assertFalse(run.refuses(ask(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0=f'url.file://{repo}.insteadOf', GIT_CONFIG_VALUE_0=url)))
        self.assertFalse(session_log.update_from_main(hooks, 'file://' + repo))   # already the newest
        self.assertFalse(session_log.update_from_main(hooks, 'file:///nowhere'))   # GitHub out of reach: the copy stays


def session_log_repo():
    import settings_repo
    return settings_repo.repo()


if __name__ == '__main__': unittest.main()

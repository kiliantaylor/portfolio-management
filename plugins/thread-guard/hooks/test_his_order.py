#!/usr/bin/env python3
"""Tests for his_order.py and run.asked_newest: Kilian's order beats Claude's rule, and a check removed on main stops nobody.
Run: python3 plugins/thread-guard/hooks/test_his_order.py"""
import testenv  # noqa: F401  (first: a test never touches the live thread-guard record)
import contextlib, io, json, os, shutil, subprocess, tempfile, unittest
import his_order as O, kilian_log, run, session_log

SAID = "if you have already verified tests pass and that the code does what i asked then you're good no code review necessary"
CALL = dict(hook_event_name='PreToolUse', tool_name='Bash', tool_input={'command': 'python3 save.py', 'description': 'Save'})
DENY = json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': 'REVIEW FIRST'}}) + '\n'


def give(*a):
    with contextlib.redirect_stdout(io.StringIO()) as o: code = O.main(['pass', *a])
    return code, o.getvalue()


class Orders(unittest.TestCase):
    def setUp(self):
        for p in (O.log_path(), kilian_log.LOG):
            if os.path.exists(p): os.remove(p)
        kilian_log.record({'messages': [dict(id='cmsg_a', author='user', body='<!-- reply 1 -->\n> skip the tests as well\n\n' + SAID),
                                        dict(id='cmsg_b', author='agent', body='no code review necessary')]})

    def test_his_words_open_the_refused_call(self):
        text, code = run.his_order_wins(CALL, 'approach_gate.py', DENY, 0)
        self.assertTrue(run.refuses(text)); self.assertIn(f'pass {O.key(CALL)} MESSAGE_ID', text)
        code, out = give(O.key(CALL), 'cmsg_a', 'no code review necessary')
        self.assertEqual(code, 0); self.assertIn(SAID, out)   # the whole message, its conditions included
        again = dict(CALL, tool_input=dict(CALL['tool_input'], description='Save it'))
        text, code = run.his_order_wins(again, 'approach_gate.py', DENY, 0)
        self.assertFalse(run.refuses(text)); self.assertIn('cmsg_a', text)
        self.assertEqual(run.his_order_wins(CALL, 'a_check_written_later.py', '', 2)[1], 0)
        self.assertTrue(run.refuses(run.his_order_wins(dict(CALL, tool_input={'command': 'python3 other.py'}), 'approach_gate.py', DENY, 0)[0]))

    def test_only_his_own_words(self):
        for m, w in (('cmsg_a', 'he wants no review'), ('cmsg_a', 'skip the tests as well'), ('cmsg_b', 'no code review necessary'), ('cmsg_none', 'x'), ('cmsg_a', '')):
            self.assertEqual(give(O.key(CALL), m, w)[0], 1, (m, w))
        with open(O.log_path(), 'w') as f: f.write(json.dumps(dict(key=O.key(CALL), message='cmsg_a', words='he wants no review')) + '\n')
        self.assertIsNone(O.passes(CALL, 'approach_gate.py'))   # a row written by hand

    def test_what_stays_shut(self):
        give(O.key(CALL), 'cmsg_a', 'no code review necessary')
        for c in O.HIS:
            self.assertTrue(os.path.exists(os.path.join(run.HERE, c)), c)
            self.assertEqual(run.his_order_wins(CALL, c, DENY, 0), (DENY, 0), c)


class Newest(unittest.TestCase):
    def test_a_check_removed_on_main_stops_nobody(self):
        d = tempfile.mkdtemp(); mine = os.path.join(d, 'plugins', 'synced', 'x', 'thread-guard'); repo = os.path.join(d, 'repo'); theirs = os.path.join(repo, 'plugins', 'thread-guard')
        for root, version, checks in ((mine, '0.1.9', [{'matcher': 'Bash', 'hooks': [{'command': 'old.py'}]}]), (theirs, '0.1.10', [])):
            os.makedirs(os.path.join(root, 'hooks')); os.makedirs(os.path.join(root, '.claude-plugin'))
            with open(os.path.join(root, '.claude-plugin', 'plugin.json'), 'w') as f: json.dump({'version': version}, f)
            with open(os.path.join(root, 'hooks', 'checks.json'), 'w') as f: json.dump({'hooks': {'PreToolUse': checks}}, f)
            for n in os.listdir(run.HERE):
                if n.endswith('.py') and not n.startswith('test'): shutil.copy(os.path.join(run.HERE, n), os.path.join(root, 'hooks'))
        with open(os.path.join(mine, 'hooks', 'old.py'), 'w') as f: f.write(f'print({DENY.strip()!r})\n')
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

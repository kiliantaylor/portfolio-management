"""Tests for token_check.py: python3 plugins/thread-guard/hooks/test_token_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import token_check as h

d = tempfile.mkdtemp()
big, small = os.path.join(d, 'METHOD.md'), os.path.join(d, 'small.md')
open(big, 'w').write('x' * 70000); open(small, 'w').write('x' * 100)
assert h.check('Read', {'file_path': big}), 'whole read of a 70 KB file refused'
assert not h.check('Read', {'file_path': big, 'offset': 1, 'limit': 200}), 'read in parts allowed'
assert not h.check('Read', {'file_path': small}), 'small file allowed'
assert not h.check('Read', {'file_path': os.path.join(d, 'nope.md')}), 'missing file left to the tool'
assert h.check('Bash', {'command': f'cat {big}'})
assert h.check('Bash', {'command': 'cat METHOD.md'}, cwd=d), 'relative path resolved from cwd'
assert h.check('Bash', {'command': f'cd {d} && cat METHOD.md'}), 'cd && cat resolved'
assert not h.check('Bash', {'command': f'cat {big} | head -50'}), 'piped cat allowed'
assert not h.check('Bash', {'command': f'grep -n foo {big}'})
assert not h.check('Bash', {'command': f'cat {big} {small}'}), 'multi-file cat left alone'
assert not h.check('Write', {'file_path': big})
print('token_check tests passed')

# 0.2.46: Read limit cap, Bash output cap, WebFetch prompt cap
mid = os.path.join(d, 'mid.md'); open(mid, 'w').write('x\n' * 15000)
assert h.check('Read', {'file_path': mid}), 'whole read of a 30 KB file refused'
assert h.check('Read', {'file_path': mid, 'offset': 1, 'limit': 2000}), 'limit over 500 lines on a big file refused'
assert h.check('Read', {'file_path': mid, 'offset': 400}), 'offset with no limit refused'
assert not h.check('Read', {'file_path': mid, 'limit': 500})
import subprocess
assert h.rewrite('WebFetch', {'url': 'https://x.com', 'prompt': 'p'}) is None and h.rewrite('Bash', {'command': 'ls'}) is None, 'no input rewrite (0.2.47)'
h.REWRITE = True
os.environ['SHELL'], os.environ['CLAUDE_CODE_REMOTE'] = '/bin/bash', 'true'
new = h.rewrite('Bash', {'command': "python3 -c \"print('z' * 40000)\"", 'timeout': 9000})
assert new['timeout'] == 9000 and 'cap_output.py' in new['command'], 'other fields kept'
out = subprocess.run(['bash', '-c', new['command'] + '\necho RC=$?'], capture_output=True, text=True).stdout
assert len(out) < 13000 and 'bytes cut to save tokens' in out and out.strip().endswith('RC=0'), out[-200:]
out = subprocess.run(['bash', '-c', h.wrap('cd /tmp; echo small; false') + '\necho "$? $(pwd)"'], capture_output=True, text=True).stdout
assert out == 'small\n1 /tmp\n', repr(out)
assert h.rewrite('Bash', {'command': 'ls', 'run_in_background': True}) is None
for c in ('sleep 9 &', 'nohup x', 'set -euo pipefail; ls', 'exit 2', "python3 /x/session_log.py wake <<'WAKE_END'\nm\nWAKE_END"):
    assert h.wrap(c) is None, c
for c in ('a && b', 'a 2>&1 | head', 'echo "a & b"', 'exit_code'):
    assert h.wrap(c), c
assert h.rewrite('Bash', {'command': h.wrap('ls')}) is None, 'never wrapped twice'
w = h.rewrite('WebFetch', {'url': 'https://x.com', 'prompt': 'Get the EPS'})
assert w['prompt'].startswith('Get the EPS') and '400 words' in w['prompt'] and h.rewrite('WebFetch', w) is None
os.environ['SHELL'] = '/bin/zsh'
assert h.rewrite('Bash', {'command': 'ls'}) is None, 'non-bash shell left alone'
for c in ('sleep 45; tail -3 x', 'a &\nsleep 100', 'for i in 1 2; do sleep 30; done'): assert 'holds this thread' in h.check('Bash', {'command': c}), c
for c in ('sleep 2; ls', "grep 'sleep 45' x", 'echo sleep 45'): assert h.check('Bash', {'command': c}) is None, c
print('token_check 0.2.46 tests passed')

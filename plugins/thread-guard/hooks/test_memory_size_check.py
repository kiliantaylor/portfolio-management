"""Tests for memory_size_check.py: python3 plugins/thread-guard/hooks/test_memory_size_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, subprocess, sys, tempfile
os.environ['RULE_CHECK_MEMCACHE'] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rule_check as rc
import memory_size_check as h

W, R, A = 'mcp__memory__memory_write', 'mcp__memory__memory_str_replace', 'mcp__memory__memory_append'
P = '/channel_private/note-1217.md'
small = '---\nname: note-1217\n---\n- open item\n'
big = small + ('- x' * 1400 + '\n')

# size: a new or growing note over 4 KB is refused; under it passes
assert h.check(W, {'path': P, 'content': small}) is None
r = h.check(W, {'path': P, 'content': big}); assert r and 'over the 4,096-byte cap' in r, r
# the index has its own 8 KB cap
assert h.check(W, {'path': '/channel_private/MEMORY.md', 'content': big}) is None
assert h.check(W, {'path': '/channel_private/MEMORY.md', 'content': big * 3})
# an oversized note can be cut down in steps: a shrinking write passes, a growing one does not
rc._store(P, big + '- more\n')
assert h.check(W, {'path': P, 'content': big}) is None
r = h.check(A, {'path': P, 'content': '- another line'}); assert r and 'over the' in r, r
assert h.check(R, {'path': P, 'old_str': '- more\n', 'new_str': ''}) is None
r = h.check(R, {'path': P, 'old_str': '- more', 'new_str': '- more and more'}); assert r and 'over the' in r
# no copy of the note: a growing str_replace/append asks for a read once; a shrinking one passes
Q = '/channel_private/unread-1217.md'
r = h.check(A, {'path': Q, 'content': '- x'}); assert r and 'memory_read it first' in r, r
assert h.check(R, {'path': Q, 'old_str': '- long old line', 'new_str': '- short'}) is None
# closed lines: added lines that start with a closed marker are refused; prose and old lines are not
rc._store(P, small)
r = h.check(A, {'path': P, 'content': '- DONE 12-17: built the thing'}); assert r and 'closed lines' in r, r
r = h.check(R, {'path': P, 'old_str': '- open item', 'new_str': '- open item\n- FINISHED: round live'}); assert r and 'FINISHED' in r
r = h.check(W, {'path': P, 'content': small + '**MERGED** PR 12\n'}); assert r and 'closed lines' in r
assert h.check(A, {'path': P, 'content': '- AVGO round: seam fix DONE, optics still open'}) is None
assert h.check(A, {'path': P, 'content': '- Done means the round is live and the page republished'}) is None
assert h.check(A, {'path': P, 'content': '- DONE = finished and live (definition used by the trim)'}) is None
rc._store(P, small + '- DONE 12-01: old line\n')
assert h.check(W, {'path': P, 'content': small + '- DONE 12-01: old line\n- new open item\n'}) is None  # old line not judged here
# other tools and non-note paths are ignored
assert h.check('Bash', {'command': 'echo DONE'}) is None
assert h.check(W, {'path': '/channel_private/data.json', 'content': big}) is None

# the hook end to end, through run.py as hooks.json calls it
HERE = os.path.dirname(os.path.abspath(__file__))
ev = {'hook_event_name': 'PreToolUse', 'tool_name': W, 'tool_input': {'path': '/channel_private/x-1217.md', 'content': big},
      'session_id': 'test-msc', 'transcript_path': ''}
out = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'memory_size_check.py'], input=json.dumps(ev),
                     capture_output=True, text=True, env=dict(os.environ)).stdout
assert '"deny"' not in out and 'thread-guard note' in out and 'MEMORY TRIM AT WRITE' in out, out  # check rebuild 12-20: a note
ev['tool_input'] = {'path': '/channel_private/x-1217.md', 'content': small}
out = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'memory_size_check.py'], input=json.dumps(ev),
                     capture_output=True, text=True, env=dict(os.environ)).stdout
assert 'deny' not in out, out
print('ok')

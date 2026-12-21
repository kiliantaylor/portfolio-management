"""Tests for comment_resolve_check.py: python3 plugins/thread-guard/hooks/test_comment_resolve_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comment_resolve_check as h
assert h.check('mcp__claude-artifacts__resolve_comment', {'slug': 's', 'thread': 't'})
assert h.check('mcp__other-artifacts__resolve_comment', {})
assert h.check('ArtifactComments', {'action': 'resolve', 'thread_id': 't'})
assert h.check('Artifact', {'action': 'resolve_comment'})
assert h.check('ArtifactComments', {'action': 'reply', 'thread_id': 't'}) is None
assert h.check('ArtifactComments', {'action': 'read'}) is None
assert h.check('mcp__claude-artifacts__reply_comment', {'thread': 't'}) is None
assert h.check('Artifact', {'action': 'publish'}) is None
assert h.check('Bash', {'command': 'echo resolve'}) is None
print('comment_resolve_check tests passed')

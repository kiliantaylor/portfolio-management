"""Tests for comment_wake_check.py: python3 plugins/thread-guard/hooks/test_comment_wake_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comment_wake_check as h
S = '4858620f-9fe5-406d-9a81-469026cdc2fc'
# the shape ReadNotifications returned on 2026-12-07 (payload HTML-escaped inside the webhook block)
RESP = {'notifications': [{'content': '<webhook-payload>\n    &#123;"slug":"%s","event":"comment","version":"1796660424-d8ef",'
                                      '"thread":"82bc3fbd-6a02-4a53-8281-a5a7af165e20"&#125;\n</webhook-payload>' % S,
                           'origin': 'trigger_fire'}], 'remaining': 0}
r = h.check(RESP, 'cse_01JyCFfP8u3Ywm45t8yEnsms')
assert r and S in r and 'unwatch' in r, r
assert h.check(RESP, 'cse_' + h.OWNER) is None                      # Daily routines handles it
assert h.check(RESP, 'session_' + h.OWNER) is None
assert h.check({'notifications': [{'content': 'PR #88 merged'}]}, 'cse_x') is None
assert h.check({'notifications': [{'content': '{"slug":"%s","event":"publish"}' % S}]}, 'cse_x') is None
assert h.check('&#123;&quot;slug&quot;:&quot;%s&quot;,&quot;event&quot;:&quot;comment&quot;&#125;' % S, 'cse_x')
print('comment_wake_check tests passed')

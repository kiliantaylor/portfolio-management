"""RULES 33: live_publish_gate (PreToolUse on Artifact) denies a market-hours Price Targets publish whose file lacks the live
patch for its own build, and lets through a file that carries it, a publish after the close, other pages and asset uploads.
publish_check is stubbed. python3 test_live_publish_gate.py"""
import testenv  # first: a test never touches the live thread-guard record
import contextlib, io, json, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['PT_VALUATION_DIR'] = T
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_publish_gate as L
open(f'{T}/stale.html', 'w').write('no patch'); open(f'{T}/live.html', 'w').write('live0')
OPEN = {'v': True}
L.load_publish_check = lambda: {'in_session': lambda: OPEN['v'],
                                'live_gate': lambda p: None if open(p).read() == 'live0' else 'REFUSED (RULES 33, live publish): no live patch'}


def run(inp, tool='Artifact'):
    o = io.StringIO(); sys.stdin = io.StringIO(json.dumps(dict(tool_name=tool, tool_input=inp)))
    with contextlib.redirect_stdout(o): L.main()
    t = o.getvalue().strip()
    return json.loads(t)['hookSpecificOutput'] if t else None


PT = dict(action='publish', url=f'https://claude.ai/artifact/{L.PAGE}', file_path=f'{T}/stale.html')
d = run(PT); assert d and d['permissionDecision'] == 'deny' and 'REFUSED (RULES 33' in d['permissionDecisionReason'], d   # stale: refused
assert run(dict(PT, file_path=f'{T}/live.html')) is None                                                                 # carries its patch
d = run(dict(PT, file_path=f'{T}/missing.html')); assert d and d['permissionDecision'] == 'deny'                         # unreadable: refused
assert run(dict(PT, file_path=None, files={'py/a': 'a'})) is None                                                        # files-only update
assert run(dict(PT, asset=True)) is None and run(dict(PT, action='read')) is None                                        # asset, read
assert run(dict(PT, url='https://claude.ai/artifact/other')) is None                                                     # another page
OPEN['v'] = False; assert run(PT) is None                                                                                # after the close
print('test_live_publish_gate: ok')

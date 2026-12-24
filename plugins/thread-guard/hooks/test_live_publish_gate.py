"""RULES 33: live_publish_gate (PreToolUse on Artifact) denies a market-hours Price Targets publish whose file lacks the live
patch for its own build, and lets through a file that carries it, a publish after the close, other pages and asset uploads.
publish_check is stubbed. python3 test_live_publish_gate.py"""
import testenv  # first: a test never touches the live thread-guard record
import contextlib, io, json, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['PT_VALUATION_DIR'] = T
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_publish_gate as L
open(f'{T}/stale.html', 'w').write('no patch'); open(f'{T}/live.html', 'w').write('live0')
OPEN = {'v': True}; HOLD = {'v': None}
real_sizing, L.sizing_refusal = L.sizing_refusal, lambda: HOLD['v']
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
# sizing hold: any hour, every publish tool, by either of the page's two names; other pages, reads and an okayed publish go
M = 'mcp__claude-artifacts__'
HOLD['v'] = 'HELD x'
for t, i in (('Artifact', PT), ('Artifact', dict(PT, file_path=None, files={'py/a': 'a'})), (M + 'publish_files', dict(slug=L.SLUG, files=[])), (M + 'publish_files', dict(slug=f'https://claude.ai/artifact/{L.PAGE}', files=[])),
             (M + 'publish_version', dict(slug=L.SLUG, content='x')), (M + 'edit_version', dict(slug=L.SLUG, edits=[]))):
    d = run(i, t); assert d and d['permissionDecisionReason'] == 'HELD x', (t, i, d)
for t, i in ((M + 'publish_files', dict(slug='another-page', files=[])), (M + 'publish_files', dict(files=[], title='new')), (M + 'get_artifact', dict(slug=L.SLUG)), (M + 'read_artifact', dict(slug=L.SLUG)),
             ('Artifact', dict(PT, url='https://claude.ai/artifact/other')), ('Artifact', dict(PT, action='read'))):
    assert run(i, t) is None, (t, i)
HOLD['v'] = None; assert run(dict(slug=L.SLUG, files=[]), M + 'publish_files') is None
L.sizing_refusal = real_sizing; d = run(dict(slug=L.SLUG, files=[]), M + 'publish_files'); assert d and 'could not be checked' in d['permissionDecisionReason'], d   # no gate to ask: held
import re
H = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'checks.json')))['hooks']['PreToolUse']
m = [x['matcher'] for x in H if any('live_publish_gate' in y['command'] for y in x['hooks'])][0]
assert all(re.fullmatch(m, t) for t in ('Artifact', M + 'publish_files', M + 'publish_version', M + 'edit_version')) and not re.fullmatch(m, M + 'read_artifact')
print('test_live_publish_gate: ok')

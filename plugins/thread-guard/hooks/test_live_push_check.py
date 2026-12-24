"""RULES 23: live_push_check (PostToolUse on a Price Targets publish) pushes live data when it is behind the page, flags a
published file that is not report.html's build, reports a failed push, and stays quiet when live data is already on the page
or for another page. publish_check and the live-data clone are stubbed. python3 test_live_push_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import contextlib, io, json, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['PT_VALUATION_DIR'] = T
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_push_check as L
with open(f'{T}/report.html', 'w') as f: f.write('K1')
with open(f'{T}/other.html', 'w') as f: f.write('K0')
PUSHED, FAIL, BASE = [], {'v': False}, {'v': 'K0'}


def push():
    PUSHED.append(1)
    if FAIL['v']: raise SystemExit(1)


L.load_publish_check = lambda: {'page_key': lambda p: open(p).read(), 'push_live': push}
L.live_data_base = lambda: (BASE['v'], '')


def run(inp, resp='published'):
    o = io.StringIO(); sys.stdin = io.StringIO(json.dumps(dict(tool_input=inp, tool_response=resp)))
    with contextlib.redirect_stdout(o): L.main()
    t = o.getvalue().strip()
    return json.loads(t)['hookSpecificOutput']['additionalContext'] if t else ''


PT = dict(action='publish', url=f'https://claude.ai/artifact/{L.PAGE}', file_path=f'{T}/report.html')
m = run(PT); assert PUSHED and 'pushed the new build' in m, m                                       # behind: pushed
PUSHED.clear(); BASE['v'] = 'K1'
assert run(PT) == '' and not PUSHED                                                                 # already on the page
BASE['v'] = 'KX'; m = run(dict(PT, file_path=f'{T}/other.html')); assert 'is not the build' in m and not PUSHED  # wrong file
FAIL['v'] = True; m = run(PT); assert 'LIVE PUSH CHECK FAILED' in m, m                              # push failed: said loudly
PUSHED.clear()
assert run(dict(PT, url='https://claude.ai/artifact/other')) == '' and not PUSHED                    # another page
assert run(PT, resp='publish refused: conflict') == ''                                              # refused publish
BASE['v'] = 'KX'; FAIL['v'] = False; assert run(dict(url=PT['url'])) == '' and not PUSHED                       # a call that only looks at the page
assert run(dict(action='publish', url=PT['url'], files={'a.js': 'x'})) == '' and not PUSHED                          # side files only: the page itself stays
print('test_live_push_check: ok')

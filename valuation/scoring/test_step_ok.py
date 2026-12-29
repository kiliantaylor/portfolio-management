"""A scoring step whose part failed exits with an error, writes the rest, and never reads a damaged log as empty. No network.
python3 valuation/scoring/test_step_ok.py"""
import ast, json, os, re, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); V = os.path.dirname(H); sys.path[:0] = [H, V, os.path.join(os.path.dirname(V), 'routines')]
import step_ok as S
n = 0
def ok(c, m):
    global n; assert c, m; n += 1
def code(f, *a, **k):
    try: f(*a, **k); return 0, ''
    except SystemExit as e: return 1, str(e.code)
T = tempfile.mkdtemp(); p = os.path.join(T, 'log.json')

ok(S.read(p, {}) == {}, 'no file yet: the default')
open(p, 'w').write('{"rows": {"A": 1')
try: S.read(p, {}); ok(False, 'a damaged file must raise')
except S.Unreadable as e: ok(p in str(e), 'named')

ok(S.failed(dict(mean_abs_log_error=0.2, forecasts=dict(status='fine'), x=[dict(whisper_error='boom')], e=dict(error=''))) == ['x[0].whisper_error: boom'.replace('.whisper_error', '')], S.failed(dict(x=[dict(whisper_error='boom')])))
ok(code(S.finish, 's', dict(a=dict(error='boom')))[1] == 's: failed section(s), record written with them marked: a: boom', 'named part')
ok(code(S.finish, 's', dict(a=1))[0] == 0 and code(S.finish, 's', extra=['f.csv'])[0] == 1, 'nothing failed: no exit')

# every scoring script the nightly runs ends through finish()
cmds = set(re.findall(r"run\.sh\('[^']*', \['python3', '(scoring/\w+\.py)'", open(os.path.join(V, 'nightly.py')).read())) | {'scoring/scorecard.py'}
ok(len(cmds) >= 6, cmds)
for c in sorted(cmds):
    t = ast.parse(open(os.path.join(V, c)).read())
    ok(any(isinstance(x, ast.Call) and getattr(x.func, 'attr', '') == 'finish' for x in ast.walk(t)), f'{c} never calls step_ok.finish: a failed part would report ok')
for f in ('guide_call_log.py', 'preprint_log.py'): ok('step_ok.finish(' in open(os.path.join(os.path.dirname(V), 'routines', f)).read(), f)

# the logs: a damaged file raises and stays as it is
import guide_call_log as g, preprint_log as pl, llm_view as lv, consensus_calls as cc
for m, f in ((g, 'LOG'), (pl, 'LOG')):
    keep = getattr(m, f); setattr(m, f, p)
    try: m.load(); ok(False, f'{m.__name__} read a damaged log as empty')
    except S.Unreadable: ok(open(p).read() == '{"rows": {"A": 1', 'left as it was')
    setattr(m, f, os.path.join(T, 'none.json')); ok(m.load()['rows'] == {}, 'first run'); setattr(m, f, keep)
for m, f, call in ((lv, 'LOG', lambda: lv.log('2026-12-21')), (cc, 'OUT', lambda: cc.run('2026-12-21'))):
    keep = getattr(m, f); setattr(m, f, p)
    try: call(); ok(False, f'{m.__name__} read a damaged log as empty')
    except S.Unreadable: ok(open(p).read() == '{"rows": {"A": 1', 'left as it was')
    setattr(m, f, keep)

# std_model_log takes score_live.py's closes() out by name; a name it lacked (functools, since 11-30) left it with no session calendar, unseen
import std_model_log as sm_
ns = sm_._score_live_helpers(); ok(len(ns['closes']('SPY')) > 200 and not S._NOTES, 'SPY calendar read')

# scorecard: one section raising leaves the other one written and the step failed (its own __main__, with the section stubbed)
src = open(os.path.join(H, 'scorecard.py')).read(); main = src[src.index("if __name__ == '__main__':\n    def safe"):]
for boom, want in ((True, 1), (False, 0)):
    code_ = ("import sys, os, json, datetime as dt\nsys.path.insert(0, %r)\nimport step_ok\nH = %r; D = '2026-12-21'\n__doc__ = 'x'\n" % (H, T)
             + "def forecasts(): return {'12m': {'status': 'fine'}}\ndef live_book():\n    %s\n" % ("raise KeyError('NFLX')" if boom else "return {'status': 'No fills'}") + main)
    r = subprocess.run([sys.executable, '-c', code_], capture_output=True, text=True); o = json.load(open(os.path.join(T, 'scorecard.json')))
    ok(r.returncode == want and o['forecasts']['12m']['status'] == 'fine' and (not boom or ("KeyError('NFLX')" in r.stderr and o['live_book']['error'])), r.stderr)

# every `except` in the steps' own files was decided: it raises, notes, or says why not
ROUT = os.path.join(os.path.dirname(V), 'routines')
steps = {os.path.join(V, c) for c in cmds} | {os.path.join(H, f) for f in ('target_ic.py', 'consensus_calls.py')} | {os.path.join(ROUT, f) for f in ('guide_call_log.py', 'preprint_log.py', 'moved_print.py')}
def undecided(src):
    L = src.split('\n'); out = []
    for h in ast.walk(ast.parse(src)):
        if not isinstance(h, ast.ExceptHandler): continue
        does = any(isinstance(x, ast.Raise) or (isinstance(x, ast.Call) and (getattr(x.func, 'attr', None) or getattr(x.func, 'id', '')) in ('note', 'fail')) for x in ast.walk(h))
        if not does and '# caught:' not in '\n'.join(L[h.lineno - 1:h.end_lineno]): out.append(h.lineno)
    return out
ok(undecided('try: a()\nexcept Exception: pass\n') == [2] and not undecided('try: a()\nexcept Exception: pass  # caught: why\n'), 'the check itself')
for f in sorted(steps): u = undecided(open(f).read()); ok(not u, f'{f}: `except` at line {u} neither raises, notes nor says why ("# caught: ...")')
for f in sorted(steps - {os.path.join(ROUT, 'moved_print.py')}): ok('step_ok.watch()' in open(f).read(), f'{f} does not watch its reads')

# watch: against a server on this machine
import http.server, runs_store, source_gate, threading, urllib.error, urllib.request
hits = {}
class Web(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = self.path; hits[u] = hits.get(u, 0) + 1; kind = u.split('/')[1].split('?')[0]
        st = {'none': 404, 'busy': 429}.get(kind, 429 if kind == 'once' and hits[u] == 1 else 200)
        b = b'<html>blocked</html>' if kind == 'page' else b'{"a": 1}'
        self.send_response(st); self.send_header('Content-Length', str(len(b) + (50 if kind == 'cut' else 0))); self.end_headers(); self.wfile.write(b)
web = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Web); threading.Thread(target=web.serve_forever, daemon=True).start()
B = f'http://127.0.0.1:{web.server_port}'
source_gate.STATE = os.path.join(T, 'gate.json'); source_gate._MEM.clear()
S.watch(); real = json.loads; S.watch(); ok(json.loads is real, 'watch twice wraps once')
def get(u): return json.load(urllib.request.urlopen(B + u, timeout=5))
def quiet(f, *a):
    try: return f(*a)
    except Exception: return None
def after(f):
    S._UNREAD.clear(); S._NOTES.clear(); f(); return S.unread()
ok(after(lambda: quiet(get, '/fine')) == [] and get('/fine') == {'a': 1}, 'a good read: nothing, and the same answer')
r = after(lambda: quiet(get, '/busy?s=A&crumb=SECRET&apikey=SECRET')); ok(len(r) == 1 and '429' in r[0] and 's=A' in r[0] and 'SECRET' not in r[0], r)
ok(code(S.finish, 's')[0] == 1, 'the step fails'); ok(after(lambda: quiet(get, '/none')) == [], '404 is an answer')
ok(after(lambda: [quiet(get, '/once?1') for _ in range(2)]) == [], 'a retry that works')
def one(): return quiet(get, '/once?2')
def other(): return quiet(get, '/once?2')
ok(len(after(lambda: (one(), other()))) == 1, 'read well by someone else later: the first caller still went without')
S.recovered(B + '/once?2'); ok(S.unread() == [], 'recovered')
ok(len(after(lambda: quiet(get, '/cut'))) == 1, 'body cut off'); ok(len(after(lambda: quiet(get, '/page'))) == 1, 'a page where JSON was expected')
ok(len(after(lambda: [quiet(source_gate.get_json, B + u) for u in ('/page?A', '/fine?B')])) == 1, "A's block page is still named after B's good answer")
source_gate._mark('127.0.0.1', 'test'); r = after(lambda: quiet(source_gate.get_json, B + '/fine')); ok(len(r) == 1 and 'marked down' in r[0], r); source_gate._MEM.clear(); os.remove(source_gate.STATE)
keep = runs_store.read_bytes; b_ = {'A': b'{"x": ', 'B': b'{"x": 1}'}; runs_store.read_bytes = lambda d, s, f: b_[s]
r = after(lambda: ok([runs_store.load_json('2026-12-21', s, 'result.json') for s in 'AB'] == [None, {'x': 1}], 'as before')); ok(len(r) == 1, r); runs_store.read_bytes = keep
def curl(u, *a): return subprocess.run(['curl', '-sS', '-o', os.path.join(T, 'x'), '-w', '%{http_code}', *a, B + u], capture_output=True, text=True).stdout
ok(len(after(lambda: ok(curl('/busy') == '429', 'as before'))) == 1 and after(lambda: curl('/fine')) == [] and after(lambda: curl('/none')) == [], 'curl')
ok(len(after(lambda: [quiet(get, f'/busy?{i}') for i in range(5)])) == 1, 'many alike from one host: one line')

# damaged inputs in the steps
import eps_checks as ec, eps_path as ep, scorecard as sc_, target_ic as ti
hp = sm_._score_live_helpers(); hp['splits'].cache_clear(); hp['V'] = T; os.makedirs(os.path.join(T, 'analyst_weights', 'history'), exist_ok=True)
open(os.path.join(T, 'analyst_weights', 'history', 'px_ZZZ.csv'), 'w').write('Date,Stock Splits\n2026-01-02,ten\n'); S._NOTES.clear()
ok(hp['basis']('ZZZ', '2026-01-01', '2026-12-01', 10.0, {'2026-01-01': 10.0}) == (None, 'split history not read') and 'ZZZ' in S._NOTES[0], 'damaged split history: not scored, named')
hp['PORT'] = T; os.makedirs(os.path.join(T, 'data'), exist_ok=True); open(os.path.join(T, 'data', 'splits_extra.json'), 'w').write('{'); ok(quiet(hp['_known_splits']) is None, 'damaged splits file raises')
keep = ep.BASIS_FILE; ep.BASIS_FILE = p
try: ep.basis('AVGO'); ok(False, 'a damaged basis file read as no basis')
except ValueError: ok(True, '')
S._NOTES.clear(); asked = []; keep_ = ec._json, ec._yahoo, ec._cached, pl.yahoo_closes; ec._json = lambda *a: asked.append(a); ec._yahoo = lambda *a: asked.append(a); pl.yahoo_closes = lambda *a: asked.append(a)
r = pl.street_for('AVGO', dict(text='consensus EPS forecast for the quarter is $2.00'), 'Jan 2027'); ok(r[0] is None and 'basis' in r[1] and S._NOTES and not asked, r)
row = dict(symbol='AVGO', date='2026-12-09', session='2026-12-10', fiscal_quarter='Oct 2026', release=dict(url='u')); o = dict(warnings=[], failed=[]); was = dict(row)
pl.score('2026-12-21', dict(rows={'AVGO 2026-12-09': row}), o, {'AVGO': dict(history=[dict(date_reported='2026-12-09', eps=9.9)])}); ok(row == was and o['failed'] and not asked, 'basis unreadable: nothing saved, asked again')
ep.BASIS_FILE = os.path.join(T, 'none.json'); ok(ep.basis('AVGO') is None, 'no file: none'); ep.BASIS_FILE = keep
S._NOTES.clear(); ec._cached = lambda k, w, f: f(); ec._json = lambda *a: {'data': None}
def none(*a): raise urllib.error.HTTPError('u', 404, 'Not Found', {}, None)
ec._yahoo = none; ok(ec.street('ZZZ', 'Dec 2026', None) == [] and not S._NOTES, 'a name neither source covers: no figure, no failure')
ec._json = lambda *a: {'data': {'quarterlyForecast': {'rows': [{'fiscalEnd': 'Dec 2026'}]}}}; ec.street('ZZZ', 'Dec 2026', None); ok(len(S._NOTES) == 1, 'a row in another form is a failure')
ec._json, ec._yahoo, ec._cached, pl.yahoo_closes = keep_
keep = ec.SEC_UA, ec.time.sleep; ec.SEC_UA = 'x'; ec.time.sleep = lambda s: None
try: ec._sec(B + '/busy?x'); ok(False, "SEC's error page read as the release")
except RuntimeError as e: ok('429' in str(e) and hits['/busy?x'] == 3, 'asked three times')
ok(ec._sec(B + '/fine') == '{"a": 1}', 'the page without the status'); ec.SEC_UA, ec.time.sleep = keep
keep = runs_store.load_json, ti.SIG; ti.SIG = os.path.join(T, 'sig.json'); runs_store.load_json = lambda *a: None; S._NOTES.clear()
ok(ti.signals() == {} and json.load(open(ti.SIG)) == {} and S._NOTES, 'an unreadable result is not saved as an empty one'); runs_store.load_json, ti.SIG = keep
# consensus feed down on an old snapshot: named, and no point stamped with tonight's date
import nasdaq_est
keep = cc.EST, nasdaq_est.save; cc.EST = T; json.dump(dict(retrieved_utc='2026-01-01T00:00:00Z', records=[]), open(os.path.join(T, 'ZZZ.json'), 'w'))
def down(s): raise RuntimeError('feed down')
nasdaq_est.save = down; S._NOTES.clear(); cc.consensus('ZZZ', '2026-12-21'); ok(any('ZZZ: consensus refresh' in x for x in S._NOTES), S._NOTES); cc.EST, nasdaq_est.save = keep
# an entry of a log that another thread changed meanwhile is not saved: the step fails, naming it
keep = pl.shared_json.save; pl.shared_json.save = lambda *a, **k: ['rows / ZZZ']
for m in (pl, g): S._NOTES.clear(); m.save({}); ok(len(S._NOTES) == 1 and 'rows / ZZZ' in S._NOTES[0], S._NOTES)
import runpy
keep_ = pl.shared_json.load, sys.argv; pl.shared_json.load = lambda *a, **k: dict(rows={'ZZZ 2026-12-21': dict(symbol='ZZZ')}); import sales_metrics; sell = sales_metrics.file_sell_side; sales_metrics.file_sell_side = lambda *a: {}
for f, a in (('guide_call_log', ['--guide', 'ZZZ', '2026-12-21', 'eps', '1', '2', 'u']), ('preprint_log', ['--sell-side', 'ZZZ', '2026-12-21', 'm', '1', 'https://u'])):
    S._NOTES.clear(); sys.argv = [f] + a
    try: runpy.run_path(os.path.join(os.path.dirname(g.__file__), f + '.py'), run_name='__main__'); ok(False, f'{f}: a figure filed by hand and not saved read as saved')
    except SystemExit as e: ok('rows / ZZZ' in str(e.code), (f, e.code))
pl.shared_json.load, sys.argv = keep_; sales_metrics.file_sell_side = sell
S._NOTES.clear(); mv = pl.mp; mv.enter('ZZZ', 'Dec 2026', '2027-01-05', 'after', False, 'u'); ok('company dates rows / ZZZ' in S._NOTES[0], S._NOTES)
pl.shared_json.save = keep; S._NOTES.clear()
web.shutdown()
print(f'test_step_ok: {n} checks passed')

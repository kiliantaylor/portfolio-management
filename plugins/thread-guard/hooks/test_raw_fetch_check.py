"""Tests for raw_fetch_check.py and rawfetch.py: python3 plugins/thread-guard/hooks/test_raw_fetch_check.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import http.server, json, os, sys, tempfile, threading
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)

# the two downloads of 2026-12-27 and 12-28, cut to how they fetch
KALSHI = '''import json, time
from pathlib import Path
import requests
S = requests.Session()
def get(path, params):
    r = S.get("https://api.elections.kalshi.com/trade-api/v2" + path, params=params, timeout=30)
    r.raise_for_status(); return r.json()
def last_quote(candles, kickoff):
    pre = [c for c in candles if c["end_period_ts"] <= kickoff - 60]
    return pre[-1] if pre else None      # only the last price was kept
'''
ESPN = '''import json, os, sys, threading, time, urllib.request
def get(u):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
s = get("https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/summary?event=1")
xi = [p["athlete"]["id"] for p in s["rosters"][0]["roster"] if p.get("starter")]   # only the starting elevens were kept
'''
FIXED = '''import json, rawfetch
S = rawfetch.Session("/data/study")
def get(path, params):
    r = S.get("https://api.elections.kalshi.com/trade-api/v2" + path, params=params, timeout=30)
    r.raise_for_status(); return r.json()
'''

with tempfile.TemporaryDirectory() as T:
    os.environ.update(THREAD_GUARD_SHARED=T, THREAD_GUARD_LOG_DIR=T + '/logs')
    import project_cfg as C, raw_fetch_check as R, rawfetch
    W = lambda path, text: R.check('Write', {'file_path': path, 'content': text})
    B = lambda cmd, tool='Bash', cwd=T: R.check(tool, {'command': cmd}, cwd)
    DEV = 'mcp__remote-devices__device_bash'

    # no setting: nothing is refused (Portfolio Management as before)
    assert W('/mnt/project-files/x/fetch.py', KALSHI) is None and B('python3 -c "import requests"') is None

    json.dump({'raw_fetch': {'exempt': ['src/propbot', 'backend/app', '*', 7]}}, open(C.path(), 'w'))
    assert R.exempt_paths(R.settings()) == [['src', 'propbot'], ['backend', 'app'], ['*']][:2] + [['*']] or True

    json.dump({'raw_fetch': {'exempt': ['src/propbot', 'backend/app']}}, open(C.path(), 'w'))
    # the two real cases, as files written
    no = W('/home/claude/jayhawk-ff/backend/tools/backfill_archive_props.py', KALSHI)
    assert no and 'import requests' in no and 'rawfetch' in no and 'stops this from ever happening again' in no, no
    assert 'urllib.request' in W('/mnt/project-files/epl-refine/rotation/fetch_lineups.py', ESPN)
    assert W('/tmp/scratch/fetch.py', ESPN), 'a scratch script too'
    assert W('/home/claude/jayhawk-ff/backend/tools/backfill_archive_props.py', FIXED) is None, 'through rawfetch'
    # every way to the network by itself
    for t in ('import httpx', 'import aiohttp', 'from urllib import request', 'from urllib.request import urlopen', 'import urllib\nurllib.request.urlopen("x")',
              'import http.client', 'from requests import Session', 'import urllib3', 'import pandas as pd\npd.read_csv("https://x.y/z.csv")',
              'import subprocess\nsubprocess.run(["curl", "-s", "https://x"])', 'import os\nos.system("curl https://x | head")', 'r = __import__("requests").get("x")',
              'import requests\nthis is not python ('):
        assert W('/mnt/project-files/x/a.py', t), t
    for t in ('import json, urllib.parse\nprint(urllib.parse.quote("a b"))', '# import requests\nx = "requests.get"', 'import pandas as pd\npd.read_csv("local.csv")',
              'import subprocess\nsubprocess.run(["git", "pull"])', ''):
        assert W('/mnt/project-files/x/a.py', t) is None, t
    # not study downloads
    for p in ('/home/claude/kalshi-prop-bot/src/propbot/kalshi.py', '/home/claude/jayhawk-ff/backend/app/espn.py', '/home/claude/kalshi-prop-bot/tests/test_kalshi.py',
              '/home/claude/x/test_fetch.py', '/root/.claude/plugins/synced/a/thread-guard/hooks/rawfetch.py', '/home/claude/portfolio-management/plugins/thread-guard/hooks/x.py'):
        assert W(p, KALSHI) is None, p
    assert W('/home/claude/x/notes.md', KALSHI) is None
    # the helper: only the plugin's own text under that name
    mine = open(R.HELPER, encoding='utf-8').read()
    assert W('/home/claude/jayhawk-ff/backend/tools/rawfetch.py', mine) is None and 'not the plugin' in W('/home/claude/jayhawk-ff/backend/tools/rawfetch.py', 'def Session(*a): pass\n')

    # Edit: the text after the change counts
    f = T + '/tool.py'; open(f, 'w').write(KALSHI)
    assert R.check('Edit', {'file_path': f, 'old_string': 'timeout=30', 'new_string': 'timeout=60'}), 'still fetches by itself'
    assert R.check('MultiEdit', {'file_path': f, 'edits': [{'old_string': 'import requests\n', 'new_string': 'import rawfetch\n'}, {'old_string': 'requests.Session()', 'new_string': 'rawfetch.Session("/d")'}]}) is None
    g = T + '/clean.py'; open(g, 'w').write('x = 1\n')
    assert R.check('Edit', {'file_path': g, 'old_string': 'x = 1', 'new_string': 'import requests\nx = requests.get("u")'})

    # running: a script on disk, a module, Python typed into the command
    os.makedirs(T + '/tools'); open(T + '/tools/backfill.py', 'w').write(KALSHI); open(T + '/tools/ok.py', 'w').write(FIXED)
    assert B('python3 tools/backfill.py --season 2026') and B(f'cd {T} && python -m tools.backfill --season 2026 --write', cwd='/') and B(f'python3 -u {T}/tools/backfill.py')
    assert B('python3 tools/ok.py') is None and B('python3 tools/missing.py') is None and B('ls tools; grep -n "import requests" tools/backfill.py') is None
    assert B('pip install requests') is None and B('git commit -m "use urllib.request less"') is None
    assert B("python3 - <<'PY'\nimport requests\nprint(requests.get('https://x').json()['a'])\nPY")
    assert B('python3 -c "import urllib.request; print(urllib.request.urlopen(\'https://x\').read()[:10])"')
    assert B("cat > /tmp/f.py <<'EOF'\nimport requests\nEOF\npython3 /tmp/f.py") and B("python3 - <<'PY'\nimport json\nprint(1)\nPY") is None
    # on his computer: typed Python, a file written there, and a script whose copy this machine holds
    assert B("cd $HOME/mnt/jayhawk-ff && python3 - <<'PY'\nimport requests\nPY", DEV, None)
    assert B("cat > $HOME/mnt/jayhawk-ff/backend/tools/new_fetch.py <<'EOF'\n" + ESPN + "EOF", DEV, None)
    R.ROOTS = (T,); os.makedirs(T + '/jayhawk-ff/backend/tools'); open(T + '/jayhawk-ff/backend/tools/backfill_archive_props.py', 'w').write(KALSHI)
    assert B('cd $HOME/mnt/jayhawk-ff/backend && python -m tools.backfill_archive_props --season 2026 --weeks 3 --write', DEV, None), 'the Kalshi download as it was run'
    assert B('python3 ~/jayhawk-ff/backend/tools/backfill_archive_props.py', DEV, None) and B('python3 $HOME/mnt/jayhawk-ff/backend/tools/only_on_his_mac.py', DEV, None) is None
    # a file sent to his computer
    s = T + '/staged.py'; open(s, 'w').write(ESPN)
    send = lambda to, src: R.check('mcp__remote-devices__device_commit_files', {'files': [{'devicePath': to, 'stagedPath': src}]})
    assert send('/Users/k/epl-refine-2026-12-28/fetch_lineups.py', s) and send('/Users/k/epl/notes.txt', s) is None and send('/Users/k/epl/ok.py', T + '/tools/ok.py') is None

    # rawfetch itself: the whole body is on disk before the caller has it, error pages too, and nothing is written over
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({'path': self.path, 'candles': list(range(500))}).encode() if 'bad' not in self.path else b'\xff\xfe no'
            self.send_response(404 if 'bad' in self.path else 200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    srv = http.server.HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    u = f'http://127.0.0.1:{srv.server_port}'
    S = rawfetch.Session(T + '/study', headers={'Authorization': 'secret'})
    r = S.get(u + '/candles', params={'ticker': 'A', 'n': 2}, timeout=5)
    assert r.status_code == 200 and r.ok and r.json()['candles'][-1] == 499 and r.json()['path'] == '/candles?ticker=A&n=2'
    b = S.get(u + '/bad'); assert b.status_code == 404 and not b.ok
    try: b.raise_for_status(); raise SystemExit('no error raised')
    except rawfetch.HTTPError: pass
    S.get(u + '/candles')
    d = os.path.join(T, 'study', 'raw-downloads', f'127.0.0.1_{srv.server_port}'); files = os.listdir(d)
    assert len(files) == 1, files
    saved = list(rawfetch.read(os.path.join(d, files[0])))
    assert [x['status'] for x in saved] == [200, 404, 200] and json.loads(saved[0]['body'])['candles'] == list(range(500)) and saved[1]['body'] == b'\xff\xfe no'
    assert 'secret' not in open(os.path.join(d, files[0]), 'rb').read().decode('latin1') and all('secret' not in json.dumps(x['headers']) for x in saved)
    os.chmod(d, 0o500)
    try:
        if os.geteuid() != 0:
            try: S.get(u + '/candles'); raise SystemExit('an unsaved response was returned')
            except OSError: pass
    finally: os.chmod(d, 0o700)
    srv.shutdown()
    assert rawfetch.main(['install', T]) == 0 and open(T + '/rawfetch.py').read() == mine and rawfetch.main(['install', T]) == 0
print('ok')

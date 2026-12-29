"""Tests for source_gate.py and the earnings-date fallback (2026-12-21: api.nasdaq.com accepted connections and never answered; the
after-targets run sat 37+ min in earnings_miss / expected_miss). Local sockets only, no network. python3 test_source_gate.py"""
import json, os, socket, sys, tempfile, threading, time, http.server
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import source_gate as sg

TMP = tempfile.mkdtemp(); sg.STATE = os.path.join(TMP, 'source_gate.json')
fails = []


def check(ok, msg):
    print(('ok  ' if ok else 'FAIL') + ' ' + msg)
    if not ok: fails.append(msg)


# a server that accepts and never answers (what api.nasdaq.com does from the containers)
hang = socket.socket(); hang.bind(('127.0.0.1', 0)); hang.listen(8); HP = hang.getsockname()[1]
held = []
threading.Thread(target=lambda: [held.append(hang.accept()) for _ in range(8)], daemon=True).start()


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        code, body = (404, b'{}') if self.path == '/missing' else (200, b'{"ok": 1}')
        self.send_response(code); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass


srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); OP = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ['NO_PROXY'] = os.environ['no_proxy'] = '127.0.0.1,localhost'

t = time.time()
try: sg.get_json(f'http://127.0.0.1:{HP}/x', timeout=1, tries=2); check(False, 'a hanging host raises')
except sg.SourceDown: check(True, 'a hanging host raises SourceDown')
el = time.time() - t
check(el < 5, f'bounded: two 1 s tries took {el:.1f}s (old code: 30 s x 3 tries per page)')
check(bool(sg.down('127.0.0.1')), 'the host is marked down after the hang')
check('127.0.0.1' in json.load(open(sg.STATE)), 'the mark is on disk, so the next nightly script skips it too')
t = time.time()
try: sg.get_json(f'http://127.0.0.1:{OP}/', timeout=1); check(False, 'a marked host is skipped')
except sg.SourceDown: check(time.time() - t < 0.2, 'a marked host is skipped at once, no wait')
sg._MEM.clear(); os.remove(sg.STATE)
check(sg.get_json(f'http://127.0.0.1:{OP}/') == {'ok': 1}, 'a live host answers')
try: sg.get_json(f'http://127.0.0.1:{OP}/missing'); check(False, '404 raises')
except sg.SourceDown: check(False, 'a 404 is an answer, not a dead host')
except Exception: check(not sg.down('127.0.0.1'), 'a 404 raises but does not mark the host down')

# earnings_miss.fetch: Nasdaq down -> Yahoo rows and date, and the error says so (no silent skip)
import earnings_miss as em
def dead(url, tries=2): raise sg.SourceDown('api.nasdaq.com skipped: marked down (test)')
em.get_json = dead
YROW = dict(fiscal_quarter='Oct 2026', date_reported='2026-11-12', eps=4.16, consensus=4.0544, source=em.YSRC, url='u')
def sadead(s): raise RuntimeError('Stock Analysis down (test)')
em._sa_date = sadead  # the date fallback asked before Yahoo (2026-12-21): no live page in a test
em._yahoo = lambda s: ([YROW], dict(date=None, estimated_date='2027-02-11', timing=None, source='Yahoo Finance calendar', text='t'))
rows, nxt, err = em.fetch('AMAT')
check(rows == [YROW] and nxt['estimated_date'] == '2027-02-11', 'Nasdaq down: rows and next date come from Yahoo')
check('Nasdaq table' in err and 'Nasdaq date' in err and 'used Yahoo for the table and the date' in err, f'the record says which source failed: {err[:90]}')
def ydead(s): raise RuntimeError('HTTP Error 429')
em._yahoo = ydead
rows, nxt, err = em.fetch('AMAT')
check(rows == [] and nxt is None and 'Yahoo fallback failed' in err, 'both down: empty, and the error names both')

# history merge: a Yahoo row never replaces or duplicates a stored Zacks row; it fills a missing report
em.HIST, em.OUT = os.path.join(TMP, 'h.json'), os.path.join(TMP, 'o.json')
zacks = dict(fiscal_quarter='Oct 2026', date_reported='2026-11-13', eps=4.16, consensus=4.06, source=em.SOURCE, url='z', first_seen='x')
json.dump({'AMAT': {'2026-11-13': zacks}}, open(em.HIST, 'w'))
new = dict(YROW, fiscal_quarter='Jan 2027', date_reported='2027-02-12', eps=4.5, consensus=4.37)
em.fetch = lambda s: ([YROW, new], None, 'used Yahoo for the table')
em.month_end_close = lambda s, d: None
em.main(['2026-12-18', 'AMAT'])
h = json.load(open(em.HIST))['AMAT']
check(h['2026-11-13']['consensus'] == 4.06 and '2026-11-12' not in h, 'the Yahoo row one day off the stored Zacks row is skipped')
check(h.get('2027-02-12', {}).get('source') == em.YSRC, 'a report the stored history lacks is filled from Yahoo, tagged with its source')
check('AMAT' in json.load(open(em.OUT))['_meta']['fetch_errors'], 'the fallback is listed in fetch_errors')

print(f'{len(fails)} failed' if fails else 'all checks passed'); sys.exit(1 if fails else 0)

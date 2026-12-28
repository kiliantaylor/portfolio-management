#!/usr/bin/env python3
"""The one way a study script downloads: every response is saved whole, as it came, before the script sees it.

Why (Kilian 2026-12-28, in his betting project, after a Kalshi price download kept only the last price of each market and an ESPN
download kept only the starting lineups, so both had to be fetched again: "please ensure the block you are writing stops this from
ever happening again"). A script that filters while it downloads loses what it did not think of. Here the filter can only run on a
copy: the full body is on disk first.

    import rawfetch
    S = rawfetch.Session('/path/to/study-folder')          # responses go to /path/to/study-folder/raw-downloads/
    r = S.get('https://api.example.com/x', params={'a': 1}, headers={...}, timeout=30)
    r.status_code, r.text, r.content, r.json(), r.raise_for_status()      # as with requests
    rawfetch.get(url, store='/path/to/study-folder')        # one call without a session

WHAT IS SAVED: one line per response, whatever its status, in raw-downloads/<host>/<day>-<process>.jsonl.gz: the time, the method, the
full address with its parameters, the status, the response headers and the whole body (text, or base64 when it is not text). Lines are
only ever added; no file is opened for writing over. A response that cannot be saved is not handed to the script: the call raises.
Request headers are not saved (they hold keys and cookies).

    python3 rawfetch.py read FILE.jsonl.gz [...]            each saved response as one JSON line, to read a download back
    python3 rawfetch.py install DIR                         put this file into DIR, for scripts there to import

Pure standard library, Python 3.8 and later. The copy in the thread-guard plugin is the original; raw_fetch_check.py refuses any other text under this name.
Tests: python3 test_rawfetch.py
"""
import base64, gzip, json, os, sys, threading, time, urllib.error, urllib.parse, urllib.request

FOLDER = 'raw-downloads'
_LOCK = threading.Lock()


class HTTPError(Exception):
    def __init__(self, response):
        super().__init__(f'{response.status_code} for {response.url}'); self.response = response


class Response:
    def __init__(self, url, status, headers, body):
        self.url, self.status_code, self.headers, self.content = url, status, headers, body

    @property
    def ok(self): return 200 <= self.status_code < 400

    @property
    def text(self): return self.content.decode('utf-8', 'replace')

    def json(self): return json.loads(self.content)

    def raise_for_status(self):
        if not self.ok: raise HTTPError(self)


def _save(store, method, url, status, headers, body):
    """Adds the response to today's file of its host and process. Raises when it cannot: an unsaved response is never used."""
    host = urllib.parse.urlsplit(url).netloc.replace(':', '_') or 'unknown'
    d = os.path.join(store, FOLDER, host)
    os.makedirs(d, exist_ok=True)
    try: text, enc = body.decode('utf-8'), 'text'
    except UnicodeDecodeError: text, enc = base64.b64encode(body).decode('ascii'), 'base64'
    line = json.dumps({'t': time.time(), 'method': method, 'url': url, 'status': status, 'headers': headers, 'encoding': enc, 'body': text}, separators=(',', ':')) + '\n'
    path = os.path.join(d, time.strftime('%Y-%m-%d', time.gmtime()) + f'-{os.getpid()}.jsonl.gz')
    with _LOCK:
        with open(path, 'ab') as f:   # one gzip member per response, added at the end: nothing already there is touched
            f.write(gzip.compress(line.encode('utf-8'))); f.flush(); os.fsync(f.fileno())
    return path


class Session:
    """A requests-like session whose every response is saved before it is returned."""

    def __init__(self, store, headers=None):
        if not store: raise ValueError('rawfetch.Session(store): name the folder the downloads are kept in')
        self.store, self.headers = os.path.abspath(os.path.expanduser(str(store))), dict(headers or {})
        os.makedirs(os.path.join(self.store, FOLDER), exist_ok=True)

    def request(self, method, url, params=None, headers=None, data=None, json_body=None, timeout=30):
        if params:
            url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params, doseq=True)
        h = {**self.headers, **(headers or {})}
        if json_body is not None: data = json.dumps(json_body).encode('utf-8'); h.setdefault('Content-Type', 'application/json')
        if isinstance(data, str): data = data.encode('utf-8')
        req = urllib.request.Request(url, data=data, headers=h, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: status, hdrs, body = r.status, dict(r.headers.items()), r.read()
        except urllib.error.HTTPError as e:   # an error page is a response too: saved, then returned with its status
            status, hdrs, body = e.code, dict(e.headers.items()) if e.headers else {}, e.read()
        _save(self.store, method.upper(), url, status, hdrs, body)
        return Response(url, status, hdrs, body)

    def get(self, url, **kw): return self.request('GET', url, **kw)

    def post(self, url, json=None, **kw): return self.request('POST', url, json_body=json, **kw)


def get(url, store, **kw): return Session(store).get(url, **kw)


def read(path):
    """Every response saved in one file, oldest first; body as bytes."""
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for line in f:
            r = json.loads(line)
            r['body'] = base64.b64decode(r['body']) if r.pop('encoding') == 'base64' else r['body'].encode('utf-8')
            yield r


def main(argv):
    if argv[:1] == ['read'] and len(argv) > 1:
        for p in argv[1:]:
            for r in read(p): print(json.dumps({**r, 'body': r['body'].decode('utf-8', 'replace')}))
        return 0
    if argv[:1] == ['install'] and len(argv) == 2:
        to = os.path.join(argv[1], 'rawfetch.py')
        with open(os.path.abspath(__file__), 'rb') as f: mine = f.read()
        if os.path.exists(to) and open(to, 'rb').read() == mine: print('already there:', to); return 0
        with open(to, 'wb') as f: f.write(mine)
        print('installed:', to); return 0
    print(__doc__); return 2


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))

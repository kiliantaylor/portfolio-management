"""How a nightly scoring step says that a part of it failed (2026-12-22; design thread-guard/scoring_errors_1222/design.md).

nightly.py reads one thing from a step: its exit status. A step that catches an exception so that the rest can still be computed must
therefore write what it has and then exit through finish(), naming the part that failed. Before this, scorecard.py wrote a section with
status "error" and exited 0, and the nightly reported ok.

read(path, default)   default only when the file does not exist. A file that is there and does not parse raises, naming it: read as
                      empty, a damaged forecast log would be saved back empty.
failed(record)        'path: text' for every text under a key 'error' or '*_error' in a record that is rebuilt whole each run.
finish(step, record, extra)   exits 1 with those parts and the extra ones; returns when there are none. Call it last, after writing.
Tests: python3 valuation/scoring/test_step_ok.py (also: every scoring script nightly.py runs calls finish).
note(what, why)       a failure caught on the way: one list for the process, whoever imports this module; finish names it.
watch()               first line of a step run as a program. Watches the reads themselves, so a failed one is known even when a helper
                      swallows it: web requests (opening and body), JSON parsing, curl, and hosts source_gate skips as down. It changes
                      no answer. A failed read is forgotten only when the same caller later reads the same thing well (a retry); text
                      parsed with no file or address of its own is never forgotten. HTTP 404 and a missing file are answers.
recovered(what)       for a retry made outside the call chain that failed (the first try ran in a worker thread).
Not seen: in a helper that does not call note, an answer that parses but changed its form (a web page that is not JSON included), or a
calculation error, that the helper swallows.
In the steps' own files every `except` raises, notes, or says why not in a "# caught:" comment (test_step_ok.py checks this)."""
import json, os, re, subprocess, sys, threading, urllib.parse, urllib.request
import http.client

_NOTES, _UNREAD, _LOCK = [], {}, threading.RLock()  # notes in order; (what was read, call chain) -> why it is unread
_ON = False
_SECRET = ('crumb', 'apikey', 'api_key', 'token', 'key')  # never printed; crumb is also left out of the identity (a retry gets a new one)


class Unreadable(RuntimeError):
    """A saved file is there but does not parse."""


def read(path, default):
    try:
        with open(path) as f: return json.load(f)
    except FileNotFoundError: return default
    except (OSError, ValueError) as e: raise Unreadable(f'{path} is there but cannot be read ({type(e).__name__}: {str(e)[:120]}); left as it is') from e


def failed(record, at=''):
    out = []
    if isinstance(record, dict):
        for k, v in record.items():
            here = f'{at}.{k}' if at else str(k)
            if isinstance(v, str) and v and (k == 'error' or str(k).endswith('_error')): out.append(f'{at or k}: {v}')
            else: out += failed(v, here)
    elif isinstance(record, list):
        for i, v in enumerate(record): out += failed(v, f'{at}[{i}]')
    return out


def note(what, why):
    if getattr(why, 'code', None) == 404: return  # source: HTTP 404 Not Found is an answer: the source has no such thing
    t = f'{what}: {type(why).__name__}: {str(why)[:160]}' if isinstance(why, BaseException) else f'{what}: {str(why)[:200]}'
    with _LOCK:
        if t not in _NOTES: _NOTES.append(t)


def _chain():
    """The project functions on the stack, outermost first (this module and the standard library left out)."""
    f, out = sys._getframe(1), []
    while f:
        c = f.f_code
        if c.co_filename != __file__ and '/project-files/' in os.path.abspath(c.co_filename): out.append((c.co_filename, c.co_name))
        f = f.f_back
    return tuple(reversed(out))


def _mark(what, why):
    with _LOCK: _UNREAD[(what, _chain())] = why


def _good(what):
    with _LOCK: _UNREAD.pop((what, _chain()), None)


def recovered(what):
    """what: the address (or file) as asked for; every failed read of it is forgotten."""
    k = _ident(what)
    with _LOCK:
        for x in [x for x in _UNREAD if x[0] == k]: _UNREAD.pop(x)


def _strip(u, drop):
    p = urllib.parse.urlsplit(u)
    if not p.query: return u
    q = '&'.join(x for x in p.query.split('&') if x.split('=')[0].lower() not in drop)
    return urllib.parse.urlunsplit(p._replace(query=q))


def _ident(u, data=None):
    return _strip(str(u), ('crumb',)) + (f' data {data!r}' if data else '')


def _shown(what): return re.sub(r'(?i)\b(%s)=[^&\s\'"]*' % '|'.join(_SECRET), r'\1=...', what)[:200]


def unread():
    """What is still unread now, one text each."""
    with _LOCK: one = sorted({(_shown(w), why) for (w, _), why in _UNREAD.items()})
    host = {}
    for w, why in one: host.setdefault((urllib.parse.urlsplit(w).hostname, why), []).append(w)
    return [f'{v[0]} not read ({why})' if h is None or len(v) == 1 else f'{h}: {len(v)} reads failed ({why}), first {v[0]}' for (h, why), ws in host.items() for v in ([[w] for w in ws] if h is None else [ws])]


def watch():
    global _ON
    if _ON: return
    _ON = True
    real_open, real_read, real_loads, real_load, real_run = (urllib.request.OpenerDirector.open, http.client.HTTPResponse.read, json.loads,
                                                             json.load, subprocess.run)
    here = threading.local()  # .name: the file or address json.load is parsing in this thread

    def open_(self, fullurl, data=None, *a, **k):
        rq = isinstance(fullurl, urllib.request.Request)
        w = _ident(fullurl.full_url if rq else fullurl, data if data is not None else (fullurl.data if rq else None))
        try: r = real_open(self, fullurl, data, *a, **k)
        except Exception as e:
            _good(w) if getattr(e, 'code', None) == 404 else _mark(w, f'{type(e).__name__}: {str(e)[:80]}')  # source: HTTP 404 Not Found is the source's answer
            raise
        try: r._step_ok = w
        except AttributeError: _good(w)  # a response with no place for the name (file:, data:) has no body to wait for
        return r

    def read(self, amt=None):
        w = getattr(self, '_step_ok', None)
        try: b = real_read(self, amt)
        except Exception as e:
            if w: _mark(w, f'answer cut off: {type(e).__name__}: {str(e)[:80]}')
            raise
        if w and (amt is None or self.isclosed()): _good(w)
        return b

    def loads(s, *a, **k):
        try: return real_loads(s, *a, **k)
        except ValueError as e:
            if not getattr(here, 'name', None):
                f = sys._getframe(1); _mark(f'text parsed in {os.path.basename(f.f_code.co_filename)} {f.f_code.co_name}: {s[:60]!r}', f'not JSON: {str(e)[:60]}')
            raise

    def load(fp, *a, **k):
        w = getattr(fp, '_step_ok', None) or getattr(fp, 'name', None)
        here.name = w = str(w) if isinstance(w, (str, os.PathLike)) else None
        try: r = real_load(fp, *a, **k)
        except ValueError as e:
            if w: _mark(w, f'does not parse: {str(e)[:80]}')
            raise
        finally: here.name = None
        if w: _good(w)
        return r

    def run(*a, **k):
        r = real_run(*a, **k); c = a[0] if a else k.get('args')
        if isinstance(c, (list, tuple)) and c and os.path.basename(str(c[0])) == 'curl':
            c = [str(x) for x in c]; drop = {i + 1 for i, x in enumerate(c) if x in ('-o', '-A', '-w', '--max-time')}
            w = _ident(next((x for x in c if x.startswith('http')), 'curl'), ' '.join(x for i, x in enumerate(c[1:], 1) if i not in drop and not x.startswith(('-', 'http'))))
            t = r.stdout.decode('utf-8', 'replace') if isinstance(r.stdout, bytes) else (r.stdout or '')
            code = t[-3:] if any('%{http_code}' in x for x in c) else '200'  # source: curl -w '%{http_code}' prints the 3-digit status last
            if r.returncode: _mark(w, f'curl exit {r.returncode}')
            elif code not in ('200', '404'): _mark(w, f'HTTP {code}')  # source: HTTP 200 OK, 404 Not Found: the source answered
            else: _good(w)
        return r

    urllib.request.OpenerDirector.open, http.client.HTTPResponse.read = open_, read
    json.loads, json.load, subprocess.run = loads, load, run
    try: import source_gate as g
    except ImportError: return  # caught: this step's path has no source_gate, so nothing is skipped through it
    real_get = g.get_text

    def get_text(url, *a, **k):
        try: r = real_get(url, *a, **k)
        except g.SourceDown as e: _mark(_ident(url), str(e)[:120]); raise
        _good(_ident(url)); return r
    g.get_text = get_text


def finish(step, record=None, extra=()):
    ep = sys.modules.get('eps_path')
    if ep:  # the earnings bridge is saved once a program: here, while a failure can still fail the step (2026-12-28: it was lost at exit and the step read ok)
        try: ep.save_log()
        except Exception as e: _NOTES.append(f'eps_path: {e}')  # whole: note() would cut the list of names
    bad = list(dict.fromkeys(failed(record) + [str(x) for x in extra] + _NOTES + unread()))
    if bad: sys.exit(f'{step}: failed section(s), record written with them marked: ' + '; '.join(bad))

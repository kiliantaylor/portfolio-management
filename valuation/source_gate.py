"""Bounded fetches with a per-host breaker, shared by every script that reads a feed that can stop answering.

Why (2026-12-21): api.nasdaq.com accepts the connection from these containers, completes TLS, then never sends a byte. Each call
sat its full 30 s read timeout, three tries, two pages per name, and earnings_miss.py, preprint_log.calendar and expected_miss.py
each repeated that for every name: the nightly --after-targets run sat 37+ min in those steps and timed out.

Rule: one host that fails with a timeout or a dropped connection is marked DOWN for DOWN_MIN minutes in data/source_gate.json, so
every later call to it in this process and in the other nightly scripts fails at once (SourceDown) and the caller goes to its
fallback source instead of waiting again. A success marks the host up. Errors that are answers (HTTP 404, bad JSON) do not trip it.

  python3 source_gate.py                 show the hosts marked down
  python3 source_gate.py probe URL       one bounded fetch; prints ok / the error and the host state
  python3 source_gate.py reset [HOST]    clear the marks (all hosts, or one)

Library: get_json(url, headers=None, timeout=TIMEOUT, tries=TRIES) -> parsed JSON; get_text(...) -> str; down(host) -> reason or None.
"""
import datetime as dt, http.client, json, os, socket, sys, threading, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
STATE = os.path.join(HERE, 'data', 'source_gate.json')
TIMEOUT = 10      # seconds per socket read; source: 12-21 runs, live Stock Analysis/Yahoo/Nasdaq answers came back in under 3 s (about 3x headroom)
TRIES = 2
DOWN_MIN = 30     # minutes; source: the nightly earnings steps now finish in under 2 min (12-21 runs), so one nightly probes a dead host once
UA = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
_LOCK = threading.Lock()
_MEM = {}         # host -> (until_epoch, reason): this process's view, so threads stop at once without re-reading the file


class SourceDown(RuntimeError):
    pass


def _now(): return time.time()


def _load():
    try:
        with open(STATE) as f: return json.load(f)
    except Exception: return {}


def _save(d):
    try:
        tmp = f'{STATE}.{os.getpid()}.tmp'
        with open(tmp, 'w') as f: json.dump(d, f, indent=1, sort_keys=True)
        os.replace(tmp, STATE)
    except Exception as e: print(f'source_gate: could not save {STATE}: {e}', file=sys.stderr)


def down(host):
    """The reason host is marked down, or None."""
    with _LOCK:
        m = _MEM.get(host)
        if m and m[0] > _now(): return m[1]
        e = _load().get(host) or {}
        if e.get('until', 0) > _now():
            _MEM[host] = (e['until'], e.get('reason', 'down')); return e.get('reason', 'down')
    return None


def _mark(host, reason):
    until = _now() + 60 * DOWN_MIN  # source: 60 seconds per minute
    with _LOCK:
        _MEM[host] = (until, reason)
        d = _load(); d[host] = dict(until=until, reason=reason[:200],
                                    since_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
        _save(d)
    print(f'source_gate: {host} marked down for {DOWN_MIN} min ({reason[:120]})', file=sys.stderr)


def _clear(host):
    with _LOCK:
        had = _MEM.pop(host, None)
        d = _load()
        if host in d or had: d.pop(host, None); _save(d)


def _hangs(e):
    """True for failures that mean the host is not answering (trip the breaker); False for real answers (404, bad JSON)."""
    if isinstance(e, urllib.error.HTTPError): return e.code in (502, 503, 504)
    if isinstance(e, urllib.error.URLError): e = e.reason if isinstance(e.reason, BaseException) else e
    return isinstance(e, (socket.timeout, TimeoutError, ConnectionError, http.client.RemoteDisconnected,
                          http.client.IncompleteRead, urllib.error.URLError, OSError)) and not isinstance(e, urllib.error.HTTPError)


def get_text(url, headers=None, timeout=TIMEOUT, tries=TRIES):
    host = urllib.parse.urlsplit(url).hostname or ''
    r = down(host)
    if r: raise SourceDown(f'{host} skipped: marked down ({r})')
    err = None
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers or UA), timeout=timeout) as resp:
                body = resp.read().decode('utf-8', 'replace')
            _clear(host); return body
        except Exception as e:
            err = e
            if not _hangs(e): raise
            if down(host): break  # another thread already tripped it
            if k + 1 < tries: time.sleep(1)
    _mark(host, f'{type(err).__name__}: {err}')
    raise SourceDown(f'{host} not answering ({type(err).__name__}: {err})')


def get_json(url, headers=None, timeout=TIMEOUT, tries=TRIES):
    return json.loads(get_text(url, headers, timeout, tries))


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['probe'] and len(a) > 1:
        t = _now()
        try: print('ok', len(get_text(a[1])), 'chars')
        except Exception as e: print('FAILED', type(e).__name__, e)
        print(f'{_now() - t:.1f}s', 'host state:', down(urllib.parse.urlsplit(a[1]).hostname) or 'up')
    elif a[:1] == ['reset']:
        d = _load()
        for h in (a[1:] or list(d)): d.pop(h, None); _MEM.pop(h, None)
        _save(d); print('cleared', a[1:] or 'all')
    else:
        d = _load()
        for h, e in sorted(d.items()):
            left = (e.get('until', 0) - _now()) / 60  # source: 60 seconds per minute
            print(f"{h:30} {'DOWN' if left > 0 else 'expired'} since {e.get('since_utc')} ({max(left, 0):.0f} min left): {e.get('reason')}")
        if not d: print('no hosts marked down')

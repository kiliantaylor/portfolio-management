"""One Yahoo connection for the nightly's earnings readers: the pre-print log and its checks, the guidance log, the earnings table, the
whisper's company history and the scoring calls. Each used to open its own; Yahoo then answered 429 on the way in and the figure
stayed empty (2026-12-28, 4f and 3a1). Design: adhoc/nasdaq_off_1229/DESIGN.md. Tests: test_nasdaq_off.py.

summary(sym)   Yahoo's quoteSummary for sym with every part those readers use, asked once per process; names in series. Turned away, it waits (WAITS)
               and asks again; any other error is that name's own. When that fails too, other names fail at once for REST seconds, then are asked once each, with no more waits.
The connection is yahoo_chain.session's, which keeps one cookie and crumb for the night's steps."""
import threading, time
import yahoo_chain

PARTS = 'earningsTrend,earnings,calendarEvents,earningsHistory'
URL = 'https://query2.finance.yahoo.com/v10/finance/quoteSummary/{}?modules=' + PARTS
WAITS = (0, 30, 60, 120)  # source: yahoo_est.WAITS, Claude's choice of 2026-12-29; seconds before each try
REST = 60  # source: Claude's choice; seconds the other names are not asked after one failed through all the waits
_LOCK, _ANS, _S, _DOWN = threading.Lock(), {}, [], {}


def _ask(sym):
    if not _S: _S.append(yahoo_chain.session())
    op, crumb = _S[0]
    return yahoo_chain.get(op, URL.format(sym) + f'&crumb={crumb}')['quoteSummary']['result'][0]


def summary(sym):
    with _LOCK:
        if sym in _ANS: return _ANS[sym]
        if _DOWN and time.time() < _DOWN['until']: raise _DOWN['why']
        for w in WAITS[:1] if _DOWN else WAITS:
            if w: time.sleep(w)
            try: _ANS[sym] = _ask(sym); _DOWN.clear(); return _ANS[sym]
            except Exception as e:
                why = e; code = getattr(e, 'code', None)
                if code == 404: raise  # source: HTTP 404 Not Found: Yahoo does not cover it
                if not (code in (401, 403, 429) or (code or 0) >= 500 or code is None and isinstance(e, OSError)): raise  # source: HTTP status codes; an odd body is no outage
                if code in (401, 403): _S.clear(); yahoo_chain.forget()  # source: HTTP 401 Unauthorized, 403 Forbidden: the crumb is no longer taken
        _DOWN.update(until=time.time() + REST, why=why); raise why

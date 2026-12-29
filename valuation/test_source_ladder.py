"""Tests for source_ladder.py (RULES.md 40): a page may be called unopenable only once every route is logged and failed."""
import json, os, sys, tempfile
LOG = os.path.join(tempfile.mkdtemp(), 'ladder.jsonl')
os.environ['LADDER_LOG'] = LOG
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import source_ladder as L

TEXT = '<html><title>Note</title><head><link rel="canonical" href="https://www.benzinga.com/node/45678901"></head><body>' + 'words ' * 400 + '</body></html>'


def fake_get(routes):
    def get(url, timeout=40):
        for k, v in routes.items():
            if k in url: return v
        return 404, 'text/html', b'<html><title>Page not found</title></html>', url
    return get


def no_browser(url): return dict(status=403, text='Attention Required', title='Attention Required! | Cloudflare')


def main():
    n = 0
    U = 'https://www.benzinga.com/analyst-ratings/25/11/45678901/goldman-note'
    # nothing logged: refused, every route missing
    st = L.status(U); r = L.refusal(U, st)
    assert r and 'direct' in r and 'fetch_tool' in r, r; n += 1
    # script routes all fail: still refused until the agent routes are logged
    wb = json.dumps({'archived_snapshots': {}}).encode()
    L.exhaust(U, get=fake_get({'archive.org/wayback/available': (200, 'application/json', wb, 'x')}), run=no_browser)
    st = L.status(U); r = L.refusal(U, st)
    assert r and 'fetch_tool' in r and 'syndicated' in r and 'direct' not in r, r; n += 1
    assert st['done']['canonical'] == 'failed'; n += 1  # node URL tried and 404'd
    # a log row with no query or no result is refused
    for args in [(U, 'syndicated', 'nothing found anywhere at all'), (U, 'fetch_tool', ' '),  # empty; no minimum length (Kilian 2026-12-21)
                (U, 'author_original', 'no original post found here')]:
        try: L.log_agent(*args); raise AssertionError(args)
        except SystemExit as e: assert 'REFUSED' in str(e); n += 1
    L.log_agent(U, 'fetch_tool', 'WebFetch: HTTP 404 page not found')
    L.log_agent(U, 'syndicated', 'no Yahoo / Nasdaq / Finviz / MarketBeat copy', query='benzinga goldman note yahoo')
    assert L.refusal(U, L.status(U)); n += 1
    L.log_agent(U, 'author_original', 'author page lists no companion post', query='goldman note companion post')
    assert L.refusal(U, L.status(U)) is None; n += 1
    # the wording check's seen(): a row not in the thread's tool calls does not count
    assert L.refusal(U, L.status(U, seen=lambda r: r['rung'] != 'syndicated')); n += 1
    # a Wayback snapshot no script could read needs the fetch tool on it
    U3 = 'https://www.goldmansachs.com/insights/articles/old-note'
    wb3 = json.dumps({'archived_snapshots': {'closest': {'url': 'http://web.archive.org/web/2026/' + U3}}}).encode()
    L.exhaust(U3, get=fake_get({'archive.org/wayback/available': (200, 'application/json', wb3, 'x')}), run=no_browser)
    for rung, q in [('fetch_tool', None), ('syndicated', 'q1'), ('author_original', 'q2')]: L.log_agent(U3, rung, 'nothing found on this route', query=q)
    r = L.refusal(U3, L.status(U3)); assert r and 'wayback_fetch' in r, r; n += 1
    L.log_agent(U3, 'wayback_fetch', 'WebFetch of the snapshot showed an empty capture')
    assert L.refusal(U3, L.status(U3)) is None; n += 1
    # the page opens: refused outright
    U2 = 'https://www.io-fund.com/semiconductors/note'
    L.exhaust(U2, get=fake_get({'io-fund.com': (200, 'text/html', TEXT.encode(), U2)}), run=no_browser)
    r = L.refusal(U2, L.status(U2)); assert r and 'opens' in r, r; n += 1
    # a canonical copy opened: recorded as the copy to use
    U4 = 'https://www.benzinga.com/news/25/11/45678901/x'
    L.exhaust(U4, get=fake_get({'node/45678901': (200, 'text/html', TEXT.encode(), 'https://www.benzinga.com/node/45678901')}), run=no_browser)
    st = L.status(U4); assert st['opened'].get('canonical') and not st['page_opens'], st; n += 1
    # paywall teaser is walled, not opened
    assert L.verdict(200, 'Subscribe to continue reading. ' + 'x' * 300)[0] == 'walled'; n += 1
    print(f'OK {n} checks')


if __name__ == '__main__':
    main()

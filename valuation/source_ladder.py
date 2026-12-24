"""Proof that a page will not open (RULES.md 40): no message may say a page, link or source would not open, failed to load,
is paywalled or 404s until every route to it was tried and failed. This script runs the routes a script can take, logs the
ones that need the agent's own tools, and says what is still missing.

  python3 source_ladder.py exhaust URL                       run every script route now (below); prints OPENED or FAILED per route
  python3 source_ladder.py log URL fetch_tool --result "..."             after opening URL with WebFetch / the web-fetch agent / a browser
  python3 source_ladder.py log URL syndicated --query "Q" --result "..."  after a WebSearch for syndicated copies (Yahoo, Nasdaq,
                                                                           Finviz, MarketBeat, MSN, the wire release ...)
  python3 source_ladder.py log URL author_original (--query "Q" | --tried URL2) --result "..."
                                                                           the author's own site, Substack, companion post, PDF;
                                                                           --tried fetches URL2 by script (direct + browser)
  python3 source_ladder.py log URL wayback_fetch --result "..."           when exhaust found a Wayback snapshot it could not read:
                                                                           open that snapshot with WebFetch / web-fetch agent first
  python3 source_ladder.py status URL                        which routes are done, failed or opened; exit 1 + REFUSED until complete

Script routes (exhaust):
  direct         script fetch of the URL
  browser        headless Chromium (runs the page's scripts)
  canonical      every rel=canonical / og:url / amphtml / Benzinga-style node address found on any copy served, fetched
                 (direct, then browser); "none on any copy" counts as tried
  wayback        archive.org availability API, newest snapshot fetched
  archive_today  archive.ph/newest/URL
Agent routes (log): fetch_tool, syndicated, author_original. The thread-guard wording check (unopenable rule) checks each
logged search query and fetch against the thread's own tool calls; a row from another thread counts once a thread's check
verified it.

A route that OPENED the page ends the claim: direct or browser opened means the page opens (say nothing about it not opening);
any other route that opened is the copy to use, and a message may say the original failed only when it links that copy.
Rows go to data/unopenable_log.jsonl; script rows count for 72 hours. Generic User-Agent, no personal details."""
import datetime as dt, json, os, re, subprocess, sys, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import shared_log; from shared_log import append_jsonl  # each row in its own shard file (shared mount, RULES 34)
sys.path.insert(0, HERE)
import source_snap as S

LOG = os.environ.get('LADDER_LOG') or os.path.join(HERE, 'data', 'unopenable_log.jsonl')
SCRIPT_RUNGS = ('direct', 'browser', 'canonical', 'wayback', 'archive_today')
AGENT_RUNGS = ('fetch_tool', 'syndicated', 'author_original', 'wayback_fetch')
RUNGS = SCRIPT_RUNGS + AGENT_RUNGS
FRESH_H = 72
ERR_RX = re.compile(r"\b(?:page not found|404|not found|access denied|attention required|are you a robot|verify you are human|"
                    r"captcha|forbidden|just a moment|enable javascript|error \d{3}|service unavailable|bad gateway)\b", re.I)
WALL_RX = re.compile(r"\b(?:subscribe to (?:continue|read|keep reading|unlock)|to continue reading|already a (?:subscriber|member)|"
                     r"sign in to (?:read|continue)|log ?in to (?:read|continue)|this (?:article|content) is (?:for|available to) "
                     r"(?:subscribers|members|premium)|premium (?:article|content)|unlock (?:this|the full) (?:article|story))\b", re.I)
BROWSER_JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'});
  let out = {status: 0};
  try {
    const r = await p.goto(process.argv[process.argv.length - 1], {waitUntil: 'domcontentloaded', timeout: 45000});
    await p.waitForTimeout(3000);
    out = {status: r ? r.status() : 0, final: p.url(), title: await p.title(),
           text: (await p.evaluate(() => document.body ? document.body.innerText : '')).slice(0, 400000),
           html: (await p.content()).slice(0, 400000)};
  } catch (e) { out = {status: 0, err: String(e).slice(0, 200)}; }
  console.log(JSON.stringify(out)); await b.close();
})();
"""


def now(): return dt.datetime.now(dt.timezone.utc)
def norm(u): return re.sub(r'^https?://(?:www\.)?|/+$|#.*$', '', (u or '').strip()).lower()


def verdict(status, text, title=''):
    """'opened' | 'walled' | 'failed' and why, for one copy of a page."""
    text = (text or '').strip()
    if status not in (200, 203): return 'failed', f'HTTP {status or "no answer"}'
    if len(text) < S.MIN_TEXT: return 'failed', f'only {len(text)} characters of text'
    if ERR_RX.search(title or '') or (len(text) < 3000 and ERR_RX.search(text[:1500])): return 'failed', f'error page ({(title or text[:60]).strip()[:60]})'
    if WALL_RX.search(text[:20000]) and len(text) < 6000: return 'walled', 'login or subscription wall'
    return 'opened', f'{len(text)} characters'


def fetch_direct(url, get=None):
    st, ct, body, final = (get or S.http_get)(url)
    raw = body.decode('utf-8', 'replace') if body else ''
    if 'pdf' in (ct or '').lower() or body[:5] == b'%PDF-':
        try: text = S.pdf_text(body)[0]
        except Exception: text = ''
    else: text = S.html_text(raw) if raw.lstrip()[:1] == '<' else raw
    v, why = verdict(st, text, (re.search(r'(?is)<title[^>]*>(.*?)</title>', raw) or [None, ''])[1] if raw else '')
    return dict(result=v, why=why, status=st, url=url, final=final), raw


def fetch_browser(url, run=None):
    if run: o = run(url)
    else:
        try:
            r = subprocess.run(['node', '-e', BROWSER_JS, '--', url], capture_output=True, text=True, timeout=90)
            o = json.loads((r.stdout.strip().splitlines() or ['{}'])[-1])
        except (subprocess.TimeoutExpired, ValueError, OSError) as e: o = dict(status=0, err=f'{type(e).__name__}')
    v, why = verdict(o.get('status') or 0, o.get('text') or '', o.get('title') or '')
    if o.get('err'): why += f" ({o['err'][:120]})"
    return dict(result=v, why=why, status=o.get('status') or 0, url=url, final=o.get('final') or url), o.get('html') or ''


def fetch_any(url, get=None, run=None):
    d, h = fetch_direct(url, get)
    if d['result'] != 'opened':
        b, h2 = fetch_browser(url, run)
        d = dict(b, why=f"script {d['why']}; browser {b['why']}"); h = h2 or h
    return d, h


def alt_addresses(url, htmls):
    """Canonical, og:url, amphtml and node-style addresses on any served copy, other than url itself."""
    out = []
    for h in htmls:
        for rx in (r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)', r'<link[^>]+href=["\']([^"\']+)["\'][^>]*rel=["\']canonical',
                   r'<meta[^>]+property=["\']og:url["\'][^>]*content=["\']([^"\']+)', r'<link[^>]+rel=["\']amphtml["\'][^>]*href=["\']([^"\']+)',
                   r'<link[^>]+rel=["\']shortlink["\'][^>]*href=["\']([^"\']+)'):
            out += re.findall(rx, h or '', re.I)
    m = re.search(r'benzinga\.com/.*?/(\d{6,})', url)
    if m: out.append(f'https://www.benzinga.com/node/{m.group(1)}')
    out = [urllib.parse.urljoin(url, u) for u in out]
    return [u for u in dict.fromkeys(out) if norm(u) != norm(url)]


def exhaust(url, get=None, run=None):
    """Run every script route. -> row (also appended to the log)."""
    get = get or S.http_get; R, htmls = {}, []
    R['direct'], h = fetch_direct(url, get); htmls.append(h)
    R['browser'], h = fetch_browser(url, run); htmls.append(h)
    alts = alt_addresses(url, htmls)
    if not alts: R['canonical'] = dict(result='failed', why='no canonical, og:url, amphtml or node address on any copy served')
    else:
        tries = []
        for a in alts[:4]:
            d, _ = fetch_any(a, get, run)
            tries.append(d)
            if d['result'] == 'opened': break
        best = next((t for t in tries if t['result'] == 'opened'), tries[-1])
        R['canonical'] = dict(best, tried=[t['url'] for t in tries])
    st, _, body, _ = get('https://archive.org/wayback/available?url=' + urllib.parse.quote(url, safe=''))
    try: snap = ((json.loads(body or b'{}').get('archived_snapshots') or {}).get('closest') or {}).get('url')
    except ValueError: snap = None
    if snap: R['wayback'] = dict(fetch_any(snap, get, run)[0], snapshot=snap)
    else: R['wayback'] = dict(result='failed', why=f'no snapshot (availability API HTTP {st})')
    R['archive_today'], _ = fetch_any('https://archive.ph/newest/' + url, get, run)
    row = dict(utc=now().strftime('%Y-%m-%dT%H:%M:%SZ'), url=url, kind='script', rungs=R)
    _append(row)
    return row


def log_agent(url, rung, result, query=None, tried=None, get=None, run=None):
    if rung not in AGENT_RUNGS: raise SystemExit(f'REFUSED: route must be one of {", ".join(AGENT_RUNGS)}')
    if not (result or '').strip(): raise SystemExit('REFUSED: --result must say what the route showed')
    if rung == 'syndicated' and not query: raise SystemExit('REFUSED: syndicated needs --query, the WebSearch query you ran')
    if rung == 'author_original' and not (query or tried): raise SystemExit('REFUSED: author_original needs --query or --tried URL2')
    row = dict(utc=now().strftime('%Y-%m-%dT%H:%M:%SZ'), url=url, kind='agent', rung=rung, result=result.strip())
    if query: row['query'] = query.strip()
    if tried:
        row['tried'], _ = fetch_any(tried, get, run)
    _append(row)
    return row


def _append(row):
    append_jsonl(LOG, row)


def rows(url, log=None):
    out = []
    try:
        for line in shared_log.lines(log or LOG):
            try: r = json.loads(line)
            except ValueError: continue
            if norm(r.get('url')) == norm(url): out.append(r)
    except OSError: pass
    return out


def _age_h(r):
    try: return (now() - dt.datetime.strptime(r['utc'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)).total_seconds() / 3600
    except (KeyError, ValueError): return 1e9


def status(url, log=None, seen=None):
    """-> dict(complete, missing, opened {rung: copy url}, page_opens, verified). seen(row) -> True when an agent row's
    query or fetch is in the thread's own tool calls (the wording check passes it; None = trust the log, e.g. on the CLI)."""
    R = [r for r in rows(url, log) if _age_h(r) <= FRESH_H]
    verified = any(r.get('kind') == 'verified' for r in R)
    done, opened = {}, {}
    sc = [r for r in R if r.get('kind') == 'script']
    if sc:
        for k, v in sc[-1]['rungs'].items():
            done[k] = v.get('result')
            if v.get('result') == 'opened': opened[k] = v.get('final') or v.get('url')
    for r in R:
        if r.get('kind') != 'agent': continue
        if seen is not None and not verified and not seen(r): continue
        res = 'opened' if (r.get('tried') or {}).get('result') == 'opened' else 'failed'
        if done.get(r['rung']) != 'opened': done[r['rung']] = res
        if res == 'opened': opened[r['rung']] = r['tried'].get('final') or r['tried'].get('url')
    need = [k for k in RUNGS if k != 'wayback_fetch']
    wb = (sc[-1]['rungs'].get('wayback') or {}) if sc else {}
    if wb.get('snapshot') and wb.get('result') != 'opened': need.append('wayback_fetch')  # a snapshot exists but no script could read it
    missing = [k for k in need if k not in done]
    return dict(complete=not missing, missing=missing, opened=opened, done=done,
                page_opens=bool({'direct', 'browser'} & set(opened)), verified=verified)


def mark_verified(url, log=None):
    if not any(r.get('kind') == 'verified' and _age_h(r) <= FRESH_H for r in rows(url, log)):
        row = dict(utc=now().strftime('%Y-%m-%dT%H:%M:%SZ'), url=url, kind='verified')
        append_jsonl(log or LOG, row)


def refusal(url, st):
    """None when a message may say url did not open, else the reason it may not."""
    if st['page_opens']:
        return f'{url} opens ({", ".join(k for k in ("direct", "browser") if k in st["opened"])}): read it, do not say it would not open'
    if st['missing']:
        return (f'{url}: routes not tried yet: {", ".join(st["missing"])} (python3 /mnt/project-files/valuation/source_ladder.py '
                f'{"exhaust" if set(st["missing"]) & set(SCRIPT_RUNGS) else "log"} ...; see its help)')
    return None


def main(a):
    if len(a) < 2 or a[0] not in ('exhaust', 'log', 'status'): print(__doc__); sys.exit(1)
    url = a[1]
    if not re.match(r'https?://', url): sys.exit('REFUSED: give the full page address (https://...)')
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
    if a[0] == 'exhaust':
        r = exhaust(url)
        for k, v in r['rungs'].items(): print(f"{k:14s} {v['result'].upper():7s} {v.get('final') or v.get('url') or ''}  {v['why']}")
    elif a[0] == 'log':
        if len(a) < 3: sys.exit(__doc__)
        r = log_agent(url, a[2], opt('--result'), opt('--query'), opt('--tried'))
        print(f"logged {a[2]}" + (f"; {r['tried']['result'].upper()} {r['tried']['url']} ({r['tried']['why']})" if r.get('tried') else ''))
    st = status(url)
    why = refusal(url, st)
    if st['opened'] and not st['page_opens']:
        print('COPY OPENED: use it and link it: ' + ', '.join(f'{k} {u}' for k, u in st['opened'].items()))
    if why: print(f'REFUSED (RULES.md 40): {why}'); sys.exit(1)
    print(f'COMPLETE: every route tried for {url}' + ('' if st['opened'] else '; none opened'))


if __name__ == '__main__':
    main(sys.argv[1:])

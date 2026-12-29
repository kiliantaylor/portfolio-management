"""Zacks EPS consensus from Zacks's own articles, read on MetaTrader's news pages, for the nights Nasdaq.com does not answer.

Why (2026-12-23, Kilian: "get zack's from somewhere else then genius"): api.nasdaq.com, where nasdaq_est.py reads Zacks EPS, has not
answered since 2026-12-17. Zacks's "attracting investor attention / trending stock" article states its consensus EPS for the
current and the next fiscal year. metatrader.com reprints Zacks's articles, lists them all in its sitemap, and its robots.txt allows
/en/news/ with ai-input=yes. zacks.com and Barchart turn scripts away: not used.

Which names: an article can quote another version of Zacks's EPS than Nasdaq.com does (SNOW 2.23 against -1.39; META 29.08 against 28.97).
So a name is read only when one of its articles states, for both years and to the cent, what Nasdaq.com showed us at the saved reading
just before or just after that article (data/estimates and its feeds folder). No tolerance.
Results releases (8-K item 2.02) bound all of it: only articles since the last release before the stored reading prove a match, and an
article after a later release is not used, since results can bring in an item the two count differently (AMZN's 2026) and move "current
year" on. A company that files no such 8-K cannot be dated and is not read. A name not read keeps its last figure and is reported.
The proof is kept in data/zacks_article_names.json for the stored reading only, so every later outage is checked against its own.
Store: data/zacks_articles/SYM.json {date, article, fy_eps: {fiscal year end: EPS}}. newer() gives it when it is
newer than the data/estimates snapshot; the snapshot itself is never changed. No nightly step reads it since the P/E legs went to
Yahoo (yahoo_est.py, Kilian card 2026-12-29).

  python3 zacks_articles.py fill SYM ...      check and read the names given
"""
import datetime as dt, glob, html, json, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files'); sys.path.insert(0, HERE)
EST, OUT = os.path.join(HERE, 'data', 'estimates'), os.path.join(HERE, 'data', 'zacks_articles')
NAMES = os.path.join(HERE, 'data', 'zacks_article_names.json')
SITE = 'https://www.metatrader.com'
KIND = re.compile(r'attracting-investor|trending-stock|is-a-trending|heavily-search|most-watched-stock|here-is-what-to-know-beyond')
WORDS = {'TSM': 'taiwan-semiconductor'}  # the address is cut short before the ticker


def get(u):
    import source_gate
    return source_gate.get_text(u, headers={'User-Agent': 'Mozilla/5.0'})


def load(p):
    try:
        with open(p) as f: return json.load(f)
    except FileNotFoundError: return {}


def save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.tmp', 'w') as f: json.dump(d, f, indent=1)
    os.replace(p + '.tmp', p)


def index(get=get):
    """[(article number, address words)] of every Zacks two-year article in the English sitemap, newest first."""
    out, k = set(), 0
    while True:
        z = re.findall(r'/en/news/zacks/(\d+)-([^<\s]+)', get(f'{SITE}/c/sitemaps/sitemap_en_{k}.xml'))
        if not z: break  # Zacks's articles fill the first pages; the first page without one ends them
        out |= {(int(i), s) for i, s in z if KIND.search(s)}; k += 1
    if not out: raise ValueError(f'{SITE}: the sitemap lists no Zacks article')
    return sorted(out, reverse=True)


def of(sym, ix):
    """sym's articles, newest first."""
    # a ticker counts only where these headlines put it, right before "is", "a buy now", "here is", "worth" or at the end: T, NET and APP are ordinary words elsewhere
    w = WORDS.get(sym) or rf'{re.escape(sym.lower())}(?:-(?:is|a|here|worth)(?:-|$)|$)'
    return [a for a in ix if re.search(rf'(?:^|-){w}', a[1])]


def page(a, get):
    time.sleep(1); return parse(get(f'{SITE}/en/news/zacks/{a[0]}-{a[1]}'))


def parse(page):
    """(date, [current, next fiscal year EPS]); raises when the page does not state all three."""
    d = re.search(r'"datePublished":"(\d{4}-\d\d-\d\d)', page)
    x = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'<script.*?</script>', ' ', page, flags=re.S))))
    num = r'(-?\$?-?\d[\d,]*(?:\.\d+)?)'
    a = re.search(rf'consensus earnings estimate of {num} for the current fiscal year', x) or re.search(rf'[Ff]or the current fiscal year, the consensus earnings estimate of {num}', x)
    b = re.search(rf'[Ff]or the next fiscal year, the consensus earnings estimate of {num}', x)
    if not (d and a and b): raise ValueError('the page does not state a date and both fiscal years')
    return d[1], [float(m[1].replace('$', '').replace(',', '')) for m in (a, b)]


def years(sym, snap):
    return sorted((r['date'], float(r['eps_estimate_average'])) for r in snap.get('records') or []
                  if r.get('horizon') == 'fiscal year' and r.get('eps_estimate_average') not in (None, '', 'None'))


def readings(sym, snap):
    """{date: [current, next fiscal year EPS]} of every saved Nasdaq.com reading of sym with the same first fiscal year as the stored one."""
    y = years(sym, snap)[:2]; first = dt.date.fromisoformat(y[0][0]).strftime('%b %Y'); out = {snap['retrieved_utc'][:10]: [v for _, v in y]}
    for f in glob.glob(f'{EST}/feeds/{sym}_nasdaq_*.json'):
        d = load(f); m = [re.match(r'yearlyForecast (\w+ \d+): consensus EPS (-?[\d.]+)', x) for x in d.get('lines') or []]; m = [x for x in m if x][:2]
        if len(m) == 2 and m[0][1] == first: out.setdefault(d['fetched_utc'][:10], [float(x[2]) for x in m])
    return out


def check(sym, snap, arts, R, get=get):
    """The match row of sym for the stored reading. R: its results release dates."""
    day = snap['retrieved_utc'][:10]; H = readings(sym, snap); seen = []
    last = max((r for r in R if r < day), default='')  # a release on the reading's own day may have come out after it: it counts as later
    for a in arts:
        date, v = page(a, get)
        if date > day: continue
        if date <= last: break
        near = [max((h for h in H if last < h <= date), default=None), min((h for h in H if h >= date), default=None)]
        for h in near:
            if h and H[h] == v: return dict(match=True, our_reading=day, article_date=date, article=f'{a[0]}-{a[1]}', article_eps=v, equals_reading_of=h)
        seen.append(f'{date} {v} against ' + ', '.join(f'{h} {H[h]}' for h in dict.fromkeys(near) if h))
    return dict(match=False, our_reading=day, why='no article equals our reading of its time: ' + '; '.join(seen) if seen else 'no article between its last results and our reading')


def matched(sym, retrieved):
    """True, False, or None when sym has no comparison against the snapshot read at `retrieved`."""
    r = load(NAMES).get(sym) or {}
    return r.get('match') if r.get('our_reading') == (retrieved or '')[:10] else None


def fill(syms, get=get, releases=None):
    """For each name whose Nasdaq.com read failed: check its match if that has not been done for the stored reading, then read its newest
    article -> {filled: {SYM: date} where it is newer than the snapshot, unmatched: {SYM: why}, failed: {SYM: why}}."""
    if releases is None:
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines')); from sales_metrics import releases
    out = dict(filled={}, unmatched={}, failed={}); N = load(NAMES)
    try: ix = index(get)
    except Exception as e: return dict(out, failed={s: f'{type(e).__name__}: {str(e)[:150]}' for s in syms})
    for s in syms:
        try:
            sn = load(f'{EST}/{s}.json'); arts = of(s, ix); day = (sn.get('retrieved_utc') or '')[:10]
            if not arts: out['unmatched'][s] = 'no two-year article'; continue
            if matched(s, day) is False: out['unmatched'][s] = N[s]['why']; continue
            R = [f[0] for f in releases(s)]
            if not R: out['unmatched'][s] = 'it files no results under 8-K item 2.02'; continue
            if matched(s, day) is None: N[s] = check(s, sn, arts, R, get); save(NAMES, dict(sorted(N.items())))
            if not N[s]['match']: out['unmatched'][s] = N[s]['why']; continue
            p = f'{OUT}/{s}.json'; r = load(p); art = f'{arts[0][0]}-{arts[0][1]}'
            if r.get('article') != art or r.get('our_reading') != day:
                date, v = page(arts[0], get)
                if any(day <= x <= date for x in R): out['unmatched'][s] = f'results came out after our reading, before its article of {date}'; continue
                r = dict(symbol=s, date=date, article=art, url=f'{SITE}/en/news/zacks/{art}', source="Zacks's own article, reprinted by MetaTrader",
                         our_reading=day, fy_eps=dict(zip([e for e, _ in years(s, sn)][:2], v))); save(p, r)
            if r['date'] > day: out['filled'][s] = r['date']
        except Exception as e: out['failed'][s] = f'{type(e).__name__}: {str(e)[:150]}'
    return out


def newer(sym, retrieved, D):
    """sym's stored article when it was read for the snapshot of `retrieved`, and is newer than that and not after D, else {}."""
    r = load(f'{OUT}/{sym}.json'); day = (retrieved or '')[:10]
    return r if r and r['our_reading'] == day and matched(sym, retrieved) and day < r['date'] <= D else {}


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) < 2 or a[0] != 'fill': print(__doc__); sys.exit(1)
    r = fill([x.upper() for x in a[1:]]); print(json.dumps(r, indent=1)); sys.exit(1 if r['failed'] else 0)

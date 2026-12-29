"""Nightly EDGAR deal-filing scan for held and bench names (special situations playbook, Kilian 2026-11-16, all
recommended options; doc https://claude.ai/artifact/Q5a8R1N1oMAHWpWa3X8gk9 "Detection" item 2).

Usage:  python3 deal_filings.py [D] [--also SYM ...] [--days N] [--dry-run]
  D        market date of the nightly run (default today); only used to stamp the file
  --also   extra names to scan (e.g. a deal target or acquirer we track that is neither held nor on the bench)
  watch    data/deal_filings.json "watch" {SYM: why} is scanned too: every name with a live deal_events entry that is
           neither held nor bench (e.g. LITE) and its acquirer (MRVL); add a name when its deal entry is written, remove it
           when the deal closes or breaks
  class SYM target|buyer|neither SOURCE DATE N [BUYER]   after reading SYM's N open leads, file their class (DATE = announcement)
  look SYM ...   first look at new peers: every takeover filing and headline of the last FIRST_LOOK_DAYS, then read and class
  --days   look-back window in calendar days for filings never seen before (default 7; the seen list stops repeats)

What it reads: data.sec.gov/submissions/CIK##########.json for each name (the company's own filings AND filings by others
that name it as subject company, e.g. a bidder's SC TO-T or an activist's 13D). Forms that count:
  8-K with Item 1.01 (material definitive agreement) or Item 1.02 (termination of one, a T6 break signal)
  SC TO-T (third-party tender offer), SC 14D9 (target's response), PREM14A/DEFM14A (merger proxy), S-4 (stock deal
  registration), 425 (deal communications), 10-12B/10-12G (Form 10 spin-off), SC 13D / SCHEDULE 13D (5%+ active holder);
  amendments (/A) included.
For an 8-K 1.01/1.02, EDGAR full-text search (efts.sec.gov) checks the filing and its exhibits for deal language
("agreement and plan of merger", "tender offer", "separation and distribution" ...), because most 1.01s are credit
agreements; deal_language is True, False, or None (search failed or filed in the last day, so the index may lag; a None
8-K is re-checked next run and must be read by hand meanwhile). A hit is only a lead:
the model reads it, sets the playbook type (T1..T8) and starts the fast lane if it is a held name.

A fetch that fails is logged under `misses` and NEVER read as "nothing filed" (sec.gov blocks some automated fetches).
Peers (Kilian 2026-12-21, Lumentum left in Credo's peers after its buyout was signed): every ticker in a live peer list of
data/multiple_remark.json is scanned too, role 'peer'. Foreign filers also have 6-K / F-4 read (a 6-K only with deal language),
and peers that file no US deal forms (overseas listings, 6-K filers) get a headline search (news.google.com RSS; every headline naming the company is a lead); a failed search
is a miss. Every takeover lead on a peer goes to `peer_candidates` and stays there until its key (accession or article id) stands
in a data/deal_targets.json row with a class: target (out of both peer medians from the announcement date), buyer or neither.
Classes are per lead, never per symbol, so an old 'neither' cannot hide a later offer.

Generic User-Agent with no personal details (privacy rule), same as secfacts.py.

Output: data/deal_filings.json (rolling; no per-run file, so no retention rule is needed):
  as_of, scanned [SYM], misses [{sym, error}], hits [new hits this run], recent [hits of the last 30 days],
  seen {accession: filing date} (kept 120 days so a filing is reported once).
Prints {as_of, scanned, new_hits, misses} as JSON."""
import datetime as dt, hashlib, json, os, re, subprocess, sys, time, urllib.parse, xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import shared_json

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
OUT = os.path.join(HERE, 'data', 'deal_filings.json')
UA = 'valuation-research script'  # sec.gov only; no personal details
CACHE = '/tmp/deal_filings_cache'
SPEC = os.path.join(HERE, 'data', 'multiple_remark.json')
TARGETS = os.path.join(HERE, 'data', 'deal_targets.json')
FIRST_LOOK_DAYS = 730  # two years: how long a signed deal can stay open; source: Ansys 8-K 2024-01-16 (Synopsys agreement signed 2024-01-15, end date extendable to 2026-01-15)
TAKEOVER = ('SC TO-T', 'SC 14D9', 'PREM14A', 'DEFM14A', 'S-4', 'F-4', '425', '8-K', '6-K')  # forms that can announce a takeover (a 13D or a Form 10 cannot)

# form -> (what it is, likely playbook type when the filing is about this name)
FORMS = {
    'SC TO-T': ('third-party tender offer', 'T3/T4'), 'SC TO-T/A': ('tender offer amendment', 'T3/T4/T5'),
    'SC 14D9': ("target's response to a tender offer", 'T3/T4'), 'SC 14D9/A': ('tender response amendment', 'T3/T4/T5'),
    'PREM14A': ('preliminary merger proxy', 'T3/T4'), 'DEFM14A': ('definitive merger proxy', 'T3/T4'),
    'S-4': ('stock-deal registration', 'T4 (or T7 if our name is the buyer)'), 'S-4/A': ('stock-deal registration amendment', 'T4/T7'),
    '425': ('deal communication', 'T3/T4/T7'),
    'F-4': ('foreign stock-deal registration', 'T4/T7'), 'F-4/A': ('foreign stock-deal registration amendment', 'T4/T7'),
    '10-12B': ('Form 10 spin-off registration', 'T8'), '10-12B/A': ('Form 10 amendment', 'T8'),
    '10-12G': ('Form 10 spin-off registration', 'T8'), '10-12G/A': ('Form 10 amendment', 'T8'),
    'SC 13D': ('5%+ active holder (13D)', 'T1/T2 lead'), 'SC 13D/A': ('13D amendment', 'T1/T2 lead'),
    'SCHEDULE 13D': ('5%+ active holder (13D)', 'T1/T2 lead'), 'SCHEDULE 13D/A': ('13D amendment', 'T1/T2 lead'),
}
ITEMS_8K = {'1.01': ('material definitive agreement', 'T3/T4/T7 if a deal'), '1.02': ('termination of a material agreement', 'T6 if a deal')}
# strong phrases only: "tender offer", "spin-off", "business combination" and "all outstanding shares" are boilerplate in
# notes indentures and credit agreements (META and BKNG debt 8-Ks matched them on 2026-11-16 tests)
DEAL_WORDS = ['agreement and plan of merger', 'merger agreement', 'plan of merger', 'separation and distribution agreement',
              'acquire all of the outstanding', 'offer to purchase all', 'per share in cash', 'exchange ratio',
              'termination of the merger', 'terminate the merger']


def curl(url, path, max_age=6 * 3600):
    os.makedirs(CACHE, exist_ok=True)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age: return open(path, 'rb').read()
    r = subprocess.run(['curl', '-sS', '--max-time', '40', '-A', UA, '-o', path + '.tmp', '-w', '%{http_code}', url], capture_output=True, text=True)
    time.sleep(0.15)  # well under sec.gov's 10 requests a second
    if r.stdout.strip() != '200':
        if os.path.exists(path + '.tmp'): os.remove(path + '.tmp')
        raise RuntimeError(f'HTTP {r.stdout.strip() or r.stderr.strip()[:200]}')
    os.replace(path + '.tmp', path)
    return open(path, 'rb').read()


def peers(spec=None):
    """{ticker: [names that use it]} over every live peer list."""
    out = {}
    sp = spec or json.load(open(SPEC))
    for sym, legs in (sp.get('names') or {}).items():
        for t in {t for l in legs for t in l.get('peers') or []}: out.setdefault(t, []).append(sym)
    for sym, ts in (sp.get('held_peers') or {}).items():  # a held leg's peers are scanned all the same
        for t in ts: out.setdefault(t, []).append(sym)
    return dict(sorted(out.items()))


def targets_file():
    return shared_json.load(TARGETS, dict(deals=[], news_names={}, cik={}), depth=1)


def headlines(sym, name, days, until):
    """Every headline of the window whose title names the company and whose article matched a takeover word: [{key, title, date, url}].
    name = {find: [terms the search asks for], title: [names the press uses, matched as whole words]}. Raises on a failed search."""
    who = ' OR '.join(f'"{x}"' for x in name['find'])
    q = urllib.parse.quote(f'({who}) (acquired OR acquire OR takeover OR buyout OR "tender offer" OR merger OR "take private" OR bid) when:{days}d')
    root = ET.fromstring(curl(f'https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en', os.path.join(CACHE, f"news_{sym}_{until}_{days}_{hashlib.md5(q.encode()).hexdigest()[:8]}.xml")))
    pat = re.compile('|'.join(rf'(?<!\w){re.escape(x)}(?!\w)' for x in name['title']))  # as the press writes the name: 'Sea' and 'Screen' are words in lower case
    # every returned headline that names the company is read and classed: no phrase pattern decides whether it is a deal
    return [dict(key=(it.findtext('guid') or it.findtext('link') or it.findtext('title')), title=it.findtext('title'), date=it.findtext('pubDate'), url=it.findtext('link'))
            for it in root.iter('item') if pat.search(it.findtext('title') or '')]


def candidates(old, hits, news, plist, T, D, filers=()):
    """For a peer in `filers` (it files with SEC, so a signed deal is an 8-K or 6-K lead) headlines are kept as notes for the nightly
    reader, tonight's only; for a peer with no SEC filings the headline is the only evidence, so it is a lead.
    Unclassified takeover leads on peers. A lead leaves only when a deal_targets row carries its key, or its symbol already stands as a target."""
    done = {k for x in T['deals'] for k in x.get('keys') or []}
    gone = {x['symbol'] for x in T['deals'] if x['class'] == 'target' and x['announced'] <= D and not x.get('ended')}
    new = [dict(symbol=h['sym'], key=h['accession'], form=h['form'], date=h['filed'], url=h['url']) for h in hits
           if h['sym'] in plist and h['form'].replace('/A', '') in TAKEOVER and flag(h)] + \
          [dict(symbol=s, key=n['key'], form='headline', title=n['title'], date=n['date'], url=n['url'], **({'note': True} if s in filers else {})) for s, ns in news.items() for n in ns]
    # a peer that is the buyer files that deal's own papers for months: they are that deal; its 8-Ks and any tender papers stay leads
    papers = lambda x: any(d['class'] == 'buyer' and d['symbol'] == x['symbol'] and x['form'].replace('/A', '') in ('425', 'S-4', 'F-4', 'PREM14A', 'DEFM14A')
                           and d['announced'] <= x['date'] and not (d.get('ended') and d['ended'] < x['date']) for d in T['deals'])
    rows = {x['key']: x for x in [x for x in old or [] if not x.get('note')] + new if not papers(x)}
    return [dict(x, used_by=plist[x['symbol']]) for x in rows.values() if x['key'] not in done and x['symbol'] not in gone and x['symbol'] in plist]


def names(extra, watch=None):
    sys.path.insert(0, HERE); import book
    held = sorted(p['symbol'] for p in book.load().get('positions') or [] if p.get('shares'))
    try: bench = json.load(open(os.path.join(HERE, 'data', 'bench.json'))).get('names') or []
    except Exception: bench = []
    out, role = [], {}
    for s, r in [(s, 'held') for s in held] + [(s, 'bench') for s in bench] + [(s, 'watch') for s in sorted(watch or {})] + [(s, 'peer') for s in peers()] + [(s.upper(), 'also') for s in extra]:
        if s not in role: out.append(s); role[s] = r
    return out, role


def efts_deal_accns(cik, since, until, form='8-K'):
    """Accession numbers of this CIK's 8-Ks (main document or exhibits) that contain any deal phrase, from EDGAR full-text
    search (efts.sec.gov answers the generic User-Agent; www.sec.gov Archives returns 403 without a contact address, so the
    documents themselves are not read). Raises on a failed fetch."""
    q = urllib.parse.quote(' OR '.join(f'"{w}"' for w in DEAL_WORDS))
    url = f'https://efts.sec.gov/LATEST/search-index?q={q}&ciks={cik:010d}&forms={form}&dateRange=custom&startdt={since}&enddt={until}'
    get = lambda: json.loads(curl(url, os.path.join(CACHE, f'efts_{form}_{cik:010d}_{since}_{until}_{hashlib.md5(q.encode()).hexdigest()[:8]}.json')))
    try: d = get()
    except RuntimeError: time.sleep(2); d = get()  # the search answers a stray HTTP 500; a second failure raises
    return {h.get('_source', {}).get('adsh') or h.get('_id', '').split(':')[0] for h in d.get('hits', {}).get('hits') or []}


def scan(D, extra, days, dry, only=None):
    cmap = json.load(open(os.path.join(HERE, 'data', 'cik_map.json')))
    st = shared_json.load(OUT, depth=2)
    seen = st.get('seen') or {}; read = {}  # read: what this run marks seen
    since = (dt.date.fromisoformat(D) - dt.timedelta(days=days)).isoformat()
    watch = st.get('watch') or {}
    syms, role = names(extra, watch); plist = peers(); T = targets_file(); news = {}
    hits, misses, efts = [], [], {}; looked = st.get('first_look') or {}; first_looks = {}; base = since
    if only: syms = list(only); role.update({s: role.get(s, 'peer') for s in only}); plist = dict({s: ['new round'] for s in only}, **plist)
    lag = (dt.date.fromisoformat(D) - dt.timedelta(days=1)).isoformat()
    for s in syms:
        first = s in plist and s not in looked; m0 = len(misses)  # a signed takeover is a standing state: a new peer is looked at over FIRST_LOOK_DAYS once
        since = (dt.date.fromisoformat(D) - dt.timedelta(days=FIRST_LOOK_DAYS)).isoformat() if first else base
        c = (cmap.get(s) or {}).get('cik') or (T.get('cik') or {}).get(s); foreign = '.' in s
        if s in plist and (T.get('news_names') or {}).get(s):
            try: news[s] = headlines(s, T['news_names'][s], FIRST_LOOK_DAYS if first else days, D)
            except Exception as e: misses.append(dict(sym=s, error=f'headline search failed: {e}'))
        elif s in plist and foreign: misses.append(dict(sym=s, error='overseas peer with no search name in data/deal_targets.json news_names'))
        if foreign and not c:  # no US filings: the headline search is its scan
            if first and len(misses) == m0: first_looks[s] = D
            continue
        if not c: misses.append(dict(sym=s, error='no CIK in data/cik_map.json')); continue
        try: sub = json.loads(curl(f'https://data.sec.gov/submissions/CIK{c:010d}.json', os.path.join(CACHE, f'sub_{c:010d}.json')))
        except Exception as e: misses.append(dict(sym=s, error=f'submissions fetch failed: {e}')); continue
        r = sub.get('filings', {}).get('recent', {})
        if s in plist and s not in (T.get('news_names') or {}) and any(f in ('6-K', '20-F', '40-F') for f in r.get('form') or []):
            misses.append(dict(sym=s, error='foreign filer with no search name in data/deal_targets.json news_names'))
        for i, form in enumerate(r.get('form') or []):
            fd, accn = r['filingDate'][i], r['accessionNumber'][i]
            if fd < since or ((accn in seen or accn in read) and not first): continue
            doc = r['primaryDocument'][i]; items = [x.strip() for x in (r.get('items') or [''] * (i + 1))[i].split(',') if x.strip()]
            base = f'https://www.sec.gov/Archives/edgar/data/{c}/{accn.replace("-", "")}/'
            h = None
            if form in FORMS:
                what, typ = FORMS[form]
                h = dict(sym=s, role=role[s], form=form, filed=fd, accession=accn, what=what, likely_type=typ, url=base + doc, index=base)
            elif form in ('8-K', '8-K/A') and any(it in ITEMS_8K for it in items):
                its = [it for it in items if it in ITEMS_8K]
                h = dict(sym=s, role=role[s], form=form, filed=fd, accession=accn, items=its,
                         what='; '.join(ITEMS_8K[it][0] for it in its), likely_type='; '.join(ITEMS_8K[it][1] for it in its),
                         url=base + doc, index=base)
                try:
                    if c not in efts: efts[c] = efts_deal_accns(c, since, D)
                    h['deal_language'] = accn in efts[c]
                except Exception as e:
                    h['deal_language'] = None; h['deal_language_note'] = f'full-text search failed ({e}): read it by hand, do not treat as no deal'
                if h['deal_language'] is False and fd >= lag:  # the full-text index can lag a day: re-check tomorrow before calling it no deal
                    h['deal_language'] = None; h['deal_language_note'] = 'filed in the last 2 days, full-text index may lag: re-checked next run'
                    hits.append(h); continue  # not marked seen
            elif form in ('6-K', '6-K/A'):  # no item numbers: only deal language makes it a lead
                h = dict(sym=s, role=role[s], form=form, filed=fd, accession=accn, what='foreign issuer report with deal language', likely_type='T3/T4/T7 if a deal', url=base + doc, index=base)
                try:
                    if (c, '6-K') not in efts: efts[(c, '6-K')] = efts_deal_accns(c, since, D, '6-K')
                    h['deal_language'] = accn in efts[(c, '6-K')]
                except Exception as e: misses.append(dict(sym=s, error=f'6-K full-text search failed: {e}')); continue  # not marked seen: read again next run
                if not h['deal_language']:
                    if fd < lag: read[accn] = fd
                    continue
            if h:
                hits.append(h)
            read[accn] = fd  # every filing in the window is marked seen, so the window can stay wide without repeats
        if first and len(misses) == m0 and not any(h['sym'] == s and h.get('deal_language_note', '').startswith('full-text search failed') for h in hits): first_looks[s] = D
    keep = (dt.date.fromisoformat(D) - dt.timedelta(days=120)).isoformat()
    r30 = (dt.date.fromisoformat(D) - dt.timedelta(days=30)).isoformat()
    filers = [s for s in news if (cmap.get(s) or {}).get('cik') or (T.get('cik') or {}).get(s)]

    def put(st):
        """What this run found on top of the record as it is now: a look, a class or a watch name saved while it ran stays (2026-12-29: such an entry's save was dropped)."""
        recent = list({h['accession']: h for h in [h for h in (st.get('recent') or []) if h.get('filed', '') >= r30] + hits}.values())  # a lagged 8-K re-checked tomorrow replaces its row
        out = dict(as_of=D, peer_candidates=candidates(st.get('peer_candidates'), hits, news, plist, targets_file(), D, filers), first_look=dict(st.get('first_look') or {}, **first_looks),
                   watch=st.get('watch') or {}, scanned=syms, misses=misses, hits=hits, recent=recent, seen={a: d for a, d in dict(st.get('seen') or {}, **read).items() if d >= keep},
                   _why='Kilian 2026-11-16 special situations playbook (Detection 2): nightly EDGAR deal-filing scan; a miss is logged, never read as nothing filed')
        st.clear(); st.update(out); return out
    record = lambda: shared_json.load(OUT, depth=2)
    return put(record()) if dry else shared_json.update(record, put)


def flag(h):
    """True when a hit needs the model to read it tonight: every non-8-K deal form, and 8-Ks with deal words or a failed read."""
    return h['form'] not in ('8-K', '8-K/A') or h.get('deal_language') is None or bool(h.get('deal_language'))


def watch_add(sym, acquirer=None, why=''):
    """Add a deal name (and its acquirer) to data/deal_filings.json `watch` so the nightly scan covers it (called by
    deal_odds.py when it writes an entry for a name that is neither held nor bench). Returns the watch dict."""
    st = shared_json.load(OUT, depth=2)
    w = st.setdefault('watch', {})
    w[sym.upper()] = why or w.get(sym.upper()) or 'deal_events entry'
    if acquirer: w[acquirer.upper()] = w.get(acquirer.upper()) or f'acquirer of {sym.upper()}'
    shared_json.save(st, strict=True)
    return w


def to_read(hits):
    """One line per name/form/day for the hits the model must read (425s come in batches of a dozen on a signing day)."""
    from collections import Counter
    n = Counter((h['sym'], h['form'], h['filed']) for h in hits if flag(h) and h.get('role') != 'peer')  # peers are listed from peer_candidates
    return [f"{s} {f} {d}" + (f" x{k}" if k > 1 else '') for (s, f, d), k in sorted(n.items(), key=lambda x: (x[0][2], x[0][0]), reverse=True)]


def classify(sym, cls, source, announced, n, buyer=None):
    """File one read of all of sym's open leads: a deal_targets.json row with their keys. Run it only after reading each of them."""
    assert cls in ('target', 'buyer', 'neither'), cls
    st = shared_json.load(OUT, depth=2); T = targets_file(); ks = [c['key'] for c in st.get('peer_candidates') or [] if c['symbol'] == sym and not c.get('note')]
    if int(n) != len(ks): raise SystemExit(f'{sym} has {len(ks)} open leads, not {n}: read every one of them, then class them')
    T['deals'].append(dict(symbol=sym, **{'class': cls}, **({'buyer': buyer} if buyer else {}), announced=announced, keys=ks, source=source))
    shared_json.save(T, strict=True)

    def put(st): st['peer_candidates'] = [c for c in st.get('peer_candidates') or [] if c['symbol'] != sym or (c['key'] not in ks and not c.get('note'))]  # a lead that came in meanwhile stays
    shared_json.update(lambda: shared_json.load(OUT, depth=2), put)
    return ks


if __name__ == '__main__':
    import cli_words; cli_words.only('[D] [--also SYM ...] [--days N] [--dry-run]', 'look SYM ...', 'class SYM target|buyer|neither TEXT D N [TEXT]')
    if sys.argv[1:2] == ['look']:  # new peers before a round finishes
        o = scan(dt.date.today().isoformat(), [], 7, False, only=sys.argv[2:]); print(json.dumps(dict(looked=[s for s in sys.argv[2:] if s in o['first_look']], leads=[c for c in o['peer_candidates'] if c['symbol'] in sys.argv[2:]], misses=o['misses']), indent=1)); sys.exit(0)
    if sys.argv[1:2] == ['class']: print('classed', classify(*sys.argv[2:8])); sys.exit(0)
    a = sys.argv[1:]; dry = '--dry-run' in a; a = [x for x in a if x != '--dry-run']
    days = 7
    if '--days' in a: i = a.index('--days'); days = int(a[i + 1]); del a[i:i + 2]
    extra = []
    if '--also' in a: i = a.index('--also'); extra = a[i + 1:]; a = a[:i]
    D = a[0] if a else dt.date.today().isoformat()
    o = scan(D, extra, days, dry)
    print(json.dumps(dict(as_of=o['as_of'], scanned=len(o['scanned']), new_hits=[{k: h.get(k) for k in ('sym', 'role', 'form', 'filed', 'what', 'likely_type', 'deal_language', 'url')} for h in o['hits']],
                          to_read=to_read(o['hits']) + [f"peer {c['symbol']} {c['form']} {c['key'][:40]} (used by {', '.join(c['used_by'])}): class it in data/deal_targets.json" for c in o['peer_candidates'] if not c.get('note')], headline_notes=[f"{c['symbol']}: {c['title']}" for c in o['peer_candidates'] if c.get('note')], misses=o['misses']), indent=1))

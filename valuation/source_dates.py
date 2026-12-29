"""Known source dates (RULES.md 39, Kilian 2026-12-09: "if you know the date of a transcript or a source just write it. Install
some guardrails to make sure you never hallucinate an incorrect date though").

A cited page that prints no date (an earnings-call transcript on Webull) can still carry its date when that date is a known
event, but only once code ties it to an independent record. The agent never just types a date:

  date_basis  how the date is known                                   verified by
  page        the page states it (meta tag, <time>, text)             source_snap.page_date (code reads the page)
  filing      an SEC filing document                                  the SEC filing index (source_snap.filing_date)
  event       an earnings call the page transcribes or recaps         the quarter's results release (an 8-K Item 2.02,
                                                                       edgar_filings.check, whose exhibit reports that
                                                                       quarter) states the call on that very date (written,
                                                                       or "today" / "tomorrow" against the 8-K's own report
                                                                       date); a release naming no call date falls to the
                                                                       company's own release page dated that day, or to the
                                                                       saved page stating that date in a sentence naming the
                                                                       quarter; AND the saved page names the company and the
                                                                       quarter. No day slack (Kilian 2026-12-21 "GET RID OF
                                                                       THEM": a filing within 1 day used to pass).

Refused: a future date, a date after the page was fetched, no matching record, an edgar_filings FAILED answer with no release
fallback, or a page that does not name the company or the quarter. The gate checker then confirms, reading the page, that it is
that company's call for that quarter (shard row `date_check`: ok | wrong); `wrong` fails the round (timeliness.gate_check).

  python3 source_snap.py add RUN_DIR URL [--forecast] --event-date YYYY-MM-DD --sym SYM --quarter "Q3 2026" [--release URL]
"""
import datetime as dt, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)

ORD = {1: 'first', 2: 'second', 3: 'third', 4: 'fourth'}
MONTHS = ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december')
DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
CALL = re.compile(r'conference call|webcast|earnings call|investor call', re.I)
AHEAD = re.compile(r'\b(?:will|to)\s+(?:host|hold|conduct|review|discuss|be held|be hosted|webcast)|\bis scheduled\b|\bscheduled for\b', re.I)
BEHIND = re.compile(r'\b(?:hosted|held|conducted|was webcast)\b', re.I)
DATE = re.compile(r'(?:\b(' + '|'.join(DAYS) + r'),?\s+)?\b(' + '|'.join(m[:3] for m in MONTHS) + r')[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(20\d\d))?', re.I)


def _d(s):
    try: return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError): return None


def parse_quarter(q):
    """'Q3 2026' / 'Q3 FY2026' / '3Q26' / 'third quarter 2026' -> (3, 2026) or None."""
    s = str(q or '').strip()
    m = (re.search(r'\bQ([1-4])\s*[\'’]?\s*(?:FY\s*)?(20\d\d|\d\d)\b', s, re.I) or re.search(r'\b([1-4])Q\s*(?:FY\s*)?(20\d\d|\d\d)\b', s, re.I))
    if m: return int(m.group(1)), int(m.group(2)) % 100 + 2000
    m = re.search(r'\b(first|second|third|fourth)\s+(?:fiscal\s+)?quarter\s+(?:of\s+)?(?:fiscal\s+(?:year\s+)?)?(20\d\d)\b', s, re.I)
    if m: return {v: k for k, v in ORD.items()}[m.group(1).lower()], int(m.group(2))
    return None


def names_quarter(text, q):
    """The page names quarter q=(n, year): 'Q3 2026', "Q3'26", 'Q3 FY26', 'third quarter ... 2026'."""
    n, y = q; t = text or ''
    if re.search(rf"\bQ{n}\s*(?:[\'’]|FY\s*|fiscal\s*)?\s*(?:20)?{y % 100:02d}\b", t, re.I): return True
    if re.search(rf"\b{n}Q\s*(?:FY\s*)?(?:20)?{y % 100:02d}\b", t, re.I): return True
    return bool(re.search(rf'\b{ORD[n]}[\s-]+(?:fiscal[\s-]+)?quarter\b', t, re.I) and re.search(rf'\b(?:FY\s*)?{y}\b', t))


def names_company(text, sym, name=''):
    t = text or ''
    if sym and re.search(rf'(?<![A-Za-z]){re.escape(sym.upper())}(?![A-Za-z])', t): return True
    words = [w for w in re.findall(r'[A-Za-z][A-Za-z&\-]+', name or '') if w.upper() not in ('INC', 'CORP', 'CORPORATION', 'CO', 'LTD', 'PLC', 'THE', 'HOLDINGS', 'GROUP', 'COMPANY')]
    return bool(words) and all(re.search(rf'\b{re.escape(w)}\b', t, re.I) for w in words[:2])


ABBR = re.compile(r'(?:\b[ap]\.m|\b(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|Mon|Tue|Tues|Wed|Thu|Thur|Thurs|Fri|Sat|Sun|'
                  r'Inc|Corp|Co|Ltd|No|St|Mr|Ms|Mrs|Dr|vs|approx|U\.S|e\.g|i\.e|ET|EST|EDT|PT)|\b[A-Z])\.$')


def _sents(t):
    """Sentences; a period after an abbreviation (p.m., Dec., Inc., U.S.) does not end one."""
    out = []
    for x in re.split(r'(?<=[.!?])\s+', re.sub(r'\s+', ' ', t or '')):
        if out and ABBR.search(out[-1]): out[-1] += ' ' + x
        else: out.append(x)
    return out


DATELINE = re.compile(r'\b(' + '|'.join(m[:3] for m in MONTHS) + r')[a-z]*\.?\s+(\d{1,2}),\s+(20\d\d)\s*(?:\([^)]*\)|/[^/\s][^/]*/)?\s*[-\u2013\u2014]', re.I)


def release_day(text, filed=None, report_date=None):
    """The day the release itself is dated, the day its 'today' means: its dateline ('MENLO PARK, Calif., October 21, 2026 -',
    'Nov. 17, 2026 (GLOBE NEWSWIRE) --'). With no dateline, the 8-K's report date only where it agrees with the filing date (Meta's
    Q3 2026 8-K gives a report date two days before its release, so the report date alone is not the release's day)."""
    m = DATELINE.search(text or '')
    if m:
        mo = next(i + 1 for i, n in enumerate(MONTHS) if n.startswith(m.group(1).lower()[:3]))
        try: return dt.date(int(m.group(3)), mo, int(m.group(2)))
        except ValueError: pass
    F, R = _d(filed), _d(report_date)
    return R if R and R == F else None


def call_dates(text, filed, report_date=None):
    """Dates a results release gives for its call: each sentence about the call (conference call / webcast) that writes a date,
    or says 'today' (= the release's own day, release_day) or 'tomorrow' (= the day after it). A date with no year gets it from its weekday
    when written (the year, of the one before, the one of and the one after the filing, whose date falls on that weekday; nearest the
    filing when more than one), else from the sentence's tense against the filing date ('will host' = the next such date on or after
    it, 'hosted' = the last on or before it; Kilian 2026-12-21 no-year rule); a tense that is unclear gives no date."""
    F = _d(filed); R = release_day(text, filed, report_date); out = set()
    for x in _sents(DATELINE.sub(' - ', text or '', count=1)):  # the dateline dates the release, not the call
        if not CALL.search(x): continue
        n0 = len(out); written = False
        for m in DATE.finditer(x):
            # only the date the call is held on: not a period end ('quarter ended October 31'), not a replay or archive window
            # ('available through December 10'), not a deadline
            pre = x[:m.start()]
            if re.search(r'\b(?:ended|ending|end|through|thru|until|till|by|since|as of)\s*$', pre, re.I): continue
            if re.search(r'\b(?:replay|archived?|recording)\b', pre, re.I): continue  # a replay / archive window opens or closes on it
            mo = next(i + 1 for i, n in enumerate(MONTHS) if n.startswith(m.group(2).lower()[:3])); dd = int(m.group(3))
            def mk(y):
                try: return dt.date(y, mo, dd)
                except ValueError: return None
            written = True
            if m.group(4): c = mk(int(m.group(4))); out |= {c} if c else set(); continue
            if not F: continue
            ys = [c for c in (mk(F.year - 1), mk(F.year), mk(F.year + 1)) if c]
            if m.group(1):
                w = DAYS.index(m.group(1).lower()); ok = [c for c in ys if c.weekday() == w]
                if ok: out.add(min(ok, key=lambda c: abs((c - F).days))); continue
                continue  # the weekday fits no year: a misprint, no date
            ah, bh = bool(AHEAD.search(x)), bool(BEHIND.search(x))
            if ah and not bh: c = [c for c in ys if c >= F]; out |= {min(c)} if c else set()
            elif bh and not ah: c = [c for c in ys if c <= F]; out |= {max(c)} if c else set()
        # 'today' / 'tomorrow' only as the time of holding the call ('will host a conference call today at 2 p.m.'), never of the
        # announcement ('today announced results and will host a call on December 10'); a written date in the sentence wins
        if written or not R: continue
        for w, day in (('today', R), ('tomorrow', R + dt.timedelta(days=1))):
            held = re.search(rf'\b(?:host|hold|held|conduct|webcast|begin|start)\w*\b(?:(?!\b(?:announc|report|releas|issu|post)\w*\b).)*?\b{w}\b', x, re.I) or re.search(rf'\b{w}\s+at\b|\b(?:call|webcast)\s+{w}\b', x, re.I)
            if held and not re.search(rf'\b(?:replay|archived?)\b[^.]*\b{w}\b', x, re.I): out.add(day)
    return out


# heading and net-line wordings include the parenthesised forms of loss-making or swing companies ('Statements of (Loss) Income',
# 'Net (loss) income'): the check reads whether an income statement is there, not one company's wording
OPS = r'(?:\(?(?:loss|income|earnings)\)?\s+)*(?:operations|income|earnings|loss|comprehensive\s+(?:\((?:loss|income)\)\s+)?(?:income|loss))(?:\s+\((?:loss|income)\))?'
STMT = re.compile(rf'\bstatements?\s+of\s+(?:consolidated\s+)?{OPS}|\bincome\s+statements?\b', re.I)
NEXT = re.compile(rf'\bstatements?\s+of\s+(?:consolidated\s+)?(?:{OPS}|cash\s+flows?|financial\s+position)|'
                  r'\bincome\s+statements?\b|\bbalance\s+sheets?\b', re.I)
REVENUE = re.compile(r'\b(?:total\s+)?(?:net\s+)?(?:revenues?|sales|operating revenues)\b', re.I)
NET = re.compile(r'\bnet\s+(?:\((?:loss|income|earnings)\)\s+)?(?:income|loss|earnings)\b', re.I)


def _label(d):
    """(year, month) a period ending on d is labelled by (a 52/53-week end before the 15th belongs to the month before;
    expected_miss.label's rule)."""
    m = d - dt.timedelta(days=d.day) if d.day < 15 else d  # source: 26 CFR 1.441-2 (a 52/53-week year ends within 7 days of a month end, so an end before the 15th is the month before)
    return m.year, m.month


def names_period(seg, ym):
    """A statement section reports the quarter labelled ym=(year, month): it says it covers three months / a quarter / 13 or 14
    weeks and heads a column with an end date carrying that label ('October 25, 2026', 'Sep 30, 2026'), or with the day written
    and the year apart ('Three Months Ended September 30, ... 2025 2026')."""
    if not re.search(r'\b(?:three months|3 months|quarters?|thirteen weeks|13 weeks|fourteen weeks|14 weeks)\b', seg, re.I): return False
    for m in re.finditer(r'\b(' + '|'.join(x[:3] for x in MONTHS) + r')[a-z]*\.?\s+(\d{1,2})\b(?:,?\s+(20\d\d))?', seg, re.I):
        mo = next(i + 1 for i, n in enumerate(MONTHS) if n.startswith(m.group(1).lower()[:3]))
        for y in ([int(m.group(3))] if m.group(3) else ([ym[0], ym[0] + 1] if re.search(rf'\b{ym[0]}\b', seg) else [])):
            try:
                if _label(dt.date(y, mo, int(m.group(2)))) == ym: return True
            except ValueError: pass
    return False


PRELIM_RESULTS = re.compile(r'\b(?:announc|report|provid|releas|issu|share)\w*\s+(?:(?:its|certain|selected|the)\s+)*preliminary\s+(?:(?:first|second|third|fourth|fiscal|full|year|quarter|quarterly|Q[1-4]|20\d\d|'
                            r'unaudited|financial|operating|selected|and|[-\u2013])\s+)*results\b', re.I)


def reports_actuals(texts, names):
    """The 8-K's exhibits (texts: one text or a list) are the quarter's results release: one of them carries a statement of
    operations (income statement) whose section names the quarter (names(section)) and lists revenue and net income, the
    statement a results release files and a pre-announcement or guidance update does not; and no exhibit calls its results
    preliminary."""
    texts = [texts] if isinstance(texts, str) else list(texts)
    flat = [re.sub(r'\s+', ' ', t or '') for t in texts]
    # announces its results as preliminary ('Announces Preliminary Fourth Quarter Results', 'reports preliminary unaudited financial
    # results'); a footnote that the results are preliminary until the 10-Q is filed (Bloom Q3 2026) is still the print
    if any(PRELIM_RESULTS.search(t) for t in flat): return False
    for t in flat:
        heads = [m.start() for m in STMT.finditer(t)]
        for h in heads:
            nx = NEXT.search(t, h + 1 + len(STMT.match(t, h).group(0)))
            seg = t[h:nx.start() if nx else len(t)]
            if names(seg) and REVENUE.search(seg) and NET.search(seg): return True
    return False


def release_reports(text, q, qm=None):
    """The exhibits are quarter q's results release (reports_actuals: q's statement of operations, nothing preliminary); qm, the
    first day of the month q ends in (quarter_end_month), lets a statement name q by its column date."""
    return reports_actuals(text, lambda x: names_quarter(x, q) or bool(qm and names_period(x, (qm.year, qm.month))))


def quarter_end_month(q, fye):
    """First day of the month quarter q=(n, fiscal year) ends in, for a company whose filed fiscal year ends on fye (SEC submissions
    fiscalYearEnd 'MMDD'; a year end before the 15th belongs to the month before, expected_miss.label's rule). The quarter's results
    release cannot be filed before it, so a release filed earlier that mentions the quarter (guidance) is not its release."""
    if not fye or len(str(fye)) != 4: return None  # source: SEC submissions API (fiscalYearEnd is MMDD, four digits)
    m, d = int(str(fye)[:2]), int(str(fye)[2:])
    if d < 15: m = 12 if m == 1 else m - 1  # source: 26 CFR 1.441-2 (a 52/53-week year ends within 7 days of a month end, so an end before the 15th is the month before)
    em = (m - 3 * (4 - q[0]) - 1) % 12 + 1  # source: standard (four quarters of three months each, counted back from the fiscal year end)
    return dt.date(q[1] if em <= m else q[1] - 1, em, 1)


def fiscal_year_end(sym):
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines')); import sales_metrics as sm
    c = sm._cik(sym)
    return sm._curl(f'https://data.sec.gov/submissions/CIK{c:010d}.json', f'{sm.CACHE}/sub_{c:010d}.json', max_age=3 * 3600).get('fiscalYearEnd')  # source: SEC submissions API (CIK zero-padded to ten digits in the file name)


def release_exhibits(sym, f):
    """[(url, text)] of every exhibit of the 8-K Item 2.02 filed on f['date'] (guide_call_log.release_texts)."""
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines')); import guide_call_log as gcl
    return (gcl.release_texts(sym, f['date'], f['date']) or (None, []))[1]


def transcript_print(sym, D, q, root=None):
    """The project's saved call transcript for sym (transcripts.py: notes/transcripts/SYM_<print date>.md, header '(print D)', the
    print date from the project's own earnings records) is dated D and names quarter q."""
    f = os.path.join(root or os.path.join(HERE, 'notes', 'transcripts'), f'{str(sym).upper()}_{D.isoformat()}.md')
    try: t = open(f).read()
    except OSError: return None
    return f if (f'(print {D.isoformat()})' in t.split('\n', 1)[0] and names_quarter(t, q)) else None


def page_states(text, D, q):
    """The saved page names quarter q and states D, with its year, as the call's date: call_dates' own test (a sentence about the
    call; not a period end, an 'as of' or a replay window), so a recap's 'quarter ended September 30, 2026' is no call date."""
    return names_quarter(text, q) and D in call_dates(text, None)


def verify_event(sym, date, quarter, text, fetched_utc=None, release=None, check=None, release_snap=None, exhibits=None, fye=None):
    """exhibits: fn(sym, filing) -> [(url, text)] of the filing's exhibits; fye: the filed fiscal year end 'MMDD' (tests); defaults
    read them from EDGAR."""
    """-> (ok, basis_or_reason, evidence). check: edgar_filings.check stand-in (tests); release_snap: fn(url) -> source_snap record."""
    D = _d(date); q = parse_quarter(quarter)
    today = _d(fetched_utc) or dt.datetime.now(dt.timezone.utc).date()
    if not D: return False, f'event date {date!r} is not YYYY-MM-DD', {}
    if D > today: return False, f'event date {D} is after the page was fetched ({today})', {}
    if not sym: return False, 'an event date needs --sym (the company whose call it is)', {}
    if not q: return False, f'quarter {quarter!r} not understood: give it like "Q3 2026"', {}
    ev = dict(date_basis='event', event='earnings_call', sym=sym.upper(), quarter=f'Q{q[0]} {q[1]}', date=D.isoformat())
    name, routes = '', []
    if check is None:
        import edgar_filings; check = edgar_filings.check
    try:
        # every results release that can report fiscal year q[1]'s quarters (they end after 1 January of the year before it)
        o = check(sym, '8-K', f'{q[1] - 1}-01-01', None, '2.02')  # source: standard (a quarter's release falls in its year or the next, so filings since the prior year's start cover it)
        name = o.get('name') or ''
        routes.append(dict(route='edgar_filings.py 8-K Item 2.02', answer=o.get('answer'),
                           filings=[dict(acc=f.get('acc'), date=f.get('date'), url=f.get('url')) for f in o.get('filings') or []]))
    except (Exception, SystemExit) as e:  # noqa: BLE001 - a failed route is recorded, never hidden
        o = dict(answer='FAILED'); routes.append(dict(route='edgar_filings.py 8-K Item 2.02', answer='FAILED', error=f'{type(e).__name__}: {e}'[:200]))
    basis, said, unrec = None, [], []
    if o.get('answer') == 'YES':
        try: fye = fye or fiscal_year_end(sym)
        except Exception as e: routes.append(dict(route='fiscal year end', error=f'{type(e).__name__}: {e}'[:200]))
        qm = quarter_end_month(q, fye)
        if not qm: routes.append(dict(route='fiscal year end', error=f'no filed fiscal year end ({fye!r}): the quarter\'s release cannot be told apart'))
        exhibits = exhibits or release_exhibits
        # the quarter's release is the first 8-K Item 2.02 filed from the month the quarter ends whose exhibit reports it
        for f in sorted([f for f in o.get('filings') or [] if qm and (f.get('date') or '') >= qm.isoformat()], key=lambda f: f.get('date') or ''):
            try: ex = exhibits(sym, f)
            except Exception as e: routes.append(dict(route='release exhibits', acc=f.get('acc'), error=f'{type(e).__name__}: {e}'[:200])); continue
            if not release_reports([t for u, t in ex], q, qm): unrec.append(f.get('date')); continue
            rel = ex
            cd = set().union(*(call_dates(t, f.get('date'), f.get('report_date')) for u, t in ex))  # every exhibit of the quarter's release filing
            said.append(dict(acc=f.get('acc'), date=f.get('date'), report_date=f.get('report_date'), call_dates=sorted(c.isoformat() for c in cd)))
            if D in cd:
                basis = (f"event: {sym.upper()} Q{q[0]} {q[1]} earnings call on {D}, as the results release states "
                         f"(8-K Item 2.02 filed {f.get('date')}, {rel[0][0]})")
            break
        routes.append(dict(route='results release call date', releases=said, not_recognised=unrec))
    named_none = bool(said) and not any(r_['call_dates'] for r_ in said)  # the quarter's release was found and names no call date
    # results filings after the quarter end that were not recognised as its release (an unusual statement wording) also open the
    # second sources: each ties the date to the quarter itself, so an unread release never turns a written date into a refusal.
    # A release that states another call date is never overridden by a second source (build review 2026-12-21: a release page is
    # dated the publication day, which can be the day before the call)
    if not basis and release and (named_none or not said):
        r = (release_snap or (lambda u: {}))(release) or {}
        rt = open(r['file']).read() if r.get('file') and os.path.exists(r['file']) else ''
        routes.append(dict(route='company release page', url=release, status=r.get('status'), published=r.get('published'), date_basis=r.get('date_basis')))
        if r.get('status') == 'ok' and r.get('published') == D.isoformat() and names_quarter(rt, q) and names_company(rt, sym, name):
            basis = f"event: {sym.upper()} Q{q[0]} {q[1]} earnings call; company release dated {D} on its page ({release})"
    second = named_none or (not said and bool(unrec))  # the saved page and transcript: only beside a filed results filing
    note = 'the results release names no call date' if named_none else 'no results filing was recognised as the quarter\'s release'
    if not basis and second and page_states(text, D, q):
        basis = f"event: {sym.upper()} Q{q[0]} {q[1]} earnings call; the saved page writes {D} beside the quarter ({note})"
    if not basis and second:
        tf = transcript_print(sym, D, q)
        if tf: basis = f"event: {sym.upper()} Q{q[0]} {q[1]} earnings call; the project's saved transcript is for the print on {D} ({os.path.relpath(tf, HERE)}; {note})"
    ev['routes'] = routes
    if not basis:
        why = {'NO': f'edgar_filings.py answered NO: no 8-K Item 2.02 filed since {q[1] - 1}-01-01',  # source: standard (the same search start as the EDGAR call above)
               'FAILED': 'edgar_filings.py FAILED on every route'}.get(o.get('answer'), 'no record')
        if said: why = '; '.join(f"the Q{q[0]} {q[1]} results release (8-K filed {r_['date']}) gives the call as "
                                  f"{', '.join(r_['call_dates']) or 'no date'}" for r_ in said) + f', not {D}'
        elif unrec: why = (f"the results filings after the quarter end (8-K filed {', '.join(unrec)}) were not recognised as the "
                           f"Q{q[0]} {q[1]} release, and no saved page or transcript ties {D} to the quarter")
        if said and not named_none: return False, f'{why}: the quarter\'s own release states the call date', ev
        return False, (f'{why}' + ('; the --release page is not dated that day or does not name the company and quarter' if release else
                       '; give --release URL (the company\'s own results release dated that day)') + ': the date is not written'), ev
    if not names_quarter(text, q): return False, f'the saved page does not name Q{q[0]} {q[1]}: it may be another call', ev
    if not names_company(text, sym, name): return False, f'the saved page does not name {sym.upper()} or {name}: it may be another company\'s call', ev
    ev['basis'] = basis
    return True, basis, ev

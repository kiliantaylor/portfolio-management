"""Every figure in a new source is traced to every driver it bears on (RULES 7; Kilian 2026-12-08 "why did you not fix arpu from
the start" / "is rule 7 in code"). The T narrow fix of 2026-12-08 (driver_models/T/q4_preview_1208/build.py) cited AT&T's 12-07
release for internet and phone adds and changed hi_subs, pp_subs and ac_m; the same release says Q4 fiber ARPU falls "similar to
the 4.3% decline reported in the third quarter", and hi_arpu was never looked at. forecast_lint / carry_trace / solve_check /
readthrough_check cover carried, solved and "nothing changed" values; none asked that a source's every figure reach its drivers.

Scope: the sources a fix adds or edits (name_update.py fix, inside scoped_finish so a refusal undoes the build) plus the figures
quoted in the build script; on a full update (gate and finish) every source whose URL the base round's set does not have.
For each such source the check pulls every figure (a number with its clause; years, quarter labels, dates, [n] refs, form names
left out) from its title and text fields (and, on a fix, the quoted text of the build script), then refuses unless:
  1. every figure is in supervisor.json `source_trace` for that source (matched by number: "400k", "400,000" and "~400k" are one);
  2. every driver, driver_build constant or inputs_detail row an entry names exists in the set, and each is either
     "changed" (it really changed: in the fix's diff, or against the base round) or a reason that shows the model's own number
     (RULES 7: "an unchanged number needs a reason shown to produce it"), so the reason must hold a digit;
  3. every driver whose label words match the figure's clause (same metric: ARPU, subs/adds, margin, EBITDA, capex...; and the
     same subject: fiber, postpaid, data center..., or none named) is named in that entry, changed or with its reason. This is
     the step that would have caught hi_arpu: "fiber ARPU ... 4.3%" matches hi_arpu (metric ARPU; "fiber ARPU" in its source).
A figure that bears on no driver gets an entry with drivers {"none": "why, with a number"}.

supervisor.json:
  "source_trace": [{"src": "https://...release.html", "figure": "Q4 fiber ARPU -4.3% y/y",
                    "drivers": {"hi_arpu": "changed", "hi_subs": "price figure; connections are counts: Q4 avg 14.05M unchanged by it"}}]
CLI:
  python3 source_trace.py check U SYM                  full-update scope (what gate and finish run)
  python3 source_trace.py figures U SYM [BUILD.py]     list the figures to trace, the matched drivers and what is still open
  python3 source_trace.py add U SYM URL "FIGURE" DRIVER=changed|"why with a number" [...]   write an entry (replaces the same figure)
No override (Kilian 2026-11-25: "there is absolutely no bypass permitted")."""
import hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.path.join(HERE, 'runs')
sys.path.insert(0, HERE)
import same
TEXT_FIELDS = ('title', 'quote', 'quotes', 'excerpt', 'text', 'note', 'notes', 'summary', 'figures')

MONTHS = (r'(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?')  # whole names: 'margin 45' and 'declined 10' are no dates
UNIT = r'(?:%|percent\b|pct\b|bps?\b|basis[\s-]points?\b|x\b|[kK]\b|M\b|mn\b|[mM]illion\b|B\b|bn\b|[bB]illion\b|thousand\b|[tT]rillion\b|GW\b|MW\b)'
# what makes a pair that could be a date ('10-12') a range instead: a unit above, points, or a length of time
AMOUNT = r'(?:' + UNIT + r'|(?:percentage\s)?(?:points?|pts?)\b|(?:day|week|month|quarter|year)s\b)'
MEASURE = r'(?:' + AMOUNT + r'|(?:day|week|month|quarter|year)\b)'  # '10-12 month lead time'; after a month name the singular is the date's own noun ('June 30 quarter')
DAY = r'(?:0?[1-9]|[12]\d|3[01])'
NUM = re.compile(r'(?<![\w.$/-])([-+~−]?\$?)(\d[\d,]*(?:\.\d+)?)(\s?' + UNIT + r')?(\+?)(?![\w-]|/\d|[.,]\d)')
MULT = {'k': 1e3, 'thousand': 1e3, 'm': 1e6, 'mn': 1e6, 'million': 1e6, 'b': 1e9, 'bn': 1e9, 'billion': 1e9, 'trillion': 1e12}


def _clean(t):
    t = re.sub(r'\b\d{4}-\d{2}-\d{2}(?:T[\d:]+Z?)?\b', ' ', str(t))              # ISO dates
    t = re.sub(r'\[\d+(?:\]\[\d+)*\]', ' ', t)                                    # [78][77] refs
    t = re.sub(r'\b\d{1,2}:\d{2}\s?(?:[ap]\.?m\.?)?', ' ', t, flags=re.I)         # times
    # a day: a whole number 1-31 with no decimals, thousands or measure after it ('Dec. 8, 2026', 'Nov 3-5'); 'August 37%', 'May 6.76M' are figures
    t = re.sub(r'\b' + MONTHS + r'\s+' + DAY + r'(?:-' + DAY + r')?(?![\d-]|[.,]\d{1,3}(?!\d)|(?-i:\s?' + AMOUNT + r'))(?:,\s*\d{4})?', ' ', t, flags=re.I)
    t = re.sub(r'\b(?:8-K|10-K|10-Q|20-F|6-K|S-\d|DEF 14A|12b-25)s?\b', ' ', t, flags=re.I)
    t = re.sub(r'\b\d{10}-\d{2}-\d{6}\b|\b\d{8,}\b', ' ', t)                      # accession numbers, stamps
    t = re.sub(r'((?:\$|\b(?:KRW|JPY|TWD|INR|IDR)\s?)\d[\d,]*(?:\.\d+)?(?:-\$?\d[\d,]*(?:\.\d+)?)?)\s?T\b', r'\1 trillion', t)  # money in trillions; '1.6T' alone is an optics speed
    t = re.sub(r'(\d\.\d+|\$\d[\d,.]*[kKMB]?)/(?=\$?\d)', r'\1 / ', t)                                    # a list: 602.5/622.1, $0.17/$0.30
    t = re.sub(r'(?<=[\dkKMB%])-(?=\$\d)', ' to ', t)                                                          # '$20B-$25B'
    t = re.sub(r'(?<=\d)\s?(?:percent|pct)\b\.?', '%', t, flags=re.I)  # one spelling for every reader of the text (keys_of, quotes_model)
    t = re.sub(r'(?<![\w.,/$-])(\d{1,3}-\d{1,3})-(?=(?:basis|percentage|point|day|week|month|quarter|year)s?\b)', r'\1 ', t)  # '12-18-month lead time'
    # a range written with a hyphen holds two figures in the unit it ends with: '$52.3-54.3B', '1.5-2 GW', '$400-500 million' ('2027-28' is always years)
    t = re.sub(r'(?<![\w.,/-])(?!(?:19|20)\d\d-\d\d(?!\d))(\$?)(\d[\d,]*(?:\.\d+)?)-\$?(\d[\d,]*(?:\.\d+)?)(\s?' + UNIT + r')',
               r'\1\2\4 to \1\3\4', t)
    # any other pair: only two two-digit halves that read as month and day ('11-24') can be a date, and not when a measure follows
    # ('10-12 percent'); every other pair is two figures whatever word comes next ('3-5 points', '120-130 thousand', '135-145')
    t = re.sub(r'(?<![\w.,/$-])(?!(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?!\d)(?![\s-]?' + MEASURE + r'))(?!(?:19|20)\d\d-(?:\d\d(?!\d)|(?:19|20)\d\d(?!\d)(?!\s?' + MEASURE + r')))(\d{1,4})-(\d{1,4})'
               r'(?![\w/-]|[.,]\d)(?=(\s?' + UNIT + r')?)', lambda m: f'{m[1]}{m[3] or ""} to {m[2]}', t)
    t = re.sub(r'\$(\d[\d,]*(?:\.\d+)?)-(\d[\d,]*(?:\.\d+)?)(?![\w/-]|[.,]\d)', r'$\1 to $\2', t)
    t = re.sub(r'(?<![\w.,/-])(\$?)(\d[\d,]*\.\d+|\d{1,3}(?:,\d{3})+)-\$?(\d[\d,]*(?:\.\d+)?)(?![\w/-]|[.,]\d)', r'\1\2 to \1\3', t)
    t = re.sub(r'(?<![\d.,])\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b(?!\.\d)|(?<![\d.,])\b\d{1,2}-\d{1,2}\b(?!\.\d)', ' ', t)  # 11/24/2026, 12-04; never part of a decimal (2.35-2.45)
    t = re.sub(r'\b\d{1,2}\s+' + MONTHS + r'\s+\d{4}\b', ' ', t, flags=re.I)        # 31 Dec 2026
    t = re.sub(r'\b(?:ex(?:hibit)?\.?\s?\d+(?:\.\d+)*)', ' ', t, flags=re.I)       # Ex.99.2
    t = re.sub(r'\bitems\s\d+\.\d+(?:\s?[,/&]\s?\d+\.\d+)*', ' ', t, flags=re.I)                              # 8-K items 2.02/9.01
    t = re.sub(r'\b(?:item|rule|rules|src|source|page|p\.)\s?\d+(?:\.\d+)?(?:\sto\s\d+)?', ' ', t, flags=re.I)
    return t


# A bare whole number (no unit, $, sign, decimals or thousands comma) that names or counts out something is no figure at any size:
# a label ('Note 3', 'Week 1', 'Top 4', '#1', 'No. 3') or a count of forecasters or the period reported ('12 est.', '9 months ended'). Read by how it is written, not by
# how big it is (was: every bare number under 10 skipped; Kilian 2026-12-21 on unsourced cutoffs: "GET RID OF THEM").
LABEL = re.compile(r"(?:#\s?|\b(?:buildings?|claims?|weeks|steps|phases|items?|nos?\.|notes?|table|tables|figure|exhibit|phase|step|part|top|week|day|(?-i:Level)|stage|tier|grade|class|series|slide|page|item|items|"
                   r"rule|section|sec\.|form|(?-i:Order)|cik|chapter|amendment|version)\s)(?:\d+\sto\s)?$", re.I)
SPAN = re.compile(r"^(?:\s?(?:/|-|to)\s?\d[\d.]*)*[\s-]?(?:analysts?|brokers?|installments?|(?:weeks?|months?)\s(?:ended|ending)|"
                  r"(?:week|month)\s(?:period|quarter))(?!\w)", re.I)  # a forecaster count, or the period reported; a duration ('24 months') is a figure
EST = re.compile(r"^(?:\s?(?:/|-|to)\s?\d+)*\sest(?:\.|imates?\b)", re.I)
NOTED = re.compile(r"(?:[(,;]\s?|\b(?:from|on)\s)(?:\d+\s?(?:/|-|to)\s?)*$", re.I)


def _names(t, m):
    """Analysts, brokers and reported periods are always counts. 'N est.' is a count of forecasters where it annotates a figure already given
    ('$5.52 (11 est.)', '$0.10, 2 est.', 'from 7 estimates'); anywhere else it is the estimate itself ('beat the 445 est.')."""
    before, after = t[:m.start()], t[m.end():]
    return bool(LABEL.search(before) or SPAN.search(after) or EST.search(after) and NOTED.search(before))


def keys_of(text):
    """Number keys of a text: '4.3%', '400000', '76.47'. Years (1900-2099 with no unit) and labels like Q4 / FY2026 are not figures."""
    out = []
    t = _clean(text)
    for m in NUM.finditer(t):
        cur, n, unit, _ = m.groups(); u = (unit or '').strip().lower()
        try: v = float(n.replace(',', ''))
        except ValueError: continue
        if not u and not cur.strip('-+~−') and re.fullmatch(r'(19|20)\d\d', n): continue
        if not u and not cur and '.' not in n and ',' not in n and _names(t, m): continue
        if u in ('%', 'percent', 'pct'): out.append(f'{v:g}%')
        elif u in ('bp', 'bps') or u.startswith('basis'): out.append(f'{v:g}bp')
        elif u == 'x': out.append(f'{v:g}x')
        elif u in ('gw', 'mw'): out.append(f'{v:g}{u}')
        else: out.append(f'{v * MULT.get(u, 1):.6g}')
    return out


# --- clause words -------------------------------------------------------------------------------------------------
STOP = set('''the a an of and or to in on for from by with at as is are be was were its it this that than per vs y/y q/q yoy qoq
fy quarter quarterly quarters year years annual company expects expect expected approximately about around over under including incl
total similar reported third fourth first second now growth grow average avg prior outlook range upper lower portion compared better
worse decline declines declined new ex filed rev adjusted adj reported continue continues will would least more less up down guide
guidance full calendar fiscal period end ending base also both each other into during since through low high mid roughly nearly
same level levels flat inc corp co ltd plc press release update updates shareholders conference call transcript cfo ceo said says
expectation forecast target targets'''.split())
METRIC = {'arpu': 'arpu', 'arpa': 'arpu', 'arppu': 'arpu', 'subs': 'subs', 'subscriber': 'subs', 'connection': 'subs', 'customer': 'subs',
          'account': 'subs', 'user': 'subs', 'line': 'subs', 'adds': 'subs', 'addition': 'subs', 'add': 'subs', 'churn': 'churn',
          'margin': 'margin', 'ebitda': 'ebitda', 'ebit': 'ebit', 'operating': 'ebit', 'eps': 'eps', 'earning': 'eps', 'revenue': 'revenue',
          'sale': 'revenue', 'capex': 'capex', 'capital': 'capex', 'investment': 'capex', 'price': 'price', 'pricing': 'price', 'asp': 'price',
          'volume': 'volume', 'unit': 'volume', 'shipment': 'volume', 'delivery': 'volume', 'backlog': 'backlog', 'order': 'backlog',
          'booking': 'backlog', 'rpo': 'backlog', 'utilization': 'utilization', 'capacity': 'capacity', 'gw': 'capacity', 'mw': 'capacity',
          'fcf': 'fcf', 'cash': 'fcf', 'dividend': 'dividend', 'buyback': 'buyback', 'repurchase': 'buyback', 'tax': 'tax', 'interest': 'interest',
          'debt': 'debt', 'leverage': 'debt', 'opex': 'opex', 'expense': 'opex', 'cost': 'opex', 'share': 'share', 'gmv': 'gmv', 'night': 'volume',
          'store': 'volume', 'traffic': 'volume', 'wafer': 'volume', 'sbc': 'sbc', 'headcount': 'opex', 'gross': 'margin',
          'spread': 'price'}
SAME = {'subs': {'subs'}, 'ebitda': {'ebitda', 'margin'}, 'margin': {'margin', 'ebitda', 'ebit'}, 'ebit': {'ebit', 'margin'}}


def _words(t):
    t = str(t).lower()
    t = re.sub(r'average revenue per (?:user|unit|account|subscriber|connection)', ' arpu ', t)
    t = re.sub(r'revenue per\b.*', ' arpu', t)  # a per-unit label: its denominator is not its subject
    t = re.sub(r'\bper\b.*', '', t)
    t = re.sub(r'\bnet (add|addition|activation)', r' \1', t)
    out = []
    for w in re.findall(r'[a-z][a-z&]+', t):
        if w.endswith('ies') and len(w) > 4: w = w[:-3] + 'y'
        elif w.endswith('s') and len(w) > 3 and not w.endswith('ss'): w = w[:-1]
        if w not in STOP and len(w) > 1: out.append(w)
    return out


def split_words(t, company=()):
    ws = [w for w in _words(t) if w not in company]
    return {METRIC[w] for w in ws if w in METRIC}, {w for w in ws if w not in METRIC}


def _compatible(a, b):
    return any(x in b or SAME.get(x, set()) & b for x in a)


def targets(ri, company=()):
    """{name: (kind, metric set, subject set)} for drivers and non-driver inputs_detail rows; constants have no label.
    Segment names (model.segments) tell no driver apart, so they are left out of the subjects."""
    T = {}; seg = set()
    for g in ri.get('segments') or []:
        seg |= set(_words(g.get('name') if isinstance(g, dict) else g))
    company = set(company) | seg
    for d in ri.get('drivers') or []:
        lab = f"{re.sub(r'[(][^)]*[)]', ' ', str(d.get('label') or ''))} {str(d['id']).replace('_', ' ')}"  # a label's (...) is context
        m, s = split_words(lab, company)
        txt = ' '.join(_words(str(d.get('source') or '') + ' ' + str(d.get('derivation') or '')))
        for mw in [w for w in _words(lab) if w in METRIC]:  # "fiber arpu" in the driver's own source text: fiber is its subject too
            s |= set(re.findall(r'(\w+) ' + re.escape(mw) + r'\b', txt)) - STOP - set(METRIC) - set(company)
        T[str(d['id'])] = ('driver', m, s)
    for r in ri.get('inputs_detail') or []:
        n = str(r.get('input') or '')
        if n and not n.startswith('driver:'): T[n] = ('row', *split_words(n, company))
    return T


def bears_on(clause, comma_seg, T, company=()):
    """Drivers whose metric is the clause's and whose subject (when the clause names one) is too."""
    cm, _ = split_words(clause, company); _, cs = split_words(comma_seg, company)
    if not cm: return []
    D = [s for k, m, s in T.values() if k == 'driver']; nd = len(D) or 1
    common = {w for w in set().union(*D) if sum(w in s for s in D) * 2 > nd} if D else set()  # a segment name on most drivers tells none apart
    out = []
    for n, (k, m, s) in T.items():
        if k != 'driver' or not m or not _compatible(cm, m): continue  # rows (bridge items, multiples) are named by hand, not matched
        if not cs or (cs & s) - common or (cs & s and cs <= common): out.append(n)
    return out


def figures(text, company=()):
    """[(key, clause, comma segment)] for every figure in TEXT."""
    out = []
    for cl in re.split(r';|(?<=[a-z0-9%)"”])\.\s+(?=[A-Z"“])|\n', _clean(text)):
        segs = re.split(r'(?=,\s|\()|[):]|\s(?:and|including|incl\.)\s', cl)  # a segment keeps the comma or bracket it opens with: _names reads it
        for sg in segs:
            for k in keys_of(sg): out.append((k, cl.strip(), sg.strip()))
    return out


# --- scope ----------------------------------------------------------------------------------------------------------
def _J(p): return json.load(open(p))


def company_words(s):
    out = {s.lower()}
    try:
        import active_names
        nm = (getattr(active_names, 'NAMES', {}) or {}).get(s)
        if isinstance(nm, dict): nm = nm.get('name')
        out |= set(_words(nm or ''))
    except Exception: pass
    return out | {'at&t', 'company'}


def src_text(x):
    return ' ; '.join(str(x.get(k)) if not isinstance(x.get(k), (list, dict)) else json.dumps(x.get(k)) for k in TEXT_FIELDS if x.get(k))


def build_quotes(build):
    """Double-quoted text in a build script's docstring: what the fix says the source says (its own derivation strings are not quotes)."""
    import ast
    try: t = ast.get_docstring(ast.parse(open(build).read())) or ''
    except Exception: return ''
    q = re.findall(r'"([^"]{12,}?)"|\u201c([^\u201d]{12,}?)\u201d', t)
    return ' ; '.join(re.sub(r'\s+', ' ', a or b) for a, b in q)


def base_set(U, s):
    """(base round's sources, base reconciled set) of an update round."""
    up = os.path.join(RUNS, U, s, 'update.json')
    b = (_J(up).get('base') if os.path.exists(up) else None)
    if not b: return None, None, {}
    f = os.path.join(RUNS, b, s, 'supervisor.json')
    if not os.path.exists(f): return b, None, {}
    S = _J(f); return b, S.get('sources') or [], (S.get('model') or {}).get('reconciled_inputs') or {}


def changed_vs(ri0, ri1):
    """Drivers, constants and rows whose values differ between two sets."""
    from scoped_finish import _strip
    out = set()
    by = lambda L, k: {str(x.get(k)): _strip({kk: vv for kk, vv in x.items() if kk in ('quarters', 'years', 'base', 'value', 'values')})
                       for x in L or [] if isinstance(x, dict)}
    for k, key in (('drivers', 'id'), ('inputs_detail', 'input')):
        o, n = by(ri0.get(k), key), by(ri1.get(k), key)
        out |= {x for x in n if o.get(x) != n[x]}
    c0 = ((ri0.get('driver_build') or {}).get('quarters') or {}).get('constants') or {}
    c1 = ((ri1.get('driver_build') or {}).get('quarters') or {}).get('constants') or {}
    out |= {k for k in c1 if c0.get(k) != c1[k]}
    return out


def _nums(x):
    out = []
    if isinstance(x, bool): return out
    if isinstance(x, (int, float)): return [float(x)]
    if isinstance(x, (list, tuple)):
        for y in x: out += _nums(y)
    elif isinstance(x, dict):
        for y in x.values(): out += _nums(y)
    elif isinstance(x, str):
        out += [float(m.replace(',', '')) for m in re.findall(r'(?<![\w.])-?\d[\d,]*(?:\.\d+)?', x) if m.replace(',', '').strip('-')]
    return out


def model_numbers(ri, n):
    """(levels, pct changes) the set holds for driver / constant / row N now: its values, and y/y, q/q and year-on-year changes
    in %. A fraction driver (margins, shares) also counts x100 as a level, so 40.4% matches 0.404."""
    lv, pc = [], []
    d = next((x for x in ri.get('drivers') or [] if str(x.get('id')) == n), None)
    if d is not None:
        q = [float(v) for v in d.get('quarters') or [] if isinstance(v, (int, float))]
        y = [float(v) for v in d.get('years') or [] if isinstance(v, (int, float))]
        b = d.get('base'); lv = q + y + ([float(b)] if isinstance(b, (int, float)) else [])
        for s, lag in ((q, 4), (q, 1), ([float(b)] + y if isinstance(b, (int, float)) else y, 1)):
            pc += [(s[i] / s[i - lag] - 1) * 100 for i in range(lag, len(s)) if s[i - lag]]
    else:
        c = (((ri.get('driver_build') or {}).get('quarters') or {}).get('constants') or {}).get(n)
        if c is not None: lv = _nums(c)
        else:
            r = next((x for x in ri.get('inputs_detail') or [] if str(x.get('input')) == n), None)
            if r is not None: lv = _nums({k: v for k, v in r.items() if k in ('value', 'values', 'quarters', 'years', 'base')})
    raw = list(lv)  # the stored levels themselves (quotes_model reads one-digit tokens against these only)
    return lv, pc, raw


def quotes_model(text, mn, figure=''):
    """True when TEXT quotes one of the model's numbers to the precision written, and that number is not just the source's own
    figure repeated. A one-significant-digit token ('5%', '3') counts only in the value's own form (Kilian 2026-12-21 on
    unsourced cutoffs: "GET RID OF THEM"; was skipped under a two-digit floor): a % token against the percent values, a bare
    token against the stored level itself (no x100 fraction copy, no /1e3 or x1e3 scale), so a stray '5' is no 5% value."""
    lv, pc = mn[0], mn[1]
    raw_lv = mn[2] if len(mn) > 2 else lv  # the stored levels themselves, without model_numbers' x100 fraction copies
    fig = {k for k in keys_of(figure)}
    for m in re.finditer(r'(?<![\w.])([-+~\u2212]?)\$?(\d[\d,]*(?:\.(\d+))?)\s?(%|[kKMB]\b|bn\b)?', _clean(text)):
        sign, raw, dec, unit = m.groups(); v = float(raw.replace(',', ''))
        one = len(re.sub(r'^0+|\.', '', raw.replace(',', '')).rstrip('0') or '0') < 2  # '1', '5%': read in its own form only
        if one and unit not in (None, '%'): continue  # '$5B', '3k': no own-form level to compare (the scale is the guess)
        tol = 0.5 * 10 ** -(len(dec) if dec else 0) + 1e-9
        if unit == '%' and (f'{v:g}%' in fig) and not any(same.same_printed(abs(p), raw.replace(',', '')) for p in pc): continue
        pool = ([abs(p) for p in pc] + [abs(x) for x in lv] + [abs(x) * 100 for x in lv]) if unit == '%' else [abs(x) for x in lv] + [abs(x) / 1e3 for x in lv] + [abs(x) * 1e3 for x in lv]
        if one and unit is None: pool = [abs(x) for x in raw_lv]
        if any(same.same_rounded(x, raw.replace(',', '')) for x in pool): return True  # ours printed as the text writes it (RULES 54)
    return False


def model_hint(ri, n):
    d = next((x for x in ri.get('drivers') or [] if str(x.get('id')) == n), None)
    if d is not None: return f"years {[round(float(v), 4) for v in d.get('years') or [] if isinstance(v, (int, float))]}"
    lv = model_numbers(ri, n)[0]; return f"values {[round(v, 4) for v in lv[:8]]}"


def problems(S, scope_srcs, changed, extra_text=''):
    """Lines to refuse on. scope_srcs: [(index 1-based, source)]; changed: names that really changed."""
    ri = (S.get('model') or {}).get('reconciled_inputs') or {}
    company = company_words(S.get('symbol') or '')
    T = targets(ri, company)
    consts = set((((ri.get('driver_build') or {}).get('quarters') or {}).get('constants') or {}))
    known = set(T) | consts | {str(r.get('input')) for r in ri.get('inputs_detail') or []} | {'none'}
    tr = S.get('source_trace') or []
    urls = {x.get('url') for _, x in scope_srcs}
    bad = []
    for e in tr:
        if e.get('src') not in urls: continue
        for n, v in (e.get('drivers') or {}).items():
            n = n[7:] if n.startswith('driver:') else n
            if n not in known: bad.append(f"source_trace '{e.get('figure')}': {n} is not a driver, constant or row of the set"); continue
            if str(v).strip().lower() == 'changed':
                if n == 'none' or n not in changed: bad.append(f"source_trace '{e.get('figure')}': {n} is marked changed but did not change")
            elif n == 'none':
                if not re.search(r'\d', str(v)):
                    bad.append(f"source_trace '{e.get('figure')}': none needs the reason with a number, got '{v}'")
            elif not quotes_model(str(v), model_numbers(ri, n), e.get('figure') or ''):
                bad.append(f"source_trace '{e.get('figure')}': {n} unchanged needs a reason quoting {n}'s own model value or its y/y / q/q change "
                           f"as the set holds it now (RULES 7), got '{str(v)[:160]}'; {n} now: {model_hint(ri, n)}")
    def check(label, figs, ent):
        cover = {}
        for e in ent:
            for k in keys_of(e.get('figure') or ''): cover.setdefault(k, []).append(e)
        seen = set()
        for k, cl, sg in figs:
            if (k, cl) in seen or not split_words(cl, company)[0]: continue  # no business metric in its clause (a price, a curve point)
            seen.add((k, cl)); es = cover.get(k)
            if not es:
                hits = bears_on(cl, sg, T, company)
                bad.append(f"{label} figure {k} not traced: \"{cl[:160]}\"" + (f" (bears on {', '.join(hits)})" if hits else ''))
                continue
            named = {(n[7:] if n.startswith('driver:') else n) for e in es for n in (e.get('drivers') or {})}
            miss = [h for h in bears_on(cl, sg, T, company) if h not in named]
            if miss: bad.append(f"{label} figure {k} (\"{cl[:120]}\") bears on {', '.join(miss)}: mark each changed or give the reason with the model's number")
    for i, x in scope_srcs:
        check(f'src {i}', figures(src_text(x), company), [e for e in tr if e.get('src') == x.get('url')])
    if extra_text:  # figures the build script quotes: traced under any source the fix adds
        check('build quote', figures(extra_text, company), [e for e in tr if e.get('src') in urls])
    return bad


def scope_full(U, s, S):
    b, bsrc, bri = base_set(U, s)
    src = S.get('sources') or []
    if bsrc is None:
        new = [(i + 1, x) for i, x in enumerate(src) if b and str(x.get('date') or '') >= b]
    else:
        old = {x.get('url') for x in bsrc}
        new = [(i + 1, x) for i, x in enumerate(src) if x.get('url') not in old]
    ri = (S.get('model') or {}).get('reconciled_inputs') or {}
    return new, changed_vs(bri, ri) if bri else set(T_names(ri))


def T_names(ri):
    return {str(d['id']) for d in ri.get('drivers') or []}


def scope_fix(S0, S1, T, build=None):
    """Sources a fix adds or edits; changed = its touched drivers, rows and constants."""
    so, sn = S0.get('sources') or [], S1.get('sources') or []
    old = {x.get('url') for x in so}; bt = open(build).read() if build and os.path.exists(build) else ''
    new = [(i + 1, x) for i, x in enumerate(sn) if x.get('url') not in old or (x.get('url') and x['url'] in bt)]
    ch = set(T['drivers']) | set(T['rows']) | {str(p[3]) for p in T['paths'] if tuple(map(str, p[:3])) == ('driver_build', 'quarters', 'constants') and len(p) > 3}
    return new, ch, (build_quotes(build) if build else '')


CK = os.path.join(HERE, 'data', 'source_trace_checks')  # outside runs/: a fix refusal restores runs/U/SYM, the checker's answers stay
OK, NO = 'ok', 'no_reason'
CHECK_DO = (
    "For each entry, open the source (URL) and read the figure in context, then read the driver in the set (label, quarters, "
    "years, source, derivation). Answer ok ONLY when all hold: (1) the reason says HOW this figure does or does not move this "
    "driver (the mechanism: what the figure measures vs what the driver measures, which period, which part of the business); "
    "(2) the model number it quotes is the driver's value in the set now, for the period the figure covers; (3) that number is "
    "consistent with the figure (e.g. a model -4.9% y/y does book a company -4.3% y/y; a model 0.0% does not); (4) it is not "
    "generic ('already reflected', 'immaterial', 'no change needed', 'in the path') without saying where and by how much. "
    "Otherwise answer no_reason and say in the note what is missing or wrong. You judge the reason, you do not fix the model.")


def _rid(U, s, e, n, why): return hashlib.sha1(f"{U}|{s}|{e.get('src')}|{e.get('figure')}|{n}|{why}".encode()).hexdigest()[:12]


def _raws(S, n):
    """The driver's figures as the checker sees them, for a reason that rests on them; None for 'none' and text rows."""
    import step_check
    for k in (n, f'driver {n}', f'constant {n}'):
        if k.startswith(('driver ', 'constant ')) and (x := step_check._raw(S, k)) is not None: return [k, x]


def _same_words(a, b): return re.sub(r'[\d.,]+', '#', a) == re.sub(r'[\d.,]+', '#', b)


def _carried(U, s, S, P, st):
    """{id: the id it was answered under}: a reason found ok that now only quotes the driver's figure brought up to date (problems() holds the quote against the set), while the drivers so moved
    move the target less than the line of step_check.py, all together (Kilian 2026-12-29: the narrow fix exemption)."""
    import step_check
    res, asked = st.get('checked') or {}, st.get('asked') or {}; was, frm = {}, {}
    old = [(i, a) for i, a in asked.items() if isinstance(a, dict) and (res.get(i) or {}).get('result') == OK and a.get('held')]
    for r in P:
        if r['id'] in res: continue
        a = next(((i, a) for i, a in reversed(old) if (a['src'], a['figure'], a['driver']) == (r['src'], r['figure'], r['driver']) and _same_words(a['why'], r['why'])), None)
        if a: frm.setdefault(a[1]['held'][0], []).append((r['id'], a[0])); was[a[1]['held'][0]] = a[1]['held'][1]
    ok = step_check.stands(U, s, S, was) if was else set()
    return {new: i for k, X in frm.items() if k in ok for new, i in X}


def _in_use(U, s, S, P):
    """The ids of reasons the set in use gives in the same words, its figures aside, while the drivers so moved since move the target less than the line of step_check.py, all together: its own build ended with them."""
    import step_check
    live = step_check._saved(U, s) if P and step_check.finished(U, s) else None
    if not live: return set()
    at, was = {}, {}
    for e in live.get('source_trace') or []:
        for n, v in (e.get('drivers') or {}).items(): at.setdefault((e.get('src'), e.get('figure'), n), []).append(str(v))
    E = [(r['id'], x[0] if (x := _raws(live, r['driver'])) else None, x) for r in P if any(_same_words(v, r['why']) for v in at.get((r['src'], r['figure'], r['driver']), []))]
    was = {k: x[1] for _, k, x in E if k}; ok = step_check.stands(U, s, S, was) if was else set()
    return {i for i, k, _ in E if k is None or k in ok}


def remember(U, s):
    """Reasons answered before they kept their driver's figures get them from a saved set that gives the same reason (step_check.py remember)."""
    import step_check
    st = _J(_store(U, s)) if os.path.exists(_store(U, s)) else {}; A = st.get('asked') or {}; lack = {i for i, a in A.items() if not (isinstance(a, dict) and a.get('held')) and i in (st.get('checked') or {})}; out = []
    for X in step_check.past(U, s) if lack else []:
        for e in X.get('source_trace') or []:
            for n, v in (e.get('drivers') or {}).items():
                i = _rid(U, s, e, n, str(v))
                if i in lack and (x := _raws(X, n)): A[i] = dict(src=e.get('src'), figure=e.get('figure'), driver=n, why=str(v), held=x); lack.discard(i); out.append(f"reason {i}")
    if out: json.dump(st, open(_store(U, s), 'w'), indent=1)
    return out


def _store(U, s): return os.path.join(CK, f'{U}_{s}.json')


def _round_done(U, s, st):
    """A checker has answered for this build."""
    import step_check
    b0 = step_check.since(U, s); return any(str(x.get('utc') or '') > b0 for x in (st.get('checked') or {}).values())


def reasons(U, s, S, scope_srcs):
    """Every unchanged reason (and every 'none' reason) on a source in scope: [dict(id, src, figure, driver, why)]."""
    urls = {x.get('url') for _, x in scope_srcs}; out = []
    for e in S.get('source_trace') or []:
        if e.get('src') not in urls: continue
        for n, v in (e.get('drivers') or {}).items():
            if str(v).strip().lower() != 'changed': out.append(dict(id=_rid(U, s, e, n, str(v)), src=e.get('src'), figure=e.get('figure'), driver=n, why=str(v)))
    return out


def apply_results(U, s):
    """Consume the checker's result files (CK/U_SYM_result*.json: {"results": [{id, result, note}]}) into CK/U_SYM.json."""
    import glob, datetime as dt
    os.makedirs(CK, exist_ok=True); st = _J(_store(U, s)) if os.path.exists(_store(U, s)) else {}
    asked = st.get('asked') or {}; res = st.setdefault('checked', {})
    for f in sorted(glob.glob(os.path.join(CK, f'{U}_{s}_result*.json'))):
        try: R = _J(f)
        except ValueError: R = {}
        for r in (R.get('results') if isinstance(R, dict) else R) or []:
            i = str(r.get('id'))
            if i in asked and r.get('result') in (OK, NO):
                res[i] = dict(result=r['result'], note=str(r.get('note') or '')[:400], utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'))
        os.remove(f)
    json.dump(st, open(_store(U, s), 'w'), indent=1)
    return st


def first_batch(U, s, S0, S1):
    """For step_check.py brief: this check's questions go out beside the other readers of the build's one round. (figures to trace first, the refusal line that names the brief or None)."""
    import scoped_finish
    new, ch, _ = scope_fix(S0, S1, scoped_finish.touched(S0, S1))
    if not new: return [], None
    bad = problems(S1, new, ch)
    return (bad, None) if bad else ([], next((l for l in reason_check(U, s, S1, new, batch=True) if 'not yet checked' in l), None))


def reason_check(U, s, S, scope_srcs, batch=False):
    """Refusal lines until an independent checker has answered ok on every reason. A rejected reason refuses with the
    checker's note until it is rewritten. One round of checkers a build: a reason written after it is read by nobody. No override."""
    P = reasons(U, s, S, scope_srcs)
    if not P: return []
    st = apply_results(U, s); res = dict(st.get('checked') or {}); res.update({n: res[i] for n, i in _carried(U, s, S, P, st).items()})
    bad = [f"reason REJECTED by the independent checker: '{r['figure']}' -> {r['driver']}: '{r['why'][:140]}'. Checker: {res[r['id']]['note']}"
           for r in P if (res.get(r['id']) or {}).get('result') == NO]
    todo = [r for r in P if r['id'] not in res]; near = _in_use(U, s, S, todo); todo = [r for r in todo if r['id'] not in near]
    import step_check
    own = _round_done(U, s, st)
    if todo and (own or step_check.round_done(U, s)):  # its own checker or the build's other readers have answered: one round of checkers a build, then done (Kilian 2026-12-29: "i told you one round and done what is this"): only what that round was asked and never answered is still out
        asked = st.get('asked') or {}; was = [(asked[i], x) for i, x in (st.get('checked') or {}).items() if x.get('result') == NO and isinstance(asked.get(i), dict)]
        for r in todo:
            x = next((x for a, x in was if (a['src'], a['figure'], a['driver']) == (r['src'], r['figure'], r['driver']) and _same_words(a['why'], r['why'])), None)
            if x: bad.append(f"reason REJECTED by the independent checker, and only its figures changed since: '{r['figure']}' -> {r['driver']}: '{r['why'][:140]}'. Checker: {x['note']}")
        late = [r for r in todo if not ((own or st.get('batch')) and r['id'] in asked and r['id'] in (st.get('first') or []))]; todo = [r for r in todo if r not in late]
        if late: print(f"{len(late)} source reason(s) written after the one round, read by nobody (code checked each against the model's number); tell Kilian in one line")
    if todo:
        import project_rules
        src = {x.get('url'): x for x in S.get('sources') or []}
        ri = (S.get('model') or {}).get('reconciled_inputs') or {}
        lab = {str(d.get('id')): d.get('label') for d in ri.get('drivers') or []}
        b = os.path.join(CK, f'brief_{U}_{s}.md')
        open(b, 'w').write(
            f"INDEPENDENT CHECK of source-trace reasons (RULES 7): {s} round {U}. You must not be the agent that wrote these reasons.\n\n"
            + CHECK_DO + f"\n\nSet: {step_check._rd(U, s)}/supervisor.json (model.reconciled_inputs).\n\nReasons to check ({len(todo)}):\n"
            + '\n'.join(f"- [{r['id']}] source: {str((src.get(r['src']) or {}).get('title'))[:200]} <{r['src']}>\n  figure: {r['figure']}\n"
                        f"  driver: {r['driver']} ({lab.get(r['driver'], 'constant / row')}); now {model_hint(ri, r['driver'])}\n  REASON: {r['why']}" for r in todo)
            + f"\n\nWrite {CK}/{U}_{s}_result_<n>.json: {{\"results\": [{{\"id\": \"<id>\", \"result\": \"ok\" | \"no_reason\", \"note\": \"what the source and set show\"}}, ...]}}, "
              "one entry per id. Change nothing else.\n\n" + project_rules.text(short=True))
        st['asked'] = {**(st.get('asked') or {}), **{r['id']: dict(src=r['src'], figure=r['figure'], driver=r['driver'], why=r['why'], held=_raws(S, r['driver'])) for r in todo}}; st['first'] = [r['id'] for r in todo]; st['batch'] = batch or bool(st.get('batch') and own); json.dump(st, open(_store(U, s), 'w'), indent=1)
        bad.append(f"{len(todo)} reason(s) not yet checked: launch one independent checker agent (a subagent, never the agent that wrote "
                   f"them; thread-guard refuses a result written by the thread itself) on {b}; it writes {CK}/{U}_{s}_result_1.json. Then run this step again.")
    return bad


def refuse(U, s, step):
    """Full-update scope (gate, finish)."""
    S = _J(os.path.join(RUNS, U, s, 'supervisor.json'))
    if not os.path.exists(os.path.join(RUNS, U, s, 'update.json')): return
    new, ch = scope_full(U, s, S)
    bad = problems(S, new, ch) or reason_check(U, s, S, new)
    if bad:
        sys.exit(f'REFUSED (source trace, RULES 7, {step}): {s} {U}: {len(bad)} problem(s) tracing new sources to every driver they bear on:\n  '
                 + '\n  '.join(bad[:60]) + (f'\n  ... {len(bad) - 60} more' if len(bad) > 60 else '')
                 + f'\nTrace each in supervisor.json source_trace (python3 {HERE}/source_trace.py add U SYM URL "FIGURE" DRIVER=changed|"how the figure does or does not move it, with the model\'s number"). No override.')


def fix_findings(U, s, S0, S1, build, T):
    """For scoped_finish.run: refusal lines of a fix (the build is undone on any; checker answers are kept outside the round)."""
    new, ch, q = scope_fix(S0, S1, T, build)
    if not new: return []
    return problems(S1, new, ch, q) or reason_check(U, s, S1, new)


def add(U, s, url, fig, pairs):
    p = os.path.join(RUNS, U, s, 'supervisor.json'); S = _J(p)
    if url not in {x.get('url') for x in S.get('sources') or []}: sys.exit(f'{url} is not a source of runs/{U}/{s}')
    d = {}
    for kv in pairs:
        k, _, v = kv.partition('='); d[k.strip()] = v.strip()
    tr = [e for e in S.get('source_trace') or [] if not (e.get('src') == url and keys_of(e.get('figure') or '') == keys_of(fig))]
    tr.append(dict(src=url, figure=fig, drivers=d)); S['source_trace'] = tr
    json.dump(S, open(p, 'w'), indent=1); print(f'source_trace: {fig} -> {d}')


def main(a):
    if len(a) >= 3 and a[0] == 'check': refuse(a[1], a[2], 'check'); print('source trace: clean'); return
    if len(a) >= 3 and a[0] == 'figures':
        U, s = a[1], a[2]; S = _J(os.path.join(RUNS, U, s, 'supervisor.json')); company = company_words(s)
        new, ch = scope_full(U, s, S); q = build_quotes(a[3]) if len(a) > 3 else ''
        if len(a) > 3:
            bt = open(a[3]).read(); new = [(i + 1, x) for i, x in enumerate(S.get('sources') or []) if x.get('url') and x['url'] in bt] or new
        T = targets((S.get('model') or {}).get('reconciled_inputs') or {}, company)
        for i, x in new:
            print(f"src {i} {str(x.get('title'))[:120]}")
            for k, cl, sg in figures(src_text(x) + ' ; ' + q, company):
                print(f"  {k:>12}  bears on {bears_on(cl, sg, T, company) or '-'}  | {cl[:110]}")
        for l in problems(S, new, ch, q): print('OPEN', l)
        return
    if len(a) >= 6 and a[0] == 'add': add(a[1], a[2], a[3], a[4], a[5:]); return
    print(__doc__); sys.exit(1)


if __name__ == '__main__':
    main(sys.argv[1:])

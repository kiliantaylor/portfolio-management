"""Alternatives follow the booked build: a judgment alternative that restates a booked series is checked against the booked
values it was built on, by code (Kilian 2026-11-25: "diagnose why this happened and don't let it happen again").

What went wrong (NVDA): 25 `acie` alternatives store the WHOLE FY28-FY29 quarter series as typed values
(drivers[id=acie].quarters[8:16]), although most of them only change FY29: their FY28 quarters were a copy of the booked FY28
quarters, and their FY29 quarters were built on the booked FY29 ("+$40B", "four of seven sites: +$18B"). On 2026-11-23 01:34Z
Kilian's Lordstown-date pick moved the booked series (FY28 278,661 -> 283,994, FY29 381,719 -> 376,386). Nothing connected the
alternatives to the values they had copied, so none was rebuilt: they kept the 11-17 series through three finished rounds, and the
11-24 'Other' region re-base (x0.978) scaled the stale copy. Australia "+$40B" had become +$44.3B, and every such alternative was
sized on a FY28 the booked set no longer has (about 0.9 point through the supply floor).

Now every typed series patch carries a stamp `base_at[path] = {booked, patch, labels}`: the booked values it was built on.
`follow` (run by judgment_check.py size and the pre-gate self-check, before anything is sized):
  - an element the patch copied from the booked series (equal to the stamped booked value) FOLLOWS the booked series: code
    rewrites it when the booked value moves, so a copy can never go stale;
  - an element the alternative typed itself is FINE, and never flagged, when the alternative's own build text states the figure
    (each quarter's value, or the fiscal year's total or average: "0.73 every FY27-FY29 quarter", "FY28 $7.344B", "59.45% held"):
    it is the source's level, right whatever the booked build is;
  - any other typed element is a number worked out by hand from the booked build. When the booked value under it has moved since
    the stamp while the patch stayed as it was (or was only multiplied through by one factor), it is OUTDATED: reported as
    `alt-base-moved` and refused by judgment_check.check before round 1 and at finish, until the patch is rebuilt on today's
    booked values. There is no way to explain it away (Kilian 2026-11-25: "if numbers are fine they shouldn't be flagged and if
    they are outdated or otherwise incorrect they should be flagged it is that simple");
  - a rewritten patch is stamped on today's booked values.
  CUT 3 (Kilian card 2026-12-15 'All three (4, 5, 6)', usage): an OUTDATED element is no longer refused: it is rebased by its
  ratio to the booked value it was built on (value x booked now / booked then) and reported as followed. Only a sign change or a
  zero booked value is still `alt-base-moved`.
A patch written as `scale` or `add` (judgment_check._op) carries no copy and follows the booked build by itself: use those for
any alternative defined relative to the booked build, and type values only for the quarters a source gives a level for.
A set seen for the first time is stamped from the name's earlier rounds (runs/*/SYM/supervisor.json, oldest first), so a copy
that went stale before this check existed is found too.

Scope: typed (`value`) list patches whose path holds a booked numeric list of the same length. Single numbers are levels by
construction and are not stamped; a rule driver's factor is computed by its rule (rule_drivers.py).

    python3 alt_base.py show D SYM                       what would be followed / is refused (no write)
    python3 alt_base.py follow D SYM                     write it (then re-size: judgment_check.py size, which also runs this)
Tests: test_alt_base.py
"""
import copy, datetime as dt, glob, json, math, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
sys.path.insert(0, HERE)
import same
KINDS = ('alternatives', 'rejected_alternatives')


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _path(D, s): return os.path.join(RUNS, D, s, 'supervisor.json')
def _RI(d): return ((d or {}).get('model') or {}).get('reconciled_inputs') or {}
def _now(): return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def _get(RI, path):
    """The booked value at a patch path (same grammar as judgment_check._apply), or None."""
    import judgment_check as JC
    cur = RI
    try:
        for s in path.split('.'):
            k, sel = JC._seg(s)
            cur = cur[k]
            for x in sel:
                if ':' in x:
                    a, b = x.split(':', 1); cur = cur[(int(a) if a else 0):(int(b) if b else len(cur))]
                elif '=' in x:
                    kk, v = x.split('=', 1); hit = [y for y in cur if isinstance(y, dict) and str(y.get(kk)) == v]
                    if len(hit) != 1: return None
                    cur = hit[0]
                else: cur = cur[int(x)]
    except (KeyError, IndexError, TypeError, ValueError): return None
    return cur


def _nums(v): return isinstance(v, list) and len(v) >= 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)


def _eq(x, y):
    """The same figure as written: both print the same at the coarser one's decimals (64282.8 is a copy of 64282.75). RULES 54."""
    return same.same_printed(x, y)


def _eqs(a, b): return len(a) == len(b) and all(_eq(x, y) for x, y in zip(a, b))


def _factor(new, old):
    """r when `new` is `old` multiplied through by one factor r (a hand re-base), else None. r = 1 is 'unchanged'."""
    rs = sorted(n / o for n, o in zip(new, old) if o)
    if len(rs) != len(new) or not rs: return None
    r = rs[len(rs) // 2]
    # exact: some one factor prints every new figure at its own written decimals (the factors that do form an interval)
    lo, hi = -math.inf, math.inf
    for n, o in zip(new, old):
        h = 0.5 * 10.0 ** -same.decimals(n)
        a, b = sorted(((n - h) / o, (n + h) / o))
        lo, hi = max(lo, a), min(hi, b)
    if lo > hi: return None
    r = min(max(r, lo), hi)
    return r if all(same.same_rounded(r * o, repr(float(n)) if not isinstance(n, int) else str(n)) for n, o in zip(new, old)) else None


TOK = re.compile(r'(?<![\w.])\$?(\d[\d,]*(?:\.\d+)?)\s*(%|[BbMmKk]\b|bn\b|billion|million)?')
SCALES = (1.0, 100.0, 0.001, 1000.0, 1e-6, 1e6)   # as typed; a share written as a percent; millions written in billions and back


def figures(text):
    """Figures a build text states, as (value, decimals, significant digits)."""
    out = []
    for m in TOK.finditer(re.sub(r'\[src[^\]]*\]|\b(?:FY|CY|Q[1-4] ?(?:FY|CY)?)\d{2,4}\b|\b20\d\d(?:-\d\d){1,2}\b', ' ', str(text or ''))):
        s = m.group(1).replace(',', '')
        sig = len(s.replace('.', '').lstrip('0'))
        if sig >= 2: out.append((float(s), len(s.split('.')[1]) if '.' in s else 0, sig))
    # a product or quotient the text writes out ("52.6 / 125.05", "1,330) x 0.60%") states its result, to four significant digits
    num = r'\$?(\d[\d,]*(?:\.\d+)?)\s*(%?)'
    for m in re.finditer(num + r'\)?\s*([/x×*])\s*\(?' + num, str(text or '')):
        p_, q_ = (float(m.group(i).replace(',', '')) / (100 if m.group(i + 1) else 1) for i in (1, 4))
        if q_ == 0 and m.group(3) == '/': continue
        r = p_ / q_ if m.group(3) == '/' else p_ * q_
        if r > 0: out.append((float(f'{r:.4g}'), max(0, 3 - int(__import__('math').floor(__import__('math').log10(r)))), 4))
    return out


def stated(x, F, sig=3):
    """True when the build text states x: some figure of at least `sig` significant digits equals x at the figure's own
    rounding (0.5945 = '59.45%', 7344 = '$7.344B'). A two-digit figure ('65%', '0.73') only identifies a flat level (sig=2)."""
    if x == 0: return True
    for v, dec, sg in F:
        if sg < sig: continue
        for sc in SCALES:
            y = abs(x) * sc
            xd = max(0, same.decimals(x) - round(math.log10(sc)))   # decimals x carries once scaled
            if same.same_printed(y, v, min(dec, xd)): return True   # both printed at the coarser of the two roundings (RULES 54)
    return False


def groups(path, n, lab):
    """Index groups of a patch's elements by fiscal year (from the quarter labels), or one group when there are no labels."""
    m = re.search(r'\[(\d*):(\d*)\]$', path); off = int(m.group(1)) if m and m.group(1) else 0
    G = {}
    for i in range(n):
        y = re.search(r'(?:FY|CY)\s?(\d{4})', lab[off + i]) if m and off + i < len(lab) else None
        G.setdefault(y.group(1) if y else '', []).append(i)
    return list(G.values())


def levels(a, pt, lab):
    """Indices of the typed values that the alternative's own build text states (source levels: right whatever the booked build is).
    A fiscal year's quarters count as stated when the text gives each quarter's value, their sum, or their mean."""
    F = figures(a.get('build')); v = pt['value']; out = set()
    for g in groups(pt['path'], len(v), lab):
        x = [v[i] for i in g]
        flat = all(_eq(q, x[0]) for q in x)
        if (flat and stated(x[0], F, 2)) or all(stated(q, F) for q in x) or stated(sum(x), F) or stated(sum(x) / len(x), F): out.update(g)
    return out


def _rule_factor_paths(RI):
    try:
        import rule_drivers
        return {f'drivers[id={x["id"]}].' for x in rule_drivers.rule_drivers(RI)}
    except Exception: return set()


def patches(RI, a, skip=()):
    """[(patch dict, booked list)] for the typed series patches of an alternative that restate a booked numeric series."""
    out = []
    for pt in a.get('patch') or []:
        p = str(pt.get('path') or '')
        if 'value' not in pt or not _nums(pt['value']) or any(p.startswith(x) for x in skip): continue
        b = _get(RI, p)
        if _nums(b) and len(b) == len(pt['value']): out.append((pt, b))
    return out


def _labels(RI): return list((RI.get('quarters') or {}).get('labels') or [])


def advance(st, pv, cb, labels):
    """One step of a stamp: st (or None) seen against today's patch values pv and booked values cb.
    Returns (stamp, how) with how in new | kept | rescaled | rewritten."""
    if not st or st.get('labels') != labels or len(st.get('booked') or []) != len(pv) or len(st.get('patch') or []) != len(pv):
        return dict(booked=list(cb), patch=list(pv), labels=labels), 'new'  # first sight, or the quarter grid rolled
    if _eqs(pv, st['patch']): return st, 'kept'
    r = _factor(pv, st['patch'])
    if r is not None:  # multiplied through by one factor: the same build in new units, still on the stamped booked values
        return dict(st, booked=[x * r for x in st['booked']], patch=list(pv), rescaled=round(r, 6)), 'rescaled'
    return dict(booked=list(cb), patch=list(pv), labels=labels), 'rewritten'


def settle(st, pt, cb, lev=(), write=True):
    """Compare a stamp with today's booked values. Copied elements follow (patch rewritten when `write`); returns
    (followed indices, moved indices). moved = typed by the alternative, not stated in its build text (`lev` = the stated
    ones), and the booked value has moved under it since the stamp: a number worked out from a build that no longer exists."""
    pv = pt['value']; fol = []; mov = []
    for i, (sb, c, v) in enumerate(zip(st['booked'], cb, pv)):
        if _eq(sb, c): continue
        if _eq(v, sb): fol.append(i)
        elif i in lev: st['booked'][i] = c   # a stated source level: fine on any booked build
        elif sb and c and (c > 0) == (sb > 0): fol.append(i); st.setdefault('rebased', []).append(i)  # cut 3 (Kilian card 2026-12-15 'All three
        # (4, 5, 6)', usage): a hand-worked element is kept as its change against the booked value it was built on (v / sb) and rides
        # the booked path, so a reshaped booked path never forces rebuilding every alternative on it
        else: mov.append(i)
    if fol and write:
        for i in fol:
            pv[i] = cb[i] if _eq(pv[i], st['booked'][i]) else pv[i] * cb[i] / st['booked'][i]; st['booked'][i] = cb[i]
        st['patch'] = list(pv)
    return fol, mov


def _key(it, a): return (str(it.get('item')), re.sub(r'\s*\[re-?based.*$', '', str(a.get('build') or ''), flags=re.I | re.S)[:60].strip().lower())


def history(D, s):
    """Earlier rounds' sets of this name, oldest first (rounds dated before D that still hold a supervisor.json)."""
    out = []
    for p in sorted(glob.glob(os.path.join(RUNS, '*', s, 'supervisor.json'))):
        r = os.path.basename(os.path.dirname(os.path.dirname(p)))
        if re.fullmatch(r'\d{4}-\d\d-\d\d', r) and r < D: out.append((r, p))
    return out


def seed(D, s, need):
    """Stamps for alternatives seen for the first time, replayed through the name's earlier rounds.
    need = {(item, build key, path)}. Returns {(item, build key, path): stamp}."""
    S = {}
    if not need: return S
    for r, p in history(D, s):
        d = _j(p)
        RI = _RI(d)
        if not RI: continue
        lab = _labels(RI); skip = _rule_factor_paths(RI)
        for it in d.get('judgment_alternatives') or []:
            for kind in KINDS:
                for a in it.get(kind) or []:
                    for pt, b in patches(RI, a, skip):
                        k = _key(it, a) + (pt['path'],)
                        if k not in need: continue
                        st, how = advance(S.get(k), pt['value'], b, lab)
                        if how in ('new', 'rewritten'): st['round'] = r
                        S[k] = copy.deepcopy(st)
    return S


def follow(d, D=None, s=None, write=True):
    """Stamp, follow and report on the set d (edited in place when `write`). Returns
    dict(followed=[...], moved=[...], stamped=n): each entry {item, aid, build, path, quarters, was, now, since}."""
    RI = _RI(d); rep = dict(followed=[], moved=[], stamped=0)
    if not RI: return rep
    lab = _labels(RI); skip = _rule_factor_paths(RI); rows = []
    for it in d.get('judgment_alternatives') or []:
        for kind in KINDS:
            for a in it.get(kind) or []:
                for pt, b in patches(RI, a, skip): rows.append((it, a, pt, b))
    need = {_key(it, a) + (pt['path'],) for it, a, pt, b in rows if pt['path'] not in (a.get('base_at') or {})}
    S = seed(D, s, need) if D and s else {}
    for it, a, pt, b in rows:
        if not write: a = copy.deepcopy(a); pt = next(x for x in a['patch'] if x.get('path') == pt['path'] and 'value' in x)
        B = a.setdefault('base_at', {}); p = pt['path']
        st0 = B.get(p) or S.get(_key(it, a) + (p,))
        st, how = advance(copy.deepcopy(st0) if st0 else None, pt['value'], b, lab)
        if how == 'new' or p not in B: rep['stamped'] += 1
        if how in ('new', 'rewritten'): st['round'] = D or st.get('round')
        fol, mov = settle(st, pt, b, levels(a, pt, lab), write=True)
        B[p] = st
        m = re.search(r'\[(\d*):(\d*)\]$', p); off = int(m.group(1)) if m and m.group(1) else 0
        qn = lambda ix: [lab[off + i] if m and off + i < len(lab) else f'[{i}]' for i in ix]
        row = dict(item=str(it.get('item')), aid=a.get('aid'), build=str(a.get('build') or '')[:70], path=p, since=st.get('round'))
        if fol: rep['followed'].append(dict(row, quarters=qn(fol)))
        if mov: rep['moved'].append(dict(row, quarters=qn(mov), built_on=[round(st['booked'][i], 4) for i in mov], booked_now=[b[i] for i in mov]))
    # drop stamps whose patch is gone
    if write:
        for it in d.get('judgment_alternatives') or []:
            for kind in KINDS:
                for a in it.get(kind) or []:
                    live = {pt.get('path') for pt in a.get('patch') or []}
                    for p in [p for p in (a.get('base_at') or {}) if p not in live]: del a['base_at'][p]
                    if a.get('base_at') == {}: del a['base_at']
    return rep


def problems(d, D=None, s=None):
    """judgment_check.check rows: alternatives whose own typed values sit on booked values that have since moved."""
    V = []
    for r in follow(copy.deepcopy(d), D, s, write=True)['moved']:
        V.append(dict(rule='alt-base-moved', where=f"{r['item']}: {r['build']}",
                      why=f"{r['path']} was built on booked values that have since moved ({', '.join(r['quarters'][:4])}{' ...' if len(r['quarters']) > 4 else ''}: "
                          f"built on {r['built_on'][:4]}, booked now {r['booked_now'][:4]}; stamped in round {r['since']}): rebuild the patch on today's booked values "
                          f"(a `scale` or `add` patch follows the booked build by itself). Typed values are fine, and never flagged, when the "
                          f"build text states them (each quarter, or the year's total or average, as the source gives it) (alt_base.py)"))
    return V


def lines(rep):
    L = []
    if rep['followed']:
        L.append(f"alternatives: {len(rep['followed'])} patch(es) had quarters copied from the booked series; they now follow it")
        for r in rep['followed']: L.append(f"  - {r['item']}: {r['build']}: {', '.join(r['quarters'])}")
    if rep['moved']:
        L.append(f"alternatives: {len(rep['moved'])} patch(es) sit on booked values that have moved (alt-base-moved, refused until rebuilt)")
        for r in rep['moved']: L.append(f"  - {r['item']}: {r['build']}: {', '.join(r['quarters'])} (stamped in round {r['since']})")
    return L


if __name__ == '__main__':
    import cli_words; cli_words.only('show|follow D SYM')
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] in ('show', 'follow'):
        p = _path(a[1], a[2]); d = _j(p)
        if not d: sys.exit(f'no set at {p}')
        rep = follow(d, a[1], a[2], write=a[0] == 'follow')
        if a[0] == 'follow': json.dump(d, open(p, 'w'), indent=1)
        print('\n'.join(lines(rep) or ['alternatives: every typed series patch sits on today\'s booked values']))
        sys.exit(1 if rep['moved'] else 0)
    else: sys.exit(__doc__)

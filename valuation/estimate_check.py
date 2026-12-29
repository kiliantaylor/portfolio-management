"""Estimate, don't zero (RULES 46). Kilian 2026-12-09, NFLX card B option "Licensed at the balance's +2.7%": "no 2027
live-rights growth is counted because none is sized by a source" -> "you should be estimating live rights growth!! this is the
llm forecasting part of the exercise!!" and "never leave an item like this unsized because there is no source for it yet, this
should fail loudly, be reported to me, and fixed."

A known component of the business (a deal, a price rise, a segment, a growth item) is never left at zero, dropped or held flat
because no source sizes it yet. The modeler estimates it from what is known (signed deals and their schedules, filed history,
peers, management statements, outside forecasts) and says how; the estimate is then a judgment driver like any other.

What this script refuses:
  no-estimate (wording)  a sentence that leaves an item out or at zero for lack of a source:
                 strong   "no source sizes", "none is sized", "not sized (yet)", "unsized", "left (it) at zero", "assumed (to be) zero",
                          "set to zero", "treated as zero", "not estimated", "no estimate (is) made", "not modeled", "not yet modeled"
                 weak     "not counted", "left out", "excluded", "omitted", "ignored", "not included", "no ... is counted / booked /
                          included / modeled", "carries no", "nothing for" ... ONLY when the same sentence gives a no-source reason
                          ("no source", "no figure / data / disclosure was found", "not disclosed", "undisclosed", "none found",
                          "not public", "no guidance", "unknown", "not yet sized").
                 Negated wording ("never left at zero", "not left out"), quoted text, a derivation's history after "BEFORE:" /
                 "PREVIOUS:", and an accounting exclusion with no no-source reason ("one-time charge not counted in non-GAAP
                 EPS") are skipped.
  no-estimate-zero (numbers)  a driver / driver_build constant / inputs_detail row that is not `reported` and whose forecast
                 periods are all 0 or missing while its reported periods are not: a known component dropped.
  no-estimate-flat (numbers)  a non-rate driver whose every forecast year is the same level while its reported years moved, with no
                 sourced reason in its derivation (a URL or src id in the sentence that says why it is flat).

Where it runs (no override: reword by estimating the item, never by hiding it):
  model text      forecast_lint.lint() -> name_update.py gate / finish refuse, run_digest.py gate-merge fails the row
                  (result `unsupported`), rules_check.py (buys on rounds dated from 2026-12-10).
  alternatives and cards  judgment_check.check() (gate, finish): judgment_alternatives booked / build / why_none / rejected and
                  every judgment_calls_for_kilian context, question, option reasoning, recommendation and why.
  posted cards    thread-guard card_check.py hook (the decision card and its context message) via phrases().
  nightly         routines/nightly_audit.py: every current set swept (all_()); a hit is a morning-audit FAIL, posted to Kilian.

    python3 estimate_check.py round D SYM     problems for runs/D/SYM/supervisor.json (model, alternatives, cards); exit 1 if any
    python3 estimate_check.py all [D]         every name's current set -> data/estimate_check.json and a summary; exit 1 if any
    python3 estimate_check.py text "..."      the wording check on one string"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
SINCE = '2026-12-09'
BUY_FROM = '2026-12-10'  # rules_check.py: buys refused on rounds dated from here (older live sets are swept and fixed now)

STRONG = [r"\bnone (?:is|are|was|were) (?:yet )?sized\b", r"\b(?:is|are|was|were|left|still|yet|stays?) (?:not|un)[ -]?sized\b", r"\bnot (?:yet )?sized\b",
          r"\bunsized\b", r"\bbut no (?:outside |public )?source (?:yet )?sizes\b", r"\bno (?:outside |public )?source (?:yet )?sizes (?:it|them|this|that)\s*[.;)]?\s*$"]
OMIT = [r"\b(?:is|are|was|were|be|been)\s+(?:not|never)\s+(?:counted|included|booked|added|modell?ed|forecast|estimated)\b",
        r"\bnot (?:yet )?(?:counted|included|booked|modell?ed|forecast|estimated)\b", r"\bleft (?:out|aside|off)\b", r"\b(?:excluded|omitted|ignored)\b",
        r"\bexclud(?:es|ing)\b", r"\bomit(?:s|ting)?\b", r"\bno [\w$%.,'\- ]{1,60}? (?:is|are|was|were) (?:counted|booked|included|modell?ed|added|assumed)\b",
        r"\bcarr(?:y|ies) no\b(?! (?:value|effect|weight|target effect)\b)", r"\bnothing (?:is |was )?(?:booked|counted|added|included) for\b", r"\b(?:at|to) (?:zero|0|nil)\b(?!\s*[.,]\d)",
        r"\bassum(?:e|es|ed|ing) (?:to be )?(?:zero|0|nil|nothing|none)\b(?!\s*[.,]\d)", r"\bnone booked\b", r"\bno further (?:share )?(?:gain|growth|share|rise|increase)s?\b",
        r"\b(?:held|holds?|kept|stays?) (?:flat|at the (?:FY\s?'?\d{2,4}|\d{4}|same|current|reported) level)\b", r"\bwithout (?:an? )?estimate\b"]
NOSRC = re.compile(r"\bno (?:outside |public |published |company |filed )?(?:source|data|disclosure|guidance)s?\b(?! (?:says|shows|supports))"
                   r"|\bno [\w$%.,'\- ]{1,40}? (?:figure|number|data|disclosure|source|estimate|breakdown|split) (?:was |is |has been |were )?(?:found|given|published|disclosed|available)"
                   r"|\b(?:not|never) (?:yet )?(?:disclosed|broken out|quantified|sized)\b|\bundisclosed\b|\bnone (?:was |were )?found\b|\bunsized\b"
                   r"|\bno (?:steady|stable|clear|consistent|usable) (?:sign|size|pattern|trend|level)\b"  # source: AMAT 12-21 "no steady sign or size" left other income at zero (Kilian 12-21 "why was this not brought up")
                   r"|\bnot public\b|\bno way to size\b|\bcannot be sized\b|\bcan't be sized\b|\bfor lack of (?:a |any )?(?:source|data|figure)|\black(?:s|ing)? (?:a |any )?(?:source|data|figure)", re.I)
ALT_ONLY = re.compile(r"^\W*(?:\w+\W+){0,6}?(?:sized|estimated|run|tested) (?:only )?as an? (?:alternative|side test|option)\b", re.I)  # an alternative is not the path (AMAT 12-21)
ESTIMATED = re.compile(r"\b(?:estimat(?:e|ed|es|ing)\b(?! (?:is|was) (?:made|booked))|sized (?:it )?(?:at|from|by|as)\b|sizes it at|we size|the set sizes|is sized as)", re.I)
NEG = re.compile(r"\b(?:never|not|no longer|rather than|instead of|don't|do not|must not|isn't|aren't)\b(?:\s+\w+){0,3}\s*$", re.I)
GATE_WORD = re.compile(r"\b(?:cited|listed|found) but unsized\b|\bunsized (?:alternative|option|card)s?\b|\bre-?run judgment_check\b", re.I)
HISTORY = re.compile(r"\b(?:BEFORE|PREVIOUS|PRIOR VERSION|EARLIER|WAS)\b\s*(?:\([^)]{0,120}\))?\s*:")
QUOTE = re.compile(r"(?:(?<=^)|(?<=[\s(\[:]))[\"'\u2018\u201c][^\"\u201d\u2019]{3,400}?[\"'\u2019\u201d](?![A-Za-z])")
STRONG_RE = [re.compile(p, re.I) for p in STRONG]; OMIT_RE = [re.compile(p, re.I) for p in OMIT]
RATE_UNIT = re.compile(r'%|pct|percent|rate|ratio|margin|share|mix|x\b|multiple|yield|days|months|years|bps', re.I)
CITE = re.compile(r'\bsrcs?\.?\s*#?\d|https?://|\bsource_ids?\b', re.I)
WHY = "estimate the item from what is known (signed deals and their schedules, filed history, peers, management statements, outside forecasts) with a reasoned, cited figure; never leave it out, at zero or flat because no source sizes it (RULES 46, Kilian 2026-12-09)"


def _j(p, d=None):
    try: return json.load(open(p))
    except Exception: return d


def _sentences(t):
    """Sentences of t; a break inside brackets is not a sentence end, so a reason in brackets stays with its item (AMAT 12-21)."""
    out, last, depth = [], 0, 0
    t = t or ''
    for m in re.finditer(r'[(\[]|[)\]]|(?<=[.;!?])\s+(?=[A-Z(\[])|\n+', t):
        g = m.group(0)
        if g in '([': depth += 1
        elif g in ')]': depth = max(0, depth - 1)
        elif depth == 0 or '\n' in g: out.append(t[last:m.start()]); last = m.end(); depth = 0
    out.append(t[last:])
    return [s.strip() for s in out if s.strip()]


def _current(t):
    m = HISTORY.search(t)
    return t[:m.start()] if m else t


APPROX = re.compile(r"(?:~|\babout |\bapproximately |\ban estimated )\$?\d", re.I)
PAST = re.compile(r"\b(?:had been|had|previously|formerly|was|were|used to be|the old)\s+(?:\w+\s+){0,2}$", re.I)  # "it had been held flat": history


def _first(rs, s):
    for r in rs:
        for m in r.finditer(s):
            if not NEG.search(s[:m.start()]) and not PAST.search(s[:m.start()]): return m
    return None


def phrases(t):
    """[(phrase, sentence)] of every sentence in t that leaves a known item out, at zero or flat for lack of a source: a strong
    phrase ("unsized", "none is sized", "but no source sizes it"), or an omission ("not counted", "left out", "at zero", "held
    flat", "none booked") with a no-source reason in the same sentence. A sentence that goes on to estimate the item passes."""
    out = []
    for s in _sentences(_current(t) if isinstance(t, str) else ''):
        sq = QUOTE.sub(lambda m: ' ' * len(m.group(0)), s)  # quoted words (Kilian's, a source's, an option label) are not the path
        sq = GATE_WORD.sub(lambda m: ' ' * len(m.group(0)), sq)  # "cited but unsized": an alternative not yet run by judgment_check
        m = _first(STRONG_RE, sq)
        if not m and NOSRC.search(sq): m = _first(OMIT_RE, sq)
        if m and ESTIMATED.search(sq[m.end():]):
            e = ESTIMATED.search(sq[m.end():])
            if not ALT_ONLY.match(sq[m.end() + e.start():]): m = None  # the sentence goes on to estimate it (an alternative alone does not count)
        if m and APPROX.search(sq[max(0, m.start() - 90):m.start()]): m = None  # "~$3.9B of delayed capacity (unsized by the call)": an estimate is given
        if m: out.append((m.group(0), s))
    return out


def _num(x): return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _model_texts(RI):
    t = []
    for g in RI.get('guidance_check') or []:
        if isinstance(g, dict): t += [(f"guidance_check {g.get('metric')} {g.get('fy')} {k}", g.get(k)) for k in ('why', 'drivers_note')]
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if isinstance(d, dict): t += [(f"driver {d.get('id')} {k}", d.get(k)) for k in ('derivation', 'quarter_derivation', 'flag')]
    for i in RI.get('inputs_detail') or []:
        if isinstance(i, dict): t.append((f"inputs_detail {i.get('input')} derivation", i.get('derivation')))
    cn = ((RI.get('driver_build') or {}).get('constants_note') or {})
    for k, n in (cn.items() if isinstance(cn, dict) else []):
        if isinstance(n, dict): t.append((f"driver_build constant {k} derivation", n.get('derivation')))
    return [(w, x) for w, x in t if isinstance(x, str) and x.strip()]


def _card_texts(d):
    t = []
    for it in d.get('judgment_alternatives') or []:
        if not isinstance(it, dict): continue
        n = it.get('item'); t.append((f"judgment_alternatives {n} booked", it.get('booked')))
        for j, a in enumerate((it.get('alternatives') or []) + (it.get('rejected_alternatives') or [])):
            if isinstance(a, dict): t.append((f"judgment_alternatives {n} alt {j} build", a.get('build')))
    for i, c in enumerate(d.get('judgment_calls_for_kilian') or []):
        if not isinstance(c, dict): continue
        try:
            import judgment_check
            if not judgment_check._card_open(c): continue  # a decided / superseded card's options are history
        except Exception: pass
        t.append((f"card {i} recommendation", c.get('recommendation')))  # context / why say why it is a call; options are booked paths
        for j, o in enumerate(c.get('options') or []):
            if isinstance(o, dict): t += [(f"card {i} option {j} {str(o.get('label'))[:40]}", f"{o.get('label', '')}: {o.get('reasoning', '')}")]
    return [(w, x) for w, x in t if isinstance(x, str) and x.strip()]


def _wording(texts):
    out = []
    for where, x in texts:
        for n, (ph, s) in enumerate(phrases(x)):
            out.append(dict(rule='no-estimate', key=f'no-estimate:{where}:{n}', where=where, phrase=ph, sentence=s[:400], since=SINCE, why=WHY))
    return out


def _series(RI):
    """[(where, unit, values, n actual, labels, derivation)] for drivers, constants and inputs on the set's quarter grid or by year."""
    Q = RI.get('quarters') or {}; A = Q.get('actual'); L = Q.get('labels') or []; out = []
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if not isinstance(d, dict) or (d.get('basis') or 'estimate') == 'reported': continue
        der = ' '.join(str(d.get(k) or '') for k in ('derivation', 'quarter_derivation'))
        if isinstance(A, int) and isinstance(d.get('quarters'), list) and len(d['quarters']) == len(L):
            out.append((f"driver {d.get('id')} quarters", str(d.get('unit') or d.get('units') or ''), d['quarters'], A, L, der, d))
    cs = ((RI.get('driver_build') or {}).get('constants') or {}); cn = ((RI.get('driver_build') or {}).get('constants_note') or {})
    for k, v in (cs.items() if isinstance(cs, dict) else []):
        if isinstance(A, int) and isinstance(v, list) and len(v) == len(L):
            n = cn.get(k) if isinstance(cn, dict) else None
            out.append((f"driver_build constant {k}", str((n or {}).get('unit') or ''), v, A, L, str((n or {}).get('derivation') or ''), None))
    return out


def structural(RI):
    out = []
    for where, unit, q, A, L, der, d in _series(RI):
        h, f = q[:A], q[A:]
        if not f or not h: continue
        hn = [x for x in h if _num(x) is not None]
        if hn and any(abs(x) > 0 for x in hn[-4:]) and all(_num(x) is None or x == 0 for x in f):
            out.append(dict(rule='no-estimate-zero', key=f'no-estimate-zero:{where}', where=where, since=SINCE,
                            value=f'last reported {hn[-1]:.6g}, every forecast period 0 or missing', why=WHY))
            continue
        if any(_num(x) is None for x in f) and not all(_num(x) is None for x in f):
            miss = [L[A + i] for i, x in enumerate(f) if _num(x) is None]
            out.append(dict(rule='no-estimate-zero', key=f'no-estimate-missing:{where}', where=where, since=SINCE,
                            value=f"forecast periods with no value: {', '.join(map(str, miss[:6]))}", why=WHY))
            continue
        if RATE_UNIT.search(unit) or len(f) < 8 or len(hn) < 8: continue
        yrs = [sum(f[i:i + 4]) for i in range(0, len(f) - len(f) % 4, 4)]
        hy = [sum(hn[i:i + 4]) for i in range(len(hn) - len(hn) % 4 - 8, len(hn) - len(hn) % 4, 4)] if len(hn) >= 8 else []
        if len(yrs) >= 2 and len(set(round(y, 6) for y in yrs)) == 1 and len(set(round(y, 6) for y in hy)) > 1 and yrs[0] != 0:
            if any(re.search(r'\bflat\b|\bheld\b|\bunchanged\b|\bsame\b', s, re.I) and CITE.search(s) for s in _sentences(der)): continue
            out.append(dict(rule='no-estimate-flat', key=f'no-estimate-flat:{where}', where=where, since=SINCE,
                            value=f'every forecast year {yrs[0]:.6g} while reported years moved ({hy[0]:.6g} -> {hy[-1]:.6g})',
                            why='a known item held flat with no sourced reason: ' + WHY))
    for i in RI.get('inputs_detail') or []:
        if isinstance(i, dict) and i.get('basis') != 'reported' and _num(i.get('value')) == 0 and phrases(str(i.get('derivation') or '')):
            out.append(dict(rule='no-estimate-zero', key=f"no-estimate-zero:inputs_detail {i.get('input')}", where=f"inputs_detail {i.get('input')}",
                            since=SINCE, value='0 with a no-source reason', why=WHY))
    return out


def model_problems(RI):
    """forecast_lint.lint() hook: the model set's wording and numbers."""
    if not isinstance(RI, dict): return []
    return _wording(_model_texts(RI)) + structural(RI)


def card_problems(d):
    """judgment_check.check() hook: alternatives and cards."""
    return [dict(f, why=f['why'] + '; an option or alternative that drops a known item is not an option: estimate it') for f in _wording(_card_texts(d or {}))]


def round_problems(D, s):
    d = _j(os.path.join(RUNS, D, s, 'supervisor.json'), {}) or {}
    RI = (d.get('model') or {}).get('reconciled_inputs')
    return model_problems(RI) + card_problems(d)


def all_(D=None):
    import forecast_lint
    rep = {}
    for s, ra in sorted(forecast_lint.fixable_sets(D).items()):
        p = round_problems(ra, s)
        rep[s] = dict(round=ra, problems=p)
    try: json.dump(rep, open(os.path.join(HERE, 'data', 'estimate_check.json'), 'w'), indent=1)
    except OSError: pass
    return rep


def summary(rep):
    L = []
    for s, r in rep.items():
        for p in r['problems']:
            L.append(f"{s} ({r['round']}) [{p['rule']}] {p['where']}: " + (f"\"{p['sentence'][:200]}\"" if p.get('sentence') else p.get('value', '')))
    return L


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'round':
        p = round_problems(a[1], a[2].upper()); print(json.dumps(p, indent=1)); sys.exit(1 if p else 0)
    elif a[0] == 'all':
        rep = all_(a[1] if len(a) > 1 else None); L = summary(rep)
        print('\n'.join(L) or 'clean: no item left out, at zero or flat for lack of a source'); sys.exit(1 if L else 0)
    elif a[0] == 'text':
        p = phrases(' '.join(a[1:])); print(json.dumps(p, indent=1)); sys.exit(1 if p else 0)
    else: print(__doc__); sys.exit(1)

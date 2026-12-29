"""Real view: our earnings and revenue path at the centre of the evidence, beside the moderately conservative base case (RULES 7)
(Kilian 2026-12-01 22:00Z: "we need an actual evidence-based way to calibrate our actual earnings, revenue, etc projections to express
our real view, separate from the moderately conservative one used in modeling the base case as it is now").

Evidence: each set's judgment_alternatives (RULES 4; judgment_check.py): for every judgment driver, the evidence-based ways to build it
(filings, contracts, peer data, outside forecasts), each with its source and an engine patch. The booked build is one more candidate.
Per item (earnings items only: patches on drivers, driver_build, years, balance or shares; valuation-only items such as horizon
multiples and leg weights are left out):
    delta_k(metric) = engine metric with the candidate's patch - booked metric        (booked: 0)
    item effect      = median of delta over {booked} + {every sized, unrejected alternative}
Two layers (Kilian card 2026-12-01 22:16Z "Real view, two layers"):
  1. guided quarter (the next unreported quarter when the company guided it: a quarterly guidance_check entry for that quarter):
     real = booked x (1 + the company's usual beat of its own guide midpoint), the median actual vs first-guide mid over its last 4
     guided quarters (guide_call_log.usual_beat, the sales_metrics.guide_bench statistic). EPS uses the EPS guide's own beat where
     the company guides EPS; else EPS moves with revenue at the quarter's own margin (eps x the revenue lift). Why: on 2026-12-01 our
     booked next quarter sat a median +0.3% from the guide midpoint while these companies beat their midpoint by a median 3.9%; the
     judgment drivers' own evidence (layer 2) moved it ~0%, so the near-quarter conservatism is the guide anchor.
  2. every other quarter (and the guided quarter when there is no guide): booked + sum of item effects below.
The joint run (every item's median candidate patched together) is reported beside it as a check on interactions.
Applied to nothing: the pre-print log files it beside ours, and both are scored against actuals and the whisper.

  python3 real_view.py SYM [ROUND]   prints base vs real view and each item's effect (newest reconciled set by default)
Library: real_view(sym, rnd=None) -> dict; eps_delta(sym, quarter_end) -> (real - booked next-quarter EPS, view) for the pre-print log."""
import copy, json, os, re, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'routines')]
EARN = re.compile(r'^(drivers\[|driver_build\.|years\[|balance\.|shares)')


def _metrics(v):
    q = [r for r in v.get('quarters') or [] if not r.get('actual')]
    out = {}
    for i, r in enumerate(q[:4]):
        out[f'q{i + 1}_rev'] = r.get('revenue'); out[f'q{i + 1}_eps'] = r.get('eps')
    out['next4_rev'] = sum(r.get('revenue') or 0 for r in q[:4]); out['next4_eps'] = sum(r.get('eps') or 0 for r in q[:4])
    out['_ends'] = [r['end'] for r in q[:4]]
    return out, (q[0]['label'] if q else None), (q[0]['end'] if q else None)


def _qkey(label):
    """('Q4', 2026) from 'Q4 FY2026', 'Q4-2026', 'Q4 FY26'; None when it has no quarter."""
    m = re.search(r'Q([1-4])\D*?((?:19|20)?\d\d)\b', str(label or ''))
    if not m: return None
    y = int(m.group(2)); return (m.group(1), y + 2000 if y < 100 else y)


def _guide(RI, kind, label):
    """The quarterly guidance_check entry for this quarter (labels differ across sets: 'Q4 FY2026' vs 'Q4-2026')."""
    import guide_call_log as gl
    g = gl.guide_entry(RI, kind, label)
    if g: return g
    k = _qkey(label)
    return next((x for x in RI.get('guidance_check') or [] if k and _qkey(x.get('fy')) == k and gl._quarterly(x)
                 and (gl.REV_RE if kind == 'revenue' else gl.EPS_RE).search(str(x.get('metric', '')))), None)


def eps_beat(RI, rev_q, n=4):
    """{beat, n, periods}: the EPS-guide beat for a quarter with rev_q of revenue = median over the last n guided quarters of
    (actual EPS - first guide mid) / that quarter's actual revenue, x rev_q. Scaled by revenue because a % of the EPS guide blows up
    on a small guide (INTC 0.08: +62%) and a flat $ beat overstates a seasonally small quarter (DY fiscal Q4). None without n
    quarters that have both records."""
    import guide_call_log as gl
    revs = {}
    for g in RI.get('guidance_check') or []:
        if gl.REV_RE.search(str(g.get('metric', ''))) and gl._quarterly(g):
            revs.update({_qkey(p.get('period')): p['actual'] for p in (g.get('track_record') or {}).get('periods') or [] if isinstance(p.get('actual'), (int, float)) and p['actual']})
    for g in RI.get('guidance_check') or []:
        if not (gl.EPS_RE.search(str(g.get('metric', ''))) and gl._quarterly(g)): continue
        per = [(p['period'], (p['actual'] - (p['first_guide_low'] + p['first_guide_high']) / 2) / revs[_qkey(p['period'])])
               for p in (g.get('track_record') or {}).get('periods') or []
               if all(isinstance(p.get(k), (int, float)) for k in ('actual', 'first_guide_low', 'first_guide_high')) and revs.get(_qkey(p.get('period')))]
        if len(per) >= n:
            last = per[-n:]; m = statistics.median(x for _, x in last)
            return dict(beat=round(m * rev_q, 4), per_rev=m, n=n, periods=dict((k, round(x * rev_q, 4)) for k, x in last))
    return None


def guided_quarter(sym, d, RI, label, base):
    """Layer 1: {q1_rev, q1_eps, rev_beat, eps_beat, eps_how, guide_mid} for the guided next quarter, else None."""
    import guide_call_log as gl
    g = _guide(RI, 'revenue', label); ub = gl.usual_beat(RI, 'revenue')
    if not g or not ub or not base.get('q1_rev'): return None
    ge, ue = _guide(RI, 'eps', label), eps_beat(RI, base['q1_rev'])
    lo, hi = g.get('guide_low', g.get('guide')), g.get('guide_high', g.get('guide'))
    rev = base['q1_rev'] * (1 + ub['beat'])
    if ge and ue and base.get('q1_eps') is not None:  # per $ of revenue: see eps_beat
        eps, how = base['q1_eps'] + ue['beat'], f"EPS guide beat {ue['beat']:+.3f}/sh (median (actual - first guide mid) per $ of revenue, last {ue['n']}, x this quarter's revenue)"
    else:
        eps, how = (base.get('q1_eps') or 0) * (1 + ub['beat']), 'no EPS guide: EPS moves with revenue at the quarter\'s own margin'
    return dict(q1_rev=round(rev, 4), q1_eps=round(eps, 4), rev_beat=ub['beat'], rev_beat_periods=ub['periods'],
                eps_beat_per_share=(ue or {}).get('beat') if ge else None, eps_how=how,
                guide_mid=None if lo is None or hi is None else (lo + hi) / 2, booked_vs_guide_mid=None if not lo or not hi else round(base['q1_rev'] / ((lo + hi) / 2) - 1, 4))


def real_view(sym, rnd=None):
    import model_engine as ME, judgment_check as jc, preprint_log as pl
    if rnd is None:
        ms = pl.model_set(sym)
        if not ms: return dict(sym=sym, error='no reconciled set')
        rnd = ms[0]
    p, d, RI, as_of, spot, beta, h = jc._ctx(rnd, sym)
    val = lambda m: ME.value(dict(copy.deepcopy(m), _allow_long=True), as_of)
    base, label, qend = _metrics(val(RI)); ends = base.pop('_ends')
    items, skipped = [], []
    for it in d.get('judgment_alternatives') or []:
        alts = [a for a in it.get('alternatives') or [] if a.get('patch') and not a.get('size_error')]
        if not alts: continue
        if not all(EARN.match(pt['path']) for a in alts for pt in a['patch']):
            skipped.append(str(it.get('item'))); continue
        deltas = [dict.fromkeys(base, 0.0)]; builds = ['booked']
        for a in alts:
            t = copy.deepcopy(RI)
            try: jc.apply_patches(t, a['patch']); m = _metrics(val(t))[0]; m.pop('_ends', None)
            except Exception as e: continue
            deltas.append({k: (m[k] or 0) - (base[k] or 0) for k in base}); builds.append(a.get('build', '')[:120])
        eff = {k: statistics.median(x[k] for x in deltas) for k in base}
        if any(abs(v) > 1e-9 for v in eff.values()):
            j = min(range(len(deltas)), key=lambda i: abs(deltas[i]['next4_eps'] - eff['next4_eps']))
            items.append(dict(item=str(it.get('item')), n=len(deltas) - 1, effect={k: round(v, 4) for k, v in eff.items()},
                              median_build=builds[j], median_alt=None if j == 0 else alts[j - 1].get('aid')))
    real = {k: (base[k] or 0) + sum(i['effect'][k] for i in items) for k in base}
    guided = guided_quarter(sym, d, RI, label, base)
    if guided:  # layer 1 replaces layer 2 on the guided quarter
        for k in ('q1_rev', 'q1_eps'):
            real['next4_' + k[3:]] += guided[k] - real[k]; real[k] = guided[k]
    # joint check: each item's median candidate patched together
    t = copy.deepcopy(RI); joint = None
    try:
        for i in items:
            if i['median_alt'] is None: continue
            it = next(x for x in d['judgment_alternatives'] if str(x.get('item')) == i['item'])
            a = next(a for a in it['alternatives'] if a.get('aid') == i['median_alt'])
            jc.apply_patches(t, a['patch'])
        joint = _metrics(val(t))[0]; joint.pop('_ends', None)
    except Exception as e: joint = dict(error=str(e)[:200])
    pct = lambda a, b: None if not b else round(a / b - 1, 4)
    return dict(sym=sym, round=rnd, next_quarter=label, next_end=qend, quarter_ends=ends, base={k: round(v or 0, 4) for k, v in base.items()},
                real={k: round(v, 4) for k, v in real.items()}, joint=joint, guided=guided,
                lift={k: pct(real[k], base[k]) for k in base if base[k]}, items=sorted(items, key=lambda i: -abs(i['effect']['next4_eps'])),
                skipped_valuation_items=skipped)


if __name__ == '__main__':
    r = real_view(sys.argv[1].upper(), sys.argv[2] if len(sys.argv) > 2 else None)
    print(json.dumps(r, indent=1, default=str))


_RV = {}
def eps_delta(sym, qend):
    """(real view EPS - booked EPS for the next unreported quarter, the view) when that quarter ends within 20 days of qend, else
    (None, view or error). Added to our filed EPS (same bridge) to give ours_real_eps. Cached per process."""
    import datetime as dt
    if sym not in _RV:
        try: _RV[sym] = real_view(sym)
        except Exception as e: _RV[sym] = dict(sym=sym, error=str(e)[:200])
    v = _RV[sym]
    if v.get('error') or not v.get('next_end') or not qend: return None, v
    if abs((dt.date.fromisoformat(str(v['next_end'])[:10]) - dt.date.fromisoformat(str(qend)[:10])).days) > 20: return None, v
    return round(v['real']['q1_eps'] - v['base']['q1_eps'], 4), v

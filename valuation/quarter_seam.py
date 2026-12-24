"""RULES 8 year-boundary seam check (2026-12-15, AVGO AI revenue Q4 FY28 -> Q1 FY29 -50.8%: each forecast year was spread over its
quarters at fixed shares, so the path fell at every year start though no source said so). Kilian: fix each mistake for its whole class,
enforced as early as possible, so this runs wherever forecast_lint.round_fail runs (round save at every safe_commit, gate, finish, fix,
nightly audit).

For every flow driver (agg 'sum') on the set's quarter grid, each forecast Q4 -> Q1 change (a fiscal-year boundary with at least the
Q1 forecast) must be supported by one of:
  (a) the path's own pace: it does not turn against both quarter-on-quarter changes beside it (Q3 -> Q4 and Q1 -> Q2), and it is
      no bigger than all the quarter-on-quarter movement inside the two years it joins (a smooth path's steepest quarter may fall on
      the boundary; a sawtooth or a step between copied years may not);
  (b) the driver's filed seasonality: a filed Q4 -> Q1 change of the same driver moved the same way (RULES 8: shapes from filed
      years; the grid often holds one filed boundary while the shape is read on 3+ years, so the size is not judged here);
  (c) a dated, sourced step: the driver's boundary_steps maps the Q1 label (e.g. 'Q1 FY2029') to a reason that cites a source
      ('src N' or a link).
Anything else is refused: rebuild the quarters as a continuous path (valuation/quarter_path.py) or cite the step. No threshold is
chosen here: every bound is the series' own filed or forecast movement. No override."""
import re

SINCE = '2026-12-15'
_FY = re.compile(r'Q([1-4])\s*FY\s*(\d{2,4})')
_SRC = re.compile(r'\bsrc\s*\d+|\bids?\s*\d+|https?://', re.I)


def _lab(l):
    m = _FY.search(str(l or ''))
    return (int(m.group(1)), int(m.group(2))) if m else None


def _num(x): return isinstance(x, (int, float)) and not isinstance(x, bool)


def _chg(a, b): return b / a - 1 if a and a > 0 and b is not None and b >= 0 else None


def _pace_ok(v, prev_y, next_y):
    """(a): the step does not turn against both quarters beside it, and is no bigger than all the movement inside the two years."""
    if v == 0: return True
    side = [c for c in (prev_y[-1:] + next_y[:1]) if c is not None and c != 0]
    if side and all((c > 0) != (v > 0) for c in side): return False
    return abs(v) <= sum(abs(c) for c in prev_y + next_y if c is not None)


def series_problems(where, q, labels, n_actual, steps=None):
    labs = [_lab(l) for l in labels]
    if len(q) != len(labels) or any(x is None for x in labs) or not all(_num(x) for x in q): return []
    steps = steps or {}
    filed_b = [_chg(q[i - 1], q[i]) for i in range(1, n_actual) if labs[i][0] == 1 and labs[i - 1][0] == 4]
    out = []
    for i in range(max(1, n_actual), len(q)):
        if not (labs[i][0] == 1 and labs[i - 1][0] == 4): continue
        v = _chg(q[i - 1], q[i])
        if v is None: continue
        prev_y = [_chg(q[j - 1], q[j]) for j in range(max(1, i - 3), i) if labs[j][0] != 1]
        next_y = [_chg(q[j - 1], q[j]) for j in range(i + 1, min(len(q), i + 4)) if labs[j][0] != 1]
        if _pace_ok(v, prev_y, next_y) or any(c is not None and c != 0 and (c > 0) == (v > 0) for c in filed_b): continue
        lab = labels[i]; st = steps.get(lab) or steps.get(str(lab).replace(' ', ''))
        if isinstance(st, str) and _SRC.search(st): continue
        out.append(dict(rule='quarter-seam', key=f'quarter-seam:{where}:{lab}', where=where, since=SINCE,
                        value=f'{labels[i - 1]} {q[i - 1]:,.1f} -> {lab} {q[i]:,.1f} ({v:+.1%})',
                        why=(f"a {v:+.1%} step from {labels[i - 1]} to {lab} at the fiscal-year boundary, outside the path's own pace inside the "
                             f"years it joins ({', '.join(f'{c:+.1%}' for c in prev_y + next_y if c is not None) or 'none'}) and outside the "
                             f"driver's filed Q4 -> Q1 changes ({', '.join(f'{c:+.1%}' for c in filed_b if c is not None) or 'none filed'}); "
                             f"no source supports it. Rebuild the quarters as one continuous path (quarter_path.py) or cite the step in "
                             f"boundary_steps['{lab}'] with its source")))
    return out


def model_problems(RI):
    Q = (RI or {}).get('quarters') or {}; L = Q.get('labels') or []; A = Q.get('actual')
    if not isinstance(A, int) or not L: return []
    ds = RI.get('drivers') or []
    out = []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if not isinstance(d, dict) or d.get('agg') != 'sum' or not isinstance(d.get('quarters'), list): continue
        out += series_problems(f"driver {d.get('id')} quarters", d['quarters'], L, A, d.get('boundary_steps'))
    return out


if __name__ == '__main__':
    import json, sys
    for p in sys.argv[1:]:
        RI = json.load(open(p))['model']['reconciled_inputs']
        for f in model_problems(RI): print(p, f['where'], f['value'])

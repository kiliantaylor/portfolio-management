"""Itô pass-through fit on our own model (2026-12-09, thread "Test Itô-process sizing on data", memory ito-sizing-1209).
Accuracy study: no book, no positions. Reads scoring/llm_view_log.json (write-once model target per name and research round,
re-marked legs put back at booked value) and data/earnings_history.json (report dates).

beta_ours = how much of the price move between two research rounds of one name our model target took on:
  d ln(model_target) = a + beta x d ln(research_close), pooled over consecutive round pairs, split by whether a print fell
  between the two rounds (print rounds: value news) or not (news / driver rounds).
The WRDS side (wrds/code/analyze_ito_passthrough.py) gives the market's beta for comparison. kappa needs gap closure over
months; the log starts 2026-10-14, so only the 1m IC in scoring/llm_view_score.json bears on it (quoted, not refitted).
Writes scoring/ito_llm_view.json.

Prior findings:
  audit/target_price_follow_1207/report.md: the target moves 0.59 per 1% of spot (options leg 0.57); the k 0.9 re-mark adds
    model-leg elasticity; scoring must use the frozen llm_view log, which is what this fit reads (re-marked legs at booked value).
  audit/ito_sizing_1209/report.md: the market-side fit (WRDS) this compares against; no Itô variant beats live after tax.
  [[ito-sizing-1209]], [[target-price-follow-1207]].
Thresholds: none (pooled OLS over every consecutive round pair; the print split uses data/earnings_history.json dates).
"""
import json, math, os
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
V = os.path.dirname(H)


def ols(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float); n = len(x)
    if n < 3: return dict(n=n)
    X = np.column_stack([np.ones(n), x]); b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b; s2 = e @ e / (n - 2); se = math.sqrt(s2 * np.linalg.inv(X.T @ X)[1, 1])
    return dict(n=n, beta=round(float(b[1]), 3), se=round(se, 3), t_vs_0=round(float(b[1] / se), 2),
                t_vs_1=round(float((b[1] - 1) / se), 2))


def main():
    L = json.load(open(f'{H}/llm_view_log.json')); E = json.load(open(f'{V}/data/earnings_history.json'))
    by = {}
    for r in L.values():
        if r.get('model_target') and r.get('research_close'): by.setdefault(r['symbol'], []).append(r)
    pairs = []
    for s, rs in by.items():
        rs.sort(key=lambda r: r['research'])
        prints = sorted(d for d in (E.get(s) or {}) if not d.startswith('_'))
        for a, b in zip(rs, rs[1:]):
            if a['research'] == b['research']: continue
            pr = any(a['research'] < d <= b['research'] for d in prints)
            pairs.append(dict(symbol=s, r0=a['research'], r1=b['research'], print_between=pr,
                              dp=math.log(b['research_close'] / a['research_close']),
                              dt=math.log(b['model_target'] / a['model_target'])))
    out = dict(pairs=len(pairs), names=len({p['symbol'] for p in pairs}),
               all=ols([p['dp'] for p in pairs], [p['dt'] for p in pairs]))
    for lab, f in (('print_between', True), ('no_print_between', False)):
        q = [p for p in pairs if p['print_between'] == f]
        out[lab] = ols([p['dp'] for p in q], [p['dt'] for p in q]); out[lab]['names'] = len({p['symbol'] for p in q})
    S = json.load(open(f'{H}/llm_view_score.json'))
    out['ic_1m_up_model'] = S['horizons']['1m']['up_model']
    out['rows'] = pairs
    json.dump(out, open(f'{H}/ito_llm_view.json', 'w'), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != 'rows'}, indent=1))


if __name__ == '__main__':
    main()

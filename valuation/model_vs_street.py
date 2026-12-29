"""Model base case vs the Street (Kilian 2026-11-30 card 'Keep 0, add the Street check', math audit thread).

combine.py centres the driver-model research leg on the engine's base case with no shift (MODEL_LEG_MEAN_CENTRE = 0). The
evidence for 0: Street 12-month consensus targets overshoot the realised price by a median of about +3% (lowest variance
quintile) to +17% (highest), I/B/E/S 2015-24 (wrds/work/pit/panel.pkl), while our 48 driver-model rounds to 2026-11-27 sat
a median 19% BELOW the Street median target on the same date (slope -3.5 x sd^2/2). Our base cases are therefore not
overshooting like Street targets, so the Street's 0.75 x sd^2/2 correction would count the gap twice.

This check keeps that evidence current: for every live driver-model research leg on page date D it reports
log(model target / Street median target). A base case ABOVE the Street target is listed for review (the Street itself
overshoots, so such a round is the one most likely to overshoot too). It also prints the pooled median gap; if that
median moves above 0 the evidence for c = 0 has gone and Kilian is carded.   python3 model_vs_street.py [D]"""
import glob, json, math, os, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')


def page_date():
    ds = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(HERE, 'runs', '*', 'portfolio.json')))
    return ds[-1] if ds else None


def check(D=None):
    D = D or page_date(); rows = {}
    for f in sorted(glob.glob(os.path.join(HERE, 'runs', D, '*', 'result.json'))):
        try: r = json.load(open(f))
        except Exception: continue
        rl, an = r.get('research_leg') or {}, r.get('analysts') or {}
        if rl.get('source') != 'driver_model' or not rl.get('model_target') or not an.get('median'): continue
        rows[r['symbol']] = dict(round=r.get('research_as_of'), model_target=round(rl['model_target'], 2), street_median=an['median'],
                                 street_n=an.get('n'), gap_log=round(math.log(rl['model_target'] / an['median']), 4))
    gaps = [v['gap_log'] for v in rows.values()]
    above = {s: v for s, v in rows.items() if v['gap_log'] > 0}
    med = round(statistics.median(gaps), 4) if gaps else None
    return dict(as_of=D, names=len(rows), median_gap_log=med, above_street=above, evidence_holds=med is not None and med <= 0, rows=rows)


if __name__ == '__main__':
    r = check(sys.argv[1] if len(sys.argv) > 1 else None)
    print(json.dumps({k: v for k, v in r.items() if k != 'rows'}, indent=1))

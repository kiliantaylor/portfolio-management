"""Every limit is a setting Kilian can change; this says who set each one and what it holds back now (Kilian 2026-12-25, thread 'Stop
treating rules as fixed': "i told you to stop talking about rules like they're immutable, I am learning to trade and things will
inevitably change as we go", answering a post that threw out 60% in AI stocks because it "breaks your 50% cap").

data/limits.json records, per limit, whether the number is his, Claude's on a card he picked, or Claude's alone. Nothing here refuses
anything. A limit is never the reason an option is dropped, whoever set it: size the option with the limit changed and show him both.

    python3 limits.py show [--claude]     every limit, its live value and who set it (--claude: only the ones Claude chose alone)
    python3 limits.py held D              what each limit holds back in D's sizing run
Changing one for a trial: sizing_dry.py D --set KEY=VALUE --diff (KEY as printed; the AI cap is ai_cap.cap). Each dry run ends with
held() of that run, so an option sized there always shows which limits still shape it. Tests: test_limits.py"""
import glob, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
REG = os.path.join(HERE, 'data', 'limits.json')
WHO = {'kilian': 'Kilian', 'picked': 'Claude chose the number, Kilian picked it', 'claude': 'Claude alone, no record of Kilian choosing it'}


def _j(p):
    try: return json.load(open(p))
    except (OSError, ValueError): return None


def rows(path=None): return json.load(open(path or REG))['limits']


def live(r, consts):
    """The limit's value in the code or settings now; None for a yes/no rule, '__missing__' when it is no longer there."""
    import factor_check
    return factor_check.code_value(r['where'], consts) if r.get('where') else None


def who(r, now):
    if r.get('where') and now != r['value']:
        return f"unknown: it was {r['value']} when recorded and is {'gone' if now == '__missing__' else now} now (update data/limits.json)"
    return WHO[r['set_by']] + ('' if r.get('seen') else ', per the project notes') + (f", {r['date']}" if r.get('date') else '')


def show(only_claude=False):
    consts, out = {}, []
    for r in rows():
        if only_claude and r['set_by'] != 'claude': continue
        now = live(r, consts)
        out.append(f"{r['name']}: {'' if now is None else now} {r['unit']}".rstrip(': ').replace('  ', ' ') + f"\n    who set it: {who(r, now)}. Effect: {r['holds']}. {r['basis']}"
                   + (f"\n    try another value: sizing_dry.py D --set {r['set']}=VALUE --diff" if r.get('set') else ''))
    return out


def held(D, run=None):
    """[(limit id, what it holds back)] in a sizing run. run: a dry run's folder (its files win; what it did not write is read from the live run)."""
    dirs = [d for d in (run, os.path.join(HERE, 'runs', D)) if d]
    rd = lambda name: next((j for j in (_j(os.path.join(d, name)) for d in dirs) if j is not None), None) or {}
    out = []; S = rd('review_summary.json'); z = S.get('sizing') or {}; ai = S.get('ai_cap') or {}
    cut = {**(ai.get('targets_cut') or {}), **(ai.get('held_back') or {})}
    names = sorted(set(cut) | {x if isinstance(x, str) else x.get('symbol', '?') for x in ai.get('new_buys_cut') or []})
    if names: out.append(('ai_cap', f"AI is {ai['share_now']:.0%} of stocks against {ai['cap']:.0%}: less of {', '.join(names)}"))
    tw, cw = z.get('target_weight') or {}, z.get('cap_weight') or {}
    sc = (S.get('vol_target') or {}).get('scales_applied') or {}
    pin = [s for s in sorted(tw) if s in cw and tw[s] >= cw[s] and sc.get(s, 1) >= 1]
    if pin: out.append(('stop_budget', f"the target size of {', '.join(pin)} stops at it"))
    low = [f'{s} (x{v:.2f})' for s, v in sorted(sc.items()) if v < 1]
    if low: out.append(('vol_target', f"smaller targets for {', '.join(low)}"))
    B = rd('sizing_breakdown.json').get('names') or {}; pen = []
    for s in sorted(B):
        w = ((((rd(os.path.join(s, 'review.json')).get('decider') or {}).get('marginal') or {}).get('at_last') or {}).get('without_penalty')) or None
        if w: pen.append(f"{s} (would add {w['shares']} sh at {w['price']})")
    if pen: out.append(('turnover_penalty', f"no add in {', '.join(pen)}"))
    gate = {g: r['id'] for r in reversed(rows()) for g in r['gates']}; by = {}
    for p in sorted({os.path.basename(os.path.dirname(p)) for d in dirs for p in glob.glob(os.path.join(d, '*', 'allocation.json'))}):
        for g, v in (rd(os.path.join(p, 'allocation.json')).get('caps') or {}).items():
            if v == 0: by.setdefault(gate.get(g, g), []).append(p)
    out += [(k, f"no new buy of {', '.join(v)}") for k, v in by.items()]
    return out


def held_text(D, run=None):
    R = {r['id']: r for r in rows()}; consts = {}; L = []
    for k, what in held(D, run):
        r = R.get(k)
        L.append(f"  {r['name'] if r else k}: {what} [who set it: {who(r, live(r, consts)) if r else 'nobody on record: not in data/limits.json'}"
                 + (f"; try --set {r['set']}=VALUE" if r and r.get('set') else '') + ']')
    return ('LIMITS SHAPING THIS RUN. Each is a setting Kilian can change, whoever set it: never drop an option for crossing one, size it with the limit changed and show him both.\n'
            + ('\n'.join(L) or '  none'))


def main(a):
    if a[:1] == ['show'] and set(a[1:]) <= {'--claude'}: print('\n'.join(show('--claude' in a)))
    elif a[:1] == ['held'] and len(a) == 2: print(held_text(a[1]))
    else: sys.exit(__doc__)


if __name__ == '__main__': main(sys.argv[1:])

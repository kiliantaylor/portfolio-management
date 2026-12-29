"""No due trade under one lot (Kilian 2026-12-02 card 'Skip buy-backs under one lot'; "you didn't fix lot size i still
have buy 1 nvda"). Reads a sizing_breakdown.json (review.py) and lists every due rung, and every today trade, that moves
fewer shares than the name's lot; a sell of every share left is exempt.

    python3 sub_lot_check.py [runs/D/sizing_breakdown.json]     # exit 1 and the list when any is found
"""
import json, sys


def problems(brk):
    out = []
    for s, t in ((brk.get('names') or brk)).items():
        if not isinstance(t, dict) or 'lot' not in t: continue
        L0 = (t['lot'] or {}).get('lot') or 1
        for side in ('trim', 'add'):
            for r in t.get(side) or []:
                L = (r.get('lot_at_price') or {}).get('lot') or L0
                if r.get('due_now') and r.get('total_after') != 0 and 0 < r['shares'] < L:
                    out.append(f"{s} {side} {r['shares']} sh due at {r['price']} under a {L} sh lot")
        td = t.get('today') or {}
        n = abs(td.get('trade_shares') or 0)
        if td.get('action') in ('add', 'trim') and 0 < n < L0 and t.get('held', 0) - n != 0:
            out.append(f"{s} today {td['action']} {n} sh under a {L0} sh lot")
    return out


if __name__ == '__main__':
    p = sys.argv[1] if len(sys.argv) > 1 else None
    if not p:
        import glob, os
        p = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'runs', '*', 'sizing_breakdown.json')))[-1]
    P = problems(json.load(open(p)))
    print('\n'.join(P) or f'ok: no sub-lot trade in {p}')
    sys.exit(1 if P else 0)

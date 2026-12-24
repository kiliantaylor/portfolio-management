"""Do the add/trim calls add value? (Kilian 2026-09-29: "most of the skill will also come from add/trims then?")

Daily, after allocate.py and review.py: log the model book for market date D (shares per name from
runs/D/*/allocation.json) to book_log.csv. Then compare two paper accounts that both start from the first logged book:
  follow: every logged day, trade to that day's model shares at the close (so it takes every add and trim, whether
          from new research or the price-only decider), cash earning the 3M T-bill;
  hold:   keep the first book unchanged, cash earning the T-bill.
The gap between them is the value of the add/trim calls; per-month gaps (the independent units) give an error band.
Both accounts start at the book's total wealth; trades pay a 0.05% spread. Writes book_track.json.
Usage: python3 scoring/book_track.py D"""
import csv, glob, json, math, os, sys, datetime as dt
H = os.path.dirname(os.path.abspath(__file__)); V = os.path.join(H, '..'); sys.path.insert(0, V)
import allocate
if __name__ == '__main__': sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('D')
D = sys.argv[1]; LOG = os.path.join(H, 'book_log.csv'); SPREAD = 0.0005
rows = list(csv.DictReader(open(LOG))) if os.path.exists(LOG) else []
rows = [r for r in rows if r['date'] != D]
W = None
for f in sorted(glob.glob(os.path.join(V, 'runs', D, '*', 'allocation.json'))):
    a = json.load(open(f)); W = a['total_wealth']
    if a.get('shares'): rows.append(dict(date=D, symbol=a['symbol'], shares=a['shares'], close=a['spot'], wealth=W))
with open(LOG, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['date', 'symbol', 'shares', 'close', 'wealth']); w.writeheader(); w.writerows(rows)
books = {}
for r in rows: books.setdefault(r['date'], {})[r['symbol']] = int(r['shares'])
dates = sorted(books)
if len(dates) < 2:
    json.dump(dict(method=__doc__, days=len(dates), note='needs at least two logged days'), open(os.path.join(H, 'book_track.json'), 'w'), indent=1)
    print('book_track: logged', D, '- need two days to compare'); sys.exit()
syms = sorted({s for b in books.values() for s in b}); px = {s: allocate.closes(s) or {} for s in syms}
def price(s, d):
    ks = [k for k in px[s] if k <= d]
    return px[s][max(ks)] if ks else None
r_f = allocate.rf(); W0 = float(rows[0]['wealth'])
def run(follow):
    pos = dict(books[dates[0]]); cash = W0 - sum(n * price(s, dates[0]) for s, n in pos.items()); vals = []; turn = 0.0
    for i, d in enumerate(dates):
        if i:
            gap = (dt.date.fromisoformat(d) - dt.date.fromisoformat(dates[i - 1])).days
            cash *= (1 + r_f) ** (gap / 365)
        if follow and i:
            for s in set(pos) | set(books[d]):
                n = books[d].get(s, 0) - pos.get(s, 0)
                if n: p = price(s, d); cash -= n * p + abs(n) * p * SPREAD; turn += abs(n) * p; pos[s] = pos.get(s, 0) + n
        vals.append((d, cash + sum(n * price(s, d) for s, n in pos.items() if n)))
    return vals, turn
fv, turn = run(True); hv, _ = run(False)
months = {}
for (d, a), (_, b), (d0, a0), (_, b0) in zip(fv[1:], hv[1:], fv[:-1], hv[:-1]):
    months.setdefault(d[:7], []).append(math.log(a / a0) - math.log(b / b0))
mg = [sum(v) for v in months.values()]; mu = sum(mg) / len(mg)
se = math.sqrt(sum((x - mu) ** 2 for x in mg) / (len(mg) - 1) / len(mg)) if len(mg) > 1 else None
out = dict(method=__doc__, start=dates[0], end=dates[-1], days=len(dates), follow_value=round(fv[-1][1], 2), hold_value=round(hv[-1][1], 2),
           follow_return=round(fv[-1][1] / W0 - 1, 4), hold_return=round(hv[-1][1] / W0 - 1, 4), add_trim_value=round(fv[-1][1] - hv[-1][1], 2),
           turnover=round(turn, 2), monthly_gap_mean=round(mu, 5), monthly_gap_se=se and round(se, 5), months=len(mg))
json.dump(out, open(os.path.join(H, 'book_track.json'), 'w'), indent=1)
print('book_track:', {k: out[k] for k in ('start', 'end', 'follow_return', 'hold_return', 'add_trim_value', 'months')})

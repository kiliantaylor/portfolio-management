"""Build the "Held-Name News" page from the daily news checks (agents/news.md, REFRESH.md step 2c).

usage: python3 news_page.py [RUN_DATE]   -> news.html (publish to the News artifact, see REFRESH.md)
Reads runs/RUN_DATE/SYM/news.json for every name held in data/trades.json; RUN_DATE defaults to the newest run
folder that has one. Keeps a dated history in data/news_history.json so earlier days stay on the page."""
import datetime as dt, glob, html, json, os, sys
if __name__ == '__main__': import cli_words; cli_words.only('[D]')
import fscache; fscache.install()  # 2026-10-21: read-once cache for the shared network folder (fscache.py; same output)
sys.path.insert(0, '/mnt/project-files/adhoc'); from page_search import inject as add_search  # ticker/company search box (Kilian 2026-10-19)
HERE = os.path.dirname(os.path.abspath(__file__))
import re
# 2026-11-09 (Kilian wording rule): stored prose may say fair value/FV and bull/bear; show research target (12m) and upside/downside.
# Same rules as rtName/udName in report_template.html; the verb 'bear on/the' and URLs are left alone.
_RT_RE = re.compile(r"(?<!\bat )\b(fair[ -]value|FV)(s?)\b(?![ -]*(?:gains?|loss(?:es)?|changes?|hierarchy|through|adjustments?|measurements?|accounting|option|marks?)\b)(?!\s+of\s+(?:the|its|our|their|a|an)\s+(?:stake|investments?|holdings?|equity|notes?|warrants?|derivatives?|shares|assets?|liabilit))", re.I)
_UD_RE = re.compile(r"\b([Bb])(ull|ear)(ish|s)?\b(?![ -]*(?:on|upon|the|in mind|out|no|any|fruit|witness)\b)")
def _ud(m):
    u = m.group(2) == 'ull'; s = m.group(3)
    r = (('upside' if u else 'downside') if not s else ('positive' if u else 'negative') if s == 'ish' else ('optimists' if u else 'pessimists'))
    return r[0].upper() + r[1:] if m.group(1) == 'B' else r
def _words(t):
    if re.match(r'^https?://', t): return t
    t = _RT_RE.sub(lambda m: ('Research target' if m.group(0)[0] == 'F' and m.group(1) != 'FV' else 'research target') + ('s' if m.group(2) else '') + ' (12m)', t)
    t = re.sub(r"\b([Bb])(ull|ear) market", lambda m: (('Rising' if m.group(2) == 'ull' else 'Falling') if m.group(1) == 'B' else ('rising' if m.group(2) == 'ull' else 'falling')) + ' market', t)
    return _UD_RE.sub(_ud, t)
esc = lambda x: html.escape(_words(str(x if x is not None else '')))

import book_sync; trades = book_sync.trades()  # RULES 32
trades = trades.get('trades', trades) if isinstance(trades, dict) else trades
pos = {}
for t in trades:
    pos[t['symbol']] = pos.get(t['symbol'], 0) + (t['shares'] if t.get('side', 'buy') == 'buy' else -t['shares'])
held = sorted(s for s, n in pos.items() if n > 0)

def checked(d): return bool(glob.glob(f'{HERE}/runs/{d}/*/news.json'))  # a check was saved on run date d
runs = sorted(d for d in os.listdir(f'{HERE}/runs') if not d.startswith('.'))
# Two-week window (Kilian 2026-11-02 "only keep two weeks of news"): days and items older than 14 days before the
# run date are dropped from the page and from news_history.json. Display only; review.py reads runs/D/SYM/news.json.
KEEP_DAYS = 14
anchor = sys.argv[1] if len(sys.argv) > 1 else next((d for d in reversed(runs) if checked(d)), dt.date.today().isoformat())
cutoff = (dt.date.fromisoformat(anchor) - dt.timedelta(days=KEEP_DAYS)).isoformat()
dates = [d for d in runs if cutoff <= d <= anchor and checked(d)]  # only these folders are listed: every folder took 7.6 s (2026-12-23)
hist_p = f'{HERE}/data/news_history.json'
hist = {}  # rebuilt from the run folders each time
for d in dates:
    for s in held:
        p = f'{HERE}/runs/{d}/{s}/news.json'
        if os.path.exists(p):
            n = json.load(open(p))
            n['items'] = [i for i in (n.get('items') or []) if not i.get('date') or str(i['date'])[:10] >= cutoff]
            hist.setdefault(d, {})[s] = n
json.dump(hist, open(hist_p, 'w'), indent=1)

RANK = {'material': 0, 'minor': 1, 'none': 2}
def card(n):
    v = n.get('verdict', 'none')
    items = ''.join(
        f'<li><span class="d">{esc(i.get("date"))}</span> <a href="{esc(i.get("url"))}" target="_blank" rel="noopener">{esc(i.get("headline"))}</a>'
        f' <span class="tag {esc(i.get("materiality"))}">{esc(i.get("materiality"))}</span>'
        f'{"" if i.get("verified") or i.get("source_type") in ("primary", "reputable") else " <span class=tag>unverified</span>"}<p>{esc(i.get("why"))}</p></li>'
        for i in sorted(n.get('items') or [], key=lambda i: (RANK.get(i.get('materiality'), 3), i.get('date') or '')))
    fv = ''
    if v == 'material':
        fv = (f'<p class="fv"><b>Effect on research target (12m):</b> {n.get("fair_value_change_pct") if n.get("fair_value_change_pct") is not None else "–"}%'
              f'{" · " + esc(n.get("fair_value_reasoning")) if n.get("fair_value_reasoning") else ""}</p>'
              f'{"<p class=fv><b>What it hits:</b> " + esc(n.get("breaks")) + "</p>" if n.get("breaks") else ""}')
    return (f'<details class="card {esc(v)}"{" open" if v == "material" else ""}><summary><span class="sym">{esc(n.get("symbol"))}</span>'
            f'<span class="pill {esc(v)}">{esc(v)}</span><span class="win">{esc(n.get("window_from"))} to {esc(n.get("as_of"))}</span>'
            f'<span class="sum">{esc(n.get("summary"))}</span></summary>{fv}<ul>{items}</ul></details>')

days = ''
for d in sorted(hist, reverse=True):
    ns = sorted(hist[d].values(), key=lambda n: (RANK.get(n.get('verdict'), 3), n.get('symbol')))
    mat = [n['symbol'] for n in ns if n.get('verdict') == 'material']
    head = f'{len(mat)} material: {", ".join(mat)}' if mat else 'nothing material'
    checked = max((n.get('as_of') or d) for n in ns)
    days += f'<section><h2>Close of {esc(d)} <small>checked {esc(checked)} · {esc(head)}</small></h2>{"".join(card(n) for n in ns)}</section>'

page = f'''<title>Held-Name News</title>
<style>
/* single column of dated sections; one expandable card per held name, material first */
:root{{--bg:#f3f5f4;--panel:#ffffff;--fg:#17201c;--muted:#5d6a64;--line:#d9e0dc;--accent:#1f6f5c;
--mat:#b3401f;--mat-bg:#fbe9e3;--min:#7a5a00;--min-bg:#f7efd6;--none-bg:#e6ece9;
--f-body:"IBM Plex Sans",system-ui,sans-serif;--f-mono:"IBM Plex Mono",ui-monospace,monospace}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--bg:#111614;--panel:#18201d;--fg:#dde5e1;--muted:#93a29b;--line:#2a3531;--accent:#5fbfa3;--mat:#f08a6a;--mat-bg:#3a1f17;--min:#e3c15c;--min-bg:#352d14;--none-bg:#24302b;color-scheme:dark}}}}
:root[data-theme="dark"]{{--bg:#111614;--panel:#18201d;--fg:#dde5e1;--muted:#93a29b;--line:#2a3531;--accent:#5fbfa3;--mat:#f08a6a;--mat-bg:#3a1f17;--min:#e3c15c;--min-bg:#352d14;--none-bg:#24302b;color-scheme:dark}}
body{{background:var(--bg);color:var(--fg);font:15px/1.5 var(--f-body);padding:28px 16px 48px}}
main{{max-width:860px;margin:0 auto;display:grid;gap:28px}}
h1{{font-size:24px;margin:0;text-wrap:balance}} .lede{{color:var(--muted);margin:6px 0 0;max-width:65ch}}
h2{{font:600 15px var(--f-mono);margin:0 0 10px}} h2 small{{color:var(--muted);font-weight:400;margin-left:8px}}
section{{display:grid;gap:8px}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:6px}} .card.material{{border-color:var(--mat)}}
summary{{cursor:pointer;padding:12px 14px;display:grid;grid-template-columns:auto auto 1fr;gap:4px 10px;align-items:center}}
summary:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
.sym{{font:600 15px var(--f-mono)}} .win{{color:var(--muted);font:12px var(--f-mono);justify-self:end}}
.sum{{grid-column:1/-1;min-width:0}}
.pill,.tag{{font:600 11px var(--f-mono);text-transform:uppercase;letter-spacing:.05em;padding:2px 7px;border-radius:999px;background:var(--none-bg);color:var(--muted)}}
.pill.material,.tag.material{{background:var(--mat-bg);color:var(--mat)}} .pill.minor,.tag.minor{{background:var(--min-bg);color:var(--min)}}
.fv{{margin:0 14px 8px}} ul{{margin:0;padding:0 14px 12px 32px;display:grid;gap:10px}} li p{{margin:4px 0 0;color:var(--muted)}}
.d{{font:12px var(--f-mono);color:var(--muted)}} a{{color:var(--accent)}}
</style>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@400;600&display=swap">
<main><header><h1>Held-Name News</h1><p class="lede">Weekday news check on each held name, newest day first; only the last {KEEP_DAYS} days ({esc(cutoff)} on) are kept. Held: {esc(", ".join(held))}. <a href="https://claude.ai/artifact/8kFbwWAfTBNuBqtrT8ZUCi" target="_blank" rel="noopener">How it works</a></p></header>{days}</main>'''
open(f'{HERE}/news.html', 'w').write(add_search(page))
print('news.html', len(page), 'days', len(hist), 'held', held)

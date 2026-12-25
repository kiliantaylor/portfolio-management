#!/usr/bin/env python3
"""PreToolUse hook: backtests count no cost per trade (Kilian 2026-11-24: "Backtests: no trading costs"; 2026-11-30 "i know you
can put this in code"). RULES 36.

Refused, no override: an Edit/Write of a backtest script, or a Bash command that writes one (heredoc, redirect, tee), whose new
code carries a per-trade cost: a fee, commission, slippage, half-spread or transaction-cost term (fee, fees, fees_paid,
commission, slippage, half_spread, tcost, cost_bps, transaction_cost, trade_cost, spread_cost, round_trip_cost). A backtest
script is a .py whose path or text says backtest, strategy, replay or study, that sits under audit/, adhoc/, risk/, wrds/
or a *backtest*/ folder, or whose code steps holdings, positions, shares or weights through dates, days or months. Comments and the words in prose are not
checked; set no such variable at all (a cost of zero is still a cost model someone can turn on).
Taxes are not trading costs (Kilian 2026-12-01 "you're not sizing taxes in this are you? cmon this is obvious stuff"): a backtest
whose code sells, trims, rebalances or realizes gains must model tax on realized gains from the book's own tax inputs, i.e. read
valuation/data/review_settings.json `tax` (flat_short_term_rate / flat_long_term_rate, as review.py's trim band does) and apply
a tax term. Refused otherwise (for an Edit, the whole file after the edit is checked).
Tests: python3 plugins/thread-guard/hooks/test_backtest_cost_check.py
"""
import json, re, sys

COST = re.compile(r'\b(?:fees?|fees_paid|fee_\w*|\w+_fees?|commissions?\w*|slippage\w*|half_?spread\w*|t_?costs?\w*|cost_bps|'
                  r'trans(?:action)?_costs?\w*|trade_costs?\w*|spread_costs?\w*|round_?trip_costs?\w*|cost_per_trade)\b', re.I)
BT = re.compile(r'back-?test|strategy|replay|_study|study_', re.I)
BT_DIR = re.compile(r'(?:^|/)(?:audit|adhoc|risk|wrds|[\w-]*_backtest|[\w-]*backtest[\w-]*)/')  # book studies live here (2026-12-01)
SIM = re.compile(r'\b(?:holdings?|positions?|shares|weights?|book|cash)\b[\s\S]{0,4000}\bfor\s+\w+(?:\s*,\s*\w+)*\s+in\s+[^\n:]*\b(?:dates|days|months|weeks|periods|rebal\w*|steps|sessions)\b'
                 r'|\bfor\s+\w+(?:\s*,\s*\w+)*\s+in\s+[^\n:]*\b(?:dates|days|months|weeks|periods|sessions)\b[\s\S]{0,4000}\b(?:holdings?|positions?|shares|weights?)\b')


def is_backtest(path, src):
    """A backtest: its path or text says so, it sits in a study folder (audit/, adhoc/, risk/, wrds/, *backtest*/), or its code
    steps a book (holdings / positions / shares / weights) through dates, days or months."""
    return bool(BT.search(path) or BT.search(src or '') or BT_DIR.search(path) or SIM.search(code_only(src or '')))


def code_only(src):
    """Python source without comments and string literals."""
    src = re.sub(r'("""|\'\'\')[\s\S]*?\1', ' ', src)
    src = re.sub(r'#[^\n]*', ' ', src)
    src = re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', ' ', src)
    return src


def hits(src): return sorted({m.group(0) for m in COST.finditer(code_only(src or ''))})


TRADES = re.compile(r'\b(?:sells?|selling|sold|trims?|trimm\w*|rebalanc\w*|turnover|realiz\w*|liquidat\w*)\b', re.I)
TAX_SRC = re.compile(r'flat_short_term_rate|flat_long_term_rate|review_settings')
TAX_USE = re.compile(r'\b\w*tax\w*\b', re.I)


BOOK_SIM = re.compile(r'\bcumsum\b|\bcumprod\b|\bfor\s+\w+\s+in\s+range\(|\bfor\s+\w+(?:\s*,\s*\w+)*\s+in\s+[^\n:]*\b(?:dates|days|months|weeks|periods|sessions)\b')
EXPO = re.compile(r'\b\w*(?:tgt|target|weight|expos|scale|stop|trim|cap|alloc|holding|position|book|vt_)\w*\b', re.I)
# Market cap is data, not a position cap (2026-12-07; same as project routines/backtest_cost.py 78acd4d): a study that reads
# a market-cap field (`P.cap`, `'cap'`) and uses no trade word does not count its bare `cap` / `caps` as an exposure path
# (wrds/code/nonpeer_fcf_leg.py, a no-book accuracy study, misfired on `for Y in range(` + `cap = P.cap.values`).
MCAP_FIELD = re.compile(r"""\.cap\b|\[\s*['"]cap['"]|['"]cap['"]\s*[\],]""")
TRADE_WORD = re.compile(r'\b(?:\w+_)?(?:entry|entries|exits?|sleeves?|buys?|buying|bought|trades?|trading|hold_\w+|holding_period)(?:_\w+)?\b', re.I)
NOT_SIM = re.compile(r'(?:^|/)(?:analy[sz]\w*|view\w*|fetch\w*|diag\w*|plot\w*|report\w*|universe|prep\w*|load\w*)\.py$')
# Module names are not exposure paths (2026-12-07): `import blend_weights as bw` (a panel builder) put `blend_weights` in the
# exposure set, so a no-book accuracy study with a year loop was refused (wrds/code/pe_peer_outlier.py). Import lines are dropped
# and a module's name is dropped where it prefixes an attribute (`blend_weights.build_panel`); names the code itself sets or
# imports from a module and then uses (`from sizer import vol_target`; `vol_target(...)`) still count.
IMPORT_LINE = re.compile(r'^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import[ \t]*(?:\([^)]*\)|[^\n]*)|import[ \t]+([^\n]+))', re.M)
# A trim level (`trim2`, `set_trim15`) is outlier trimming of a sample, not a position trim (pe_peer_outlier.py share_trim2_drops_any).
STAT_TRIM = re.compile(r'trim\d', re.I)


def drop_modules(c):
    """Code without import lines and without module names used as attribute prefixes."""
    mods = set()
    for m in IMPORT_LINE.finditer(c):
        if m.group(1): mods.update(x for x in m.group(1).split('.') if x)
        else: mods.update(x for part in m.group(2).split(',') for x in part.split(' as ')[0].strip().split('.') if x)
    c = IMPORT_LINE.sub(' ', c)
    return re.sub(r'\b(?:%s)\b(?=\s*\.)' % '|'.join(map(re.escape, sorted(mods))), ' ', c) if mods else c


def tax_missing(src, path=''):
    """True when backtest code trades but does not take tax on realized gains from review_settings.json tax. It trades when its
    code sells, trims, rebalances or realizes, or (in a study folder, any script but a read-only analyze/view/fetch/diag/plot/
    report/prep/load one) when it steps returns through time with an exposure, weight, target, stop or cap path (vectorised
    vol-target and stop studies change the book without the word "sell"). A bare `cap` read from a market-cap field is data,
    not an exposure path, nor is a module name or a trim level (2026-12-07)."""
    c = code_only(src or '')
    expo = {m.group(0) for m in EXPO.finditer(drop_modules(c)) if not STAT_TRIM.search(m.group(0))}
    if MCAP_FIELD.search(src or '') and not TRADE_WORD.search(re.sub(r'\bexit_multiple\w*', ' ', c)): expo -= {'cap', 'caps', 'CAP'}
    trades = TRADES.search(c) or (BT_DIR.search(path) and not NOT_SIM.search(path) and BOOK_SIM.search(c) and expo)
    return bool(trades) and not (TAX_SRC.search(src or '') and TAX_USE.search(c))


def _after_edit(inp):
    try: old = open(str(inp.get('file_path') or '')).read()
    except OSError: old = ''
    edits = inp.get('edits') or [inp]
    for e in edits:
        o, n = e.get('old_string') or '', e.get('new_string') or ''
        old = old.replace(o, n) if e.get('replace_all') else (old.replace(o, n, 1) if o else old + n)
    return old


TAX_MSG = ('BACKTEST TAX (RULES 36, Kilian 2026-12-01 "you\'re not sizing taxes in this are you? cmon this is obvious stuff"): this '
           'backtest sells or rebalances a taxable book but does not model tax on realized gains. Read the rates from '
           'valuation/data/review_settings.json tax (flat_short_term_rate, flat_long_term_rate; the trim band\'s inputs) and charge '
           'tax on each realized gain. Taxes are not trading costs: still no fee, commission, slippage or spread. No override.')


def check(tool, inp):
    if tool in ('Edit', 'Write', 'MultiEdit'):
        path = str(inp.get('file_path') or '')
        if not path.endswith('.py'): return None
        new = inp.get('content') if tool == 'Write' else inp.get('new_string')
        if tool == 'MultiEdit': new = '\n'.join(e.get('new_string') or '' for e in inp.get('edits') or [])
        full = new if tool == 'Write' else _after_edit(inp)
        if not is_backtest(path, full): return None
        h = hits(new)
        if not h and tax_missing(full, path): return TAX_MSG
    elif tool == 'Bash':
        cmd = str(inp.get('command') or '')
        m = re.search(r'(?:>|\btee\b)\s*["\']?(\S+\.py)\b', cmd)
        if not m or not is_backtest(m.group(1), cmd): return None
        h = hits(cmd)
        if not h and tax_missing(cmd, m.group(1)): return TAX_MSG
    else: return None
    if not h: return None
    return (f'BACKTEST COST (RULES 36, Kilian 2026-11-24 "no trading costs"; 11-30 "i know you can put this in code"): this backtest '
            f'code carries a per-trade cost ({", ".join(h[:6])}). Backtests count no fee, commission, slippage or spread: remove the '
            f'term entirely. No override.')


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'backtest_cost_check error: {e}\n')

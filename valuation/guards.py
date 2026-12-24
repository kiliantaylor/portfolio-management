"""Hard stops for project rules (Kilian 2026-11-05: "how do i make you follow the rules strictly" -> rules in scripts, not text).

A guarded step refuses to run unless the caller gives a reason with --why; every override is logged to
data/rule_overrides.jsonl (kept 90 days, pruned when nightly.py folds its shards: shared_log.py) so Kilian can see when and why a rule was bypassed.

    python3 guards.py log [N]     the last N overrides (default 20)
    python3 guards.py clear RULE SYM ROUND   drop the round's RULE bypasses from the bypass list once the check passes again (RECHECK)
"""
import datetime as dt, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'data', 'rule_overrides.jsonl')
KEEP_DAYS = 90
if HERE not in sys.path: sys.path.insert(0, HERE)
import shared_log  # rows in shard files, read back merged (RULES 34)


def _now(): return dt.datetime.now(dt.timezone.utc)


# Kilian 2026-11-05 "how do i make you follow the rules strictly": the stop and log every guarded rule uses
def need_why(rule, why, msg, **ctx):
    """Stop with `msg` unless `why` is given; a given reason is logged with the rule and context."""
    if not (why or '').strip():
        sys.exit(f'REFUSED ({rule}): {msg}\nTo go ahead anyway, re-run with --why "<reason>" (logged to data/rule_overrides.jsonl).')
    log(rule, why, **ctx)


def keep_row(r):
    """KEEP_DAYS prune, applied when nightly.py folds the log's shards (shared_log.compact_all)."""
    return r.get('utc', '') >= (_now() - dt.timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%dT%H:%MZ')


def log(rule, why, **ctx):
    """One row, in a shard file of its own (shared_log.append): a writer in another container never overwrites it."""
    shared_log.append(LOG, dict(utc=_now().strftime('%Y-%m-%dT%H:%MZ'), rule=rule, why=why, **ctx))


SPEED_BYPASS = ('pregate-diff', 'sheet-full-rebuild', 'sec-tagged-fetch', 'eps-tieout')  # the bypass list (guards.bypass_lines) / 29: listed to Kilian at finish (eps-tieout 2026-11-23, Kilian: "nope, you have to tell me")


def bypasses(symbol, update, since='', rules=SPEED_BYPASS):
    """Logged bypasses of RULES.md 16-18 for one update: rows naming this update, or this symbol with no update since `since`."""
    rows = shared_log.rows(LOG)
    gone = _cleared_at(rows)  # log order, not the minute stamp: a bypass logged in the same minute after a clear still shows
    return [r for i, r in enumerate(rows) if r.get('rule') in rules and r.get('symbol') == symbol
            and i > gone.get((r['rule'], symbol, r.get('update')), -1)
            and (r.get('update') == update or (not r.get('update') and since and r.get('utc', '') >= since[:16]))]


CLEARED = 'bypass-cleared'


def _cleared_at(rows):
    """(rule, symbol, update) -> log index of its latest clear."""
    return {(r.get('cleared_rule'), r.get('symbol'), r.get('update')): i for i, r in enumerate(rows) if r.get('rule') == CLEARED}
RECHECK = {'eps-tieout': lambda U, s: __import__('eps_tieout').refuse(U, s, 'bypass-clear')}  # exits REFUSED unless the check passes now
ROW_RECHECK = {'sec-tagged-fetch': lambda rows: __import__('secfacts').recheck_bypass(rows)}  # re-checked row by row, so rows logged with
# no round (update null, quoted at a finish by `since`) are cleared too; exits REFUSED unless every row passes now


# Kilian 2026-11-05 "how do i make you follow the rules strictly": the stop and log every guarded rule uses
def clear(rule, symbol, update):
    """Drop a round's logged bypasses of `rule` from the bypass list once the check passes again on that round (the rows stay in the
    log as history; a bypass logged later shows again). Only rules with a re-check route in RECHECK, run with no reason and no
    override; it exits on failure."""
    if rule not in RECHECK and rule not in ROW_RECHECK: sys.exit(f'REFUSED (bypass-clear): no re-check route for {rule}; add one to guards.RECHECK')
    rows = shared_log.rows(LOG)
    live = _cleared_at(rows)
    mine = [r for i, r in enumerate(rows) if r.get('rule') == rule and r.get('symbol') == symbol
            and (r.get('update') == update or (rule in ROW_RECHECK and not r.get('update')))
            and i > live.get((rule, symbol, r.get('update')), -1)]
    if not mine: sys.exit(f'REFUSED (bypass-clear): no open {rule} bypass for {symbol} round {update} in {LOG}')
    res = ROW_RECHECK[rule](mine) if rule in ROW_RECHECK else RECHECK[rule](update, symbol)
    for u in sorted({r.get('update') for r in mine}, key=str):
        log(CLEARED, f'{rule} passes again on {symbol} {update}: {(res or {}).get("how", "")}', symbol=symbol, update=u, cleared_rule=rule,
            **({'round': update} if u != update else {}))
    return res


def bypass_lines(symbol, update, since=''):
    return [f"BYPASS ({r['rule']}, {r['utc']}): {r.get('why')}" + (f" [{r.get('item') or r.get('url') or ''}]" if r.get('item') or r.get('url') else '')
            for r in bypasses(symbol, update, since)]


def ny_now():
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo('America/New_York'))


def session_open(now=None):
    """True between 9:30am and 4:15pm ET on a trading day (4:15 = when nightly.latest_close() counts today's bar)."""
    from staged_dates import HOLIDAYS
    n = now or ny_now()
    return n.weekday() < 5 and n.date().isoformat() not in HOLIDAYS and (9, 30) <= (n.hour, n.minute) < (16, 15)


if __name__ == '__main__':
    if sys.argv[1:2] == ['log']:
        rows = shared_log.lines(LOG)
        for l in rows[-int(sys.argv[2] if len(sys.argv) > 2 else 20):]: print(l.rstrip())
    elif sys.argv[1:2] == ['clear'] and len(sys.argv) == 5:
        r = clear(*sys.argv[2:5]); print(f'cleared {sys.argv[2]} bypass {sys.argv[3]} {sys.argv[4]}: {(r or {}).get("how", "")}')
    else: print(__doc__)

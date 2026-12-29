"""RULES 8 post-print report (Kilian 2026-11-04: "always tell me how the actuals compared to predictions and, if anything, was
identifiably wrong"; rules_detail/post-print-report-rule.md). name_update.py finish refuses a post-print update round (a print
after the base round, on or before the update date) unless update.json what_changed has:
  - a Markdown table whose header has an "Actual" column and an "Ours" column, with a revenue row and an EPS row;
  - our pre-print EPS from data/preprint_log.json for that print, when the log has one, written in the text (2 decimals);
  - a line that names what was wrong ("wrong", "missed because", "error") or says nothing identifiable was wrong.
    python3 post_print_check.py U SYM      prints the problems; exit 1 if any"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def print_date(U, s, base):
    """The print date this round follows, or None when no print falls in (base, U]."""
    import last_print
    lp = (last_print.last_all(U, [s]) or {}).get(s)
    return lp if lp and (base or '') < lp <= U else None


def problems(U, s, u=None, lp=None, log=None):
    u = u if u is not None else _j(os.path.join(HERE, 'runs', U, s, 'update.json'), {}) or {}
    lp = lp if lp is not None else print_date(U, s, u.get('base'))
    if not lp: return []
    t = str(u.get('what_changed') or '')
    P = []
    heads = [l for l in t.splitlines() if l.strip().startswith('|') and re.search(r'\bactuals?\b', l, re.I)]
    if not heads or not any(re.search(r'\bours?\b', h, re.I) for h in heads):
        P.append('no table with an "Ours" and an "Actual" column (actuals vs our pre-print model per driver, revenue, op income, EPS)')
    rows = [l for l in t.splitlines() if l.strip().startswith('|')]
    for item, rx in (('revenue', r'revenue|sales'), ('EPS', r'\bEPS\b')):
        if not any(re.search(rx, r, re.I) for r in rows): P.append(f'the table has no {item} row')
    log = log if log is not None else ((_j(os.path.join(HERE, 'data', 'preprint_log.json'), {}) or {}).get('rows') or {})
    row = log.get(f'{s} {lp}') if isinstance(log, dict) else None
    ours = (row or {}).get('ours_eps')
    if isinstance(ours, (int, float)) and f'{ours:.2f}' not in t:
        P.append(f'our pre-print EPS {ours:.2f} (data/preprint_log.json "{s} {lp}") is not in the report')
    if not re.search(r'\bwrong\b|\bmiss(?:ed)? because\b|\berror\b|nothing identifiable', t, re.I):
        P.append('no line naming what was wrong (or saying nothing identifiable was wrong)')
    return [f'POST-PRINT REPORT (RULES 8, print {lp}): {p}' for p in P]


if __name__ == '__main__':
    P = problems(sys.argv[1], sys.argv[2].upper())
    print('\n'.join(P) or 'ok'); sys.exit(1 if P else 0)

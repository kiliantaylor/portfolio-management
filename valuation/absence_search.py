"""Proof behind an absence claim (RULES.md 43): no message may say we never had a target, model or forecast on a name, or that
no bid, deal value or price was reported, until a logged search covered every store we keep and, for a deal or price, the
press including the bidder's home-market language.

  python3 absence_search.py search SYM [--name "Company"]   grep SYM (and the name) across valuation/data/*.json[l],
                                                             valuation/runs/*/*.json, runs/*/SYM folders and git history
                                                             (commit messages, git -c safe.directory=*); prints every hit
  python3 absence_search.py press SYM --query "Q" --lang xx --result "..."
                                                             after a WebSearch for the reported figure; --lang is the query's
                                                             language (en, ko, ja, zh, de, fr ...). A deal or price claim needs
                                                             a query naming the figure ("billion", "$", "per share", "bid",
                                                             "억", "조", "億" ...) and a query in a language other than en
  python3 absence_search.py clear SYM --why "..."           after reading every hit the search found: why none of them is
                                                             what the claim says is absent
  python3 absence_search.py status SYM [--deal]             what a claim on SYM still needs; exit 1 + REFUSED until complete

Rows go to data/absence_log.jsonl, keyed by session (CLAUDE_CODE_REMOTE_SESSION_ID); every row of the session counts, at any age. The thread-guard
wording check (absence rule) reads this log and checks each logged press query against the thread's own WebSearch calls."""
import concurrent.futures as cf, datetime as dt, glob, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import fscache; fscache.wide_glob()  # round folders listed side by side
import shared_log; from shared_log import append_jsonl  # each row in its own shard file (shared mount, RULES 34)
ROOT = os.path.dirname(HERE)
LOG = os.environ.get('ABSENCE_LOG') or os.path.join(HERE, 'data', 'absence_log.jsonl')
AREAS = ('data', 'runs', 'git')
AMOUNT = re.compile(r"\b(?:billion|million|bn|mn|trillion|bid|offer|price|valuation|value[ds]?|per share|premium|deal size|"
                    r"purchase price|takeover)\b|[$€£¥₩]|\d|[억조億兆亿万]", re.I)


def now(): return dt.datetime.now(dt.timezone.utc)
def session(): return os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID', '')


def _append(row):
    append_jsonl(LOG, row)


def _pattern(sym, name=None):
    parts = [rf"(?<![A-Za-z0-9_$.]){re.escape(sym)}(?![A-Za-z0-9_])"]
    if name: parts.append(r"(?i:" + re.escape(name) + r")")
    return re.compile('|'.join(parts))


def _snip(text, m):
    return re.sub(r'\s+', ' ', text[max(0, m.start() - 70): m.end() + 90]).strip()


def grep_files(files, rx, base):
    def one(p):
        try:
            with open(p, encoding='utf-8', errors='replace') as f: text = f.read()
        except OSError as e: return dict(file=os.path.relpath(p, base), error=str(e))
        ms = list(rx.finditer(text))
        return dict(file=os.path.relpath(p, base), n=len(ms), first=_snip(text, ms[0])) if ms else None
    with cf.ThreadPoolExecutor(16) as ex: return [h for h in ex.map(one, sorted(files)) if h]  # source: 16 readers, as in fscache.py: each file waits on the shared folder


def git_hits(sym, name=None, root=ROOT, run=None):
    """Commit messages naming SYM or the name, all branches. Raises RuntimeError when git fails (dubious ownership etc.)."""
    pat = rf"(^|[^A-Za-z0-9_]){re.escape(sym)}([^A-Za-z0-9_]|$)" + (f"|{re.escape(name)}" if name else '')
    cmd = ['git', '-c', 'safe.directory=*', '-C', root, 'log', '--all', '--format=%h %ad %s', '--date=short', '-E',
           f'--grep={pat}'] + (['-i'] if name else [])
    r = (run or subprocess.run)(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0: raise RuntimeError((r.stderr or 'git failed').strip()[:200])
    lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
    if name:  # -i also matched the ticker in lower case; keep lines where the ticker is upper case or the name appears
        rx = _pattern(sym, name); lines = [ln for ln in lines if rx.search(ln)]
    return lines


def search(sym, name=None, val=HERE, root=ROOT, run=None):
    sym = sym.upper(); rx = _pattern(sym, name)
    data = glob.glob(os.path.join(val, 'data', '*.json')) + glob.glob(os.path.join(val, 'data', '*.jsonl'))
    runs = glob.glob(os.path.join(val, 'runs', '*', '*.json'))
    hits, errors = {}, {}
    ex = cf.ThreadPoolExecutor(1); past = ex.submit(git_hits, sym, name, root, run)   # beside the files
    hits['data'] = grep_files(data, rx, val)
    hits['runs'] = grep_files(runs, rx, val) + [dict(file=os.path.relpath(d, val), n=1, first='run folder')
                                                 for d in sorted(glob.glob(os.path.join(val, 'runs', '*', sym)))]
    try: hits['git'] = past.result()
    except (RuntimeError, OSError, subprocess.SubprocessError) as e: errors['git'] = str(e); hits['git'] = []
    for k in ('data', 'runs'):
        bad = [h for h in hits[k] if h.get('error')]
        if bad: errors[k] = f'{len(bad)} files unreadable, e.g. {bad[0]["file"]}: {bad[0]["error"]}'
    row = dict(utc=now().strftime('%Y-%m-%dT%H:%M:%SZ'), kind='store', sym=sym, name=name or '', session=session(),
               covered=[k for k in AREAS if k not in errors], errors=errors,
               counts={k: len(hits[k]) for k in AREAS}, files=[h['file'] for h in hits['data'] + hits['runs'] if not h.get('error')][:80],
               git=hits['git'][:40], searched=dict(data=len(data), runs=len(runs)))
    _append(row)
    return row, hits


def log_press(sym, query, lang, result):
    if not query or not lang: raise ValueError('give --query (the WebSearch query, verbatim) and --lang')
    row = dict(utc=now().strftime('%Y-%m-%dT%H:%M:%SZ'), kind='press', sym=sym.upper(), query=query, lang=lang.lower(),
               result=result or '', session=session(), amount=bool(AMOUNT.search(query)))
    _append(row); return row


def clear(sym, why, log=None):
    if not (why or '').strip(): raise ValueError('--why must say what the hits are and why none is what the claim says is absent')
    if not [r for r in rows(sym, log=log) if r.get('kind') == 'store']: raise ValueError(f'no search logged for {sym.upper()} in this session: run search first')
    row = dict(utc=now().strftime('%Y-%m-%dT%H:%M:%SZ'), kind='cleared', sym=sym.upper(), why=why.strip(), session=session())
    append_jsonl(log or LOG, row)
    return row


def _age_h(r):
    try: return (now() - dt.datetime.strptime(r['utc'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)).total_seconds() / 3600
    except (KeyError, ValueError): return 1e9


def all_rows(log=None, sess=None):
    sess = session() if sess is None else sess
    out = []
    try:
        for line in shared_log.lines(log or LOG):
            try: r = json.loads(line)
            except ValueError: continue
            if r.get('session', '') == sess: out.append(r)  # Kilian 2026-12-21 "GET RID OF THEM": the session ties a row to its claim; no age limit
    except OSError: pass
    return out


def rows(sym, log=None, sess=None):
    return [r for r in all_rows(log, sess) if r.get('sym') == sym.upper()]


def refusal(sym, deal=False, log=None, sess=None, seen=None):
    """None when a message may say something about SYM never existed / was never reported, else why it may not.
    seen(query) -> True when the query is in the thread's own WebSearch calls (None = trust the log, e.g. on the CLI)."""
    sym = sym.upper(); R = rows(sym, log, sess)
    st = [r for r in R if r.get('kind') == 'store']
    cmd = 'python3 /mnt/project-files/valuation/absence_search.py'
    if not st: return f'{sym}: no store search logged in this session: run {cmd} search {sym} --name "Company"'
    last = st[-1]
    if last.get('errors'):
        return f'{sym}: the search failed on {", ".join(last["errors"])} ({"; ".join(last["errors"].values())[:160]}); fix it and search again'
    n = sum(last.get('counts', {}).values())
    if n and not any(r.get('kind') == 'cleared' and r['utc'] >= last['utc'] for r in R):
        found = (last.get('files') or [])[:4] + (last.get('git') or [])[:2]
        return (f'{sym}: the search found {n} hits ({", ".join(found)}{" ..." if n > len(found) else ""}); read them: the claim is '
                f'likely wrong. Only if none is what the claim says is absent: {cmd} clear {sym} --why "..."')
    if deal:
        P = [r for r in R if r.get('kind') == 'press' and (seen is None or seen(r['query']))]
        miss = []
        if not any(r.get('amount') for r in P): miss.append('a press search naming the figure (billion, $, per share, bid, 억 ...)')
        if not any(r.get('lang') not in ('en', '') for r in P): miss.append("a press search in the bidder's or company's home-market language (--lang ko, ja, zh, de ...)")
        if miss:
            unseen = [r['query'] for r in R if r.get('kind') == 'press' and seen is not None and not seen(r['query'])]
            return (f'{sym}: no ' + ' and no '.join(miss) + ' run with WebSearch in this thread and logged: '
                    f'{cmd} press {sym} --query "Q" --lang xx --result "..."' + (f' (logged but not in this thread\'s WebSearch calls: '
                    f'{", ".join(unseen[:2])})' if unseen else ''))
    return None


def main(a):
    if len(a) < 2 or a[0] not in ('search', 'press', 'clear', 'status'): print(__doc__); sys.exit(1)
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
    sym = a[1].upper()
    try:
        if a[0] == 'search':
            row, hits = search(sym, opt('--name'))
            print(f"searched {row['searched']['data']} data files, {row['searched']['runs']} run files, git history")
            for k in AREAS:
                print(f'{k}: {len(hits[k])} hits' + (f' (ERROR {row["errors"][k]})' if k in row['errors'] else ''))
                for h in hits[k][:40]:
                    print('  ' + (h if isinstance(h, str) else f"{h['file']} x{h.get('n', '?')}: {h.get('first') or h.get('error', '')}"[:240]))
        elif a[0] == 'press': r = log_press(sym, opt('--query'), opt('--lang'), opt('--result')); print(f"logged press search ({r['lang']}{', names a figure' if r['amount'] else ''})")
        elif a[0] == 'clear': clear(sym, opt('--why')); print(f'logged: {sym} hits read and cleared')
    except ValueError as e: sys.exit(f'REFUSED: {e}')
    why = refusal(sym, deal='--deal' in a or a[0] == 'press')
    if why: print(f'REFUSED (RULES.md 43): {why}'); sys.exit(1)
    print(f'COMPLETE: an absence claim on {sym} is backed by the logged search')


if __name__ == '__main__':
    main(sys.argv[1:])

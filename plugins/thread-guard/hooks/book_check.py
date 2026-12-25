#!/usr/bin/env python3
"""PreToolUse hook: no work and no message on an outdated book (RULES 32; Kilian 2026-11-30, after a sizing thread
worked on a book missing five page fills: "you have the outdated book after I explicitly said to never let that happen",
"don't let this happen again what do i need to do to force you to actually do stuff when i say it").

Before every Bash call and every thread message it runs valuation/book_sync.py --check, which folds any fill entered on
the Price Targets page (fills/ on main) into data/trades.json (reused for 60 seconds on an unchanged trades.json).
1. BOOK CHANGED. When trades.json differs from the last book this session saw (a fill folded now, by another session or
   by the nightly), the call is refused once with the new fills listed, so anything computed on the old book is redone.
2. BOOK STALE. When book_sync cannot confirm the book is current (GitHub unreachable, a fill fill_intake rejects), a
   message naming a held name, the book, shares, or a buy / sell / trim / add is refused with the BOOK-STALE reason.
   Bash still runs (the scripts that read the book refuse on their own, and a fix needs the shell).
3. NO GITHUB HERE. A session that cannot reach GitHub at all (the project-chat coordinator has no GitHub access) falls back
   to data/book_sync.json, the stamp book_sync.py writes only after it read the page fills on GitHub and folded them. The
   book counts as current only when that stamp is younger than STAMP_MAX_AGE, its trades_sha256 equals trades.json now,
   and every page fill it lists is in trades.json; otherwise rule 2 applies with the stamp's age in the reason. Only the
   GitHub-unreachable failure falls back: a fill that fill_intake rejects or a fill still missing after the fold refuses.
4. TYPED HOLDINGS. A command or script that types what he holds instead of reading the book is refused, right or wrong
   (Kilian 2026-12-23: "how many times have i told you that references to the live book absolutely must be correct", after a
   trim was worked out from a share count typed off a sizing print, which was not what he held). live_section() below puts the whole live
   book into every pre-send brief for the same reason.
Sessions without the project folder are not checked.
Tests: python3 plugins/thread-guard/hooks/test_book_check.py
"""
import hashlib, json, os, re, subprocess, sys, tempfile, time
sys.path.append(os.path.dirname(os.path.abspath(__file__)))   # also when a project script loads this file by its path
import settings_repo

VAL = os.environ.get('BOOK_CHECK_VAL_DIR', '/mnt/project-files/valuation')
STATE_DIR = os.environ.get('BOOK_CHECK_STATE_DIR', tempfile.gettempdir())
MESSAGES = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision',
            'mcp__hearthbot__post_widget')
STAMP_MAX_AGE = 600  # seconds; threads with GitHub rewrite the stamp at most every 60 s (book_sync.TTL) while they run
UNREACHABLE = ('cannot read the page fills on GitHub', 'timed out reading the page fills')
# the sentence the refusal itself tells you to send ("say only that the book cannot be checked right now") must pass
# (2026-12-08: the coordinator's "I can't check the book right now" was refused by this hook)
CANT_CHECK = re.compile(r"[^.!?;\n]*\b(?:can't|cannot|can\s+not|could\s+not|couldn't|unable\s+to)\s+(?:be\s+)?(?:check|checked|confirm|"
                        r"confirmed|verify|verified|read)\b[^.!?;\n]*\bbook\b[^.!?;\n]*[.!?]?"
                        r"|[^.!?;\n]*\bbook\b[^.!?;\n]*\b(?:can't|cannot|can\s+not|could\s+not|couldn't)\s+(?:be\s+)?(?:checked|confirmed|"
                        r"verified|read)\b[^.!?;\n]*[.!?]?", re.I)
REFRESHER = os.path.join(VAL, 'data', 'book_stamp_thread.json')  # {"thread_id": "cmsg_..."}: the thread that refreshes the stamp


def attach_hint():
    """Where GitHub is unreachable (the coordinator has no repo and no add_repo), the fast route to a fresh stamp: ask the
    standing refresher thread, which runs book_sync.py --check and answers in about a minute (2026-12-08: the coordinator
    waited 18 min for some thread to happen to refresh it)."""
    try: tid = json.load(open(REFRESHER))['thread_id']
    except (OSError, ValueError, KeyError, TypeError): tid = None
    ask = (f'Now: mcp__hearthbot__message_thread thread_id {tid} text "refresh book stamp", wait for its reply (about a minute), '
           'then send again. ' if tid else '')
    return (ask + 'If this session has the add_repo tool, attaching ' + settings_repo.repo() + ' lets book_sync '
            'read the fills itself. Meanwhile post without book content, or ')
BOOK_WORDS = re.compile(r'\b(book|held|holding|holdings|shares?|buy|buys|sell|sells|trim|trims|add|adds|position|positions|fills?)\b', re.I)


def trades():
    try: return json.load(open(os.path.join(VAL, 'data', 'trades.json')))['trades']
    except (OSError, ValueError, KeyError): return None


def held(T):
    pos = {}
    for t in T or []: pos[t['symbol']] = pos.get(t['symbol'], 0) + (t['shares'] if t['side'] == 'buy' else -t['shares'])
    return {s for s, n in pos.items() if n > 0}


def sync():
    """None when the book is current, else the BOOK-STALE reason."""
    try:
        r = subprocess.run([sys.executable, os.path.join(VAL, 'book_sync.py'), '--check'], capture_output=True, text=True, timeout=25)
    except subprocess.TimeoutExpired:
        return 'BOOK-STALE: book_sync.py timed out reading the page fills'
    return None if r.returncode == 0 else (r.stderr.strip().splitlines() or ['BOOK-STALE: book_sync.py failed'])[-1]


def stamp_fallback(stale, now=None):
    """None when GitHub was unreachable here but a fresh book_sync stamp proves the book current; else the reason."""
    if not any(u in stale for u in UNREACHABLE): return stale
    try:
        st = json.load(open(os.path.join(VAL, 'data', 'book_sync.json')))
        sha = hashlib.sha256(open(os.path.join(VAL, 'data', 'trades.json'), 'rb').read()).hexdigest()
        age = (time.time() if now is None else now) - float(st['checked_ts'])
        have = {t.get('fill_id') for t in json.load(open(os.path.join(VAL, 'data', 'trades.json')))['trades']}
        missing = sorted(set(st.get('page_fills') or []) - have)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return f'{stale}; no usable book_sync stamp to fall back on ({e!r})'
    if age < -60 or age > STAMP_MAX_AGE:
        return f'{stale}; the last GitHub-checked book_sync stamp is {int(age // 60)} min old (limit {STAMP_MAX_AGE // 60} min)'
    if st.get('trades_sha256') != sha:
        return f'{stale}; trades.json changed after the last GitHub-checked book_sync stamp ({st.get("checked_at")})'
    if missing:
        return f'{stale}; page fills in the last book_sync stamp are missing from trades.json: {missing}'
    return None


def text_of(inp):
    return json.dumps(inp, ensure_ascii=False)


def _plain(inp):
    """The message's own strings joined by newlines (json.dumps would glue sentences to keys and quotes)."""
    out = []
    def walk(x):
        if isinstance(x, str): out.append(x)
        elif isinstance(x, dict): [walk(v) for v in x.values()]
        elif isinstance(x, list): [walk(v) for v in x]
    walk(inp); return '\n'.join(out)


# a name for what he holds now: the word alone or with a plain qualifier (my_positions, held_now), never a compound that names another thing (trim_shares, book_value)
MINE = r'(?:(?:my|his|now|live|current|actual|real)_)*(?:held|holdings?|positions?|owned|shares|book|pos)(?:_(?:now|sh|shares|qty|counts?|today|held|current))*'
NAMED = re.compile(r"""(?<!\w)""" + MINE + r"""\\?['"]?\s*[:=]\s*(?:\{([^{}]{0,1500})|dict\(([^()]{0,1500}))""", re.I)
COUNT = re.compile(r"""\b([A-Z]{1,5})\b\\?['"]?\s*[:=]\s*\d+(?![\d.])""")
FIELD = re.compile(r"""(?<!\w)""" + MINE + r"""\\?['"]?\s*[:=]\s*(?:\{|dict\()[^=]{0,1500}?\b([A-Z]{1,5})\b\\?['"]?\s*[:=]\s*(?:\{|dict\()[^{}()]{0,200}?\bshares\\?['"]?\s*[:=]\s*\d+(?![\d.])""", re.I)
AS_OF = re.compile(r'\bbook as of (\d{4}-\d\d-\d\d)\b', re.I)


def typed_holdings(text, names, today=None):
    """The first place this command or script types a holding of a held name ('' for none)."""
    if any(d < (today or time.strftime('%Y-%m-%d')) for d in AS_OF.findall(text)): return ''
    for m in NAMED.finditer(text):
        if any(a in names for a in COUNT.findall(m[1] or m[2] or '')): return m[0]
    for m in FIELD.finditer(text):
        if m[1] in names: return m[0]
    if names:
        t = '|'.join(map(re.escape, sorted(names)))
        m = re.search(rf'(?<!\w)(?:{MINE}_(?:{t})|(?:{t})_{MINE})\s*=\s*\d+(?![\d.])', text, re.I)
        if m: return m[0]
    return ''


def is_test(p): return bool(re.fullmatch(r'test_\w*\.py', os.path.basename(str(p))))


def typed_reason(tool, inp, T):
    path = str(inp.get('file_path') or ''); text = str(inp.get('command') or inp.get('content') or inp.get('new_string') or '')
    if tool != 'Bash' and (not path.endswith(('.py', '.sh')) or is_test(path)): return None
    hit = typed_holdings(text, held(T))
    if hit and tool == 'Bash' and 'test_' in text:   # a made-up book going into a test file
        import shell_writes
        if shell_writes.writes_to(text, is_test, needles=('test_',), probes=('/x/test_x.py',), cwd=inp.get('cwd') or '/'): return None
    if hit and tool == 'Edit':   # a script on a past book carries its date elsewhere in the file
        try: hit = typed_holdings(open(path, encoding='utf-8').read() + '\n' + text, held(T)) and hit
        except OSError: pass
    return hit and (f'TYPED HOLDINGS (RULES 32): "{" ".join(hit.split())[:160]}" types what he holds. A typed copy is wrong at the next fill, and a count off a sizing '
                    'print is a size, not a holding. Read it: sys.path.insert(0, "/mnt/project-files/valuation"); import book; {p["symbol"]: p["shares"] for p in book.load()["positions"]}. '
                    'If these are not his holdings now, name them for what they are (target_shares, trim_shares, diluted_shares); for a past book put "book as of YYYY-MM-DD" with its date in a comment.') or None


READ_BOOK = ('import json, book, book_sync\nb = book.load(); b["trades"] = book_sync.trades(); print(json.dumps(b, default=str))')
SYNCED = 'import book_sync; book_sync._DONE = True\n'   # another session checked the fills on GitHub a moment ago
LIVE_HEAD = """=== LIVE BOOK (read just now by book.load() and book_sync.trades(); the only truth about what he holds) ===
Decide yourself which figures in the draft are about his own holdings, money or trades, and rework each one from here. Counts, lots, cost, cash and past trades must equal these at the decimals the draft prints. A sale's gain is worked lot by lot, oldest first, never from the average cost. A value, gain or share of the book depends on a price: rework it with these counts at the price and date the draft states or the record shows; a different stored close below never fails it by itself. A figure worked out from another count fails, also when a script printed it: a sizing run's size is what it wants, not what he holds. A figure the draft says belongs to a test's own made-up book, or to a past date, is judged on the record. Fail each contradiction and put the right figure in the corrected text."""


def live_section():
    """The whole live book for the pre-send auditor; '' where there is no project folder."""
    if not os.path.exists(os.path.join(VAL, 'book.py')): return ''
    try:
        run = lambda first='': subprocess.run([sys.executable, '-c', first + READ_BOOK], cwd=VAL, capture_output=True, text=True, timeout=30)
        r = run()
        if r.returncode and any(u in r.stderr for u in UNREACHABLE) and stamp_fallback(r.stderr) is None: r = run(SYNCED)   # no GitHub here (the project chat): the same proof check() accepts
        if r.returncode: raise RuntimeError((r.stderr.strip().splitlines() or ['no output'])[-1][:300])
        return LIVE_HEAD + '\n' + book_rows(json.loads(r.stdout)) + '\n\n'
    except Exception as e:
        return f'=== LIVE BOOK ===\n(could not be read: {e}). Every figure in the draft about what he holds, his money or his trades is unchecked: do not pass it as a fact.\n\n'


def book_rows(b):
    runs = os.path.join(VAL, 'runs'); day = max((d for d in (os.listdir(runs) if os.path.isdir(runs) else []) if re.fullmatch(r'\d{4}-\d\d-\d\d', d)), default='')
    out = []
    for p in b['positions']:
        try: size = f"; the {day} sizing run's size (not a holding): {json.load(open(os.path.join(runs, day, p['symbol'], 'decider.json')))['base_shares']} shares"
        except (OSError, ValueError, KeyError): size = ''
        close = f"stored close ${p['price']} on {p['price_date']}, value ${p['market_value']:,.2f}" if p.get('price') else 'no stored close'
        out.append(f"{p['symbol']}: holds {p['shares']} shares, total cost ${p['cost_basis']:,.2f}, {close}{size}\n  lots, sold in this order (the price paid is under Trades): "
                   + '; '.join(f"{l['shares']} bought {l['date']}, cost ${l['price']:.2f} a share" + (f" (more than was paid: it carries a wash-sale loss; held since {l['hold_from']} for tax)" if l.get('wash_from') else '') for l in p['lots']))
    out.append('Any name not listed above: he holds none.')
    s, c = b['totals']['equities_market_value'], b['cash_in_account']; x, t = b.get('external_cash_gross', b['cash_to_deploy_external']), b.get('tax_set_aside', 0.0)
    whole = s + c + x; pc = lambda w: f'{100 * s / w:.1f}% in stocks' if w > 0 else 'nothing in it'
    out.append(f'Money: stocks ${s:,.2f} at the stored closes; cash in the account ${c:,.2f}; cash outside it ${x:,.2f} before tax; tax set aside ${t:,.2f}.')
    out.append(f'Whole book: ${whole:,.2f} ({pc(whole)}); without the tax set aside ${whole - t:,.2f} ({pc(whole - t)}). The account alone, stocks and its cash without the outside cash: ${s + c:,.2f}.')
    out.append('Trades: ' + '; '.join(f"{t['date']} {t['side']} {t['shares']} {t['symbol']} at ${t['price']}" for t in b['trades']))
    out.append('Realized gains (after wash sales): ' + '; '.join(f"{r['date']} {r['symbol']} {r['shares']} sh {r['gain']:+,.2f} {'long' if r['long_term'] else 'short'}-term" for r in b.get('realized') or []))
    return '\n'.join(out)


def check(tool, inp, session, sync_fn=sync):
    if tool in ('Write', 'Edit'): return typed_reason(tool, inp, trades())
    if tool != 'Bash' and tool not in MESSAGES: return None
    if not os.path.exists(os.path.join(VAL, 'book_sync.py')): return None
    stale = sync_fn()
    if stale: stale = stamp_fallback(stale)
    T = trades()
    if T is None: return None
    ids = sorted(str(t.get('fill_id') or f"{t['date']} {t['symbol']} {t['side']} {t['shares']}") for t in T)
    state = os.path.join(STATE_DIR, f'book_check_{re.sub(r"[^A-Za-z0-9_-]", "", session or "none")}.json')
    try: seen = json.load(open(state))
    except (OSError, ValueError): seen = None
    json.dump(ids, open(state, 'w'))
    if seen is not None and seen != ids:
        new = [t for t in T if str(t.get('fill_id') or f"{t['date']} {t['symbol']} {t['side']} {t['shares']}") not in set(seen)]
        gone = sorted(set(seen) - set(ids))
        rows = '; '.join(f"{t['date']} {t['side']} {t['shares']} {t['symbol']} @ {t['price']}" for t in new) or 'none'
        return (f'BOOK CHANGED (RULES 32): trades.json changed since this session last read it. New trades: {rows}'
                + (f'; removed fill ids: {gone}' if gone else '') + '. Re-read the book (book.load() / trades.json) and redo '
                'anything sized, counted or written on the old book before you run or say it.')
    if tool == 'Bash' and typed_reason(tool, inp, T): return typed_reason(tool, inp, T)
    if stale and tool in MESSAGES:
        txt = CANT_CHECK.sub(' ', _plain(inp))
        names = [s for s in held(T) if re.search(r'(?<![A-Za-z0-9])' + re.escape(s) + r'(?![A-Za-z0-9])', txt)]
        if names or BOOK_WORDS.search(txt):
            return (f'{stale} (RULES 32). This message names {", ".join(names) or "the book"}, which cannot be confirmed '
                    'current. ' + (attach_hint() if any(u in stale for u in UNREACHABLE) else '') + 'fix the fill source first '
                    '(python3 /mnt/project-files/valuation/book_sync.py), or say only that the book cannot be checked right now.')
    return None


if __name__ == '__main__':
    try: ev = json.load(sys.stdin)
    except ValueError: sys.exit(0)
    reason = check(ev.get('tool_name', ''), ev.get('tool_input') or {}, ev.get('session_id'))
    if reason:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': reason}}))

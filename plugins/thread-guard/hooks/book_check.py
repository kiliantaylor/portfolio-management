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
Sessions without the project folder are not checked.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_book_check.py
"""
import hashlib, json, os, re, subprocess, sys, tempfile, time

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
    return (ask + 'If this session has the add_repo tool, attaching kiliantaylor/portfolio-management-settings lets book_sync '
            'read the fills itself. Meanwhile post without book content, or ')
# a Markdown link's text names where it goes (a thread title such as "Add reported quarters to AMAT model", a PR, a doc),
# not a claim about the book (12-18: a reminder linking that thread was refused for naming AMAT and "add")
LINK = re.compile(r'\[[^\]\n]{1,200}\]\((?:#cmsg_\w+|#[\w/-]+|https?://[^)\s]+)\)')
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


def check(tool, inp, session, sync_fn=sync):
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
    if stale and tool in MESSAGES:
        txt = CANT_CHECK.sub(' ', LINK.sub(' ', _plain(inp)))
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

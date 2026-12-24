#!/usr/bin/env python3
"""A decision card and its context go out together.

Kilian 2026-12-23: "you didn't post a card immediately it should always be posted concurrently with the context", "enforce it lol".
The gap came from checking and auditing the card only after its context had gone out. So the two are checked and audited as one
pair before either goes:

    python3 card_pair.py pair CONTEXT.md CARD.json [CARD2.json ...] [--replaces N:M ...]    each card file is the card tool's input as JSON

It runs the send checks on all of it, saves the pair and prints one audit prompt; run again once the audit passed (or with the
files of its corrected text) it says what to send. audit_gate.py asks hold() before a message or a card goes: a card needs a pair
whose context has gone out, a pair's context needs the whole pair passed. As a hook on every call it keeps the thread to the
cards it owes once the context is out, until they are out, Kilian writes, or OWED_S is over. A card
that must change after its context went out goes in a new pair, whose short context says what changed; --replaces N:M says
that its card M takes the place of owed card N. When the pair's audit could not run, the context goes out under audit_gate.py's
"the reviewer is down" words and the cards follow. A reply under way_out.py's mark is never held here. Tests: python3 test_card_pair.py
"""
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import datetime as dt, glob, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OWED_S = 300   # RULES 57: he hears something within 5 minutes
POST = 'mcp__hearthbot__post_message'
CARDS = ('mcp__hearthbot__request_decision', 'mcp__hearthbot__ask_decision')
MARK = 'Not reviewed'   # how way_out.LABEL and OPEN, and audit_gate.DOWN and DOWN_OPEN, start
# What a thread may still do before it has tried the card: the calls that clear another check's refusal, and loading a tool.
CLEARS = ('mcp__hearthbot__update_progress_checklist', 'mcp__hearthbot__read_thread', 'mcp__hearthbot__read_messages_by_id',
          'mcp__hearthbot__read_project_chat', 'ReadNotifications', 'ToolSearch')
SPEAKS = (POST, 'mcp__hearthbot__post_widget', 'mcp__hearthbot__no_reply_needed')
HEAD = ('CARD AND CONTEXT TOGETHER (Kilian 2026-12-23: "it should always be posted concurrently with the context", "enforce it lol"): ')


def how():
    import session_log
    return (f'write the context to CONTEXT.md and each card\'s input to a JSON file, run python3 {session_log.stable("card_pair.py")} pair CONTEXT.md '
            'CARD.json [CARD2.json ...], have the pair audited once with the prompt it prints, then send the context and right after it each card.')


def squash(s): return ' '.join(str(s or '').split())


def ident(card):
    """Which card this is: every word he reads on it (two of 2026-12-23 had the same question and labels and other targets)."""
    import audit_gate as A
    return squash(A.text_of(CARDS[0], card))


def text(pair):
    """The pair as the one text that is audited."""
    import audit_gate as A
    return str(pair.get('context') or '') + ''.join(f'\n\n--- CARD {n}, SENT RIGHT AFTER THE TEXT ABOVE ---\n\n' + A.text_of(CARDS[0], c) for n, c in enumerate(pair.get('cards') or [], 1))


def folder():
    import audit_gate as A
    return A.BRIEF_DIR   # guarded: the session cannot write there itself


def sid(path): return os.path.basename(str(path).split('/subagents/')[0]).replace('.jsonl', '')


def saved(path):
    """This session's pairs, newest first."""
    out = []
    for p in glob.glob(os.path.join(glob.escape(folder()), f'pair-{glob.escape(sid(path))}-*.json')):
        try:
            with open(p, encoding='utf-8') as f: d = json.load(f)
            if isinstance(d, dict) and d.get('cards'): out.append(d)
        except (OSError, ValueError): continue
    return sorted(out, key=lambda d: d.get('at') or 0, reverse=True)


def save(pair, path):
    import audit_gate as A
    os.makedirs(folder(), exist_ok=True)
    p = os.path.join(folder(), f'pair-{sid(path)}-{A.key(text(pair))}.json')
    with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(dict(pair, at=time.time()), f, ensure_ascii=False)
    os.replace(p + '.tmp', p)


def _when(e):
    try: return dt.datetime.fromisoformat(str(e.get('timestamp')).replace('Z', '+00:00')).timestamp()
    except ValueError: return None


def calls(path):
    """Every message and card call of the record, in order: [tool, input, when it was called, when it went out (None: it did not)]."""
    import audit_gate as A
    out, by = [], {}
    for e in A._lines(A.main_log(path)):
        if e.get('isSidechain'): continue
        c = (e.get('message') or {}).get('content')
        for b in c if isinstance(c, list) else []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') in (POST,) + CARDS and isinstance(b.get('input'), dict):
                by[b.get('id')] = row = [b['name'], b['input'], _when(e), None]; out.append(row)
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in by and not b.get('is_error') and not A._flat(b.get('content')).startswith('refused by '):
                by[b['tool_use_id']][3] = _when(e)
    return out


def out_at(pair, rows):
    """When this pair's context went out, None when it has not."""
    import audit_gate as A
    want = squash(pair.get('context'))
    return next((r[3] for r in reversed(rows) if r[0] == POST and r[3] and squash(A.undown(str(r[1].get('text') or ''))) == want), None)


def left(pair, rows, since):
    """Its cards that have not gone out since then."""
    done = [ident(r[1]) for r in rows if r[0] in CARDS and r[3] and r[3] >= since]
    return [c for c in pair['cards'] if ident(c) not in done]


def wrote_since(path, t):
    """Has Kilian written since then (his times are whole seconds)? Yes when it cannot be read, so nothing is held on a guess."""
    import contextlib, io
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import thread_guard as T
            return any(e[0] == 'h' and e[1].timestamp() >= int(t) for e in T._events(path)[1])
    except Exception: return True


def owed(path, now=None):
    """(the cards the thread owes now, was a card tried since the last thing of this pair went out)."""
    pairs = saved(path)
    if not pairs: return [], False
    rows, now = calls(path), now or time.time()
    outs = [(t, p) for p in pairs for t in [out_at(p, rows)] if t]
    if not outs: return [], False
    t = max(t for t, _ in outs)
    pair = next(p for u, p in outs if u == t)   # the newest pair of the context that went out last
    cards = left(pair, rows, t) if now - t < OWED_S else []
    if not cards or wrote_since(path, t): return [], False
    last = max([t] + [r[3] for r in rows if r[0] in CARDS and r[3]])
    return cards, any(r[0] in CARDS and not r[3] and (r[2] or 0) >= last for r in rows)


def still(path):
    """The cards of pairs whose context has gone out that Kilian has not got, however long ago that was (way_out.debts); owed() is only the
    strict hold right after the context."""
    try:
        import audit_gate as A, way_out as W
        names = {k for k, v in W.debts(path)['entries'].items() if v['state'] == 'owed'}
        rows, got = calls(path), {}
        for p in saved(path):
            for c in p['cards'] if out_at(p, rows) else []:
                if A.key(A.text_of(CARDS[0], c))[:6] in names: got.setdefault(ident(c), c)
        return list(got.values())
    except Exception: return owed(path)[0]


def gone(path, rows):
    """The cards another took the place of. One that a later context brought back is not among them."""
    out = set()
    for t, p in sorted(((t, p) for p in saved(path) for t in [out_at(p, rows)] if t), key=lambda x: x[0]):
        out = (out | set(p.get('replaced') or [])) - {ident(c) for c in p['cards']}
    return out


def refused(pair, path, cards_only=False):
    """What the send checks would refuse in this pair, each card read as if its context had been posted."""
    import audit_gate as A
    from concurrent.futures import ThreadPoolExecutor
    jobs = ([] if cards_only else [(str(pair['context']), None)]) + [(json.dumps(c, ensure_ascii=False), str(pair['context'])) for c in pair['cards']]
    with ThreadPoolExecutor(4) as ex: got = list(ex.map(lambda j: A.prechecks(j[0], A.main_log(path), context=j[1]), jobs))
    return [x for no, _ in got for x in no], [x for _, notes in got for x in notes]


def passed(pair, path):
    import audit_gate as A
    return A.verdicts(path, text(pair), sending=True)[0] == 'pass'


def down(pair, path):
    """Why this pair's audit could not run, '' when it could: its texts may then go unreviewed, and say so."""
    import audit_gate as A
    return '' if passed(pair, path) else A.outage(text(pair), path)


def unread(tool, inp, path):
    """Is this, which hold() let go, a text of a pair whose audit could not run?"""
    if tool == POST:
        import audit_gate as A
        body = str(inp.get('text') or ''); base = A.undown(body)
        return base != body and any(squash(p['context']) == squash(base) and down(p, path) for p in saved(path))
    rows = calls(path) if tool in CARDS else []
    return bool(rows) and any(ident(inp) in [ident(c) for c in p['cards']] and out_at(p, rows) and down(p, path) for p in saved(path))


def hold(tool, inp, path):
    """Why this message or card may not go out now, None when this rule has nothing against it."""
    if tool == POST:
        import audit_gate as A
        body = str(inp.get('text') or ''); base = A.undown(body)
        pair = next((p for p in saved(path) if squash(p['context']) == squash(base)), None) if base != body or not body.startswith(MARK) else None
        if pair is None: return None
        why = down(pair, path)
        if why and not body.startswith(A.down_label(path)): return HEAD + f'the audit of this pair could not run ({why}). ' + unreviewed(path)
        if not why and base != body: return HEAD + 'no audit of this pair has failed to run, so the context goes without those words, once the pair has passed.'
        if not why and not passed(pair, path): return HEAD + 'this is the context of a pair that has not passed its audit, so it waits for its card. Audit the pair with the prompt card_pair.py printed; after a corrected text, run it again with the corrected files. ' + \
                f'If the auditor ends with no verdict or cannot be started, run that prompt once with subagent_type "{A.STANDIN}"; if that gives none either, the context goes out as "{A.down_label(path)}<the context>".'
        if inp.get('last_message'): return HEAD + 'send the context without last_message: its card comes right after it.'
        miss = [c for c in still(path) if ident(c) not in {ident(x) for x in pair['cards']} | set(pair.get('replaced') or [])]
        if miss: return HEAD + 'an earlier card is still owed to him: ' + '; '.join(f'"{squash(c.get("question"))}"' for c in miss) + '. Send it first, or run card_pair.py pair again for this context: it says how to take that card in or put another in its place.'
        no, _ = refused(pair, path, cards_only=True)
        if no: return HEAD + 'its card would be refused now, so the context waits. Fix the card and run card_pair.py pair again:\n- ' + '\n- '.join(no)
        return None
    if tool in CARDS:
        rows = calls(path)
        for p in saved(path) if ident(inp) not in gone(path, rows) else []:
            t = out_at(p, rows)
            if not t or ident(inp) not in [ident(c) for c in left(p, rows, t)]: continue
            since = max(t, p.get('at') or 0)
            if time.time() - since < OWED_S and not wrote_since(path, since) and (passed(p, path) or down(p, path)): return None
            return HEAD + f'its pair has not passed, or Kilian wrote or {OWED_S // 60} minutes went by since. Run card_pair.py pair again with the same files: an unchanged pair that passed needs no new audit.'
        return HEAD + ('no context of this card has gone out as its pair. ' + how() + ' If its context is already out and the card changed, the new context is a short message that says what changed and why.')
    return None


def unreviewed(path):
    import audit_gate as A
    return f'Send the context as "{A.down_label(path)}<the context>", without last_message, and right after it each card as it is.'


def hook(ev):
    if ev.get('agent_id'): return None
    path, tool, inp = ev.get('transcript_path'), str(ev.get('tool_name') or ''), ev.get('tool_input') or {}
    if ev.get('hook_event_name') == 'Stop' and ev.get('stop_hook_active'): return None
    if tool in CARDS + CLEARS or (tool == POST and str(inp.get('text') or '').startswith(MARK)): return None
    cards, tried = owed(path)
    if cards and tool == POST:   # the context of a new pair that accounts for every card owed; hold() lets it go once that pair passed
        new = next((p for p in saved(path) if squash(p['context']) == squash(inp.get('text'))), None)
        if new and {ident(c) for c in cards} <= {ident(c) for c in new['cards']} | set(new.get('replaced') or []): return None
    if not cards or (tried and tool and tool not in SPEAKS): return None
    names = '; '.join(f'"{squash(c.get("question"))}"' for c in cards)
    return HEAD + (f'the context is out, and its card is still owed: {names}. ' + ('Put right what refused it and send it, or send a new pair in its place (card_pair.py pair, with a short context that says what changed); nothing else goes to him first.' if tried else 'Send it now, before anything else.')
                   + f' This ends when it is out, when he writes, or {OWED_S // 60} minutes after the context.')


def main(a):
    if a[:1] == ['pair'] and len(a) >= 3:
        import audit_gate as A, card_check as C
        swaps = [tuple(map(int, n.split(':'))) for x, n in zip(a, a[1:]) if x == '--replaces' and re.fullmatch(r'\d+:\d+', n)]
        files = [x for x, before in zip(a[1:], a) if x != '--replaces' and before != '--replaces']
        pair = {'context': open(files[0], encoding='utf-8').read().strip(), 'cards': []}
        for f in files[1:]:
            try: c = json.load(open(f, encoding='utf-8'))
            except ValueError as e: sys.exit(f'{f}: not JSON ({e})')
            if not isinstance(c, dict) or not squash(c.get('question')) or len({squash(o.get('label')) for o in c.get('options') or [] if isinstance(o, dict)}) < 2: sys.exit(f'{f}: not a card\'s input (a question and two or more options with labels)')
            pair['cards'].append(c)
        if not pair['context'] or not pair['cards']: sys.exit(__doc__)
        path = A.newest_log()
        out, mine = out_at(pair, calls(path)) is not None, [ident(c) for c in pair['cards']]
        if out and not any(squash(p['context']) == squash(pair['context']) and [ident(c) for c in p['cards']] == mine for p in saved(path)):
            sys.exit('NOT BUILT: this context is already with him. For another card, or a changed one, write a new short context that says what changed and why.')
        due = still(path)
        old = [ident(c) for c in due]
        swaps = {n: m for n, m in swaps if 0 < n <= len(old) and 0 < m <= len(mine) and old[n - 1] not in mine and mine[m - 1] not in old}
        open_ = [(n, c) for n, c in enumerate(due, 1) if ident(c) not in mine and (n not in swaps or list(swaps.values()).count(swaps[n]) > 1)]
        if open_: sys.exit('NOT BUILT: these cards are still owed. Put each in this pair as it is, or name the new card of this pair, one for each, that takes its place (M: its place in this command):\n' + '\n'.join(f'  --replaces {n}:M   "{squash(c.get("question"))}" ({", ".join(squash(o.get("label")) for o in c["options"])})' for n, c in open_))
        before = next((p.get('replaced') or [] for p in saved(path) if text(p) == text(pair)), [])   # run again: what it replaced stays replaced
        pair['replaced'] = list(dict.fromkeys(before + [old[n - 1] for n in swaps]))
        no, notes = refused(pair, path, cards_only=out)
        if no: print('NOT BUILT: these send checks would refuse this pair, so fix it first (no audit is spent on it):\n- ' + '\n- '.join(no)); return 1
        if notes: print('Notes from the wording checks (fix any that apply before the audit):\n- ' + '\n- '.join(dict.fromkeys(notes)) + '\n', file=sys.stderr)
        C.record_draft(pair['context'])
        save(pair, path)
        if passed(pair, path):   # saved again above, so its time runs from now
            print('PASSED. Send now, one right after the other: ' + ('' if out else 'the context (post_message, without last_message), then ') + 'each card in this order. Nothing else in between.'); return 0
        if down(pair, path): print(f'ITS AUDIT COULD NOT RUN ({down(pair, path)}). ' + (unreviewed(path) if not out else 'Its context is out: send each card as it is, now.') + ' Or audit it again:')
        try: A.record_ok(path); b = A.brief(json.dumps(pair, ensure_ascii=False), log=path)
        except A.RecordMissing as e: print('NOT BUILT: ' + str(e), file=sys.stderr); return 2
        except Exception as e:   # as audit_gate.ready_build: a brief that cannot be built is an outage, never a card that cannot be sent
            with open(A.ready_paths(A.key(text(pair)))[1], 'w', encoding='utf-8') as f: f.write(A.CRASHED)
            print(f'ITS AUDIT COULD NOT RUN (its brief could not be built: {e!r}). ' + unreviewed(path)); return 0
        print(A.save_brief(b, path)); return 0
    if a: sys.exit(__doc__)
    try: ev = json.load(sys.stdin)
    except ValueError: return 0
    why = hook(ev)
    if why:
        print(json.dumps({'decision': 'block', 'reason': why} if ev.get('hook_event_name') == 'Stop' else
                         {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': why}}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

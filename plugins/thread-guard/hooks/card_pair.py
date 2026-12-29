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
that its card M takes the place of owed card N. When the pair's audit could not run, the context goes out as it is and the cards
follow. A reply that way_out.py handed over goes past this check like any other.

NO CHECK LEAVES A CARD STUCK (Kilian 2026-12-24, on a card its thread could not finish and could not say why: "blocking cards is the same
class of error as not being allowed to respond to me, there should be no case where you don't know why you can't finish a card").
What a refusal says decides, not which check says it (sort()):
  hold  the thread clears it itself by one act: a wrong figure (put right or taken out), a refused word, a step that comes first (HOLDS);
  gap   anything else, a refusal nobody listed and one with no reason too. The card can go, and the context tells it (OPENINGS):
            ... pair CONTEXT.md CARD.json --gap ID "why that stands, in plain words"      also: pair - , the whole pair as JSON on stdin:
            {"context": "...", "cards": [{...}], "gaps": {"ID": "why"}, "replaces": ["N:M"]}
run.py asks release() before a refusal of a card, or of a pair's context, stands. It gives way only to what that pair told him.
Tests: python3 test_card_pair.py, python3 test_card_out.py
"""
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import datetime as dt, glob, hashlib, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OWED_S = 300   # RULES 57: he hears something within 5 minutes
POST = 'mcp__hearthbot__post_message'
CARDS = ('mcp__hearthbot__request_decision', 'mcp__hearthbot__ask_decision')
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


# ---- what holds a card, and what is only told ----
FIGURE, WORD, STEP, GAP = 'figure', 'word', 'step', 'gap'
WRONG = 'WRONG FIGURE: '
PUT_RIGHT = 'put the right figure, or take it out of the text'
HOLDS = [   # (check, how its own refusal starts, kind, the act that clears it)
    ('figure_check.py', r'UNSOURCED FIGURE \(|UNRECONCILED GAP \(', FIGURE, PUT_RIGHT),
    ('book_check.py', r'BOOK CHANGED \(RULES 32\)|[^\n]*\(RULES 32\)', FIGURE, 'read the book again, then ' + PUT_RIGHT),
    ('target_label_check.py', r'TARGET LABEL \(', FIGURE, PUT_RIGHT + ', or give it its right name'),
    ('wording_check.py', 'EXACT-WORD RULE', WORD, 'say it in other words'),
    ('kilian_log.py', 'KILIAN LOG:', WORD, 'say it in other words'),
    ('promise_check.py', 'PROMISE WITH NOTHING BEHIND IT|A NOTE IS NO FIX', WORD, 'take the promise or the note out, as its refusal shows'),
    ('rec_guard.py', 'REJECTED TEST', STEP, 'take the test he rejected out of the card, its context and its case'),
    ('rec_guard.py', 'NO TEST BEHIND IT', STEP, 'link the study result or opened source that tested it, or recommend what is live now'),
    ('thread_guard.py', 'KILIAN IS WAITING|LOOK FOR KILIAN|UPDATE KILIAN|KILIAN IS OWED|LONG COMMAND', STEP, 'do what it names first'),
    ('answer_first.py', 'POST A STATUS', STEP, 'post the status first'),
    ('stop_check.py', r'STOP \(RULES 41|RUN IT ALONE \(RULES 41', STEP, 'he ordered this work to stop, and only he ends that'),
    ('audit_gate.py', r'PRE-SEND AUDIT \(|CARD AND CONTEXT TOGETHER \(', STEP, 'do the step it names'),
    ('card_pair.py', r'CARD AND CONTEXT TOGETHER \(', STEP, 'do the step it names'),
]
# In words he can follow, and about our check only: "No model set holds this choice, so the options' figures weren't compared with a model" failed
# its review twice on 2026-12-28, as internal wording that contradicts a dry run told beside it, and tell() puts an opening back whenever it is edited.
# An error's own name (not-compared, checks-unfinished) is for the thread and the reviewer (told_section), not for him.
OPENINGS = {   # what Kilian reads of a gap; {l}: the option, {f}: ' ' + what the check itself says, or why that can't be quoted
    'full-case': 'The recommendation has no full written case that passed our review in this thread.{f}',
    'no-model-set': "Our automatic check compares a card's figures with the options saved in each company's model. This choice isn't saved there, so that check compared nothing.",
    'other-options': "The options saved in the model for this question differ from the ones here, so our automatic check didn't cover every option here.{f}",
    'fewer-options': "The model has more options saved for this question than this card offers.{f}",
    'not-compared': "Our automatic check failed before it could compare this card's figures with the ones saved in the model.",
    'checks-unfinished': "Our automatic check of the options didn't finish.",
    'set-card': "The copy of this choice saved in the model has a fault.{f}",
    'target': '"{l}" has no research target (12m).',
    'refused': 'Our model checks refuse {l} as it stands.{f}',
    'live-fails': 'The live figures this is about already fail one of our checks.{f}',
    'app': 'The app refused this step: {l}.',
}
OTHER = 'One of our checks refused this card{f}'
NO_WORDS = " Its own words can't be quoted here, because our checks refuse a figure or a word in them."
TOLD = 'Not checked: '
ITEM = re.compile(r'^- (.*(?:\n(?!- |CARD REFUSED|Fix:|Also ).*)*)', re.M)
SENTENCE = re.compile(r'Put this sentence in the context message: "(.*)"\s*$', re.S)


def mark(text): return hashlib.sha256(re.sub(r'\d', '', squash(text)).encode()).hexdigest()[:8]


def sort(name, reason):
    """The refusal of one check in its parts: [{'check', 'kind', 'id' (a gap's), 'says' (the finding), 'clear' (what clears it)}]."""
    reason = '' if str(reason or '').strip() in ('', 'refused') else str(reason).strip()
    part = lambda kind, says, clear, gid='': {'check': name, 'kind': kind, 'id': gid, 'says': squash(says), 'clear': clear}
    for check, starts, kind, clear in HOLDS:
        if name == check and re.match(starts, reason): return [part(kind, reason, clear)]
    items = ITEM.findall(reason) if name in ('card_check.py', 'rec_guard.py') else []
    if name == 'rec_guard.py' and reason.startswith('FULL CASE') and items: return [part(GAP, items[0].split('\n')[0], 'write the full case and have it pass', 'full-case')]
    out = []
    for x in items:
        says, _, how = x.partition('\n'); m = re.match(r'\[([a-z-]+(?::.*?)?)\] (?=\S)', says)
        if says.startswith(WRONG): out.append(part(FIGURE, x, PUT_RIGHT))
        elif m: out.append(part(GAP, says[m.end():], squash(how) or 'do what is missing', m[1]))
        else: out.append(part(FIGURE, x, PUT_RIGHT) if WRONG in x else part(GAP, says, squash(how) or 'do what is missing', f'{name}-{mark(says)}'))
    return out or [part(FIGURE, reason, PUT_RIGHT) if WRONG in reason else part(GAP, reason.split('\n')[0], 'do what it asks', f'{name}-{mark(reason)}')]


def words(p):
    return f'{p["check"]} [{p["id"] or p["kind"]}]: {p["says"] or "it gave no reason"}\n    TO CLEAR IT: {p["clear"]}' + (f'; or tell it: --gap "{p["id"]}" "<why that stands, in plain words>"' if p['kind'] == GAP else '')


def ask(jobs, path, files=None):
    """What the hooks checks.json starts for each (tool, input, context) say to it now, as the app would start them, with nothing recorded:
    (the parts of every refusal, one list per job, the wording notes). files: only these checks."""
    import audit_gate as A, run
    main = A.main_log(path); hooks = json.load(open(os.path.join(HERE, 'checks.json'), encoding='utf-8'))['hooks'].get('PreToolUse') or []
    def heard(name, code, said):   # what one check said: (its refusals, its notes)
        if code is None: return [], []   # the app lets a call through when its hook runs out of time
        got, notes = [], []
        for l in said.splitlines():
            try: d = json.loads(l)
            except ValueError: continue
            if not isinstance(d, dict): continue
            h = d.get('hookSpecificOutput') or {}
            if h.get('permissionDecision') in ('deny', 'ask'): got += sort(name, h.get('permissionDecisionReason'))
            elif d.get('decision') == 'block': got += sort(name, d.get('reason'))
            elif h.get('additionalContext') and name in A.PRE_NOTE: notes.append(f'{name}: {h["additionalContext"]}')
        return got or (sort(name, '') if code == 2 else []), notes
    out, notes, runs = [[] for _ in jobs], [], []
    for n, (tool, inp, context) in enumerate(jobs):
        ev = json.dumps({'hook_event_name': 'PreToolUse', 'tool_name': tool, 'tool_input': inp, 'session_id': sid(main), 'transcript_path': main, 'tool_use_id': 'precheck', 'cwd': os.getcwd()})
        env = dict({} if context is None else {'CARD_CONTEXT': context}, THREAD_GUARD_DRY='1')
        for m in hooks:
            if m.get('matcher') and m['matcher'] != '*' and not re.fullmatch(m['matcher'], tool): continue
            for h in m['hooks']:
                name = os.path.basename(h['command'].split()[-1].strip('"'))
                if 'run.py' in h['command'] and (files is None or name in files): runs.append((n, (name, h.get('timeout') or 60, ev, env)))
    for (n, _), (name, code, said, _) in zip(runs, run.side_by_side([c for _, c in runs], '')):   # message and cards at once, all from this process: never a Python for each check (Kilian 2026-12-24: "ok so never do that")
        got, more = heard(name, code, said); out[n] += got; notes += more
    return out, notes


def jobs_of(pair): return [(POST, {'text': str(pair['context'])}, None)] + [(CARDS[0], c, str(pair['context'])) for c in pair['cards']]


def same(a, b): return a['id'] == b['id'] and mark(a['says']) == mark(b['says'])


def opening(p, quote=True):
    """What Kilian reads of this gap before the thread's own words."""
    k, _, label = p['id'].partition(':')
    f = '' if not p['says'] else f' The check says: "{p["says"].rstrip(".").replace("set card", "saved card")}."' if quote else NO_WORDS
    if k in OPENINGS: return OPENINGS[k].format(l=f'"{label}"' if k == 'refused' and label else label or 'this choice', f=f)
    return OTHER.format(f='.' + f if p['says'] else ' and gave no reason.')


def quotable(gaps, path):
    """The gaps whose finding may be quoted: none of the checks on figures, the book, labels and words has anything against it (a note too).
    Read without quote marks, which would let a refused word through. All at once first: only when that is refused, one by one."""
    def clean(some):
        text = '\n\n'.join(opening(p).replace('"', '') for p in some)
        if text not in CLEAN:
            got, notes = ask([(POST, {'text': text}, None)], path, ('figure_check.py', 'book_check.py', 'target_label_check.py', 'wording_check.py', 'kilian_log.py'))
            CLEAN[text] = not got[0] and not notes
        return CLEAN[text]
    return gaps if not gaps or clean(gaps) else [p for p in gaps if clean([p])]


CLEAN = {}   # what this run already asked


def refuses(text, path): return any(p['kind'] in (FIGURE, WORD) for p in ask([(POST, {'text': text}, None)], path)[0][0])
def tells(p, last): return any(squash(opening(p, q)) in squash(last) for q in (True, False))


def carried(context, path):
    """(the gaps only the sending met, the step the app refused) that the paragraph handed in again already tells: no run of the checks shows them."""
    last, met, app = context.split('\n\n')[-1], [], ''
    for d in saved(path) if last.startswith(TOLD) else []:
        met += [p for p in d.get('told') or [] if p.get('met') and tells(p, last) and not any(same(p, q) for q in met)]
        a = (d.get('why') or {}).get('app') or ''
        if a and not app and squash(OPENINGS['app'].format(l=squash(a.partition('|')[0]).rstrip('.'))) in squash(last): app = a
    return met, app


def tell(context, gaps, why, path, app=''):
    """(the context with its paragraph on what wasn't checked, the ids that still lack the thread's words). app: a refused step told before."""
    sentences, rest = [], []
    for p in gaps:   # the set's own sentence on a failing live figure tells it, unless a check of ours refuses that sentence
        m = SENTENCE.search(p['clear']) if p['id'] == 'live-fails' else None
        if m and not refuses(m[1], path): sentences.append(m[1])
        else: rest.append(p)
    gaps, last = rest, context.split('\n\n')[-1]
    if last.startswith(TOLD):   # the pair's own paragraph, handed in again (a reviewer's corrected text): it stays when it tells exactly what is missing now
        over = [p for d in saved(path) for p in d.get('told') or [] if tells(p, last) and opening(p) not in map(opening, gaps)]
        if not why and not over and all(tells(p, last) for p in gaps) and all(squash(s) in squash(last) for s in sentences): return context, []
        context = context[:-len(last)].rstrip()
    app = why.get('app') or app
    miss = list(dict.fromkeys(p['id'] for p in gaps if not squash(why.get(p['id']))))
    if miss: return context, miss
    def text(quoted):
        out = []
        for i in dict.fromkeys(p['id'] for p in gaps): out += [' '.join(dict.fromkeys(opening(p, p in quoted) for p in gaps if p['id'] == i)) + ' ' + squash(why[i]).rstrip('.') + '.']
        if squash(app):
            call, _, lacks = app.partition('|'); out.append(OPENINGS['app'].format(l=squash(call).rstrip('.')) + ' ' + squash(lacks).rstrip('.') + '.')
        return context + '\n\n' + TOLD + ' '.join(out + sentences) if out or sentences else context
    full = text(quotable([p for p in gaps if p['says']], path))
    if full != text([]) and refuses(full, path): full = text([])   # together they read as something else
    return full, []


def told_section(pair):
    """For the reviewer of a pair: the refusals this pair tells him of, as the checks gave them."""
    told = pair.get('told') or []
    if not told and not (pair.get('why') or {}).get('app'): return ''
    return ('=== WHAT THE PAIR TELLS HIM IS NOT CHECKED ===\nThese checks of ours refused this card, or the app refused a step, and the last paragraph of the message ("Not checked: ...") says so. '
            'A card is never kept from him for something missing (Kilian 2026-12-24: "blocking cards is the same class of error as not being allowed to respond to me"), so a gap told there '
            'is no fault by itself, also where this brief says that the card is refused without it. It is a problem when the words beside it hide or soften what the check found, or give a reason the record contradicts '
            '(an option said to be impossible to size that nobody tried to size on the present model). The refusals:\n'
            + '\n'.join(f'- {p["check"]}: {p["says"] or "(no reason given)"}'.replace('===', '==') for p in told) + '\n\n')


def lone(tool, inp):
    """Is this Bash call nothing but the pair command? Then no gap refusal holds it: the way out can't be held itself."""
    m = re.fullmatch(r"\s*python3 [\w./~*-]*/card_pair\.py pair (?:[^\n;&|<>`$()#'\"\\]|\"[^\"`$\\]*\"|'[^']*')*(?:<<\s*'(\w+)'[ \t]*\n(.*)\n\1)?\s*", str(inp.get('command') or ''), re.S)
    return tool == 'Bash' and bool(m) and m[1] not in (m[2] or '').split('\n')   # the shell ends the text at the first such line


def release(ev, name, reasons):
    """run.py, before a check's refusal stands: (does the call go all the same, what the refusal adds)."""
    tool, inp = str(ev.get('tool_name') or ''), ev.get('tool_input') if isinstance(ev.get('tool_input'), dict) else {}
    if ev.get('hook_event_name') != 'PreToolUse' or ev.get('agent_id') or tool not in CARDS + (POST, 'Bash'): return False, ''
    parts = [p for r in reasons or [''] for p in sort(name, r)]
    if tool == 'Bash': return lone(tool, inp) and all(p['kind'] != STEP for p in parts), ''
    path = ev.get('transcript_path')
    import audit_gate as A
    if tool == POST: mine = [p for p in saved(path) if squash(p['context']) == squash(A.undown(str(inp.get('text') or '')))]
    else: mine = [p for p in saved(path) if ident(inp) in [ident(c) for c in p['cards']]]
    if tool == POST and not mine: return False, ''
    new = [p for p in parts if p['kind'] != GAP or not any(same(p, t) for t in (mine[0].get('told') or [] if mine else []))]
    if not new: return True, ''
    return False, f'\nHELD BY {name}. ' + '\n'.join('TO CLEAR IT: ' + p['clear'].rstrip('.') + ('.' if p['kind'] != GAP else ('' if p['says'] else ' (it gave no reason)') +
        f'. If that can\'t be had, the card still goes, and says so: run card_pair.py pair with --gap "{p["id"]}" "<why that stands, in plain words>"' + ('. Its context is out already, so with a new short context.' if tool in CARDS and mine and out_at(mine[0], calls(path)) else '.')) for p in new)


def refused(pair, path, cards_only=False):
    """What still stands against sending this pair, each card read as if its context had been posted: a figure, a word, a gap he isn't told of.
    A step that comes first is no fault of the text: it is asked for when the text goes out."""
    import audit_gate as A
    got, notes = ask(jobs_of(pair)[1 if cards_only else 0:], path, A.PRE_REFUSE + A.PRE_NOTE if cards_only else None)
    P = [p for g in got for p in g if p['kind'] != STEP and not any(same(p, t) for t in pair.get('told') or [])]
    return list(dict.fromkeys(map(words, P))), notes


def seen(gid, path):
    """The gap of this id that a check met when a text of this session was sent, from the record; None when there is none."""
    import audit_gate as A
    for e in A._lines(A.main_log(path)):
        c = (e.get('message') or {}).get('content')
        for b in c if isinstance(c, list) else []:
            t = A._flat(b.get('content')) if isinstance(b, dict) and b.get('type') == 'tool_result' and b.get('is_error') else ''
            m = re.search(r'\nHELD BY (\w+\.py)\. TO CLEAR IT: ', t)   # what release() added names the check
            for p in sort(m[1], re.split(r'\n(?:HELD BY |NO CHECK KEEPS HIM WAITING|Entry [0-9a-f]{6}: )', re.sub(r'^PreToolUse:\w+ hook error: ', '', t))[0]) if m else []:
                if p['kind'] == GAP and p['id'] == gid: return p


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
        return any(squash(p['context']) == squash(inp.get('text')) and down(p, path) for p in saved(path))
    rows = calls(path) if tool in CARDS else []
    return bool(rows) and any(ident(inp) in [ident(c) for c in p['cards']] and out_at(p, rows) and down(p, path) for p in saved(path))


def hold(tool, inp, path):
    """Why this message or card may not go out now, None when this rule has nothing against it."""
    if tool == POST:
        import audit_gate as A
        pair = next((p for p in saved(path) if squash(p['context']) == squash(inp.get('text'))), None)
        if pair is None: return None
        why = down(pair, path)
        if not why and not passed(pair, path): return HEAD + 'this is the context of a pair that has not passed its audit, so it waits for its card. Audit the pair with the prompt card_pair.py printed; after a corrected text, run it again with the corrected files. ' + \
                f'If the auditor ends with no verdict or cannot be started, run that prompt once with subagent_type "{A.STANDIN}"; if that gives none either, the context goes out as it is.'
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
    return 'Send the context as it is, with no word about reviews and without last_message, and right after it each card as it is.'


def hook(ev):
    if ev.get('agent_id'): return None
    path, tool, inp = ev.get('transcript_path'), str(ev.get('tool_name') or ''), ev.get('tool_input') or {}
    if ev.get('hook_event_name') == 'Stop' and ev.get('stop_hook_active'): return None
    if tool in CARDS + CLEARS: return None
    cards, tried = owed(path)
    if cards and tool == POST:   # the context of a new pair that accounts for every card owed; hold() lets it go once that pair passed
        new = next((p for p in saved(path) if squash(p['context']) == squash(inp.get('text'))), None)
        if new and {ident(c) for c in cards} <= {ident(c) for c in new['cards']} | set(new.get('replaced') or []): return None
    if not cards or (tried and tool and tool not in SPEAKS): return None
    names = '; '.join(f'"{squash(c.get("question"))}"' for c in cards)
    return HEAD + (f'the context is out, and its card is still owed: {names}. ' + ('Put right what refused it and send it, or send a new pair in its place (card_pair.py pair, with a short context that says what changed); nothing else goes to him first.' if tried else 'Send it now, before anything else.')
                   + f' This ends when it is out, when he writes, or {OWED_S // 60} minutes after the context.')


def main(a):
    if a[:1] == ['pair'] and len(a) >= 2:
        import audit_gate as A, card_check as C
        files, repl, why, rest = [], [], {}, list(a[1:])
        while rest:
            x = rest.pop(0)
            if x == '--replaces' and rest: repl.append(rest.pop(0))
            elif x == '--gap':
                if len(rest) < 2: sys.exit('--gap needs an id and, in quotes, why that stands')
                why[rest[0]] = rest[1]; rest = rest[2:]
            else: files.append(x)
        if files == ['-']:
            try: whole = json.load(sys.stdin); ctx, given = str(whole['context']), [(f'card {n}', c) for n, c in enumerate(whole['cards'], 1)]
            except (ValueError, KeyError, TypeError) as e: sys.exit(f'stdin: not a pair as JSON, {{"context": ..., "cards": [...], "gaps": {{...}}}} ({e!r})')
            why.update({str(k): str(v) for k, v in (whole.get('gaps') or {}).items()}); repl += map(str, whole.get('replaces') or [])
        else:
            if len(files) < 2: sys.exit(__doc__)
            ctx, given = open(files[0], encoding='utf-8').read(), []
            for f in files[1:]:
                try: given.append((f, json.load(open(f, encoding='utf-8'))))
                except ValueError as e: sys.exit(f'{f}: not JSON ({e})')
        if 'app' in why and not all(squash(x) for x in (why['app'].partition('|')[0], why['app'].partition('|')[2])): sys.exit('--gap app needs both: "<the call the app refused> | <what the card lacks for it>"')
        swaps = [tuple(map(int, n.split(':'))) for n in repl if re.fullmatch(r'\d+:\d+', n)]
        pair = {'context': ctx.strip(), 'cards': []}
        for f, c in given:
            if not isinstance(c, dict) or not squash(c.get('question')) or len({squash(o.get('label')) for o in c.get('options') or [] if isinstance(o, dict)}) < 2: sys.exit(f'{f}: not a card\'s input (a question and two or more options with labels)')
            pair['cards'].append(c)
        if not pair['context'] or not pair['cards']: sys.exit(__doc__)
        import card_kind, settled_check
        for c in pair['cards']:   # before anything is built or read (Kilian 2026-12-29)
            no = settled_check.refusal(CARDS[0], c)
            if no: print('NOT BUILT. ' + no); return 1
        if not why and not repl and not any(map(card_kind.model_choice, pair['cards'])):   # Kilian 2026-12-28
            print('NO PAIR NEEDED: ' + ('this card chooses' if len(pair['cards']) == 1 else 'these cards choose') + ' no model input and no trade. Send each card as it is, with no context message'
                  + ('.' if all(map(card_kind.go_ahead, pair['cards'])) else '; one that is not a single step to do or not is reviewed by itself, with the prompt its refusal gives.')); return 0
        path = A.newest_log()
        given_ctx = pair['context']; gaps, app = carried(given_ctx, path)
        for _ in range(6):   # the paragraph and the set's own sentence are new to the checks, which may find something else in them
            got, notes = ask(jobs_of(pair), path)
            for p in (p for g in got for p in g if p['kind'] == GAP):
                if not any(same(p, q) for q in gaps): gaps.append(p)
            odd = [i for i in why if i != 'app' and i not in [p['id'] for p in gaps]]
            gaps += [dict(p, met=True) for p in (seen(i, path) for i in odd) if p]   # met when a text was sent; this run doesn't see it
            told, miss = tell(given_ctx, gaps, why, path, app)
            held = [p for g in got for p in g if p['kind'] in (FIGURE, WORD)]
            if miss or held:
                print('NOT BUILT (no audit is spent on it). What holds this pair:\n- ' + '\n- '.join(dict.fromkeys(map(words, held + [p for p in gaps if p['id'] in miss])))); return 1
            if told == pair['context']: break
            pair['context'] = told
        odd = [i for i in why if i != 'app' and i not in [p['id'] for p in gaps]]
        if odd: sys.exit(f'NOT BUILT: no check refuses this with the id "{odd[0]}". The ids: ' + (', '.join(f'"{p["id"]}"' for p in gaps) or 'none; nothing is missing') + ', and "app" for a step the app refused.')
        pair.update(told=gaps, why={'app': why.get('app') or app} if why.get('app') or app else {})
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
        if pair['context'] != given_ctx:
            print(f'The context now tells what wasn\'t checked. Send it as it stands here:\n=== CONTEXT ===\n{pair["context"]}\n=== END CONTEXT ===\n')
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

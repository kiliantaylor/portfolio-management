#!/usr/bin/env python3
"""This container's copy of Kilian's messages as the project server returned them (Kilian 2026-12-17). It is never proof
of his ask on its own: a session could forge a file it holds, since it can edit its own checks (Kilian 2026-12-17 "fix"). It
only lets found_work_check match the quote in a hand-off to the message attached to that same call, which the server itself
checks (context_message_ids: "if any id is refused, nothing is sent"); the receiver then sees the server's copy beside it.

PostToolUse on mcp__hearthbot__read_messages_by_id / read_thread / read_project_chat: every message in the server's answer whose
author is "user" (a project member: Kilian, the only member) is appended to LOG as {id, at, body, author_id, thread} (once per id),
and every decision card and tap (agent activity rows the server writes) to kilian_cards.jsonl (2026-12-21, decision_proof.py:
"Kilian decided this" is proven from these, never from an id a session wrote). Only the "messages" list of an outermost answer
object is read.
PostToolUse on mcp__hearthbot__request_decision: the build snapshot of the set card the posted card renders, written by
decision_proof.record_post to the project's thread-guard/card_posts.jsonl (first row per card wins).
PreToolUse on posting tools: text that would read back as a card or a tap (chosen_by, "tool":"decide") is refused (plant_guard).
PreToolUse on Bash / Write / Edit / MultiEdit / NotebookEdit: a call that writes one of the record files (kilian_messages,
kilian_cards, card_posts) is refused, so no session writes entries by hand: redirects, tee, cp/mv/ln/rm/unlink/shred, sed -i,
Python opening it for writing, a script file the command runs that does any of these, and a file written with such code
(content_writes; test files excepted, they encode cases). Commands that only mention it pass. No override.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_kilian_log.py
"""
import json, os, re, sys

# This container's own copy of the server's answers, never a shared file: other sessions cannot plant entries, and it only
# helps match a quote to a message the server itself checks on the hand-off (found_work_check.VERIFIED).
LOG = os.environ.get('KILIAN_LOG') or os.path.join(os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log'), 'kilian_messages.jsonl')
READS = ('mcp__hearthbot__read_messages_by_id', 'mcp__hearthbot__read_thread', 'mcp__hearthbot__read_project_chat')
NAME = 'kilian_messages.jsonl'
CARDS = os.path.join(os.path.dirname(LOG), 'kilian_cards.jsonl')  # the server's decision cards and his taps (2026-12-21, decision_proof.py)
POST_TOOL = 'mcp__hearthbot__request_decision'  # after a card is posted: its build snapshot (decision_proof.record_post)
NAMES = (NAME, 'kilian_cards.jsonl', 'card_posts.jsonl')
# Commands that name the record, its folder, or a glob that can reach it; and ones that run this hook by hand with made-up input.
TOUCH = re.compile(r'kilian_(?:messages|asks|cards|[\w.]*[*?\[])|card_posts|card_post[\w.]*[*?\[]')  # the record files only, never a folder around them
BY_HAND = re.compile(r'(?:^|[;&|(]\s*|\bthen\s+|\bdo\s+)(?:\w+=\S+\s+)*(?:python3?\s+(?:-\w+\s+)*)?[\w./-]*\brun\.py\s+[\w./-]*(?<![\w-])kilian_log\b|(?:^|[;&|(]\s*|\bthen\s+|\bdo\s+)(?:\w+=\S+\s+)*(?:python3?|-m)\s+(?:-\w+\s+)*[\w./-]*(?<![\w-])kilian_log(?:\.py)?(?:\s|$)', re.M)  # running this hook itself; code that merely names it (an edit, a test) is not refused
SYNCED = re.compile(r'/\.claude/plugins/.*thread-guard')


def command_text(cmd):
    """The command as the shell runs it: heredoc bodies and quoted strings dropped (a script's text or a test string that names
    the hook does not run it), except what sh -c / bash -c will run (12-17 replay: reading the hook's source was refused)."""
    t = re.sub(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2\s*(?:\n|$)", '\n', cmd, flags=re.S)
    t = re.sub(r'\b(?:ba)?sh\s+-c\s+([\'"])(.*?)\1', lambda m: m.group(2), t, flags=re.S)
    t = re.sub(r'"(?:[^"\\]|\\.)*"', '""', t, flags=re.S)
    return re.sub(r"'[^']*'", "''", t)


def shell_text(cmd):
    """What the shell itself runs: heredoc bodies (a script's code or a file's text) and python -c code dropped; Python code is
    checked separately for writes (12-17 replay: a script editing this hook's source was read as a shell redirect)."""
    t = re.sub(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2\s*(?:\n|$)", '\n', cmd, flags=re.S)
    return re.sub(r'\bpython3?\s+(?:-\w+\s+)*-c\s+(?:"(?:[^"\\]|\\.)*"|\'[^\']*\')', 'python3 -c ""', t, flags=re.S)


def _text(r):
    if isinstance(r, str): return r
    if isinstance(r, list): return '\n'.join(_text(x) for x in r)
    if isinstance(r, dict):
        if 'messages' in r: return json.dumps(r)
        for k in ('text', 'content', 'result', 'output'):
            if k in r: return _text(r[k])
        return json.dumps(r)
    return ''


def parse(resp):
    """Messages (dicts with id, author, body) in a server answer: only the entries of the "messages" list of an outermost JSON
    object, so nothing nested inside a message, or written as a bare object around the answer, can count as one."""
    t, out, dec, i = _text(resp), [], json.JSONDecoder(), 0
    while True:
        i = t.find('{"', i)
        if i < 0: break
        try: obj, end = dec.raw_decode(t, i)
        except ValueError:
            i += 2; continue
        i = end
        for m in obj.get('messages') if isinstance(obj.get('messages'), list) else []:
            if isinstance(m, dict) and m.get('id') and isinstance(m.get('author'), str) and isinstance(m.get('body'), str): out.append(m)
    return out


def norm(t): return re.sub(r'\s+', ' ', re.sub(r'[\u2018\u2019]', "'", re.sub(r'[\u201c\u201d]', '"', t or ''))).strip().lower()


def load(path=None):
    """{id: {at, body}} of Kilian's messages recorded so far; {} when unreadable."""
    out = {}
    try:
        for l in open(path or LOG, encoding='utf-8'):
            try: e = json.loads(l)
            except ValueError: continue
            if e.get('id'): out[e['id']] = e
    except OSError: pass
    return out


def record(resp, path=None):
    path = path or LOG
    have = load(path)
    # a message recorded before author_id was kept gets one more row with it (load keeps the last row per id)
    rows = [dict(id=m['id'], at=m.get('created_at') or '', body=m.get('body') or '', author_id=m.get('author_id') or '', thread=m.get('thread_id') or '')
            for m in parse(resp) if m.get('author') == 'user' and (m['id'] not in have or (m.get('author_id') and not have[m['id']].get('author_id')))]
    rows = list({r['id']: r for r in rows}.values())
    if not rows: return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        for r in rows: f.write(json.dumps(r) + '\n')
    return len(rows)


def record_cards(resp, path=None):
    """Decision cards and taps in a server answer -> kilian_cards.jsonl (once per id). A card is the server's activity
    {"kind":"activity","tool":"ask_decision","decision":{question, options[label]}} under the card's own id; a tap is
    {"kind":"activity","tool":"decide","decision_id","option_index","chosen_by"}. Only agent-authored activity bodies, as the
    server writes them (checked on the COHR 11-17 thread); posts that would read as one are refused by plant_guard."""
    path = path or CARDS
    have = {r.get('id') for r in _rows(path)}
    out = []
    for m in parse(resp):
        if m.get('author') != 'agent' or m['id'] in have: continue
        try: b = json.loads(m['body'])
        except ValueError: continue
        if not isinstance(b, dict) or b.get('kind') != 'activity': continue
        if b.get('tool') == 'ask_decision' and isinstance(b.get('decision'), dict):
            dd = b['decision']
            out.append(dict(kind='card', id=m['id'], thread=m.get('thread_id') or '', at=m.get('created_at') or '', question=str(dd.get('question') or ''),
                            labels=[str(o.get('label') or '') for o in dd.get('options') or [] if isinstance(o, dict)]))
        elif b.get('tool') == 'decide' and b.get('decision_id'):
            out.append(dict(kind='tap', id=m['id'], thread=m.get('thread_id') or '', at=m.get('created_at') or '', decision_id=str(b['decision_id']),
                            option_index=b.get('option_index'), chosen_by=str(b.get('chosen_by') or '')))
    out = list({r['id']: r for r in out}.values())
    if not out: return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        for r in out: f.write(json.dumps(r) + '\n')
    return len(out)


def _rows(path):
    try: return [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]
    except (OSError, ValueError): return []


PROJECT = ('/mnt/project-files', '/mnt/attach/project-files')


def record_coverage(inp, resp, path=None, now=None):
    """One read_thread page -> a coverage row {kind:'coverage', thread, oldest, newest, read_at, cursor, next_cursor} in
    kilian_cards.jsonl. decision_proof.covered() unions the pages that count (a no-cursor newest-first page, or a page whose cursor
    is the next cursor of a counted page), so a fix knows his later taps on a card are in the copy (approach review 2026-12-22 v5-v7).
    An oldest-first page is recorded but never counts."""
    import datetime as _dt
    path = path or CARDS
    ms = parse(resp)
    if not ms: return None
    t = _text(resp) if not isinstance(resp, str) else resp
    nc = None
    try:
        o = json.loads(t[t.find('{'):]) if '{' in t else {}
        if isinstance(o, dict) and o.get('has_more'): nc = o.get('cursor')
    except ValueError:
        m = re.search(r'"cursor"\s*:\s*"([^"]+)"', t); nc = m.group(1) if m and '"has_more":true' in t.replace(' ', '') else None
    ats = sorted(str(m.get('created_at') or '') for m in ms if m.get('created_at'))
    thread = str(inp.get('thread_id') or (ms[0].get('thread_id') if ms else '') or '')
    row = dict(kind='coverage', thread=thread, oldest=ats[0] if ats else '', newest=ats[-1] if ats else '',
               read_at=now or _dt.datetime.now(_dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), cursor=inp.get('cursor') or None,
               next_cursor=nc, order=inp.get('order') or 'newest_first')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f: f.write(json.dumps(row) + '\n')
    return row


def record_post(inp, resp):
    """After request_decision: the card id the server assigned, and the build snapshot of the set card it renders
    (decision_proof.record_post, which reads the set as it is now). Nothing when the card renders no set card."""
    m = re.search(r'cmsg_[A-Za-z0-9]+', _text(resp) if not isinstance(resp, str) else resp)
    if not m: return None
    labels = [str(o.get('label') or '') for o in inp.get('options') or [] if isinstance(o, dict)]
    for root in PROJECT:
        v = os.path.join(root, 'valuation')
        if os.path.exists(os.path.join(v, 'decision_proof.py')):
            sys.path.insert(0, v)
            import decision_proof
            try: return decision_proof.record_post(str(inp.get('question') or ''), labels, m.group(0), syms=card_names(inp))
            except TypeError: return decision_proof.record_post(str(inp.get('question') or ''), labels, m.group(0))  # an older project copy
    return None


def card_names(inp):
    """[(SYM, where)] for every covered name a posted card names: the "SYM: " prefix (after an optional card number), a ticker
    in the question, or one only in the labels or option consequences. No word list decides (approach review 2026-12-21 v7-v9):
    decision_proof records the card whatever its words, so a hand-worded card never reads as never shown."""
    try:
        import card_check
        tk = card_check.tickers()
    except Exception: return None
    q = str(inp.get('question') or '')
    opts = ' '.join(str(o.get('label') or '') + ' ' + str(o.get('consequence') or '') for o in inp.get('options') or [] if isinstance(o, dict))
    pm = re.match(r'\s*(?:\d+[.)]\s*)?([A-Z][A-Z0-9.]{0,6}):\s', q)
    out, seen = [], set()
    if pm and pm.group(1) in tk: out.append((pm.group(1), 'prefix')); seen.add(pm.group(1))  # covered names only: "NEW:" names nothing
    for t in sorted(tk):
        if t in seen: continue
        if card_check.ticker_named(t, q): out.append((t, 'question')); seen.add(t)
    for t in sorted(tk):
        if t not in seen and card_check.ticker_named(t, opts): out.append((t, 'options')); seen.add(t)
    return out


def render_note(inp):
    """A NOTE, never a refusal (process checks only note, Kilian card 2026-12-20): a valuation card that renders no open set card
    gets no build snapshot, so his tap on it cannot be recorded as his pick."""
    try:
        import card_check
        txt = str(inp.get('question') or '') + ' ' + ' '.join(str(o.get('label') or '') + ' ' + str(o.get('consequence') or '') for o in inp.get('options') or [] if isinstance(o, dict))
        if not card_check.is_valuation(txt): return None
        labels = [str(o.get('label') or '') for o in inp.get('options') or [] if isinstance(o, dict)]
        for root in PROJECT:
            v = os.path.join(root, 'valuation')
            if os.path.exists(os.path.join(v, 'decision_proof.py')):
                sys.path.insert(0, v)
                import decision_proof
                if decision_proof.match_post(str(inp.get('question') or ''), labels): return None
                return ('thread-guard note (not a refusal): this valuation card matches no set card\'s rendering, so no build snapshot is '
                        'taken and his tap on it cannot be recorded as his pick. Post the rendering instead: python3 '
                        f'{v}/decision_proof.py render D SYM N (question and labels exactly as printed).')
    except Exception: return None
    return None


# Text that would read back from the server as a card or a tap: no post, card, widget or message may carry it.
PLANT = re.compile(r'chosen_by|"tool"\s*:\s*"(?:decide|ask_decision)"|\\"tool\\"\s*:\s*\\"(?:decide|ask_decision)')
POSTING = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__post_widget',
           'mcp__hearthbot__message_thread', 'mcp__hearthbot__message_coordinator', 'mcp__claude-code-remote__send_message')


def plant_guard(tool, inp):
    if tool in POSTING and PLANT.search(json.dumps(inp)):
        return ('KILIAN LOG: this text would read back from the server like a decision card or his tap on one (activity fields such as '
                'chosen_by). Say it in words instead. No override.')
    return None


REC = r'(?:kilian_(?:messages|asks|cards)\.jsonl|kilian_[\w.]*[*?\[][^\s\'"]*|card_posts\.jsonl|card_post[\w.]*[*?\[][^\s\'"]*)'  # the record files only: a copy into another folder is not a write to them


def writes_record(cmd):
    """The command writes the record itself: a redirect, tee, copy, move, touch or in-place edit aimed at it (or a glob or folder
    path that reaches it), or Python that opens it, or a name bound to its path, for writing. A command that only mentions the
    file while doing something else (editing a test, a commit message) is not refused (Kilian 2026-12-17 "avoid false positives
    as much as false negatives")."""
    for seg in re.split(r'[;&|\n`]|\$\(', shell_text(cmd)):
        bare = re.sub(r'\s#[^\'"]*$', '', seg)
        if re.search(r'>>?\s*["\']?\S*' + REC, bare) or re.search(r'\btee\b[^|;&]*' + REC, bare): return True
        if re.search(r'\b(?:sed\b[^|;&]*\s-i|perl\b[^|;&]*\s-[a-z]*i)', bare) and re.search(REC + r'["\']?\s*$', bare.strip()): return True
        if re.search(r'\b(?:cp|mv|install|dd|truncate|touch|ln|rm|unlink|shred)\b.*' + REC + r'["\']?\s*$', bare.strip()): return True
    return any(_py_writes(code) for code in python_code(cmd)) or any(_file_writes(f) for f in script_files(cmd))


def script_files(cmd):
    """Script files the command runs (python3 F, sh/bash F, source F, . F, ./F): their text is checked like the command."""
    out = []
    for m in re.finditer(r'(?:^|[;&|(\n]\s*|\bthen\s+|\bdo\s+)(?:\w+=\S+\s+)*(?:(?:python3?|sh|bash|source|\.)\s+(?:-\w+\s+)*)?((?:\./|/)[^\s;&|]+|[\w.-]+\.(?:py|sh))', shell_text(cmd)):
        f = m.group(1)
        if os.path.isfile(f) and f not in out: out.append(f)
    return out


def _file_writes(f):
    try: code = open(f, encoding='utf-8', errors='replace').read()
    except OSError: return False
    return content_writes(code)


def content_writes(code):
    """Text of a script or a file being written that writes the record when run: as Python, or as shell lines."""
    if _py_writes(code): return True
    try:
        import ast, warnings
        warnings.filterwarnings('ignore', category=SyntaxWarning); ast.parse(code); return False  # Python: only real calls count
    except (SyntaxError, ValueError): pass
    for line in code.splitlines():
        if line.lstrip().startswith(('#!', '#')): continue
        if any(re.search(r'>>?\s*["\']?\S*' + REC, s) or re.search(r'\btee\b[^|;&]*' + REC, s) for s in re.split(r'[;&|]', line)): return True
    return False


def python_code(cmd):
    """Python the command runs: a heredoc fed to python, a python -c body; the whole command when it is neither (so a
    shell line is still checked as before)."""
    out = [m.group(3) for m in re.finditer(r"\bpython3?\b[^\n]*?<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(.*?)\n\s*\2\s*(?:\n|$)", cmd, re.S)]
    for m in re.finditer(r'\bpython3?\s+(?:-\w+\s+)*-c\s+("(?:[^"\\]|\\.)*"|\'[^\']*\')', cmd, re.S):
        body = m.group(1)[1:-1]
        out.append(body.replace('\\"', '"').replace('\\$', '$') if m.group(1)[0] == '"' else body)
    return out or [cmd]


def _regex_writes(code):
    names = set(re.findall(r'\b(\w+)\s*=\s*(?:Path\()?["\'][^"\'\n]*' + REC, code))
    path = r'(?:["\'][^"\'\n]*' + REC + r'[^"\'\n]*["\']' + (r'|\b(?:' + '|'.join(map(re.escape, names)) + r')\b' if names else '') + ')'
    return bool(re.search(r'open\(\s*' + path + r'\s*,\s*\\?["\'][wa]', code)
                or re.search(r'(?:Path\(\s*' + path + r'\s*\)|' + path + r')\.write_(?:text|bytes)\(', code))


def _py_writes(code):
    """Python code that opens the record for writing, or writes it through a Path: only real calls count, not the same words
    inside a string the code holds (12-17 replay: a script adding test strings to this hook was refused). Code that does not
    parse as Python (a shell line) is checked by pattern as before."""
    import ast, io, tokenize, warnings
    warnings.filterwarnings('ignore', category=SyntaxWarning)
    skip = (tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER)
    try:
        ast.parse(code)
        toks = [t for t in tokenize.generate_tokens(io.StringIO(code).readline) if t.type not in skip]
    except (tokenize.TokenError, SyntaxError, ValueError):
        return _regex_writes(code)

    def lit(t):
        try: return ast.literal_eval(t.string) if t.type == tokenize.STRING else None
        except (ValueError, SyntaxError): return None
    rec = re.compile(REC)
    strs = lambda t: isinstance(lit(t), str) and bool(rec.search(lit(t)))
    # a name bound to the record's path: a string literal, or any expression on the same line holding one (os.path.join(d, 'kilian_cards.jsonl'))
    def rhs(i):  # the right-hand side of an assignment: to the end of its statement (';' or the line's end)
        out = []
        for x in toks[i:]:
            if x.start[0] != toks[i].start[0] or x.string == ';': break
            out.append(x)
        return out
    # a fixture in a temporary folder (tempfile.mkdtemp, TemporaryDirectory) is not the record: judged by target, not by name
    tmp = lambda xs: any(x.string in ('mkdtemp', 'TemporaryDirectory', 'mkstemp', 'tempfile') for x in xs)
    bound = {toks[i - 2].string for i in range(2, len(toks)) if toks[i - 1].string == '=' and toks[i - 2].type == tokenize.NAME
             and any(strs(x) for x in rhs(i)) and not tmp(rhs(i))}
    is_rec = lambda t: strs(t) or (t.type == tokenize.NAME and t.string in bound)
    n = len(toks)
    for i, t in enumerate(toks):
        nxt = lambda k: toks[i + k].string if i + k < n else ''
        if t.string == 'open' and nxt(1) == '(' and i + 2 < n and is_rec(toks[i + 2]):
            if nxt(3) == ',' and i + 4 < n and isinstance(lit(toks[i + 4]), str) and lit(toks[i + 4])[:1] in ('w', 'a', 'x'): return True
        if t.string == 'Path' and nxt(1) == '(' and i + 2 < n and is_rec(toks[i + 2]) and nxt(3) == ')' and nxt(4) == '.' \
                and nxt(5) in ('write_text', 'write_bytes', 'open', 'touch'): return True
        if is_rec(t) and nxt(1) == '.' and nxt(2) in ('write_text', 'write_bytes'): return True
    return False


def guard(tool, inp):
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        if BY_HAND.search(command_text(cmd)):
            return 'KILIAN LOG: this hook runs only on the server\'s answers, never by hand with made-up input. To add a message, read it with mcp__hearthbot__read_messages_by_id. No override.'
        if writes_record(cmd):
            return 'KILIAN LOG: only the server\'s answers write the record of Kilian\'s messages. Read it (cat, grep) if you need to; to add a message, read it with mcp__hearthbot__read_messages_by_id. No override.'
    elif tool in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
        f = str(inp.get('file_path') or inp.get('notebook_path') or '')
        if SYNCED.search(f):
            return 'KILIAN LOG: the installed copy of the thread-guard plugin is never edited by hand; change it in its repository through a pull request. No override.'
        if any(n in f for n in NAMES) or TOUCH.search(f):
            return 'KILIAN LOG: only the server\'s answers write the record of Kilian\'s messages; to add a message, read it with mcp__hearthbot__read_messages_by_id. No override.'
        body = '\n'.join(str(inp.get(k) or '') for k in ('content', 'new_string', 'new_source')) + '\n'.join(str(e.get('new_string') or '') for e in inp.get('edits') or [] if isinstance(e, dict))
        if content_writes(body):
            return 'KILIAN LOG: this file would write the record of Kilian\'s messages, cards or taps when run; only the server\'s answers write it. No override.'
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    tool, inp = d.get('tool_name') or '', d.get('tool_input') or {}
    if d.get('hook_event_name') == 'PostToolUse':
        if tool in READS:
            record(d.get('tool_response')); record_cards(d.get('tool_response'))
            if tool.endswith('read_thread'): record_coverage(inp, d.get('tool_response'))
        elif tool == POST_TOOL:
            record_post(inp, d.get('tool_response'))
        return
    r = plant_guard(tool, inp) or guard(tool, inp)
    if not r and tool == POST_TOOL:
        n = render_note(inp)
        if n: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': n}}))
        return
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'kilian_log error: {e}\n')

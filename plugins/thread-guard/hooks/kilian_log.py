#!/usr/bin/env python3
"""This container's copy of Kilian's messages as the project server returned them (Kilian 2026-12-17). It is never proof
of his ask on its own: a session could forge a file it holds, since it can edit its own checks (Kilian 2026-12-17 "fix"). It
only lets found_work_check match the quote in a hand-off to the message attached to that same call, which the server itself
checks (context_message_ids: "if any id is refused, nothing is sent"); the receiver then sees the server's copy beside it.

PostToolUse on mcp__hearthbot__read_messages_by_id / read_thread / read_project_chat: every message in the server's answer whose
author is "user" (a project member: Kilian, the only member) is appended to LOG as {id, at, body} (once per id). Only the
"messages" list of an outermost answer object is read.
PreToolUse on Bash / Write / Edit / MultiEdit / NotebookEdit: a call that writes the log file (writes_record) is refused, so no
session writes entries by hand; commands that only mention it pass. No override.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_kilian_log.py
"""
import json, os, re, sys

# This container's own copy of the server's answers, never a shared file: other sessions cannot plant entries, and it only
# helps match a quote to a message the server itself checks on the hand-off (found_work_check.VERIFIED).
LOG = os.environ.get('KILIAN_LOG') or os.path.join(os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log'), 'kilian_messages.jsonl')
READS = ('mcp__hearthbot__read_messages_by_id', 'mcp__hearthbot__read_thread', 'mcp__hearthbot__read_project_chat')
NAME = 'kilian_messages.jsonl'
# Commands that name the record, its folder, or a glob that can reach it; and ones that run this hook by hand with made-up input.
TOUCH = re.compile(r'kilian_(?:messages|asks|[\w.]*[*?\[])')  # the record files only, never a folder around them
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
    rows = [dict(id=m['id'], at=m.get('created_at') or '', body=m.get('body') or '') for m in parse(resp)
            if m.get('author') == 'user' and m['id'] not in have]
    rows = list({r['id']: r for r in rows}.values())
    if not rows: return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        for r in rows: f.write(json.dumps(r) + '\n')
    return len(rows)


REC = r'(?:kilian_(?:messages|asks)\.jsonl|kilian_[\w.]*[*?\[][^\s\'"]*)'  # the record files only: a copy into another folder is not a write to them


def writes_record(cmd):
    """The command writes the record itself: a redirect, tee, copy, move, touch or in-place edit aimed at it (or a glob or folder
    path that reaches it), or Python that opens it, or a name bound to its path, for writing. A command that only mentions the
    file while doing something else (editing a test, a commit message) is not refused (Kilian 2026-12-17 "avoid false positives
    as much as false negatives")."""
    for seg in re.split(r'[;&|\n`]|\$\(', shell_text(cmd)):
        bare = re.sub(r'\s#[^\'"]*$', '', seg)
        if re.search(r'>>?\s*["\']?\S*' + REC, bare) or re.search(r'\btee\b[^|;&]*' + REC, bare): return True
        if re.search(r'\b(?:sed\b[^|;&]*\s-i|perl\b[^|;&]*\s-[a-z]*i)', bare) and re.search(REC + r'["\']?\s*$', bare.strip()): return True
        if re.search(r'\b(?:cp|mv|install|dd|truncate|touch|ln)\b.*' + REC + r'["\']?\s*$', bare.strip()): return True
    return any(_py_writes(code) for code in python_code(cmd))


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
    bound = {toks[i - 2].string for i in range(2, len(toks)) if toks[i - 1].string == '=' and toks[i - 2].type == tokenize.NAME and strs(toks[i])}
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
        if NAME in f or TOUCH.search(f):
            return 'KILIAN LOG: only the server\'s answers write the record of Kilian\'s messages; to add a message, read it with mcp__hearthbot__read_messages_by_id. No override.'
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    tool, inp = d.get('tool_name') or '', d.get('tool_input') or {}
    if d.get('hook_event_name') == 'PostToolUse':
        if tool in READS: record(d.get('tool_response'))
        return
    r = guard(tool, inp)
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'kilian_log error: {e}\n')

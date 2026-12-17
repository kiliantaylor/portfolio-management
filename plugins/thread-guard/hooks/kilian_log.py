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
BY_HAND = re.compile(r'\brun\.py\b[^;&|]*?(?<![\w-])kilian_log\b|(?:python3?|-m)\s+(?:-\w+\s+)*[\w./-]*(?<![\w-])kilian_log(?:\.py)?\b')  # running this hook itself; code that merely names it (an edit, a test) is not refused
SYNCED = re.compile(r'/\.claude/plugins/.*thread-guard')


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
    for seg in re.split(r'[;&|\n`]|\$\(', cmd):
        bare = re.sub(r'\s#[^\'"]*$', '', seg)
        if re.search(r'>>?\s*["\']?\S*' + REC, bare) or re.search(r'\btee\b[^|;&]*' + REC, bare): return True
        if re.search(r'\b(?:sed\b[^|;&]*\s-i|perl\b[^|;&]*\s-[a-z]*i)', bare) and re.search(REC + r'["\']?\s*$', bare.strip()): return True
        if re.search(r'\b(?:cp|mv|install|dd|truncate|touch|ln)\b.*' + REC + r'["\']?\s*$', bare.strip()): return True
    names = set(re.findall(r'\b(\w+)\s*=\s*(?:Path\()?["\'][^"\'\n]*' + REC, cmd))
    path = r'(?:["\'][^"\'\n]*' + REC + r'[^"\'\n]*["\']' + (r'|\b(?:' + '|'.join(map(re.escape, names)) + r')\b' if names else '') + ')'
    if re.search(r'open\(\s*' + path + r'\s*,\s*\\?["\'][wa]', cmd): return True
    return bool(re.search(r'(?:Path\(\s*' + path + r'\s*\)|' + path + r')\.write_(?:text|bytes)\(', cmd))


def guard(tool, inp):
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        if BY_HAND.search(cmd):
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

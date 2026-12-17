#!/usr/bin/env python3
"""A project-wide record of Kilian's messages, written only from what the project server returns (Kilian 2026-12-17 "this is
certainly also solvable", on checks that could not see his messages from other sessions).

PostToolUse on mcp__hearthbot__read_messages_by_id / read_thread / read_project_chat: every message in the server's answer whose
author is "user" (a project member: Kilian, the only member) is appended to LOG as {id, at, body} (once per id). A session's own
wake log is pasted by the session, so it is not used here; the server's answer is a tool result no session can write.
Checks that ask "is this Kilian's ask" (found_work_check, wording_check timing, card_check allow-next) accept a message id or
quote found here, so his message counts in any session once any session has read it. To confirm one, read it:
mcp__hearthbot__read_messages_by_id with its id.
PreToolUse on Bash / Write / Edit / MultiEdit / NotebookEdit: a call that names the log file is refused unless it only reads it
(cat, grep, head, tail, wc, jq, less), so no session writes entries by hand. No override.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_kilian_log.py
"""
import json, os, re, sys

LOG = os.environ.get('KILIAN_LOG') or '/mnt/project-files/thread-guard/kilian_messages.jsonl'
READS = ('mcp__hearthbot__read_messages_by_id', 'mcp__hearthbot__read_thread', 'mcp__hearthbot__read_project_chat')
NAME = 'kilian_messages.jsonl'
READ_ONLY = re.compile(r'^\s*(?:cat|grep|head|tail|wc|jq|less|ls)\b[^;&|>]*(?:\|\s*(?:grep|head|tail|wc|jq|cut|sort)\b[^;&|>]*)*$')


def _text(r):
    if isinstance(r, str): return r
    if isinstance(r, list): return '\n'.join(_text(x) for x in r)
    if isinstance(r, dict):
        if 'messages' in r: return json.dumps(r)
        for k in ('text', 'content', 'result', 'output'):
            if k in r: return _text(r[k])
        return json.dumps(r)
    return ''


def _messages(obj, out):
    if isinstance(obj, dict):
        if obj.get('id') and 'author' in obj and 'body' in obj: out.append(obj)
        for v in obj.values(): _messages(v, out)
    elif isinstance(obj, list):
        for v in obj: _messages(v, out)


def parse(resp):
    """Messages (dicts with id, author, body) in a server answer."""
    t, out, dec, i = _text(resp), [], json.JSONDecoder(), 0
    while True:
        i = t.find('{"', i)
        if i < 0: break
        try:
            obj, end = dec.raw_decode(t, i)
            _messages(obj, out); i = end
        except ValueError: i += 2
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


def guard(tool, inp):
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        if NAME in cmd and not READ_ONLY.match(cmd):
            return 'KILIAN LOG: only the server\'s answers write the record of Kilian\'s messages. Read it (cat, grep) if you need to; to add a message, read it with mcp__hearthbot__read_messages_by_id. No override.'
    elif tool in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
        if NAME in str(inp.get('file_path') or inp.get('notebook_path') or ''):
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

#!/usr/bin/env python3
"""Own choices survive a relay (Kilian 2026-12-17, after a thread's "On my own" item, a four-word quote minimum, was dropped from
the coordinator's summary: "does that mean it got around the requirement to tell me your arbitrary choices?").

PreToolUse on posts (mcp__hearthbot__post_message, edit_message) and relays between sessions (message_thread, message_coordinator,
send_message), no override. Each agent message with an "On my own:" part that reaches the session is a report: one delivered
in a wake (a thread's reply, or a thread's relay) is owed by the session's next post to Kilian; one read back from the server
(read_thread, read_messages_by_id) is owed by a post or relay naming its thread (id, "#cmsg_..." link or exact title). Rules
in owed(). The post must carry every sentence of that "On my own:" part word for word (spacing and case aside), unless an
earlier post or relay of this session already carried it; a refused call carries nothing. The items are carried unchanged, never reworded,
so no matching by shared words is needed (Kilian 2026-12-17 "no" to wording matches). They already passed the same plain-English
check when the thread posted them to Kilian, so the copy passes it too; the coordinator's "rewrite in plain English, never
verbatim" practice for event flags and audit reports does not apply to these items, which are already written for him.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_relay_choices_check.py
"""
import json, re, sys

TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__message_thread',
         'mcp__hearthbot__message_coordinator', 'mcp__claude-code-remote__send_message')
POST = 'mcp__hearthbot__post_message'
OWN = re.compile(r'On my own\s*:\s*(.+?)(?=\n\s*\n|\Z)', re.S | re.I)
TID = re.compile(r'(?:\bts|thread_id|thread)\W{1,4}(cmsg_\w+)')
TITLE = re.compile(r'\btitle\W{1,4}([^"\\<>]{3,120})')


def norm(t): return re.sub(r'\s+', ' ', re.sub(r'[\u2018\u2019]', "'", re.sub(r'[\u201c\u201d]', '"', t or ''))).strip().lower()


def sentences(t):
    """Item sentences, split at sentence ends and list lines, without list marks or bold marks."""
    parts = re.split(r'(?<=[.!?])\s+|\n+', (t or '').strip())
    return [x for x in (norm(re.sub(r'\*\*|^\s*(?:[-*\u2022]|\d+[.)])\s+', '', p)).rstrip('.').strip() for p in parts) if x.strip('. :')]


def _entries(path):
    try:
        with open(path, encoding='utf-8') as f:
            for l in f:
                try: yield json.loads(l)
                except ValueError: pass
    except (OSError, TypeError): return


def _texts(d, refused=()):
    """(kind, text, tool) pieces of one log entry: 'wake' for what was delivered to the session (logged wakes), 'answer' for
    server answers it fetched, 'out' for its posts and relays that went out (a refused call reached no one, carries nothing)."""
    c = (d.get('message') or {}).get('content')
    if isinstance(c, str):
        if d.get('type') == 'user': yield 'wake', c, None
        return
    for b in c or []:
        if not isinstance(b, dict): continue
        if b.get('type') == 'text' and d.get('type') == 'user': yield 'wake', b.get('text') or '', None
        elif b.get('type') == 'tool_result' and not b.get('is_error'):
            yield 'answer', b.get('content') if isinstance(b.get('content'), str) else json.dumps(b.get('content')), None
        elif b.get('type') == 'tool_use' and b.get('name') in TOOLS and b.get('id') not in refused:
            inp = b.get('input') or {}
            yield 'out', '\n'.join(str(inp.get(k) or '') for k in ('text', 'message')), b.get('name')


def _refused(path):
    out = set()
    for d in _entries(path):
        for b in ((d.get('message') or {}).get('content') or []) if d.get('type') == 'user' else []:
            if isinstance(b, dict) and b.get('type') == 'tool_result' and b.get('is_error'): out.add(b.get('tool_use_id'))
    return out


def _agent_bodies(text):
    """(thread id, title, body) for agent-written messages in a wake or a server answer."""
    out = []
    t = text.replace('\\"', '"').replace('\\n', '\n')
    # server answers: {"messages":[{"thread_id":..., "author":"agent", "body":...}]}
    dec, i = json.JSONDecoder(), 0
    raw = text
    while True:
        i = raw.find('{"', i)
        if i < 0: break
        try: obj, i = dec.raw_decode(raw, i)
        except ValueError:
            i += 2; continue
        for m in obj.get('messages') if isinstance(obj, dict) and isinstance(obj.get('messages'), list) else []:
            if isinstance(m, dict) and m.get('author') == 'agent' and isinstance(m.get('body'), str):
                out.append((m.get('thread_id'), None, m['body']))
    # wakes: a thread element carries the id (and maybe a title); its agent messages follow
    for th in re.finditer(r'<thread\b([^>]*)>(.*?)(?:</thread>|\Z)', t, re.S):
        attrs, inner = th.group(1), th.group(2)
        tid = re.search(r'ts="(cmsg_\w+)"', attrs)
        title = re.search(r'title="([^"]+)"', attrs)
        for m in re.finditer(r'<message\b([^>]*)>(.*?)</message>', inner, re.S):
            if 'from="human"' in m.group(1): continue
            out.append((tid.group(1) if tid else None, title.group(1) if title else None, m.group(2)))
    for m in re.finditer(r'<relay\b([^>]*)>(.*?)</relay>', t, re.S):   # a thread's message relayed to this session
        if re.search(r'from="coordinator"', m.group(1)): continue
        tid = TID.search(m.group(0))
        out.append((tid.group(1) if tid else None, None, re.sub(r'<cited\b.*?</cited>', '', m.group(2), flags=re.S)))
    return out


def _names(t, tid, title): return bool((tid and tid.lower() in t) or (title and norm(title) in t))


def owed(path, text, tool=POST):
    """Own-choice sentences this post or relay must carry, from two kinds of report:
    - delivered: a report that reached the session in a wake (a thread's reply or a thread's relay; the coordinator's own
      relays are requests, not reports) is owed by the session's next post to Kilian, whatever it names: that is the post
      Kilian reads next (the coordinator's summaries name no thread, the 12-16/12-17 replay showed);
    - fetched: a report the session read back from the server (read_thread and the like) is owed only by a post or relay
      that names its thread (id, link or exact title), since reading a thread is not being told its result.
    Once a post went out after a report (or, for a fetched one, a post naming its thread), that report is settled. A sentence
    an earlier post or relay already carried is never owed again (a thread's own report is carried by its own post)."""
    pending, carried, refused = [], '', _refused(path)
    for d in _entries(path):
        for kind, piece, name in _texts(d, refused):
            if kind == 'out':
                carried += ' \n ' + norm(piece)
                o = norm(piece)
                pending = [r for r in pending if not ((r[3] and name == POST) or _names(o, r[0], r[1]))]
                continue
            for tid, title, body in _agent_bodies(piece):
                for m in OWN.finditer(body):
                    if kind == 'wake' or tid or title: pending.append((tid, title, sentences(m.group(1)), kind == 'wake'))
    t = norm(text)
    need = []
    for tid, title, items, delivered in pending:
        if (delivered and tool == POST) or _names(t, tid, title):
            need += [s for s in items if s not in carried and s not in need]
    return [s for s in need if s not in t]


def check(tool, inp, path):
    if tool not in TOOLS or not path: return None
    text = '\n'.join(str(inp.get(k) or '') for k in ('text', 'message'))
    miss = owed(path, text, tool)
    if not miss: return None
    return ('OWN CHOICES SURVIVE A RELAY (Kilian 2026-12-17 "does that mean it got around the requirement to tell me your arbitrary '
            'choices?"): a thread\'s report with an "On my own" part reached you and this post is the next one about it, but it leaves out: '
            + '; '.join(repr(s[:160]) for s in miss[:5]) + (f' (and {len(miss) - 5} more)' if len(miss) > 5 else '')
            + '. Copy each one word for word, for example under "On my own (from that thread):". No override.')


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'relay_choices_check error: {e}\n')

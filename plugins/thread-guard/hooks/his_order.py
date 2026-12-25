"""Was this thread started on Kilian's order? Then no check refuses its steps: the check's text comes along as a note (run.py his_step).
Kilian 2026-12-25 (cmsg_01HdhANNPxz1f5xqDwR22cfLMH6tzUCy3xtRY12ukzDxFQ): "MAKE MY SHIT AUTOMATIC JUST TIE IT TO THE MESSAGES IMMEDIATELY PRECEDING YOU STARTING A
NEW THREAD". Read from the server's own answers to read_thread (no thread_id) and read_project_chat, which kilian_log.py hands to keep() as they arrive; nothing
is quoted or claimed by a session. A hook cannot ask the server itself, so rules_primer.py has each thread make that read first.
Tests: python3 plugins/thread-guard/hooks/test_run_soften.py"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
READ = ('read this thread once with mcp__hearthbot__read_thread (no thread_id, limit 50); if Claude started it, also mcp__hearthbot__read_project_chat with cursor "newest_first:"')


def store(ev):
    import session_log
    return os.path.join(session_log.LOG_DIR, re.sub(r'[^\w-]', '', str(ev.get('session_id') or 'none')) + '.order')


def rows(ev):
    try:
        with open(store(ev), encoding='utf-8') as f: return json.load(f)
    except (OSError, ValueError): return {'thread': {}, 'chat': {}, 'root': ''}


def inner(m):
    """The record the server writes as a message of its own, such as "thread_started"; {} for something said."""
    try: b = json.loads(m.get('body') or '') if m.get('author') == 'agent' else {}
    except ValueError: b = {}
    return b if isinstance(b, dict) else {}


def keep(ev):
    """Called with each server answer: notes who wrote what in this thread and in the project chat, in the server's order."""
    import kilian_log
    tool, inp = str(ev.get('tool_name') or ''), ev.get('tool_input') or {}
    R, own = rows(ev), tool.endswith('read_thread')
    if own and inp.get('thread_id') not in (None, '', R['root']) or not own and not tool.endswith('read_project_chat'): return   # another thread's messages are no order for this one
    for m in kilian_log.parse(ev.get('tool_response')):
        b = inner(m)
        R['thread' if own else 'chat'][m['id']] = dict(at=m.get('created_at') or '', his=m.get('author') == 'user', record=bool(b.get('kind')) or m.get('thread_id') == m['id'] and m.get('author') != 'user',
                                                      given=b.get('relay_message_ids') or [] if b.get('direction') == 'received' else [])
    if own:
        root = re.search(r'"thread_id":\s*"(cmsg_\w+)"', kilian_log._text(ev.get('tool_response')))
        R['root'] = root[1] if root else R['root']
    f = store(ev); os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f'{f}.{os.getpid()}', 'w', encoding='utf-8') as h: json.dump(R, h)
    os.replace(f'{f}.{os.getpid()}', f)


def decide(R):
    """('his', [ids of his messages that are its order]), ('none', []) when it has none, or ('unread', []) while the messages have not been read."""
    T, root = R['thread'], R['root']
    his = [i for i, m in T.items() if m['his']] + [g for m in T.values() for g in m['given']]   # the one it was started on, those he wrote in it, those of his passed to it
    if his: return 'his', list(dict.fromkeys(his))
    if root not in T or root not in R['chat']: return 'unread', []
    before = sorted((m['at'], i) for i, m in R['chat'].items() if m['at'] < T[root]['at'] and i != root)
    if not before: return 'unread', []
    for at, i in reversed(before):   # right before Claude started it: only the server's records and the starts of other threads may lie between
        m = R['chat'][i]
        if m['his']: his.append(i)
        elif not m['record']: break
    return ('his', his) if his else ('none', [])


def of(ev): return decide(rows(ev))

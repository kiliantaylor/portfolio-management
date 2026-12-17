#!/usr/bin/env python3
"""Project-wide traffic for the merge gate's replay, taken from the server's own answers (coordinator 2026-12-17: "make the
gate replay recent project-wide traffic fetched from the server (threads and project chat), not just the local session
record"; Kilian 2026-12-17 "avoid false positives as much as false negatives").

A hook cannot call the project's tools, so the merging session reads the traffic itself and the gate reads those answers
from the session's record (session_log keeps them whole), main thread and subagents alike:
  - list_threads with since <= the window start: the threads active in the window (every next_cursor page followed);
  - the project chat (read_project_chat): read from the window start (a cursor at its time, start_cursor()) on, each
    next cursor followed to a page with has_more false; or, where the project offers it, newest first (order
    newest_first) from now until a page reaches the window start; every thread the chat names in the window (a thread started or a message routed to it) is added;
  - read_thread for each of those threads, newest first, paged until a message at or before the window start or a page
    with has_more false.
The window starts when the base version of the changed checks went live: for each changed check its latest base commit,
the earliest of those (a brand-new check: the latest base commit touching the hooks folder), so the replay is traffic the
old checks passed live. coverage() names every thread or page still unread; items() turns the messages in the window into replay items.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_server_traffic.py
"""
import json, os, re
import datetime as _dt

EARLY = _dt.datetime.min.replace(tzinfo=_dt.timezone.utc)
LATE = _dt.datetime.max.replace(tzinfo=_dt.timezone.utc)


def _at(s, default):
    """An ISO time as a UTC datetime, compared as a time (text comparison misorders "...00Z" and "...00.5Z", coordinator
    12-17: exact window edges); default when it is missing or does not parse."""
    try:
        t = _dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
        return t if t.tzinfo else t.replace(tzinfo=_dt.timezone.utc)
    except ValueError: return default

READS = ('mcp__hearthbot__list_threads', 'mcp__hearthbot__read_project_chat', 'mcp__hearthbot__read_thread')
TS = re.compile(r'^\d{4}-\d\d-\d\dT')


def _objs(text):
    """JSON objects in a server answer (the answer is wrapped in a data notice)."""
    dec, i, out = json.JSONDecoder(), 0, []
    while True:
        i = text.find('{"', i)
        if i < 0: return out
        try: obj, j = dec.raw_decode(text, i)
        except ValueError:
            i += 2; continue
        out.append(obj); i = j


def answers(paths, since=''):
    """(tool, input, answer object) for each server read in the given session records, read at or after since (the gate
    passes the pull request's head commit time, so the replay sees the traffic as it stands at the merge)."""
    out = []
    for p in paths:
        uses, res = {}, {}
        try:
            with open(p, encoding='utf-8') as f:
                for l in f:
                    try: d = json.loads(l)
                    except ValueError: continue
                    for b in (d.get('message') or {}).get('content') or []:
                        if not isinstance(b, dict): continue
                        if b.get('type') == 'tool_use' and b.get('name') in READS: uses[b.get('id')] = b
                        elif b.get('type') == 'tool_result' and not b.get('is_error') and _at(d.get('timestamp'), LATE) >= _at(since, EARLY): res[b.get('tool_use_id')] = b
        except OSError: continue
        for uid, u in uses.items():
            r = res.get(uid)
            c = r and r.get('content')
            if not isinstance(c, str): c = json.dumps(c) if c else ''
            for o in _objs(c):
                if isinstance(o, dict) and ('messages' in o or 'sessions' in o or 'threads' in o):
                    out.append((u['name'], u.get('input') or {}, o)); break
    return out


def _thread_list(o): return o.get('sessions') or o.get('threads') or []


def cursor_time(c):
    """The time a chat cursor points at (its leading number is microseconds since 1970), or None."""
    m = re.match(r'(\d{13,17})\.', str(c or ''))
    return _dt.datetime.fromtimestamp(int(m.group(1)) / 1e6, _dt.timezone.utc) if m else None


def start_cursor(start):
    """A chat cursor that starts reading at the window start, so the chat before it is never read (the server takes any
    microsecond time with a version-4 id)."""
    return f'{int(_at(start, EARLY).timestamp() * 1e6)}.00000000-0000-4000-8000-000000000000'


def forward_chain(pages, start):
    """The chat read oldest first from at or before the window start (a cursor at or before it, or a page holding a message
    at or before it), each page's next cursor read in turn, to a page with has_more false."""
    fwd = [(i, o) for i, o in pages if str(i.get('order') or '') != 'newest_first' and isinstance(o, dict)]
    by_cursor = {str(i['cursor']): o for i, o in fwd if i.get('cursor')}
    cut = _at(start, EARLY)
    for i, o in fwd:
        c = cursor_time(i.get('cursor'))
        if not ((c is not None and c <= cut) or any(_at(m.get('created_at'), LATE) <= cut for m in o.get('messages') or [] if isinstance(m, dict))):
            continue
        seen = set()
        while o is not None and id(o) not in seen:
            seen.add(id(o))
            if o.get('has_more') is False: return True
            o = by_cursor.get(str(o.get('next_cursor') or o.get('cursor') or ''))
    return False


def newest_chain(pages, start):
    """The chat read newest first from now (no cursor), each page's next cursor read in turn, until a page holds a message
    at or before the window start or says has_more false: the window is covered without reading older chat (coordinator
    12-17: reading the whole chat back to September for every check change cost several hundred thousand tokens)."""
    newest = [(i, o) for i, o in pages if str(i.get('order') or '') == 'newest_first' and isinstance(o, dict)]
    by_cursor = {str(i['cursor']): o for i, o in newest if i.get('cursor')}
    cut = _at(start, EARLY)
    for i, o in newest:
        if i.get('cursor'): continue
        seen = set()
        while o is not None and id(o) not in seen:
            seen.add(id(o))
            ms = [m for m in o.get('messages') or [] if isinstance(m, dict)]
            if o.get('has_more') is False or any(_at(m.get('created_at'), LATE) <= cut for m in ms): return True
            o = by_cursor.get(str(o.get('next_cursor') or o.get('cursor') or ''))
    return False


def coverage(ans, start):
    """(missing, threads, chat): what is still unread for the window starting at start (ISO time), the messages per thread,
    and the chat messages. missing is empty when every thread and the chat are covered."""
    missing, threads, chat_pages = [], {}, []
    lists = [(i, o) for t, i, o in ans if t == READS[0] and _at(i.get('since'), LATE) <= _at(start, EARLY)]
    if not lists: missing.append(f'the thread list since {start} (list_threads with since={start})')
    cursors = {str(i.get('cursor')) for _, i in lists if i.get('cursor')}
    for i, o in lists:
        if o.get('next_cursor') and o['next_cursor'] not in cursors: missing.append(f'the next page of the thread list (cursor {o["next_cursor"]})')
        for s in _thread_list(o):   # a list read from earlier also names threads that went quiet before the window
            if s.get('thread_id') and _at(s.get('last_activity_at'), LATE) >= _at(start, EARLY): threads.setdefault(s['thread_id'], s.get('title') or '')
    for t, i, o in ans:
        if t == READS[1]: chat_pages.append(o)
    chat = {m['id']: m for o in chat_pages for m in o.get('messages') or [] if isinstance(m, dict) and m.get('id')}
    pages = [(i, o) for t, i, o in ans if t == READS[1]]
    if not (newest_chain(pages, start) or forward_chain(pages, start)):
        missing.append(f'the project chat from {start} to its last page (read_project_chat with cursor "{start_cursor(start)}", '
                       'then each next cursor it returns until has_more is false)')
    for m in chat.values():
        if _at(m.get('created_at'), EARLY) < _at(start, EARLY): continue
        try: j = json.loads(m.get('body') or '')
        except ValueError: continue
        if isinstance(j, dict) and j.get('thread_root_id'): threads.setdefault(j['thread_root_id'], j.get('title') or '')
    msgs = {}
    for t, i, o in ans:
        if t != READS[2]: continue
        tid = i.get('thread_id') or o.get('thread_id')
        if tid: msgs.setdefault(tid, []).append(o)
    out = {}
    for tid, title in sorted(threads.items()):
        pages = msgs.get(tid) or []
        ms = {m['id']: m for o in pages for m in o.get('messages') or [] if isinstance(m, dict) and m.get('id')}
        if not (any(o.get('has_more') is False for o in pages) or any(_at(m.get('created_at'), LATE) <= _at(start, EARLY) for m in ms.values())):
            missing.append(f'thread {title or tid} ({tid}) back to {start}')
        out[tid] = [m for m in ms.values() if _at(m.get('created_at'), EARLY) >= _at(start, EARLY)]
    return missing, out, [m for m in chat.values() if _at(m.get('created_at'), EARLY) >= _at(start, EARLY)]


def write_answers(threads, chat, dest):
    """The window's messages as server-answer files replay.py reads (one per thread, one for the chat)."""
    os.makedirs(dest, exist_ok=True)
    paths = []
    for n, (tid, ms) in enumerate(sorted(threads.items())):
        p = os.path.join(dest, f'thread_{n}.json'); json.dump({'messages': sorted(ms, key=lambda m: m.get('created_at', ''))}, open(p, 'w')); paths.append(p)
    p = os.path.join(dest, 'chat.json'); json.dump({'messages': sorted(chat, key=lambda m: m.get('created_at', ''))}, open(p, 'w')); paths.append(p)
    return paths


def window_start(repo, base_sha, files, gh):
    """When the base version of the changed checks went live (see the module note)."""
    dates = []
    for f in files:
        c = gh(f'repos/{repo}/commits?path={f}&sha={base_sha}&per_page=1') or []
        if c: dates.append(c[0]['commit']['committer']['date'])
    if not dates:
        c = gh(f'repos/{repo}/commits?path=plugins/thread-guard/hooks&sha={base_sha}&per_page=1') or []
        if c: dates.append(c[0]['commit']['committer']['date'])
    if not dates: raise RuntimeError('no base commit found for the changed checks')
    return min(dates)

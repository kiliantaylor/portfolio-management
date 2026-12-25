#!/usr/bin/env python3
"""PreToolUse hook.
1. KEEP HIM POSTED (Kilian 2026-12-23, after a thread went 20 minutes without an update: "you shouldn't be able to not update me, what happened to
   the enforcement of that rule?"). Within a turn, once REPLY_SECONDS have passed since the turn began or since the last status (post_message,
   request_decision, post_widget, or an update_progress_checklist whose text changed, by the thread or a helper), the next call is refused until
   one goes out; outside a project session it is one reminder. One changed checklist line is enough, sent beside the next call, so the work never
   waits. A call that only saves a file goes through; the next other call is held. The project chat has no checklist and sends a post. A tool call that runs longer cannot be interrupted by a hook.
2. NO WHOLE-MOUNT SEARCHES. A recursive search (grep -r, rg, find, du, ls -R, Grep/Glob) rooted at the project files
   folder itself (/mnt/project-files or /mnt/attach/project-files) is refused: the network mount times out. Search the
   folder that holds the code (valuation/, routines/, live/, ...).
Part 1 skips a subagent's own tool calls (hook input carries agent_id): a subagent cannot post in the thread.
Prints nothing for any other call. Tests: python3 plugins/thread-guard/hooks/test_answer_first.py
"""
import json, os, re, sys, datetime as dt

REPLY_SECONDS = int(os.environ.get('ANSWER_FIRST_SECONDS', '300'))
REPLY_TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__post_widget')
STATUS_TOOLS = REPLY_TOOLS + ('mcp__hearthbot__update_progress_checklist',)
ROOT = r'/mnt/(?:attach/)?project-files/?'
ROOT_ARG = re.compile(r'(?<![\w/.-])' + ROOT + r'(?=$|[\s"\';|&)])')
# the search tool must be the command of a segment (after an optional timeout/nice/env/xargs/sudo prefix), not a word inside
# a script or message: 12-17 false blocks matched 'tree' in heredoc Python and 'find' in a pasted wake
PREFIX = r'(?:^|(?<=[(`{!]))\s*(?:\$\(\s*)?(?:(?:timeout\s+(?:-\S+\s+)*\S+|then|do|else|time|nice|sudo|xargs(?:\s+-\S+)*|env(?:\s+\w+=\S*)*|\w+=\S*)\s+)*'
SEARCH = re.compile(PREFIX + r'(grep\s+(-\w*[rR]\w*|--recursive)|rg\b|find\b|du\b|ls\s+-\w*R|tree\b)', re.M)
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.S)
CD_ROOT = re.compile(r'\bcd\s+["\']?' + ROOT + r'["\']?\s*(&&|;|$)')
DOT_SEARCH = re.compile(PREFIX + r'(grep\s+(-\w*[rR]\w*|--recursive)[^|;&]*\s\.(\s|$)|rg\b[^|;&]*\s\.(\s|$)|find\s+\.(\s|$)|du\b[^|;&]*\s\.(\s|$)|ls\s+-\w*R)')


def deny(reason):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason': reason}}))


def ts(e):
    t = e.get('timestamp')
    if not t: return None
    try: return dt.datetime.fromisoformat(str(t).replace('Z', '+00:00'))
    except ValueError: return None


def results(line):
    """The refused or failed results on a record line."""
    try: c = (json.loads(line).get('message') or {}).get('content')
    except (ValueError, AttributeError): return []
    return [x for x in c if isinstance(x, dict) and x.get('is_error')] if isinstance(c, list) else []


def silent_for(path, prompt_id=None, now=None):
    """Seconds since the current turn began or its last status, when over REPLY_SECONDS, else None.
    A turn begins at its mark in the record (user text, not a tool result) or where promptId changes. A checklist update counts only
    when its text differs from the previous checklist (re-posting the same card tells Kilian nothing)."""
    try: lines = open(path).read().splitlines()
    except OSError: return None
    start, last, pid, checklist = None, None, None, None
    held = {x.get('tool_use_id') for l in lines if '"is_error": true' in l or '"is_error":true' in l for x in results(l)}   # reached nobody
    for l in lines:
        try: e = json.loads(l)
        except ValueError: continue
        t, m, epid = ts(e), e.get('message') or {}, e.get('promptId')
        if e.get('isSidechain') or t is None: continue
        content = m.get('content')
        is_result = isinstance(content, list) and any(isinstance(c, dict) and c.get('type') == 'tool_result' for c in content)
        if (e.get('type') == 'user' and not is_result) or (epid and pid and epid != pid) or start is None:
            start, last = t, None
        if epid: pid = epid
        if e.get('type') != 'assistant': continue
        for c in content or []:
            if not (isinstance(c, dict) and c.get('type') == 'tool_use' and c.get('name') in STATUS_TOOLS): continue
            if c.get('id') and c['id'] in held: continue
            if c['name'] == 'mcp__hearthbot__update_progress_checklist':
                text = str((c.get('input') or {}).get('text') or '')
                if text == checklist: continue
                checklist = text
            last = t
    if start is None or (prompt_id and pid and prompt_id != pid): return None   # this call opens a new turn
    age = ((now or dt.datetime.now(dt.timezone.utc)) - max(start, last or start)).total_seconds()
    return age if age > REPLY_SECONDS else None


def first_time(d, quiet, now=None):
    """True once per REPLY_SECONDS of one quiet spell (thread_guard's marker): keyed by when the spell began."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import thread_guard as T
        began = (now or dt.datetime.now(dt.timezone.utc)).timestamp() - quiet
        return T.first_time(d, f'POST A STATUS-{began:.0f}-{int(quiet // REPLY_SECONDS)}')
    except Exception: return True


BATCH_S = 5   # calls sent in one batch start within seconds of each other


def beside(d, start=False):
    """A status call of this batch: noted when it starts (start=True), so the calls sent beside it go on."""
    import tempfile, hashlib, time
    p = os.path.join(tempfile.gettempdir(), 'answer_first_' + hashlib.sha1(str(d.get('session_id')).encode()).hexdigest()[:16])
    if start:
        open(p, 'w').close(); return True
    try: return time.time() - os.path.getmtime(p) < BATCH_S
    except OSError: return False


def helper_status(d, quiet):
    """(seconds since the last status, counting what a helper put on the checklist; is this a project session)."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import helper_watch as H, session_log as SL, time
        if d.get('transcript_path') != SL.main_log(d): return quiet, True
        last = H.last_status(d)[0]
        return min(quiet, time.time() - last) if last else quiet, H.wrote(d)
    except Exception: return quiet, True


def releases(d, tool, inp):
    """A step that reviews a held post: never held for a status, or the two would wait on each other."""
    try:
        import thread_guard as T
        path = d.get('transcript_path') or ''
        hold = T.state(path, held=True)[5]
        return bool(hold is not None and T.releases_line(tool, inp, hold))
    except Exception: return False


def saves_file(tool, inp):
    """A call that only saves a file is never held for a status (Kilian 2026-12-25: "IT THREW AWAY CODE"); the next other step is."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import kept_call
        return kept_call.saves_file(tool, inp)
    except Exception: return tool in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')


def mount_search(tool, inp):
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        shell = HEREDOC.sub('<<HEREDOC', cmd)          # a heredoc body is a script or text, not a shell search
        parts = re.split(r'\|\||&&|;|\||\n', shell)
        for part in parts:
            if SEARCH.search(part) and ROOT_ARG.search(part): return cmd
        if CD_ROOT.search(shell) and any(DOT_SEARCH.search(p) for p in parts): return cmd
        return None
    if tool in ('Grep', 'Glob'):
        p = str(inp.get('path') or '')
        if re.fullmatch(ROOT, p): return p
        if tool == 'Glob' and re.match(ROOT + r'\*\*', str(inp.get('pattern') or '')): return inp['pattern']
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    tool, inp = d.get('tool_name') or '', d.get('tool_input') or {}
    if tool.startswith('mcp__hearthbot__'):
        if tool in STATUS_TOOLS: beside(d, start=True)
        return
    sub = bool(d.get('agent_id')) or '/subagents/' in str(d.get('transcript_path') or '')
    quiet = None if sub else silent_for(d.get('transcript_path') or '', d.get('prompt_id'))
    if quiet is not None:
        quiet, his = helper_status(d, quiet)
        if quiet > REPLY_SECONDS and tool != 'ToolSearch' and not beside(d) and not saves_file(tool, inp) and not releases(d, tool, inp) and (his or first_time(d, quiet)):
            how = ('Change the checklist (mcp__hearthbot__update_progress_checklist): the step in progress says in plain words what you are doing '
                   'right now. Send it first, in one batch with this call, so the work goes on; a post is only for news. '
                   'If you have no such tool (the project chat): send one plain line with mcp__hearthbot__post_message instead, what is being done and what '
                   'comes next. Send it before you start its review: once it is held, its review goes through.')
            if his: return deny(f'POST A STATUS (RULES 57; Kilian 2026-12-23: "you shouldn\'t be able to not update me"). Nothing has '
                                f'changed for him in {int(quiet // 60)} min. ' + how)
            return deny(f'STATUS REMINDER (RULES 57): nothing has changed on this thread in {int(quiet // 60)} min. ' + how)
    hit = mount_search(tool, inp)
    if hit:
        return deny('WHOLE-MOUNT SEARCH REFUSED (Kilian 2026-11-30): a recursive search rooted at the project files folder '
                    'times out on the network mount. Search the folder that holds what you need, e.g. '
                    '/mnt/project-files/valuation (code), valuation/data, routines/, or a single runs/D/SYM folder.')


if __name__ == '__main__':
    main()

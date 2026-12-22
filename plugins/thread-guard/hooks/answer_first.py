#!/usr/bin/env python3
"""PreToolUse hook: answer first (Kilian 2026-11-30, thread 'Explain low add-next levels': "how will you enforce this because
I know I've already asked you to fix this and it hasn't worked").

1. ANSWER WITHIN 5 MINUTES. When Kilian's latest message in the thread is more than REPLY_SECONDS old and no reply
   (post_message, request_decision or post_widget) has gone out since it, every tool call other than the thread tools
   (mcp__hearthbot__*) is refused until one does. The reply says what is already known (the main finding or driver so far),
   then the work goes on. A reaction or a checklist update does not count.
2. NO WHOLE-MOUNT SEARCHES. A recursive search (grep -r, rg, find, du, ls -R, Grep/Glob) rooted at the project files
   folder itself (/mnt/project-files or /mnt/attach/project-files) is refused: the network mount times out. Search the
   folder that holds the code (valuation/, routines/, live/, ...).
3. KEEP HIM POSTED (Kilian 2026-12-15, INTC card audit silent 6+ min after one line: "This is taking too long without you
   updating me on what you are doing this is also a code failure"). Within a turn, once REPLY_SECONDS have passed since
   the turn began or since the last status (post_message, request_decision, post_widget, or an update_progress_checklist
   whose text changed), a reminder comes, once per REPLY_SECONDS of quiet; no call is refused for it (Kilian 2026-12-22:
   "lmfao your solution to slow work is to stop work are you kidding me"). The status is
   one plain-English line on what is being done now and what comes next. Same 5-minute bound as part 1: it is Kilian's
   own reply standard (11-30) and sits under the 6 minutes he called a failure; no new threshold is introduced.
   A single tool call that runs longer cannot be interrupted by a PreToolUse hook: post a line before starting one.
Parts 1 and 3 skip a subagent's own tool calls (hook input carries agent_id): a subagent cannot post in the thread, so it could
never clear the refusal (2026-12-02, CRDO citation-gate checkers). Part 2 applies to subagents too.
Prints nothing for any other call.
"""
import json, os, re, sys, datetime as dt

REPLY_SECONDS = int(os.environ.get('ANSWER_FIRST_SECONDS', '300'))
REPLY_TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__post_widget')
STATUS_TOOLS = REPLY_TOOLS + ('mcp__hearthbot__update_progress_checklist',)
HUMAN = re.compile(r'from="human"[^>]*trust="principal"|trust="principal"[^>]*from="human"')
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


def text_of(content):
    if isinstance(content, str): return content
    out = []
    for c in content or []:
        if isinstance(c, dict):
            if c.get('type') == 'text': out.append(str(c.get('text') or ''))
            elif c.get('type') == 'tool_result':
                out.append(text_of(c.get('content')) if not isinstance(c.get('content'), str) else c['content'])
    return '\n'.join(out)


def reply_owed(path, now=None):
    """Seconds since Kilian's latest message when no reply has gone out since it, else None."""
    try: lines = open(path).read().splitlines()
    except OSError: return None
    last_h, replied = None, False
    for l in lines:
        try: e = json.loads(l)
        except ValueError: continue
        m = e.get('message') or {}
        if e.get('type') == 'user' and not e.get('isSidechain'):
            content = m.get('content')
            # a human wake arrives as user text, not as a tool result
            if isinstance(content, list) and any(isinstance(c, dict) and c.get('type') == 'tool_result' for c in content): continue
            if HUMAN.search(text_of(content)) and ts(e): last_h, replied = ts(e), False
        elif e.get('type') == 'assistant' and last_h is not None:
            for c in m.get('content') or []:
                if isinstance(c, dict) and c.get('type') == 'tool_use' and c.get('name') in REPLY_TOOLS: replied = True
    if last_h is None or replied: return None
    age = ((now or dt.datetime.now(dt.timezone.utc)) - last_h).total_seconds()
    return age if age > REPLY_SECONDS else None


def silent_for(path, prompt_id=None, now=None):
    """Seconds since the current turn began or its last status, when over REPLY_SECONDS, else None.
    A turn begins at a wake line (user text, not a tool result) or where promptId changes. A checklist update counts only
    when its text differs from the previous checklist (re-posting the same card tells Kilian nothing)."""
    try: lines = open(path).read().splitlines()
    except OSError: return None
    start, last, pid, checklist = None, None, None, None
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
    if tool.startswith('mcp__hearthbot__'): return
    sub = bool(d.get('agent_id')) or '/subagents/' in str(d.get('transcript_path') or '')
    age = None if sub else reply_owed(d.get('transcript_path') or '')
    if age is not None:
        return deny(f'REPLY FIRST (Kilian 2026-11-30: answer as soon as the main finding is known). His latest message is '
                    f'{int(age // 60)} min old and no reply has gone out since. Post what you already know now with '
                    'mcp__hearthbot__post_message (the main finding or driver so far, in one or two lines, and what you are '
                    'checking next), then continue. Every other tool is refused until then.')
    quiet = None if sub else silent_for(d.get('transcript_path') or '', d.get('prompt_id'))
    if quiet is not None and first_time(d, quiet):
        return deny(f'POST A STATUS (Kilian 2026-12-15: "taking too long without you updating me on what you are doing"). '
                    f'Nothing has gone to him for {int(quiet // 60)} min. Reminder, nothing is held: post one plain-English '
                    'line with mcp__hearthbot__post_message (what you are doing right now and what comes next, no ids), or '
                    'update the checklist with the current step. Before a step that will run for minutes, post a line first.')
    hit = mount_search(tool, inp)
    if hit:
        return deny('WHOLE-MOUNT SEARCH REFUSED (Kilian 2026-11-30): a recursive search rooted at the project files folder '
                    'times out on the network mount. Search the folder that holds what you need, e.g. '
                    '/mnt/project-files/valuation (code), valuation/data, routines/, or a single runs/D/SYM folder.')


if __name__ == '__main__':
    main()

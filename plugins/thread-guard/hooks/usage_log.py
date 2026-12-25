#!/usr/bin/env python3
"""Stop / SessionEnd hook: log this session's token use (Kilian 2026-12-07: "start logging all token usage and identify ways you
can be more efficient going forward").

At the end of each turn it re-reads the session transcript (main thread plus every subagent transcript: forecasters,
supervisor, gate checkers) and writes one summary per session to
    /mnt/project-files/usage/sessions/<first day>/<session id>.json
(overwritten each turn, so the file always holds the session's running total; nothing is appended twice).
The summary holds, per model: API calls, input, cache read, cache write (1h / 5m) and output tokens; the largest context seen;
per step what held the thread up (timeline); per tool: calls and result characters; hook refusals by check name; the biggest tool results; files read 3+ times;
whole-mount searches. routines/usage_report.py in the project folder turns these into usage/report.md and usage/lessons.md,
and rules_primer.py puts the lessons in front of every new session.

No transcript on disk (cloud threads, 12-08): run.py points transcript_path at session_log.py's own log, and session_log
also calls write() every 2 min from PostToolUse (Stop may not fire there). That log has calls, result sizes and refusals
but no token counts, so the summary carries source "thread-guard-log" and an empty models block.
Writes only where the project folder is mounted (valuation/RULES.md exists); prints nothing; never blocks (fails silent).
Tests: python3 plugins/thread-guard/hooks/test_usage_log.py
"""
import datetime as dt, functools, glob, json, os, re, sys

ROOT = os.environ.get('USAGE_ROOT', '/mnt/project-files')
REFUSAL = re.compile(r'^(?:PreToolUse|PostToolUse|Stop)?:?\S*\s*hook (?:error|blocking error)[^:]*:\s*(.*)', re.S)
MOUNT_SEARCH = re.compile(r'\b(?:grep\s+-\w*[rR]|rg\b|find\b|du\b|ls\s+-\w*R)[^|;&]*\s/mnt/(?:attach/)?project-files/?(?:\s|$|["\'])')
OWN_LOG_DIR = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')  # session_log.py, when no transcript
BIG = 20000  # characters: a tool result this size is ~5k tokens carried through every later call of the session


def refusal_key(text):
    """The check's name from a hook refusal: the capitalised lead words ('KEEP TALKING', 'BACKTEST TAX') or the first words."""
    m = REFUSAL.match(text.strip())
    if not m: return None
    body = m.group(1).strip()
    k = re.match(r'([A-Z][A-Z0-9 /_-]{3,40}?)(?=\s*[(:.]|\s+[a-z]|$)', body)
    return (k.group(1).strip() if k else ' '.join(body.split()[:4]))[:48]


def text_of(c):
    if isinstance(c, str): return c
    out = []
    for x in c or []:
        if isinstance(x, dict):
            if x.get('type') == 'text': out.append(str(x.get('text') or ''))
            elif x.get('type') == 'tool_result': out.append(text_of(x.get('content')))
    return '\n'.join(out)


def tool_key(name, inp):
    if name == 'Bash': return ' '.join(str(inp.get('command') or '').split())[:140]
    if name in ('Read', 'Edit', 'Write', 'NotebookEdit'): return str(inp.get('file_path') or '')
    if name in ('Grep', 'Glob'): return f"{inp.get('pattern')} @ {inp.get('path') or '.'}"
    if name == 'WebFetch': return str(inp.get('url') or '')[:140]
    return ''


def scan(path, acc, agent=False):
    try: f = open(path, encoding='utf-8')
    except OSError: return
    seen, uses = acc['_msg_ids'], {}
    with f:
        for line in f:
            try: e = json.loads(line)
            except ValueError: continue
            t = e.get('timestamp')
            if t:
                acc['first'] = min(acc['first'] or t, t); acc['last'] = max(acc['last'] or t, t)
            m = e.get('message') or {}
            if e.get('type') == 'assistant':
                u, mid, model = m.get('usage') or {}, m.get('id'), m.get('model') or '?'
                if u and mid and mid not in seen and model != '<synthetic>':
                    seen.add(mid)
                    s = acc['models'].setdefault(model, {k: 0 for k in ('calls', 'input', 'cache_read', 'cache_write_1h',
                                                                         'cache_write_5m', 'output')})
                    cc = u.get('cache_creation') or {}
                    w1h = cc.get('ephemeral_1h_input_tokens')
                    w5m = cc.get('ephemeral_5m_input_tokens')
                    if w1h is None and w5m is None: w1h, w5m = 0, u.get('cache_creation_input_tokens') or 0
                    s['calls'] += 1; s['input'] += u.get('input_tokens') or 0; s['cache_read'] += u.get('cache_read_input_tokens') or 0
                    s['cache_write_1h'] += w1h or 0; s['cache_write_5m'] += w5m or 0; s['output'] += u.get('output_tokens') or 0
                    ctx = (u.get('input_tokens') or 0) + (u.get('cache_read_input_tokens') or 0) + (u.get('cache_creation_input_tokens') or 0)
                    k = 'max_context_agents' if agent else 'max_context'
                    acc[k] = max(acc[k], ctx)
                    if not agent: acc['main_calls'] += 1
                for x in m.get('content') or []:
                    if isinstance(x, dict) and x.get('type') == 'tool_use':
                        inp = x.get('input') or {}
                        uses[x.get('id')] = (x.get('name') or '?', inp)
                        if x.get('name') in ('Agent', 'Task'): acc['agents_started'] += 1
                        if x.get('name') == 'Bash' and MOUNT_SEARCH.search(str(inp.get('command') or '')): acc['mount_searches'] += 1
                        if x.get('name') == 'Read' and not inp.get('limit'):
                            p = str(inp.get('file_path') or ''); acc['_reads'][p] = acc['_reads'].get(p, 0) + 1
            elif e.get('type') == 'user':
                c = m.get('content')
                if not agent and isinstance(c, str) and not acc['title']:
                    tt = re.search(r'Thread title: "([^"\n]{1,120})"', c)
                    if tt: acc['title'] = tt.group(1)
                    th = re.search(r'<thread ts="(cmsg_\w+)"', c)
                    if th and not acc['thread']: acc['thread'] = th.group(1)
                    if not acc['title'] and not acc['_prompt']: acc['_prompt'] = ' '.join(c.split())[:100]
                for x in (c if isinstance(c, list) else []):
                    if not isinstance(x, dict): continue
                    if x.get('type') == 'text' and not agent and not acc['title']:
                        tt = re.search(r'Thread title: "([^"\n]{1,120})"', str(x.get('text') or ''))
                        if tt: acc['title'] = tt.group(1)
                        th = re.search(r'<thread ts="(cmsg_\w+)"', str(x.get('text') or ''))
                        if th and not acc['thread']: acc['thread'] = th.group(1)
                    if x.get('type') != 'tool_result': continue
                    name, inp = uses.get(x.get('tool_use_id'), ('?', {}))
                    body = text_of(x.get('content'))
                    size = x.get('chars') if isinstance(x.get('chars'), int) else len(body)  # session_log keeps the full size
                    s = acc['tools'].setdefault(name, {'calls': 0, 'chars': 0, 'errors': 0})
                    s['calls'] += 1; s['chars'] += size; s['errors'] += bool(x.get('is_error'))
                    if x.get('is_error'):
                        k = refusal_key(body)
                        if k: acc['refusals'][k] = acc['refusals'].get(k, 0) + 1
                    if size >= BIG:
                        acc['big'].append({'tool': name, 'key': tool_key(name, inp), 'chars': size, 'agent': agent})


# ---- what the thread waited for (Kilian 2026-12-22 "if something runs slow, figure it out and speed it up") ----
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?(?:\n[ \t]*\2(?=\s|$)|\Z)", re.S)
SCRIPT = re.compile(r"""(?:^|[\s('"])([^\s('"]*/)?([\w.-]+\.(?:py|sh))(?=[\s;)'"]|$)['"]?(?:\s+([a-z][\w-]*)(?=\s|$))?""")
GIT = re.compile(r'^\s*(?:\w+=\S*\s+)*(?:time\s+)?git\s+(?:-[Cc]\s+\S+\s+)*([a-z][\w-]*)')
RUNS = re.compile(r'^\s*(?:\w+=\S*\s+)*(?:(?:time|timeout\s+\S+|nohup|exec|xargs(?:\s+-\S+)*)\s+)*(?:python[\d.]*|sh|bash)\s|^\s*(?:\w+=\S*\s+)*(?:\./|/)\S+\.(?:py|sh)\b')
LEAD = re.compile(r'^\s*(?:[({!]\s*|(?:do|then|else|elif|if|while|until)\s+)+')  # a group, a loop or a condition around the command
THINK = 'thinking and writing'
AFTER = ('PostToolUse', 'PostToolUseFailure', 'Stop', 'SessionEnd')


BRIEF = re.compile(r'(?<![\w-])(brief_[A-Za-z_]+|[A-Za-z_]+_brief)[\w-]*\.(?:md|txt)\b')


def helper_kind(inp):
    """'agent TYPE', and for a type that does any job the job too: the brief it was handed (2026-12-24: 571 runs of general-purpose, 26 h, that nobody could tell apart)."""
    t, q = str(inp.get('subagent_type') or 'general-purpose'), str(inp.get('prompt') or '')
    if ':' in t: return 'agent ' + t
    m = BRIEF.search(q); k = 'answerer' if 'answer_copy.py wait' in q else m.group(1).rstrip('_') if m else ''
    return f'agent {t} {k}'.rstrip()


HOOKS = os.path.dirname(os.path.abspath(__file__))
LUMPS = ('other commands', 'scratch script')  # steps_of's names for what has no name of its own
ASKS = {'git ' + x for x in ('add', 'branch', 'cat-file', 'check-ignore', 'config', 'diff', 'log', 'ls-files', 'ls-tree', 'merge-base', 'remote', 'rev-list', 'rev-parse', 'show', 'status', 'symbolic-ref')}  # quick beside a program
LONG = 10  # source: own choice, seconds; the shortest run listed. In the 5 days to 2026-12-24 these two held threads up 57,000 s and no record said what ran


def steps_of(name, inp):
    """The steps one call is made of, by a plain pattern (the reader the checks share took 8 s on one long record). A line's time is split between
    them, so an unnamed script on it counts too, and a quick git question gets none of a program's time (2026-12-25: `git config` in front of a
    long script stood on the list of slow steps with 302 s)."""
    if name in ('Agent', 'Task'): return [helper_kind(inp)]
    if name != 'Bash': return [name]
    out, scratch = [], False
    for c in re.split(r'\|\||&&|[;|\n]|\$\(', HEREDOC.sub(r' \3\n', re.sub(r'\$\([^()\s]+ [^()\s]+\)', '', str(inp.get('command') or '')))):  # $(cat FILE) names a folder
        c = LEAD.sub('', c); g, k = GIT.match(c), None
        if g: k = 'git ' + g.group(1)
        elif re.match(r'\s*sleep\s', c): k = 'sleep'
        elif RUNS.match(c):
            m = SCRIPT.search(c)
            if m and (m.group(1) or '').startswith('/tmp/') and not os.path.exists(os.path.join(HOOKS, m.group(2))): scratch = True  # a hook or test run in a copy of the repo keeps its name
            elif m: k = m.group(2) + (' ' + m.group(3) if m.group(3) else '')
            elif re.search(r'\bpython[\d.]*\s+-(?:c\b|\s|$)', c): scratch = True  # its text is on the line itself
        if k and k not in out: out.append(k)
    if scratch: out.append('scratch script')
    if any(k != 'sleep' and not k.startswith('git ') for k in out): out = [k for k in out if k not in ASKS]
    return out or ['other commands']


def secs(t):
    try: return dt.datetime.fromisoformat(str(t).replace('Z', '+00:00')).timestamp()
    except ValueError: return None


def day_of(t, known={}):
    n = int(t // 86400)   # days since 1970 (UTC), so that each day's name is made once; a long thread asks 290,000 times
    if n not in known: known[n] = (dt.date(1970, 1, 1) + dt.timedelta(days=n)).isoformat()
    return known[n]


def first_line(text):
    """The first line of a message's own words (a wake's tags and headers say nothing)."""
    m = re.search(r'<note>(.*?)(?:</note>|\Z)', text, re.S) or re.search(r'<message\b[^>]*>(.*?)(?:</message>|\Z)', text, re.S)
    body = re.sub(r'<[^>]*>', '\n', m.group(1) if m else text)
    return next((l.strip() for l in body.splitlines() if l.strip()), '')[:200]


def limits():
    """{(check, event): seconds} from checks.json: past its limit a check can no longer be running."""
    out = {}
    try: H = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'checks.json')))['hooks']
    except (OSError, ValueError, KeyError): return out
    for ev, groups in H.items():
        for g in groups:
            for h in g.get('hooks') or []:
                c = re.findall(r'[\w-]+\.py', str(h.get('command') or ''))
                if c and h.get('timeout'): out[(c[-1], ev)] = max(h['timeout'], out.get((c[-1], ev), 0))
    return out


def check_runs(path, calls, now):
    """[start, end, 'check NAME', killed, inside an agent, turn, event] for every check run that is over."""
    by_id = {c['id']: c for c in calls}
    starts, ends, L = {}, {}, limits()
    try: f = open(path, encoding='utf-8')
    except OSError: return []
    with f:
        for line in f:
            try: t, what, run, check, ev, turn, sub, uid = json.loads(line)
            except (ValueError, TypeError): continue
            if what == 'start': starts[run] = (t, check, ev, turn, sub, uid)
            else: ends[run] = t
    out = []
    for run, (t, check, ev, turn, sub, uid) in starts.items():
        end, killed = ends.get(run), False
        if end is None:  # over only once something shows it: another check's line shows nothing, they run side by side
            if ev in AFTER: marks = [c['start'] for c in calls if c['start'] > t]
            else: marks = [x for c in [by_id.get(uid)] if c for x in (c['start'], c['end']) if x > t]  # the call it stood before
            lim = L.get((check, ev))
            if lim and now >= t + lim: marks.append(t + lim)
            if not marks: continue
            end, killed = min(marks), True
        out.append([t, max(t, end), 'check ' + check, killed, sub, turn, ev])
    return out


def calls_of(transcript):
    """(calls of the thread itself, [(time, text) of what woke it]). Two readers of one summary share one reading of the file."""
    try: st = os.stat(transcript)
    except OSError: return [], []
    return _calls_of(transcript, st.st_size, st.st_mtime_ns)


@functools.lru_cache(maxsize=1)
def _calls_of(transcript, size, changed):
    use, calls, wakes, turn = {}, [], [], None
    try: f = open(transcript, encoding='utf-8')
    except OSError: return [], []
    n = 0
    with f:
        for line in f:
            try: e = json.loads(line)
            except ValueError: continue
            if e.get('isSidechain'): continue
            t, c = secs(e.get('timestamp')), (e.get('message') or {}).get('content')
            if t is None: continue
            if e.get('type') == 'user' and (isinstance(c, str) or not any(isinstance(x, dict) and x.get('type') == 'tool_result' for x in c or [])):
                s = c if isinstance(c, str) else text_of(c)
                wakes.append((t, s))
                if not e.get('promptId'): n += 1
                continue
            turn = e.get('promptId') or f'turn {n}'
            for x in c if isinstance(c, list) else []:
                if not isinstance(x, dict): continue
                if x.get('type') == 'tool_use': use[x.get('id')] = (t, x.get('name') or '?', x.get('input') or {}, turn)
                elif x.get('type') == 'tool_result' and x.get('tool_use_id') in use:
                    uid = x['tool_use_id']; s, name, inp, tn = use.pop(uid)
                    body = text_of(x.get('content')); refused = bool(x.get('is_error') and refusal_key(body))
                    m = name == 'Bash' and re.search(r'"backgroundOutputPath":\s*"([^"]+)"', body) or name == 'Bash' and re.search(r'Output is being written to: (\S+?)\.?(?:\s|$)', body)
                    calls.append(dict(id=uid, start=s, end=max(s, t), name=name, inp=inp, turn=tn, refused=refused, out=m.group(1) if m else None))
    calls.sort(key=lambda c: c['start'])
    return calls, wakes


def finished(path):
    """When a background run ended: its output file's last change, once the file says so. None while it runs."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2); f.seek(max(0, f.tell() - 80))
            return os.path.getmtime(path) if re.search(rb'\[exited with code -?\d+\]\s*$', f.read()) else None
    except OSError: return None


# The project chat keeps one prompt id over hours, so its waits for Kilian counted as thinking (2026-12-24: 63 h of three days' 114 h, up to 22 h a day).
IDLE = 600   # seconds in a row with nothing running that count as waiting, not thinking; source: in the thread that timed it (584 calls, 2026-12-24) no thinking between two calls reached 120 s


def timeline(transcript, times, now=None):
    """steps {day: {step: [runs, held-up s, elapsed s of the runs that were alone in their command, longest command s, its start, killed, runs alone]}}, turns {day: n}, gaps between turns.
    Every second inside a turn goes to what ran in it, divided equally when several ran at once, and to thinking when nothing did, for up to IDLE seconds in a row."""
    now = dt.datetime.now(dt.timezone.utc).timestamp() if now is None else now
    calls, wakes = calls_of(transcript)
    if not calls: return {}, {}, []
    S, spans, front, back = {}, [], [], []
    row = lambda t, k: S.setdefault(day_of(t), {}).setdefault(k, [0, 0.0, 0.0, 0.0, None, 0, 0])
    def ran(t, k, el, killed=False, alone=True):  # a chained command's time says nothing sure about one of its steps
        r = row(t, k); r[0] += 1; r[2] += el if alone else 0; r[5] += killed; r[6] += alone
        if el >= r[3]: r[3], r[4] = el, dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    checks = check_runs(times, calls, now)
    agents = [(c['start'], c['end']) for c in calls if c['name'] in ('Agent', 'Task')]
    prev = None
    for c in calls:  # the thread's turns: a new prompt, or a call that ended the turn before this one
        if prev is None or c['turn'] != prev['turn'] or prev['name'].endswith('__no_reply_needed') or (prev['inp'].get('last_message') is True and not prev['refused']):
            spans.append([c['start'], c['end'], c])
        spans[-1][1] = max(spans[-1][1], c['end']); prev = c
        if c['refused']: continue
        ks = steps_of(c['name'], c['inp'])
        if c['out']:
            end = finished(c['out'])
            if end is None: continue
            back.append((c['end'], end, ks))
        else: end = c['end']
        for k in ks: ran(c['start'], k, max(0, end - c['start']), alone=len(ks) == 1)
        front.append((c['start'], c['end'], ks))
    for t, end, k, killed, sub, turn, ev in checks:
        ran(t, k, end - t, killed)
        if sub or any(a <= t and end <= b for a, b in agents): continue  # inside the agent's run, not beside it
        i = max((i for i, s in enumerate(spans) if s[0] <= t), default=0)
        if ev not in AFTER and i + 1 < len(spans) and (turn == spans[i + 1][2]['turn'] != spans[i][2]['turn']): i += 1
        own = spans[i][2]['turn']
        if ev == 'SessionStart' or turn != own and not own.startswith('turn '): continue  # no call of this turn is known: idle time must not count as its thinking
        front.append((t, end, [k]))
        spans[i][0], spans[i][1] = min(spans[i][0], t), max(spans[i][1], end)
    for a, b in zip(spans, spans[1:]): a[1] = min(a[1], b[0])
    turns, gaps = {}, []
    for s in spans: d = day_of(s[0]); turns[d] = turns.get(d, 0) + 1
    marks = sorted({x for a, b, _ in front + back for x in (a, b)} | {x for s in spans for x in s[:2]})
    begin, finish = {}, {}
    for j, (a, b, ks) in enumerate(front + back):
        if b > a: begin.setdefault(a, []).append(j); finish.setdefault(b, []).append(j)
    allr, on, i = front + back, set(), 0
    for a, b in zip(marks, marks[1:]):
        on.difference_update(finish.get(a, ())); on.update(begin.get(a, ()))
        while i + 1 < len(spans) and spans[i + 1][0] <= a: i += 1
        inside = spans[i][0] <= a < spans[i][1]
        act = [j for j in on if (j < len(front)) == inside]
        for j in act:
            for k in allr[j][2]: row(allr[j][0], k)[1] += (b - a) / len(act) / len(allr[j][2])
        if inside and not act and b - a <= IDLE: row(a, THINK)[1] += b - a; row(a, THINK)[2] += b - a
    for s in spans:
        r = row(s[0], THINK); r[0] += 1; r[6] += 1
    for a, b in zip(spans, spans[1:]):  # a gap is only listed: the record can't tell a wait from an idle thread
        w = next((x for t, x in wakes if a[1] <= t <= b[1]), '')
        if not w or re.search(r'<message\b[^>]*trigger="true"[^>]*from="human"|<message\b[^>]*from="human"[^>]*trigger="true"', w): continue
        said = next((c for c in reversed(calls) if c['start'] < b[0] and not c['refused'] and re.search(r'__(?:message_\w+|post_message|send_message)$', c['name'])), None)
        gaps.append(dict(end=dt.datetime.fromtimestamp(b[0], dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), secs=round(b[0] - a[1]),
                         sent=first_line(str((said or {}).get('inp', {}).get('text') or (said or {}).get('inp', {}).get('message') or '')), woke=first_line(w)))
    for d in S.values():
        for r in d.values(): r[1], r[2], r[3] = round(r[1], 1), round(r[2], 1), round(r[3], 1)
    return S, turns, gaps


def unnamed(transcript):
    """[start, its steps, seconds, its description and command] of the thread's 20 longest runs that have no name of their own or are several steps on one line."""
    L = [(c['end'] - c['start'], c, ks) for c in calls_of(transcript)[0] if c['name'] == 'Bash' and not c['refused'] and c['end'] - c['start'] >= LONG
         for ks in [steps_of('Bash', c['inp'])] if len(ks) > 1 or ks[0] in LUMPS]
    return [[dt.datetime.fromtimestamp(c['start'], dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), ' + '.join(ks), round(n, 1),
             ' '.join(f"{c['inp'].get('description') or ''}: {c['inp'].get('command') or ''}".split())[:240]] for n, c, ks in sorted(L, key=lambda x: -x[0])[:20]]  # source: own choice, about one screen a thread


def helpers(transcript):
    """[start, 'agent TYPE JOB', seconds, the call's own description] of every helper the thread started and that ran."""
    return [[dt.datetime.fromtimestamp(c['start'], dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), helper_kind(c['inp']), round(c['end'] - c['start'], 1), ' '.join(str(c['inp'].get('description') or '').split())[:120]]
            for c in calls_of(transcript)[0] if c['name'] in ('Agent', 'Task') and not c['refused']]


def summarize(transcript, session_id):
    acc = {'session': session_id, 'title': None, 'thread': None, '_prompt': None, 'first': None, 'last': None, 'models': {},
           'main_calls': 0, 'max_context': 0, 'max_context_agents': 0, 'agents_started': 0, 'agent_transcripts': 0,
           'tools': {}, 'refusals': {}, 'big': [], 'mount_searches': 0, '_reads': {}, '_msg_ids': set()}
    scan(transcript, acc)
    base = os.path.splitext(transcript)[0]
    subs = sorted(set(glob.glob(os.path.join(base, 'subagents', '*.jsonl')) + glob.glob(os.path.join(base, '*', '*.jsonl'))))
    for p in subs:
        acc['agent_transcripts'] += 1
        scan(p, acc, agent=True)
    acc['big'] = sorted(acc['big'], key=lambda b: -b['chars'])[:12]
    acc['repeat_reads'] = {p: n for p, n in acc['_reads'].items() if n >= 3}
    if not acc['title']: acc['title'] = acc['_prompt']
    acc['remote_session'] = os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID')
    for k in ('_reads', '_msg_ids', '_prompt'): acc.pop(k)
    try:
        acc['steps'], acc['turns'], acc['gaps'] = timeline(transcript, os.path.join(OWN_LOG_DIR, re.sub(r'[^\w.-]', '_', str(session_id)) + '.times'))
        acc['helpers'], acc['unnamed'] = helpers(transcript), unnamed(transcript)
    except Exception as e: sys.stderr.write(f'usage_log steps: {e}\n')  # the token log stands without it
    return acc


def out_path(acc, root=ROOT):
    day = (acc.get('first') or '0000-00-00')[:10]
    return os.path.join(root, 'usage', 'sessions', day, f"{acc['session']}.json")


def write(d):
    """Write the session's summary from hook input d (its transcript_path: the transcript, or thread-guard's own log)."""
    if not os.path.exists(os.path.join(ROOT, 'valuation', 'RULES.md')): return
    tp, sid = d.get('transcript_path') or '', d.get('session_id') or ''
    if not tp or not sid or '/subagents/' in tp: return
    acc = summarize(tp, sid)
    if os.path.dirname(os.path.abspath(tp)) == os.path.abspath(OWN_LOG_DIR):
        # no transcript on disk (cloud threads, 12-08): hooks see calls and results but no token counts
        acc['source'] = 'thread-guard-log'
        acc['token_counts'] = 'not available: no session transcript on disk; calls, result sizes and refusals only'
        acc['main_calls'] = sum(s['calls'] for s in acc['tools'].values())
        if not acc['tools']: return
    elif not acc['models']: return
    p = out_path(acc)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w') as f: json.dump(acc, f, indent=1)
    os.replace(tmp, p)


def main():
    write(json.load(sys.stdin))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'usage_log error: {e}\n')

#!/usr/bin/env python3
"""Own choices are told to Kilian, in every session, the coordinator included (Kilian 2026-12-16).

Kilian 2026-12-16: "I want you to tell me specifics you implement of your own volition that I did NOT ask for in ALL parts of
the project"; "do not just put stuff in memory because you are liable to ignore it anyway"; "make sure this covers the
multiple previous instances of me finding out something you did that i didn't ask for without telling me".

1. PostToolUse Bash: after a commit through valuation/safe_commit.py / vgit.sh succeeds, the commit's "Own choices:" items
   (the project side refuses a commit without that section, routines/own_choices.py) are held for this session.
2. PreToolUse post_message / edit_message: while items are held, the session's next message to Kilian must carry an
   "On my own:" line naming them; the message that does clears them. No override.
3. PreToolUse message_thread / start_thread / create_thread (the coordinator's brief to a thread): when the brief attaches
   Kilian's messages and is about something he flagged (a mistake, a miss, a made-up number, a false alarm), it must ask for
   the general cause across all names / the whole class, not a one-name patch (Kilian 2026-12-15 "fix the whole class").
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_own_choices_check.py
"""
import json, os, re, subprocess, sys

PROJECT = '/mnt/project-files'
STATE_DIR = os.environ.get('THREAD_GUARD_STATE') or '/tmp/thread-guard-own-choices'
COMMIT = re.compile(r'(?:vgit\.sh\s+commit|safe_commit\.py)\b')
POSTS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message')
BRIEFS = re.compile(r'^mcp__hearthbot__(?:message_thread|start_thread|create_thread|new_thread|spawn_thread)$')
FLAGGED = re.compile(r"\b(?:mistakes?|wrong|missed|misses|error|bug|flagged|false alarms?|made[- ]up|didn't ask|did not ask|"
                     r"without telling|smuggl\w*|stale|outdated|broke|broken|incorrect|fix(?:es|ed)?)\b", re.I)
GENERAL = re.compile(r"\b(?:all (?:the )?names|every name|each name|whole class|all (?:mistakes|cases|errors) of (?:that|this) (?:type|kind)|"
                     r"general cause|design cause|root cause across|across (?:the project|all|every)|everywhere|project-wide|"
                     r"all sessions|every session|every (?:case|instance)|all (?:cases|instances)|"
                     # 12-17 false block: "Fix the class in the checks" asks for the whole class in other words
                     r"(?:fix|stop|cover|address|handle)\w*\s+(?:the|this|that|entire)\s+class\b|"
                     r"(?:the|this|that|entire) class (?:of (?:mistakes?|errors?|cases?|blocks?|problems?)|across|everywhere))", re.I)
ON_MY_OWN = re.compile(r'\bon my own\b', re.I)


def declared(msg):
    m = re.search(r'^\s*Own choices\s*:[ \t]*(.*)$', msg or '', re.M | re.I)
    if not m: return None
    first = m.group(1).strip()
    if re.fullmatch(r'(?:none|nothing)\.?', first, re.I): return []
    items = [first] if first else []
    for line in msg[m.end():].split('\n')[1:]:
        if not line.strip() or re.match(r'^[A-Z][\w-]*:\s', line): break
        items.append(line.strip().lstrip('-*• ').strip())
    return [x for x in items if x]


def _path(sid): return os.path.join(STATE_DIR, re.sub(r'[^\w.-]', '_', sid or 'unknown') + '.json')


def held(sid):
    try: return json.load(open(_path(sid)))
    except Exception: return []


def hold(sid, items):
    os.makedirs(STATE_DIR, exist_ok=True)
    json.dump(items, open(_path(sid), 'w'))


def commit_message(out, read=None):
    m = re.search(r'"sha"\s*:\s*"([0-9a-f]{7,40})"', out or '')
    if not m or '"ok": true' not in (out or ''): return None
    if read: return read(m.group(1))
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', PROJECT, 'log', '-1', '--format=%B', m.group(1)], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def post(tool, inp, out, sid, read=None):
    if tool != 'Bash' or not COMMIT.search(str(inp.get('command') or '')): return
    msg = commit_message(out if isinstance(out, str) else json.dumps(out), read)
    items = declared(msg) if msg else None
    if items: hold(sid, held(sid) + items)


def _stop_order(text):
    # a stop or withdraw order is never held up (RULES 41; stop_order.py)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import stop_order
    return stop_order.is_stop_order(text)


def pre(tool, inp, sid):
    if tool in POSTS:
        items = held(sid)
        if not items: return None
        text = str(inp.get('text') or '')
        if ON_MY_OWN.search(text):
            hold(sid, []); return None
        return ('OWN CHOICES (RULES 61): your commit listed method or judgment choices that neither Kilian nor a source settled, '
                'including any made inside work he asked for. Name them in this message on a line starting '
                '"On my own:" in plain English: ' + '; '.join(items[:10]) + '. No override.')
    if BRIEFS.match(tool):
        text = str(inp.get('text') or inp.get('message') or inp.get('prompt') or '')
        if inp.get('context_message_ids') and FLAGGED.search(text) and not GENERAL.search(text) and not _stop_order(text):
            return ('FIX THE WHOLE CLASS (Kilian 2026-12-15, and 12-16 "why do i need to repeat myself"): this brief passes on '
                    'something Kilian flagged. Ask the thread for the general cause across all names / the whole class of '
                    'mistake and a fix that stops every case of it, not a patch on the one he saw. Say that in the brief. No override.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    tool, inp, sid = d.get('tool_name') or '', d.get('tool_input') or {}, d.get('session_id') or ''
    if d.get('hook_event_name') == 'PostToolUse':
        post(tool, inp, d.get('tool_response'), sid); return
    r = pre(tool, inp, sid)
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'own_choices_check error: {e}\n')

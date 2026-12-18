#!/usr/bin/env python3
"""Replay real project traffic through the thread-guard checks and count what they refuse (Kilian 2026-12-17: "avoid false
positives as much as false negatives, hitting blocks unnecessarily slows down work for no reason").

Traffic: every post, card, checklist, hand-off, relay, scheduled task, shell command and PR description in session logs (thread-guard's
stand-in logs under /tmp/thread-guard-log, or any transcript .jsonl) and in JSON files of server answers (read_thread /
read_project_chat output saved to a file: each agent-authored message body is replayed as a post).
For each item, every check that applies to it runs with the session's log as its transcript (so a refusal that depended on
earlier calls is judged the same way). An item that went out at the time (no refusal) but is refused now is listed as
NEWLY REFUSED: each one is either a wrongful refusal to fix, or a real problem the new check is meant to catch.

    python3 replay.py [LOG_OR_JSON ...]          # default: every /tmp/thread-guard-log/*.jsonl
    python3 replay.py --json out.json ...        # also write the items and verdicts
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_replay.py
"""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

POSTS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision',
         'mcp__hearthbot__update_progress_checklist', 'mcp__hearthbot__rename_thread', 'mcp__hearthbot__post_widget')
HANDOFFS = ('mcp__hearthbot__message_coordinator', 'mcp__hearthbot__message_thread', 'mcp__claude-code-remote__send_message',
            'mcp__hearthbot__start_thread', 'mcp__claude-code-remote__create_trigger', 'mcp__claude-code-remote__update_trigger',
            'mcp__claude-code-remote__send_later', 'mcp__claude-code-remote__fire_trigger')


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            for l in f:
                try: yield json.loads(l)
                except ValueError: pass
    except OSError: return


def items_from_log(path):
    """[(tool, input, went_out, n)] for checked tools in one session log; went_out: the call ran (no refusal at the time);
    n: lines of the log before the call, so checks that read the session's history see only what came before it."""
    uses, results = [], {}
    for n, d in enumerate(_lines(path)):
        for b in (d.get('message') or {}).get('content') or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and (b.get('name') in POSTS + HANDOFFS or b.get('name') == 'Bash'): uses.append((b, n))
            elif b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
    out = []
    for u, n in uses:
        r = results.get(u.get('id'))
        out.append((u.get('name'), u.get('input') or {}, bool(r) and not r.get('is_error'), n))
    return out


def _prefix(path, n, cache={}):
    """A copy of the log's first n lines (the history as it stood at the call), in a scratch folder."""
    import tempfile
    d = cache.setdefault('dir', tempfile.mkdtemp(prefix='replay-'))
    out = os.path.join(d, f'{abs(hash(path))}-{n}.jsonl')
    sub = path[:-len('.jsonl')] + '/subagents'
    if os.path.isdir(sub) and not os.path.exists(out[:-len('.jsonl')]):   # checks that read reviewers find them beside the copy
        os.makedirs(out[:-len('.jsonl')]); os.symlink(sub, out[:-len('.jsonl')] + '/subagents')
    if not os.path.exists(out):
        with open(path, encoding='utf-8') as f, open(out, 'w', encoding='utf-8') as g:
            for i, l in enumerate(f):
                if i >= n: break
                g.write(l)
    return out


def as_call(body):
    """(tool, input) a stored thread message stands for: plain text is a post; a status is a checklist; a sent or received
    message between sessions is a hand-off (with the attached ids); a decision is a card; other activity is skipped."""
    try: j = json.loads(body)
    except ValueError: return ('mcp__hearthbot__post_message', {'text': body})
    if not isinstance(j, dict): return None
    k, tool = j.get('kind'), j.get('tool')
    if k == 'status': return ('mcp__hearthbot__update_progress_checklist', {'text': j.get('text') or ''})
    if k == 'activity' and tool == 'send_message' and j.get('content'):
        ids = {'context_message_ids': j['relay_message_ids']} if j.get('relay_message_ids') else {}
        if j.get('direction') == 'sent' and j.get('target_surface'): return ('mcp__hearthbot__message_coordinator', dict(text=j['content'], **ids))
        return ('mcp__hearthbot__message_thread', dict(text=j['content'], **ids))
    if k == 'activity' and tool == 'ask_decision' and isinstance(j.get('decision'), dict):
        d = j['decision']; return ('mcp__hearthbot__request_decision', {'question': d.get('question'), 'options': d.get('options')})
    return None


def items_from_answers(path):
    """Agent-written messages in a saved server answer, replayed as posts that went out."""
    try: raw = open(path, encoding='utf-8').read()
    except OSError: return []
    import kilian_log
    out = []
    dec, i = json.JSONDecoder(), 0
    while True:
        i = raw.find('{"', i)
        if i < 0: break
        try: obj, i = dec.raw_decode(raw, i)
        except ValueError:
            i += 2; continue
        for m in obj.get('messages') if isinstance(obj, dict) and isinstance(obj.get('messages'), list) else []:
            if isinstance(m, dict) and m.get('author') == 'agent' and isinstance(m.get('body'), str):
                it = as_call(m['body'])
                if it: out.append(it + (True, None))
    return out


# Checks the replay runs on server answers (messages read back from the server, with no session record around them). A
# check outside these and the modules they use cannot judge server traffic, so changing it needs none (12-17: a figure
# check change made the merge check read every thread since Dec 9 although the figure check never judges those messages).
SERVER_JUDGED = ('wording_check', 'weak_spot_check', 'rule_check', 'kilian_log', 'check_change_gate', 'relay_choices_check',
                 'found_work_check', 'class_check', 'replay', 'server_traffic', 'replay_verdicts', 'run')


def verdicts(tool, inp, path, context=True):
    """{check: refusal text} for every check that refuses this item now. context: the record holds the session's own history
    before the item (a check that judges against that history, like the figure check, runs only then)."""
    out = {}
    if context and path:
        try:
            import figure_check as FC
            if tool in FC.MSG:
                r = FC.check(tool, inp, path)
                if r: out['figure'] = r
        except Exception as e: out['figure-error'] = str(e)
    try:
        import wording_check as W
        if tool in POSTS:
            import itertools
            text = '\n'.join(W.strings(inp)) if hasattr(W, 'strings') else json.dumps(inp)
            P = W.problems(text, tool, path=path)
            if P: out['wording'] = P
    except Exception as e: out['wording-error'] = str(e)
    try:
        import weak_spot_check as S
        r = S.check(tool, inp, path)
        if r: out['weak-spot'] = r
    except Exception as e: out['weak-spot-error'] = str(e)
    if tool == 'Bash':
        for name, fn in (('rule', lambda: __import__('rule_check').check(tool, inp)),
                         ('kilian-log', lambda: __import__('kilian_log').guard(tool, inp)),
                         ('check-change', lambda: __import__('check_change_gate').commit_problem(str(inp.get('command') or '')))):
            try:
                r = fn()
                if r: out[name] = r
            except Exception as e: out[name + '-error'] = str(e)
    try:
        import relay_choices_check as RC
        r = RC.check(tool, inp, path)
        if r: out['relay-choices'] = r
    except Exception as e: out['relay-choices-error'] = str(e)
    try:
        import found_work_check as F
        if tool in HANDOFFS or F.STARTS.match(tool) or F.SCHEDULES.match(tool):
            r = F.check(tool, inp, F.VAL, path)
            if r: out['found-work'] = r
    except Exception as e: out['found-work-error'] = str(e)
    try:
        import class_check as CC   # RULES 64: fix hand-offs and merges are scoped to the whole class
        import found_work_check as F
        if tool in HANDOFFS or F.STARTS.match(tool) or F.SCHEDULES.match(tool) or tool == 'Bash' or CC.MEMORY.match(tool):
            r = CC.check(tool, inp, path)
            if r: out['class'] = r
    except Exception as e: out['class-error'] = str(e)
    return out


def when(s):
    """A record's ISO time as a UTC datetime (None if it has none or it does not parse); compared as times, never as text."""
    import datetime as dt
    try:
        t = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    except ValueError: return None


def _times(path):
    """{line number: time} for a session record."""
    return {n: when(d.get('timestamp')) for n, d in enumerate(_lines(path)) if d.get('timestamp')}


def replay(paths, since=None):
    """Replay every checked item; with since, only items of session records made at or after that exact time (the merge
    gate's window, coordinator 12-17: no rounding to the day). An item whose record line has no time is kept."""
    rows = []
    cut = when(since) if since else None
    # Kilian's messages in the server answers replayed are known to the checks, as they were live (12-17 replay). Only in
    # the merge gate's run, whose record folder is its own scratch folder: never into a session's real record.
    gate_dir = os.environ.get('THREAD_GUARD_LOG_DIR', '')
    if os.environ.get('THREAD_GUARD_GATE') == '1' and os.path.basename(os.path.dirname(os.path.abspath(gate_dir))).startswith('gate-'):
        try:
            import kilian_log
            for p in paths:
                if not p.endswith('.jsonl'): kilian_log.record(open(p, encoding='utf-8').read())
        except Exception: pass
    for p in paths:
        its = items_from_log(p) if p.endswith('.jsonl') else items_from_answers(p)
        ts = _times(p) if cut and p.endswith('.jsonl') else {}
        for tool, inp, went, n in its:
            if cut and ts.get(n) and ts[n] < cut: continue
            v = verdicts(tool, inp, _prefix(p, n) if n is not None else None, context='/refusals/' not in p.replace(os.sep, '/'))
            rows.append(dict(src=os.path.basename(p), tool=tool, went_out=went, refused=sorted(v), why=v,
                             text=json.dumps(inp)[:300], input=inp))
    return rows


def main(a):
    js = a[a.index('--json') + 1] if '--json' in a else None
    since = a[a.index('--since') + 1] if '--since' in a else None
    paths = [x for x in a if x not in ('--json', js, '--since', since)] or sorted(glob.glob('/tmp/thread-guard-log/*.jsonl'))
    rows = replay(paths, since)
    new = [r for r in rows if r['went_out'] and r['refused']]
    held = [r for r in rows if not r['went_out']]
    print(f'Replay: {len(rows)} items replayed; {sum(1 for r in rows if r["went_out"])} went out at the time; {len(new)} of those refused now')
    print(f'{len(held)} were refused or failed at the time; {sum(1 for r in held if not r["refused"])} of those pass now')
    for r in new:
        print(f'- [{",".join(r["refused"])}] {r["tool"].split("__")[-1]}: {r["text"][:200]}')
        for k, v in r['why'].items(): print(f'    {k}: {str(v)[:300]}')
    if js: json.dump(rows, open(js, 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1:])

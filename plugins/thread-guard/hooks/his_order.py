#!/usr/bin/env python3
"""Kilian's order beats a rule Claude wrote (Kilian 2026-12-24, told "I put rules I wrote ahead of what you say. You said no review, but a
rule of mine demanded one": "DON'T FUCKING DO THAT BECAUSE CLEARLY YOU CANNOT BE TRUSTED TO FAITHFULLY REPRESENT MY WORDS", and
"THIS HAS TO BE HARD I LITERALLY CANNOT TOLERATE THIS FUCKING NONSENSE").

run.py asks here before any check refuses a call, so a check written later is covered too.
  his_order.py pass KEY MESSAGE_ID "HIS WORDS"
lets that one call through every check not in HIS. The words must stand in his own part of the message, as the server returned it to this
session (kilian_log's record); they are looked up again when the call comes. A Claude's account of what he said opens nothing.
What code cannot tell: whether the words order this step. That is why HIS stays shut, and every use is kept with his whole message.
Tests: python3 plugins/thread-guard/hooks/test_his_order.py
"""
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import hashlib, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)

# Never opened by a quoted order: his own rules, whether a figure or quote is true, and what cannot be undone.
HIS = {
    'data_delete_check.py',      # "don't delete data ever unless it's in scope"
    'forecaster_check.py',       # the forecasts that are being measured
    'stop_check.py',             # his stop order; a new message of his releases it there
    'git_commit_check.py',       # would take other threads' files along; the same commit goes through safe_commit
    'trace_check_guard.py',      # a thread writing its own checker's verdict
    'figure_check.py', 'target_label_check.py', 'book_check.py', 'audit_gate.py', 'his_words_check.py', 'kilian_log.py',   # what he is told is true
    'promise_check.py', 'react_check.py', 'thread_guard.py', 'answer_first.py', 'card_check.py', 'rec_guard.py', 'card_pair.py', 'wording_check.py',   # how he wants to be answered
}
REPLIES = ('mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__ask_decision', 'mcp__hearthbot__post_widget')   # these have a way out of their own (way_out.py)
ASIDE = ('description', 'timeout', 'run_in_background')   # say nothing about what the call does


def log_path(): return os.path.join(os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log'), 'his_orders.jsonl')


def key(ev):
    inp = {k: v for k, v in (ev.get('tool_input') or {}).items() if k not in ASIDE}
    return hashlib.sha256(json.dumps([ev.get('tool_name'), inp], sort_keys=True).encode()).hexdigest()[:12]


def holds(message_id, words):
    """His whole message, when its own words (not a line he quotes back) hold these; else None."""
    import kilian_log
    import his_words_check as H
    body = (kilian_log.load().get(message_id) or {}).get('body') or ''
    w = kilian_log.norm(words)
    return body if w and H.holds(w, H.own_words(body)) else None


def shut(ev, check): return check in HIS or ev.get('tool_name') in REPLIES or ev.get('hook_event_name') != 'PreToolUse'


def passes(ev, check):
    """The note that goes with a call his order lets through, or None."""
    if shut(ev, check): return None
    try:
        with open(log_path(), encoding='utf-8') as f: rows = [json.loads(l) for l in f if l.strip()]
    except (OSError, ValueError): return None
    k = key(ev)
    for r in reversed(rows):
        if r.get('key') == k and holds(r['message'], r['words']) is not None:
            return f'thread-guard: {check} refused this call and Kilian\'s order lets it through ("{r["words"]}", {r["message"]}).'
    return None


def way(ev, check):
    if shut(ev, check): return ''
    import session_log
    return (f'\nHIS ORDER WINS: if a message of Kilian\'s orders this very step, don\'t ask him again. Read it with read_messages_by_id, run '
            f'`python3 {session_log.stable("his_order.py")} pass {key(ev)} MESSAGE_ID "his exact words that order it"`, then send this call again unchanged.')


def main(argv):
    if argv[:1] != ['pass'] or len(argv) != 4:
        print('usage: his_order.py pass KEY MESSAGE_ID "his exact words that order the step"'); return 2
    _, k, mid, words = argv
    body = holds(mid, words)
    if body is None:
        print('NOT PASSED: no message of his with this id, read from the server in this session, holds these words. Read it with '
              'mcp__hearthbot__read_messages_by_id and copy his words exactly.'); return 1
    row = dict(key=k, message=mid, words=words, body=body, at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
    os.makedirs(os.path.dirname(log_path()), exist_ok=True)
    with open(log_path(), 'a', encoding='utf-8') as f: f.write(json.dumps(row) + '\n')
    try:   # kept for every thread to see; the pass does not depend on it
        import override_log, session_log
        folder = os.path.join(session_log.SHARED, 'his_orders'); os.makedirs(folder, exist_ok=True)
        override_log.append(os.path.join(folder, 'used.jsonl'), row)
    except Exception as e: sys.stderr.write(f'his_order: use not kept in the shared folder: {e}\n')
    print(f'PASSED. Send the refused call again, unchanged. His whole message, to be done as he wrote it, every part and condition of it:\n{body.strip()}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

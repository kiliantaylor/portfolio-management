#!/usr/bin/env python3
"""Runs one thread-guard check: `python3 run.py CHECK.py` (every hooks.json entry but session_log.py goes through this).

Cloud threads have no transcript on disk (2026-12-08, see session_log.py). For each hook call this wrapper:
  1. lets the wake-log command (`session_log.py wake <<'WAKE_END' ...`, nothing else in the command) through without
     running the check, so pasted wake text can never trip a content check; when more commands follow the wake heredoc,
     the check judges only those commands;
  2. when transcript_path is missing or empty, points it at session_log's stand-in transcript for this session (or the
     subagent's own log), so the check reads the same line format it always did;
  3. runs the check in this process (same stdin, argv, exit code) and copies its output;
  4. logs a PreToolUse deny into the session log as an is_error result, as the transcript would hold it, so checks that
     count refusals (open_cards_stop, wording allowances) and the token log (usage_log) still see them.
A failure in steps 1, 2 or 4 never changes what the check decides.
Tests: python3 plugins/thread-guard/hooks/test_session_log.py
"""
import contextlib, io, json, os, runpy, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    script = sys.argv[1] if len(sys.argv) > 1 else ''
    path = os.path.join(HERE, os.path.basename(script))
    raw = sys.stdin.read()
    ev, sl = None, None
    try:
        ev = json.loads(raw)
        sys.path.insert(0, HERE)
        import session_log as sl
        lead = sl.wake_lead(str(ev.get('tool_name') or ''), ev.get('tool_input') or {})
        if lead is not None:
            if not lead[1]: return 0
            # wake log + more commands: the checks judge only the commands after the pasted wake (12-17 false blocks)
            ev['tool_input'] = dict(ev['tool_input'], command=lead[1])
            raw = json.dumps(ev)
        if not sl.has_transcript(ev):
            ev['transcript_path'] = sl.transcript(ev)
            raw = json.dumps(ev)
    except Exception as e:
        sys.stderr.write(f'thread-guard run.py: {e}\n')
    out, code = io.StringIO(), 0
    sys.argv = [path]
    sys.stdin = io.StringIO(raw)
    try:
        with contextlib.redirect_stdout(out):
            runpy.run_path(path, run_name='__main__')
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if not isinstance(e.code, (int, type(None))): sys.stderr.write(str(e.code) + '\n')
    text = out.getvalue()
    sys.stdout.write(text)
    sys.stdout.flush()
    try:
        if ev is not None and sl is not None and ev.get('hook_event_name') == 'PreToolUse' and 'deny' in text:
            for line in text.splitlines():
                try: d = json.loads(line)
                except ValueError: continue
                h = d.get('hookSpecificOutput') or {}
                if h.get('permissionDecision') == 'deny' and str(ev.get('transcript_path', '')).startswith(sl.LOG_DIR):
                    sl.record_refusal(ev, os.path.basename(path), str(h.get('permissionDecisionReason') or ''))
    except Exception as e:
        sys.stderr.write(f'thread-guard run.py log: {e}\n')
    return code


if __name__ == '__main__':
    sys.exit(main())

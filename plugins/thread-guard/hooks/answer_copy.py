#!/usr/bin/env python3
"""Run by the ANSWERER, an agent that waits beside a running helper and answers Kilian while the helper works on (RULES 57;
Kilian 2026-12-24, told that a running helper stops when he writes: "THATS DUCKING STUPID FIGURE IT OUT!!!!").

    answer_copy.py wait            sleeps until he writes, the helpers are done, or WAIT_S is over; prints which, and what to do
    answer_copy.py stop "WHY"      his message ends the helpers' work: they hand back at their next step

helper_watch.py finds his message (each helper looks every 15 seconds), knows an answerer by its wait command, and keeps it to answering.
Tests: python3 plugins/thread-guard/hooks/test_answer_copy.py
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import helper_watch as H

WAIT_S = 270   # under the 5 minutes a prompt cache lives: after a longer sleep what it has read is paid for again at full price

FOUND = '''KILIAN WROTE at {at} (message {id}):
"{body}"
Do this now:
1. In ONE batch: mcp__hearthbot__read_thread with limit 12 (in the project chat: mcp__hearthbot__read_project_chat, cursor "newest_first:"), for his exact words, anything else he sent and the post he is answering; and Grep for the subject in the thread's record of every step so far, {log} (JSON lines; at most 20 lines, cut to 600 characters each). Look up what else the answer needs, no more.
2. If he orders the work a running helper does to stop, or what he wants makes that work useless: python3 {me} stop "WHY". A question, a complaint or an addition stops nothing.
3. Answer him with mcp__hearthbot__post_message (update_type progress), always in words, in the thread's voice ("I"): one to three plain sentences, his question answered first. Say only what you saw a source for just now; what you could not find, name plainly as still being checked. No file names, ids or jargon, no excuses, and no promise of something nothing running does.
4. In one batch: read_thread with limit 3 (a newer message of his is answered the same way), and python3 {me} wait (timeout 300000).'''


def wait(ev, seconds=WAIT_S, step=1):
    end = time.time() + seconds
    while True:
        w = H.open_mark(ev)
        if w and not w.get('stop'): return FOUND.format(at=w['at'], id=w['id'], body=w['body'][:4000], log=H.SL.main_log(ev), me=os.path.abspath(__file__))
        if not H.helpers_left(ev, time.time()):
            return ('HELPERS DONE. Hand back now: one line for each message of his you answered, and whatever he asked for that the thread still '
                    'has to do, in his words. If nothing came, say only "Nothing came."')
        if time.time() >= end: return f'NOTHING YET. Run the same command again: python3 {os.path.abspath(__file__)} wait (timeout 300000)'
        time.sleep(step)


def main(a):
    ev = {}   # the session is the one in the environment, as in session_log.py
    if a == ['wait']: print(wait(ev)); return 0
    if len(a) == 2 and a[0] == 'stop' and a[1].strip():
        w = H.load(H.newest_path(ev))
        if not w: print('NOT STOPPED: no message of his was found while a helper ran.'); return 1
        H.save(H.stop_path(ev), dict(w, stopped=time.time(), why=a[1].strip()))
        print('The running helpers hand back at their next step. Tell him so in your answer.'); return 0
    print('usage: answer_copy.py wait | answer_copy.py stop "WHY"'); return 2


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))

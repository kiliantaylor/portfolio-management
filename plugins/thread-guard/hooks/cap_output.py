#!/usr/bin/env python3
"""Output cap for Bash calls (token_check.py wraps every foreground Bash command so its output runs through this).

`python3 cap_output.py FULL_PATH` reads the command's output on stdin and writes it to FULL_PATH in full. To stdout it
streams the first HEAD characters as they arrive; at the end it prints the rest when the total is at most CAP, else a cut
line naming FULL_PATH and the last TAIL characters. It always reads to the end, so the command never gets SIGPIPE and a
script that changes state is never killed half way. Kilian 2026-12-14 ("clearly it's not working"): the token log found
90 Bash results over 20k chars in 7 days, each carried through every later call of its session.
Tests: python3 plugins/thread-guard/hooks/test_token_check.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass  # a copy of this one file alone (tests)

CAP = int(os.environ.get('THREAD_GUARD_BASH_CAP', '12000'))
HEAD = int(CAP * 2 / 3)
TAIL = CAP - HEAD


def main(path):
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    shown, total = 0, 0
    try: full = open(path, 'wb')
    except OSError: full = None
    while True:
        b = inp.read1(65536) if hasattr(inp, 'read1') else inp.read(65536)
        if not b: break
        total += len(b)
        if full: full.write(b)
        if shown < HEAD:
            part = b[:HEAD - shown]
            out.write(part); out.flush()
            shown += len(part)
    if full: full.close()
    if full is None:
        if total > HEAD: out.write(f'\n[thread-guard: {total - HEAD:,} of {total:,} bytes cut to save tokens]\n'.encode())
        return
    if total <= HEAD:
        os.unlink(path)
        return
    with open(path, 'rb') as f:
        if total <= CAP:
            f.seek(HEAD); out.write(f.read())
            out.flush(); os.unlink(path)
            return
        f.seek(total - TAIL); tail = f.read()
    cut = total - HEAD - TAIL
    out.write((f'\n[thread-guard: {cut:,} of {total:,} bytes cut to save tokens; full output in {path} '
               f"(grep -n or sed -n 'A,Bp' it)]\n").encode())
    out.write(tail); out.flush()


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.devnull)

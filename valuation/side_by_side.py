"""Run a test's independent cases side by side, each in its own forked copy of this process: no new Python start, and nothing one case
changes (a module's settings, stderr, the working folder) reaches another. Every case runs; the test fails if any of them does."""
import os, sys, traceback


def run(cases, at_once=None):
    """cases: [(name, function)]. Prints what each case prints. Exits 1, with each failed case's traceback, if any failed."""
    at_once = at_once or (os.cpu_count() or 1)
    left, live, bad = list(cases), {}, []
    if not left: raise ValueError('no cases to run')
    sys.stdout.flush(); sys.stderr.flush()
    while left or live:
        while left and len(live) < at_once:
            name, fn = left.pop(0); pid = os.fork()
            if not pid:
                code = 1
                try: fn(); code = 0
                except SystemExit as e: code = 0 if e.code in (None, 0) else 1; code and print(f'{name}: exit {e.code}', file=sys.stderr)
                except BaseException: print(f'FAILED {name}\n{traceback.format_exc()}', file=sys.stderr)
                finally:
                    try: sys.stdout.flush(); sys.stderr.flush()
                    finally: os._exit(code)
            live[pid] = name
        pid, status = os.wait(); name = live.pop(pid, None)
        if name and status: bad.append(name)
    if bad: print(f"{len(bad)} of {len(cases)} cases failed: {', '.join(bad)}", file=sys.stderr); sys.exit(1)

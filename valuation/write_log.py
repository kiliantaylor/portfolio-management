"""Exact record of every file a run writes, in its own process and in every Python process it starts.

Why (Kilian 2026-12-17, "there has to be a better way to do this"): the nightly save judged which data files the nightly had
written by their change time after the run started, with a two-second margin. That is a guess. Now the nightly records each
file it writes as it writes it, and the save takes exactly that list.

How: start(log) installs a Python audit hook (sys.addaudithook) that appends to `log` the real path of every file opened for
writing (the 'open' event with a write flag: open(), os.open, io, openpyxl, json dumps) and every rename/replace target
('os.rename' event: os.rename, os.replace, atomic writes). It also puts write_log_site/ on PYTHONPATH and the log path in
PM_WRITE_LOG, so every child Python process (and theirs) loads write_log_site/usercustomize.py and records into the same log.
A non-Python child that writes data files would not be recorded; the nightly writes its data files only from Python.
  read(log) -> set of real paths written.   Tests: python3 valuation/test_write_log.py
Since 2026-12-28 the files of the project that are only read go into a second list, <log>.reads: the next run reads them ahead (read_ahead.py)."""
import os, sys, threading

ENV = 'PM_WRITE_LOG'
SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'write_log_site')
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
READS = '.reads'  # the second list's name is the first one's with this at its end
ROOTS = ('/mnt/project-files/', os.path.realpath('/mnt/project-files') + '/')
_seen = set()
_read_here = set()  # names already looked at for the second list
_busy = threading.local()  # per thread: one flag for the process skipped other threads' writes (2026-12-21: 5 results missed)


def _record(path, log):
    try: p = os.path.realpath(os.fsdecode(path))
    except (TypeError, ValueError): return
    if (p, log) in _seen or p == log: return
    _seen.add((p, log))
    fd = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)  # one write per line: lines from many processes don't interleave
    try: os.write(fd, (p + '\n').encode())
    finally: os.close(fd)


def install(log=None):
    """Record this process's writes into log (default: $PM_WRITE_LOG). Does nothing without a log."""
    log = log or os.environ.get(ENV)
    if not log: return False
    log = os.path.realpath(log)

    def hook(ev, args):
        if getattr(_busy, 'on', False) or ev not in ('open', 'os.rename'): return
        _busy.on = True
        try:
            if ev == 'open':
                path, flags = args[0], args[2]
                if path is not None and not isinstance(path, int) and isinstance(flags, int) and flags & WRITE_FLAGS:
                    _record(path, log)
                elif isinstance(path, str) and (path.startswith(ROOTS) or path[:1] != '/') and path not in _read_here:
                    _read_here.add(path); q = os.path.abspath(path)
                    if q.startswith(ROOTS): _record(q, log + READS)
            else:
                _record(args[1], log)
        except Exception: pass  # never break the run's own write
        finally: _busy.on = False
    sys.addaudithook(hook)
    return True


def start(log):
    """Record writes of this process and every Python process it starts from now on into log."""
    log = os.path.realpath(log)
    open(log, 'a').close()
    os.environ[ENV] = log
    os.environ['PYTHONPATH'] = SITE + (os.pathsep + os.environ['PYTHONPATH'] if os.environ.get('PYTHONPATH') else '')
    install(log)
    return log


def read(log):
    try:
        with open(log, encoding='utf-8') as f: return {ln.rstrip('\n') for ln in f if ln.strip()}
    except OSError: return None

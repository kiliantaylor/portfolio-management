#!/usr/bin/env python3
"""Imported by every hooks script a session runs from a command line, before it reads sys.argv.

The commands sessions are told to run name the script through a synced-folder glob
(python3 /root/.claude/plugins/synced/*/thread-guard*/hooks/NAME.py ...). When two plugin copies are synced (thread-guard
and thread-guard~g2), the glob runs the first copy with the second copy's path as its first argument. A script that read
that path as its subcommand fell through to its hook mode and waited on stdin forever (12-21: the audit brief command hung),
or printed its help and failed (12-18: the wording override). This drops those leading paths, for whatever script runs.
Tests: python3 test_glob_args.py
"""
import os, sys

_me = os.path.basename(sys.argv[0]) if sys.argv and sys.argv[0] else ''
if _me.endswith('.py'):
    while len(sys.argv) > 1 and os.path.basename(str(sys.argv[1])) == _me:
        del sys.argv[1]

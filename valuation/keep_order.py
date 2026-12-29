"""Keep the committed key order when a script rewrites a saved JSON file (RULES 58, format-preserving edits).

Why (2026-12-21): the pre-print log pops an entry's whisper keys and puts them back, which moves them to the end of the entry. The
commit check compares key order with HEAD, so one reordered entry (AVGO Jan 2027) refused the whole night's data save.

like(old, new): new with every dict's shared keys in old's order, then the keys old lacks in new's order. Lists pair rows the way
format_check pairs them. No value changes: it raises if the result is not equal to new.
committed(path): HEAD's copy of path, else the file on disk (not in git), else None. HEAD is what counts: a key dropped one night
and back another matches the disk order and still differs from HEAD.
Tests: python3 valuation/test_keep_order.py"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import format_check


def _like(old, new):
    if isinstance(old, dict) and isinstance(new, dict):
        return {k: _like(old[k], new[k]) if k in old else new[k] for k in [k for k in old if k in new] + [k for k in new if k not in old]}
    if isinstance(old, list) and isinstance(new, list):
        out = list(new)
        for i, j in format_check._pairs(old, new): out[j] = _like(old[i], new[j])
        return out
    return new


def like(old, new):
    out = _like(old, new)
    if out != new: raise RuntimeError('keep_order.like changed a value')
    return out


def committed(path):
    b = format_check.head_bytes(path) if os.path.realpath(path).startswith(os.path.realpath(format_check.ROOT) + os.sep) else None
    try:
        if b is None:
            with open(path, 'rb') as f: b = f.read()
        return json.loads(b)
    except (OSError, ValueError): return None


def ordered(path, new):
    """new, as plain JSON data, in the key order of path's committed copy; new itself when there is none."""
    old = committed(path)
    return new if old is None else like(old, json.loads(json.dumps(new, default=str)))

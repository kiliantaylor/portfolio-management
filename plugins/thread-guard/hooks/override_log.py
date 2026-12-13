"""Appends a row to valuation/data/rule_overrides.jsonl (or another shared log) through valuation/shared_log.py (a shard file of its own
that readers merge), so a writer in another container never splits or drops the row
(2026-12-10: plain appends on the shared mount broke rows in two valuation/data logs). Falls back to a plain append only when
the live valuation folder is not mounted (tests, local runs)."""
import json, os, sys

LIVE = os.environ.get('LOCKED_APPEND_DIR', '/mnt/project-files/valuation')


def append(path, row):
    try:
        if LIVE not in sys.path: sys.path.insert(0, LIVE)
        from shared_log import append_jsonl
    except ImportError:
        with open(path, 'a') as f: f.write(json.dumps(row) + '\n')
        return
    append_jsonl(path, row)

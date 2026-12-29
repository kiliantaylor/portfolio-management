"""Inputs worked out from the set's own lines (interest on the cash roll, a loss that follows another segment's revenue) carry their
formula in the set and are re-worked by code whenever the set changes, never by hand (derived_lines.sync, 2026-12-22). Then the
growth factor inside the exit multiple, which reads the profit path they end in, on every name (exit_growth.sync, 2026-12-22).
The first of these, NVIDIA's cash conversion (2026-12-10), was dropped on Kilian's decision of 2026-12-20; git keeps its script.

Runs:
  - pregate_self.before (every gate round), after rule drivers are installed;
  - scoped_finish.run (name_update.py fix), right after the fix's build, so a fix that moves revenue carries the derived text.
A step's error is printed, never silent; the set is left as it was then.

    python3 derived_sync.py show D SYM     what would change (no write)
    python3 derived_sync.py sync D SYM     write it
Tests: test_derived_lines.py, test_exit_growth.py
"""
import copy, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
sys.path.insert(0, HERE)


def apply(d, U, s, spec=None):
    """Re-work s's formula lines and growth factor on d (in place). Returns printed lines. spec: the re-mark settings when they are not the file's;
    pick_write passes them while it places one option, and then the other options' own re-runs wait for the next run without."""
    L = []
    import derived_lines  # inputs worked out from other lines of the set (2026-12-22, INTC foundry loss on a revenue path cut later)
    t = copy.deepcopy(d) if ((d.get('model') or {}).get('reconciled_inputs') or {}).get('derived_lines') else None
    try: L += derived_lines.sync(d, spec is None)
    except (Exception, SystemExit) as e: d.clear(); d.update(t or {}); L.append(f'inputs worked out from other lines: NOT synced ({type(e).__name__}: {str(e)[:200]})')
    import exit_growth  # after the drivers: the exit multiple's growth factor follows the profit path (2026-12-22, AVGO 0.9882 on an older path)
    try: L += exit_growth.sync(d, U, s, spec)
    except (Exception, SystemExit) as e: L.append(f'growth factor: NOT synced ({type(e).__name__}: {str(e)[:200]})')
    return L


def run(U, s, write=True):
    p = os.path.join(RUNS, U, s, 'supervisor.json')
    if not os.path.exists(p): return []
    import alt_trim
    raw = open(p, 'rb').read(); d = json.loads(raw); L = apply(d, U, s)
    if write and d != json.loads(raw): open(p, 'wb').write(alt_trim.dump(d, raw))
    return L


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) != 3 or a[0] not in ('show', 'sync'): sys.exit(__doc__)
    for l in run(a[1], a[2], write=a[0] == 'sync') or ['nothing to change']: print(l)

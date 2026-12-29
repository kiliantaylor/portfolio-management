"""One command after a gate fix (Kilian 2026-11-30, "this is also taking too long make it faster"): the fix agent ran six or more
separate scripts after its edits, each a turn of its own, and the gate then refused on checks it had not run. This runs them all,
in the order the gate needs, and prints one short list of what is still open.

  python3 after_fix.py U SYM

Steps (each is the same code the gate and the fix brief already use; nothing is skipped or relaxed):
  1. rule_drivers.py sync        rule-defined factors computed by code (the gate-round cap (gate_rounds.py) d)
  2. judgment_check.py size      every alternative and linked card figure re-sized on the set as it stands (RULES 4, the gate-round cap (gate_rounds.py) f)
  3. model_engine.py check       the engine runs on the set
  4. pregate_self.py             code fixes (quarter sums, Street rows, engine fields, alternatives follow the booked build) + problems
  5. gate_rounds.py sweep        old `from` figures of this round's corrections still in the prose
  6. pregate_diff.py             old values of moved numbers still in text Kilian sees (drops history clauses, as `gate` does)
  7. the refusals `name_update.py gate` runs before a round: forecast_lint, one_eps, consensus_gap, judgment_check, speaker
Exit 0 only when nothing is open; then `name_update.py gate` will not refuse on any of these."""
import contextlib, io, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)


def _run(args):
    t = time.time(); r = subprocess.run([sys.executable, *args], cwd=HERE, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip(), time.time() - t


def _refusal(fn):
    """Run a gate refusal in-process; '' when it passes, else its message."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf): fn()
        return ''
    except SystemExit as e: return str(e.code if e.code is not None else '') or buf.getvalue()[-1500:]


def tail(txt, n=12):
    L = [x for x in txt.splitlines() if x.strip()]
    return '\n'.join(('    ' + x)[:400] for x in L[-n:])


def main(U, s):
    rd = os.path.join(HERE, 'runs', U, s)
    if not os.path.exists(os.path.join(rd, 'supervisor.json')): sys.exit(f'{s}: no runs/{U}/{s}/supervisor.json')
    out, open_ = [], []
    for lab, args in (('rule drivers synced', ['rule_drivers.py', 'sync', U, s]),
                            ('alternatives sized', ['judgment_check.py', 'size', U, s]),
                            ('engine check', ['model_engine.py', 'check', f'runs/{U}/{s}/supervisor.json']),
                            ('pre-gate self-check', ['pregate_self.py', U, s]),
                            ('sweep of corrected figures', ['gate_rounds.py', 'sweep', U, s]),
                            ('pre-gate diff', ['pregate_diff.py', U, s])):
        rc, txt, dt = _run(args)
        if lab == 'alternatives sized' and rc == 0:
            try: e = json.loads(txt[txt.index('{'):]).get('errors') or []
            except ValueError: e = []
            if e: rc, txt = 1, 'size errors:\n' + '\n'.join(e)
        body = '\n'.join(('    ' + x)[:400] for x in txt.splitlines()[:45] if x.strip()) if lab == 'pre-gate diff' else tail(txt, 15)
        out.append(f"{'ok  ' if rc == 0 else 'OPEN'} {lab} ({dt:.1f}s)" + (f'\n{body}' if rc else ''))
        if rc: open_.append(lab)
    import forecast_lint, one_eps, consensus_gap, judgment_check, speaker
    for lab, fn in (('forecast_lint (RULES 4-5)', lambda: forecast_lint.refuse(U, s, 'gate')), ('one EPS (RULES 27)', lambda: one_eps.refuse(U, s, 'gate')),
                    ('consensus rows (RULES 25)', lambda: consensus_gap.refuse(U, s, 'gate')), ('judgment alternatives (RULES 4)', lambda: judgment_check.refuse(U, s, 'gate')),
                    ('transcript speakers (RULES 15)', lambda: speaker.refuse_set(U, s, 'gate'))):
        t = time.time(); m = _refusal(fn)
        out.append(f"{'ok  ' if not m else 'OPEN'} {lab} ({time.time() - t:.1f}s)" + (f'\n{tail(m, 15)}' if m else ''))
        if m: open_.append(lab)
    print(f'{s} {U} after-fix checks:\n' + '\n'.join(out))
    print(f'\nREADY: nothing open; `name_update.py gate {U} {s}` will not refuse on these.' if not open_ else
          f'\nOPEN: {", ".join(open_)}. Fix each (or `pregate_diff.py explain` a current figure), then run this again.')
    sys.exit(1 if open_ else 0)


if __name__ == '__main__':
    if len(sys.argv) < 3: print(__doc__); sys.exit(2)
    main(sys.argv[1], sys.argv[2].upper())

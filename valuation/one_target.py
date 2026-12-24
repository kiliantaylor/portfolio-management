"""One research target (12m) per name everywhere (coordinator brief 2026-12-16, after Sheet rebuilds found ABT 11-27, BKNG 11-20 and
GOOGL 11-27 sets storing 118.16 / 167.58 / 283.41 while the engine valued them at 113.60 / 162.65 / 266.47).

Cause: a set's supervisor.json fair_value.value (the target the set stores, quoted on the page as the "supervisor narrative" and read
by any Sheet or reply built from the set) was written by code only at a round's finish (pregate_self.sync_engine_fields). Every later
engine run (the nightly exit-multiple re-mark, multiple_remark.py step 2h3; a Sheet rebuild; a narrow fix) rewrote model_engine.json
but left the stored figure at the round's own value. The page headline, sizing and the book read the engine through the nightly
result.json (research_leg.model_target), so those were right; the stored figure drifted.

Fix, at write (earliest layer): model_engine.py run writes fair_value.value from the engine on every run, before it hashes the set,
byte-level (RULES 58: only the number changes). Check: problems(D) compares, for every name the nightly valued from a driver model,
result.json research_leg.model_target, model_engine.json model_target and supervisor.json fair_value.value, == at cents; nightly
step 3 records any mismatch as an error.

    python3 one_target.py check D      list mismatches for run date D (exit 1 if any)
    python3 one_target.py sync D       write each research round's fair_value.value from its engine (no engine run)
Tests: test_one_target.py
"""
import glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NUM = re.compile(rb'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?')


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _value_span(b):
    """(start, end) of the number at top-level fair_value.value in JSON bytes b, or None. A small scanner, so the file is never
    re-serialised: strings (with escapes) are skipped, depth tracked, keys read at depth 1 and inside fair_value at depth 2."""
    i, n, depth, key, in_fv, fv_depth, last_str = 0, len(b), 0, None, False, None, None
    while i < n:
        c = b[i:i + 1]
        if c == b'"':
            j = i + 1
            while j < n:
                if b[j:j + 1] == b'\\': j += 2; continue
                if b[j:j + 1] == b'"': break
                j += 1
            last_str = b[i + 1:j]; i = j + 1; continue
        if c == b':':
            key = last_str; i += 1
            if in_fv and depth == fv_depth and key == b'value':
                while i < n and b[i:i + 1] in b' \t\r\n': i += 1
                m = NUM.match(b, i)
                return (m.start(), m.end()) if m else None
            continue
        if c in b'{[':
            depth += 1
            if c == b'{' and depth == 2 and key == b'fair_value' and not in_fv: in_fv, fv_depth = True, 2
        elif c in b'}]':
            if in_fv and depth == fv_depth: in_fv = False
            depth -= 1
        elif c == b',': key = None
        i += 1
    return None


def set_fair_value(path, value):
    """Write round(value, 2) as path's top-level fair_value.value, changing only that number's bytes. Returns the old value when it
    changed, else None (no file, no numeric fair_value.value, or already equal at cents)."""
    if not isinstance(value, (int, float)) or not os.path.exists(path): return None
    b = open(path, 'rb').read(); sp = _value_span(b)
    if not sp: return None
    old = float(b[sp[0]:sp[1]])
    if round(old, 2) == round(value, 2): return None
    new = repr(round(float(value), 2)).encode()
    open(path, 'wb').write(b[:sp[0]] + new + b[sp[1]:])
    return old


def _rounds(D):
    """{SYM: (research round dir, nightly research_leg)} for every runs/D/SYM/result.json valued from a driver model, less the names
    taken off the live list (review_settings.json removed_names; Kilian 2026-12-23 on BE and TT "just take them off")."""
    out = {}; off = set((_j(os.path.join(HERE, 'data', 'review_settings.json'), {}) or {}).get('removed_names') or [])
    for p in sorted(glob.glob(os.path.join(HERE, 'runs', D, '*', 'result.json'))):
        if p.split(os.sep)[-2] in off: continue
        rl = (_j(p, {}) or {}).get('research_leg') or {}
        if rl.get('source') != 'driver_model' or not rl.get('file'): continue
        out[p.split(os.sep)[-2]] = (os.path.dirname(os.path.join(HERE, rl['file'])), rl)
    return out


def problems(D):
    P = []
    for s, (rd, rl) in _rounds(D).items():
        me = _j(os.path.join(rd, 'model_engine.json'), {}) or {}; sup = _j(os.path.join(rd, 'supervisor.json'), {}) or {}
        fv = sup.get('fair_value') if isinstance(sup.get('fair_value'), dict) else {}
        figs = dict(page=rl.get('model_target'), engine=me.get('model_target'), stored=fv.get('value'))
        figs = {k: round(v, 2) for k, v in figs.items() if isinstance(v, (int, float))}
        if 'engine' not in figs: P.append(f'{s}: {os.path.relpath(rd, HERE)}/model_engine.json has no model_target'); continue
        bad = {k: v for k, v in figs.items() if v != figs['engine']}
        if bad: P.append(f"{s}: research target (12m) differs: engine {figs['engine']:.2f} vs " + ', '.join(f'{k} {v:.2f}' for k, v in bad.items())
                         + f' ({os.path.relpath(rd, HERE)})')
    return P


def sync(D):
    L = []
    for s, (rd, _) in _rounds(D).items():
        me = _j(os.path.join(rd, 'model_engine.json'), {}) or {}
        old = set_fair_value(os.path.join(rd, 'supervisor.json'), me.get('model_fair_value'))
        if old is not None: L.append(f"{s}: {os.path.relpath(rd, HERE)}/supervisor.json fair_value.value {old} -> {me['model_fair_value']:.2f} (engine)")
    return L


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] not in ('check', 'sync'): print(__doc__); sys.exit(2)
    if sys.argv[1] == 'sync': print('\n'.join(sync(sys.argv[2])) or 'nothing to sync')
    P = problems(sys.argv[2]); print('\n'.join(P) or 'one target per name: OK'); sys.exit(1 if P else 0)

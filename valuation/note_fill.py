"""Figures in notes filled by code from the model (usage cut 1, Kilian 2026-12-15: Sheet notes must stay current, without agents
rewriting or explaining each figure by hand after every booked change).

A note (Sheet row derivation/basis, peer_basis, segment notes, card context, ...) writes a model figure as a token instead of a typed
number:   {=PATH}  or  {=PATH|FMT}
  PATH  a supervisor.json path as pregate_diff.leaves names it, e.g. model.reconciled_inputs.horizon_multiples[metric=P/E ].value
  FMT   a Python format spec for the number (".2f", ".1%", ",.0f"); default: the number as stored.
Example: "own {=model.reconciled_inputs.comps_summary.own_pe|.2f}x x growth factor {=model.reconciled_inputs.comps_summary.growth_term.factor|.4f}"

render_all(S) returns a copy of the set with every token replaced by today's value (the Sheet builder calls it), so a token can
never show an old value; pregate_diff reads text with its tokens removed, so a token is never an old-figure flag. A token whose
path holds no number is reported by problems(S) (pregate_diff refuses on it) and renders as [missing: PATH].
    python3 note_fill.py show D SYM     tokens in the round's set, their values, and any that do not resolve
    python3 note_fill.py tokenize D SYM WHERE FIGURE PATH [FMT]   turn an old-figure flag's figure into a token (instead of explaining it)
Tests: test_note_fill.py"""
import copy, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
TOKEN = re.compile(r'\{=([^{}|]+?)(?:\|([^{}]*))?\}')


def _nums(S):
    import pregate_diff
    return pregate_diff.leaves(S)[0]


def _fmt(v, f):
    if not f: return f'{v:g}' if isinstance(v, float) else str(v)
    try: return format(v, f)
    except (ValueError, TypeError): return f'{v:g}'


def render(t, N):
    """Text t with each token replaced from N = {path: number}."""
    if not isinstance(t, str) or '{=' not in t: return t
    return TOKEN.sub(lambda m: _fmt(N[m.group(1).strip()], m.group(2)) if m.group(1).strip() in N else f'[missing: {m.group(1).strip()}]', t)


def render_all(S):
    N = _nums(S)
    def walk(x):
        if isinstance(x, dict): return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list): return [walk(v) for v in x]
        return render(x, N)
    return walk(copy.deepcopy(S))


def strip(t):
    """Text with its tokens removed (what the old-figure check reads)."""
    return TOKEN.sub(lambda m: ' ' * len(m.group(0)), t) if isinstance(t, str) and '{=' in t else t  # same length: positions hold


def problems(S):
    """[(where, path)] for tokens whose path holds no number in the set."""
    N = _nums(S); out = []
    def walk(x, p):
        if isinstance(x, dict):
            for k, v in x.items(): walk(v, f'{p}.{k}' if p else k)
        elif isinstance(x, list):
            for i, v in enumerate(x): walk(v, f'{p}[{i}]')
        elif isinstance(x, str) and '{=' in x:
            out.extend((p, m.group(1).strip()) for m in TOKEN.finditer(x) if m.group(1).strip() not in N)
    walk(S, ''); return out


def tokenize(sup_path, where, figure, path, fmt=''):
    """Replace `figure` (once) in the note at `where` (a pregate_diff path) with {=path|fmt}, editing supervisor.json in place
    byte for byte (RULES 58). The token must render to the figure's current value on the set, else nothing is written."""
    import pregate_diff
    raw = open(sup_path, 'rb').read().decode(); S = json.loads(raw); N, T = pregate_diff.leaves(S)[:2]
    if path not in N: sys.exit(f'{path} holds no number in the set')
    txt = [t for p, t, *_ in T if p == where]
    if len(txt) != 1: sys.exit(f'no single note at {where}')
    t = txt[0]
    if t.count(figure) != 1: sys.exit(f'{figure!r} is not in the note exactly once')
    tok = '{=' + path + (f'|{fmt}' if fmt else '') + '}'
    new = t.replace(figure, tok, 1)
    a, b = json.dumps(t, ensure_ascii=False)[1:-1], json.dumps(new, ensure_ascii=False)[1:-1]
    if raw.count(a) != 1: a, b = json.dumps(t)[1:-1], json.dumps(new)[1:-1]
    if raw.count(a) != 1: sys.exit('the note text is not unique in the file; edit it by hand')
    open(sup_path, 'wb').write(raw.replace(a, b, 1).encode())
    return render(new, N)


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 6 and a[0] == 'tokenize':  # tokenize D SYM WHERE FIGURE PATH [FMT]: the figure now renders from the model
        print(tokenize(os.path.join(HERE, 'runs', a[1], a[2].upper(), 'supervisor.json'), a[3], a[4], a[5], a[6] if len(a) > 6 else '')); sys.exit(0)
    if len(a) != 3 or a[0] != 'show': print(__doc__); sys.exit(1)
    S = json.load(open(os.path.join(HERE, 'runs', a[1], a[2].upper(), 'supervisor.json'))); N = _nums(S); n = 0
    def walk(x, p):
        global n
        if isinstance(x, dict):
            for k, v in x.items(): walk(v, f'{p}.{k}' if p else k)
        elif isinstance(x, list):
            for i, v in enumerate(x): walk(v, f'{p}[{i}]')
        elif isinstance(x, str):
            for m in TOKEN.finditer(x):
                n += 1; k = m.group(1).strip(); print(f"{p}: {m.group(0)} -> {_fmt(N[k], m.group(2)) if k in N else 'MISSING'}")
    walk(S, ''); print(f'{n} token(s)'); sys.exit(1 if problems(S) else 0)

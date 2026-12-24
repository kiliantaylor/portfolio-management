#!/usr/bin/env python3
"""Reconcile two compared figures line by line before saying why they differ (RULES 45).

Why (Kilian 2026-12-09, "don't ever give me flatly incorrect numbers"): in the AVGO pre-print thread a reply quoted the
guide-implied EPS on our basis as $3.33 and our margin as 67.5%, both wrong. It took the engine's cash-flow SBC line
($2.76B) where our EBIT charges $2.10B, then explained the resulting gap to our 3.425 instead of rebuilding it. Had both
figures been rebuilt from the same lines, ours would not have come back to 3.425 with $2.76B of SBC, and the wrong input
would have shown at once.

What it does: builds figure A and figure B from the same named lines (one expression, or a plain sum of lines), checks
each build reproduces the figure as stated (--a-total / --b-total, to the stated rounding), then bridges B to A one line at
a time (each line's contribution, residual zero). A build that does not reproduce its stated figure is NOT RECONCILED (exit 1):
one of its inputs is wrong or comes from a different field than the figure used. Every line names where it came from:
a source field FILE.json:path (read here, so the input is the field and not a typed number) or a typed number.

CLI:
  python3 valuation/reconcile.py --label-a ours --label-b guide-implied \
      --expr "(ebit - sbc - interest) * (1 - tax) / shares" \
      --a ebit=runs/2026-11-20/AVGO/model_engine.json:quarters[3].ebit_pre_sbc --a sbc=...:quarters[3].sbc_ebit ... \
      --b ebit=22.84e3 --b sbc=... ... \
      --a-total 3.425 --b-total 3.45
  Without --expr the figure is the sum of its lines (a line one side lacks counts as 0).
  VALUE is a number (1.2, 2,100, 2.76e3, 12%) or FILE.json:path (path like a.b[3].c or a["key with spaces"]);
  a relative FILE is looked up from the current folder, then valuation/, then the project folder.
Prints both builds, the bridge and RECONCILED or NOT RECONCILED. thread-guard's figure_check lets a message explain a gap
between two figures only after a RECONCILED run.
Tests: python3 valuation/test_reconcile.py
"""
import argparse, ast, json, math, operator, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import same  # RULES 54 exact matches
ROOT = os.path.dirname(HERE)
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
FUNCS = {'min': min, 'max': max, 'abs': abs}


def evaluate(expr, env):
    def ev(n):
        if isinstance(n, ast.Expression): return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return float(n.value)
        if isinstance(n, ast.Name):
            if n.id not in env: raise ValueError(f'line "{n.id}" is used in --expr but has no value on this side')
            return env[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in OPS: return OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS: return OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords:
            return FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise ValueError(f'unsupported in --expr: {ast.dump(n)[:60]}')
    return ev(ast.parse(expr, mode='eval'))


def names(expr):
    N = sorted((n.col_offset, n.id) for n in ast.walk(ast.parse(expr, mode='eval')) if isinstance(n, ast.Name) and n.id not in FUNCS)
    return list(dict.fromkeys(i for _, i in N))


NUM = re.compile(r'^\s*([+-]?)\$?([\d,]*\.?\d+(?:[eE][+-]?\d+)?)\s*(%?)\s*$')
PATH_TOK = re.compile(r'\[\s*(-?\d+)\s*\]|\[\s*"([^"]*)"\s*\]|\[\s*\'([^\']*)\'\s*\]|\.?([^.\[\]]+)')


def find(path):
    if os.path.isabs(path): return path
    for base in (os.getcwd(), HERE, ROOT):
        p = os.path.join(base, path)
        if os.path.exists(p): return p
    return path


def field(ref):
    """FILE.json:path -> float."""
    f, _, p = ref.partition(':')
    x = json.load(open(find(f)))
    for m in PATH_TOK.finditer(p):
        idx, k1, k2, k = m.groups()
        if idx is not None: x = x[int(idx)]
        else:
            key = k1 if k1 is not None else k2 if k2 is not None else k
            if isinstance(x, list) and key.lstrip('-').isdigit(): x = x[int(key)]
            else: x = x[key]
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError(f'{ref} is not a number ({str(x)[:60]})')
    return float(x)


def value(raw):
    """(float, source label)"""
    m = NUM.match(raw)
    if m:
        v = float(m.group(2).replace(',', ''))
        v = -v if m.group(1) == '-' else v
        return (v / 100 if m.group(3) else v), 'typed'
    if ':' in raw and '.json' in raw.split(':', 1)[0]:
        return field(raw), raw
    raise ValueError(f'not a number or FILE.json:path: {raw}')


def side(pairs):
    out = {}
    for p in pairs or []:
        k, eq, v = p.partition('=')
        k = k.strip()
        if not eq or not re.match(r'^[A-Za-z_]\w*$', k): raise ValueError(f'expected NAME=VALUE, got {p!r}')
        if k in out: raise ValueError(f'line "{k}" given twice on one side')
        out[k] = value(v.strip())
    return out


def decimals(s):
    s = s.strip().rstrip('%').replace(',', '').lstrip('+-$')
    if 'e' in s.lower(): return None
    return len(s.split('.')[1]) if '.' in s else 0


def matches(built, stated_raw):
    """Does the build round to the stated figure (as written)? Percent stated figures compare in percent."""
    pct = stated_raw.strip().endswith('%')
    st, _ = value(stated_raw)
    b = built * 100 if pct else built
    s = st * 100 if pct else st
    d = decimals(stated_raw)
    return (same.same_printed(b, s, d) if d is not None else b == s), s, b  # the build printed as the figure is written, == (RULES 54)


def fmt(x):
    if x == 0: return '0'
    a = abs(x)
    return f'{x:,.0f}' if a >= 1e4 else f'{x:,.2f}' if a >= 100 else f'{x:.4f}' if a >= 0.01 else f'{x:.6g}'


def run(argv):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--expr')
    ap.add_argument('--a', action='append', default=[])
    ap.add_argument('--b', action='append', default=[])
    ap.add_argument('--a-total', required=True)
    ap.add_argument('--b-total', required=True)
    ap.add_argument('--label-a', default='A')
    ap.add_argument('--label-b', default='B')
    o = ap.parse_args(argv)
    try:
        A, B = side(o.a), side(o.b)
        if not A or not B: raise ValueError('both sides need at least one --a / --b line')
        lines = names(o.expr) if o.expr else list(dict.fromkeys(list(A) + list(B)))
        if o.expr:
            missing = [f'{s}:{n}' for s, S in (('a', A), ('b', B)) for n in lines if n not in S]
            if missing: raise ValueError('every --expr line needs a value on both sides; missing ' + ', '.join(missing))
            unused = sorted((set(A) | set(B)) - set(lines))
            if unused: raise ValueError('lines not in --expr (drop them or use them): ' + ', '.join(unused))
        f = (lambda env: evaluate(o.expr, env)) if o.expr else (lambda env: sum(env.get(n, 0.0) for n in lines))
        va = {n: A.get(n, (0.0, 'absent'))[0] for n in lines}
        vb = {n: B.get(n, (0.0, 'absent'))[0] for n in lines}
        ta, tb = f(va), f(vb)
        oka, sa, ba = matches(ta, o.a_total)
        okb, sb, bb = matches(tb, o.b_total)
    except (ValueError, KeyError, IndexError, TypeError, OSError, ZeroDivisionError, SyntaxError) as e:
        print(f'NOT RECONCILED: {e}')
        return 1
    la, lb = o.label_a, o.label_b
    print(f'figure: {o.expr or "sum of lines"}')
    w = max(len(n) for n in lines)
    print(f'{"line":<{w}}  {la:>14}  {lb:>14}  sources')
    for n in lines:
        sa_, sb_ = A.get(n, (0.0, 'absent'))[1], B.get(n, (0.0, 'absent'))[1]
        flag = '' if va[n] == vb[n] else '  <- differs'
        print(f'{n:<{w}}  {fmt(va[n]):>14}  {fmt(vb[n]):>14}  {la}: {sa_} | {lb}: {sb_}{flag}')
    print(f'{la} built {fmt(ta)}, stated {o.a_total}: {"reproduced" if oka else "NOT reproduced"}')
    print(f'{lb} built {fmt(tb)}, stated {o.b_total}: {"reproduced" if okb else "NOT reproduced"}')
    print(f'gap {la} - {lb}: built {fmt(ta - tb)}, stated {fmt(sa - sb)}' + (' (in percentage points)' if o.a_total.strip().endswith('%') else ''))
    print(f'bridge {lb} -> {la}, one line at a time:')
    cur, acc = dict(vb), tb
    for n in lines:
        if va[n] == vb[n]: continue
        cur[n] = va[n]
        nxt = f(cur)
        print(f'  {n:<{w}}  {fmt(vb[n])} -> {fmt(va[n])}: {"+" if nxt - acc >= 0 else ""}{fmt(nxt - acc)}')
        acc = nxt
    res = ta - acc
    print(f'  residual {fmt(res)}')
    bad = [x for x, ok in ((la, oka), (lb, okb)) if not ok]
    if bad or res != 0:  # the bridge is the same function on the same lines: exactly zero (RULES 54)
        print(f'NOT RECONCILED: the build of {" and ".join(bad)} does not reproduce the stated figure. An input is wrong or '
              'comes from a different field than the figure used: check each line against the field that feeds the figure.')
        return 1
    print('RECONCILED')
    return 0


if __name__ == '__main__':
    sys.exit(run(sys.argv[1:]))

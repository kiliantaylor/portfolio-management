"""Method factor check (RULES.md 29; 2026-11-30 math audit, Kilian: "i need to implement safeguards to make sure it doesn't happen
ever again"). The case behind it: combine.py ran a 0.75 x half-variance shift for a month that was estimated on Street price
targets, never on our models, and treated a median as a mean. Nothing in the code said which population or statistic the
number came from, so no audit could see the mismatch.

data/method_factors.json lists every number estimated from data or set by judgment that moves a target, a distribution, a tilt
or a size, with the statistic it is (mean, median, log, arithmetic), the population and horizon it was estimated on, and the
population it is applied to. This script refuses (exit 1, nightly_audit FAIL) when:
  1. drift       a factor's value in the code or settings differs from the register (a change was made without its evidence);
  2. unregistered a module-level numeric constant in a scanned file is neither registered nor listed as operational (exempt);
  3. population  a factor is applied outside the population or horizon it was estimated on (population_match / horizon_match
                 "different") and Kilian has not accepted that gap (accepted_mismatch with the card).
Known definition violations (data/method_factors.json known_violations) are listed as open items, not failures; the
definition tests in test_math_definitions.py fail on any new one.

  python3 factor_check.py          prints {ok, problems, open_items} and exits 1 on any problem"""
import ast, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
REG = os.path.join(HERE, 'data', 'method_factors.json')
SCAN = ['combine.py', 'allocate.py', 'conviction.py', 'model_engine.py', 'market_dist.py', 'momentum.py', 'short_interest.py',
        'cw_spread.py', 'swap_test.py']  # the files whose module constants move targets, tilts or sizes


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def module_constants(fn):
    """{NAME: value} for top-level assignments in fn whose value is a number literal (also unpacked tuples, math.sqrt(n))."""
    src = open(os.path.join(HERE, fn)).read(); out = {}
    for n in ast.parse(src).body:
        if not isinstance(n, ast.Assign): continue
        for tg in n.targets:
            names = [tg] if isinstance(tg, ast.Name) else list(getattr(tg, 'elts', []))
            vals = [n.value] if isinstance(tg, ast.Name) else list(getattr(n.value, 'elts', [None] * len(names)))
            for nm, vn in zip(names, vals):
                if not isinstance(nm, ast.Name) or vn is None: continue
                try: v = ast.literal_eval(vn)
                except Exception:
                    seg = ast.get_source_segment(src, vn) or ''
                    if seg.startswith('math.sqrt(') or seg.startswith('round('):
                        try: v = eval(seg, {'math': math, 'round': round, **out})
                        except Exception: continue
                    else: continue
                if _num(v) or isinstance(v, str): out[nm.id] = v
    return out


def _lookup_json(path, key):
    d = json.load(open(os.path.join(HERE, path) if not path.startswith('/') else path))
    for part in key.split('.'):
        if '[' in part:
            k, i = part[:-1].split('['); d = d[k][int(i)]
        else: d = d[part]
    return d


def code_value(where, consts):
    """Value at a register `where` ('file.py:NAME', 'path.json:key.sub', 'revisions_sleeve/tilt.json:buckets[0].x'), or None."""
    f, _, key = where.partition(':')
    if f.endswith('.py'):
        name = key.split()[0]
        if f not in consts: consts[f] = module_constants(f) if os.path.exists(os.path.join(HERE, f)) else {}  # read once a file, not once a constant (2026-12-25)
        return consts[f].get(name, '__missing__') if name.isupper() else None  # lower-case = a set-level default described in prose, not checked
    if f.endswith('.json'):
        p = os.path.join(HERE, f) if os.path.exists(os.path.join(HERE, f)) else os.path.join(os.path.dirname(HERE), f)
        try: return _lookup_json(p, key)
        except Exception: return '__missing__'
    return None


def check():
    reg = json.load(open(REG)); P, open_items, consts = [], [], {}
    seen = {}
    for x in reg['factors']:
        w = x['where']; f = w.split(':')[0]
        if f.endswith('.py'): seen.setdefault(f, set()).add(w.split(':')[1].split()[0])
        v = code_value(w, consts)
        if v == '__missing__': P.append(f"{x['id']}: {w} not found in the code or settings (renamed or removed? update data/method_factors.json)")
        elif v is not None and x.get('value') not in (None, 'table'):
            same = float(v) == float(x['value']) if _num(v) and _num(x['value']) else v == x['value']  # exact (RULES 54)
            if not same: P.append(f"{x['id']}: {w} is {v!r} in the code but {x['value']!r} in the register: record the new value with its evidence and population in data/method_factors.json (RULES 29)")
        gap = [k for k in ('population_match', 'horizon_match') if str(x.get(k, '')).startswith('different')]
        if gap and not (x.get('accepted_mismatch') or {}).get('by') == 'Kilian':
            P.append(f"{x['id']} ({w} = {x.get('value')}): estimated on {x.get('estimated_on')}; applied to {x.get('applied_to')}"
                     + (f"; horizon: {x['horizon_match']}" if 'horizon_match' in gap else '') + ': outside its population, not accepted by Kilian (card it)')
    for f in SCAN:
        if not os.path.exists(os.path.join(HERE, f)): continue
        if f not in consts: consts[f] = module_constants(f)
        cs = consts[f]; ex = set(reg.get('exempt', {}).get(f, []))
        for nm, v in cs.items():
            if _num(v) and nm.isupper() and nm not in seen.get(f, set()) and nm not in ex:
                P.append(f"{f}:{nm} = {v} is not in data/method_factors.json: register it (statistic, population estimated on, population applied to, evidence) or list it as operational (exempt)")
    for k, v in (reg.get('known_violations') or {}).items(): open_items.append(f"{k}: {v['what']} [{v['where']}; decide: {v['decide']}]")
    return dict(ok=not P, problems=P, open_items=open_items)


if __name__ == '__main__':
    r = check(); print(json.dumps(r, indent=1)); sys.exit(0 if r['ok'] else 1)

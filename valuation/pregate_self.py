"""Pre-gate self-check: what a script can fix or fail is fixed or failed BEFORE a gate round is spent (Kilian 2026-11-25, after
NVDA's news update and DY's post-print update both used all 3 gate rounds: "why are you still running out of gate rounds" /
"fix this so it doesn't happen again"). the gate-round cap (gate_rounds.py): round 1 must be clean of non-research failures.

Tonight's failures by cause (runs/2026-11-24/NVDA/gate/merged_r1-3.json, 59 rows over three rounds):
  15  old Street rows (as of 09-30 .. 11-17) the rule-42 gate items pulled in; no live page can still show them
  ~20 stale figures after the Data Center build moved: hand-typed supply-floor factors in 65 alternatives, derivations and
      driver rows showing a build the set no longer books
  15  card option figures / "[re-sized option(s) ... base $X]" notes kept by hand, off the base the options sat on
  4   forecast sources already past their window by their own recorded date
  3   research rows (decided by Kilian on cards)
DY: a stale-forecaster check that fired only at card time, after round 2, so the rerun's new content hit round 3.

`name_update.py gate` now calls, for every round:
  before(U, s)     fixes by code, in place:
                     - rule_drivers.install: a registered rule driver (NVDA supply_floor) is computed by its rule, and
                       alternatives stop storing the factor;
                     - sync_years: a quarterly flow driver's stored base / years are set to its quarter sums;
                     - consensus_gap.prune: Street rows a newer row supersedes, or whose period is reported, are dropped
                       (kept in gate/consensus_dropped.json) unless the set still quotes the figure beside its source;
                     - alt_base.follow: an alternative's quarters copied from the booked series follow it; alternatives whose own
                       typed values sit on booked values that moved are listed (judgment_check.check refuses them: alt-base-moved)
                     - judgment_check.size whenever the set changed since the alternatives were last sized (it also copies card
                       figures and removes hand base notes), so a stale size never refuses the gate.
  refuse(U, s)     refuses before the round is logged (nothing is spent):
                     - driver-row: an inputs_detail "driver:ID" row of a flow driver whose value writes the driver's year series
                       with figures that are not the engine's (NVDA: ACIE 272,531 / 373,322 against 277,747 / 368,106 booked).
  preflight(U, s, n, snap)  after the round's prep, before any checker runs: forecast sources in the round's scope that are
                     stale by a publication date the set itself records (timeliness.py, RULES.md 14), in the supervisor's
                     list or a forecaster file. Finish would refuse them with no override, so the round is rolled back
                     (gate folder and update.json restored: the round does NOT count) and the gate refuses. Sources whose
                     date is only guessed or missing still go to the checkers, who record the page's date.
No bypass: every refusal is cleared by fixing the set (Kilian 2026-11-25: "there is absolutely no bypass permitted"). No new
thresholds: the windows are rule 14's, the checks compare the set with the engine and with itself.

    python3 pregate_self.py D SYM            run before() and print what refuse() would say (exit 1 if it refuses)
    python3 pregate_self.py D SYM --dry      report only, change nothing
Tests: test_pregate_self.py
"""
import copy, datetime as dt, json, os, re, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
sys.path.insert(0, HERE)
import same
SCALES = (1.0, 100.0, 0.001, 1000.0)
KNOWN_DATE = ('published field', 'date opened (consensus)', 'date opened (published no later)')  # timeliness.published_of / screen: dates the set records itself


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _rd(U, s): return os.path.join(RUNS, U, s)
def _now(): return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


# ------------------------------------------------------------------ fixes by code
def before(U, s, dry=False):
    """Run the code fixes on runs/U/s/supervisor.json. Returns a list of printed lines."""
    import rule_drivers, consensus_gap
    rd = _rd(U, s); p = os.path.join(rd, 'supervisor.json'); L = []; changed = False
    if not os.path.exists(p): return L
    if not dry:
        r = rule_drivers.install(U, s)
        for did, x in (r or {}).items():
            if did == 'synced': continue
            if x.get('error'): L.append(f'rule driver {did}: registered rule not installed ({x["error"]})')
            else:
                changed = True
                L.append(f"rule driver {did}: rule installed; {x.get('hand_patches_removed', 0)} alternative(s) no longer store the factor, {x.get('converted', 0)} moved onto a rule patch")
    d = _j(p, {}) or {}; RI = ((d.get('model') or {}).get('reconciled_inputs') or {})
    if not RI: return L
    t = copy.deepcopy(RI) if dry else RI
    yr, yw = sync_years(t)  # a flow driver's base / years are its quarter sums: written by code, never typed
    if yr:
        L.append(f"flow driver years set to their quarter sums (the engine reads the quarters): {'; '.join(yr)}")
        if not dry: json.dump(d, open(p, 'w'), indent=1); changed = True
    if yw: L.append(f"NOTE (not changed): stated years differ from the quarter aggregates on {'; '.join(yw)}: check the rows that quote them")
    out = consensus_gap.prune(t, d.get('sources'), d)
    drop = [(c, w) for c, w in out if not w.startswith('KEPT')]
    if out:
        L.append(f'consensus: {len(drop)} Street row(s) dropped (superseded or already reported), {len(out) - len(drop)} kept because the set still quotes them; gate/consensus_dropped.json')
        for c, why in out: L.append(f"  - {c.get('metric')} {c.get('fy')} {c.get('value')} as of {c.get('as_of')}: {why}")
    if drop and not dry:
        os.makedirs(os.path.join(rd, 'gate'), exist_ok=True); cp = os.path.join(rd, 'gate', 'consensus_dropped.json')
        prev = _j(cp, []) or []
        json.dump(prev + [dict(row=c, why=why, utc=_now()) for c, why in drop], open(cp, 'w'), indent=1)
        json.dump(d, open(p, 'w'), indent=1); changed = True
    import derived_sync  # 2026-12-10 (NVDA fcf_conv went stale on hand-derived engine lines): engine-derived drivers are written by code
    _dl = derived_sync.apply(copy.deepcopy(d) if dry else d, U, s); L += _dl
    if any('NOT synced' not in x for x in _dl) and not dry: json.dump(d, open(p, 'w'), indent=1); changed = True
    for l_ in sync_engine_fields(U, s, d, dry=dry):
        L.append(l_); changed = changed or not dry
    import alt_base  # a typed series patch follows the booked values it copied (written by judgment_check.size below)
    ab = alt_base.follow(copy.deepcopy(d), U, s)
    L += alt_base.lines(ab)
    if ab['followed'] or ab['stamped']: changed = changed or not dry
    if not dry and not changed and d.get('judgment_alternatives'):  # sizes taken on an older state of the set: re-sized by code, never by request
        import model_engine as ME
        h = ME.set_hash(p)
        changed = any((a.get('sized') or {}).get('set_hash') != h for it in d.get('judgment_alternatives') or []
                      for k in ('alternatives', 'rejected_alternatives') for a in it.get(k) or [] if a.get('patch'))
    if changed and not dry:
        import judgment_check, contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): errs = judgment_check.size(U, s)
        try: cl = json.loads(buf.getvalue()).get('cards')
        except ValueError: cl = None
        L.append(f'judgment_check.py size re-run on the set as it stands (cards: {cl}; errors: {errs or "none"})')
    return L


def sync_years(RI):
    """(fixed, warned). A quarterly FLOW driver (agg sum) whose stored projected years differ from its quarter sums gets the sums
    (pure arithmetic; the engine reads the quarters and reports the stated ones as quarter_vs_years; NVDA round 1: ACIE years
    272,531 / 373,322 typed from a build the quarters no longer held). Rate and stock drivers (mean / end / wmean) are only
    listed: which average a row shows is the modeler's to state."""
    import model_drivers as MD
    if not (RI.get('quarters') and (RI.get('driver_build') or {}).get('quarters')): return [], []
    rep = {}
    try: m = MD.resolve(copy.deepcopy(RI), None, rep)
    except Exception: return [], []
    fixed, warned = [], []; new = {x.get('id'): x for x in m.get('drivers') or []}
    for k, v in (rep.get('quarter_vs_years') or {}).items():
        x = next((y for y in RI.get('drivers') or [] if y.get('id') == k), None)
        if x is None or k not in new: continue
        line = f"{k}: {[round(o, 6) if isinstance(o, (int, float)) else o for o in v['stated']]} -> {v['from_quarters']}"
        st = v['stated'][1:]; fq = v['from_quarters'][1:]
        proj = len(st) != len(fq) or any(o is None or not same.is_rounding_of(o, q, 3) for o, q in zip(st, fq))
        if x.get('agg') == 'sum' and proj: x['years'] = list(new[k]['years']); fixed.append(line)  # projected years only: the base year is reported
        else: warned.append(line)
    return fixed, warned


# ------------------------------------------------------------------ refusals before the round is logged
CHAIN = re.compile(r'-?\$?\d[\d,]*(?:\.\d+)?(?:\s*(?:/|->|\u2192)\s*-?\$?\d[\d,]*(?:\.\d+)?){2,}')


def _chain(t):
    """Number series written as a chain in a row value: "69,956 / 172,638 / 272,531 / 373,322", "410 -> 750.7 / 1,009.5 / 1,305.3"."""
    out = []
    for m in CHAIN.finditer(str(t)):
        c = []
        for x in re.findall(r'-?\d[\d,]*(?:\.\d+)?', m.group(0)):
            y = x.replace(',', ''); c.append((float(y), len(y.split('.')[1]) if '.' in y else 0))
        out.append(c)
    return out


def _shows(tok, dec, v, scale):
    return same.same_printed(v * scale, tok, dec)  # ours printed as the token is written (RULES 54)


def driver_rows(d):
    """inputs_detail "driver:ID" rows of FLOW drivers (agg sum) whose `value` writes the driver's base / year series as a
    chain with entries that are not the set's own. Read as the series only when the chain has exactly as many numbers as the
    driver has years (or base + years) and at least half of them are the set's figures at one scale; flagged when the rest
    are not. Rate and stock drivers are left to the checkers (a row may show a weighted average)."""
    RI = ((d.get('model') or {}).get('reconciled_inputs') or {}); V = []
    D = {x.get('id'): x for x in RI.get('drivers') or [] if isinstance(x, dict)}
    for r in RI.get('inputs_detail') or []:
        k = str(r.get('input') or '')
        if not k.startswith('driver:') or k[7:] not in D: continue
        x = D[k[7:]]
        if x.get('agg') != 'sum' or isinstance(x.get('rule'), dict): continue
        if not isinstance(x.get('base'), (int, float)) or not all(isinstance(v, (int, float)) for v in x.get('years') or [None]): continue
        full = [float(x['base'])] + [float(v) for v in x['years']]; best = None; ny = len(x['years'])
        for c in _chain(r.get('value')):
            for vals in (full, full[1:]):
                if len(vals) != len(c) or ny < 3: continue
                for sc in SCALES:
                    hit = [_shows(c[j][0], c[j][1], vals[j], sc) for j in range(len(c))]
                    if best is None or sum(hit) > best[0]: best = (sum(hit), c, vals, sc, hit)
        if best and best[0] * 2 >= len(best[1]) and not all(best[4][-ny:]):  # it is the series (half or more line up), and a PROJECTED year is off
            n, c, vals, sc, hit = best; c, vals, hit = c[-ny:], vals[-ny:], hit[-ny:]  # a base-year figure is a reported number (recasts differ): not flagged
            V.append(dict(rule='driver-row', where=f'inputs_detail {k}', why=f"the row's value shows {', '.join(f'{c[j][0]:,.6g}' for j in range(len(c)) if not hit[j])} where the set books "
                          f"{', '.join(f'{vals[j] * sc:,.6g}' for j in range(len(c)) if not hit[j])} (driver {k[7:]} from its quarters: {', '.join(f'{v * sc:,.6g}' for v in vals)}): write the engine's figures"))
    return V


def _resolve(RI, path):
    """The value at an inputs_detail `input` path in reconciled_inputs ("horizon_multiples[P/E].value", "years.tax_rate",
    "terminal.exit_ev_ebitda"), or None when the path does not name one number. List items match by id/input/item/name/key/metric."""
    x = RI
    for part in re.findall(r'[^.\[\]]+|\[[^\]]*\]', path):
        if part.startswith('['):
            k = part[1:-1]; k = k.split('=', 1)[1] if '=' in k else k
            if isinstance(x, list):
                x = next((v for v in x if isinstance(v, dict) and any(str(v.get(f)) == k for f in ('id', 'input', 'item', 'name', 'key', 'metric', 'fy', 'year'))), None)
            elif isinstance(x, dict): x = x.get(k)
            else: return None
        elif isinstance(x, dict): x = x.get(part)
        else: return None
        if x is None: return None
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def engine_fields(U, s, d):
    """Numbers the set states twice, checked against their one owner (Kilian 2026-11-30, NVDA refresh: fair_value.value 284.11 and the
    inputs_detail P/E 12.903x / FCF yield 6.362% rows survived several rounds after the engine and the multiples moved: "make sure
    this doesn't happen again"):
      - fair_value.value = model_engine.json model_fair_value (the engine owns the research target (12m));
      - an inputs_detail row whose `input` is a path to one number in reconciled_inputs shows that number in `value`."""
    V = []; rd = _rd(U, s); RI = ((d.get('model') or {}).get('reconciled_inputs') or {})
    me = _j(os.path.join(rd, 'model_engine.json'), {}) or {}
    fv, mf = (d.get('fair_value') or {}).get('value'), me.get('model_fair_value')
    if isinstance(fv, (int, float)) and isinstance(mf, (int, float)) and round(fv, 2) != round(mf, 2):
        V.append(dict(rule='engine-field', where='fair_value.value', why=f'{fv} where the engine gives {mf:.2f} (model_engine.json); run model_engine.py run U SYM on this set and the gate writes it'))
    for r in RI.get('inputs_detail') or []:
        k = str(r.get('input') or ''); v = r.get('value')
        if k.startswith('driver:') or not isinstance(v, (int, float, str)) or isinstance(v, bool): continue
        cur = _resolve(RI, k)
        if cur is None: continue
        if isinstance(v, str):
            m = re.fullmatch(r'\s*(-?[\d,]*\d(?:\.(\d+))?)\s*', v)  # a bare number only; prose values go to the checkers
            if not m: continue
            tv, dec = float(m.group(1).replace(',', '')), len(m.group(2) or '')
        else: tv, dec = float(v), max(0, len(repr(float(v)).split('.')[1].rstrip('0')) if '.' in repr(float(v)) else 0)
        if not any(_shows(tv, dec, cur, sc) for sc in SCALES):
            V.append(dict(rule='engine-field', where=f'inputs_detail {k}', why=f'the row shows {v} where the set books {cur:.6g} at {k}: write the booked value'))
    return V


def sync_engine_fields(U, s, d, dry=False, rows=True):
    """Writes by code the numbers engine_fields() checks, so they are never typed (Kilian 2026-11-30 "automate anything possible"):
    an inputs_detail path row takes the booked value at its path; fair_value.value takes the engine's research target (12m) when
    model_engine.json was run on this set (inputs_set_hash). Returns printed lines."""
    import model_engine as ME
    L = []; rd = _rd(U, s); p = os.path.join(rd, 'supervisor.json'); RI = ((d.get('model') or {}).get('reconciled_inputs') or {})
    for r in (RI.get('inputs_detail') or []) if rows else []:  # rows=False (finish): only fair_value, which leaves the set hash as sized
        k = str(r.get('input') or ''); v = r.get('value')
        if k.startswith('driver:') or isinstance(v, bool) or not isinstance(v, (int, float, str)): continue
        if isinstance(v, str) and not re.fullmatch(r'\s*-?[\d,]*\d(?:\.\d+)?\s*', v): continue
        cur = _resolve(RI, k)
        if cur is None or (not isinstance(v, str) and float(v) == cur) or (isinstance(v, str) and float(v.replace(',', '')) == cur): continue
        L.append(f'inputs_detail {k}: value {v} -> {cur:.6g} (the booked value at that path)'); r['value'] = cur
    if L and not dry: json.dump(d, open(p, 'w'), indent=1)
    me = _j(os.path.join(rd, 'model_engine.json'), {}) or {}; mf = me.get('model_fair_value'); fv = d.get('fair_value')
    if isinstance(mf, (int, float)) and isinstance(fv, dict) and isinstance(fv.get('value'), (int, float)) and round(fv['value'], 2) != round(mf, 2) \
            and (me.get('inputs_set_hash') or {}).get('supervisor.json') == ME.set_hash(p):
        L.append(f"fair_value.value {fv['value']} -> {mf:.2f} (model_engine.json, run on this set)")
        if not dry: fv['value'] = round(mf, 2); json.dump(d, open(p, 'w'), indent=1)
    return L


def problems(U, s):
    d = _j(os.path.join(_rd(U, s), 'supervisor.json'), {}) or {}
    return driver_rows(d) + engine_fields(U, s, d)


def refuse(U, s):
    V = problems(U, s)
    if not V: return
    lines = '\n'.join(f"  [{x['rule']}] {x['where']}: {x['why']}" for x in V)
    sys.exit(f'REFUSED (pre-gate self-check, the gate-round cap (gate_rounds.py)): {s} {U}: {len(V)} problem(s) a script can see, so no gate round is spent on them.\n{lines}\n'
             'Fix each in supervisor.json and run the gate again. No override exists (Kilian 2026-11-25: "there is absolutely no bypass permitted"); '
             'if a fix seems impossible, tell Kilian the reason and ask.')


# ------------------------------------------------------------------ preflight after prep (round rolled back on failure)
def snapshot(U, s):
    """Copy of the gate folder and update.json before a round is logged, for rollback()."""
    rd = _rd(U, s); tmp = tempfile.mkdtemp(prefix='pregate_')
    if os.path.isdir(os.path.join(rd, 'gate')): shutil.copytree(os.path.join(rd, 'gate'), os.path.join(tmp, 'gate'))
    if os.path.exists(os.path.join(rd, 'update.json')): shutil.copy(os.path.join(rd, 'update.json'), os.path.join(tmp, 'update.json'))
    return tmp


def rollback(U, s, snap):
    rd = _rd(U, s); gd = os.path.join(rd, 'gate')
    if os.path.isdir(gd):  # the network mount can fail a single rmtree (NVDA 2026-11-30: OSError I/O error): retry, then clear what remains
        for _ in range(3):
            try: shutil.rmtree(gd); break
            except OSError: import time; time.sleep(2)
        else: shutil.rmtree(gd, ignore_errors=True)
    if os.path.isdir(os.path.join(snap, 'gate')): shutil.copytree(os.path.join(snap, 'gate'), gd)
    if os.path.exists(os.path.join(snap, 'update.json')): shutil.copy(os.path.join(snap, 'update.json'), os.path.join(rd, 'update.json'))


def stale_known(U, s, gate_date=None):
    """Forecast sources in the round's scope (gate/timeliness.json, written by the prep) that are stale by a publication date
    the set records itself. The same screen gate-merge and finish run (timeliness.py), before any checker has dated a page."""
    import timeliness as TL
    rd = _rd(U, s); T = _j(os.path.join(rd, 'gate', 'timeliness.json'))
    if not T: return []
    scope = set(T.get('scope_urls') or []); gate_date = gate_date or dt.date.today().isoformat(); out = []; seen = set()
    for lab, src in TL._source_lists(rd):
        if lab == 'supervisor': fl = TL.check_set(json.load(open(os.path.join(rd, 'supervisor.json'))), src, gate_date, scope, {})
        else: fl = [dict(f, src=i) for i, x in enumerate(src, 1) if x.get('url') in scope for f in [TL.screen(x, gate_date, src, None)]
                    if f and not TL.cleared_by_set(rd, x.get('url'), gate_date)]  # Kilian 2026-11-30: no forecaster reruns without asking
        for f in fl:
            if f.get('result') != 'stale_forecast' or (lab, f.get('url')) in seen: continue
            if f.get('published_from') not in KNOWN_DATE: continue  # a title-guessed or checker date: the checkers settle it
            seen.add((lab, f.get('url')))
            out.append(dict(rule='stale-source', where=f"{lab} src {f['src']} {str(f.get('title'))[:90]}",
                            why=f"published {f.get('published')} ({f.get('published_from')}), {f.get('kind')}: {'; '.join(f.get('reasons') or [])}. {f.get('why')}"))
    return out


def preflight(U, s, n, snap):
    """After the round's prep: roll the round back and refuse when a source in scope is already stale by its own date."""
    V = stale_known(U, s)
    if not V: return
    rollback(U, s, snap)
    lines = '\n'.join(f"  [{x['rule']}] {x['where']}: {x['why']}" for x in V)
    agents = sorted({x['where'].split(' ')[0] for x in V if x['where'].startswith('agent_')})
    sys.exit(f'REFUSED (pre-gate self-check, RULES.md 14 / the gate-round cap (gate_rounds.py)): {s} {U}: gate round {n} was NOT started and does not count. {len(V)} forecast source(s) in its '
             f'scope are stale by the publication date the set records, and finish refuses those with no override:\n{lines}\n'
             + (f"Forecaster file(s) {', '.join(agents)}: do NOT rerun them (Kilian 2026-11-30: never without asking him); the modeler puts the current "
                f"copy of each source in the set's own sources (same URL, current `published`, e.g. today's dated consensus pull) and re-points the rows (RULES.md 21). " if agents else '')
             + 'Cite the newer forecast or show the none-newer search (timeliness.py), re-argue what it supported, then run the gate again.')


if __name__ == '__main__':
    import cli_words; cli_words.only('D SYM [--dry]')
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if len(a) < 2: print(__doc__); sys.exit(1)
    U, s = a[0], a[1].upper(); dry = '--dry' in sys.argv
    for l in before(U, s, dry=dry): print(l)
    V = problems(U, s) + (stale_known(U, s) if os.path.exists(os.path.join(_rd(U, s), 'gate', 'timeliness.json')) else [])
    print(json.dumps(dict(symbol=s, round=U, ok=not V, problems=V), indent=1)); sys.exit(1 if V else 0)

"""Zacks basis gap check (Kilian 2026-12-09: "fix any issues with the zacks basis and don't allow any gap to just sit there ever
again"). RULES 19: the gap to Zacks splits into named filed pieces.

For every covered name (data/name_updates.json names, plus any name the nightly logged a bridge for in data/eps_bridge.json),
problems are:
  open        data/zacks_basis.json carries an 'open' note (an unexplained part logged and left: AVGO +0.03..+0.08 sat open from
              2026-11-20 to 12-09). A basis entry may describe its measure; it may not carry an open item.
  unchecked   no basis entry (eps_path flag basis_unchecked): Zacks' measure for the name was never found.
  residual    a reported quarter's Zacks - (engine formula at the quarter's filed tax + conversion items) is not split into named
              pieces (zacks_basis.json quarter row 'named' = [{item, per_share, src}]) to within half a cent (eps_path.CENT, the
              same tolerance as the filed-EPS tie-out). Read from the nightly's data/eps_bridge.json (eps_path.Path.checks rows).
  stale       a covered, unfrozen name whose bridge was never logged (the nightly never checked it).
Frozen names (model_freeze.py) are skipped: no engine run is allowed on them.

check() -> dict(ok, problems, fix). CLI: python3 basis_gap_check.py [--json]; exits 1 on any problem. Run by
routines/nightly_audit.py (morning audit FAIL goes to the coordinator, who posts it in the project chat)."""
import datetime as dt, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
BRIDGE = os.environ.get('EPS_BRIDGE_LOG', os.path.join(HERE, 'data', 'eps_bridge.json'))
BASIS = os.path.join(HERE, 'data', 'zacks_basis.json')
UPDATES = os.path.join(HERE, 'data', 'name_updates.json')


def _load(p, default):
    try: return json.load(open(p))
    except Exception: return default


def check(today=None, bridge=None, basis=None, covered=None, frozen=None):
    import eps_path
    today = dt.date.fromisoformat(today) if today else dt.datetime.now(dt.timezone.utc).date()
    L = _load(BRIDGE, {}) if bridge is None else bridge
    B = _load(BASIS, {}) if basis is None else basis
    if covered is None: covered = set((__import__('shared_json').load(UPDATES, depth=2).get('names') or {}).keys())
    if frozen is None:
        try: import model_freeze; frozen = model_freeze.frozen()
        except Exception: frozen = set()
    P, fix = [], []
    fresh = {}
    for s, e in L.items():
        try: dt.date.fromisoformat(str(e.get('logged_utc', ''))[:10])
        except ValueError: continue
        fresh[s] = e  # Kilian 2026-12-21 "GET RID OF THEM": any logged bridge counts; no age limit
    for s in sorted((set(covered) | set(fresh)) - set(frozen)):
        b = B.get(s)
        co = (b or {}).get('score') == 'company'  # 2026-12-21: company-scored names are checked against the filed company EPS, not Zacks
        zl = 'company-basis' if co else 'Zacks'
        if b and b.get('open'):
            P.append(f"{s}: zacks_basis.json carries an open item: {b['open'][:160]}")
            fix.append(f"{s}: find the filed item(s) behind the gap and add them as conversion items or quarter 'named' pieces; if no filed item can explain it, card Kilian (RULES 19)")
        e = fresh.get(s)
        if e is None:
            P.append(f"{s}: no {zl} bridge ever logged (data/eps_bridge.json {str((L.get(s) or {}).get('logged_utc', 'none'))[:10]})")
            fix.append(f"{s}: run eps_path.path('{s}', hist) (nightly 4f) so the reported quarters are re-checked")
            continue
        qs = e.get('quarters') or {}
        first = qs[sorted(qs)[0]] if qs else {}
        if not b or 'basis_unchecked' in (first.get('flags') or []):
            P.append(f"{s}: Zacks EPS measure never checked (no data/zacks_basis.json entry)")
            fix.append(f"{s}: match Zacks' reported EPS to GAAP and company non-GAAP by quarter and add the entry")
            continue
        if 'perimeter' in (first.get('flags') or []): continue
        bad = eps_path.unexplained(b, first.get('quarters') or [])
        for end, z, r, named, left in bad:
            if left == 'no_basis_row':
                P.append(f"{s} {end[:7]}: reported quarter has no data/zacks_basis.json row (the score figure is missing), so it is not checked"); continue
            if left == 'shares_unread':
                P.append(f"{s} {end[:7]}: not checked: the filed diluted share counts could not be read from SEC when the bridge was logged; re-log it"); continue
            P.append(f"{s} {end[:7]}: {'filed company EPS' if co else 'Zacks'} {z} vs our formula + items leaves {left:+.3f} a share unnamed (residual {r:+.3f}, named {named:+.3f})")
        if bad: fix.append(f"{s}: split each quarter's residual into filed items (fix the model where it leaves one out; quarter one-offs Zacks drops go in the quarter's 'named' list with source)")
    return dict(ok=not P, problems=P, fix=fix)


if __name__ == '__main__':
    r = check()
    if '--json' in sys.argv: print(json.dumps(r, indent=1))
    else:
        print('basis_gap_check: ' + ('ok' if r['ok'] else f"FAIL ({len(r['problems'])})"))
        for p in r['problems']: print(' - ' + p)
    sys.exit(0 if r['ok'] else 1)

"""Every name's driver-model Sheet stays in step with its engine (coordinator brief 2026-12-16, thread "Keep every Sheet in
step with its model": 14 of 16 local Sheets had gone stale because nightly re-marks, the Big-4 capex tie and the one-target
sync re-ran model_engine.py without rebuilding driver_model_SYM.xlsx).

Fix at write (earliest layer): `model_engine.py run U SYM` ends with rebuild(U, SYM) whenever the round has a driver-model
workbook: model_sheet.py build, then model_sheet.py verify (LibreOffice recalculation, Sheet == engine), and records the result
in runs/U/SYM/sheet_sync.json with the engine key (md5 of the supervisor set's engine output). Every caller of the engine
(multiple_remark, stake_marks, buyback_reprice, name_update fix, build scripts) goes through that CLI, so none can skip it.

Google Sheets (RULES 17, Kilian 2026-12-16 "move back to the google sheets if you can do it cheaply now"): push(D) sends every
research round's verified workbook to branch model-sheets of the settings repo; its GitHub job (live/model_sheets.py) imports
each changed one into the name's Google Sheet in place and checks B6/B8 against the engine. No Claude session, no tokens.
The page links data/model_sheets.json (name_update.py link takes only Google Sheets URLs).

  python3 sheet_sync.py rebuild U SYM   build + verify one round's workbook (what model_engine.py run calls)
  python3 sheet_sync.py plan U SYM      the lean in-place Claude Sheet update (~5k tokens): slug, workbook node, file and the exact
                                        applyEdits payload (old tabs = the file's own tab names), so no project read is needed
  python3 sheet_sync.py node U SYM ID   remember the Sheet's workbook node id (found once by a project read) in sheet_route.json
  python3 sheet_sync.py delta U SYM     the cheapest refresh (~2k tokens, no import, no new tabs): the cells that differ between
                                        what the Claude Sheet holds (sheet_live_SYM.xlsx, kept at every link) and the new verified
                                        workbook, as applyEdits writeCells; proven exact first (applied to a copy of the live file,
                                        recalculated in LibreOffice, model_sheet verify == engine). mode "import" when it can't be
  python3 sheet_sync.py applied U SYM URL REV_BEFORE REV_AFTER   after the cell edits landed and B6/B8 checked: link + keep live copy
  python3 sheet_sync.py refresh D       nightly: delta for every Claude Sheet the check flags, in one JSON (routines/NIGHTLY.md 2h4)
  python3 sheet_sync.py push D          send the verified workbooks to the Google Sheets job (nightly step 3, after the re-marks)
  python3 sheet_sync.py check D         every research round on D's page: local workbook verified against today's engine,
                                        and the name's Claude Sheet linked from that engine (nightly step 3; exit 1 on problems)
"""
import glob, hashlib, json, os, subprocess, sys, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); import shared_json


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def engine_key(rd):
    """md5 of the supervisor set's engine output (canonical JSON): the figures the Sheet must reproduce. None without one."""
    s = ((_j(os.path.join(rd, 'model_engine.json'), {}) or {}).get('sets') or {}).get('supervisor')
    if not s: return None
    return hashlib.md5(json.dumps(s, sort_keys=True, default=str).encode()).hexdigest()


def workbook(rd, sym):
    p = os.path.join(rd, f'driver_model_{sym}.xlsx')
    return p if os.path.exists(p) else None


def rebuild(U, sym):
    """Rebuild and verify runs/U/SYM/driver_model_SYM.xlsx from the engine just written. Returns True (verified), False (failed),
    None (no driver-model workbook in this round: nothing to keep in step). Never raises."""
    rd = os.path.join(HERE, 'runs', U, sym)
    if not workbook(rd, sym): return None
    ok, tail = False, ''
    try:
        for cmd in (['model_sheet.py', U, sym], ['model_sheet.py', 'verify', U, sym]):
            r = subprocess.run([sys.executable, *cmd], cwd=HERE, capture_output=True, text=True, timeout=900)
            tail = '\n'.join([x for x in (r.stdout + r.stderr).splitlines() if x.strip()][-6:])
            if r.returncode: break
        else: ok = True
    except Exception as e: tail = f'{type(e).__name__}: {e}'[:400]
    return record(U, sym, ok, tail)


def record(U, sym, ok, tail=''):
    """Write runs/U/SYM/sheet_sync.json: the engine key the workbook was built from and whether it verified."""
    rd = os.path.join(HERE, 'runs', U, sym)
    json.dump(dict(round=U, symbol=sym, engine_key=engine_key(rd), verified=bool(ok), verify_tail=str(tail)[-800:],
                   at=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')), open(os.path.join(rd, 'sheet_sync.json'), 'w'), indent=1)
    return bool(ok)


def _linked(sym):
    """(round, sheet_route.json) of the name's Claude Sheet's latest link (data/model_sheets.json), or (None, None)."""
    g = shared_json.load(os.path.join(HERE, 'data', 'model_sheets.json'))
    for U in sorted(g, reverse=True):
        u = (g[U] or {}).get(sym)
        if u and u.startswith(('https://claude.ai/artifact/', 'https://claude.ai/code/artifact/')):
            return U, _j(os.path.join(HERE, 'runs', U, sym, 'sheet_route.json'), {}) or {}
    return None, None


GOOGLE = 'https://docs.google.com/spreadsheets/d/'
REPO = 'https://github.com/kiliantaylor/portfolio-management-settings'


def _google(sym):
    """(round, url) of the name's latest Google Sheets link in data/model_sheets.json, or (None, None)."""
    g = shared_json.load(os.path.join(HERE, 'data', 'model_sheets.json'))
    for U in sorted(g, reverse=True):
        u = (g[U] or {}).get(sym)
        if u: return (U, u) if u.startswith(GOOGLE) else (None, None)
    return None, None


def push(D):
    """Send every research round's verified workbook (current engine) to branch model-sheets; the GitHub job imports the changed
    ones into their Google Sheets. Returns the problems (unverified builds, the job's last failures). Never raises on git errors."""
    import one_target, model_freeze, shutil, tempfile
    fz, P, idx = model_freeze.frozen(), [], {}
    tmp = tempfile.mkdtemp(); ms = os.path.join(tmp, 'ms')
    git = lambda *c, cwd=ms: subprocess.run(['git', '-c', 'user.name=nightly', '-c', 'user.email=noreply@anthropic.com', *c], cwd=cwd, capture_output=True, text=True)
    if git('clone', '-q', '--depth', '1', '-b', 'model-sheets', REPO, ms, cwd=tmp).returncode:
        os.makedirs(ms); git('init', '-q'); git('checkout', '-q', '--orphan', 'model-sheets')
    st = _j(os.path.join(ms, 'state.json'), {}) or {}
    P += [f"{k}: Google Sheet import failed last run: {v.get('error') or ('B6/B8 ' + str([v.get('B6'), v.get('B8')]) + ' vs engine ' + str(v.get('want')))}"
          for k, v in sorted(st.items()) if not v.get('ok')]
    for s, (rd, _rl) in sorted(one_target._rounds(D).items()):
        if s in fz or not workbook(rd, s): continue
        U = os.path.basename(os.path.dirname(rd)); key = engine_key(rd); ss = _j(os.path.join(rd, 'sheet_sync.json'), {}) or {}
        LU, url = _google(s)
        if not url: continue
        if ss.get('engine_key') != key or not ss.get('verified'): P.append(f'{s}: workbook not verified against the current engine; not sent'); continue
        eng = _j(os.path.join(rd, 'model_engine.json'), {}) or {}
        shutil.copyfile(workbook(rd, s), os.path.join(ms, f'{s}.xlsx'))
        idx[s] = dict(google_id=url[len(GOOGLE):].split('/')[0], file=f'{s}.xlsx', round=U, engine_key=key,
                      model_target=eng.get('model_target'), research_target=eng.get('model_fair_value'))
    json.dump(idx, open(os.path.join(ms, 'index.json'), 'w'), indent=1, sort_keys=True)
    os.makedirs(os.path.join(ms, '.github', 'workflows'), exist_ok=True)
    yml = None  # the job's workflow lives on the branch (pushed branches run their own workflow); its source is main's live/
    g2 = os.path.join(tmp, 'main')
    if not git('clone', '-q', '--depth', '1', '--filter=blob:none', '--sparse', REPO, g2, cwd=tmp).returncode:
        git('sparse-checkout', 'set', 'live', cwd=g2); yp = os.path.join(g2, 'live', 'model_sheets.yml')
        if os.path.exists(yp): yml = open(yp).read()
    if yml: open(os.path.join(ms, '.github', 'workflows', 'model_sheets.yml'), 'w').write(yml)
    git('add', '-A')
    if git('diff', '--cached', '--quiet').returncode:
        git('commit', '-qm', f'models {D}')
        pr = git('push', '-q', REPO, 'HEAD:model-sheets')
        if pr.returncode: P.append(f'push to model-sheets failed: {(pr.stderr or pr.stdout)[-300:]}'); idx = {}
    for s, e in idx.items():  # sent: record the engine key the Google Sheet will hold
        f = os.path.join(HERE, 'runs', e['round'], s, 'sheet_sync.json'); d = _j(f, {}) or {}
        if d.get('engine_key') == e['engine_key']: d['pushed_key'] = e['engine_key']; json.dump(d, open(f, 'w'), indent=1)
    shutil.rmtree(tmp, ignore_errors=True)
    return P


def problems(D):
    import one_target, model_freeze
    P, fz = [], model_freeze.frozen()
    for s, (rd, _rl) in sorted(one_target._rounds(D).items()):
        if s in fz: continue
        U = os.path.basename(os.path.dirname(rd)); key = engine_key(rd)
        if not key or not workbook(rd, s): continue
        ss = _j(os.path.join(rd, 'sheet_sync.json'), {}) or {}
        if ss.get('engine_key') != key: P.append(f'{s}: local Sheet runs/{U}/{s}/driver_model_{s}.xlsx not rebuilt from the current engine: python3 sheet_sync.py rebuild {U} {s}')
        elif not ss.get('verified'): P.append(f'{s}: local Sheet runs/{U}/{s}/driver_model_{s}.xlsx FAILS verify against the engine: {ss.get("verify_tail", "")[-200:]}')
        LU, url = _google(s)
        if not url: P.append(f'{s}: no Google Sheet linked (RULES 17): create it once and `name_update.py link {U} {s} URL`')
        elif ss.get('pushed_key') != key: P.append(f'{s}: current engine not yet sent to its Google Sheet: python3 sheet_sync.py push {D}')
    return P


def node(sym):
    """The workbook node id of the name's Claude Sheet, from any round's sheet_route.json that recorded it, else None."""
    for f in sorted(glob.glob(os.path.join(HERE, 'runs', '*', sym, 'sheet_route.json')), reverse=True):
        n = (_j(f, {}) or {}).get('node')
        if n: return n
    return None


MAX_CELLS, MAX_EDITS = 1500, 60  # one applyEdits holds <= 64 edits (Claude Sheets); more changed cells than this: a full import


def live_copy(rd, sym): return os.path.join(rd, f'sheet_live_{sym}.xlsx')


def _cell_json(v):
    if v is None: return None
    if isinstance(v, bool) or isinstance(v, (int, float)): return v
    if isinstance(v, dt.datetime):
        return {'date': v.date().isoformat()} if (v.hour, v.minute, v.second) == (0, 0, 0) else {'dateTime': v.isoformat(timespec='seconds')}
    if isinstance(v, dt.date): return {'date': v.isoformat()}
    s = str(v)
    return s if s.startswith('=') else "'" + s  # a leading ' keeps text as text (never re-read as a number or date)


def delta(U, sym):
    """Changed cells live -> new as writeCells edits (row runs), proven on a copy. dict(mode='cells'|'import'|'none', ...)."""
    import openpyxl, shutil, tempfile
    import model_sheet
    rd = os.path.join(HERE, 'runs', U, sym); new_p = os.path.join(rd, f'driver_model_{sym}.xlsx'); live_p = live_copy(rd, sym)
    ss = _j(os.path.join(rd, 'sheet_sync.json'), {}) or {}
    if ss.get('engine_key') != engine_key(rd) or not ss.get('verified'): return dict(mode='rebuild', why=f'run sheet_sync.py rebuild {U} {sym} first')
    if not os.path.exists(live_p): return dict(mode='import', why='no copy of what the Claude Sheet holds (first lean refresh): full import, then link keeps it')
    A, B = openpyxl.load_workbook(live_p), openpyxl.load_workbook(new_p)
    if A.sheetnames != B.sheetnames: return dict(mode='import', why='tabs differ')
    changed = []
    for name in B.sheetnames:
        a, b = A[name], B[name]
        for r in range(1, max(a.max_row, b.max_row) + 1):
            for c in range(1, max(a.max_column, b.max_column) + 1):
                ca, cb = a.cell(r, c), b.cell(r, c)
                if cb.value is not None and ca.number_format != cb.number_format: return dict(mode='import', why=f'number format changed at {name}!{cb.coordinate}')
                if ca.value != cb.value: changed.append((name, r, c, cb.value))
    if not changed: return dict(mode='none', why='the Claude Sheet already holds every cell')
    if len(changed) > MAX_CELLS: return dict(mode='import', why=f'{len(changed)} cells changed')
    # prove it: the live copy with exactly these cells written, recalculated, ties to the engine
    tmp = tempfile.mkdtemp(); probe = os.path.join(tmp, f'driver_model_{sym}.xlsx'); shutil.copyfile(live_p, probe)
    P = openpyxl.load_workbook(probe)
    for name, r, c, v in changed: P[name].cell(r, c).value = v
    P.save(probe)
    import io, contextlib
    out = io.StringIO()
    with contextlib.redirect_stdout(out): ok = model_sheet.verify(U, sym, probe)
    shutil.rmtree(tmp, ignore_errors=True)
    if not ok: return dict(mode='import', why='cell edits alone do not reproduce the engine: ' + out.getvalue()[-300:])
    from openpyxl.utils import get_column_letter as L
    edits, run = [], None
    for name, r, c, v in changed + [(None, 0, 0, None)]:  # contiguous cells in a row go in one writeCells
        if run and name == run[0] and r == run[1] and c == run[2] + len(run[3]): run[3].append(_cell_json(v)); continue
        if run: edits.append(dict(kind='writeCells', sheet=run[0], topLeft=f'{L(run[2])}{run[1]}', rows=[run[3]]))
        run = [name, r, c, [_cell_json(v)]] if name else None
    updates = [edits[i:i + MAX_EDITS] for i in range(0, len(edits), MAX_EDITS)]
    eng = _j(os.path.join(rd, 'model_engine.json'), {}) or {}
    return dict(mode='cells', cells=len(changed), updates=updates, check=dict(B6=round(eng.get('model_target', 0), 2), B8=round(eng.get('model_fair_value', 0), 2)),
                proven='applied to a copy of the live file and recalculated: model_sheet verify OK')


def plan(U, sym):
    import openpyxl
    rd = os.path.join(HERE, 'runs', U, sym); LU, rt = _linked(sym); url = (rt or {}).get('sheet') or ''
    tabs = openpyxl.load_workbook(os.path.join(rd, f'driver_model_{sym}.xlsx'), read_only=True).sheetnames
    edits = [dict(kind='deleteSheet', sheet=t) for t in tabs] + [dict(kind='renameSheet', sheet=f'{t} 2', name=t) for t in tabs]
    eng = (_j(os.path.join(rd, 'model_engine.json'), {}) or {})
    return dict(slug=url.rstrip('/').split('/')[-1], node=node(sym), xlsx=os.path.join(rd, f'driver_model_{sym}.xlsx'),
                check=dict(B6=round(eng.get('model_target', 0), 2), B8=round(eng.get('model_fair_value', 0), 2)),
                note='if the import names tabs other than "<tab> 2" for these, use its nameInTheFile list instead', edits=edits)


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == 'delta':
        r = delta(a[1], a[2].upper()); n = node(a[2].upper()); LU, rt = _linked(a[2].upper())
        r.update(slug=((rt or {}).get('sheet') or '').rstrip('/').split('/')[-1], node=n, url=(rt or {}).get('sheet'), base=(rt or {}).get('revision_after')); print(json.dumps(r)); sys.exit(0)
    if len(a) == 2 and a[0] == 'refresh':  # nightly: one compact list of what each flagged Claude Sheet needs
        import one_target
        out = {}
        for s, (rd, _rl) in sorted(one_target._rounds(a[1]).items()):
            if not any(p.startswith(s + ':') and 'Claude Sheet' in p for p in problems(a[1])): continue
            U = os.path.basename(os.path.dirname(rd)); r = delta(U, s); LU, rt = _linked(s)
            out[s] = dict(r, round=U, node=node(s), url=(rt or {}).get('sheet'), base=(rt or {}).get('revision_after'))
        print(json.dumps(out)); sys.exit(0)
    if len(a) == 6 and a[0] == 'applied':
        s = a[2].upper(); r = subprocess.run([sys.executable, 'name_update.py', 'link', a[1], s, a[3], '--rev-before', a[4], '--rev-after', a[5]], cwd=HERE, capture_output=True, text=True)
        print((r.stdout + r.stderr).strip()[-400:]); sys.exit(r.returncode)
    if len(a) == 3 and a[0] == 'plan': print(json.dumps(plan(a[1], a[2].upper()))); sys.exit(0)
    if len(a) == 4 and a[0] == 'node':
        f = os.path.join(HERE, 'runs', a[1], a[2].upper(), 'sheet_route.json'); b = open(f).read(); d = json.loads(b); d['node'] = a[3]
        open(f, 'w').write(json.dumps(d, indent=1) + ('\n' if b.endswith('\n') else '')); print('node recorded'); sys.exit(0)
    if len(a) == 3 and a[0] == 'rebuild':
        r = rebuild(a[1], a[2].upper()); print('SHEET', a[2].upper(), {True: 'VERIFIED', False: 'VERIFY FAILED', None: 'none in round'}[r]); sys.exit(1 if r is False else 0)
    elif len(a) == 2 and a[0] == 'push':
        P = push(a[1]); print('\n'.join(P) or 'OK: every Google Sheet sent its current engine'); sys.exit(1 if P else 0)
    elif len(a) == 2 and a[0] == 'check':
        P = problems(a[1]); print('\n'.join(P) or 'OK: every Sheet holds its current engine'); sys.exit(1 if P else 0)
    print(__doc__); sys.exit(1)

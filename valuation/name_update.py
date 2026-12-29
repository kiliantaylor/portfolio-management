"""Marginal work on a researched name: one entry point for a model update instead of a full run (Kilian 2026-10-21 21:10Z:
"figure out an easier way to do marginal work on names that we have already researched").

Actuals: `start` runs xbrl_actuals.py roll, so the reported quarters of every XBRL-mapped driver land in the copied set by
script (with their filings) before the modeler starts; the modeler judges forward values and the unmapped drivers.

Triggers: a print (held names via routines/earnings_rerun_check.py; unheld names from `queue`), material news, or a pick from
the nightly swap check (market_color/beats_check.py). Each update runs in its own small, fresh thread.

  python3 name_update.py queue [D]                 researched unheld names with results filed since their research, with their
                                                   swap-check standing (beat / near miss / out of reach / gated)
  python3 name_update.py start SYM [U] [--why TEXT] [--mode update|build|full] [--thread ID]
                                                   sets up runs/U/SYM as an update round (U = newest priors date for SYM):
                                                   copies the base round's agent files and supervisor.json, writes a fresh SEC
                                                   fact pack, update.json and brief_update.md (agents/name_update.md) for ONE
                                                   modeler agent, and marks the name pending in data/name_updates.json
  (start refuses a defense, financials or removed name, universe.py, without --why, logged)
  (gate and finish both refuse while forecast_lint.py finds a year set to the guide or guide x usual beat without a complete
   guide_use declaration, a back-solved driver, a trend-only path or a period carried forward from past periods (last quarter x
   a past ratio, a level held from a past period: Kilian 2026-11-17); a declared guide use is a flag in finish's output and
   cards; a wrong hit passes only by `forecast_lint.py override U SYM KEY --why`, logged)
  (gate and finish also refuse while judgment_check.py finds a judgment-based driver/input without its evidence-based
   alternatives sized by the engine, an alternative over 5% that is not carded, or a card whose fv_effect_pct is not
   engine-sized; no override (--why-judgment removed, Kilian 2026-11-25). finish prints judgment_statement for the reply)
  python3 name_update.py gate U SYM [--why TEXT]   ONE full checker round per update (RULES 56, Kilian 2026-12-14): one agent per
                                                   gate/brief_shard_N.md + gate/brief_text*.md, `run_digest.py gate-merge U SYM`,
                                                   agents/gate_fix.md once; then `gate` again = the CODE CHECK: no agent (Kilian 2026-12-29:
                                                   one round and done), code holds the fixes (gate_rounds.code_check): what stays
                                                   open goes to Kilian as cards or his gate_accept
                                                   (Kilian's card / message picks never trigger a round, Kilian 2026-11-22: apply them,
                                                   re-size, sweep, gate_accept.py the carded rows quoting him, then finish; the gate-round cap (gate_rounds.py))
  python3 name_update.py finish U SYM          NO override of any check (Kilian 2026-11-25: "there is absolutely no bypass permitted"); refuses a shared driver (driver_models/shared/) that differs from its file; model_engine.py run + combine.py --research U, compares with the base value,
                                                   marks the update done, builds + verifies the model Sheet (`sheet`)
                                                   and prints the remaining finish steps (Sheet upload + `link` among them)
  python3 name_update.py fixcheck U SYM BUILD[,BUILD]  every refusal the fix would meet, no engine, round restored; run it FIRST,
                                                   before any pick re-check of the build (pick_check brief refuses until clean)
  python3 name_update.py fix U SYM BUILD.py [args]  scoped finish for a narrow fix on a gated round (RULES.md 28, scoped_finish.py): runs BUILD,
                                                   refuses only on findings new with or touching the change (rows, items, cards, sources,
                                                   changed paths) plus the whole-model checks; older open problems become info flags; a refusal
                                                   undoes the build. Then the finish steps as `finish` (engine, combine, Sheet, state)
  (gate, finish and fix refuse while a figure in a new source (fix: one the build adds, names by URL or quotes) is not traced in
   supervisor.json source_trace to every driver it bears on, changed or with a reason showing the model's number: source_trace.py, RULES 7)
  python3 name_update.py sheet U SYM               model_sheet.py build and verify (LibreOffice vs model_engine.json) for round U;
                                                   writes runs/U/SYM/sheet_upload_brief.md: the thread imports the verified xlsx into
                                                   the name's existing Claude Sheet in place (agents/claude_sheet_upload.md)
  python3 name_update.py link U SYM URL [--rev-before N --rev-after N]  records the uploaded Claude Sheet (claude.ai/artifact URL; Google refused since 2026-11-24) in data/model_sheets.json under U (the page's link)
  (gate and finish refuse while a transcript source in supervisor.json lacks `speakers` for a figure the set takes from it, or
   uses an analyst's figure as the company's: speaker.py refuse_set, RULES.md 15, Kilian 2026-11-23)
  (gate also refuses while pregate_diff.py finds a row or prose line still showing an old value of a moved number, neither
   fixed nor explained (pregate_diff.py explain, per row); no blanket bypass (--why-pregate removed, Kilian 2026-11-25). Kilian 2026-11-20)

Every model update rebuilds the model Sheet (Kilian 2026-11-09: "so when i ask for a model update you're not updating the
sheet?"): before this, only REFRESH 2e full runs built one, and six held names' Sheets lagged their live rounds.

Modes. update: the base round has a gate-clean model set (combine.model_leg; a driver model on every current name); the modeler
changes only what the new information moves and lists the changed rows, and the gate checks those rows plus guidance_check. build: no
model set yet (most names researched before 2026-10-19); the modeler writes one deep reconciled set from the base round's cited work
plus the new quarter, and the gate checks the whole set. Build mode is refused on a full round dated from combine.OWN_MODEL_FROM
(2026-11-30, RULES.md 26): such a run builds its own model. full: no gate-clean research, a non-reliance notice (8-K item 4.02)
since the base round; `start` stops and says so (Kilian picks full runs on a card). A last full run older than FULL_AFTER_DAYS
is only a flag of the update, never a stop (Kilian 2026-12-21 on unsourced age windows: "stuff you made up"). A name with a driver model (driver_model(): its newest gate-clean set has `drivers`) is never sent to a full
run (Kilian 2026-11-04: "there should be no more full rebuilds for names with driver models now that's the point"): its age
a non-reliance notice and no full run at all become flags of the update, and `--mode full` is refused.
An update round is a research round like any other (combine.py picks the newest gate-clean one; its update.json marks it), so
the nightly re-mark uses it from then on. Its Platt shift is computed at U's spot, as for any new round. The forecasters'
distribution is the base round's, re-centred on the new model target (combine.py MODEL_LEG_RECENTRE).
Flags (the old escalation triggers of the post-earnings rule, Kilian 2026-10-21 14:55Z): research target (12m) moves more than ~10%,
guidance withdrawn or far outside its range, a move over 2x the implied one or near the thesis break, structural news.
`finish` flags the first mechanically; the modeler records the rest in update.json `flags` (older rounds: `escalate`).
Driver-model names: a flag is handled inside the update (every driver re-checked against it; a structural change gets new or
replaced drivers on Kilian's driver-set card, then the update finishes on the approved set), never by a full run. Names
without a driver model: a flag puts a card to Kilian on whether to full-run."""
import concurrent.futures as cf, datetime as dt, glob, json, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.path.join(HERE, 'runs'); ST = os.path.join(HERE, 'data', 'name_updates.json')
FULL_AFTER_DAYS = 90; ESCALATE_FV = 0.10
sys.path.insert(0, HERE); import settings_repo, shared_json
J = lambda p: json.load(open(p))
now = lambda: dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def _state():
    st = shared_json.load(ST); st.setdefault('names', {}); st.setdefault('history', []); return st


def _save(st): shared_json.save(st, strict=True)  # only this command's entries, so a save from another thread is never lost (2026-12-22)


def is_update(d, s): return os.path.exists(os.path.join(RUNS, d, s, 'update.json'))


def rounds(s, before=None):
    """Gate-clean research rounds (supervisor.json + clean citation audit), oldest first."""
    import combine
    ds = sorted(f.split('/')[-3] for f in glob.glob(os.path.join(RUNS, '*', s, 'supervisor.json')))
    return [d for d in ds if (before is None or d < before) and combine.citation_gate(d, s)]


def base_fv(d, s):
    """(research target (12m), source) of a round: the engine's reconciled value when the round has a model set (driver model, or the deprecated standard model on old rounds), else the supervisor's."""
    import combine
    sm, _ = combine.model_leg(d, s, combine.citation_gate(d, s))
    if sm: return sm['model_fair_value'], sm.get('kind', 'standard_model').replace('_', ' ')
    fv = (J(os.path.join(RUNS, d, s, 'supervisor.json')).get('fair_value') or {}).get('value')
    return fv, 'supervisor research target (12m)'


def filings_since(s, d):
    """Results and other material filings dated after D (SEC submissions feed): [{form, filed, items, url}]."""
    import secfacts
    try:
        _, cik = secfacts.cik_of(s); r = secfacts.submissions(cik)['filings']['recent']
    except Exception as e: return [dict(form='?', filed='', items='', url='', note=f'SEC feed failed: {str(e)[:100]}')]
    out = []
    for i, fm in enumerate(r['form']):
        if r['filingDate'][i] <= d: continue
        it = (r.get('items') or [''] * len(r['form']))[i] or ''
        if fm in ('10-Q', '10-K', '20-F', '40-F', '6-K') or (fm == '8-K' and any(x in it for x in ('2.02', '4.02', '5.02', '1.01', '2.01'))):
            out.append(dict(form=fm, filed=r['filingDate'][i], items=it, url=secfacts.folder(cik, r['accessionNumber'][i]) + r['primaryDocument'][i]))
    return sorted(out, key=lambda x: x['filed'])


def _set_of(d, s):
    """The reconciled set of round D (supervisor.json model.reconciled_inputs, else model_backfill/), or {}."""
    for f in (os.path.join(RUNS, d, s, 'supervisor.json'), os.path.join(RUNS, d, s, 'model_backfill', 'supervisor.json')):
        try: ri = (J(f).get('model') or {}).get('reconciled_inputs')
        except Exception: ri = None
        if isinstance(ri, dict): return ri
    return {}


def driver_model(s, before=None, rs=None):
    """Date of the newest gate-clean round whose set is driver-led (has `drivers`), else None. Such a name never gets a
    full run again (Kilian 2026-11-04): every trigger becomes a flag inside a model update."""
    rs = rounds(s, before=before) if rs is None else rs
    return rs[-1] if rs and _set_of(rs[-1], s).get('drivers') else None


def mode_for(s, U, fl):
    """(mode, reason, flags). Driver-model names always get 'update'; what would have sent them to a full run is a flag."""
    rs = rounds(s, before=U)
    if not rs: return 'full', 'no gate-clean research round before the update date', []
    dm = driver_model(s, rs=rs); flags = []
    full = [d for d in rs if not is_update(d, s)]
    age = (dt.date.fromisoformat(U) - dt.date.fromisoformat(full[-1])).days if full else None
    nr = any(f['form'] == '8-K' and '4.02' in f['items'] for f in fl)
    if nr:
        why = 'non-reliance notice (8-K item 4.02) since the base round: the research is suspect'
        if not dm: return 'full', why, flags
        flags.append(why + ': reload every restated reported quarter and base row from the restated filings')
    if age is None:  # no gate-clean full run at all: evidence, not age
        why = 'no gate-clean full run'
        if not dm: return 'full', why, flags
        flags.append(why + ': driver model, so no full run; re-check every driver and every projected year against new evidence')
    elif age > FULL_AFTER_DAYS:  # age alone never stops a run (Kilian 2026-12-21: unsourced windows are "stuff you made up")
        flags.append(f'last full run {full[-1]} is {age} days old (past the unsourced {FULL_AFTER_DAYS}-day guide; a note, not a stop): '
                     're-check every driver and every projected year against new evidence')
    if dm: return 'update', f'base {rs[-1]} is a driver model (no full runs: Kilian 2026-11-04)', flags
    import combine
    sm, why = combine.model_leg(rs[-1], s, 'clean')
    return ('update', f"base {rs[-1]} has a gate-clean {sm['kind'].replace('_', ' ')}", flags) if sm else ('build', f'base {rs[-1]}: {why}', flags)


def own_model_refusal(m, base, base_is_update):
    """RULES.md 26 (Kilian 2026-11-30): a full run dated from combine.OWN_MODEL_FROM builds its own model; build mode on it
    (a separate modeler writing the model the run left out) is refused, with no override. Older full runs still build."""
    import combine
    if m == 'build' and not base_is_update and base >= combine.OWN_MODEL_FROM:
        return (f'REFUSED (new-name-own-model): base {base} is a full run from {combine.OWN_MODEL_FROM} on; it builds its own driver model '
                'and distribution in its supervisor pass (RULES.md 26, Kilian 2026-11-30), never a build-mode modeler. Finish the full run instead.')
    return None


def queue(D):
    import active_names as an, book
    held = {p['symbol'] for p in book.load().get('positions') or [] if p.get('shares')}
    reach = an._reach(D, an.universe(D)); st = _state()
    bc = {}
    for f in sorted(glob.glob(os.path.join(os.path.dirname(HERE), 'market_color', 'beats_check', '*.json')), reverse=True):
        if os.path.basename(f)[:-5] <= D: bc = J(f); break
    rows = {r['sym']: r for r in bc.get('candidates') or []}
    out = []; names = [s for s in sorted(an.universe(D)) if s not in held]
    look = lambda s: (lambda rs: (rs, filings_since(s, rs[-1]) if rs else []))(rounds(s))
    with cf.ThreadPoolExecutor(4) as ex: found = dict(zip(names, ex.map(look, names)))   # source: 4 cores, speed only
    for s in names:
        rs, fl = found[s]
        if not rs: continue
        err = [f['note'] for f in fl if f.get('note')]
        fl = [f for f in fl if not f.get('note') and (f['form'] != '8-K' or '2.02' in f['items'] or '4.02' in f['items'])]
        if not fl and not err: continue
        dl, bd = reach.get(s, (None, None)); r = rows.get(s) or {}
        tag = ('beat' if r.get('beats_all_planned') else 'near miss' if dl is not None and dl > 0
               else 'gated' if s in reach and dl is None else 'out of reach')
        out.append(dict(symbol=s, research=rs[-1], filed=[f"{f['form']} {f['filed']}" + (f" items {f['items']}" if f['items'] else '') for f in fl],
                        sharpe_delta=dl, swap_check=bd, standing=tag, pending=(st['names'].get(s) or {}).get('status') == 'pending', **(dict(sec_error=err[0]) if err else {})))
    order = ['beat', 'near miss', 'gated', 'out of reach']
    out.sort(key=lambda x: (order.index(x['standing']), -(x['sharpe_delta'] if x['sharpe_delta'] is not None else -9)))
    print(json.dumps(dict(as_of=D, swap_check=bc.get('as_of'), note='contenders = beat + near miss (raises book Sharpe, but less than the planned adds)',
                          names=out), indent=1))


def set_as_of(U, s):
    """Kilian 2026-11-23 ('why would i not move to the update date'): an update round values the name from its own date U, so the
    copied supervisor.json gets as_of U (12m horizon U + 1 year in model_engine). as_of is outside set_hash, so gates stay valid."""
    import datetime as _dt
    f = os.path.join(RUNS, U, s, 'supervisor.json')
    if not os.path.exists(f): return None
    d = J(f); old = d.get('as_of')
    if old == U: return None
    d['as_of'] = U
    if 'horizon' in d: d['horizon'] = (_dt.date.fromisoformat(U) + _dt.timedelta(days=365)).isoformat()
    json.dump(d, open(f, 'w'), indent=1)
    return old


def start(s, U=None, why='', mode=None, thread=None):
    import model_freeze; model_freeze.check(s, 'name_update.py start')
    import secfacts, prep_briefs
    import universe, guards
    if universe.reason(s): guards.need_why('universe', why, universe.reason(s) + ' (universe.py)', symbol=s)
    st = _state()
    if (st['names'].get(s) or {}).get('status') == 'pending': sys.exit(f"{s}: an update is already pending ({st['names'][s]})")
    if not U:
        ds = sorted(os.path.basename(os.path.dirname(f)) for f in glob.glob(os.path.join(HERE, 'priors', '*', f'{s}.json')))
        if not ds: sys.exit(f'{s}: no priors; run `python3 market_dist.py {s}` first')
        U = ds[-1]
    if not os.path.exists(os.path.join(HERE, 'priors', U, f'{s}.json')): sys.exit(f'{s}: no priors/{U}/{s}.json; run `python3 market_dist.py {s}` now (in market hours it writes the latest quote; never wait for the close: RULES 33)')
    rs = rounds(s, before=U)
    if not rs: sys.exit(f'{s}: no gate-clean research before {U}: needs a full run')
    B = rs[-1]; fl = filings_since(s, B)
    m, reason, flags0 = mode_for(s, U, fl)
    if mode == 'full' and driver_model(s, rs=rs): sys.exit(f'{s}: has a driver model: no full runs (Kilian 2026-11-04); run an update and carry the trigger as a flag')
    if not mode and not fl and m == 'update' and driver_model(s, rs=rs):  # the short route is taken by itself (RULES 28; Kilian 2026-12-29: "YOU ARE CLEARLY NOT USING THE NARROW FIX EXEMPTION")
        print(f'{s}: SHORT ROUTE. No results or material filing since round {B}, so no new round is opened: change the live one. Write the change as a build script and run `python3 {HERE}/name_update.py fix {B} {s} BUILD.py`, or edit '
              f'runs/{B}/{s}/supervisor.json and run `finish {B} {s}`: both check only what the change touches, and a change under 0.5% of the research target (12m) needs no reader. A full refresh on a new date: --mode update.'); return
    if mode: m, reason = mode, f'set by hand (computed: {m}, {reason})'
    if m == 'full': sys.exit(f'{s}: full run needed: {reason}. No driver model yet: put a card to Kilian on whether to full-run.')
    _om = own_model_refusal(m, rs[-1], is_update(rs[-1], s))
    if _om: sys.exit(f'{s}: {_om}')
    bd, rd = os.path.join(RUNS, B, s), os.path.join(RUNS, U, s); os.makedirs(rd, exist_ok=True)
    if os.path.exists(os.path.join(rd, 'supervisor.json')) and not is_update(U, s): sys.exit(f'{rd} already holds a research round')
    for f in glob.glob(os.path.join(bd, 'agent_*.json')) + [os.path.join(bd, x) for x in ('supervisor.json', 'playbook.json', 'peers.json', 'peers.md')]:
        if os.path.exists(f): shutil.copy(f, rd)
    set_as_of(U, s)
    try:  # Kilian 2026-11-25: a registered rule driver (NVDA supply_floor) is computed by code from the first step of the update
        import rule_drivers; r_ = rule_drivers.install(U, s)
        if r_: print(f'{s}: rule drivers installed on the copied set: {json.dumps(r_)} (run judgment_check.py size before the gate)')
    except Exception as e: print(f'{s}: rule drivers not installed ({type(e).__name__}: {str(e)[:120]}); the pre-gate self-check retries')
    if os.path.isdir(os.path.join(bd, 'model_backfill')): shutil.copytree(os.path.join(bd, 'model_backfill'), os.path.join(rd, 'base_backfill'), dirs_exist_ok=True)
    try:
        fp = secfacts.build(s); json.dump(fp, open(f'{rd}/facts.json', 'w'), indent=1); open(f'{rd}/facts.md', 'w').write(secfacts.to_md(fp))
    except Exception as e: print(f'{s}: no fact pack ({str(e)[:100]}); the modeler reads the filings directly')
    pb, _ = prep_briefs.playbook(s)
    fv, fvs = base_fv(B, s)
    u = dict(symbol=s, update_date=U, base=B, mode=m, mode_reason=reason, trigger=why or 'unspecified', playbook=pb, base_fair_value=fv,
             base_fair_value_source=fvs, filings_since_base=fl, created_utc=now(), changed_inputs=[], what_changed='',
             driver_model=bool(driver_model(s, rs=rs)), flags=list(flags0))
    json.dump(u, open(f'{rd}/update.json', 'w'), indent=1)
    xa = None  # Kilian 2026-10-28: reported actuals for the drivers land by script (xbrl_actuals.py), the modeler only judges forward values
    try:
        import xbrl_actuals; xa = xbrl_actuals.roll(U, s)
    except Exception as e: print(f'{s}: XBRL actuals not pulled ({str(e)[:120]}); the modeler takes the actuals from the filings')
    xat = ('none: no driver set, no mapped driver, or the pull failed; take every actual from the filings' if not xa else
           f"actuals on {', '.join(xa['scripted']) or 'none'}; first projected year re-set from new quarters on {', '.join(xa['rolled']) or 'none'}")
    t = open(os.path.join(HERE, 'agents', 'name_update.md')).read().split('\n---\n', 1)[1]
    flt = '\n'.join(f"  - {f['form']} filed {f['filed']}" + (f" (items {f['items']})" if f['items'] else '') + f": {f['url']}" for f in fl) or '  - (none found in the SEC feed; check the company IR page)'
    kv = dict(SYMBOL=s, BASE=B, BASE_DIR=bd, DIR=rd, UPDATE_DATE=U, MODE=m, TRIGGER=why or 'unspecified', PLAYBOOK=pb or 'none (general model_inputs rules)',
              FILINGS=flt, VAL_DIR=HERE, XBRL_ACTUALS=xat, BASE_FV=f'{fv:.2f} ({fvs})' if isinstance(fv, (int, float)) else 'n/a',
              START_FLAGS='; '.join(flags0) or 'none', PROJECT_RULES=__import__('project_rules').text(task='model'))
    for k, v in kv.items(): t = t.replace('{{' + k + '}}', str(v))
    if xa: t += ('\n\n## Reported figures against the newest filings (xbrl_actuals.py, 2026-12-25)\nSet each DIFFERS row to the filed figure, or say in its derivation why '
                 'the set keeps its own (a non-GAAP or restated basis). A NOTE row that names a newer filing is rolled to that filing.\n' + xa['reported'] + '\n')
    t += __import__('shared_inputs').brief(s)  # Kilian 2026-11-23: other names' gate-clean paths this set uses (hs_capex ...)
    t += __import__('shared_markets').brief(s)  # Kilian 2026-12-16: shared market figures (one market, one number)
    t += __import__('minor_drivers').brief(s, J(f'{rd}/supervisor.json'))  # Key drivers doc, Dec 20: minor drivers on guidance or a light build, no full build
    t += __import__('option_read').waiting_brief(J(f'{rd}/supervisor.json'))  # RULES 51 (i): calls that wait for new evidence
    open(f'{rd}/brief_update.md', 'w').write(t)
    st['names'][s] = dict(status='pending', update_date=U, base=B, mode=m, trigger=why or 'unspecified', thread=thread, started_utc=now())
    _save(st)
    print(json.dumps(dict(symbol=s, update_date=U, base=B, mode=m, because=reason, flags=flags0, playbook=pb, base_fair_value=fv, filings=len(fl),
                          next=[f'one agent (fresh context) on {rd}/brief_update.md',
                                f'python3 {HERE}/name_update.py gate {U} {s}', f'python3 {HERE}/name_update.py finish {U} {s}']), indent=1))


def refuse_backups(step, rd=None):
    """RULES 34 (Kilian 2026-11-30: "stop making unnecessary backups"): no backup copies; git is the history. rd (a narrow fix):
    only copies in that round's folder refuse; another thread's are printed."""
    import glob, last_step
    b = sorted(p for p in glob.glob(os.path.join(HERE, '**', '*.bak*'), recursive=True) if '/.git/' not in p)
    if rd is not None:
        o = [p for p in b if not p.startswith(os.path.abspath(rd) + os.sep)]; b = [p for p in b if p not in o]
        if o: print(f'backup copies outside this round (not this fix\'s): {o[:5]}')
    if b: last_step.always('backups', f'REFUSED (backups, {step}): delete these backup copies (RULES.md 34, git is the history):\n  ' + '\n  '.join(b))


def _short_route(U, s):
    """A live set changed in place takes the short route by itself (RULES 28): its change becomes a build and goes through `fix`, whatever command was typed. True when it did."""
    import step_check
    rd = os.path.join(RUNS, U, s); p = f'{rd}/supervisor.json'
    if not os.path.exists(f'{rd}/update.json') or not os.path.exists(p) or not step_check.finished(U, s): return False
    S0 = step_check._saved(U, s); b = open(p, 'rb').read()
    if not S0 or S0 == json.loads(b) or (J(f'{rd}/citation_audit.json') if os.path.exists(f'{rd}/citation_audit.json') else {}).get('clean') is not True: return False
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', os.path.dirname(HERE), 'show', f'HEAD:valuation/runs/{U}/{s}/supervisor.json'], capture_output=True)
    if r.returncode: return False
    os.makedirs(f'{rd}/fix_batches', exist_ok=True); f = f"{rd}/fix_batches/edit_{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%S%f}Z"  # to the microsecond: no edit is written over another
    open(f + '.json', 'wb').write(b); open(f + '.py', 'w').write(f'"The change made in place to the live set, as one build (name_update._short_route)."\nimport shutil\nshutil.copyfile({os.path.basename(f) + ".json"!r}, "../supervisor.json")\n')
    print(f'{s} {U}: SHORT ROUTE (RULES 28): this set is live, so only what the change touches is checked. The change is kept as {os.path.relpath(f, HERE)}.py; after a refusal, mend {os.path.basename(f)}.json and run `python3 {HERE}/name_update.py fix {U} {s} {f}.py`.')
    open(p, 'wb').write(r.stdout); fix(U, s, f + '.py'); return True


def gate(U, s, why=''):
    import model_freeze; model_freeze.check(s, 'name_update.py gate')
    if _short_route(U, s): return
    import forecaster_guard; forecaster_guard.refuse(U, s)  # RULES 21
    """RULES 56 (Kilian 2026-12-14): one full round, then code holds the fixes (2026-12-29: "i told you one round and done"). History: one citation-gate round per update (Kilian 2026-11-05, after the AVGO update ran two rounds at ~46M tokens): a second
    `gate` on the same update is refused without --why, and every round is logged in update.json gate_rounds. Rows the
    first round reopens are fixed by the gate-fix agent (gate-merge), not by another round. At most 3 rounds (Kilian
    2026-11-18, the gate-round cap (gate_rounds.py); gate_rounds.py): round 4 is refused with no override, and a round 2-3 --why must say why a
    re-check beats carding the rows or Kilian's gate_accept. Re-gates check only rows changed since the last merged round."""
    refuse_backups('gate')
    import guards, forecast_lint
    import pregate_self  # Kilian 2026-11-25 (NVDA, DY out of rounds again): what a script can fix or fail never costs a gate round
    for l_ in pregate_self.before(U, s): print(f'pre-gate self-check: {l_}')
    forecast_lint.refuse(U, s, 'gate')  # Kilian 2026-11-09: no year set to the guide / guide x beat, no back-solved or trend-only path
    import source_trace
    source_trace.refuse(U, s, 'gate')  # RULES 7 (Kilian 2026-12-08 "why did you not fix arpu from the start"): every figure in a new source traced to each driver it bears on
    import one_eps
    one_eps.refuse(U, s, 'gate')  # Kilian 2026-11-30 ("there frankly should not even be two versions"): no typed EPS / FCF per share beside the quarter path
    import step_check
    step_check.refuse(U, s, 'gate')  # Kilian 2026-12-24 (Broadcom's November build): no cut, raise or jump its source doesn't support
    import consensus_gap
    consensus_gap.refuse(U, s, 'gate')  # Kilian 2026-11-24 (APP FY2027 ~10% above the Street): every forecast year has its consensus row
    import judgment_check
    judgment_check.refuse(U, s, 'gate')  # Kilian 2026-11-09 (VST): every judgment input sized against its evidence-based alternatives
    import speaker
    speaker.refuse_set(U, s, 'gate')  # Kilian 2026-11-23 (MRVL src 14/63 gated with no speakers): RULES.md 15 before any round
    pregate_self.refuse(U, s)  # driver rows that do not show the engine's figures; dropped Street figures still quoted
    _nf_refuse(U, s, 'gate')  # usage cut 1: every {=path} note token resolves to a number in the set
    up = os.path.join(RUNS, U, s, 'update.json'); u = J(up) if os.path.exists(up) else None
    gr = (u or {}).get('gate_rounds') or []
    import pregate_diff  # Kilian 2026-11-20 (VST): every moved number's old value fixed or explained before any gate round
    if u is not None:
        pd, op = pregate_diff.open_hits(U, s)
        if op:
            print(pregate_diff.report(pd))
            sys.exit(f'REFUSED (pregate-diff, RULES.md 16): {s} {U}: {len(op)} row/prose line(s) still show an old value of a moved number '
                     f'(runs/{U}/{s}/gate/pregate_diff.json). Fix each: best, make the figure a model token that can never go stale (python3 {HERE}/note_fill.py tokenize {U} {s} WHERE FIGURE PATH [FMT]); or fix the text; or explain it: python3 {HERE}/pregate_diff.py explain {U} {s} ID --why "...". '
                     'No blanket bypass (--why-pregate removed, Kilian 2026-11-25: "there is absolutely no bypass permitted").')
    if u is not None and not gr:  # after the one round nothing goes to a checker
        import explain_pre  # Kilian 2026-11-30: explanations are verified by an independent checker BEFORE the round, uncounted
        explain_pre.refuse(U, s)
    import gate_rounds  # Kilian 2026-11-18 card "Yes, rule and code" (ABT ran 13 rounds): round 4 refused outright, no override (the gate-round cap (gate_rounds.py))
    n = gate_rounds.check_round(U, s, why) if u is not None else len(gr) + 1
    if n and n >= 2:  # RULES 47/49: a gate fix never answers a not_found by deleting a date (INTC 12-09 'H2 2027' -> '(no date given)')
        import pick_check
        _p0 = os.path.join(RUNS, U, s, 'gate', f'supervisor_r{n - 1}.json')
        _dd = pick_check.dropped(J(_p0), J(os.path.join(RUNS, U, s, 'supervisor.json'))) if os.path.exists(_p0) else []
        if _dd: sys.exit(f'REFUSED (RULES 47, pick_check.dropped) {s} {U} gate round {n}: a fix since round {n - 1} deleted a dated period:\n- '
                         + '\n- '.join(h['detail'] for h in _dd) + '\nPut the date back; a figure the checker could not find is fixed by the right '
                         'source or carded, never by removing its date. No override.')
    snap = pregate_self.snapshot(U, s)  # the round is rolled back (not counted) if its prep shows a source already stale by its own date
    if gr:
        print(f'{s} {U}: this is the CODE CHECK (RULES 56): the one round of checkers is over, code holds the rows changed since.')
        st, nc, hits = gate_rounds.sweep(U, s)  # the gate-round cap (gate_rounds.py): every fix round sweeps every figure its changes move
        if hits and st is not None:
            print(f'WARNING (full text sweep): {len(hits)} figure(s) the last fix replaced still appear in the prose; fix them first or this '
                  f'round re-fails on them (python3 gate_rounds.py sweep {U} {s}):')
            for it, f, pth, snip in hits[:15]: print(f'  - {f} at {pth}: ...{snip[:140]}...')
    if u is not None:
        ts = now()  # Kilian 2026-11-18: each round logs what triggered it and why; carry_trace compares later rounds with this one
        u['gate_rounds'] = gr + [dict(utc=ts, why=why or 'first round', **gate_rounds.entry(U, s, n, why))]; json.dump(u, open(up, 'w'), indent=1)
        try: gate_rounds.snapshot(U, s, n, ts)
        except Exception as e: print(f'WARNING: gate/values_r{n}.json not saved ({type(e).__name__}: {str(e)[:120]}); carry_trace compares with the base round only')
        os.makedirs(os.path.join(RUNS, U, s, 'gate'), exist_ok=True)  # pregate_diff.py compares later rounds with the set as this round saw it
        shutil.copy(os.path.join(RUNS, U, s, 'supervisor.json'), os.path.join(RUNS, U, s, 'gate', f'supervisor_r{n}.json'))
    try: subprocess.run([sys.executable, os.path.join(HERE, 'run_digest.py'), 'gate-update', U, s], check=True, cwd=HERE)
    except BaseException:
        pregate_self.rollback(U, s, snap); print(f'{s} {U}: gate round {n} prep failed; the round was rolled back and does not count'); raise
    pregate_self.preflight(U, s, n, snap)
    shutil.rmtree(snap, ignore_errors=True)


CLAUDE_SHEETS_TYPE = 'https://claude.ai/artifact/RoVz4QPcPto4DDQBtvX1Jf'  # the Sheets artifact type
GOOGLE_SHEET = 'https://docs.google.com/spreadsheets/d/'  # RULES 17: model Sheets are Google Sheets (Kilian 2026-12-16, reversing 11-24)
SHEET_URL_PREFIXES = (GOOGLE_SHEET, 'https://claude.ai/artifact/', 'https://claude.ai/code/artifact/')  # Claude Sheets: older links, read only


def sheet_host():
    """Always 'claude' (Kilian 2026-11-24: "make sure ALL future sheet updates are pushed there from now on, do not upload to
    google sheets or excel anymore"). The Google route (export, copy + delta) is retired; data/sheet_host.json saying
    anything else stops `sheet` with an error instead of falling back to Google."""
    try: h = (J(os.path.join(HERE, 'data', 'sheet_host.json')).get('host') or 'claude').lower()
    except (OSError, ValueError): h = 'claude'
    return h


def page_date():
    """The current page date: the latest runs/D with a portfolio.json (the last nightly). Finish's publish step builds on it."""
    import glob
    return max(os.path.basename(os.path.dirname(f)) for f in glob.glob(os.path.join(RUNS, '20*', 'portfolio.json')))


def current_sheet(s):
    """The name's Claude Sheet (latest round linked in data/model_sheets.json), or None. Updates edit it in place (Kilian 2026-11-30)."""
    g = shared_json.load(os.path.join(HERE, 'data', 'model_sheets.json'))
    for U in sorted(g, reverse=True):
        u = (g[U] or {}).get(s)
        if u and u.startswith(SHEET_URL_PREFIXES): return u
    return None


def sheet(U, s):
    import model_freeze; model_freeze.check(s, 'name_update.py sheet')
    """Model Sheet for round U (REFRESH 2e): model_sheet.py build and verify, then the Claude Sheets upload brief
    (agents/claude_sheet_upload.md). Returns dict(ok, verify tail, route, brief path, model/research targets). Never raises."""
    rd = os.path.join(RUNS, U, s); out = dict(ok=False, round=U)
    try:
        eng = J(f'{rd}/model_engine.json'); su = eng['sets']['supervisor']
        out.update(model_target=round(su['median'], 2), research_target=round((su.get('deal') or {}).get('fair_value') or su['base']['horizon_value'], 2))  # 2026-11-16: deal-weighted
    except Exception as e: out['error'] = f'no model_engine.json for {U}: {str(e)[:100]}'; return out
    host = sheet_host()  # Kilian 2026-11-23: driver-model Sheets move to Claude Sheets (import the verified xlsx; no export, no delta)
    if host != 'claude': out['error'] = f'data/sheet_host.json says {host!r}: Sheets go only to Claude Sheets (Kilian 2026-11-24); set host to claude, never upload to Google or Excel'; return out
    for cmd in (['model_sheet.py', U, s], ['model_sheet.py', 'verify', U, s]):
        try: r = subprocess.run([sys.executable, *cmd], cwd=HERE, capture_output=True, text=True, timeout=900)
        except subprocess.TimeoutExpired: out['error'] = f'{" ".join(cmd)} timed out'; return out
        if cmd[1] == 'verify': out['verify'] = [x for x in r.stdout.splitlines() if x.strip()][-8:]
        if r.returncode: out['error'] = f'{" ".join(cmd)} failed: {(r.stderr or r.stdout)[-400:]}'; return out
    import sheet_sync; sheet_sync.record(U, s, True, '\n'.join(out.get('verify') or []))  # 2026-12-16: link reads this (engine key of the verified build)
    if current_sheet(s) and current_sheet(s).startswith(GOOGLE_SHEET):  # RULES 17 (Kilian 2026-12-16): the GitHub job imports it, no upload by hand
        out.update(ok=True, route=dict(route='google_sheet', sheet=current_sheet(s), how='sheet_sync.py push D sends it; the model-sheets GitHub job imports it in place'))
        return out
    if host == 'claude':
        cur = current_sheet(s)
        rt = dict(route='claude_sheet', sheet=cur, reason='Claude Sheets: upload the verified xlsx and import it into the name\'s existing Sheet in place (Kilian 2026-11-30); a new Sheet only for a name\'s first')
        json.dump(dict(rt, symbol=s, round=U, title=f'{s} driver model ({U})', xlsx=f'{rd}/driver_model_{s}.xlsx'), open(f'{rd}/sheet_route.json', 'w'), indent=1)
        out['route'] = rt
        t = open(os.path.join(HERE, 'agents', 'claude_sheet_upload.md')).read()
        for k, v in dict(SYM=s, D=U, MT=f"{out['model_target']:.2f}", RT=f"{out['research_target']:.2f}", HERE=HERE, TYPE_URL=CLAUDE_SHEETS_TYPE, SHEET_URL=cur or 'none').items(): t = t.replace('{{' + k + '}}', v)
        open(f'{rd}/sheet_upload_brief.md', 'w').write(t)
        out.update(ok=True, brief=f'{rd}/sheet_upload_brief.md', payloads=f'{rd}/driver_model_{s}.xlsx'); return out
    out['error'] = f'unknown sheet host {host!r}'; return out  # Google copy + delta route deleted 2026-11-30 (retired 2026-11-24)


def link(U, s, url, rev_before=None, rev_after=None):
    import model_freeze; model_freeze.check(s, 'name_update.py link')
    """Record the uploaded Sheet under U in data/model_sheets.json (shared_json.py: other threads write it).
    Version history (Kilian 2026-11-30: "make sure version history for the current claude sheets is saved"): an in-place
    update must give the Sheet's revision before the import and after the tab swap; both go in runs/U/SYM/sheet_route.json
    (tracked in git with driver_model_SYM.xlsx, the exact workbook imported), so every round maps to a Version history entry."""
    if not url.startswith(GOOGLE_SHEET): sys.exit(f'not a Google Sheets URL: {url} (RULES 17: model Sheets are Google Sheets since Kilian 2026-12-16; the GitHub job refreshes them, sheet_sync.py push)')
    if not any(os.path.exists(os.path.join(RUNS, U, s, f'{p}_{s}.xlsx')) for p in ('driver_model', 'std_model')): sys.exit(f'{s}: no runs/{U}/{s}/driver_model_{s}.xlsx: run `name_update.py sheet {U} {s}` first')
    prior = current_sheet(s)
    if prior and prior != url and str(prior).startswith(GOOGLE_SHEET):  # RULES 11 (Kilian 2026-11-30): edit the existing Sheet in place (a Claude Sheet may move to Google once)
        sys.exit(f'REFUSED (RULES 11): {s} already has its Google Sheet {prior}; the GitHub job imports each round into it in place, '
                 f'never a new Sheet for a covered name (Kilian 2026-11-30). Link {prior}.')
    rf = os.path.join(RUNS, U, s, 'sheet_route.json'); rt = J(rf) if os.path.exists(rf) else dict(symbol=s, round=U)
    import sheet_sync  # 2026-12-16: the engine this Sheet was built from, so sheet_sync.py check sees when the Claude Sheet falls behind
    ss = J(os.path.join(RUNS, U, s, 'sheet_sync.json')) if os.path.exists(os.path.join(RUNS, U, s, 'sheet_sync.json')) else {}
    if ss.get('engine_key') != sheet_sync.engine_key(os.path.join(RUNS, U, s)) or not ss.get('verified'):
        sys.exit(f'{s}: runs/{U}/{s}/driver_model_{s}.xlsx is not the verified build of the current engine: run `name_update.py sheet {U} {s}` (or sheet_sync.py rebuild) and upload that file')
    rt.update(engine_key=ss['engine_key'])
    rt.update(sheet=url, replaced_round_of_sheet=(prior == url), revision_before=rev_before, revision_after=rev_after,
              xlsx=f'runs/{U}/{s}/driver_model_{s}.xlsx', linked_at=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'))
    json.dump(rt, open(rf, 'w'), indent=1)
    g = shared_json.load(os.path.join(HERE, 'data', 'model_sheets.json'))
    g.setdefault(U, {})[s] = url; shared_json.save(g, strict=True, order=lambda d: dict(sorted(d.items())))
    print(json.dumps(dict(symbol=s, round=U, sheet=url, note='the next page build (nightly --after-targets or tonight) shows the link')))


def finish(U, s):
    import model_freeze; model_freeze.check(s, 'name_update.py finish')
    if _short_route(U, s): return
    import forecaster_guard; forecaster_guard.refuse(U, s)  # RULES 21
    import book, guards, forecast_lint, last_step
    refuse_backups('finish')
    forecast_lint.refuse(U, s, 'finish')  # Kilian 2026-11-09 (VST FY2027 = 8,100 x 1.019 with gen_price back-solved)
    import source_trace
    source_trace.refuse(U, s, 'finish')  # RULES 7 (Kilian 2026-12-08, T hi_arpu): every figure in a new source traced to each driver it bears on
    import consensus_gap
    consensus_gap.refuse(U, s, 'finish')  # Kilian 2026-11-24: consensus row per forecast year; a >5% gap explained by an outside source or decided by him
    import timeliness
    timeliness.refuse(U, s, 'finish')  # Kilian 2026-11-17 (DY: ConstructConnect Spring 2026 passed in November): no stale forecast sources
    import speaker
    speaker.refuse_set(U, s, 'finish')  # Kilian 2026-11-23: the set as finished, incl. sources added after the gate
    speaker.refuse(U, s, 'finish')  # Kilian 2026-11-18 (NVDA: CoreWeave analyst's '>3 GW' booked as a company target): RULES.md 15
    last_step.refuse(U, s, None, ('set',))  # one EPS, EPS tie-out, shared drivers, tied companies, shared markets, note tokens, re-mark spec
    tie = last_step.tie(U, s)
    import judgment_check
    judgment_check.refuse(U, s, 'finish')  # Kilian 2026-11-09: card any evidence-based alternative over 5% (VST FY2027 ~-7% uncarded)
    _finish_tail(U, s, tie)


def _nf_refuse(U, s, step):
    import note_fill
    P = note_fill.problems(J(os.path.join(RUNS, U, s, 'supervisor.json')) or {})
    if P: sys.exit(f'REFUSED (note tokens, {step} {s} {U}): {len(P)} token(s) name no number in the set: ' + '; '.join(f'{w}: {p}' for w, p in P[:8])
                   + f'. Fix the path (python3 {HERE}/note_fill.py show {U} {s}).')


def _batch_build(rd, builds):
    """Cut 2 (usage, 2026-12-15): `fix U SYM A.py,B.py,...` runs the builds in order as one build, so every check, the engine,
    combine and the sensitivity table run once for all of them, not once per card answer. Each build's own text is copied into the
    batch file, so the checks that read a build's text (fit hits, source trace) see all of it."""
    for b in builds:
        if not os.path.exists(b): sys.exit(f'no build script {b}')
    os.makedirs(f'{rd}/fix_batches', exist_ok=True)
    p = f"{rd}/fix_batches/batch_{now().replace(':', '').replace('-', '')}.py"
    L = ['"""Batch of builds run as one fix (name_update._batch_build). Their texts follow, for the checks that read them."""',
         'import os, sys, runpy', f'BUILDS = {builds!r}', 'for b in BUILDS:', '    os.chdir(os.path.dirname(b)); sys.argv = [b] + sys.argv[1:]',
         '    try: runpy.run_path(b, run_name="__main__")', '    except SystemExit as e:', '        if e.code not in (None, 0): raise', '']
    for b in builds: L += [f'# ---- {b}'] + ['# ' + x for x in open(b).read().splitlines()]
    open(p, 'w').write('\n'.join(L) + '\n')
    print(f'fix batch: {len(builds)} builds in one fix -> {os.path.relpath(p, HERE)}')
    return p


def fixcheck(U, s, build, args=()):
    """Every refusal `fix U SYM BUILD[,BUILD]` would meet, without the engine; the round is restored (2026-12-16, INTC 11-24: an
    independent pick re-check passed three builds the fix then refused 38 times). Writes gate/fixcheck.json; pick_check.py brief
    refuses a re-check of an applied build until this is clean for exactly that state, so checker tokens are spent last."""
    import scoped_finish, model_freeze; model_freeze.check(s, 'name_update.py fixcheck')
    rd = os.path.join(RUNS, U, s)
    if not os.path.exists(f'{rd}/update.json'): sys.exit(f'{s}: runs/{U}/{s} is not an update round')
    bs = [os.path.abspath(b) for b in build.split(',') if b]
    b = _batch_build(rd, bs) if len(bs) > 1 else bs[0]
    R, n_open, md5, W = scoped_finish.preview(U, s, b, args)
    os.makedirs(f'{rd}/gate', exist_ok=True)
    json.dump(dict(utc=now(), builds=[os.path.relpath(x, HERE) for x in bs], clean=not R, supervisor_md5=md5, refused=R, readers=W, open_before=n_open),
              open(f'{rd}/gate/fixcheck.json', 'w'), indent=1)
    print(f'{s} {U} fixcheck: {len(R)} refusal(s), {n_open} open before (info)' + ''.join(f'\n  {l}' for l in R))
    if W: print(f'{len(W)} LINE(S) WAIT FOR A READER; the fix refuses until they are answered. Start them all in one batch: step_check.py brief {U} {s} on the draft with this build' + ''.join(f'\n  {l}' for l in W))
    if R or W: sys.exit(1)


def fix(U, s, build, args=()):
    import model_freeze; model_freeze.check(s, 'name_update.py fix')
    import forecaster_guard; forecaster_guard.refuse(U, s)  # RULES 21
    """Scoped finish for a narrow fix on a gated round (RULES.md 28, Kilian 2026-11-30: "for narrow fixes like this you shouldn't be
    blocked for completing just the relevant work"): scoped_finish.run applies BUILD and refuses only on what the change touches or
    adds; problems already open before it are info lines in the flags. The whole-set checks follow the same rule (last_step.py)."""
    import scoped_finish
    refuse_backups('fix', os.path.join(RUNS, U, s))
    build = os.path.abspath(build)  # 2026-12-13 (AMAT shares_1210): a check inside the scoped run can leave the process in a removed
    # temp directory, and the fix log's abspath(build) then raised after every check had passed
    rd = os.path.join(RUNS, U, s)
    import last_step
    if not os.path.exists(f'{rd}/update.json'): last_step.always('gate', f'{s}: runs/{U}/{s} is not an update round')
    if ',' in os.path.basename(build) or ',' in build:  # cut 2 (Kilian card 2026-12-15 'All three (4, 5, 6)', usage): book several card
        build = _batch_build(rd, [os.path.abspath(b) for b in build.split(',') if b])  # answers in ONE fix, so the round rebuilds once
    bef = last_step.before(U, s)  # what was already live, before the build runs (RULES 28)
    T, info, v0, tie = scoped_finish.run(U, s, build, args, bef)
    u = J(f'{rd}/update.json')
    u.setdefault('fixes', []).append(dict(utc=now(), build=os.path.relpath(os.path.abspath(build), HERE), touched=T, open_before=len(info), model_value_before=v0))
    json.dump(u, open(f'{rd}/update.json', 'w'), indent=1)
    _finish_tail(U, s, tie, bef=bef, extra=[f'FIX {os.path.relpath(os.path.abspath(build), HERE)}: touched {T["rows"] + T["drivers"] + T["items"]} '
                                     f'({T["n_paths"]} path(s), sources {T["sources"]}); model value before the fix {v0}'] + info)


def _finish_tail(U, s, tie, extra=(), bef=None):
    """The end of finish (bef None) and fix (bef = last_step.before). Nothing here refuses except through last_step: its CHECKS,
    or a reason in its ALWAYS (test_last_step.py reads this code)."""
    import last_step
    import book, guards, forecast_lint, consensus_gap, timeliness, eps_tieout, judgment_check
    rd = os.path.join(RUNS, U, s); u = J(f'{rd}/update.json')
    ca = f'{rd}/citation_audit.json'
    if not (os.path.exists(ca) and J(ca).get('clean') is True): last_step.always('gate', f'{s}: {ca} missing or not clean: finish the gate first')
    extra = list(extra) + last_step.refuse(U, s, bef, ('tail',))  # the pick re-check (RULES 49) and update.json changed_inputs
    _ao = set_as_of(U, s)  # rounds started before 2026-11-23 still carry the base round's date
    if _ao: print(f'{s}: supervisor as_of {_ao} -> {U} (valued from the update date)')
    for cmd in (['model_engine.py', 'run', U, s], ['combine.py', U, s, '--research', U]):
        r = subprocess.run([sys.executable, *cmd], cwd=HERE, capture_output=True, text=True)
        print(r.stdout[-1500:], r.stderr[-800:], sep='')
        if r.returncode: last_step.always('engine', f'{s}: {cmd[0]} failed')
    # Driver sensitivity table for this name (2026-11-30, coordinator: the page's table went stale because nothing re-ran it
    # after updates; Kilian 11-30 "automate anything possible"). Non-fatal; a failure or an older round is a flag.
    r = subprocess.run([sys.executable, 'driver_sensitivity/sens.py', 'run', s], cwd=HERE, capture_output=True, text=True)
    _ds = (J(os.path.join(HERE, 'data', 'driver_sensitivity.json')).get('names') or {}).get(s) or {} if not r.returncode else {}
    _ds_flag = (f"driver sensitivity not refreshed: {(r.stderr or r.stdout).strip()[-300:]}" if r.returncode else
                f"driver sensitivity error: {_ds['error']}" if _ds.get('error') else
                f"driver sensitivity built on round {_ds.get('round')}, not {U}" if _ds and _ds.get('round') != U else None)
    print(f"{s}: " + (_ds_flag or (f"driver sensitivity refreshed (round {U}, sigma {_ds.get('sigma_target_pct')}%)" if _ds else "driver sensitivity: not covered (no driver model)")))
    import pregate_self  # Kilian 2026-11-30 "make sure this doesn't happen again": fair_value.value is the engine's, written by code
    for l_ in pregate_self.sync_engine_fields(U, s, J(f'{rd}/supervisor.json'), rows=False): print(f'{s}: {l_}')
    me, res = J(f'{rd}/model_engine.json'), J(f'{rd}/result.json')
    extra += last_step.refuse(U, s, bef, ('end',))  # a provisional deal, the post-print report (RULES 8)
    new, old = me.get('model_fair_value'), u.get('base_fair_value')
    mv = (new / old - 1) if isinstance(new, (int, float)) and isinstance(old, (int, float)) and old else None
    esc = list(extra) + [x for x in (u.get('flags') or u.get('escalate') or []) if not str(x).startswith(('OPEN BEFORE THIS FIX', 'FIX '))]
    if _ds_flag: esc.append(_ds_flag)
    dm = u.get('driver_model') if 'driver_model' in u else bool(driver_model(s, before=U))
    esc += forecast_lint.flag_lines(U, s)  # Kilian 2026-11-17: guide / guide x usual beat only as a last resort, flagged to him
    esc += consensus_gap.flag_lines(U, s)  # Kilian 2026-11-24: every >5% gap to the Street and every year with no Street figure
    esc += [f'FORECASTER FILE (info, not rerun; Kilian 2026-11-30: reruns only on his yes): {l}' for l in timeliness.forecaster_stale_info(f'{RUNS}/{U}/{s}')]
    import step_check
    esc += step_check.pick_notes(U, s)  # an error corrected inside a pick of his is told, never silent
    esc += eps_tieout.kilian_lines(tie)  # Kilian 2026-11-25: every balance.nonop_excluded quarter with its reason and source, shown to him
    if mv is not None and abs(mv) > ESCALATE_FV: esc.append(f'research target (12m) moved {mv:+.1%} ({old:.2f} -> {new:.2f}), over {ESCALATE_FV:.0%}')
    rl = res.get('research_leg') or {}
    if rl.get('source') not in ('driver_model', 'standard_model') or rl.get('set_file') != f'runs/{U}/{s}/supervisor.json':
        esc.append(f"combine did not use this update's model ({rl.get('source')}: {rl.get('fallback_reason') or rl.get('set_file')})")
    held = any(p['symbol'] == s and p.get('shares') for p in book.load().get('positions') or [])
    sh = sheet(U, s)  # Kilian 2026-11-09: every model update rebuilds the model Sheet
    if not sh['ok']:  # RULES 11 (Kilian 2026-11-09, 11-30 "always rebuild Claude Sheets at finish"): no finished update without its Sheet
        last_step.always('sheet', f"REFUSED (RULES 11): {s} {U}: the model Sheet did not build or does not equal the engine "
                 f"({sh.get('error') or 'verify FAILED: ' + ' | '.join(sh.get('verify') or [])[-400:]}). Fix it, then finish again. No override.")
    byp = guards.bypass_lines(s, U, u.get('created_utc') or '')  # the bypass list (guards.bypass_lines) (Kilian 2026-11-20): never a silent bypass
    esc += byp
    import shared_inputs  # Kilian 2026-11-23 ("this needs to be handled automatically"): an owner's moved path reaches every user
    esc += shared_inputs.publish(U, s) + shared_inputs.take(U, s)
    import shared_markets
    esc += shared_markets.unregistered(U, s)
    st = _state(); e = st['names'].get(s) or {}
    e.update(status='done', done_utc=now(), update_date=U, model_fair_value=new, base_fair_value=old, fv_move=round(mv, 4) if mv is not None else None,
             target=res.get('target'), driver_model=dm, flags=esc)
    st['names'][s] = e; st['history'].append(dict(symbol=s, **{k: e.get(k) for k in ('update_date', 'base', 'mode', 'trigger', 'model_fair_value', 'base_fair_value', 'target', 'driver_model', 'flags', 'done_utc')}))
    _save(st)
    steps = ([f'python3 {os.path.dirname(HERE)}/routines/earnings_rerun_check.py --done {s} {U}   (held name: releases the add/trim hold)'] if held else []) + [
        f'w=$(mktemp -d) && git clone -q --depth 1 {settings_repo.url()} $w/m && bash $w/m/live/nightly.sh research {s}   '
        '(before the 4:15pm ET close bar, when U is today: the live job puts the new target on the page within a minute; Kilian 2026-11-05)',
        (f"model Sheet (Google Sheet {(sh.get('route') or {}).get('sheet')}): {(sh.get('route') or {}).get('how')}"
         if sh['ok'] and (sh.get('route') or {}).get('route') == 'google_sheet' else  # 2026-12-16: this route returns no brief (KeyError at every fix)
         f"model Sheet (Claude Sheets): do the steps in {sh['brief']} yourself in this thread (Artifact + Claude Docs tools, ~6 calls, no worker); "
         f"B6 must equal {sh['model_target']} and B8 {sh['research_target']}, then `python3 {HERE}/name_update.py link {U} {s} <Sheet URL>` BEFORE the nightly --after-targets build"
         if sh['ok'] and (sh.get('route') or {}).get('route') == 'claude_sheet' else
         f"model Sheet ({(sh.get('route') or {}).get('route', 'full')} route: {(sh.get('route') or {}).get('reason') or 'copy the last Sheet, push the changes'}): one sonnet worker (Agent, run_in_background) on {sh['brief']}; when it replies, check B6 ~ {sh['model_target']} and "
         f"B8 ~ {sh['research_target']}, then `python3 {HERE}/name_update.py link {U} {s} <Sheet URL>` BEFORE the nightly --after-targets build "
         '(the page reads the link at build time; a link made later shows tonight)') if sh['ok'] else
        f"model Sheet FAILED ({sh.get('error') or 'verify mismatch'}): fix it, `python3 {HERE}/name_update.py sheet {U} {s}`, upload, link; "
        'the update is not finished until its Sheet is linked (Kilian 2026-11-09)',
        f'cd {HERE} && python3 nightly.py {page_date()} --after-targets {s}   (Bash run_in_background; waits on data/nightly.lock; '
        f'the current page date, never the round date {U}: Kilian 2026-11-30 "yes", a build on the round date re-checked old rounds)',
        f'python3 runlock.py take "publish {s}" -> token; publish report.html to Price Targets (read the artifact once; data-line-only diff -> republish the disk build, else merge); python3 runlock.py release TOKEN',
        'quote book Sharpe only from runs/D/portfolio.json sharpe_combo.base_sharpe']
    print(json.dumps(dict(symbol=s, update_date=U, mode=u['mode'], model_fair_value=new, base_fair_value=old, fv_move=mv, target=res.get('target'),
                          spot=res.get('spot'), stop_loss=res.get('stop_loss'), take_profit=res.get('take_profit'), flags=esc,
                          judgment_calls=J(f'{rd}/supervisor.json').get('judgment_calls_for_kilian') or [],
                          judgment_statement=judgment_check.statement(U, s),  # the reply quotes this sentence, never a looser claim
                          eps_tieout_excluded=eps_tieout.kilian_lines(tie),  # Kilian 2026-11-25: QUOTE EVERY LINE IN THE REPLY (not only logged)
                          guide_uses=forecast_lint.guide_uses_md(U, s),  # post with the result (Kilian 2026-11-17: every guide use flagged with its explanation)
                          cards_note=(f'post `python3 {HERE}/judgment_check.py cards {U} {s}` (context, each option\'s reasoning and source links) '
                                      'in the thread beside each decision card (Kilian 2026-11-10)'),
                          card_gate=(judgment_check.card_gate(U, s, (judgment_check.cards(U, s, gate=False) and judgment_check.CARD_MDS.get((U, s))))[1]
                                     if J(f'{rd}/supervisor.json').get('judgment_calls_for_kilian') else None),  # Kilian 2026-11-18: no card unless this says CARD GATE OK
                          held=held, sheet=sh, next=steps,
                          bypasses=byp, bypass_note=('QUOTE EVERY LINE IN `bypasses` IN THE REPLY TO KILIAN (the bypass list (guards.bypass_lines): no silent bypass of the '
                                                     'pre-gate diff, the Sheet copy route or XBRL-first)') if byp else None,
                          flag_note=(('driver model: no full run (Kilian 2026-11-04). Address each flag inside this update: re-check every driver '
                                      'and projected year against it; a structural change gets new or replaced drivers on a driver-set card to '
                                      'Kilian, then the update finishes on the approved set. Report the flags with the result.') if dm else
                                     'no driver model: put a card to Kilian on whether to full-run') if esc else None), indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    def opt(k):
        if k in a: i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
    why, md, th = opt('--why'), opt('--mode'), opt('--thread')
    for k in ('--why-judgment', '--why-pregate'):  # removed 2026-11-25 (Kilian: "there is absolutely no bypass permitted")
        if k in a: sys.exit(f'REFUSED: {k} no longer exists; no check can be bypassed (Kilian 2026-11-25)')
    import cli_words; cli_words.only('queue [D]', 'start SYM [D] [--why TEXT] [--mode TEXT] [--thread TEXT]', 'gate D SYM [--why TEXT]', 'finish D SYM [--why TEXT]', 'fixcheck D SYM TEXT [REST ...]', 'fix D SYM TEXT [REST ...] [--why TEXT]', 'sheet D SYM [--full]', 'link D SYM TEXT [--rev-before N] [--rev-after N]')
    if a[0] in ('fix', 'fixcheck'): cli_words.handed_on(a[4:], [b for b in a[3].split(',') if b])
    if a[0] in ('fix', 'fixcheck', 'finish'):  # one run at a time on a company's model (2026-12-29, Nvidia)
        import runlock; runlock.turn(a[2].upper(), a[0])
    if a[0] == 'queue': queue(a[1] if len(a) > 1 else dt.date.today().isoformat())
    elif a[0] == 'start': start(a[1].upper(), a[2] if len(a) > 2 else None, why or '', md, th)
    elif a[0] == 'gate': gate(a[1], a[2].upper(), why or '')
    elif a[0] == 'finish':
        if why: sys.exit('REFUSED: finish takes no --why; no check at finish can be bypassed (Kilian 2026-11-25: "there is absolutely no bypass permitted")')
        finish(a[1], a[2].upper())
    elif a[0] == 'fixcheck': fixcheck(a[1], a[2].upper(), a[3], a[4:])
    elif a[0] == 'fix':
        if why: sys.exit('REFUSED: fix takes no --why; nothing the change touches can be bypassed (RULES.md 28)')
        fix(a[1], a[2].upper(), a[3], a[4:])
    elif a[0] == 'sheet':
        if '--full' in a: sys.exit('REFUSED: --full no longer exists; the Google copy + delta route was deleted 2026-11-30 (every Sheet is a fresh Claude Sheet)')
        print(json.dumps(sheet(a[1], a[2].upper()), indent=1))
    elif a[0] == 'link':
        _rv = lambda k: int(a[a.index(k) + 1]) if k in a else None
        link(a[1], a[2].upper(), a[3], _rv('--rev-before'), _rv('--rev-after'))
    else: print(__doc__); sys.exit(1)

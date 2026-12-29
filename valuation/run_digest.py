"""Compact views of a research round, so the supervisor, the revision round and the citation gate stop re-reading whole
files every turn (token cut, Kilian 2026-10-13). Nothing here changes a number: it only selects and formats.

Usage:
  python3 run_digest.py sup DATE SYM         -> runs/DATE/SYM/digest.md (all agents side by side, for the supervisor)
  python3 run_digest.py revise DATE SYM      -> runs/DATE/SYM/round1/feedback_agent_N.json (each agent's slice of the
                                                round-1 supervisor file; revise_briefs.py calls this)
  python3 run_digest.py gate DATE SYM        -> runs/DATE/SYM/gate/: checklist.json (every cited figure, deduped and
                                                grouped by source URL), auto.json (figures checked by script against the
                                                SEC fact pack), brief_shard_N.md (one per ~18 URLs) and brief_text.md
  python3 run_digest.py gate-update DATE SYM -> the same for a name_update.py round: the reconciled set's changed rows only
  python3 run_digest.py gate-merge DATE SYM  -> merges gate/shard_*.json; writes citation_audit.json when nothing failed,
                                                else gate/brief_fix.md for one fix agent
  python3 run_digest.py claims SET.json [SUPERVISOR.json] -> every cited claim in a set's guidance_check / judgment-call
                                                `why` and driver derivations, with the URLs to open (driver-set gates)"""
import glob, json, os, re, sys, collections, urllib.parse
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import norm_check
HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.environ.get('VAL_RUN_ROOT', f'{HERE}/runs')  # a scratch copy can be tested without touching the real run folder
J = lambda p: json.load(open(p))

def agents(rd):
    return {os.path.basename(f)[:-5]: J(f) for f in sorted(glob.glob(f'{rd}/agent_*.json'))}

def short(t, n=300):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    return t if len(t) <= n else t[:n - 1] + '…'

def dom(u):
    try: return urllib.parse.urlparse(u).netloc.replace('www.', '')
    except Exception: return ''

def ladder_row(l): return ' '.join(f"{x['K']:g}:{x['p']:.2f}" for x in l or [])

def guidance_rows(gc):  # Kilian 2026-10-21 18:38Z: guidance is one checked input (agents/model_inputs.md guidance_check)
    out = []
    for g in gc or []:
        tr = g.get('track_record') or {}
        out.append(f"Guidance {short(g.get('metric'), 40)} {g.get('fy')}: guide {g.get('guide_low')}-{g.get('guide_high')} ({short(g.get('guide_basis'), 40)}, {g.get('guide_as_of')}) src {g.get('guide_source_ids')}; "
                   f"record {tr.get('beat')} beat / {tr.get('inside')} inside / {tr.get('miss')} miss over {len(tr.get('periods') or [])} {tr.get('granularity')} periods, median vs mid {tr.get('median_vs_mid_pct')}; "
                   f"record-adjusted {g.get('record_adjusted_guide')}; consensus {g.get('consensus')}; drivers {g.get('drivers_imply')}; "
                   f"ours {g.get('our_value')} = {g.get('position')} ({g.get('gap_to_mid_pct')} vs mid): {short(g.get('why'), 300)}")
    return out

# ---------------------------------------------------------------- supervisor digest
def sup_digest(date, sym):
    rd = f'{RUNS}/{date}/{sym}'; A = agents(rd)
    L = [f'# {sym} research digest ({date}), {len(A)} forecasters',
         'Built by run_digest.py from the agent files (nothing summarised away from the numbers: every method, input,',
         'comp and source is listed). Open an agent file only for a specific passage, and print just that part',
         "(e.g. python3 -c \"import json;print(json.load(open('agent_2.json'))['comps'][3])\"), never the whole file.", '']
    ov = f'{rd}/source_overlap.json'
    if os.path.exists(ov):
        o = J(ov); fin = o.get('final', o)
        L.append('Source overlap: ' + short(json.dumps({k: v for k, v in fin.items() if k != 'agents'}), 600))
        L.append('')
    fvs = {a: d.get('fair_value', {}).get('value') for a, d in A.items()}
    L += ['| agent | lane | research target (12m) | downside (P10) | base | upside (P90) | SBC basis |', '|---|---|---|---|---|---|---|']
    for a, d in A.items():
        sc = d.get('scenarios', {})
        L.append(f"| {a} | {d.get('lane')} | {fvs[a]} | " + ' | '.join(
            str((sc.get(k) or sc.get(k2) or {}).get('price')) for k, k2 in (('downside', 'bear'), ('base', 'base'), ('upside', 'bull')))
            + f" | {short((d.get('sbc_treatment') or {}).get('basis'), 40)} |")
    for a, d in A.items():
        srcs = d.get('sources', [])
        L += ['', f'## {a} ({d.get("lane")})', f"Research target (12m) {fvs[a]}: {short(d.get('fair_value', {}).get('method'), 400)}"]
        for m in d.get('fair_value', {}).get('methods', []):
            L.append(f"- **{m.get('name')}** {m.get('value')} x weight {m.get('weight')}: {short(m.get('inputs'), 400)}")
            for i in m.get('inputs_detail', []):
                L.append(f"  - {short(i.get('input'), 80)} = {short(i.get('value'), 80)} [{i.get('basis')}] src {i.get('source_ids')}"
                         + (f" facts {i['fact_ids']}" if i.get('fact_ids') else '')
                         + (f" | {short(i.get('derivation'), 220)}" if i.get('derivation') else ''))
        cs = d.get('comps_summary') or {}
        L.append(f"Comps ({len(d.get('comps', []))}): median fwd P/E {cs.get('peer_median_fwd_pe')}, EV/EBITDA {cs.get('peer_median_ev_ebitda')}, "
                 f"range {short(cs.get('peer_range'), 80)}; ours: {short(cs.get('our_multiple_vs_peers'), 200)}; "
                 f"why: {short(cs.get('premium_discount_justification'), 300)}")
        L.append('  ' + '; '.join(f"{c.get('symbol')} {c.get('fwd_pe')}/{c.get('ev_ebitda_fwd')} {short(c.get('growth_next_yr'), 20)} s{c.get('source_ids')}"
                                  for c in d.get('comps', [])))
        for r in d.get('long_dated_risks', []):
            L.append(f"Long-dated: {short(r.get('risk'), 120)} p={r.get('probability')} when {r.get('when')} effect {r.get('value_effect_per_share')}/sh via {r.get('how_applied')}")
        mi = d.get('model_inputs')
        if mi:
            ys = mi.get('years', [])
            L.append(f"Model set: base {mi.get('base')}; years " + '; '.join(
                f"{y.get('label')} g{y.get('revenue_growth')} m{y.get('ebit_margin')}" for y in ys)
                + f"; terminal {mi.get('terminal')}; WACC {(mi.get('discount_rate') or {}).get('wacc')}; net debt {(mi.get('balance') or {}).get('net_debt')}"
                + f"; shares {mi.get('shares')}; multiple {mi.get('horizon_multiple')}; segments {len(mi.get('segments') or [])}, "
                f"adjustments {len(mi.get('adjustments') or [])}, custom {[c.get('name') for c in mi.get('custom') or []]}; "
                f"notes {short(mi.get('structure_note'), 120)} {short(mi.get('gap_note'), 120)} (python3 model_engine.py run values every set)")
        L += guidance_rows((mi or {}).get('guidance_check')) or ([f'Guidance check: MISSING (agent gave no guidance_check)'] if mi else [])
        L.append(f"Reverse DCF: {short(d.get('reverse_dcf_check'), 300)}")
        L.append('Uncertainties: ' + '; '.join(short(u, 120) for u in d.get('key_uncertainties', [])))
        L.append('Catalysts: ' + '; '.join(f"{c.get('date')} {short(c.get('event'), 60)} {c.get('direction')}" for c in d.get('catalysts', [])))
        L.append(f"Reasoning: {short(d.get('reasoning'), 2500)}")
        L.append(f"1M: {short(d.get('one_month_reasoning'), 300)}")
        L.append(f"Ladder: {ladder_row(d.get('ladder'))}")
        L.append(f"Ladder 1M: {ladder_row(d.get('ladder_1m'))}")
        for r in d.get('revisions', []):
            L.append(f"Revision: {short(r.get('item'), 60)} {short(r.get('from'), 40)} -> {short(r.get('to'), 40)}: {short(r.get('why'), 160)}")
        L.append('Sources: ' + ' | '.join(f"{i}. {short(s.get('title'), 70)} ({dom(s.get('url'))}, {s.get('date')}, {s.get('type')}{'' if s.get('in_lane', True) else ', off-lane'}) {s.get('url')}"
                                         for i, s in enumerate(srcs, 1)))
    out = f'{rd}/digest.md'; open(out, 'w').write('\n'.join(L) + '\n')
    print(sym, 'digest', len('\n'.join(L)) // 1000, 'k chars vs agent files',
          sum(os.path.getsize(f) for f in glob.glob(f'{rd}/agent_*.json')) // 1000, 'k ->', out)

# ---------------------------------------------------------------- revision slices
def revise_slices(date, sym):
    rd = f'{RUNS}/{date}/{sym}'; r1 = f'{rd}/round1'
    S = J(f'{r1}/supervisor.json')
    for f in sorted(glob.glob(f'{r1}/agent_*.json')):
        a = os.path.basename(f)[:-5]
        sr = S.get('source_review', {})
        sl = dict(agent=a, note='Your slice of the round-1 supervisor file (run_digest.py); the full file is supervisor.json beside it.',
                  feedback=[x for x in S.get('feedback_for_agents', []) if x.get('agent') == a],
                  summary=S.get('summary'), key_drivers=S.get('key_drivers'), fair_value=S.get('fair_value'),
                  disagreements=S.get('disagreements'), changes=S.get('changes'), comps_review=S.get('comps_review'),
                  long_dated_review=S.get('long_dated_review'),
                  source_review=dict(quality=[q for q in sr.get('quality', []) if q.get('agent') == a],
                                     repeated_claims=[q for q in sr.get('repeated_claims', []) if a in (q.get('agents') or [])],
                                     discounted=sr.get('discounted')),
                  supervisor_sources=S.get('sources'))
        json.dump(sl, open(f'{r1}/feedback_{a}.json', 'w'), indent=1)
    print(sym, 'revision slices written')

# ---------------------------------------------------------------- citation gate
NUM = re.compile(r'-?\d[\d,]*\.?\d*')
def nums(t):
    out = []
    for m in NUM.findall(str(t)):
        try: out.append(float(m.replace(',', '')))
        except ValueError: pass
    return out

COMP_FIELDS = [('fwd_pe', 'fwd P/E'), ('ev_ebitda_fwd', 'fwd EV/EBITDA'), ('ev_sales_ntm', 'EV/sales NTM'),
               ('ev_sales_ttm', 'EV/sales TTM'), ('growth_next_yr', 'growth')]
COMP_KINDS = {'fwd P/E': ('pe_',), 'fwd EV/EBITDA': ('ev_ebitda',), 'EV/sales NTM': ('ev_sales',), 'EV/sales TTM': ('ev_sales',),
              'growth': ('growth',)}

def comp_near(v, fct):  # table values are unrounded; agents round to 0.1x or 0.1pp; growth may be % or fraction
    t = fct.get('value')
    if t is None: return False
    # RULES 54: the agent's figure IS the table value at the agent's written rounding (0.1x, 0.1pp), ==
    if fct.get('unit') == 'fraction': return same.same_rounded(t, repr(float(v))) or same.same_rounded(t * 100, repr(float(v)))
    return same.same_rounded(t, repr(float(v)))

def matches_fact(text, fact):
    v = fact.get('value')
    if v is None: return False
    for x in nums(text):
        for scale in (1, 1e3, 1e6, 1e9):
            if v and same.same_rounded(v / scale, repr(float(x))): return True  # the fact printed as the text writes it (RULES 54)
    return False

# Judgment evidence (Kilian 2026-11-05, APP: a +1% guide haircut cited Edgewater as calling August "spotty"; the words were only
# in the agent's own source title, and two gates passed it). Every sentence of a guidance_check `why`, a judgment call's `why`
# or a driver derivation that cites a source ("src 27", "(src 1, 12-16)") is a claim the gate opens like a figure.
SRC_REF = re.compile(r'\bsrcs?\.?\s*#?((?:\d+\s*(?:[-\u2013]\s*\d+)?\s*(?:,\s*|and\s+)?)+)', re.I)
def src_ids(text):
    out = []
    for m in SRC_REF.finditer(text or ''):
        for part in re.split(r',|\band\b', m.group(1)):
            r = [int(x) for x in re.findall(r'\d+', part)]
            if len(r) == 2 and 0 < r[1] - r[0] <= 30: out += list(range(r[0], r[1] + 1))
            elif r: out.append(r[0])
    return list(dict.fromkeys(out))

ABBR = re.compile(r'(?:\b(?:adj|vs|approx|incl|est|e\.g|i\.e|Inc|Corp|Co|Ltd|U\.S|No|Q|FY|Mr|Ms|Dr|St)\.)$', re.I)
def sentences(t):
    out = []
    for part in str(t).split(' | '):
        for piece in re.split(r'(?<=[.!?])\s+(?=[A-Z(\'"])', part):
            if out and not out[-1][1] and ABBR.search(out[-1][0]): out[-1][0] += ' ' + piece
            else: out.append([piece, False])
        if out: out[-1][1] = True  # ' | ' always ends a sentence
    return [x[0].strip() for x in out]

def judgment_claims(RI, calls, keep=None):
    """(where, sentence, src ids) for every cited sentence; sentences with no src go out with ids [] (text agent checks
    that what they state is backed by a cited source in the set). keep: update mode, drivers limited to changed ones."""
    texts = [(f"guidance_check {g.get('metric')} {g.get('fy')} why", g.get('why')) for g in RI.get('guidance_check') or []]
    texts += [(f"judgment call: {short(c.get('question'), 90)} why", c.get('why')) for c in calls or []]
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if keep is not None and f"driver:{d.get('id')}" not in keep: continue
        texts.append((f"driver {d.get('id')} derivation", d.get('derivation')))
    out = []
    for where, t in texts:
        if not t: continue
        for sen in sentences(t):
            if len(sen) < 25: continue
            out.append((where, short(sen, 600), src_ids(sen)))
    return out

def gate_prep(date, sym, per_shard=10, update=False):
    """update=True (gate-update, name_update.py 2026-10-21): only the supervisor's reconciled set, and in update mode only the rows
    named in update.json changed_inputs plus the whole guidance_check; the base round's clean audit covers the rest."""
    rd = f'{RUNS}/{date}/{sym}'; gd = f'{rd}/gate'; os.makedirs(gd, exist_ok=True)
    A = {} if update else agents(rd); facts = {}
    U = J(f'{rd}/update.json') if update else {}
    keep = None if not update or U.get('mode') == 'build' or '*' in (U.get('changed_inputs') or []) else set(U.get('changed_inputs') or [])
    if update and U.get('xbrl_actuals'):  # Kilian card 2026-10-28 "Script checks XBRL rows": rows the script verifies skip the agents
        try:
            import xbrl_actuals; xc = xbrl_actuals.verify(date, sym)
        except Exception as e: xc = dict(passed=[], to_agents=[], error=str(e)[:200])
        json.dump(xc, open(f'{gd}/xbrl_check.json', 'w'), indent=1)
        if keep is not None: keep -= {r['input'] for r in xc['passed']}
        print(sym, f"XBRL rows checked by script: {len(xc['passed'])} passed, {len(xc['to_agents'])} to agents")
    if keep is not None:  # cut 5 (Kilian card 2026-12-15 'All three (4, 5, 6)', usage): minor drivers (judgment_check.minor_drivers: their
        import judgment_check as _JC  # historical range moves the target 5% or less, so no card) get the script checks only, no checker agent
        _mn = _JC.minor_drivers(sym); _dr = keep & (_mn | {f'driver:{m}' for m in _mn})
        if _dr: keep -= _dr; print(sym, f"minor-driver rows left to the script checks (cut 5): {', '.join(sorted(_dr))}")
    if os.path.exists(f'{rd}/facts.json'):
        facts = {f['id']: f for f in J(f'{rd}/facts.json')['facts']}
    if os.path.exists(f'{rd}/peers.json'):  # peers.py table (2026-10-14): ids like FAST.ev_ebitda_ntm, checked by script
        for r in J(f'{rd}/peers.json').get('peers', []):
            for f in r.get('facts', []): facts[f['id']] = f
    items = []  # every structured cited figure
    def add(origin, item, value, basis, urls, fact_ids=None, derivation=''):
        items.append(dict(origin=origin, item=short(item, 160), value=short(value, 200), basis=basis or '',
                          urls=[u for u in urls if u], fact_ids=fact_ids or [], derivation=short(derivation, 1500)))
    def guidance_items(origin, gc, u):  # Kilian 2026-10-21 18:38Z: guides, past guides vs actuals and consensus are cited figures
        for g in gc or []:
            m = f"{g.get('metric')} {g.get('fy')}"
            if g.get('guide_low') is not None or g.get('guide_high') is not None:
                add(origin, f"{m} guide as of {g.get('guide_as_of')} ({g.get('guide_basis')})", f"{g.get('guide_low')}-{g.get('guide_high')}",
                    'guidance', u(g.get('guide_source_ids')), g.get('guide_fact_ids'))
            tr = g.get('track_record') or {}
            for pr in tr.get('periods') or []:
                add(origin, f"{g.get('metric')} {pr.get('period')}: first guide ({pr.get('first_guide_date')}) / reported actual",
                    f"{pr.get('first_guide_low')}-{pr.get('first_guide_high')} / {pr.get('actual')}", 'guidance', u(pr.get('source_ids')), pr.get('fact_ids'))
            if g.get('consensus') is not None:
                add(origin, f"{m} consensus as of {g.get('consensus_as_of')}", g.get('consensus'), 'consensus', u(g.get('consensus_source_ids')))
            per = '; '.join(f"{pr.get('period')} {pr.get('first_guide_low')}-{pr.get('first_guide_high')} -> {pr.get('actual')} ({pr.get('actual_vs_mid_pct')})"
                            for pr in tr.get('periods') or [])
            add(origin, f"{m} guidance arithmetic: actual vs midpoint, record counts, record-adjusted guide, gap to midpoint, position",
                f"{tr.get('beat')}/{tr.get('inside')}/{tr.get('miss')} beat/inside/miss, median {tr.get('median_vs_mid_pct')}, adjusted {g.get('record_adjusted_guide')}, "
                f"ours {g.get('our_value')} {g.get('position')} {g.get('gap_to_mid_pct')}", 'estimate', [],
                derivation=f"periods: {per}; guide {g.get('guide_low')}-{g.get('guide_high')}; actual_vs_mid = actual / midpoint - 1; "
                           f"beat > high, inside within, miss < low; adjusted = midpoint x (1 + median); gap = ours / midpoint - 1; position vs the range")
    for a, d in A.items():
        src = {i: s.get('url') for i, s in enumerate(d.get('sources', []), 1)}
        u = lambda ids: [src.get(i) for i in (ids or []) if isinstance(i, int)]
        for m in d.get('fair_value', {}).get('methods', []):
            for i in m.get('inputs_detail', []):
                add(f'{a} {m.get("name")}', i.get('input'), i.get('value'), i.get('basis'), u(i.get('source_ids')), i.get('fact_ids'), i.get('derivation'))
        for c in d.get('comps', []):
            cf = [(lab, c.get(k)) for k, lab in COMP_FIELDS if c.get(k) not in (None, '', 'n/a', 0)]  # 0 / 0.0 = placeholder, not a figure
            add(f'{a} comps', f"{c.get('symbol')} " + ' / '.join(l for l, _ in cf), ' / '.join(str(v) for _, v in cf),
                c.get('basis') or 'reported', u(c.get('source_ids')), c.get('fact_ids'), c.get('derivation') or c.get('ev_sales_ntm_derivation') or '')
            items[-1]['comp_fields'] = cf
        for i in (d.get('model_inputs') or {}).get('inputs_detail', []):
            add(f'{a} model_inputs', i.get('input'), i.get('value'), i.get('basis'), u(i.get('source_ids')), i.get('fact_ids'), i.get('derivation'))
        guidance_items(f'{a} guidance', (d.get('model_inputs') or {}).get('guidance_check'), u)
        sb = d.get('sbc_treatment') or {}
        if sb.get('sbc_last_fy_musd'): add(f'{a} sbc', 'SBC last fiscal year ($M)', sb.get('sbc_last_fy_musd'), 'reported', u(sb.get('sources')), sb.get('fact_ids'))
    norm_fail, norm_arith, recheck, claims_uncited = [], [], [], []
    S = {}
    if os.path.exists(f'{rd}/supervisor.json'):
        S = J(f'{rd}/supervisor.json'); ssrc = {i: x.get('url') for i, x in enumerate(S.get('sources', []), 1)}
        RI = (S.get('model') or {}).get('reconciled_inputs') or {}
        su = lambda ids: [ssrc.get(k) for k in (ids or []) if isinstance(k, int)]
        guidance_items('supervisor guidance', RI.get('guidance_check'), su)
        import consensus_gap  # Kilian 2026-11-24: consensus rows and each gap explanation are cited figures the checkers open
        for it_, v_, b_, u_ in consensus_gap.gate_items(RI, su): add('supervisor consensus', it_, v_, b_, u_)
        # Normalizing assumptions (Kilian 2026-11-03, MOD 24% tax): norm_check.py. Script fails cost no fetch; an anchored
        # row is checked like a cited figure; a row off its anchor goes to the text agent with its bridge.
        NR = norm_check.check_rows(RI)
        if keep is not None:  # carried rows come back: normalizing rows after a new filing or when not ok; any row > STALE_DAYS
            new_filing = bool(U.get('filings_since_base'))
            for r in NR:
                if r['row'] and r['input'] not in keep and (new_filing or r['status'] != 'ok'):
                    keep.add(r['input']); recheck.append(dict(input=r['input'], why='new filing' if new_filing else r['status']))
            for i in RI.get('inputs_detail', []):
                if i.get('input') in keep or not U.get('base'): continue
                lc = norm_check.last_checked(RUNS, sym, U['base'], i.get('input'))
                if norm_check.stale(date, lc):
                    keep.add(i.get('input')); recheck.append(dict(input=i.get('input'), why=f'last clean check {lc}'))
        for r in NR:
            if keep is not None and r['row'] and r['input'] not in keep: continue
            a = r['anchor']; tag = f"supervisor model normalizing ({r['field']})"
            if r['status'] in ('unanchored', 'combined', 'missing_row'):
                norm_fail.append(dict(origin=tag, item=r['input'], value=str(r['value']), basis=(r['row'] or {}).get('basis', ''),
                                      source_url='', result=r['status'], page_shows='', checked_by='norm_check.py (script)',
                                      note={'unanchored': 'normalizing assumption with no cited anchor (company stated / adjusted rate / reported history); a derivation, confidence, label or agent votes are not evidence',
                                            'combined': 'one row covers several normalizing inputs; split it, one anchored row each',
                                            'missing_row': 'the set uses this normalizing input with no inputs_detail row'}[r['status']]))
                continue
            add(f'{tag} anchor', f"{r['input']} anchor ({a.get('kind', '')}, as of {a.get('as_of', '')}): {a.get('note', '')}", a.get('value'),
                {'company_stated': 'guidance', 'company_adjusted': 'reported'}.get(a.get('kind'), 'estimate'),
                su(a.get('source_ids')) + ([a['url']] if a.get('url') else []), a.get('fact_ids'), a.get('note', ''))
            if r['status'] in ('gap', 'no_number'):
                norm_arith.append(dict(origin=tag, item=r['input'], value=str(r['value']), anchor=str(a.get('value')),
                                       urls=su(r['row'].get('source_ids')), derivation=short(r['row'].get('derivation'), 1500)))
        for i in RI.get('inputs_detail', []):
            if keep is not None and i.get('input') not in keep: continue
            add('supervisor model', i.get('input'), i.get('value'), i.get('basis'), su(i.get('source_ids')), i.get('fact_ids'), i.get('derivation'))
        import gate_text_split as _GTS; _rend = _GTS.rendered(S)  # answered cards rendered by code (card_refresh.py): no claims to open
        for where, sen, ids in judgment_claims(RI, [c for i, c in enumerate(S.get('judgment_calls_for_kilian') or []) if i not in _rend], keep):
            if ids: add(f'supervisor {where}', f"claim (src {', '.join(map(str, ids))})", sen, 'claim', su(ids))
            else: claims_uncited.append(dict(origin=f'supervisor {where}', text=sen))
    if os.path.exists(f'{rd}/model_assumptions.json') and not update:
        M = J(f'{rd}/model_assumptions.json')
        for x in M.get('assumptions', []):
            rc = x.get('reconciled') or {}
            add(f"model {x.get('id')} reconciled", x.get('name'), f"{rc.get('value')} {x.get('unit', '')}", 'judgment', rc.get('source_urls') or [],
                derivation=f"supervisor: {rc.get('reasoning')} | sources {', '.join(rc.get('source_urls') or [])}")
            for a, v in (x.get('agents') or {}).items():
                for s in v.get('added_sources') or []:
                    add(f"model {x.get('id')} {a} (supervisor-added source)", x.get('name'), f"{v.get('value')} {x.get('unit', '')}", v.get('basis'), [s.get('url')])
    import timeliness  # Kilian 2026-11-17 (DY ConstructConnect Spring 2026 in a November round): forecast sources need a publication date and must be current
    fc_urls = timeliness.gate_prep(rd, __import__('datetime').date.today().isoformat(), {u for it in items for u in it['urls']})
    import speaker  # Kilian 2026-11-18 (NVDA: an analyst's '>3 GW' on CoreWeave's call booked as a company target): checkers record who said each transcript figure
    tr_urls = speaker.gate_prep(rd, {u for it in items for u in it['urls']})
    auto, todo, arith = [], [], []
    for it in items:
        cf = it.pop('comp_fields', None)
        if cf is not None:
            # A comps row (2026-11-04, Kilian "why are peer multiples failing"): each field is checked on its own against the
            # cited table ids of its kind (P/E vs .pe_*, EV/sales vs .ev_sales_*, growth vs .*growth*). Fields that match pass
            # by script; only the rest go to a page checker, so a table figure is never re-checked against a web page.
            # 0 / 0.0 is a placeholder for "not given" (11-03 AMBQ: agent_2 wrote 0.0 for every missing multiple).
            ids = [f for f in it['fact_ids'] if f in facts]
            done, left, bad = [], [], []
            for lab, x in cf:
                xs = nums(x)
                if not xs: left.append((lab, x, None)); continue
                kind = COMP_KINDS[lab]
                cand = [f for f in ids if any(k in facts[f].get('key', f.split('.', 1)[-1]) for k in kind)]
                hit = next((f for f in cand for v in xs if comp_near(v, facts[f])), None)
                if hit: done.append((lab, x, hit))
                elif cand: bad.append((lab, x, cand))  # cites a table id of this kind but gives another number: fails here, no page
                else: left.append((lab, x, None))
            for lab, x, cand in bad:
                norm_fail.append(dict(origin=it['origin'], item=f"{it['item'].split(' ')[0]} {lab}", value=str(x), basis=it['basis'],
                                      source_url=facts[cand[0]].get('source') or '', result='wrong', checked_by='peers.py table (script)',
                                      page_shows='; '.join(f"{f} = {facts[f]['value']:.4g}" for f in cand),
                                      note='the cited peer-table id holds a different value: copy the table value or cite the source you used instead'))
            if bad and not left:
                if done: it['table_checked'] = '; '.join(f'{l} {x} = {h} {facts[h]["value"]:.4g}' for l, x, h in done)
                continue
            if done:
                it['table_checked'] = '; '.join(f'{l} {x} = {h} {facts[h]["value"]:.4g}' for l, x, h in done)
            if not left:
                f0 = done[0][2] if done else (ids[0] if ids else None)
                it.update(result='ok', checked_by='peers.py / secfacts.py table (script)',
                          source_url=(facts[f0].get('source') or facts[f0].get('url')) if f0 else '')
                auto.append(it); continue
            if done:  # page checker sees only the fields the table does not cover
                it['item'] = short(f"{it['item'].split(' ')[0]} " + ' / '.join(l for l, _, _ in left) + f" (already checked against the peer table by script: {it['table_checked']})", 400)
                it['value'] = ' / '.join(str(x) for _, x, _ in left)
            (todo if it['urls'] else arith).append(it); continue
        if it['basis'] == 'claim':
            (todo if it['urls'] else arith).append(it); continue
        if it['fact_ids'] and all(f in facts for f in it['fact_ids']) and all(matches_fact(it['value'], facts[f]) for f in it['fact_ids']):
            it.update(result='ok', checked_by='secfacts.py (SEC XBRL companyfacts)', source_url=facts[it['fact_ids'][0]].get('url'))
            auto.append(it); continue
        if it['basis'] in ('estimate', 'judgment') and not it['urls']:
            arith.append(it); continue
        if it['basis'] in ('estimate', 'judgment'):
            arith.append(it)  # arithmetic/label check; its cited facts are checked where they appear as inputs
            continue
        todo.append(it)
    # dedupe by (url set, value), group by first URL
    seen = set(); groups = collections.OrderedDict()
    for it in todo:
        key = (tuple(sorted(it['urls'])), it['value'].lower())
        if key in seen: continue
        seen.add(key)
        groups.setdefault(it['urls'][0] if it['urls'] else '(no source cited)', []).append(it)
    for u in sorted(fc_urls - set(groups)):  # an outside forecast the set uses outside the rows in scope (driver_build note, card, correction): opened for its date
        groups[u] = [dict(origin='timeliness.py (forecast the set uses)', item='publication date of this forecast, and any newer edition or forecast of the same series',
                          value='published date', basis='timeliness', urls=[u], fact_ids=[], derivation='')]
    # Kilian 2026-11-18 (ABT, 13 rounds; the gate-round cap (gate_rounds.py)): a re-gate checks only what changed since the last merged round
    import gate_rounds as GR
    rn = GR.round_no(rd) if update else 0; P = dict(carried=[], basis=None, scope_text='')
    if update:
        os.makedirs(f'{gd}/prev', exist_ok=True)  # last round's agent outputs: never merged into this round by accident
        import gate_text_split as GTS
        for f in os.listdir(gd):
            if GTS.PREV_RE.match(f): os.replace(f'{gd}/{f}', f'{gd}/prev/{f}')
        P = GR.plan(rd, rn, groups, arith, claims_uncited, norm_arith, S)
        groups, arith, claims_uncited, norm_arith = P['groups'], P['arith'], P['claims'], P['norm']
        if rn: GR.save_rows(gd, P['rows'])
        import gate_carry  # Kilian 2026-11-23 (AVGO, 130 figures re-opened): only figures whose value, claim, source or derivation moved are opened
        groups, arith, cf, cb = gate_carry.carry(rd, rn, groups, arith)
        claims_uncited, cc = gate_carry.carry_claims(rd, claims_uncited, judgment_claims)
        if cc: cb += f'; {len(cc)} uncited claim sentence(s) unchanged since the base gate carried, {len(claims_uncited)} to the text agent'
        P['carried'] = P['carried'] + cf + cc; P['basis'] = '; '.join(x for x in (P['basis'], cb) if x)
    json.dump(dict(round=rn, basis=P['basis'], results=P['carried']), open(f'{gd}/carried.json', 'w'), indent=1)
    import consensus_fetch  # Kilian 2026-11-24 ("the checker needs to be able to access nasdaq api"; "i approve the fetch script")
    groups, cons_ok, feed_txt = consensus_fetch.auto(groups); auto += cons_ok
    if cons_ok or feed_txt: print(sym, f'consensus feeds: {len(cons_ok)} row(s) checked by script against the live Nasdaq/Zacks feed, '
                                       f'{sum(len(groups[u]) for u in feed_txt if u in groups)} to a checker with the feed printed')
    import source_snap as SS  # RULES.md 39 (Kilian 2026-12-02: "i also don't understand how it ever happens that you find a cited source that you can't open")
    snaps, refused = SS.gate(rd, groups, fc_urls)
    json.dump(refused, open(f'{gd}/unopenable.json', 'w'), indent=1)
    if refused:
        print(sym, f'{len(refused)} cited source(s) cannot be opened or dated by script (gate/unopenable.json):')
        for r_ in refused: print(f"  - {r_['url']}\n      {r_['reason']}\n      cites: {'; '.join(r_['figures'])[:300]}")
        raise SystemExit(f'REFUSED (RULES.md 39, source_snap.py): {len(refused)} cited source(s) above cannot be opened or dated. Replace each '
                         f'with a source that shows the figure (check it with python3 {HERE}/source_snap.py add {rd} URL), then run the gate again. '
                         'No checker has started.')
    urls = list(groups)
    if update and rn > GR.MAX_ROUNDS and P.get('changed') is not None:  # RULES 56 (Kilian 2026-12-29 "i told you one round and done"): no checker again, code holds the fixes
        import gate_text_split as GTS
        cl_ = GTS.closed_by_render(S, P.get('recheck') or [], P['secs'], GR.place); auto += cl_; sg_ = {(x.get('origin'), x.get('item'), str(x.get('value'))) for x in cl_}  # rows on answered cards code re-rendered
        A_, T_, new_ = GR.code_check(rd, rn, groups, [x for x in P.get('recheck') or [] if (x.get('origin'), x.get('item'), str(x.get('value'))) not in sg_], P['changed'], P['secs'], S)
        json.dump(dict(items=len(items), auto=len(auto), arithmetic=len(arith), to_open=0, urls=len(urls), shards=1, groups=groups, arith=arith, round=rn, carried=len(P['carried']), carry_basis=P['basis'],
                       text_parts=[dict(name='main', kind='main', brief=None, out='shard_text.json', ja=[], jc=[], recheck=len(T_), explains=0)]), open(f'{gd}/checklist.json', 'w'), indent=1)
        import gate_carry; gate_carry.save_checklist_copy(gd, rn)
        for f_, x_ in (('auto', auto), ('norm', dict(failures=norm_fail, to_text=norm_arith, rechecked_carried=recheck)), ('shard_1', dict(results=A_)), ('shard_text', dict(results=T_))): json.dump(x_, open(f'{gd}/{f_}.json', 'w'), indent=1)
        print(sym, f'CODE CHECK (RULES 56): the one round of checkers is over, no agent is started. {len(new_) + len(arith)} row(s) changed since that nobody read; tell Kilian in one line what and why' + ''.join(f'\n  - {x}' for x in new_[:12]))
        gate_merge(date, sym); return
    shards = [urls[i:i + per_shard] for i in range(0, len(urls), per_shard)]
    import gate_text_split as GTS  # Kilian 2026-11-30 ("make it faster"): the text check runs as parallel parts, each item in exactly one
    for f in os.listdir(gd):
        if GTS.BRIEF_RE.match(f): os.remove(f'{gd}/{f}')  # last round's part briefs (this round writes its own)
    full = P.get('changed') is None
    TP = [] if P.get('text_empty') else GTS.split(S, None if full else P['changed'], P.get('recheck') or [], P.get('secs'), GR.place,
                                                  calc_has_work=bool(arith or claims_uncited or norm_arith))
    _closed = GTS.closed_by_render(S, P.get('recheck') or [], P.get('secs'), GR.place)  # Kilian 2026-12-02: rows on re-rendered answered cards
    if _closed: auto += _closed; print(sym, f'{len(_closed)} earlier failure(s) on answered cards closed by script: the cards are re-rendered from the booked set (card_refresh.py)')
    if TP and not full and not TP[0]['recheck'] and all(k.startswith(('ja:', 'jc:')) for k in P['changed']): TP = TP[1:]  # no prose part changed
    if update:  # Kilian 2026-11-30: every pre-gate diff explanation since the last merged round is verified by an independent checker
        _gr = (U.get('gate_rounds') or []); _since = None
        if rn >= 2 and len(_gr) >= 2: _since = _gr[-2].get('utc')
        _ex = GTS.explanations(rd, _since)
        if _ex:  # RULES 56: checked inside the round's main text part, not by extra checker agents
            if TP and TP[0]['kind'] == 'main': TP[0]['explains'] = _ex
            else: TP = TP + [GTS.explain_part(_ex)]
    json.dump(dict(items=len(items), auto=len(auto), arithmetic=len(arith), to_open=sum(len(v) for v in groups.values()),
                   urls=len(urls), shards=len(shards), groups=groups, arith=arith, round=rn, carried=len(P['carried']), carry_basis=P['basis'],
                   text_parts=[dict(name=p['name'], kind=p['kind'], brief=p['brief'], out=p['out'], ja=p['ja'], jc=p['jc'], recheck=len(p['recheck']),
                                    explains=len(p.get('explains') or [])) for p in TP]),
              open(f'{gd}/checklist.json', 'w'), indent=1)
    if update: import gate_carry; gate_carry.save_checklist_copy(gd, rn)
    json.dump(auto, open(f'{gd}/auto.json', 'w'), indent=1)
    json.dump(dict(failures=norm_fail, to_text=norm_arith, rechecked_carried=recheck), open(f'{gd}/norm.json', 'w'), indent=1)
    import project_rules; RULES_SHORT, RULES = project_rules.text(task='shard'), project_rules.text(task='text')
    tpl = open(f'{HERE}/agents/gate_shard.md').read().split('\n---\n', 1)[1]
    for n, us in enumerate(shards, 1):
        block = []
        for u in us:
            block.append(f'### {u}' + ('  [FORECAST SOURCE: record published / source_kind / newer_found]' if u in fc_urls else '')
                         + ('  [TRANSCRIPT: record speaker / speaker_role / speaker_firm on every row]' if u in tr_urls else ''))
            if SS.brief_line(snaps.get(u)): block.append(SS.brief_line(snaps.get(u)))
            block += [f"- [{it['origin']}] {it['item']} = {it['value']} ({it['basis']})" for it in groups[u]]
            if u in feed_txt: block.append(f'  CONSENSUS FEED (do not WebFetch; re-print with python3 {HERE}/consensus_fetch.py {u}):\n{feed_txt[u]}')
        b = tpl.replace('{{SYMBOL}}', sym).replace('{{DATE}}', date).replace('{{DIR}}', rd).replace('{{VAL_DIR}}', HERE).replace('{{N}}', str(n)) \
               .replace('{{OUT}}', f'{gd}/shard_{n}.json').replace('{{CHECKLIST}}', '\n'.join(block)).replace('{{PROJECT_RULES}}', RULES_SHORT)
        open(f'{gd}/brief_shard_{n}.md', 'w').write(b)
    t0 = open(f'{HERE}/agents/gate_text.md').read().split('\n---\n', 1)[1]
    ar = '\n'.join(f"- [{it['origin']}] {it['item']} = {it['value']} ({it['basis']}): {it['derivation'] or 'NO DERIVATION GIVEN'}" for it in arith)
    if os.path.exists(f'{gd}/brief_text.md') and not TP: os.remove(f'{gd}/brief_text.md')
    for p_ in TP:
      t = GTS.header(p_, S, len(TP), (P.get('scope_head') or '') if not full else '').replace('{{', '{ {') + GTS.strip_lists(t0, p_['kind'], any(q['kind'] == 'calc' for q in TP))
      open(f"{gd}/{p_['brief']}", 'w').write(t.replace('{{PROJECT_RULES}}', RULES).replace('{{SYMBOL}}', sym).replace('{{DATE}}', date).replace('{{DIR}}', rd).replace('{{VAL_DIR}}', HERE)
                                          .replace('{{OUT}}', f"{gd}/{p_['out']}").replace('{{ARITH}}', ar or '(none)')
                                          .replace('{{CLAIMS}}', '\n'.join(f"- [{x['origin']}] {x['text']}" for x in claims_uncited) or '(none)')
                                          .replace('{{NORM}}', '\n'.join(f"- [{x['origin']}] {x['item']} = {x['value']} vs anchor {x['anchor']}; bridge sources {', '.join(u for u in x['urls'] if u) or 'NONE CITED'}: {x['derivation'] or 'NO DERIVATION GIVEN'}" for x in norm_arith) or '(none)'))
    print(sym, f'{len(items)} cited figures: {len(auto)} checked by script, {len(arith)} arithmetic/label, '
               f'{sum(len(v) for v in groups.values())} to open across {len(urls)} URLs -> {len(shards)} shard briefs + brief_text.md in {gd}; '
               f'normalizing: {len(norm_fail)} failed by script, {len(norm_arith)} off anchor to text agent, {len(recheck)} carried rows rechecked; '
               f"judgment claims: {sum(1 for it in items if it['basis'] == 'claim')} cited to open, {len(claims_uncited)} uncited to text agent")
    if TP: print(sym, f"{len(TP)} text part(s), run in parallel with the shards: " + ', '.join(f"{gd}/{p_['brief']}" for p_ in TP))
    if rn: print(sym, f'gate round {rn}' + (f"; {P['basis']}" if P['basis'] else ''))
    if not TP:  # nothing in supervisor.json changed and nothing to re-check: no text agent this round
        print(sym, 'text agent not needed: nothing in supervisor.json changed since the last merged round (checklist text_parts is empty)')

def gate_merge(date, sym):
    rd = f'{RUNS}/{date}/{sym}'; gd = f'{rd}/gate'
    tag = lambda rows, src: [dict(r, _src=src) for r in rows]  # _src: which check wrote the row (re-gates carry shard/text rows)
    res = tag(J(f'{gd}/auto.json'), 'script'); missing = []
    C = J(f'{gd}/checklist.json')
    for n in range(1, C['shards'] + 1):
        p = f'{gd}/shard_{n}.json'
        if os.path.exists(p): res += tag(J(p).get('results', []), 'shard')
        else: missing.append(p)
    import gate_text_split as GTS  # one file per text part (checklist text_parts), or the single shard_text.json of older rounds
    for f in GTS.out_files(C):
        p = f'{gd}/{f}'
        if os.path.exists(p): res += tag(J(p).get('results', []), 'text')
        else: missing.append(p)
    if missing: print('missing shard files:', missing); sys.exit(1)
    if os.path.exists(f'{gd}/carried.json'): res += J(f'{gd}/carried.json').get('results', [])  # gate_rounds.py: unchanged rows keep their result
    if os.path.exists(f'{gd}/norm.json'): res += tag(J(f'{gd}/norm.json').get('failures', []), 'script')  # norm_check.py script failures
    import timeliness; res += timeliness.gate_check(rd, agent_rows=res)  # Kilian 2026-11-17: stale or undated forecast sources fail (RULES.md 14)
    import speaker; res += speaker.gate_check(rd, agent_rows=res)  # Kilian 2026-11-18: transcript figures need a company speaker (RULES.md 15)
    import forecast_lint; res += forecast_lint.gate_rows(date, sym)  # Kilian 2026-11-09: guide-level / back-solved / trend-only years fail the gate
    import consensus_gap; res += consensus_gap.gate_rows(date, sym)  # Kilian 2026-11-24 (APP): a year >5% from consensus with no outside explanation is unsupported
    if os.path.exists(f'{gd}/xbrl_check.json'):  # script-verified XBRL actuals rows (gate_prep, update rounds)
        res += [dict(origin='xbrl_actuals.py verify', item=r['input'], value=r['value'], basis='filing', source_url=(r['filings'] or [''])[-1],
                     result='ok', note=r['note']) for r in J(f'{gd}/xbrl_check.json').get('passed', [])]
    fails = [r for r in res if r.get('result') not in ('ok',)]
    # Kilian 2026-11-24 card "Gate skips text you never see": rows from text he never sees are not gated (kept, never failures)
    unseen = re.compile(r'^supervisor (changes|disagreements|comps_review|long_dated_review)\b')
    not_gated = [dict(r, not_gated='text Kilian never sees (Kilian 2026-11-24)') for r in fails if unseen.match(str(r.get('origin') or ''))]
    if not_gated:
        fails = [r for r in fails if not unseen.match(str(r.get('origin') or ''))]
        res = [r for r in res if not (r.get('result') != 'ok' and unseen.match(str(r.get('origin') or '')))]
        json.dump(not_gated, open(f'{gd}/not_gated.json', 'w'), indent=1)
        print(sym, f'{len(not_gated)} row(s) from changes / disagreements / comps_review / long_dated_review not gated (gate/not_gated.json)')
    import gate_accept as GA; fails, owner = GA.auto_owner(rd, sym, date, fails)  # Kilian 2026-11-30: a finding on a figure his decided card states is closed by that card
    if owner:
        json.dump(owner, open(f'{gd}/owner_decided.json', 'w'), indent=1)
        print(sym, f'{len(owner)} finding(s) closed by a card Kilian decided (gate/owner_decided.json, rule_overrides.jsonl):')
        for o_ in owner: print(f"  - {o_['result']}: {str(o_.get('item'))[:100]} <- card {o_['owner_override']['card']} ({o_['owner_override']['quote']})")
    ok = [r for r in res if r.get('result') == 'ok']
    json.dump(dict(results=res, failures=fails), open(f'{gd}/merged.json', 'w'), indent=1)
    import gate_rounds as GR; rn, must = GR.must_card(rd, fails)  # Kilian 2026-11-18 (the gate-round cap (gate_rounds.py))
    if rn: json.dump(dict(round=rn, results=res, failures=fails), open(f'{gd}/merged_r{rn}.json', 'w'), indent=1)
    if not fails:
        audit = dict(date=date, symbol=sym, clean=True, checked=len(res), ok=len(ok), failures=[], open_failures=[], accepted_carried=owner,
                     method='split gate (run_digest.py gate): script check against SEC XBRL + shard agents by source URL',
                     verified=[dict(item=r.get('item'), value=r.get('value'), basis=r.get('basis'), source_url=r.get('source_url'),
                                    checked=date, feeds=r.get('origin')) for r in ok])
        if os.path.exists(f'{rd}/update.json'):  # name_update.py round: this audit covers the changed rows; the base round's covers the rest
            u = J(f'{rd}/update.json')
            audit.update(scope=f"model update ({u.get('mode')}): changed rows of the reconciled set and its guidance_check",
                         base_audit=f"runs/{u.get('base')}/{sym}/citation_audit.json")
        json.dump(audit, open(f'{rd}/citation_audit.json', 'w'), indent=1)
        print(sym, f'clean: {len(res)} checked, all ok -> citation_audit.json')
    else:
        t = open(f'{HERE}/agents/gate_fix.md').read().split('\n---\n', 1)[1]
        import project_rules
        open(f'{gd}/brief_fix.md', 'w').write(t.replace('{{PROJECT_RULES}}', project_rules.text(task='fix')).replace('{{SYMBOL}}', sym).replace('{{DATE}}', date).replace('{{DIR}}', rd).replace('{{VAL_DIR}}', HERE)
                                             .replace('{{N_FAIL}}', str(len(fails))).replace('{{N_ALL}}', str(len(res)))
                                             .replace('{{ROUND_NOTE}}', GR.fix_note(rn, must) if rn else ''))
        print(sym, f'{len(fails)} of {len(res)} failed -> run one agent on {gd}/brief_fix.md' + (' (one pass: code holds the fixes, `name_update.py gate` again starts no checker)' if rn else ''))
        if must:
            print(sym, f'MUST-CARD ({len(must)}, round {rn} >= 2; the gate-round cap (gate_rounds.py)): card these to Kilian now, do not re-gate them (gate/must_card.json):')
            for m in must: print(f"  - {m['result']}: [{m['origin']}] {str(m['item'])[:140]}")
            print(sym, '  the small-flag rule (small_flag.py): once sized, a row whose options all move < 0.5% is noted, not carded, after the feeds-forward check '
                  f'(python3 {HERE}/small_flag.py suggest {os.path.basename(os.path.dirname(rd))} {sym})')

if __name__ == '__main__':
    if sys.argv[1] == 'claims':  # driver-set gates (driver_models/GATE.md, GATE_Q.md): list the judgment claims to open
        st = J(sys.argv[2]); RI = st.get('model_inputs') or st
        sp = sys.argv[3] if len(sys.argv) > 3 else None
        if not sp and st.get('live_round'):
            sp = f"{RUNS}/{st['live_round']}/{st.get('symbol') or os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[2]))))}/supervisor.json"
        S = J(sp) if sp and os.path.exists(sp) else {}
        src = {i: x.get('url') for i, x in enumerate(S.get('sources', []), 1)}
        for where, sen, ids in judgment_claims(RI, st.get('judgment_calls_for_kilian') or S.get('judgment_calls_for_kilian')):
            print(f"- [{where}] {sen}\n    open: {', '.join(src.get(i) or f'src {i} (resolve in notes.md)' for i in ids) or 'NO SOURCE CITED: back it with a cited source or flag it'}")
        sys.exit(0)
    cmd, date, syms = sys.argv[1], sys.argv[2], [s.upper() for s in sys.argv[3:]]
    for s in syms:
        if cmd == 'gate-update': gate_prep(date, s, update=True); continue
        {'sup': sup_digest, 'revise': revise_slices, 'gate': gate_prep, 'gate-merge': gate_merge}[cmd](date, s)

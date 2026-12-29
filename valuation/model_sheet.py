"""Live spreadsheet of the driver model (model_engine.py; the deprecated line-item standard model on pre-2026-10-26 sets) for one name: the supervisor's reconciled
assumption set as editable inputs, and every step of the engine (projection, DCF to the horizon, horizon multiples,
sum of the parts, custom legs, net-debt bridge, scenarios, lognormal mixture and its quantiles) as live formulas.
Kilian 2026-10-13 15:03Z: the page's model button links to this model. The verified .xlsx is imported into the name's
Claude Sheet (`name_update.py sheet`, agents/claude_sheet_upload.md; Claude Sheets only since Kilian 2026-11-24); the page's
Sheet link reads data/model_sheets.json. Renamed from model_gsheet.py 2026-11-30 (Kilian).
A set with segment_build (2026-10-21) gets segment revenue / EBIT rows on Model and on each Calc tab (growth and margin by
segment and year, scenario deltas on every segment), net sales and EBIT as their sums plus years[].corporate_ebit, the
segment base revenues on Valuation; sets without it build exactly as before.
Quarterly driver sets (2026-11-09, Kilian "yes fix it"): the Quarters tab holds the drivers,
constants and named lines by quarter (base year first) and builds every forecast quarter with the driver_build.quarters EXPRs as
formulas (xl()); Model segment growth / margin, corporate EBIT (or total growth / margin) and built D&A / capex / SBC ratios are
the sums of the quarters; driver_build.set / .ntm numbers are formulas over the drivers by fiscal year and their cells link there.
verify() also ties every Quarters cell to the engine's quarter rows.

Usage: python3 model_sheet.py DATE SYM  -> runs/DATE/SYM/driver_model_SYM.xlsx (std_model_SYM.xlsx: line-item sets, and every
Sheet built before the 2026-11-14 rename; verify finds either via xlsx_path)
The sheet must reproduce model_engine.json (supervisor median and research target (12m), data key fair_value); check after LibreOffice recalculation
with `python3 model_sheet.py verify DATE SYM` (needs libreoffice-calc).
"""
import json, os, sys, re, datetime as dt, subprocess, shutil, tempfile
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter as L
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import same
import model_engine as ME

BLUE = Font(color='0000FF'); BOLD = Font(bold=True); TITLE = Font(bold=True, size=13); GREY = Font(color='666666', italic=True)
HEAD = PatternFill('solid', fgColor='E8EEF7')
F_M, F_PS, F_PCT, F_D, F_X = '#,##0;(#,##0)', '0.00', '0.0%', 'yyyy-mm-dd', '0.00"x"'
DRIVERS = [('revenue_growth', 'Revenue growth', F_PCT), ('ebit_margin', 'EBIT margin', F_PCT), ('tax_rate', 'Tax rate', F_PCT),
           ('da_pct_rev', 'D&A % revenue', F_PCT), ('capex_pct_rev', 'Capex % revenue', F_PCT),
           ('nwc_pct_incr_rev', 'Working capital % of revenue increase', F_PCT), ('sbc_pct_rev', 'Stock comp % revenue', F_PCT),
           ('shareholder_returns', 'Shareholder returns ($)', F_M), ('shareholder_returns_pct_rev', 'Shareholder returns % revenue', F_PCT),
           ('other_uses', 'Other uses of cash ($: M&A, investments)', F_M), ('adj_ebitda_addback_pct_rev', 'Adj. EBITDA addback % revenue', F_PCT)]
REQUIRED = {'revenue_growth', 'ebit_margin', 'tax_rate'}
GP_DRV = ('gross_margin', 'Gross margin', F_PCT)  # 2026-11-16 (Kilian card 'B'): only on sets that state a gross margin (EV/gross profit)

def d(s): return dt.date.fromisoformat(s[:10])

def _hl(u):
    """Sources link as a HYPERLINK formula: Claude Sheets import drops plain cell hyperlinks but keeps link formulas (Kilian 2026-11-24).
    Excel caps HYPERLINK text args at 255 chars, so a longer URL stays plain text (its cell hyperlink still set)."""
    q = u.replace('"', '%22')
    return f'=HYPERLINK("{q}","{q}")' if len(q) <= 255 else u


def put(ws, ref, v, fmt=None, font=None, wrap=False, fill=None):
    c = ws[ref]; c.value = v
    if fmt: c.number_format = fmt
    if font: c.font = font
    if wrap: c.alignment = Alignment(wrap_text=True, vertical='top')
    if fill: c.fill = fill
    return c

def agent_own_view(path):
    """A forecaster file with no engine set (written before forecasters wrote model_inputs, or carried into update rounds):
    its own fair value and its own 12-month ladder's 25th/50th/75th percentiles, with the file's date, for the Agents tab."""
    import math
    try: a = json.load(open(path))
    except Exception: return None
    fv = (a.get('fair_value') or {}).get('value') if isinstance(a.get('fair_value'), dict) else a.get('fair_value')
    lad = sorted((float(x['K']), float(x['p'])) for x in (a.get('ladder') or []) if x.get('K') and x.get('p') is not None)
    def q(level):  # P(close >= K) falls with K; the level-th percentile is where it crosses 1 - level (log-K interpolation)
        tgt = 1 - level
        for (k0, p0), (k1, p1) in zip(lad, lad[1:]):
            if p0 >= tgt >= p1 and p0 != p1: return round(math.exp(math.log(k0) + (p0 - tgt) / (p0 - p1) * (math.log(k1) - math.log(k0))), 2)
        return None
    note = (f"Forecaster's own valuation as of {a.get('as_of', '?')}; this file has no engine assumption set, so B is its own "
            "fair value and C-E its own 12-month ladder. Carried from the base round; the target comes from the driver model.")
    return dict(fv=round(float(fv), 2) if fv is not None else None, q50=q(.5), q25=q(.25), q75=q(.75), note=note)

def header(ws, row, labels, col=1):
    for j, t in enumerate(labels):
        c = put(ws, f'{L(col + j)}{row}', t, font=BOLD); c.fill = HEAD

def section(ws, row, text, ncols):
    for j in range(ncols): ws[f'{L(1 + j)}{row}'].fill = SECT
    put(ws, f'A{row}', text, font=BOLD)

def num(x):
    return None if x is None or x == '' else x

GREEN = Font(color='008000'); SECT = PatternFill('solid', fgColor='D9E2F0'); ITAL = Font(italic=True, color='444444')
F_BP = '0" bp";-0" bp"'; F_EPS = '$0.00'

_XFN = dict(min='MIN', max='MAX', abs='ABS', sqrt='SQRT', log='LN', exp='EXP')

def xl(expr, ref):
    """A model_drivers EXPR (Python arithmetic over names) as spreadsheet formula text (no leading '='); ref(name) returns the
    cell for a name and raises KeyError for an unknown one (2026-11-09, Kilian "yes fix it": the drivers feed the cells)."""
    import ast
    from decimal import Decimal
    OP = {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.Div: '/', ast.Pow: '^'}
    CMP = {ast.Eq: '=', ast.NotEq: '<>', ast.Lt: '<', ast.LtE: '<=', ast.Gt: '>', ast.GtE: '>='}
    def f(n):
        if isinstance(n, ast.Expression): return f(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            t = repr(n.value); return format(Decimal(t), 'f') if 'e' in t.lower() else t
        if isinstance(n, ast.Name): return ref(n.id)
        if isinstance(n, ast.BinOp) and type(n.op) in OP: return f'({f(n.left)}{OP[type(n.op)]}{f(n.right)})'
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub): return f'(-{f(n.operand)})'
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.UAdd): return f(n.operand)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _XFN and not n.keywords:
            return f"{_XFN[n.func.id]}({','.join(f(a) for a in n.args)})"
        if isinstance(n, ast.IfExp): return f'IF({f(n.test)},{f(n.body)},{f(n.orelse)})'
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in CMP: return f'({f(n.left)}{CMP[type(n.ops[0])]}{f(n.comparators[0])})'
        if isinstance(n, ast.BoolOp): return ('AND(' if isinstance(n.op, ast.And) else 'OR(') + ','.join(f(v) for v in n.values) + ')'
        raise ValueError(f'EXPR {expr!r}: {type(n).__name__} has no spreadsheet form')
    return f(ast.parse(str(expr).strip(), mode='eval'))

def _qplan(mi, raw, qb):
    """Row plan of the live Quarters tab (quarterly driver sets): columns B.. = every label of mi.quarters (the base year's
    four quarters first, so p_ / ly_ reach them); rows: the quarter build, then drivers, constants, named lines, wmean weights
    and the drivers by fiscal year (what driver_build.set / .ntm read)."""
    Qd = mi['quarters']; labs = list(Qd['labels']); nq = len(labs)
    drv = [x for x in raw.get('drivers') or [] if x.get('quarters')]
    consts = {k: v for k, v in (qb.get('constants') or {}).items() if isinstance(v, list) and len(v) == nq}
    P = dict(labs=labs, nq=nq, na=int(Qd.get('actual', 4)), ends=list(Qd['ends']), drv=drv, consts=consts, lines=qb.get('lines') or {},
             qseg=list((qb.get('segments') or {}).keys()), opt=[k for k in ('da', 'capex', 'sbc') if k in qb], gp='gross_profit' in qb, R={},
             nonop=('interest' in qb or 'other_income' in qb),  # 2026-11-20 (VST): the quarter's own interest / preferred lines feed the model EPS; other_income 2026-11-23
             ctax=('cash_tax' in qb or 'cash_tax_share' in qb), ctsh='cash_tax_share' in qb, fo='fcf_other' in qb)  # 2026-11-30 (T): cash taxes paid by quarter, for the levered FCF (FCF yield leg) only
    R = P['R']; r = 10
    for nm in P['qseg']: R[('srev', nm)] = r; R[('sebit', nm)] = r + 1; r += 2
    R['rev'] = r; r += 1
    if P['qseg']: R['corp'] = r; r += 1
    for k in ('ebit', 'ebit_m', 'da', 'capex', 'sbc') + (('gp',) if P['gp'] else ()) + ('tax', 'fcff') + (('int', 'oth', 'pref') if P['nonop'] else ()) + (('ctax',) if P['ctax'] else ()) + (('fo',) if P['fo'] else ()) + ('eps',): R[k] = r; r += 1
    r += 1; R['h_drv'] = r; r += 1
    for x in drv: R[('drv', x['id'])] = r; r += 1
    if consts:
        r += 1; R['h_const'] = r; r += 1
        for k in consts: R[('const', k)] = r; r += 1
    if P['lines']:
        r += 1; R['h_line'] = r; r += 1
        for k in P['lines']: R[('line', k)] = r; r += 1
    ids = {x['id'] for x in drv}
    P['wx'] = [x for x in drv if str(x.get('agg', '')).startswith('wmean:') and x['agg'][6:] not in ids]
    if P['wx']:
        r += 1; R['h_w'] = r; r += 1
        for x in P['wx']: R[('w', x['id'])] = r; r += 1
    r += 1; R['h_yr'] = r; R['yr_head'] = r + 1; r += 2
    for x in drv: R[('yr', x['id'])] = r; r += 1
    P['r_next'] = r + 1
    return P

def _ntm_weights(mi_r, H, key):
    """model_engine.ntm_set's year weights at horizon H (unrounded), for a quarterly set: [w_year1, ..., w_yearN]."""
    rows = ME.project(dict(mi_r, _allow_long=True)); qrows = ME.quarter_rows(mi_r, rows)
    if not qrows: return None
    D = dt.date.fromisoformat; a = D(H); b = a + dt.timedelta(days=365); spans = []
    for r in rows:
        qs = [q for q in qrows if q['fy'] == r['label']]
        if qs: spans.append((r['label'], D(qs[0]['start']), D(qs[-1]['end']), qs, r['i'] - 1))
    cov = (min(b, spans[-1][2]) - max(a, spans[0][1])).days; scale = 365 / cov if 0 < cov < 365 else 1.0
    ov = lambda s, e: max(0, (min(e, b) - max(s, a)).days); W = [0.0] * len(rows)
    for lab, s, e, qs, i in spans:
        if key == 'point': W[i] = 1.0 if s < a <= e else 0.0
        elif key == 'time': W[i] = ov(s, e) / 365 * scale
        else:
            tot = sum(q[key] for q in qs)
            W[i] = sum(q[key] * ov(D(q['start']), D(q['end'])) / (D(q['end']) - D(q['start'])).days for q in qs) / tot * scale if abs(tot) > 1e-12 else 0.0
    return W

def build(date, sym, out=None):
    import model_freeze; model_freeze.check(sym, 'model_sheet.py build')
    """Sell-side layout (Kilian 2026-10-13 16:43Z: "format more similarly to [public sell-side models] (but better)"):
    Summary (cover box, key estimates, legs, scenarios, checks) | Model (annual P&L and cash flow, actuals beside
    estimates, blue drivers, vs guidance and consensus) | Valuation (target derivation, 12-month EPS basis, DCF build,
    assumptions) | Sensitivity (three grids) | Distribution | Calc tabs (engine machinery per scenario) | Agents | Sources."""
    rd = f'{HERE}/runs/{date}/{sym}'
    import note_fill  # usage cut 1 (2026-12-15): figures written as {=path} tokens in notes are filled from the model
    sup = note_fill.render_all(ME.load(f'{rd}/supervisor.json'))
    as_of = sup.get('as_of', date); H_ = (ME.dt.date.fromisoformat(as_of) + ME.dt.timedelta(days=365)).isoformat()
    mi = ME.resolve_drivers(ME.extract(sup), horizon=H_)  # driver_build.ntm numbers at this round's horizon
    eng = json.load(open(f'{rd}/model_engine.json')) if os.path.exists(f'{rd}/model_engine.json') else {}
    spot = eng.get('spot')
    if spot is None:
        try: spot = json.load(open(f'{HERE}/priors/{date}/{sym}.json'))['spot']
        except Exception: spot = None
    # Fixed DCF (Kilian card 2026-10-21 08:05Z): the sheet takes the engine's script-set rate, weight, fade and terminal
    V2 = ME.dcf_policy().get('mode') == 'v2'; ctx = None
    if V2:
        _sp, _be = ME.prior_spot_beta(date, sym)
        mi_v2, _ = ME.apply_dcf_policy(mi, sym, spot if spot is not None else _sp, _be); ctx = mi_v2.get('_dcf')
        if len(mi_v2.get('years') or []) > ME.MAX_YEARS_NO_DCF: mi_v2 = dict(mi_v2, _allow_long=True)
        if ctx and len(mi['years']) >= ctx['fade_to_year']: ctx = None  # nothing to fade (legacy 10-year sets)
        ME.run_set(mi_v2, as_of)
    else: ME.run_set(mi, as_of)  # refuse to build a sheet for a set the engine rejects
    # 2026-10-26 (researched-name Sheets): what the formulas below cannot rebuild comes from the engine run of each tab's
    # deltas: driver-led scenario shifts (model_drivers resolves a scenario's driver deltas into line items), explicit
    # sum-of-the-parts parts that are not metric x multiple, rNPV / NAV / REIT legs and equity stakes.
    mi_e = mi_v2 if V2 else mi
    raw = ME.extract(sup)
    # 2026-11-16 EV/gross profit (Kilian card 'B'): gross profit rows, the gross margin driver and its scenario delta appear only
    # on sets that state a gross margin, so every other Sheet builds exactly as before
    GP = any(y.get('gross_margin') is not None for y in mi['years']); DRV_ = DRIVERS + ([GP_DRV] if GP else [])
    def eng_out(deltas):
        import copy as _c
        return ME.value(mi_e, as_of, None, _c.deepcopy(deltas) if deltas else None)
    def drv_shift(dd):
        """Line-item changes a scenario's driver deltas cause, keyed as the Calc tab uses them; unhandled paths listed."""
        import copy as _c
        if not dd or not raw.get('drivers'): return {}, []
        b0 = ME.resolve_drivers(_c.deepcopy(raw), horizon=H_); b1 = ME.resolve_drivers(_c.deepcopy(raw), _c.deepcopy(dd), horizon=H_); out, bad = {}, []
        def walk(x0, x1, path):
            if isinstance(x1, dict):
                for k_, v_ in x1.items():
                    if k_ in ('inputs_detail', 'reference', 'guidance_check', 'drivers', 'driver_build', 'scenarios', 'key_drivers', '_quarters', 'quarters', '_ntm_set'): continue
                    walk(x0.get(k_) if isinstance(x0, dict) else None, v_, path + (k_,))
            elif isinstance(x1, list):
                for i_, v_ in enumerate(x1): walk(x0[i_] if isinstance(x0, list) and i_ < len(x0) else None, v_, path + (i_,))
            elif isinstance(x1, (int, float)) and not isinstance(x1, bool):
                dv = x1 - (x0 if isinstance(x0, (int, float)) and not isinstance(x0, bool) else 0)
                if abs(dv) < 1e-12: return
                if path[0] == 'years' and len(path) == 3: out[('y', path[1], path[2])] = dv
                elif path[0] == 'segment_build' and path[-3:-2] == ('years',) or (path[0] == 'segment_build' and 'years' in path):
                    k_ = path[path.index('years') - 1]; out[('sg', k_, path[path.index('years') + 1], path[-1])] = dv
                elif path[0] == 'segment_build' and path[-1] == 'base_revenue': out[('sbase', path[-2])] = dv
                elif path[0] == 'horizon_multiples' and path[-1] in ('eps', 'fcf_per_share', 'value'): out[('hm', path[1], path[-1])] = dv
                elif path[0] == 'sotp' and path[1] == 'parts' and path[-1] in ('metric_value', 'value', 'multiple'): out[('sp', path[2], path[-1])] = dv
                elif path[0] == 'adjustments' and path[-1] == 'value': out[('adj', path[1])] = dv
                elif path[0] == 'segments' and path[-1] in ('ntm_metric', 'multiple'): out[('seg', path[1], path[-1])] = dv
                elif path == ('balance', 'net_debt_horizon'): out[('ndh',)] = dv
                else: bad.append('.'.join(map(str, path)))
        walk(b0, b1, ())
        return out, bad
    sop = (mi.get('sotp') or {}).get('parts') or []
    ENG_LEGS = [k for k in eng_out(None)['legs'] if k in ('rnpv', 'nav', 'p_affo', 'reit_nav')]
    _BR = eng_out(None).get('bridge') or {}  # 2026-11-02 horizon roll: stated bridge values roll from their own date (engine)
    _NDR = (_BR.get('net_debt') or {}).get('roll') or 0.0; _SHR = (_BR.get('shares') or {}).get('ratio') or 1.0
    fx = {}
    if os.path.exists(f'{rd}/facts.json'):
        _fp = json.load(open(f'{rd}/facts.json'))
        # 2026-10-26 (CCJ): a non-USD filer's XBRL actuals (CAD) must not sit beside USD projections; no history columns then
        if (_fp.get('currency') or 'USD') == 'USD' or mi.get('history_currency') == _fp.get('currency'):
            for x in _fp.get('facts', []): fx[x['key']] = x
    hy = sorted({int(k[-4:]) for k in fx if re.fullmatch(r'revenue_fy\d{4}', k)})[-3:]
    nh = len(hy); yrs = mi['years']; N = len(yrs); unit = mi.get('unit', '$M')
    # 2026-11-23 (DY): 'USD millions' sets got scale 1, so reported years sat in raw dollars beside $M forecasts (YoY -100%)
    _u = unit.upper().replace('USD', '').replace('US$', '').replace('$', '').strip()
    scale = 1e6 if _u in ('M', 'MM', 'MN', 'MILLION', 'MILLIONS') else (1e9 if _u in ('B', 'BN', 'BILLION', 'BILLIONS') else 1.0)
    rs = json.load(open(f'{rd}/result.json')) if os.path.exists(f'{rd}/result.json') else {}
    # downside (P10) and upside (P90) cases; the base case is the reconciled set itself (Kilian 2026-10-30), so no base Calc tab
    sc = {ME.SCEN_ALIAS.get(k, k): v for k, v in (mi.get('scenarios') or {}).items() if ME.SCEN_ALIAS.get(k, k) != 'base'}
    sc = {k: sc[k] for k in ('downside', 'upside') if k in sc}
    for k in sc:  # the guided quarter takes the engine's share of the case move (model_engine.guided_cap), so the Sheet equals the engine
        dl_, gq_ = ME.guided_cap(mi_e, as_of, sc[k].get('deltas') or {})
        if gq_ and gq_['scale'] < 1: sc[k] = dict(sc[k], deltas=dl_, guided_quarter=gq_)
    wb = openpyxl.Workbook(); S = wb.active; S.title = 'Summary'
    M = wb.create_sheet('Model'); V = wb.create_sheet('Valuation'); SE = wb.create_sheet('Sensitivity')
    D = wb.create_sheet('Distribution')
    CFN = 'Calc - research target (12m)'; CF = f"'{CFN}'"
    calc_names = {k: 'Calc - ' + re.sub(r'[^A-Za-z0-9 ]', '', k).strip().lower()[:16] for k in sc}
    for nm in [CFN] + list(calc_names.values()): wb.create_sheet(nm)
    G = wb.create_sheet('Agents'); R_ = wb.create_sheet('Sources')
    A = {}; IN = 'Valuation'

    # ================= Valuation: assumptions (inputs, blue) =================
    b, bal, sh, tm, dr = mi['base'], mi.get('balance', {}), mi.get('shares', {}), mi.get('terminal', {}) or {}, mi.get('discount_rate') or {}
    w_dcf_ = (mi.get('dcf_weight', 0.0) or 0.0) if (ME.dcf_allowed(sym) and not V2) else 0.0  # Kilian 2026-10-21: no DCF unless allowed (dcf_policy)
    if ctx:  # v2: the script's rate and weight, a steady-state terminal at 3%
        w_dcf_ = ctx['weight']; dr = dict(wacc=ctx['wacc'], basis='set by model_engine.py (fixed DCF, Kilian 2026-10-21 08:05Z): ' + ctx['basis'])
        tm = dict(method='steady_state', growth=ctx['g'])
    NODCF = not ctx and not w_dcf_  # Kilian 2026-10-30 17:58Z 'skip dcf if weight 0': no DCF build, grid or DCF checks on the sheet
    if dr.get('wacc') is None: dr = dict(dr, wacc=0.10, basis='not used: no DCF leg (Kilian 2026-10-21); a placeholder so the DCF block still computes')
    bal_asof = bal.get('as_of', as_of); sh_asof = sh.get('as_of', bal_asof)
    hms = mi.get('horizon_multiples') or ([mi['horizon_multiple']] if mi.get('horizon_multiple') else [])
    segs, adjs, cus = mi.get('segments') or [], mi.get('adjustments') or [], mi.get('custom') or []
    # segment driver build (model_engine.seg_build, 2026-10-19): per-segment growth and margin; revenue and EBIT are the sums
    # plus years[].corporate_ebit. Empty for sets without segment_build, which keep the layout below unchanged.
    sbl = mi.get('segment_build') or []
    sbl = (sbl.get('segments') or []) if isinstance(sbl, dict) else sbl
    n_legs = 1 + len(hms) + (1 if segs else 0) + len(cus) + (1 if sop else 0) + len(ENG_LEGS)
    v0 = 4 + n_legs + 2 + 6 + 3 + 22 + 3  # rows taken by the derivation, EPS basis and DCF blocks above the assumptions
    scal = [('as_of', 'Run date (valuation as of)', d(as_of), F_D, True, ''),
            ('H', 'Target date (run date + 365 days)', f'=B{v0 + 1}+365', F_D, False, '12-month horizon'),
            ('unit', 'Money unit', unit, None, True, ''),
            ('ebit_basis', 'EBIT basis (gaap / adjusted)', (mi.get('ebit_basis') or 'gaap').split(' ')[0], None, True, 'gaap = after stock comp'),
            ('sbc_t', 'Stock comp treatment (cost / dilution)', mi.get('sbc_treatment', 'cost'), None, True, 'used only when EBIT is adjusted'),
            ('fy_end', 'Last reported fiscal year end', d(b['fy_end']), F_D, True, ''),
            ('rev0', f'Net sales, last reported year ({unit})', b['revenue'], F_M, True, ''),
            ('wacc', 'WACC', dr['wacc'], F_PCT, True, dr.get('basis', '')),
            ('tmeth', 'Terminal method (gordon / exit_multiple / steady_state)', tm.get('method', 'gordon'), None, not ctx, 'steady state set by the engine (fixed DCF)' if ctx else ''),
            ('g', 'Terminal growth', tm.get('growth', 0.02), F_PCT, True, ''),
            ('exit', 'Exit EV/EBITDA (exit_multiple only)', num(tm.get('exit_ev_ebitda')), F_X, True, ''),
            ('bal_asof', 'Balance-sheet date', d(bal_asof), F_D, True, ''),
            ('nd', f'Net debt / (net cash) at balance date ({unit})', bal['net_debt'], F_M, True, 'excludes operating leases'),
            ('minor', 'Minority interests + preferred stock', bal.get('minorities', 0) + bal.get('preferred', 0), F_M, True,
             f"minorities {bal.get('minorities', 0):,.0f} + preferred {bal.get('preferred', 0):,.0f}" if bal.get('preferred') else ''),
            ('ir', 'Interest rate on net debt / cash', bal.get('interest_rate', 0.05), F_PCT, True, ''),
            ('ndh', 'Net debt at target date (override; blank = bridge)', num(bal.get('net_debt_horizon')), F_M, True,
             f"stated for {bal['net_debt_horizon_date']}; rolled to the target date on the model's cash path (row 50)" if bal.get('net_debt_horizon_date') and bal.get('net_debt_horizon') is not None else ''),
            ('sh0', 'Diluted shares (M)', sh.get('diluted_now'), '#,##0.0', True, ''),
            ('sh_asof', 'Share count date', d(sh_asof), F_D, True, ''),
            ('shchg', 'Annual change in diluted shares', sh.get('annual_change', 0), F_PCT, True, 'net of buybacks and stock-comp dilution'),
            ('shh', 'Shares at target date (override; blank = ' + (f"driver {sh['path']} on the target date" if sh.get('path') else 'from annual change') + ')',
             num(sh.get('horizon')) if sh.get('horizon') else (None if (sh.get('path') and mi.get('quarters')) else (num(_BR.get('shares', {}).get('at_H')) if sh.get('path') else None)), '#,##0.0', True,
             f"stated for {sh['horizon_date']}; rolled to the target date on the share path ({sh.get('path') or 'annual change'}, Calc tabs)" if sh.get('horizon') and sh.get('horizon_date') else (f"driver {sh['path']} read on the target date on each Calc tab (share path block)" if sh.get('path') else '')),
            ('w_dcf', 'DCF weight', w_dcf_, F_PCT, True, (f"fixed DCF weight ({ctx['weight_why']}); the other methods share the rest in their own proportions" if ctx else 'Kilian 2026-10-21: 0 unless the name has a DCF leg (dcf_policy)')),
            ('w_sotp', 'Sum-of-the-parts weight', mi.get('sotp_weight', 0), F_PCT, True, ''),
            ('sv', 'Spread on a side with no downside/upside case (lognormal vol)', mi.get('scenario_vol', 0.15), F_PCT, True, ''),
            ('spot', 'Share price at the run', spot, F_PS, True, f'close used by the run ({date})')]
    fin_t = ME.financing_expected(mi.get('financing_events'), str(dt.date.fromisoformat(str(as_of)[:10]) + dt.timedelta(days=365)))[0] if mi.get('financing_events') else None
    if fin_t:  # probable financing events at expected value (model_engine.financing_expected, 2026-10-29); probability-weighted totals
        fn = '; '.join(f"{e.get('name')} p{e.get('probability', 0):.0%}" for e in mi.get('financing_events') or [])
        scal += [('fin_sh', 'Expected financing: shares added by target date (M)', fin_t['shares'], '#,##0.0', True, fn),
                 ('fin_nd', f'Expected financing: change in net debt at target date ({unit})', fin_t['net_debt'], F_M, True, 'probability x each event'),
                 ('fin_pf', f'Expected financing: preferred added ({unit})', fin_t['preferred'], F_M, True, ''),
                 ('fin_c', f'Expected financing: annual after-tax cost to common ({unit})', fin_t['annual_cost'], F_M, True, 'preferred dividends, coupon above the set rate')]
    if ctx: scal += [('ronic', 'Return on new capital after the fade (RONIC; floored at the WACC)', ctx['ronic'], F_PCT, True, 'tested default 15% unless the set argues another figure'),
                     ('fadeT', 'DCF fades the build to year', ctx['fade_to_year'], None, False, 'growth to the terminal rate by this year; capex to the steady state')]
    section(V, v0 - 1, 'Assumptions (blue = input; sources on the Sources tab)', 9)
    header(V, v0, ['Input', 'Value', 'Basis / note'])
    for k, (key, lab, v, fmt, inp, note) in enumerate(scal):
        r = v0 + 1 + k; put(V, f'A{r}', lab); put(V, f'B{r}', v, fmt, BLUE if inp else None); put(V, f'C{r}', note)
        A[key] = f'{IN}!$B${r}'
    r = v0 + 1 + len(scal) + 1
    header(V, r, ['Target multiple', 'Multiple', 'Weight', 'Basis (ntm / ltm)', 'EBITDA basis', 'Stated EPS', 'Stated FCF/share', 'Levered', 'Peer basis'])
    A['hm_rows'] = []
    for j, hm in enumerate(hms):
        rr = r + 1 + j; A['hm_rows'].append(rr)
        w = hm.get('weight'); w = w if w is not None else f'=(1-{A["w_dcf"]})/{len(hms)}'
        vals = [hm['metric'], hm['value'], w, hm.get('basis', 'ntm'), hm.get('ebitda', 'gaap'), num(hm.get('eps')),
                num(hm.get('fcf_per_share')), bool(hm.get('levered', True)), hm.get('peer_basis', '')]
        fm = [None, F_X if hm['metric'] != 'FCF yield' else F_PCT, F_PCT, None, None, F_EPS, F_EPS, None, None]
        for c, (v, f) in enumerate(zip(vals, fm)): put(V, f'{L(1 + c)}{rr}', v, f, BLUE if c < 8 else None)
    r = r + max(len(hms), 1) + 2
    header(V, r, ['Segment (sum of the parts)', 'NTM metric', 'Metric', 'Multiple', 'Note']); A['seg_rows'] = []
    for j, s in enumerate(segs):
        rr = r + 1 + j; A['seg_rows'].append(rr)
        for c, (v, f) in enumerate(zip([s.get('name', ''), s['ntm_metric'], s.get('metric', ''), s['multiple'], s.get('note', '')], [None, F_M, None, F_X, None])):
            put(V, f'{L(1 + c)}{rr}', v, f, BLUE if c < 4 else None)
    if not segs: put(V, f'A{r + 1}', 'none', font=ITAL)
    r = r + max(len(segs), 1) + 2
    header(V, r, ['Adjustment (equity level)', 'Value', 'Probability', 'Note']); A['adj_rows'] = []
    for j, s in enumerate(adjs):
        rr = r + 1 + j; A['adj_rows'].append(rr)
        for c, (v, f) in enumerate(zip([s.get('name', ''), s.get('value', 0), s.get('probability', 1), s.get('note', '')], [None, F_M, F_PCT, None])):
            put(V, f'{L(1 + c)}{rr}', v, f, BLUE if c < 3 else None)
    if not adjs: put(V, f'A{r + 1}', 'none', font=ITAL)
    r = r + max(len(adjs), 1) + 2
    header(V, r, ['Custom method', 'Value per share', 'Weight', 'Explanation']); A['cus_rows'] = []
    for j, s in enumerate(cus):
        rr = r + 1 + j; A['cus_rows'].append(rr)
        for c, (v, f) in enumerate(zip([s['name'], s['value_per_share'], s.get('weight', 0), s.get('explanation', '')], [None, F_EPS, F_PCT, None])):
            put(V, f'{L(1 + c)}{rr}', v, f, BLUE if c < 3 else None)
    if not cus: put(V, f'A{r + 1}', 'none', font=ITAL)
    r = r + max(len(cus), 1) + 2
    A['sp_rows'] = []
    if sop:  # explicit sum of the parts (model_engine sotp): metric x multiple parts are live; other methods show the engine's value
        so_ = mi['sotp']; b0_ = eng_out(None)['legs'].get('sotp_parts', {}).get('parts', {})
        header(V, r, ['Sum of the parts (explicit parts)', 'Method', 'Level (ev / equity)', 'Metric', 'Multiple', 'Ownership',
                      'Value (engine, other methods)', 'Note'])
        for j, p_ in enumerate(sop):
            rr = r + 1 + j; A['sp_rows'].append(rr); mth = p_.get('method', 'multiple')
            ev_ = (b0_.get(p_['name']) or {}).get('value')
            vals = [p_['name'], mth, p_.get('level', 'ev'), num(p_.get('metric_value')), num(p_.get('multiple')), p_.get('ownership', 1.0),
                    (p_.get('value') if mth == 'value' else (ev_ / p_.get('ownership', 1.0) if ev_ is not None and mth != 'multiple' else None)),
                    (p_.get('note') or '')]
            fm = [None, None, None, F_M, F_X, F_PCT, F_M, None]
            for c, (v, f) in enumerate(zip(vals, fm)): put(V, f'{L(1 + c)}{rr}', v, f, BLUE if c in (3, 4, 5) or (c == 6 and mth == 'value') else None)
        rr = r + 1 + len(sop); put(V, f'A{rr}', 'Holding-company discount'); put(V, f'B{rr}', so_.get('holdco_discount', 0.0), F_PCT, BLUE); A['sp_hd'] = f'{IN}!$B${rr}'
        put(V, f'A{rr + 1}', 'Sum-of-the-parts weight'); put(V, f'B{rr + 1}', so_.get('weight', 0), F_PCT, BLUE); A['sp_w'] = f'{IN}!$B${rr + 1}'
        put(V, f'C{rr}', 'Cash-flow, DCF, rNPV and NAV parts are valued by model_engine.py for each scenario (Calc tabs show the scenario value); the rest are live.', font=GREY)
        r = rr + 3
    DK = [('revenue_growth', 'Growth Δ', F_PCT), ('ebit_margin', 'Margin Δ', F_PCT), ('multiple', 'Multiple Δ (turns)', '0.0'),
          ('wacc', 'WACC Δ', F_PCT), ('multiple_pct', 'Multiple %Δ (FCF yield, EV/FCF, segments)', F_PCT), ('eps_pct', 'EPS %Δ (P/E, stated FCF/share)', F_PCT),
          ('custom_pct', 'Custom methods %Δ', F_PCT)] + ([('gross_margin', 'Gross margin Δ', F_PCT)] if GP else [])
    header(V, r, ['Case', 'Percentile'] + [x[1] for x in DK] + ['Story']); A['sc_rows'] = {}
    for j, (k, s) in enumerate(sc.items()):
        rr = r + 1 + j; A['sc_rows'][k] = rr; put(V, f'A{rr}', k)
        put(V, f'B{rr}', ME.SCEN_PCTL[k] / 100, F_PCT)
        for c, (dk, _, f) in enumerate(DK): put(V, f'{L(3 + c)}{rr}', (s.get('deltas') or {}).get(dk), f, BLUE)
        put(V, f'{L(3 + len(DK))}{rr}', s.get('story', ''), wrap=True)
        if (s.get('deltas') or {}).get('drivers'):  # driver-led set: the scenario moves its drivers (Calc tab shows the resolved line-item shifts)
            put(V, f'{L(4 + len(DK))}{rr}', 'driver deltas: ' + '; '.join(f'{k_} {"+" if (v_.get("pct", v_.get("add", 0)) or 0) >= 0 else ""}{v_.get("pct", v_.get("add"))}{" %" if "pct" in v_ else ""}' for k_, v_ in s['deltas']['drivers'].items() if isinstance(v_, dict)), wrap=True)
    A['sb_rows'] = []
    if sbl:  # segment build: base revenue per segment (growth and margin by year are on the Model tab)
        r = r + max(len(sc), 1) + 2
        header(V, r, ['Segment build (segment_build)', f'Base revenue ({unit})', 'Driver note (growth and EBIT margin by year: Model tab)'])
        for j, s in enumerate(sbl):
            rr = r + 1 + j; A['sb_rows'].append(rr)
            put(V, f'A{rr}', s.get('name', f'Segment {j + 1}')); put(V, f'B{rr}', s['base_revenue'], F_M, BLUE); put(V, f'C{rr}', s.get('driver_note', ''))
        rr = r + 1 + len(sbl); A['sb_sum'] = f'{IN}!$B${rr}'
        put(V, f'A{rr}', 'Sum of segment base revenues', font=BOLD); put(V, f'B{rr}', f'=SUM(B{r + 1}:B{rr - 1})', F_M, BOLD)
        put(V, f'C{rr}', f'=IF(ABS(B{rr}/{A["rev0"]}-1)<=0.02,"ties to the last reported net sales (within 2%)","FLAG: does not tie to the last reported net sales")')
    V.column_dimensions['A'].width = 52; V.column_dimensions['B'].width = 14; V.column_dimensions['C'].width = 14
    for c in range(4, 12): V.column_dimensions[L(c)].width = 13
    V.column_dimensions['J'].width = 60

    # Quarterly driver sets (2026-11-09, Kilian "yes fix it", AVGO thread): the Quarters tab builds every forecast quarter from
    # the driver rows with the driver_build.quarters EXPRs as formulas, and each Model fiscal year is the sum of its quarters.
    e0 = eng_out(None); QL = None; _qb = (mi.get('driver_build') or {}).get('quarters')
    if e0.get('quarters') and _qb and mi.get('quarters'): QL = _qplan(mi, raw, _qb)
    CQ = None
    if QL:  # 2026-11-09: rows of the engine quarter-row block every Calc tab carries (model_engine.quarter_rows / qsum / ntm_set)
        QL['reported'] = _qb.get('reported') or {}; QL['qtax'] = 'tax_rate' in _qb; QL['nwc_season'] = _qb.get('nwc_season')
        _D = lambda x: (lambda t: f'DATE({t.year},{t.month},{t.day})')(d(str(x)))
        _br = (e0.get('bridge') or {}).get('net_debt') or {}; _nd0 = bal.get('net_debt_horizon_date') if bal.get('net_debt_horizon') is not None else None
        CQ = dict(base_calc=CFN, row=dict(revenue=313, ebit=314, da=316, capex=317, sbc=318, nopat=321, ebitda=322, adj_ebitda=323, fcff=324, returns=325),
                  wins={'ntm': ('NTM window (target date to +365 days)', A['H'], f'{A["H"]}+365'), 'ltm': ('LTM window (target date -365 days to the target date)', f'{A["H"]}-365', A['H']),
                        'roll': ('Cash roll: balance date to target date', A['bal_asof'], A['H'])},
                  nd_date=_D(_nd0) if _nd0 else None, links=list(bal.get('net_debt_horizon_link') or []) if _nd0 or any(x_.get('to') for x_ in bal.get('net_debt_horizon_link') or []) else [],
                  shp=next((x_ for x_ in QL['drv'] if x_['id'] == sh.get('path')), None) if sh.get('path') else None,
                  sh_date=_D(sh['horizon_date']) if sh.get('horizon') and sh.get('horizon_date') else None, ntmw={}, ntmkey={})
        if sh.get('path') and not CQ['shp']: raise SystemExit(f'{sym}: shares.path {sh["path"]} is not a quarterly driver')
        if CQ['nd_date']: CQ['wins']['roll0'] = ('Cash roll: balance date to the stated net-debt date', A['bal_asof'], CQ['nd_date'])
        for j_, Lk in enumerate(CQ['links']):
            CQ['wins'][f'link{j_}'] = (f"Net-debt link {j_ + 1} ({Lk['key']})", _D(Lk['from']) if Lk.get('from') else A['bal_asof'], _D(Lk['to']) if Lk.get('to') else CQ['nd_date'])
        if GP: CQ['row']['gross_profit'] = 327  # 2026-11-16: raw quarter gross profit on row 326, fitted on 327
        rr_ = 329 if GP else 327; CQ['win'] = {}
        for wk in CQ['wins']: CQ['win'][wk] = rr_; rr_ += 2
        if QL.get('nonop'): CQ['row']['nonop_after'] = rr_; rr_ += 1  # 2026-11-23: (other income - interest) x (1 - tax) - preferred, per quarter
        if QL.get('ctax'): CQ['row']['tdef'] = rr_; rr_ += 1
        if QL.get('fo'): CQ['row']['fother'] = rr_; rr_ += 1  # 2026-11-30 (T): fcf_other + stock comp back (model_engine FCF yield leg, company FCF basis)  # 2026-11-30 (T): book tax less cash taxes paid, per quarter (model_engine tax_deferral)
        if QL.get('nonop') and not bal.get('net_debt_holds_interest'): CQ['row']['rcash'] = rr_; rr_ += 1  # 2026-12-29: net interest after tax + book tax not paid in cash + other cash items, per quarter (model_engine roll_cash)
        CQ['paid'] = {k_: [l_ for l_ in QL['labs'][4:QL['na']] if (QL['reported'].get(l_) or {}).get(k_) is not None] for k_ in ('shareholder_returns', 'other_uses', 'nwc_change')}
        for k_ in CQ['paid']:
            if CQ['paid'][k_]: CQ['row']['paid_' + k_] = rr_; rr_ += 1  # 2026-12-29: payouts filed quarters already made (model_engine payouts)
        CQ['row']['shq'] = rr_; CQ['row']['eps'] = rr_ + 1; rr_ += 2  # 2026-11-30 ONE EPS: the quarter's share count and model EPS (model_engine.value)
        _exs = sorted({tuple(h_.get('ex_segments')) for h_ in (mi.get('horizon_multiples') or []) if h_.get('ex_segments')})
        if len(_exs) > 1: raise SystemExit(f'{sym}: more than one ex_segments set on the P/E legs; the Sheet carries one')
        CQ['exs'] = list(_exs[0]) if _exs else []
        if CQ['exs']: CQ['row']['eps_x'] = rr_; rr_ += 1  # P/E on the quarter EPS less named segments' after-tax EBIT (META ex Reality Labs, Kilian card 2026-11-30)
        if not QL.get('nonop'): CQ['row']['ndr'] = rr_; CQ['row']['ndq'] = rr_ + 1; rr_ += 2  # no own lines: net debt rolled to each quarter's mid-point (model_engine nd_path)
        rr_ += 1; CQ['ntm_head'] = rr_; rr_ += 1
        for path_, spec_ in ((mi.get('driver_build') or {}).get('ntm') or {}).items():
            CQ['ntmw'][path_] = rr_; CQ['ntmkey'][path_] = (spec_.get('weight') if isinstance(spec_, dict) else None) or 'time'; rr_ += 1
            if CQ['ntmkey'][path_] not in ('time', 'point') and CQ['ntmkey'][path_] not in CQ['row']: raise SystemExit(f'{sym}: ntm weight {CQ["ntmkey"][path_]} has no quarter row')
        rr_ += 1; CQ['link_head'] = rr_; rr_ += len(CQ['links']) + 2; CQ['shp_row'] = rr_
    # Buyback re-price (2026-11-24, Kilian "Add the formula to the Sheet builder"; model_engine.buyback_extra /
    # apply_buyback_reprice): a Buybacks tab holds the research's retired shares by span at its price and the close the
    # nightly step stores (shares.buyback.reprice.price); extra shares on date t = sum over spans of
    # (1 - span price / close) x shares x the elapsed part of the span, clamped to 0..1. A set with a quarterly shares.path
    # driver gets its forecast quarters moved there (Quarters row = research path + extra at the engine's point date); a set
    # without a shares driver adds the extra at the target date to the diluted shares (after the stated-EPS count).
    BB = None; _bb = sh.get('buyback')
    if isinstance(_bb, dict) and 'retired' in _bb:
        _rp = _bb.get('reprice') or {}
        if sh.get('path') and not (CQ and CQ['shp']):
            if _rp.get('price'): raise SystemExit(f'{sym}: buyback re-price on an annual shares.path driver: no Sheet formula for it yet')
        else:
            BW = wb.create_sheet('Buybacks', index=wb.sheetnames.index('Valuation') + 1); BB = dict(tab='Buybacks', mode='path' if sh.get('path') else 'H')
            put(BW, 'A1', f'{sym} buyback re-price: the research\'s buybacks priced at the latest close (model_engine.buyback_extra)', font=TITLE)
            put(BW, 'A2', 'Extra shares on a date = sum over spans of (1 - span research price / close) x shares retired x the part of the span elapsed (0 to 1). '
                          'A higher close retires fewer shares (extra > 0). The dollars spent and the cash roll do not change. Blank close = no re-price.', font=GREY)
            put(BW, 'A4', 'Close the buybacks are re-priced at (stored nightly by buyback_reprice.py)'); put(BW, 'B4', num(_rp.get('price')), F_PS, BLUE)
            put(BW, 'C4', f"close of {_rp.get('date')} ({_rp.get('price_source') or 'daily closes'})" if _rp.get('price') else 'no re-price stored')
            put(BW, 'A5', 'Research buyback price (ref_price)'); put(BW, 'B5', float(_bb['ref_price']), F_PS, BLUE); put(BW, 'C5', _bb.get('basis', ''))
            put(BW, 'A6', 'Re-price factor at the research price (1 - ref_price / close)'); put(BW, 'B6', '=IF(B4="",0,1-B5/B4)', '0.0000')
            header(BW, 8, ['Span from', 'Span to', 'Shares retired at the research price (M)', 'Span research price', 'Factor (1 - span price / close)'])
            r0 = 9
            for j_, s_ in enumerate(_bb['retired']):
                rr_ = r0 + j_; a_, b_ = d(s_['from']), d(s_['to'])
                if b_ <= a_: raise SystemExit(f'{sym}: shares.buyback.retired span {s_["from"]}..{s_["to"]} is empty')
                put(BW, f'A{rr_}', a_, F_D, BLUE); put(BW, f'B{rr_}', b_, F_D, BLUE); put(BW, f'C{rr_}', float(s_['shares']), '#,##0.000', BLUE)
                put(BW, f'D{rr_}', float(s_['ref_price']) if 'ref_price' in s_ else '=$B$5', F_PS, BLUE if 'ref_price' in s_ else None)
                put(BW, f'E{rr_}', f'=IF($B$4="",0,1-D{rr_}/$B$4)', '0.0000')
            r1 = r0 + len(_bb['retired']) - 1; Fa, Fb, Fs, Fk = (f'Buybacks!${c_}${r0}:${c_}${r1}' for c_ in 'ABCE')
            def bbx(t):  # model_engine.buyback_extra on date t (clamp(x, 0, 1) = (|x| - |x - 1| + 1) / 2)
                x_ = f'(({t})-{Fa})/({Fb}-{Fa})'
                return f'SUMPRODUCT({Fk},{Fs},(ABS({x_})-ABS({x_}-1)+1)/2)'
            BB['x'] = bbx; rr_ = r1 + 2
            if BB['mode'] == 'H':
                put(BW, f'A{rr_}', 'Extra shares at the target date (M): added to the diluted shares on Valuation and every Calc tab'); put(BW, f'B{rr_}', f'=IF($B$4="",0,{bbx(A["H"])})', '#,##0.000')
                BB['xH'] = f'Buybacks!$B${rr_}'
            else:  # quarterly shares driver: forecast quarters at the engine's point dates (quarter end, or mid-quarter for agg mean)
                x_ = CQ['shp']; how = x_.get('agg', 'mean'); na_, nq_ = QL['na'], QL['nq']; BB['rows'] = dict(res=rr_ + 3, ext=rr_ + 4)
                put(BW, f'A{rr_}', f"Share path: driver [{x_['id']}] forecast quarters (Quarters row {QL['R'][('drv', x_['id'])]} = research path + extra shares)", font=BOLD)
                for j in range(nq_): put(BW, f'{L(2 + j)}{rr_}', QL['labs'][j])
                put(BW, f'A{rr_ + 1}', 'Quarter end'); put(BW, f'A{rr_ + 2}', f"Point date ({'quarter end' if how == 'end' else 'mid-quarter'})")
                put(BW, f'A{rr_ + 3}', f"Research path [{x_['id']}] before the re-price (blue = input)"); put(BW, f'A{rr_ + 4}', 'Extra shares from the re-price (M)')
                for j in range(na_, nq_):
                    c_ = L(2 + j); e_ = f'Quarters!{c_}6'; s_ = f'({e_}-91)' if j == 0 else f'Quarters!{L(1 + j)}6'
                    put(BW, f'{c_}{rr_ + 1}', f'={e_}', F_D, GREEN); put(BW, f'{c_}{rr_ + 2}', f'={e_}' if how == 'end' else f'={s_}+INT(({e_}-{s_})/2)', F_D)
                    put(BW, f'{c_}{rr_ + 3}', float(x_['quarters'][j]), '#,##0.000', BLUE); put(BW, f'{c_}{rr_ + 4}', f'=IF($B$4="",0,{bbx(f"{c_}{rr_ + 2}")})', '#,##0.000')
            BW.column_dimensions['A'].width = 62
            if CQ: CQ['bb'] = BB
    if e0.get('buyback_reprice') and not BB: raise SystemExit(f'{sym}: the engine re-prices buybacks ({e0["buyback_reprice"].get("applied_to")}) but the Sheet has no Buybacks block')
    qrng = lambda i, rr: f'Quarters!{L(2 + 4 * (i + 1))}{rr}:{L(5 + 4 * (i + 1))}{rr}'  # model year i's four quarters on row rr
    # ================= Model: annual P&L and cash flow =================
    PC0 = 2 + nh; lastP = L(PC0 + N - 1); SRC = L(PC0 + N); hcol = lambda j: L(2 + j); pcol = lambda i: L(PC0 + i)
    seg_plan = []
    if sbl:
        seg_plan = [('h_seg', 'sec', 'Segment build (green = sums of the quarters on the Quarters tab, which the drivers build)' if QL else 'Segment build (blue = input: revenue growth and EBIT margin by segment and year)')]
        for k, s in enumerate(sbl):
            seg_plan += [(f'seg{k}_rev', 'line', s.get('name', f'Segment {k + 1}')), (f'seg{k}_g', 'pct', '  Revenue growth'),
                         (f'seg{k}_ebit', 'line', '  Segment EBIT'), (f'seg{k}_m', 'pct', '  EBIT margin')]
        seg_plan += [('seg_rev', 'line', 'Total segment revenue (= net sales)'), ('seg_ebit', 'line', 'Total segment EBIT'),
                     ('corp', 'line', 'Corporate / unallocated EBIT' + ('' if QL else ' (blue = input)'))]
    plan = seg_plan + [('h_sales', 'sec', 'Sales'), ('sales', 'line', 'Net sales'), ('sales_yoy', 'pct', '  % YoY'),
            ('h_op', 'sec', 'Operating profit'), ('ebit', 'line', 'EBIT (operating income)'), ('ebit_m', 'pct', '  EBIT margin'),
            ('da', 'line', 'D&A'), ('ebitda', 'line', 'EBITDA'), ('ebitda_m', 'pct', '  EBITDA margin'),
            ('netint', 'line', 'Net interest income / (expense)'), ('pretax', 'line', 'Pretax income'), ('pretax_m', 'pct', '  Pretax margin'),
            ('tax', 'line', 'Income tax'), ('tax_r', 'pct', '  Effective tax rate'), ('ni', 'line', 'Net income'), ('ni_yoy', 'pct', '  % YoY'),
            ('shares', 'line', 'Diluted shares (M, average)'), ('shares_yoy', 'pct', '  % YoY'), ('eps', 'eps', 'Diluted EPS'), ('eps_yoy', 'pct', '  % YoY'),
            ('h_cf', 'sec', 'Cash flow'), ('nopat', 'line', 'NOPAT (EBIT x (1 - tax))'), ('da2', 'line', '+ D&A'), ('capex', 'line', '- Capex'),
            ('capex_s', 'pct', '  Capex % of sales'), ('dnwc', 'line', '- Working capital increase'), ('sbc_c', 'line', '- Stock comp (adjusted EBIT only)'),
            ('fcff', 'line', 'Free cash flow to firm'), ('cfo', 'line', 'Operating cash flow (reported)'), ('fcf_h', 'line', 'FCF (operating cash flow - capex)'),
            ('sbc', 'line', 'Stock comp (memo)'), ('returns', 'line', 'Buybacks + dividends + other uses'), ('returns_s', 'pct', '  % of sales'),
            ('nd', 'line', 'Net debt / (net cash), year end (memo)'),
            ('h_drv', 'sec', 'Drivers (blue = input; a year left black carries the prior year)')]
    if GP: _k = [p_[0] for p_ in plan].index('sales_yoy') + 1; plan[_k:_k] = [('gp', 'line', 'Gross profit'), ('gp_m', 'pct', '  Gross margin')]
    plan += [('drv_' + k, 'drv', lab) for k, lab, _ in DRV_]
    plan += [('h_ref', 'sec', 'Versus company guidance and street consensus')]
    R = {}; r = 9
    for key, kind, lab in plan:
        if kind == 'sec': r += 1
        R[key] = r; r += 1
    ref_row0 = r
    put(M, 'A1', f'{sym}: annual model, base case', font=TITLE)
    put(M, 'A2', f'({unit[1:] if unit.startswith("$") else unit} of US dollars except per share; fiscal years named by the calendar year they end in)', font=GREY)
    put(M, 'A3', 'Blue = input · black = formula · green = link to another tab · actuals from SEC filings (fact ids in the last column, links on Sources)', font=GREY)
    header(M, 5, ['Fiscal year'] + [f'FY{y}A' for y in hy] + [f'{y.get("label", f"Y{i + 1}")}E' for i, y in enumerate(yrs)] + ['Source / note'])
    put(M, 'A6', 'Period end'); put(M, 'A7', 'Projection year')
    for j, y in enumerate(hy):
        e = (fx.get(f'revenue_fy{y}') or {}).get('end'); put(M, f'{hcol(j)}6', d(e) if e else None, F_D); put(M, f'{hcol(j)}7', j - nh + 1)
    for i in range(N):
        c = pcol(i); put(M, f'{c}6', f'=IF(DAY({A["fy_end"]}+1)=1,EOMONTH({A["fy_end"]},12*{c}7),EDATE({A["fy_end"]},12*{c}7))', F_D); put(M, f'{c}7', i + 1)
    for key, kind, lab in plan:
        rr = R[key]
        if kind == 'sec': section(M, rr, lab, PC0 + N); continue
        put(M, f'A{rr}', lab, font=ITAL if kind == 'pct' else (BOLD if key in ('sales', 'pretax', 'ni', 'eps', 'fcff') else None))
    # history values (SEC facts)
    hfacts = {'sales': 'revenue', 'da': 'd_and_a', 'pretax': 'pretax_income', 'tax': 'income_tax', 'ni': 'net_income', 'shares': 'diluted_shares_wavg',
              'eps': 'eps_diluted', 'capex': 'capex', 'cfo': 'cfo', 'sbc': 'sbc'}
    for key, fk in hfacts.items():
        ids = []
        for j, y in enumerate(hy):
            f = fx.get(f'{fk}_fy{y}')
            if not f: continue
            v = f['value'] if key == 'eps' else f['value'] / scale
            put(M, f'{hcol(j)}{R[key]}', v, F_EPS if key == 'eps' else F_M); ids.append(f['id'])
        if key == 'da': [put(M, f'{hcol(j)}{R["da2"]}', f'={hcol(j)}{R["da"]}', F_M) for j in range(nh)]
        if ids: put(M, f'{SRC}{R[key]}', 'SEC XBRL ' + ', '.join(ids), font=GREY)
    rets = []
    for j, y in enumerate(hy):
        bb, dv_ = fx.get(f'buybacks_fy{y}'), fx.get(f'dividends_paid_fy{y}')
        if bb and dv_: put(M, f'{hcol(j)}{R["returns"]}', (bb['value'] + dv_['value']) / scale, F_M); rets += [bb['id'], dv_['id']]
    if rets: put(M, f'{SRC}{R["returns"]}', 'SEC XBRL ' + ', '.join(rets), font=GREY)
    for j in range(nh):
        c, p = hcol(j), (hcol(j - 1) if j else None)
        if p: put(M, f'{c}{R["sales_yoy"]}', f'=IF(OR({c}{R["sales"]}="",{p}{R["sales"]}="",{p}{R["sales"]}=0),"",{c}{R["sales"]}/{p}{R["sales"]}-1)', F_PCT, ITAL)
        put(M, f'{c}{R["pretax_m"]}', f'={c}{R["pretax"]}/{c}{R["sales"]}', F_PCT, ITAL)
        put(M, f'{c}{R["tax_r"]}', f'={c}{R["tax"]}/{c}{R["pretax"]}', F_PCT, ITAL)
        if p: put(M, f'{c}{R["ni_yoy"]}', f'=IF(OR({c}{R["ni"]}="",{p}{R["ni"]}="",{p}{R["ni"]}=0),"",{c}{R["ni"]}/{p}{R["ni"]}-1)', F_PCT, ITAL)
        if p: put(M, f'{c}{R["shares_yoy"]}', f'=IF(OR({c}{R["shares"]}="",{p}{R["shares"]}="",{p}{R["shares"]}=0),"",{c}{R["shares"]}/{p}{R["shares"]}-1)', F_PCT, ITAL)
        if p: put(M, f'{c}{R["eps_yoy"]}', f'=IF(OR({c}{R["eps"]}="",{p}{R["eps"]}="",{p}{R["eps"]}=0),"",{c}{R["eps"]}/{p}{R["eps"]}-1)', F_PCT, ITAL)
        put(M, f'{c}{R["capex_s"]}', f'={c}{R["capex"]}/{c}{R["sales"]}', F_PCT, ITAL)
        put(M, f'{c}{R["fcf_h"]}', f'={c}{R["cfo"]}-{c}{R["capex"]}', F_M)
        put(M, f'{c}{R["returns_s"]}', f'={c}{R["returns"]}/{c}{R["sales"]}', F_PCT, ITAL)
        # actual ratios on the driver rows, for comparison
        if p: put(M, f'{c}{R["drv_revenue_growth"]}', f'={c}{R["sales_yoy"]}', F_PCT)
        put(M, f'{c}{R["drv_tax_rate"]}', f'={c}{R["tax_r"]}', F_PCT)
        put(M, f'{c}{R["drv_da_pct_rev"]}', f'={c}{R["da"]}/{c}{R["sales"]}', F_PCT)
        put(M, f'{c}{R["drv_capex_pct_rev"]}', f'={c}{R["capex_s"]}', F_PCT)
        put(M, f'{c}{R["drv_sbc_pct_rev"]}', f'={c}{R["sbc"]}/{c}{R["sales"]}', F_PCT)
        put(M, f'{c}{R["drv_shareholder_returns_pct_rev"]}', f'={c}{R["returns_s"]}', F_PCT)
    # drivers (blue where stated, carried otherwise)
    for key, lab, fmt in DRV_:
        rr = R['drv_' + key]
        for i, y in enumerate(yrs):
            c = pcol(i)
            if key in y: put(M, f'{c}{rr}', y[key], fmt, BLUE)
            elif i > 0: put(M, f'{c}{rr}', f'={pcol(i - 1)}{rr}', fmt)
            else: put(M, f'{c}{rr}', 0, fmt, BLUE)
    if QL:  # fiscal-year growth, margin and the D&A / capex / SBC ratios the quarters build (model_drivers._quarter_build)
        RQ = QL['R']
        for i in range(N):
            c = pcol(i)
            if not sbl:
                prev = f'{pcol(i - 1)}{R["sales"]}' if i else A['rev0']
                put(M, f'{c}{R["drv_revenue_growth"]}', f'=SUM({qrng(i, RQ["rev"])})/{prev}-1', F_PCT, GREEN)
                put(M, f'{c}{R["drv_ebit_margin"]}', f'=SUM({qrng(i, RQ["ebit"])})/SUM({qrng(i, RQ["rev"])})', F_PCT, GREEN)
            for k_, key in (('da', 'da_pct_rev'), ('capex', 'capex_pct_rev'), ('sbc', 'sbc_pct_rev')):
                if k_ in QL['opt']: put(M, f'{c}{R["drv_" + key]}', f'=SUM({qrng(i, RQ[k_])})/SUM({qrng(i, RQ["rev"])})', F_PCT, GREEN)
            if QL['gp']: put(M, f'{c}{R["drv_gross_margin"]}', f'=SUM({qrng(i, RQ["gp"])})/SUM({qrng(i, RQ["rev"])})', F_PCT, GREEN)
        if QL['gp']: put(M, f'{SRC}{R["drv_gross_margin"]}', 'quarter gross profit / quarter revenue, summed over the year (Quarters tab)', font=GREY)
        if not sbl:
            put(M, f'{SRC}{R["drv_revenue_growth"]}', 'sum of the quarters on the Quarters tab (built from the drivers)', font=GREY)
            put(M, f'{SRC}{R["drv_ebit_margin"]}', 'quarter EBIT / quarter revenue, summed over the year (Quarters tab)', font=GREY)
        for k_, key in (('da', 'da_pct_rev'), ('capex', 'capex_pct_rev'), ('sbc', 'sbc_pct_rev')):
            if k_ in QL['opt']: put(M, f'{SRC}{R["drv_" + key]}', 'sum of the quarters on the Quarters tab / revenue', font=GREY)
    dvm = lambda key, i: f'Model!{pcol(i)}{R["drv_" + key]}'
    tsh = f'(({A["sh_asof"]}-{A["fy_end"]})/365.25)'
    for i in range(N):
        c = pcol(i); p = pcol(i - 1) if i else None
        prev_s = f'{p}{R["sales"]}' if p else A['rev0']; prev_nd = f'{p}{R["nd"]}' if p else A['nd']
        g = f'{c}{R["drv_revenue_growth"]}'
        F = {'sales': f'={prev_s}*(1+{g})', 'sales_yoy': f'={c}{R["sales"]}/{prev_s}-1',
             'ebit': f'={c}{R["sales"]}*{c}{R["drv_ebit_margin"]}', 'ebit_m': f'={c}{R["ebit"]}/{c}{R["sales"]}',
             'da': f'={c}{R["sales"]}*{c}{R["drv_da_pct_rev"]}', 'ebitda': f'={c}{R["ebit"]}+{c}{R["da"]}', 'ebitda_m': f'={c}{R["ebitda"]}/{c}{R["sales"]}',
             'netint': f'=-{A["ir"]}*{prev_nd}', 'pretax': f'={c}{R["ebit"]}+{c}{R["netint"]}', 'pretax_m': f'={c}{R["pretax"]}/{c}{R["sales"]}',
             'tax': f'={c}{R["pretax"]}*{c}{R["drv_tax_rate"]}', 'tax_r': f'={c}{R["tax"]}/{c}{R["pretax"]}',
             'ni': f'={c}{R["pretax"]}-{c}{R["tax"]}', 'ni_yoy': f'=IF(OR({(p or hcol(nh - 1))}{R["ni"]}="",{(p or hcol(nh - 1))}{R["ni"]}=0),"",{c}{R["ni"]}/{(p or hcol(nh - 1))}{R["ni"]}-1)',
             'shares': f'={A["sh0"]}*(1+{A["shchg"]})^({c}7-0.5-{tsh})', 'shares_yoy': f'=IF(OR({(p or hcol(nh - 1))}{R["shares"]}="",{(p or hcol(nh - 1))}{R["shares"]}=0),"",{c}{R["shares"]}/{(p or hcol(nh - 1))}{R["shares"]}-1)',
             'eps': f'={c}{R["ni"]}/{c}{R["shares"]}', 'eps_yoy': f'=IF(OR({(p or hcol(nh - 1))}{R["eps"]}="",{(p or hcol(nh - 1))}{R["eps"]}=0),"",{c}{R["eps"]}/{(p or hcol(nh - 1))}{R["eps"]}-1)',
             'nopat': f'={c}{R["ebit"]}*(1-{c}{R["drv_tax_rate"]})', 'da2': f'={c}{R["da"]}',
             'capex': f'={c}{R["sales"]}*{c}{R["drv_capex_pct_rev"]}', 'capex_s': f'={c}{R["capex"]}/{c}{R["sales"]}',
             'dnwc': f'={c}{R["drv_nwc_pct_incr_rev"]}*({c}{R["sales"]}-{prev_s})', 'sbc': f'={c}{R["sales"]}*{c}{R["drv_sbc_pct_rev"]}',
             'sbc_c': f'=IF(AND({A["ebit_basis"]}="adjusted",{A["sbc_t"]}="cost"),{c}{R["sbc"]}*(1-{c}{R["drv_tax_rate"]}),0)',
             'fcff': f'={c}{R["nopat"]}+{c}{R["da2"]}-{c}{R["capex"]}-{c}{R["dnwc"]}-{c}{R["sbc_c"]}',
             'returns': f'={c}{R["sales"]}*{c}{R["drv_shareholder_returns_pct_rev"]}+{c}{R["drv_shareholder_returns"]}+{c}{R["drv_other_uses"]}',
             'returns_s': f'={c}{R["returns"]}/{c}{R["sales"]}',
             'nd': f'={prev_nd}-{c}{R["fcff"]}-{c}{R["netint"]}*(1-{c}{R["drv_tax_rate"]})+{c}{R["returns"]}'}
        if GP: F['gp'] = f'={c}{R["sales"]}*{c}{R["drv_gross_margin"]}'; F['gp_m'] = f'={c}{R["gp"]}/{c}{R["sales"]}'
        if sbl: F['sales'] = f'={c}{R["seg_rev"]}'; F['ebit'] = f'={c}{R["seg_ebit"]}+{c}{R["corp"]}'
        if nh == 0:
            for k in ('ni_yoy', 'shares_yoy', 'eps_yoy'):
                if i == 0: F.pop(k)
        for k, f in F.items():
            fmt = F_PCT if k.endswith(('_yoy', '_m', '_r', '_s')) else (F_EPS if k == 'eps' else ('#,##0.0' if k == 'shares' else F_M))
            put(M, f'{c}{R[k]}', f, fmt, ITAL if fmt == F_PCT else (BOLD if k in ('sales', 'pretax', 'ni', 'eps', 'fcff') else None))
    if sbl:  # segment build (model_engine.seg_build): segment revenue = prior x (1 + growth), EBIT = revenue x margin
        lh = hcol(nh - 1) if nh else None
        for k, s in enumerate(sbl):
            ys = s.get('years') or []; base_ = f'{IN}!$B${A["sb_rows"][k]}'
            if lh: put(M, f'{lh}{R[f"seg{k}_rev"]}', f'={base_}', F_M, GREEN)
            for i in range(N):
                c = pcol(i); p = pcol(i - 1) if i else None; y = ys[i] if i < len(ys) else {}
                if QL:  # the year's growth and margin are the sums of its quarters (Quarters tab)
                    nm_ = s['name']; rv_, eb_ = qrng(i, QL['R'][('srev', nm_)]), qrng(i, QL['R'][('sebit', nm_)])
                    prv = f'{p}{R[f"seg{k}_rev"]}' if p else base_
                    put(M, f'{c}{R[f"seg{k}_g"]}', f'=IF({prv}=0,0,SUM({rv_})/{prv}-1)', F_PCT, GREEN)
                    put(M, f'{c}{R[f"seg{k}_m"]}', f'=IF(SUM({rv_})=0,0,SUM({eb_})/SUM({rv_}))', F_PCT, GREEN)
                for key, rk in (() if QL else (('revenue_growth', 'g'), ('ebit_margin', 'm'))):  # a year inherits what it leaves out
                    rr = R[f'seg{k}_{rk}']
                    if key in y: put(M, f'{c}{rr}', y[key], F_PCT, BLUE)
                    elif i > 0: put(M, f'{c}{rr}', f'={p}{rr}', F_PCT)
                    else: put(M, f'{c}{rr}', 0, F_PCT, BLUE)
                put(M, f'{c}{R[f"seg{k}_rev"]}', f'={(p + str(R[f"seg{k}_rev"])) if p else base_}*(1+{c}{R[f"seg{k}_g"]})', F_M)
                put(M, f'{c}{R[f"seg{k}_ebit"]}', f'={c}{R[f"seg{k}_rev"]}*{c}{R[f"seg{k}_m"]}', F_M)
        for c in ([lh] if lh else []) + [pcol(i) for i in range(N)]:
            put(M, f'{c}{R["seg_rev"]}', '=' + '+'.join(f'{c}{R[f"seg{k}_rev"]}' for k in range(len(sbl))), F_M, BOLD)
        for i in range(N):
            c = pcol(i); y = yrs[i]
            put(M, f'{c}{R["seg_ebit"]}', '=' + '+'.join(f'{c}{R[f"seg{k}_ebit"]}' for k in range(len(sbl))), F_M, BOLD)
            if QL: put(M, f'{c}{R["corp"]}', f'=SUM({qrng(i, QL["R"]["corp"])})', F_M, GREEN)
            elif 'corporate_ebit' in y: put(M, f'{c}{R["corp"]}', y['corporate_ebit'], F_M, BLUE)
            elif i > 0: put(M, f'{c}{R["corp"]}', f'={pcol(i - 1)}{R["corp"]}', F_M)
            else: put(M, f'{c}{R["corp"]}', 0, F_M, BLUE)
            put(M, f'{c}{R["drv_revenue_growth"]}', f'={c}{R["sales_yoy"]}', F_PCT)  # implied by the build, not an input
            put(M, f'{c}{R["drv_ebit_margin"]}', f'={c}{R["ebit_m"]}', F_PCT)
        put(M, f'{SRC}{R["seg_rev"]}', 'base revenues on Valuation (segment build); net sales = this total', font=GREY)
        put(M, f'{SRC}{R["corp"]}', 'sum of the quarters (Quarters tab); EBIT = total segment EBIT + corporate' if QL else 'years[].corporate_ebit; EBIT = total segment EBIT + corporate', font=GREY)
        put(M, f'{SRC}{R["drv_revenue_growth"]}', 'implied by the segment build (edit the segment rows)', font=GREY)
        put(M, f'{SRC}{R["drv_ebit_margin"]}', 'implied by the segment build and corporate EBIT', font=GREY)
    put(M, f'{SRC}{R["netint"]}', 'rate x prior year-end net debt (memo roll)', font=GREY)
    put(M, f'{SRC}{R["shares"]}', 'diluted count rolled at the annual change to mid-year', font=GREY)
    put(M, f'{SRC}{R["nd"]}', 'rolled from the balance-date figure; feeds interest only', font=GREY)
    put(M, f'{SRC}{R["fcff"]}', 'what the DCF discounts (Calc tabs)', font=GREY)
    # vs guidance and consensus
    ref = mi.get('reference') or {}
    labs = {f'FY{y}': hcol(j) for j, y in enumerate(hy)}; labs.update({y.get('label', f'Y{i + 1}'): pcol(i) for i, y in enumerate(yrs)})
    mrow = {'eps diluted': 'eps', 'eps': 'eps', 'revenue': 'sales', 'revenue growth': 'sales_yoy', 'pretax margin': 'pretax_m',
            'tax rate': 'tax_r', 'ebit margin': 'ebit_m'}
    srcs = sup.get('sources') or []
    rr = ref_row0
    for kind in ('guidance', 'consensus'):
        for e in ref.get(kind) or []:
            col = labs.get(e.get('fy')); met = (e.get('metric') or '').lower(); mk = mrow.get(met)
            if not col: continue
            if kind == 'consensus' and e.get('value') is None: continue  # none_found rows (RULES 25): no figure to show
            israte = met in ('revenue growth', 'pretax margin', 'tax rate', 'ebit margin', 'comparable sales growth')
            fmt = F_PCT if israte else (F_EPS if 'eps' in met else F_M)
            if kind == 'guidance':
                lo, hi = e.get('low'), e.get('high')
                put(M, f'A{rr}', f'Guidance: {e.get("metric")} ({e.get("basis", "")}), midpoint')
                put(M, f'{col}{rr}', f'=AVERAGE({lo},{hi})' if lo is not None and hi is not None else (lo if lo is not None else hi), fmt, Font(color='7030A0'))
                rng = f'{lo:.4g} to {hi:.4g}' if lo is not None and hi is not None else ''
            else:
                put(M, f'A{rr}', f'Consensus: {e.get("metric")} ({e.get("basis", "")})')
                put(M, f'{col}{rr}', e.get('value'), fmt, Font(color='C55A11')); rng = ''
            sid = ', '.join(str(i) for i in e.get('source_ids') or [])
            put(M, f'{SRC}{rr}', f'{rng + "; " if rng else ""}as of {e.get("as_of", "")}; source {sid}' + (f' ({srcs[e["source_ids"][0] - 1].get("title", "")})' if e.get('source_ids') and isinstance(e['source_ids'][0], int) and 1 <= e['source_ids'][0] <= len(srcs) else ''), font=GREY)
            if mk:
                put(M, f'A{rr + 1}', '  Model vs ' + ('guidance midpoint' if kind == 'guidance' else 'consensus'), font=ITAL)
                put(M, f'{col}{rr + 1}', f'=({col}{R[mk]}-{col}{rr})*10000' if israte else f'={col}{R[mk]}/{col}{rr}-1', F_BP if israte else F_PCT, ITAL)
                if kind == 'guidance' and e.get('low') is not None and e.get('high') is not None:
                    put(M, f'{SRC}{rr + 1}', f'=IF({col}{R[mk]}<{e["low"]},"below the guided range",IF({col}{R[mk]}>{e["high"]},"above the guided range","inside the guided range"))', font=GREY)
                rr += 2
            else: rr += 1
    if rr == ref_row0: put(M, f'A{rr}', 'no guidance or consensus figures in this run\'s reference block', font=ITAL); rr += 1
    M.column_dimensions['A'].width = 46
    for c in range(2, PC0 + N): M.column_dimensions[L(c)].width = 12
    M.column_dimensions[SRC].width = 60; M.freeze_panes = 'B8'

    # ================= Calc tabs (engine machinery) =================
    lastc = L(2 + N)
    def calc(name, title, drefs, deltas=None, cq=None):
        ws = wb[name]; C = {}
        shift, bad = drv_shift((deltas or {}).get('drivers'))
        LIVE = bool(QL and cq and cq.get('live')); OVR = (cq or {}).get('ovr') or {}; QN_ = f"'{cq['q']}'" if cq else 'Quarters'
        # 2026-11-09 (Kilian "change upside and downside as well ... there shouldn't be discrepancies at all"): a case with its own
        # quarter tab reads every driver-built number from it; only a shift the formulas cannot rebuild stays an engine constant
        cov_ = set(OVR)
        if LIVE:
            for i in range(N):
                for f_ in ('revenue_growth', 'ebit_margin', 'corporate_ebit') + tuple({'da': 'da_pct_rev', 'capex': 'capex_pct_rev', 'sbc': 'sbc_pct_rev'}[k_] for k_ in QL['opt']):
                    cov_.add(('y', i, f_))
                for k_ in range(len(sbl)): cov_ |= {('sg', k_, i, 'revenue_growth'), ('sg', k_, i, 'ebit_margin')}
                if QL['gp']: cov_.add(('y', i, 'gross_margin'))
            bad = [b_ for b_ in bad if b_ != 'shares.annual_change' or ('shchg',) not in OVR]
        if bad: print(f'WARNING {name}: driver deltas move inputs the sheet does not shift: {bad[:8]}')
        eo = eng_out(deltas); srow = [250]
        _shr = ((eo.get('bridge') or {}).get('shares') or {}).get('ratio') or 1.0  # annual sets: this case's own share roll (engine)
        def sf(key, label):
            v = shift.get(key, 0.0)
            if abs(v) < 1e-12 or (LIVE and key in cov_): return ''
            if LIVE: print(f'WARNING {name}: {key} stays an engine shift ({v:.6g}): no live formula for it')
            if srow[0] == 250: put(ws, 'A249', 'Driver scenario shifts the formulas cannot rebuild (engine constants from this case\'s driver deltas)', font=BOLD)
            r__ = srow[0]; srow[0] += 1; put(ws, f'A{r__}', label); put(ws, f'B{r__}', v, '0.0000', BLUE)
            return f'+$B${r__}'
        def pv(key, ref, label):  # a set / .ntm number: this case's own formula (its quarter tab), else the base cell (+ an engine shift)
            return OVR[key] if key in OVR else f'({ref}{sf(key, label)})'
        qyr = lambda i, rr: f'{QN_}!{L(2 + 4 * (i + 1))}{rr}:{L(5 + 4 * (i + 1))}{rr}'
        def yv(key, i, label):  # year i's driver value for this case
            if LIVE:
                RQ_ = QL['R']; sr = lambda k_, i_: f'SUM({qyr(i_, RQ_[k_])})'
                if not sbl and key == 'revenue_growth': return f'({sr("rev", i)}/{sr("rev", i - 1) if i else A["rev0"]}-1)'
                if not sbl and key == 'ebit_margin': return f'({sr("ebit", i)}/{sr("rev", i)})'
                for k_ in QL['opt']:
                    if key == {'da': 'da_pct_rev', 'capex': 'capex_pct_rev', 'sbc': 'sbc_pct_rev'}[k_]: return f'({sr(k_, i)}/{sr("rev", i)})'
                if key == 'gross_margin' and QL['gp']: return f'({sr("gp", i)}/{sr("rev", i)})'
                if ('y', i, key) in OVR: return OVR[('y', i, key)]
            return f'({dvm(key, i)}{sf(("y", i, key), label)})'
        put(ws, 'A1', f'{sym} engine calculation: {title}', font=TITLE)
        put(ws, 'A2', 'Machinery behind the Valuation and Distribution tabs; drivers come from Model, assumptions from Valuation.', font=GREY)
        labs_ = ['Growth Δ', 'Margin Δ', 'Multiple Δ (turns)', 'WACC Δ', 'Multiple %Δ', 'Stated EPS/FCF %Δ', 'Custom %Δ'] + (['Gross margin Δ'] if GP else [])
        for j, (lab, ref_) in enumerate(zip(labs_, drefs)):
            put(ws, f'A{4 + j}', 'Scenario ' + lab); put(ws, f'B{4 + j}', ref_, F_PCT if j != 2 else '0.0', GREEN if isinstance(ref_, str) else None)
        put(ws, 'A12', 'WACC'); put(ws, 'B12', f'={A["wacc"]}+B7', F_PCT)
        put(ws, 'A13', 'Years from last FY end to target date'); put(ws, 'B13', f'=({A["H"]}-{A["fy_end"]})/365.25', '0.000')
        put(ws, 'A14', 'Years from last FY end to balance date'); put(ws, 'B14', f'=({A["bal_asof"]}-{A["fy_end"]})/365.25', '0.000')
        put(ws, 'A15', 'Years from last FY end to share count date'); put(ws, 'B15', f'=({A["sh_asof"]}-{A["fy_end"]})/365.25', '0.000')
        put(ws, 'A16', 'Projected years'); put(ws, 'B16', N)
        header(ws, 18, ['Projection', 'Base'] + [f'=Model!{pcol(i)}5' for i in range(N)])
        rows = ['Year index', 'Period end', 'Revenue growth', 'Revenue', 'EBIT margin', 'EBIT', 'Tax rate', 'NOPAT', 'D&A', 'Capex',
                'Working capital increase', 'Stock comp', 'Free cash flow to firm', 'EBITDA', 'Adj. EBITDA',
                'Shareholder returns + other uses', 'Share of year after target date', 'PV at target date of FCFF',
                'Overlap: balance date to target date', 'NTM weight at target date', 'LTM weight at target date']
        for j, t in enumerate(rows): put(ws, f'A{19 + j}', t)
        put(ws, 'B19', 0); put(ws, 'B22', f'={A["rev0"]}', F_M)
        put(ws, 'B39', '=MAX(0,MIN(0,$B$13)-MAX(-1,$B$13-1))', '0.000')
        # model_engine.margin_delta_share: on a partly reported year the margin deltas take the year's forecast-quarter revenue
        # share (reported quarters, row 303 flags, row 306 revenue), so the forecast quarters move by the delta itself
        msh = lambda i: (f'*(1-SUMPRODUCT(${L(3 + 4 * i)}$303:${L(6 + 4 * i)}$303,${L(3 + 4 * i)}$306:${L(6 + 4 * i)}$306)/{L(3 + i)}22)' if QL else '')
        for i in range(N):
            c, p = L(3 + i), L(2 + i)
            put(ws, f'{c}19', i + 1)
            put(ws, f'{c}20', f'={A["fy_end"]}+ROUND(365.25*{c}19,0)', F_D)
            put(ws, f'{c}21', f'={yv("revenue_growth", i, f"Revenue growth, year {i + 1}")}+$B$4', F_PCT)
            put(ws, f'{c}22', f'={p}22*(1+{c}21)', F_M)
            put(ws, f'{c}23', f'={yv("ebit_margin", i, f"EBIT margin, year {i + 1}")}+$B$5{msh(i)}', F_PCT)
            put(ws, f'{c}24', f'={c}22*{c}23', F_M)
            put(ws, f'{c}25', f'={yv("tax_rate", i, f"Tax rate, year {i + 1}")}', F_PCT)
            put(ws, f'{c}26', f'={c}24*(1-{c}25)', F_M)
            put(ws, f'{c}27', f'={c}22*{yv("da_pct_rev", i, f"D&A % revenue, year {i + 1}")}', F_M)
            put(ws, f'{c}28', f'={c}22*{yv("capex_pct_rev", i, f"Capex % revenue, year {i + 1}")}', F_M)
            put(ws, f'{c}29', f'={yv("nwc_pct_incr_rev", i, f"Working capital % of revenue increase, year {i + 1}")}*({c}22-{p}22)', F_M)
            put(ws, f'{c}30', f'={c}22*{yv("sbc_pct_rev", i, f"Stock comp % revenue, year {i + 1}")}', F_M)
            put(ws, f'{c}31', f'={c}26+{c}27-{c}28-{c}29-IF(AND({A["ebit_basis"]}="adjusted",{A["sbc_t"]}="cost"),{c}30*(1-{c}25),0)', F_M)
            put(ws, f'{c}32', f'={c}24+{c}27', F_M)
            put(ws, f'{c}33', f'={c}24+{c}27+{c}22*{yv("adj_ebitda_addback_pct_rev", i, f"Adj. EBITDA addback % revenue, year {i + 1}")}', F_M)
            put(ws, f'{c}34', f'={c}22*{yv("shareholder_returns_pct_rev", i, "")}+{yv("shareholder_returns", i, "")}+{yv("other_uses", i, "")}', F_M)
            put(ws, f'{c}35', f'=IF({c}19<=$B$13,0,{c}19-MAX({c}19-1,$B$13))', '0.000')
            put(ws, f'{c}36', f'=IF({c}35=0,0,{c}31*{c}35/(1+$B$12)^({c}19-$B$13))', F_M)
            put(ws, f'{c}37', f'=MAX(0,MIN({c}19,$B$13)-MAX({c}19-1,$B$14))', '0.000')
            put(ws, f'{c}38', f'=MAX(0,MIN({c}19,$B$13+1)-MAX({c}19-1,$B$13))', '0.000')
            put(ws, f'{c}39', f'=MAX(0,MIN({c}19,$B$13)-MAX({c}19-1,$B$13-1))', '0.000')
            if GP: put(ws, f'{c}40', f'={c}22*({yv("gross_margin", i, f"Gross margin, year {i + 1}")}+$B$11{msh(i) if QL and QL["gp"] else ""})', F_M)  # model_engine.project gross_profit
        if GP: put(ws, 'A40', 'Gross profit (revenue x gross margin)')
        if sbl:  # segment build (model_engine.seg_build): scenario growth / margin deltas reach every segment-year
            put(ws, 'A129', 'Segment build (model_engine.seg_build): revenue and EBIT are the segment sums plus corporate EBIT', font=BOLD)
            header(ws, 130, ['Segment', 'Base'] + [f'=Model!{pcol(i)}5' for i in range(N)])
            for k, s in enumerate(sbl):
                g0 = 131 + 4 * k; nm_ = s.get('name', f'Segment {k + 1}')
                for j, t in enumerate(['revenue growth', 'revenue', 'EBIT margin', 'EBIT']): put(ws, f'A{g0 + j}', f'{nm_}: {t}')
                put(ws, f'B{g0 + 1}', f'={IN}!$B${A["sb_rows"][k]}' + sf(('sbase', k), f'{nm_}: base revenue'), F_M, GREEN)
                for i in range(N):
                    c, p = L(3 + i), L(2 + i)
                    if LIVE:  # this case's segment quarters (model_drivers._quarter_build: growth on the prior year's quarter sum)
                        RQ_ = QL['R']; sv_ = f'SUM({qyr(i, RQ_[("srev", s["name"])])})'; se_ = f'SUM({qyr(i, RQ_[("sebit", s["name"])])})'
                        pv_ = f'SUM({qyr(i - 1, RQ_[("srev", s["name"])])})' if i else f'{IN}!$B${A["sb_rows"][k]}'
                        put(ws, f'{c}{g0}', f'=IF({pv_}=0,0,{sv_}/{pv_}-1)+$B$4', F_PCT); put(ws, f'{c}{g0 + 2}', f'=IF({sv_}=0,0,{se_}/{sv_})+$B$5{msh(i)}', F_PCT)
                    else:
                        put(ws, f'{c}{g0}', f'=Model!{pcol(i)}{R[f"seg{k}_g"]}+$B$4' + sf(('sg', k, i, 'revenue_growth'), f'{nm_}: revenue growth, year {i + 1}'), F_PCT)
                        put(ws, f'{c}{g0 + 2}', f'=Model!{pcol(i)}{R[f"seg{k}_m"]}+$B$5{msh(i)}' + sf(('sg', k, i, 'ebit_margin'), f'{nm_}: EBIT margin, year {i + 1}'), F_PCT)
                    put(ws, f'{c}{g0 + 1}', f'={p}{g0 + 1}*(1+{c}{g0})', F_M)
                    put(ws, f'{c}{g0 + 3}', f'={c}{g0 + 1}*{c}{g0 + 2}', F_M)
            t0 = 131 + 4 * len(sbl)
            for j, t in enumerate(['Total segment revenue', 'Total segment EBIT', 'Corporate / unallocated EBIT', 'EBIT (segments + corporate)']):
                put(ws, f'A{t0 + j}', t, font=BOLD if j in (0, 3) else None)
            for i in range(N):
                c, p = L(3 + i), L(2 + i)
                put(ws, f'{c}{t0}', '=' + '+'.join(f'{c}{132 + 4 * k}' for k in range(len(sbl))), F_M)
                put(ws, f'{c}{t0 + 1}', '=' + '+'.join(f'{c}{134 + 4 * k}' for k in range(len(sbl))), F_M)
                put(ws, f'{c}{t0 + 2}', f'=SUM({qyr(i, QL["R"]["corp"])})' if LIVE else f'=Model!{pcol(i)}{R["corp"]}' + sf(('y', i, 'corporate_ebit'), f'Corporate EBIT, year {i + 1}'), F_M, GREEN)
                put(ws, f'{c}{t0 + 3}', f'={c}{t0 + 1}+{c}{t0 + 2}', F_M)
                put(ws, f'{c}21', f'={c}22/{p}22-1', F_PCT); put(ws, f'{c}22', f'={c}{t0}', F_M)
                put(ws, f'{c}23', f'={c}24/{c}22', F_PCT); put(ws, f'{c}24', f'={c}{t0 + 3}', F_M)
        rg = lambda row: f'$C${row}:${lastc}${row}'
        if ctx:  # fixed DCF: the engine's fade from year N to year T (model_engine.extend_rows)
            T = ctx['fade_to_year']; nf = T - N; flc = L(2 + nf); prevc = L(1 + N); g_ = A['g']
            put(ws, 'A100', 'Fixed DCF: fade from the last projected year to year ' + str(T) + ' (model_engine.extend_rows)', font=BOLD)
            for j, t in enumerate(['Year index', 'Fade fraction', 'Revenue growth', 'Revenue', 'EBIT', 'NOPAT', 'D&A', 'Capex', 'Working capital increase',
                                   'Stock comp', 'Free cash flow to firm', 'Share of year after target date', 'PV at target date of FCFF',
                                   'FCFF with capex held at the last year\'s ratio (sensitivity)', 'Revenue x fade fraction (sensitivity)']):
                put(ws, f'A{101 + j}', t)
            H_ = [('Last-year EBIT margin', f'={lastc}24/{lastc}22', F_PCT), ('Last-year tax rate', f'={lastc}25', F_PCT),
                  ('Last-year D&A % revenue', f'={lastc}27/{lastc}22', F_PCT), ('Last-year capex % revenue', f'={lastc}28/{lastc}22', F_PCT),
                  ('Last-year stock comp % revenue', f'={lastc}30/{lastc}22', F_PCT),
                  ('Last-year working capital % of revenue increase', f'=IF(ABS({lastc}22-{prevc}22)>1E-9,{lastc}29/({lastc}22-{prevc}22),0)', F_PCT),
                  ('Stock comp is a cost (adjusted EBIT)', f'=AND({A["ebit_basis"]}="adjusted",{A["sbc_t"]}="cost")', None),
                  ('RONIC used (floored at the WACC)', f'=MAX({A["ronic"]},$B$12)', F_PCT),
                  ('NOPAT margin after stock comp', '=B117*(1-B118)-IF(B123,B121*(1-B118),0)', F_PCT),
                  ('Steady-state capex % revenue', f'=B119+{g_}/B124*B125-B122*{g_}/(1+{g_})', F_PCT),
                  ('Last-year revenue growth', f'={lastc}21', F_PCT)]
            for j, (lab, f, fm) in enumerate(H_): put(ws, f'D{117 + j}', lab); put(ws, f'B{117 + j}', f, fm)
            for j in range(nf):
                c, p = L(3 + j), (lastc if j == 0 else L(2 + j))
                put(ws, f'{c}101', N + 1 + j); put(ws, f'{c}102', f'=({c}101-$B$16)/({T}-$B$16)', '0.000')
                put(ws, f'{c}103', f'=$B$127+({g_}-$B$127)*{c}102', F_PCT)
                put(ws, f'{c}104', f'={p}{22 if j == 0 else 104}*(1+{c}103)', F_M)
                put(ws, f'{c}105', f'={c}104*$B$117', F_M); put(ws, f'{c}106', f'={c}105*(1-$B$118)', F_M)
                put(ws, f'{c}107', f'={c}104*$B$119', F_M); put(ws, f'{c}108', f'={c}104*($B$120+($B$126-$B$120)*{c}102)', F_M)
                put(ws, f'{c}109', f'=$B$122*({c}104-{p}{22 if j == 0 else 104})', F_M); put(ws, f'{c}110', f'={c}104*$B$121', F_M)
                put(ws, f'{c}111', f'={c}106+{c}107-{c}108-{c}109-IF($B$123,{c}110*(1-$B$118),0)', F_M)
                put(ws, f'{c}112', f'=IF({c}101<=$B$13,0,{c}101-MAX({c}101-1,$B$13))', '0.000')
                put(ws, f'{c}113', f'=IF({c}112=0,0,{c}111*{c}112/(1+$B$12)^({c}101-$B$13))', F_M)
                put(ws, f'{c}114', f'={c}106+{c}107-{c}104*$B$120-{c}109-IF($B$123,{c}110*(1-$B$118),0)', F_M)
                put(ws, f'{c}115', f'={c}104*{c}102', F_M)
            C['fade'] = dict(T=T, flc=flc)
        _ndsf = sf(('ndh',), 'Net debt at target date (override)')
        Vv = [('PV of free cash flow after the target date', f'=SUM({rg(36)})', F_M),
              ('Terminal value at final year', f'=IF({A["tmeth"]}="exit_multiple",{A["exit"]}*{lastc}32,{lastc}31*(1+{A["g"]})/($B$12-{A["g"]}))', F_M),
              ('PV of terminal value at target date', '=B43/(1+$B$12)^($B$16-$B$13)', F_M),
              ('DCF enterprise value at target date', '=B42+B44', F_M),
              ('Terminal value share of DCF', '=B44/B45', F_PCT),
              ('Free cash flow earned, balance date to target date', f'=SUMPRODUCT({rg(37)},{rg(31)})', F_M),
              ('Shareholder returns + other uses paid', f'=SUMPRODUCT({rg(37)},{rg(34)})', F_M),
              ('Interest drag on net debt', f'={A["ir"]}*(1-$C$25)*MAX({A["nd"]},0)*MAX($B$13-$B$14,0)', F_M),
              ('Net debt at target date', f'=IF({A["ndh"]}="",{A["nd"]}-B47+B49+B48,{A["ndh"]}{_ndsf}' + (f'+{_NDR:.4f}' if abs(_NDR) > 1e-9 else '') + ')' + (f'+{A["fin_nd"]}' if 'fin_nd' in A else ''), F_M),
              ('Minority interests', f'={A["minor"]}' + (f'+{A["fin_pf"]}' if 'fin_pf' in A else ''), F_M),
              ('Adjustments (probability-weighted)', '=' + '+'.join([f'{pv(("adj", j_), f"{IN}!B{x}", f"Adjustment {j_ + 1} value")}*{IN}!C{x}' for j_, x in enumerate(A['adj_rows'])]
                                                                   + [repr(float(x_)) for x_ in [((eo.get('deep') or {}).get('stakes') or {}).get('total', 0.0),
                                                                      ((eo.get('deep') or {}).get('rnpv') or {}).get('total', 0.0) if (mi.get('rnpv') or {}).get('mode', 'leg') == 'adjustment' else 0.0] if abs(x_) > 1e-9] + ['0']), F_M),
              ('Diluted shares at target date (M)', f'=IF({A["shh"]}="",{A["sh0"]}*(1+{A["shchg"]})^MAX($B$13-$B$15,0),{A["shh"]}' + (f'*{_shr:.8f}' if _shr != 1 else '') + ')' + (f'+{A["fin_sh"]}' if 'fin_sh' in A else '') + (f'+{BB["xH"]}' if BB and 'xH' in BB else ''), '#,##0.0'),
              ('After-tax interest on target-date net debt' + (' (net cash earns it: quarterly set)' if eo.get('quarters') else ''),
               f'={A["ir"]}*(1-$C$25)*' + ('B50' if eo.get('quarters') else 'MAX(B50,0)') + (f'+{A["fin_c"]}' if 'fin_c' in A else ''), F_M),
              ('Check: WACC vs terminal growth', f'=IF(AND({A["tmeth"]}<>"exit_multiple",$B$12<={A["g"]}+0.01),"WACC must exceed terminal growth by 1 point","ok")', None),
              ('Check: projection length', '=IF(OR($B$13>=$B$16-1,$B$13+1>$B$16),"add projected years past the target date","ok")', None)]
        if ctx:
            T, flc = C['fade']['T'], C['fade']['flc']
            Vv[0] = ('PV of free cash flow after the target date (projection + fade)', f'=SUM({rg(36)})+SUM(C113:{flc}113)', F_M)
            Vv[1] = (f'Terminal value at year {T} (steady state)', f'=({flc}106-IF(B123,{flc}110*(1-B118),0))*(1+{A["g"]})*(1-{A["g"]}/B124)/($B$12-{A["g"]})', F_M)
            Vv[2] = ('PV of terminal value at target date', f'=B43/(1+$B$12)^({T}-$B$13)', F_M)
        QW = {}; QSUM = None
        if QL:  # 2026-11-09 (Kilian "there shouldn't be discrepancies at all"): the engine's quarter rows as formulas on this tab
            RQ_ = QL['R']; nqp = 4 * N; qcol = lambda q: L(3 + q); src = lambda q: L(6 + q)  # projected quarter q on the quarter tab
            q0c, q1c = qcol(0), qcol(nqp - 1); rgq = lambda rr: f'${q0c}${rr}:${q1c}${rr}'; KR = CQ['row']
            put(ws, 'A300', 'Engine quarter rows (model_engine.quarter_rows): the quarter build scaled to this tab\'s fiscal years (forecast quarters take the '
                'year\'s change, reported quarters stay); the NTM / LTM metrics, the cash roll, the net-debt link and the ntm weights read them', font=BOLD)
            put(ws, 'A301', 'Quarter', font=BOLD)
            lab_ = {302: 'Model year', 303: 'Reported (1) / forecast (0)', 304: 'Quarter start', 305: 'Quarter end', 306: f'Revenue ({cq["q"]} tab)',
                    307: f'EBIT ({cq["q"]} tab)', 308: f'D&A ({cq["q"]} tab)', 309: f'Capex ({cq["q"]} tab)', 310: f'Stock comp ({cq["q"]} tab)',
                    311: 'Fiscal-year revenue (row 22)', 312: 'Fiscal-year EBIT (row 24)', 313: 'Revenue (fitted to the fiscal year)', 314: 'EBIT (fitted)',
                    315: 'Share of the fiscal year\'s revenue', 316: 'D&A', 317: 'Capex', 318: 'Stock comp', 319: 'Tax rate', 320: 'Working capital increase',
                    321: 'NOPAT', 322: 'EBITDA', 323: 'Adj. EBITDA', 324: 'Free cash flow to firm', 325: 'Shareholder returns + other uses'}
            for rr_, t_ in lab_.items():
                if rr_ in (308, 309, 310) and {308: 'da', 309: 'capex', 310: 'sbc'}[rr_] not in QL['opt']: continue
                put(ws, f'A{rr_}', t_, font=BOLD if rr_ in (313, 314, 324) else None)
            cost_ = f'AND({A["ebit_basis"]}="adjusted",{A["sbc_t"]}="cost")'
            for q in range(nqp):
                c = qcol(q); i = q // 4; yc = L(3 + i); y0, y3 = qcol(4 * i), qcol(4 * i + 3); j = 4 + q; act = j < QL['na']
                put(ws, f'{c}301', QL['labs'][j], font=BOLD); put(ws, f'{c}302', i + 1); put(ws, f'{c}303', 1 if act else 0)
                put(ws, f'{c}304', f'={QN_}!{L(1 + j)}6', F_D, GREEN); put(ws, f'{c}305', f'={QN_}!{L(2 + j)}6', F_D, GREEN)
                put(ws, f'{c}306', f'={QN_}!{src(q)}{RQ_["rev"]}', F_M, GREEN); put(ws, f'{c}307', f'={QN_}!{src(q)}{RQ_["ebit"]}', F_M, GREEN)
                for k_, rr_ in (('da', 308), ('capex', 309), ('sbc', 310)):
                    if k_ in QL['opt']: put(ws, f'{c}{rr_}', f'={QN_}!{src(q)}{RQ_[k_]}', F_M, GREEN)
                put(ws, f'{c}311', f'={yc}22', F_M); put(ws, f'{c}312', f'={yc}24', F_M)
                def fit(raw_, T):  # model_engine.quarter_rows fit(): forecast quarters scaled so the year sums to T
                    A_ = f'SUMPRODUCT(${y0}$303:${y3}$303,${y0}${raw_}:${y3}${raw_})'; S_ = f'SUM(${y0}${raw_}:${y3}${raw_})'; F_ = f'({S_}-{A_})'
                    fb = f'IF(ABS({S_})>1E-9,{c}{raw_}*{T}/{S_},{T}/4)'
                    return f'=IF(ABS({F_})>1E-9,IF(({T}-{A_})/{F_}>0,{c}{raw_}*IF({c}303=1,1,({T}-{A_})/{F_}),{fb}),{fb})'
                put(ws, f'{c}313', fit(306, f'{c}311'), F_M, BOLD); put(ws, f'{c}314', fit(307, f'{c}312'), F_M, BOLD)
                put(ws, f'{c}315', f'=IF({c}311=0,0.25,{c}313/{c}311)', '0.0000')
                for k_, rr_, raw_, yr_ in (('da', 316, 308, 27), ('capex', 317, 309, 28), ('sbc', 318, 310, 30)):
                    put(ws, f'{c}{rr_}', fit(raw_, f'{yc}{yr_}') if k_ in QL['opt'] else f'={yc}{yr_}*{c}315', F_M)
                own_t = (act and (QL['reported'].get(QL['labs'][j]) or {}).get('tax_rate') is not None) or (not act and QL['qtax'])
                put(ws, f'{c}319', f'={QN_}!{src(q)}{RQ_["tax"]}' if own_t else f'={yc}25', F_PCT, GREEN if own_t else None)
                put(ws, f'{c}321', f'={c}314*(1-{c}319)', F_M); put(ws, f'{c}322', f'={c}314+{c}316', F_M)
                put(ws, f'{c}323', f'={c}314+{c}316+({yc}33-{yc}32)*{c}315', F_M)
                put(ws, f'{c}324', f'={c}314*(1-{c}319)+{c}316-{c}317-{c}320-IF({cost_},{c}318*(1-{c}319),0)', F_M, BOLD)
                ou_ = yv('other_uses', i, ''); pay_ = []
                for k_, tot_ in (('shareholder_returns', f'({yc}34-{ou_})'), ('other_uses', ou_), ('nwc_change', f'{yc}29')):  # model_engine.quarter_rows payouts: a filed quarter keeps what it paid, the forecast quarters share the rest by revenue
                    done_ = [l_ for l_ in QL['labs'][4 + 4 * i:8 + 4 * i] if l_ in QL['labs'][:QL['na']]]  # source: standard, four quarters a year, the base year first
                    if done_ and len(done_) < 4 and all(l_ in CQ['paid'][k_] for l_ in done_):  # source: standard (four quarters a year)
                        pr_ = KR['paid_' + k_]
                        if act: put(ws, f'{c}{pr_}', float(QL['reported'][QL['labs'][j]][k_]), F_M); pay_.append(f'{c}{pr_}')
                        else: pay_.append(f'({tot_}-SUM(${y0}${pr_}:${y3}${pr_}))*{c}315/SUMPRODUCT(1-${y0}$303:${y3}$303,${y0}$315:${y3}$315)')
                    else: pay_.append(f'{tot_}*{c}315')
                nw_ = pay_.pop()  # model_engine.quarter_rows nwc: the same rule, plus the name's seasonal pattern in a year with no filed quarter
                if QL.get('nwc_season') and 4 + 4 * i >= QL['na']: nw_ += f'+{QL["nwc_season"][q % 4]!r}*{c}311'  # source: standard (four quarters a year, the base year first)
                put(ws, f'{c}320', '=' + nw_, F_M)
                put(ws, f'{c}325', '=' + '+'.join(pay_), F_M)
                if 'nonop_after' in KR:  # 2026-11-23: model_engine.quarter_rows nonop_after (the set's own non-operating lines, after tax)
                    put(ws, f'{c}{KR["nonop_after"]}', f'=({QN_}!{src(q)}{RQ_["oth"]}-{QN_}!{src(q)}{RQ_["int"]})*(1-{c}319)-{QN_}!{src(q)}{RQ_["pref"]}', F_M)
                if 'tdef' in KR:  # 2026-11-30 (T): model_engine.quarter_rows tax_deferral
                    nl_ = f'-{QN_}!{src(q)}{RQ_["int"]}+{QN_}!{src(q)}{RQ_["oth"]}' if 'int' in RQ_ else ''
                    ct_ = f'{QN_}!{src(q)}{RQ_["ctax"]}'
                    bt_ = f'{c}319*({c}314-IF({cost_},{c}318,0){nl_})'  # book tax; cash_tax_share sets (NVDA 2026-11-30): the row is the cash share of it
                    put(ws, f'{c}{KR["tdef"]}', f'=IF({ct_}="",0,(1-{ct_})*{bt_})' if QL.get('ctsh') else f'=IF({ct_}="",0,{bt_}-{ct_})', F_M)
                if 'rcash' in KR:  # 2026-12-29: model_engine roll_cash
                    put(ws, f'{c}{KR["rcash"]}', f'=({QN_}!{src(q)}{RQ_["oth"]}-{QN_}!{src(q)}{RQ_["int"]})*(1-{c}319)' + (f'+{c}{KR["tdef"]}' if 'tdef' in KR else '') + (f'+{QN_}!{src(q)}{RQ_["fo"]}' if 'fother' in KR else '') + (f'+{c}318*IF({cost_},1-{c}319,1)' if (mi.get('shares') or {}).get('stock_pay_in_count') else ''), F_M)  # stock pay the share count carries (model_engine kept_pay)
                if 'fother' in KR:  # 2026-11-30 (T): other cash items of the company FCF + stock comp added back (non-cash)
                    put(ws, f'{c}{KR["fother"]}', f'={QN_}!{src(q)}{RQ_["fo"]}+IF({cost_},{c}318,0)', F_M)
                if GP:  # model_engine.quarter_rows: built quarters fitted to the year (like D&A), else the year's gross profit by revenue share
                    if QL['gp']: put(ws, f'{c}326', f'={QN_}!{src(q)}{RQ_["gp"]}', F_M, GREEN); put(ws, f'{c}327', fit(326, f'{yc}40'), F_M)
                    else: put(ws, f'{c}327', f'={yc}40*{c}315', F_M)
            if 'nonop_after' in KR: put(ws, f'A{KR["nonop_after"]}', 'Non-operating lines after tax: (other income - interest) x (1 - tax) - preferred')
            if 'tdef' in KR: put(ws, f'A{KR["tdef"]}', 'Book tax less cash taxes paid: tax x (EBIT - SBC if costed - interest + other income) - cash taxes (0 where no cash-tax line); NTM in B, LTM in the column after the last quarter (FCF yield leg)')
            if 'rcash' in KR: put(ws, f'A{KR["rcash"]}', 'Net interest after tax, plus book tax not paid in cash and other cash items' + (', plus stock pay, which the share count carries' if (mi.get('shares') or {}).get('stock_pay_in_count') else '') + ' (cash roll to the target date)')
            for k_, t_ in (('shareholder_returns', 'Dividends and buybacks'), ('other_uses', 'Other uses'), ('nwc_change', 'Working capital')):
                if 'paid_' + k_ in KR: put(ws, f'A{KR["paid_" + k_]}', f'{t_} already paid in filed quarters (the forecast quarters share the rest of the year)')
            if GP:
                if QL['gp']: put(ws, 'A326', f'Gross profit ({cq["q"]} tab)')
                put(ws, 'A327', 'Gross profit')
            Wr = CQ['win']
            for wk, (lab, a_f, b_f) in CQ['wins'].items():
                r0_ = Wr[wk]; put(ws, f'A{r0_}', f'{lab}: share of each quarter inside the window (window start in B)')
                put(ws, f'A{r0_ + 1}', '  window end (B); coverage scale (C: up to 3 days outside the quarters are pro-rated, model_engine.qsum)', font=GREY)
                put(ws, f'B{r0_}', '=' + a_f, F_D); put(ws, f'B{r0_ + 1}', '=' + b_f, F_D)
                cv_ = f'(MIN($B${r0_ + 1},${q1c}$305)-MAX($B${r0_},${q0c}$304))'
                put(ws, f'C{r0_ + 1}', f'=IF(AND({cv_}>0,{cv_}<$B${r0_ + 1}-$B${r0_}),($B${r0_ + 1}-$B${r0_})/{cv_},1)', '0.000000')
                for q in range(nqp):
                    c = qcol(q); put(ws, f'{c}{r0_}', f'=MAX(0,MIN({c}$305,$B${r0_ + 1})-MAX({c}$304,$B${r0_}))/({c}$305-{c}$304)', '0.0000')
            QSUM = lambda wk, rr: f'SUMPRODUCT({rgq(Wr[wk])},{rgq(rr)})*$C${Wr[wk] + 1}'
            for k_ in ('tdef', 'fother'):
                if k_ in KR: put(ws, f'B{KR[k_]}', '=' + QSUM('ntm', KR[k_]), F_M); put(ws, f'{qcol(nqp)}{KR[k_]}', '=' + QSUM('ltm', KR[k_]), F_M)
            if 'fother' in KR: put(ws, f'A{KR["fother"]}', 'Other cash items of the company FCF (Quarters fcf_other) + stock comp added back (non-cash); NTM in B, LTM in the column after the last quarter (FCF yield leg)')
            if CQ['ntmw']:
                hr = CQ['ntm_head']; put(ws, f'A{hr}', 'driver_build.ntm weights by fiscal year (model_engine.ntm_set, NTM window above)', font=BOLD)
                for i in range(N): put(ws, f'{L(3 + i)}{hr}', yrs[i].get('label', f'Y{i + 1}'), font=BOLD)
                wn = Wr['ntm']
                for path, rr_ in CQ['ntmw'].items():
                    key = CQ['ntmkey'][path]; put(ws, f'A{rr_}', f'{key} weight: {path}')
                    for i in range(N):
                        y0, y3 = qcol(4 * i), qcol(4 * i + 3); fr = f'{y0}{wn}:{y3}{wn}'
                        if key == 'time': f_ = f'=SUMPRODUCT({fr},{y0}305:{y3}305-{y0}304:{y3}304)/365*$C${wn + 1}'
                        elif key == 'point': f_ = f'=IF(AND({y0}304<$B${wn},$B${wn}<={y3}305),1,0)'
                        else: kr_ = KR[key]; f_ = f'=IF(ABS(SUM({y0}{kr_}:{y3}{kr_}))<1E-12,0,SUMPRODUCT({fr},{y0}{kr_}:{y3}{kr_})/SUM({y0}{kr_}:{y3}{kr_})*$C${wn + 1})'
                        put(ws, f'{L(3 + i)}{rr_}', f_, '0.000000')
            if CQ['links']:
                hr = CQ['link_head']; header(ws, hr, ['Net-debt link term (balance.net_debt_horizon_link)', 'Basis (stated)', 'Conversion', 'Model (quarter rows)', 'Effect on net debt'])
                for j_, Lk in enumerate(CQ['links']):
                    rr_ = hr + 1 + j_; put(ws, f'A{rr_}', f"{Lk['key']} over {Lk.get('from') or 'balance date'} .. {Lk.get('to') or 'stated date'}")
                    put(ws, f'B{rr_}', Lk['basis'], F_M, BLUE); put(ws, f'C{rr_}', Lk['conversion'] if Lk.get('conversion') is not None else '=1-$C$25', '0.0000', BLUE if Lk.get('conversion') is not None else None)
                    put(ws, f'D{rr_}', '=' + QSUM(f'link{j_}', KR[Lk['key']]), F_M); put(ws, f'E{rr_}', f'=C{rr_}*(B{rr_}-D{rr_})', F_M)
                C['link_sum'] = f'SUM(E{hr + 1}:E{hr + len(CQ["links"])})'
            if CQ['shp']:
                hr = CQ['shp_row']; x_ = CQ['shp']; how = x_.get('agg', 'mean'); nq_ = QL['nq']; dr_ = QL['R'][('drv', x_['id'])]
                put(ws, f'A{hr}', f"Share path: driver [{x_['id']}] read on a date (model_engine.path_at: {'quarter ends' if how == 'end' else 'mid-quarter points'}, linear between)", font=BOLD)
                put(ws, f'A{hr + 1}', 'Point date'); put(ws, f'A{hr + 2}', f"Shares ({cq['q']} tab)")
                for jj in range(nq_):
                    c = L(3 + jj); e_ = f'{QN_}!{L(2 + jj)}6'; s_ = f'({e_}-91)' if jj == 0 else f'{QN_}!{L(1 + jj)}6'
                    put(ws, f'{c}{hr + 1}', f'={e_}' if how == 'end' else f'={s_}+INT(({e_}-{s_})/2)', F_D); put(ws, f'{c}{hr + 2}', f'={QN_}!{L(2 + jj)}{dr_}', '#,##0.000', GREEN)
                Dr, Vr = f'$C${hr + 1}:${L(2 + nq_)}${hr + 1}', f'$C${hr + 2}:${L(2 + nq_)}${hr + 2}'; lc = L(2 + nq_)
                def at(t):
                    m_ = f'MATCH({t},{Dr},1)'
                    return (f'IF({t}<=$C${hr + 1},$C${hr + 2},IF({t}>=${lc}${hr + 1},${lc}${hr + 2},INDEX({Vr},{m_})+(INDEX({Vr},{m_}+1)-INDEX({Vr},{m_}))'
                            f'*({t}-INDEX({Dr},{m_}))/MAX(INDEX({Dr},{m_}+1)-INDEX({Dr},{m_}),1)))')
                put(ws, f'A{hr + 3}', 'Shares on the target date (path)'); put(ws, f'B{hr + 3}', '=' + at(A['H']), '#,##0.000')
                C['shH'] = f'$B${hr + 3}'; C['at'] = at
                if CQ['sh_date']:
                    put(ws, f'A{hr + 4}', 'Shares on the stated share-count date (path)'); put(ws, f'C{hr + 4}', '=' + CQ['sh_date'], F_D); put(ws, f'B{hr + 4}', '=' + at(f'$C${hr + 4}'), '#,##0.000')
                    C['sh0d'] = f'$B${hr + 4}'
            elif CQ['sh_date']:
                hr = CQ['shp_row']; put(ws, f'A{hr}', 'Years from last FY end to the stated share-count date'); put(ws, f'C{hr}', '=' + CQ['sh_date'], F_D)
                put(ws, f'B{hr}', f'=(C{hr}-{A["fy_end"]})/365.25', '0.000'); C['tsh0'] = f'$B${hr}'
            Vv[5] = ('Free cash flow earned, balance date to target date (quarter rows)', '=' + QSUM('roll', 324), F_M)
            Vv[6] = ('Shareholder returns + other uses paid (quarter rows)', '=' + QSUM('roll', 325), F_M)
            if 'rcash' in KR: Vv[7] = ('Net interest after tax, less book tax not paid in cash and other cash items (quarter rows)', '=-' + QSUM('roll', KR['rcash']), F_M)
            ndr_ = OVR.get(('ndh',)) or f'{A["ndh"]}{_ndsf}'
            if CQ['nd_date']:
                h0 = CQ['nd_date']; put(ws, 'A57', 'Years from last FY end to the stated net-debt date'); put(ws, 'B57', f'=({h0}-{A["fy_end"]})/365.25', '0.000')
                roll_ = (f'(-(B47-{QSUM("roll0", 324)})+(B48-{QSUM("roll0", 325)})+B49' + (f'+{QSUM("roll0", KR["rcash"])})' if 'rcash' in KR else f'-{A["ir"]}*(1-$C$25)*MAX({A["nd"]},0)*MAX($B$57-$B$14,0))')
                         + (f'+{C["link_sum"]}' if 'link_sum' in C else ''))
                ndf = f'=IF({A["ndh"]}="",{A["nd"]}-B47+B49+B48,{ndr_}+{roll_})'
            else: ndf = f'=IF({A["ndh"]}="",{A["nd"]}-B47+B49+B48,{ndr_})'
            Vv[8] = ('Net debt at target date' + (' (stated, rolled on this case\'s cash path)' if CQ['nd_date'] else ''), ndf + (f'+{A["fin_nd"]}' if 'fin_nd' in A else ''), F_M)
            chg_ = pv(('shchg',), A['shchg'], 'Annual change in diluted shares')
            no_h = C['shH'] if 'shH' in C else f'{A["sh0"]}*(1+{chg_})^MAX($B$13-$B$15,0)'
            if sh.get('horizon') and CQ['sh_date']:
                rat = f'{C["shH"]}/{C["sh0d"]}' if 'shH' in C else f'(1+{chg_})^MAX($B$13-$B$15,0)/(1+{chg_})^MAX({C["tsh0"]}-$B$15,0)'
                shf = f'=IF({A["shh"]}="",{no_h},{A["shh"]}*{rat})'
            elif sh.get('horizon'): shf = f'=IF({A["shh"]}="",{no_h},{A["shh"]})'
            else: shf = f'={no_h}'
            Vv[11] = ('Diluted shares at target date (M)', shf + (f'+{A["fin_sh"]}' if 'fin_sh' in A else '') + (f'+{BB["xH"]}' if BB and 'xH' in BB else ''), '#,##0.0')
            # ONE EPS (Kilian 2026-11-30 "there frankly should not even be two versions"; model_engine.value): each quarter's share count on the
            # target's share path at the quarter's mid-point (a stated horizon count phased in from the share-count date to its own date), and
            # the model quarter EPS the P/E leg sums over the window
            put(ws, f'A{KR["shq"]}', 'Diluted shares (quarter mid-point on the share path; a stated target-date count phases in from the share-count date)')
            put(ws, f'A{KR["eps"]}', 'Model EPS (the one EPS: tie-out, pre-print log and the P/E leg read it)', font=BOLD)
            if sh.get('horizon'):
                h0_ = CQ['sh_date'] or A['H']
                b0_ = (C['sh0d'] if CQ['sh_date'] else C['shH']) if 'shH' in C else (f'({A["sh0"]}*(1+{chg_})^MAX({C["tsh0"]}-$B$15,0))' if CQ['sh_date'] else f'({A["sh0"]}*(1+{chg_})^MAX($B$13-$B$15,0))')
            for q in range(nqp):
                c = qcol(q); j = 4 + q; act = j < QL['na']; t_ = f'({c}304+INT(({c}305-{c}304)/2))'
                base_ = C['at'](t_) if 'at' in C else f'{A["sh0"]}*(1+{chg_})^MAX(({t_}-{A["fy_end"]})/365.25-$B$15,0)'
                if sh.get('horizon'):
                    ph_ = f'IF({h0_}-{A["sh_asof"]}<=0,1,MIN(1,MAX(0,({t_}-{A["sh_asof"]})/({h0_}-{A["sh_asof"]}))))'
                    base_ = f'({base_})*IF({A["shh"]}="",1,1+({A["shh"]}/{b0_}-1)*{ph_})'
                put(ws, f'{c}{KR["shq"]}', '=' + base_, '#,##0.000')
                rep_eps = (QL['reported'].get(QL['labs'][j]) or {}).get('eps') if act else None
                if rep_eps is not None: put(ws, f'{c}{KR["eps"]}', float(rep_eps), F_EPS)
                elif 'nonop_after' in KR: put(ws, f'{c}{KR["eps"]}', f'=({c}314*(1-{c}319)+{c}{KR["nonop_after"]})/{c}{KR["shq"]}', F_EPS)
                else:  # model_engine nd_path at the mid-point: balance - cash earned + returns paid since the balance date + the interest drag
                    ov_ = lambda t2: f'MAX(0,{t2}-MAX({c}304,{A["bal_asof"]}))/({c}305-{c}304)'
                    put(ws, f'{c}{KR["ndr"]}', ('=' if q == 0 else f'={qcol(q - 1)}{KR["ndr"]}+') + f'({c}324-{c}325)*{ov_(f"{c}305")}', F_M)
                    put(ws, f'{c}{KR["ndq"]}', f'={A["nd"]}-' + (f'{qcol(q - 1)}{KR["ndr"]}-' if q else '') + f'({c}324-{c}325)*{ov_(t_)}'
                        f'+{A["ir"]}*(1-$C$25)*MAX({A["nd"]},0)*MAX(0,({t_}-{A["bal_asof"]})/365.25)', F_M)
                    put(ws, f'{c}{KR["eps"]}', f'=({c}314-{A["ir"]}*{c}{KR["ndq"]}/4)*(1-{c}319)/{c}{KR["shq"]}', F_EPS)
                if CQ['exs']:  # model_engine: eps less the named segments' after-tax EBIT (forecast quarters; a reported EPS stays)
                    sx_ = '+'.join(f"{QN_}!{src(q)}{RQ_[('sebit', n_)]}" for n_ in CQ['exs'])
                    put(ws, f'{c}{KR["eps_x"]}', f'={c}{KR["eps"]}' + ('' if rep_eps is not None else f'-({sx_})*(1-{c}319)/{c}{KR["shq"]}'), F_EPS)
            if CQ['exs']: put(ws, f'A{KR["eps_x"]}', 'Model EPS ex ' + ', '.join(CQ['exs']) + ' (the same quarter EPS less their after-tax EBIT; the P/E leg that names them reads it)')
            if 'ndr' in KR: put(ws, f'A{KR["ndr"]}', 'Cash earned less returns paid since the balance date, through the quarter end (running)'); put(ws, f'A{KR["ndq"]}', 'Net debt at the quarter mid-point (the rate on it is the quarter\'s interest: no own non-operating lines)')
            if 'nonop_after' in KR:  # 2026-11-23 (model_engine: the set's own non-operating lines replace rate x net debt in the P/E / levered FCF legs)
                Vv[12] = ('After-tax non-operating cost, next 12 months (the set\'s own interest / other income / preferred lines)',
                          f'=-{QSUM("ntm", KR["nonop_after"])}+{A["ir"]}*(1-$C$25)*' + (A['fin_nd'] if 'fin_nd' in A else '0') + (f'+{A["fin_c"]}' if 'fin_c' in A else ''), F_M)
        else:
            QW = {}
            if eo.get('quarters'):  # quarterly set (model_drivers, 2026-10-29): per-year weights the engine's quarter rows give each metric
                qr = eo['quarters']; yr = {r_['label']: r_ for r_ in eo['rows']}; Dd = dt.date.fromisoformat; Hd = Dd(eo['horizon'])
                wins = dict(ntm=(Hd, Hd + dt.timedelta(days=365)), ltm=(Hd - dt.timedelta(days=365), Hd), roll=(Dd(bal_asof[:10]), Hd))
                _h0 = ((eo.get('bridge') or {}).get('net_debt') or {}).get('stated_date')
                if _h0: wins['roll0'] = (Dd(bal_asof[:10]), Dd(_h0[:10]))  # 2026-11-09: cash roll to the stated net-debt date
                covered = lambda a, b: a >= Dd(qr[0]['start']) - dt.timedelta(days=3) and b <= Dd(qr[-1]['end']) + dt.timedelta(days=3)
                put(ws, 'A180', 'Quarterly set: weight of each projected year in the metric at the target date, from the engine\'s quarter rows (model_engine.quarter_rows; replaces the straight-line weights in rows 37-39)', font=BOLD)
                rq = 181
                gpk = (40,) if GP else ()
                for wk, keys in (('ntm', (22, 24, 32, 33, 26, 31) + gpk), ('ltm', (22, 24, 32, 33, 26, 31) + gpk), ('roll', (31, 34)), ('roll0', (31, 34))):
                    if wk not in wins: continue
                    a_, b_ = wins[wk]
                    if not covered(a_, b_) or (wk.startswith('roll') and a_ >= b_): continue
                    for row in keys:
                        key = {22: 'revenue', 24: 'ebit', 32: 'ebitda', 33: 'adj_ebitda', 26: 'nopat', 31: 'fcff', 34: 'returns', 40: 'gross_profit'}[row]
                        put(ws, f'A{rq}', f'{wk.upper()} weight by year: {key}')
                        for i in range(N):
                            ylab = eo['rows'][i]['label']; tot = yr[ylab][key]; ct = 0.0
                            for q_ in qr:
                                if q_['fy'] != ylab: continue
                                s_, e_ = Dd(q_['start']), Dd(q_['end']); ov = (min(e_, b_) - max(s_, a_)).days
                                if ov > 0: ct += q_[key] * ov / (e_ - s_).days
                            put(ws, f'{L(3 + i)}{rq}', ct / tot if abs(tot) > 1e-9 else 0.0, '0.0000', GREEN)
                        QW[(wk, row)] = rq; rq += 1
            if (('roll', 31) in QW):
                Vv[5] = ('Free cash flow earned, balance date to target date', f'=SUMPRODUCT({rg(QW[("roll", 31)])},{rg(31)})', F_M)
                Vv[6] = ('Shareholder returns + other uses paid', f'=SUMPRODUCT({rg(QW[("roll", 34)])},{rg(34)})', F_M)
            # 2026-11-09 (Kilian "fix that", MOD P25): a stated net debt rolls to the target date on THIS case's cash path
            # (model_engine nd_path(H) - nd_path(H0)); the sheet used to add the base case's roll to every case
            br_ = (eo.get('bridge') or {}).get('net_debt') or {}; roll_ = f'{(br_.get("roll") or 0.0):.6f}'
            if br_.get('stated_date') and ('roll', 31) in QW:
                h0 = d(br_['stated_date']); put(ws, 'A57', 'Years from last FY end to the stated net-debt date'); put(ws, 'B57', f'=(DATE({h0.year},{h0.month},{h0.day})-{A["fy_end"]})/365.25', '0.000')
                e0_ = f'SUMPRODUCT({rg(QW[("roll0", 31)])},{rg(31)})' if ('roll0', 31) in QW else '0'
                p0_ = f'SUMPRODUCT({rg(QW[("roll0", 34)])},{rg(34)})' if ('roll0', 34) in QW else '0'
                roll_ = (f'(-(B47-{e0_})+(B48-{p0_})+B49-{A["ir"]}*(1-$C$25)*MAX({A["nd"]},0)*MAX($B$57-$B$14,0))'
                         + (f'+{br_["link"]:.6f}' if abs(br_.get('link') or 0.0) > 1e-9 else ''))
            Vv[8] = ('Net debt at target date', f'=IF({A["ndh"]}="",{A["nd"]}-B47+B49+B48,{A["ndh"]}{_ndsf}'
                     + (f'+{roll_}' if br_.get('stated_date') else '') + ')' + (f'+{A["fin_nd"]}' if 'fin_nd' in A else ''), F_M)
        put(ws, 'A41', 'Value at the target date', font=BOLD)
        for j, (lab, f, fm) in enumerate(Vv): put(ws, f'A{42 + j}', lab); put(ws, f'B{42 + j}', f, fm)
        header(ws, 58, ['Metric at target date', 'Next 12 months', 'Last 12 months'])
        MET = [('Revenue', 22), ('EBIT', 24), ('EBITDA', 32), ('Adj. EBITDA', 33), ('NOPAT', 26), ('Free cash flow to firm', 31)] + ([('Gross profit', 40)] if GP else [])
        for j, (lab, row) in enumerate(MET):
            rr_ = 59 + j; put(ws, f'A{rr_}', lab)
            if QSUM:  # quarterly set: the engine quarter rows (rows 300+) over the NTM / LTM windows
                kr_ = CQ['row'][{22: 'revenue', 24: 'ebit', 32: 'ebitda', 33: 'adj_ebitda', 26: 'nopat', 31: 'fcff', 40: 'gross_profit'}[row]]
                put(ws, f'B{rr_}', '=' + QSUM('ntm', kr_), F_M); put(ws, f'C{rr_}', '=' + QSUM('ltm', kr_), F_M); continue
            put(ws, f'B{rr_}', f'=SUMPRODUCT({rg(QW.get(("ntm", row), 38))},{rg(row)})', F_M)
            put(ws, f'C{rr_}', f'=SUMPRODUCT({rg(QW[("ltm", row)])},{rg(row)})' if ('ltm', row) in QW else
                f'=SUMPRODUCT({rg(39)},{rg(row)})' + ('+$B$39*$B$22' if row == 22 else ''), F_M)
        header(ws, 66, ['Valuation method', 'Metric', 'Multiple used', 'Basis', 'Metric at target date', 'Value per share', 'Weight', 'Metric key', 'Metric shown (stated per-share figure when used)'])
        per = lambda ev: f'(({ev})-$B$50-$B$51+$B$52)/$B$53'
        put(ws, 'A67', 'DCF (cash flow to target date + terminal)'); put(ws, 'F67', '=' + per('B45'), F_PS); put(ws, 'G67', f'={A["w_dcf"]}', F_PCT)
        r_ = 68; raw_w = []
        for j, ir_ in enumerate(A['hm_rows']):
            m, bs = f'{IN}!A{ir_}', f'{IN}!D{ir_}'
            put(ws, f'A{r_}', f'="Multiple: "&{m}&" ("&{bs}&")"')
            put(ws, f'B{r_}', f'={m}')
            mv_ = pv(("hm", j, "value"), f'{IN}!B{ir_}', f"Target multiple {j + 1}"); ep_ = pv(("hm", j, "eps"), f'{IN}!F{ir_}', f"Stated EPS, multiple {j + 1}")
            fp_ = pv(("hm", j, "fcf_per_share"), f'{IN}!G{ir_}', f"Stated FCF/share, multiple {j + 1}")
            if 'fin_sh' in A or (BB and 'xH' in BB):  # stated EPS / FCF per share are before the expected financing (model_engine.financing_expected) and the re-priced buybacks (sh_pre)
                fe_ = f'({A["ir"]}*(1-$C$25)*{A["fin_nd"]}+{A["fin_c"]})' if 'fin_sh' in A else '0'
                pre_ = '$B$53' + (f'-{A["fin_sh"]}' if 'fin_sh' in A else '') + (f'-{BB["xH"]}' if BB and 'xH' in BB else '')
                ep_ = f'({ep_}*({pre_})-{fe_})/$B$53'; fp_ = f'({fp_}*({pre_})-{fe_})/$B$53'
            pm_ = f'C{r_}*(E{r_}-$B$54)/$B$53*(1+$B$9)'; im_ = f'E{r_}'  # 2026-12-03: the case EPS %Δ moves every P/E form (model_engine eps_f)
            # 2026-11-30 (T): levered FCF on cash taxes when the set has cash-tax lines (model_engine: + NTM/LTM tax_deferral)
            TD_ = (lambda rr0: ''.join(f'+IF({IN}!H{ir_},IF(D{rr0}="ltm",${qcol(nqp)}${KR[k_]},$B${KR[k_]}),0)' for k_ in ('tdef', 'fother') if k_ in KR)) if QSUM else (lambda rr0: '')
            if QSUM:  # ONE EPS (2026-11-30, model_engine.value): the model quarter EPS over the window, before the expected financing like a stated EPS
                fe0_ = f'({A["ir"]}*(1-$C$25)*{A["fin_nd"]}+{A["fin_c"]})' if 'fin_sh' in A else '0'
                pre0_ = '$B$53' + (f'-{A["fin_sh"]}' if 'fin_sh' in A else '') + (f'-{BB["xH"]}' if BB and 'xH' in BB else '')
                er_ = KR['eps_x'] if hms[j].get('ex_segments') else KR['eps']
                eq_ = f'IF(D{r_}="ltm",{QSUM("ltm", er_)},{QSUM("ntm", er_)})'
                em_ = f'({eq_}*({pre0_})-{fe0_})/$B$53*(1+$B$9)'; pm_ = f'C{r_}*{em_}'; im_ = f'IF(B{r_}="P/E",{em_},E{r_})'
            put(ws, f'C{r_}', f'=IF(B{r_}="FCF yield",{mv_}*(1-$B$8),IF(B{r_}="EV/FCF",{mv_}*(1+$B$8),{mv_}+IF(B{r_}="EV/sales",0.1,1)*$B$6))', '0.00')
            put(ws, f'D{r_}', f'={bs}')
            h_ = f'IF(B{r_}="EV/sales",1,IF(B{r_}="EV/EBIT",2,IF(B{r_}="EV/EBITDA",IF({IN}!E{ir_}="adjusted",4,3),IF(B{r_}="P/E",5,6))))'
            put(ws, f'H{r_}', f'=IF(B{r_}="EV/gross profit",7,{h_})' if GP else f'={h_}')
            cb_, cc_ = (',$B$65', ',$C$65') if GP else ('', '')
            put(ws, f'E{r_}', f'=IF(D{r_}="ltm",CHOOSE(H{r_},$C$59,$C$60,$C$61,$C$62,$C$63,$C$64{cc_}),CHOOSE(H{r_},$B$59,$B$60,$B$61,$B$62,$B$63,$B$64{cb_}))', F_M)
            put(ws, f'F{r_}', f'=IF(OR(B{r_}="EV/EBITDA",B{r_}="EV/sales",B{r_}="EV/EBIT"' + (f',B{r_}="EV/gross profit"' if GP else '') + f'),{per(f"C{r_}*E{r_}")},'
                               f'IF(B{r_}="P/E",IF({IN}!F{ir_}<>"",C{r_}*{ep_}*(1+$B$9),{pm_}),'
                               f'IF({IN}!G{ir_}<>"",{fp_}*(1+$B$9)/C{r_},(E{r_}{TD_(r_)}-IF({IN}!H{ir_},$B$54,0))/C{r_}/$B$53))+$B$52/$B$53)', F_PS)
            if hms[j]['metric'] == 'EV/FCF':  # model_engine EV/FCF: FCFF + stock comp (EBIT after it) + book tax less cash taxes, x multiple, bridged like the EV legs
                if QSUM and 'fother' in KR: raise SystemExit(f'{sym}: EV/FCF with fcf_other lines is not wired (model_engine refuses it)')
                b_ = hms[j].get('basis', 'ntm'); x_ = '$B$64' if b_ == 'ntm' else '$C$64'
                if hms[j]['sbc_expensed']: x_ += '+' + (QSUM(b_, KR['sbc']) if QSUM else f'SUMPRODUCT({rg(38 if b_ == "ntm" else 39)},{rg(30)})')
                if QSUM and 'tdef' in KR: x_ += f'+$B${KR["tdef"]}' if b_ == 'ntm' else f'+${qcol(nqp)}${KR["tdef"]}'
                put(ws, f'E{r_}', '=' + x_, F_M); put(ws, f'F{r_}', '=' + per(f'C{r_}*E{r_}'), F_PS)
            put(ws, f'G{r_}', f'={IN}!C{ir_}' + ('*$B$98' if ctx else ''), F_PCT); raw_w.append(f'{IN}!C{ir_}')
            put(ws, f'I{r_}', f'=IF(AND(B{r_}="P/E",{IN}!F{ir_}<>""),{ep_}*(1+$B$9),IF(AND(B{r_}="FCF yield",{IN}!G{ir_}<>""),{fp_}*(1+$B$9),{im_}))', '#,##0.00'); r_ += 1
        if A['seg_rows']:
            ev = '+'.join(f'{pv(("seg", j_, "ntm_metric"), f"{IN}!B{x}", f"Segment {j_ + 1} NTM metric")}*{pv(("seg", j_, "multiple"), f"{IN}!D{x}", f"Segment {j_ + 1} multiple")}' for j_, x in enumerate(A['seg_rows']))
            put(ws, f'A{r_}', 'Sum of the parts'); put(ws, f'F{r_}', '=' + per(f'({ev})*(1+$B$8)'), F_PS); put(ws, f'G{r_}', f'={A["w_sotp"]}' + ('*$B$98' if ctx else ''), F_PCT); raw_w.append(A['w_sotp']); r_ += 1
        for x in A['cus_rows']:
            put(ws, f'A{r_}', f'="Custom: "&{IN}!A{x}'); put(ws, f'F{r_}', f'={pv(("cus", A["cus_rows"].index(x)), f"{IN}!B{x}", "Custom value per share")}*(1+$B$10)', F_PS); put(ws, f'G{r_}', f'={IN}!C{x}' + ('*$B$98' if ctx else ''), F_PCT); raw_w.append(f'{IN}!C{x}'); r_ += 1
        if sop:  # explicit parts block (rows 230+): live metric x multiple, engine value for the other methods
            put(ws, 'A229', 'Sum of the parts (explicit parts): value of each part after ownership', font=BOLD)
            pv_ = (eo['legs'].get('sotp_parts') or {}).get('parts', {})
            for j, (p_, x) in enumerate(zip(sop, A['sp_rows'])):
                rr_ = 230 + j; mth = p_.get('method', 'multiple'); put(ws, f'A{rr_}', f'={IN}!A{x}'); put(ws, f'C{rr_}', f'={IN}!C{x}')
                if mth == 'multiple': put(ws, f'B{rr_}', f'={pv(("sp", j, "metric_value"), f"{IN}!D{x}", f"Part {j + 1} metric")}*{pv(("sp", j, "multiple"), f"{IN}!E{x}", f"Part {j + 1} multiple")}*(1+$B$8)*{IN}!F{x}', F_M)
                elif mth == 'value': put(ws, f'B{rr_}', f'={pv(("sp", j, "value"), f"{IN}!G{x}", f"Part {j + 1} value")}' + ('*(1+$B$8)' if p_.get('scale_with_multiple') else '') + f'*{IN}!F{x}', F_M)
                else: put(ws, f'B{rr_}', (pv_.get(p_['name']) or {}).get('value', 0.0), F_M); put(ws, f'D{rr_}', f'{mth}: valued by model_engine.py for this scenario', font=GREY)
            z_ = 229 + len(sop)
            put(ws, f'A{r_}', 'Sum of the parts (explicit parts)')
            put(ws, f'F{r_}', f'=(SUMIF($C$230:$C${z_},"ev",$B$230:$B${z_})*(1-{A["sp_hd"]})-$B$50-$B$51+$B$52)/$B$53+SUMIF($C$230:$C${z_},"equity",$B$230:$B${z_})*(1-{A["sp_hd"]})/$B$53', F_PS)
            put(ws, f'G{r_}', f'={A["sp_w"]}' + ('*$B$98' if ctx else ''), F_PCT); raw_w.append(A['sp_w']); r_ += 1
        for k_ in ENG_LEGS:  # rNPV / NAV / REIT legs: the engine's value for this scenario
            lg = eo['legs'].get(k_) or {}
            put(ws, f'A{r_}', f'Engine-computed: {k_}'); put(ws, f'F{r_}', lg.get('value', 0.0), F_PS); put(ws, f'G{r_}', lg.get('weight', 0.0), F_PCT)
            put(ws, f'I{r_}', 'valued by model_engine.py for this scenario', font=GREY); raw_w.append(str(lg.get('weight', 0.0))); r_ += 1
        if ctx:  # the DCF takes its weight; the other methods share the rest in their own proportions (model_engine.value)
            put(ws, 'A98', 'Scale on the other methods\' weights (fixed DCF)'); put(ws, 'B98', f'=IF(SUM({",".join(raw_w) or 0})>0,(1-{A["w_dcf"]})/SUM({",".join(raw_w) or 0}),0)', '0.0000')
        put(ws, f'A{r_}', 'Value per share at target date (weighted methods)', font=BOLD)
        put(ws, f'F{r_}', f'=SUMPRODUCT(F67:F{r_ - 1},G67:G{r_ - 1})/SUM(G67:G{r_ - 1})', F_PS, BOLD)
        C['hv'] = f"'{name}'!$F${r_}"; C['legs'] = (67, r_ - 1); C['hv_row'] = r_
        ws.column_dimensions['A'].width = 46
        for c in range(2, 3 + N): ws.column_dimensions[L(c)].width = 13
        ws.freeze_panes = 'B19'
        return C
    QOV = {}
    if QL:  # the live quarter tabs: Quarters (base) and, per case, its own build over the moved drivers (2026-11-09)
        _quarters_live(wb, sym, mi, raw, e0, QL, _qb, A, R, M, IN, pcol, N, yrs, unit, H_, V, adjs, hms, segs, cus, sop, CQ)
        for k in A['sc_rows']:
            QOV[k] = _quarters_live(wb, sym, mi, raw, e0, QL, _qb, A, R, M, IN, pcol, N, yrs, unit, H_, V, adjs, hms, segs, cus, sop, CQ,
                                    case=dict(name=f'Quarters - {k}', title=f'{k} case', calc=calc_names[k], moves=(sc[k].get('deltas') or {}).get('drivers') or {}))
    CFc = calc(CFN, 'research target (12m) (reconciled set, no scenario deltas)', [0] * len(DK), cq=dict(q='Quarters', ovr={}, live=False))
    SC = {k: calc(calc_names[k], f'{k} scenario', [f'=N({IN}!{L(3 + c)}{rr})' for c in range(len(DK))], sc[k].get('deltas'),
                  cq=dict(q=f'Quarters - {k}', ovr=QOV.get(k) or {}, live=bool(QL))) for k, rr in A['sc_rows'].items()}

    # ================= Valuation: target derivation (top of the tab) =================
    put(V, 'A1', f'{sym}: valuation and price target derivation', font=TITLE)
    put(V, 'A2', 'Value per share at the target date = weighted methods below; the base case is the 12-month median, with the downside and upside cases as its 10th and 90th percentiles (Distribution tab).', font=GREY)
    header(V, 3, ['Method', 'Multiple', 'Metric at target date', 'Value per share', 'Weight', 'Contribution'])
    a_, z_ = CFc['legs']
    off = 1 if NODCF else 0  # no DCF row when the DCF weight is 0 (the DCF is the first leg, Calc row 67)
    assert not off or a_ == 67
    for k in range(a_ + off, z_ + 1):
        rr = 4 + (k - a_ - off)
        put(V, f'A{rr}', f'={CF}!A{k}', font=GREEN); put(V, f'B{rr}', f'=IF({CF}!C{k}="","",{CF}!C{k})', '0.00', GREEN)
        put(V, f'C{rr}', f'=IF({CF}!I{k}="","",{CF}!I{k})', '#,##0.00', GREEN); put(V, f'D{rr}', f'={CF}!F{k}', F_PS, GREEN)
        put(V, f'E{rr}', f'={CF}!G{k}', F_PCT, GREEN); put(V, f'F{rr}', f'=D{rr}*E{rr}/SUM($E$4:$E${3 + n_legs})', F_PS)
    rr = 4 + n_legs; put(V, f'A{rr}', 'Research target (12m) per share', font=BOLD); put(V, f'D{rr}', f'={CFc["hv"]}', F_PS, BOLD); put(V, f'F{rr}', f'=SUM(F4:F{rr - 1})', F_PS, BOLD)
    FVR = f'Valuation!$D${rr}'
    r0 = rr + 2; section(V, r0, '12-month EPS basis (what the P/E is applied to)', 9)
    header(V, r0 + 1, ['Fiscal year'] + [f'=Model!{pcol(i)}5' for i in range(N)])
    put(V, f'A{r0 + 2}', 'Share of the 12 months after the target date'); put(V, f'A{r0 + 3}', 'Model EPS (Model tab)')
    for i in range(N):
        put(V, f'{L(2 + i)}{r0 + 2}', f'={CF}!{L(3 + i)}38', F_PCT, GREEN); put(V, f'{L(2 + i)}{r0 + 3}', f'=Model!{pcol(i)}{R["eps"]}', F_EPS, GREEN)
    put(V, f'A{r0 + 4}', 'Model EPS, next 12 months after the target date' + (' (sum of the quarter EPS, the one EPS)' if QL else ''))
    if QL:  # ONE EPS (2026-11-30): the quarter EPS over the NTM window (base Calc tab), what the P/E leg applies to
        _w, _r = CQ['win']['ntm'], CQ['row']['eps']; _q0, _q1 = L(3), L(2 + 4 * N)
        put(V, f'B{r0 + 4}', f'=SUMPRODUCT({CF}!${_q0}${_w}:${_q1}${_w},{CF}!${_q0}${_r}:${_q1}${_r})*{CF}!$C${_w + 1}', F_EPS, BOLD)
    else: put(V, f'B{r0 + 4}', f'=SUMPRODUCT(B{r0 + 2}:{L(1 + N)}{r0 + 2},B{r0 + 3}:{L(1 + N)}{r0 + 3})', F_EPS, BOLD)
    pe_rows = [x for x, hm in zip(A['hm_rows'], hms) if hm['metric'] == 'P/E' and hm.get('eps') is not None]
    if pe_rows:
        put(V, f'A{r0 + 5}', 'Stated next-12-month EPS used by the P/E method (consensus basis, cited)'); put(V, f'B{r0 + 5}', f'={IN}!F{pe_rows[0]}', F_EPS)
        put(V, f'C{r0 + 5}', f'=B{r0 + 5}/B{r0 + 4}-1', F_PCT, ITAL); put(V, f'D{r0 + 5}', 'vs model EPS', font=GREY)
    r1 = r0 + 7
    if NODCF: put(V, f'A{r1}', 'No DCF leg for this name (DCF weight 0), so no DCF build.', font=GREY)
    else:
     section(V, r1, 'DCF build (free cash flow to firm, discounted to the target date)', 9)
     header(V, r1 + 1, ['Fiscal year'] + [f'=Model!{pcol(i)}5' for i in range(N)])
     for j, (lab, crow, fmt) in enumerate([('Free cash flow to firm', 31, F_M), ('Share of the year after the target date', 35, F_PCT), ('PV at target date', 36, F_M)]):
         put(V, f'A{r1 + 2 + j}', lab)
         for i in range(N): put(V, f'{L(2 + i)}{r1 + 2 + j}', f'={CF}!{L(3 + i)}{crow}', fmt, GREEN)
     rows_ = [('PV of free cash flow after the target date', 'B42', F_M), ('Terminal value (final year)', 'B43', F_M), ('PV of terminal value', 'B44', F_M),
              ('Enterprise value at target date', 'B45', F_M), ('Terminal value share of DCF', 'B46', F_PCT), ('Net debt at target date', 'B50', F_M),
              ('Minority interests', 'B51', F_M), ('Adjustments', 'B52', F_M), ('Diluted shares at target date (M)', 'B53', '#,##0.0'),
              ('DCF value per share', 'F67', F_PS), ('WACC', 'B12', F_PCT)]
     for j, (lab, cref, fmt) in enumerate(rows_):
         put(V, f'A{r1 + 6 + j}', lab); put(V, f'B{r1 + 6 + j}', f'={CF}!{cref}', fmt, GREEN)
     iw = (eng.get('sets', {}).get('supervisor') or {}).get('implied_wacc_for_multiples')
     if iw is not None:
         put(V, f'A{r1 + 6 + len(rows_)}', 'WACC at which the DCF equals the multiples (reverse DCF, engine run; not live)'); put(V, f'B{r1 + 6 + len(rows_)}', iw, F_PCT)
     assert r1 + 7 + len(rows_) < v0 - 1, 'valuation blocks overlap the assumptions'

    # ================= Distribution =================
    put(D, 'A1', f'{sym}: 12-month distribution (base case = median; downside = 10th, upside = 90th percentile; a split Student-t in log price with its own spread and tail on each side)', font=TITLE)
    header(D, 3, ['Case', 'Percentile', 'Value at target date', 'Story'])
    put(D, 'A4', 'downside'); put(D, 'B4', 0.1, F_PCT); put(D, 'A5', 'base'); put(D, 'B5', 0.5, F_PCT); put(D, 'A6', 'upside'); put(D, 'B6', 0.9, F_PCT)
    put(D, 'C5', f'={CFc["hv"]}', F_PS, GREEN); put(D, 'D5', 'the reconciled set (research target (12m))')
    for k, rr_d in (('downside', 4), ('upside', 6)):
        if k in SC:
            put(D, f'C{rr_d}', f'={SC[k]["hv"]}', F_PS, GREEN); put(D, f'D{rr_d}', f'={IN}!{L(3 + len(DK))}{A["sc_rows"][k]}')
        else: put(D, f'D{rr_d}', 'no case: this side uses the default spread')
    rS = 8
    put(D, f'A{rS}', 'Downside spread (log vol)'); put(D, f'B{rS}', f'=IF(ISNUMBER(C4),LN(C5/C4)/NORMSINV(0.9),{A["sv"]})', F_PCT)
    put(D, f'A{rS + 1}', 'Upside spread (log vol)'); put(D, f'B{rS + 1}', f'=IF(ISNUMBER(C6),LN(C6/C5)/NORMSINV(0.9),{A["sv"]})', F_PCT)

    put(D, f'C{rS}', f'=IF(B{rS}<0.02,"FLAG: downside case at or above base","")'); put(D, f'C{rS + 1}', f'=IF(B{rS + 1}<0.02,"FLAG: upside case at or below base","")')
    wf_ = ((eng.get('sets') or {}).get('supervisor') or {}).get('width_floor') or {}  # engine side-vol width floor (multiple variability)
    # The floor the engine applied, exactly, from the engine run itself (2026-12-16, CRDO 12-11 fix refused at verify: the Sheet re-derived
    # the floor from live files; a daily price row landing between the engine run and the Sheet build moved the trailing vol, the Sheet
    # fell back to the 4-place rounded floor and its 25th/75th percentiles missed the engine by 1e-3/4e-3). A widened side's vol IS the
    # floor (side_vol, unrounded); an unwidened side's floor sits below its case spread, so it is capped there and MAX picks the case.
    _sv = ((eng.get('sets') or {}).get('supervisor') or {}).get('side_vol') or {}
    _wfu = {**wf_, **{k: (_sv[k] if k in (wf_.get('widened') or []) else min(wf_.get(k) or 0.0, _sv[k])) for k in ('down', 'up') if k in _sv}} if wf_ and _sv else None
    put(D, f'D{rS}', f"width floor ({(_wfu or wf_).get('down_source') or 'exit-multiple miss floor'})"); put(D, f'E{rS}', float((_wfu or wf_).get('down') or 0.0), '0.00000%')
    put(D, f'D{rS + 1}', 'width floor (multiple variability)'); put(D, f'E{rS + 1}', float((_wfu or wf_).get('up') or 0.0), '0.00000%')
    SD_, SU_ = f'MAX(Distribution!$B${rS},Distribution!$E${rS},0.02)', f'MAX(Distribution!$B${rS + 1},Distribution!$E${rS + 1},0.02)'
    _d, _u = SD_.replace('Distribution!', ''), SU_.replace('Distribution!', '')
    # 2026-12-03 (Kilian card 'Split-t, recent tails', model_engine.split_t): each side a half Student-t pinned at the 10th / 90th
    # percentile; t quantile = sign x SQRT(df x (1 / BETAINV(2 min(p, 1 - p), df / 2, 0.5) - 1)), CDF from BETADIST (both take a
    # fractional df, as the engine); mean = average of the price over the engine's TAIL_GRID midpoint quantiles (columns Y:Z)
    put(D, f'F{rS}', 'Tail df (downside, Student-t)'); put(D, f'G{rS}', float(ME.TAIL_DF_DOWN), '0.0', BLUE)
    put(D, f'F{rS + 1}', 'Tail df (upside, Student-t)'); put(D, f'G{rS + 1}', float(ME.TAIL_DF_UP), '0.0', BLUE)
    # the median's t quantile is 0: Claude Sheets returns #NUM! for BETAINV(1, ...), so p = 0.5 is written as 0 (GOOGL Sheet 2026-12-03)
    TI = lambda pp, nu: '0' if pp == 0.5 else f'(IF({pp}<0.5,-1,1)*SQRT({nu}*(1/BETAINV(2*MIN({pp},1-({pp})),{nu}/2,0.5)-1)))'
    ND_, NU_ = 'Distribution!$G$' + str(rS), 'Distribution!$G$' + str(rS + 1)
    put(D, f'F{rS + 2}', 'Scale: t 90th pct / normal 90th (down)'); put(D, f'G{rS + 2}', '=' + TI(0.9, ND_) + '/NORMSINV(0.9)', '0.000000')
    put(D, f'F{rS + 3}', 'Scale: t 90th pct / normal 90th (up)'); put(D, f'G{rS + 3}', '=' + TI(0.9, NU_) + '/NORMSINV(0.9)', '0.000000')
    KD_, KU_ = 'Distribution!$G$' + str(rS + 2), 'Distribution!$G$' + str(rS + 3)
    NG = int(ME.TAIL_GRID); g0 = rS + 1
    put(D, f'Y{rS}', 'u (grid)', font=BOLD); put(D, f'Z{rS}', 'g(u): log move / side spread', font=BOLD)
    for i in range(NG):
        r_ = g0 + i; dn_ = (i + 0.5) / NG < 0.5
        put(D, f'Y{r_}', f'=({i}+0.5)/{NG}'); put(D, f'Z{r_}', '=' + TI(f'Y{r_}', ND_ if dn_ else NU_) + '/' + (KD_ if dn_ else KU_))
    _gl, _gu = f'Z{g0}:Z{g0 + NG // 2 - 1}', f'Z{g0 + NG // 2}:Z{g0 + NG - 1}'
    put(D, f'A{rS + 2}', 'Mean'); put(D, f'B{rS + 2}', f'=C5*(SUMPRODUCT(EXP({_d}*{_gl}))+SUMPRODUCT(EXP({_u}*{_gu})))/{NG}', F_PS)
    def PkX(K):
        x_ = f'(LN({K}/Distribution!$C$5)/IF({K}<Distribution!$C$5,{SD_}/{KD_},{SU_}/{KU_}))'
        nu_ = f'IF({K}<Distribution!$C$5,{ND_},{NU_})'
        return f'IF({K}<Distribution!$C$5,1-0.5*BETADIST({nu_}/({nu_}+{x_}^2),{nu_}/2,0.5),0.5*BETADIST({nu_}/({nu_}+{x_}^2),{nu_}/2,0.5))'
    QS = [('Median (model target)', 0.5), ('10th percentile', 0.1), ('25th percentile', 0.25), ('75th percentile', 0.75), ('90th percentile', 0.9)]
    q0 = rS + 4; header(D, q0, ['Quantile', 'Price'])
    Q = {}
    for j, (lab, q) in enumerate(QS):
        put(D, f'A{q0 + 1 + j}', lab); put(D, f'B{q0 + 1 + j}', f'=$C$5*EXP(' + TI(q, ND_ if q < 0.5 else NU_) + '/' + (KD_ if q < 0.5 else KU_) + '*' + (SD_ if q < 0.5 else SU_) + ')', F_PS)
        Q[q] = f'Distribution!$B${q0 + 1 + j}'
    MEANREF = f'Distribution!$B${rS + 2}'; FVRT = FVR
    DEAL = ((eng.get('sets') or {}).get('supervisor') or {}).get('deal')
    if DEAL:  # 2026-11-13 unsigned takeover talks (model_engine.deal_mix): target = p x deal value + (1 - p) x standalone; mixture distribution
        # 2026-11-16 (special situations playbook cards): typed events (T1-T5), stock / mixed consideration (ratio x the acquirer's
        # research target (12m) with the acquirer's width), cash discounted from a close after the horizon, the odds rule (B, p_mkt)
        ev = (mi.get('deal_events') or [{}])[0]; d0 = q0 + len(QS) + 3; cons = ev.get('consideration') or 'cash'; STK = cons != 'cash'
        _ty = f"{ev['type']} {ME._deal_odds().TYPES.get(ev['type'], '')}, {cons}" if ev.get('type') else 'unsigned talks, cash'
        put(D, f'A{d0}', f'Deal ({_ty}): {ev.get("name", "")} (mixture: p x the deal leg + (1 - p) x the standalone distribution above)', font=BOLD)
        put(D, f'A{d0 + 1}', 'Deal probability (p)'); put(D, f'B{d0 + 1}', ev['probability'], F_PCT, BLUE); put(D, f'C{d0 + 1}', (ev.get('probability_basis') or '')[:240])
        h0 = d0 + 9; x0 = h0 + 6  # stock / mixed inputs and the odds rule sit below the mixture quantiles (columns G onward hold the bisection)
        if STK:
            put(D, f'A{x0}', 'Stock / mixed deal leg (deal value = cash x discount to the horizon + ratio x acquirer research target (12m))', font=BOLD)
            rows_ = [('Cash per share', float(ev.get('cash_per_share') or 0.0), F_PS), ('Exchange ratio (acquirer shares per share)', float(ev['ratio']), '0.0000'),
                     (f"Acquirer {ev.get('acquirer', '')} research target (12m)", float(ev['acquirer_target']), F_PS),
                     ('Acquirer downside log width (P10 side)', float(ev['acquirer_sd_down']), F_PCT), ('Acquirer upside log width (P90 side)', float(ev['acquirer_sd_up']), F_PCT)]
            for k_, (lab_, v_, f_) in enumerate(rows_): put(D, f'A{x0 + 1 + k_}', lab_); put(D, f'B{x0 + 1 + k_}', v_, f_, BLUE)
            put(D, f'C{x0 + 3}', (ev.get('acquirer_basis') or '')[:240])
            XC, XR, XA, XD, XU = (f'Distribution!$B${x0 + 1 + k_}' for k_ in range(5)); xr = x0 + 6
        else: xr = x0
        _close = ev.get('expected_close'); XDF = '1'
        if _close:
            put(D, f'A{xr}', 'Expected close'); put(D, f'B{xr}', dt.date.fromisoformat(str(_close)[:10]), F_D, BLUE)
            put(D, f'A{xr + 1}', 'Discount rate (T-bill) for cash after the horizon'); put(D, f'B{xr + 1}', float(ev.get('discount_rate') or 0.0), F_PCT, BLUE)
            put(D, f'A{xr + 2}', 'Cash discount factor, close to target date'); put(D, f'B{xr + 2}', f'=(1+B{xr + 1})^-MAX((B{xr}-{A["H"]})/365.25,0)', '0.000000')
            XDF = f'Distribution!$B${xr + 2}'; xr += 3
        if STK:
            put(D, f'A{d0 + 2}', 'Deal value per share (12m)'); put(D, f'B{d0 + 2}', f'={XC}*{XDF}+{XR}*{XA}', F_PS)
            put(D, f'A{d0 + 3}', 'Deal leg width: the acquirer\'s (rows below)')
        else:
            put(D, f'A{d0 + 2}', 'Deal price per share'); put(D, f'B{d0 + 2}', ev['price_per_share'] if XDF == '1' else f'={ev["price_per_share"]}*{XDF}', F_PS, BLUE if XDF == '1' else None)
            put(D, f'C{d0 + 2}', (ev.get('price_basis') or '')[:240])
            put(D, f'A{d0 + 3}', 'Deal leg spread (log vol)'); put(D, f'B{d0 + 3}', ev.get('deal_sd_log', 0.03), F_PCT, BLUE)
        if ev.get('type'):  # the odds rule, for reference (p above is the booked input; the engine refuses a 'market' p off p_mkt)
            put(D, f'A{xr}', 'Odds rule: p_mkt = (S - B) / (D_mkt - B), B = U x (1 + 0.15 x cash share) (Kilian 2026-11-16)', font=BOLD)
            _ed = dt.date.fromisoformat(str(ev['entry_date'])[:10])
            put(D, f'A{xr + 1}', 'Price the odds are read at (S)'); put(D, f'B{xr + 1}', float(ev['spot_at_entry']), F_PS, BLUE); put(D, f'C{xr + 1}', f'entry {_ed}')
            put(D, f'A{xr + 2}', 'Undisturbed price (U)'); put(D, f'B{xr + 2}', float(ev['undisturbed']), F_PS, BLUE)
            _cn = float(ev.get('cash_per_share') or 0.0) if STK else float(ev['price_per_share'])
            _dfn = f'(1+{float(ev.get("discount_rate") or 0.0)})^-MAX((DATE({dt.date.fromisoformat(str(_close)[:10]):%Y,%-m,%-d})-DATE({_ed:%Y,%-m,%-d}))/365.25,0)' if _close else '1'
            _acq = f'+{float(ev["ratio"])}*{float(ev["acquirer_spot"])}' if STK else ''
            put(D, f'A{xr + 3}', 'Deal value at market (D_mkt)'); put(D, f'B{xr + 3}', f'={_cn}*{_dfn}{_acq}', F_PS); put(D, f'C{xr + 3}', f"acquirer spot {ev.get('acquirer_spot')}" if STK else '')
            put(D, f'A{xr + 4}', 'Break price (B)'); put(D, f'B{xr + 4}', f'=B{xr + 2}*(1+0.15*{_cn}*{_dfn}/B{xr + 3})', F_PS)
            put(D, f'A{xr + 5}', 'Market-implied p (p_mkt)'); put(D, f'B{xr + 5}', f'=(B{xr + 1}-B{xr + 4})/(B{xr + 3}-B{xr + 4})', F_PCT)
            put(D, f'C{xr + 5}', f"p source: {ev.get('probability_source')}" + ('; PROVISIONAL fast-lane entry' if ev.get('provisional') else ''))
        P_, DP, DS = f'Distribution!$B${d0 + 1}', f'Distribution!$B${d0 + 2}', f'Distribution!$B${d0 + 3}'
        put(D, f'A{d0 + 4}', 'Standalone model target (12m)'); put(D, f'B{d0 + 4}', '=$C$5', F_PS)
        put(D, f'A{d0 + 5}', 'Deal-weighted model target (12m)'); put(D, f'B{d0 + 5}', f'={P_}*{DP}+(1-{P_})*$C$5', F_PS, BOLD)
        put(D, f'A{d0 + 6}', 'Deal-weighted research target (12m) (no scenario deltas)'); put(D, f'B{d0 + 6}', f'={P_}*{DP}+(1-{P_})*{FVR}', F_PS, BOLD)
        _md = (f'({XC}*{XDF}+{XR}*{XA}*(EXP({XD}^2/2)*NORMSDIST(-{XD})+EXP({XU}^2/2)*NORMSDIST({XU})))' if STK else f'{DP}*EXP({DS}^2/2)')
        put(D, f'A{d0 + 7}', 'Deal-weighted mean'); put(D, f'B{d0 + 7}', f'={P_}*{_md}+(1-{P_})*$B${rS + 2}', F_PS)
        put(D, f'A{rS + 2}', 'Mean (standalone)')
        PkS = PkX
        if STK:
            _ch = f'({XC}*{XDF})'
            PdX = lambda K: f'IF({K}<={_ch},1,1-NORMSDIST(LN(({K}-{_ch})/({XR}*{XA}))/IF({K}-{_ch}<{XR}*{XA},{XD},{XU})))'
        else: PdX = lambda K: f'(1-NORMSDIST(LN({K}/{DP})/{DS}))'
        PkX = lambda K: f'{P_}*' + PdX(K) + f'+(1-{P_})*(' + PkS(K) + ')'
        h0 = d0 + 9; header(D, h0, ['Mixture quantile', 'Price', '', 'Bisection: 60 steps per quantile (columns G onward), as the engine'])
        Qd = {0.5: f'Distribution!$B${d0 + 5}'}
        for j, q in enumerate((0.1, 0.25, 0.75, 0.9)):
            cl, ch = L(7 + 2 * j), L(8 + 2 * j); r0 = h0 + 1
            put(D, f'{cl}{h0}', f'lo q{int(q * 100)}', font=BOLD); put(D, f'{ch}{h0}', f'hi q{int(q * 100)}', font=BOLD)
            put(D, f'{cl}{r0}', f'=MIN({DP},$C$5)*0.05'); put(D, f'{ch}{r0}', f'=MAX({DP},$C$5)*20')
            for i in range(60):
                rr_, nx = r0 + i, r0 + i + 1; m_ = f'(({cl}{rr_}+{ch}{rr_})/2)'; test = f'(1-(' + PkX(m_) + f'))<{q}'
                put(D, f'{cl}{nx}', f'=IF({test},{m_},{cl}{rr_})'); put(D, f'{ch}{nx}', f'=IF({test},{ch}{rr_},{m_})')
            put(D, f'A{h0 + 1 + j}', f'{int(q * 100)}th percentile'); put(D, f'B{h0 + 1 + j}', f'=({cl}{r0 + 60}+{ch}{r0 + 60})/2', F_PS)
            Qd[q] = f'Distribution!$B${h0 + 1 + j}'
        Q = Qd; MEANREF = f'Distribution!$B${d0 + 7}'; FVRT = f'Distribution!$B${d0 + 6}'
    D.column_dimensions['A'].width = 26; D.column_dimensions['D'].width = 60
    for c in range(2, 16): D.column_dimensions[L(c)].width = max(D.column_dimensions[L(c)].width or 0, 12)

    # ================= Sensitivity =================
    put(SE, 'A1', f'{sym}: sensitivity tables (bold = current inputs; every cell recalculates from the live model)', font=TITLE)
    rg = lambda row: f"{CF}!$C${row}:${lastc}${row}"
    # 1. DCF value per share: WACC x terminal growth
    exit_tv = tm.get('method') == 'exit_multiple'  # exit-multiple terminal: growth does not move the DCF, so flex the exit multiple
    if NODCF: put(SE, 'A3', 'No DCF leg for this name (DCF weight 0), so no DCF sensitivity.', font=GREY)
    if ctx:  # fixed DCF: WACC x RONIC (growth is the engine's 3%)
        T, flc = CFc['fade']['T'], CFc['fade']['flc']; g_ = A['g']
        put(SE, 'A3', 'DCF value per share: WACC (down) x return on new capital after the fade (across)', font=BOLD)
        put(SE, 'A4', 'WACC \\ RONIC', font=BOLD); rsteps = [-0.05, -0.025, 0, 0.05, 0.10]; steps = [-0.01, -0.005, 0, 0.005, 0.01]
        for j, s_ in enumerate(rsteps): put(SE, f'{L(2 + j)}4', f'={A["ronic"]}+({s_})', F_PCT, BOLD)
        for i_, s_ in enumerate(steps):
            rr = 5 + i_; put(SE, f'A{rr}', f'={A["wacc"]}+({s_})', F_PCT, BOLD)
            for j in range(5):
                c = L(2 + j); w, RN_ = f'$A{rr}', f'MAX({c}$4,$A{rr})'
                st = f'({CF}!$B$119+{g_}/{RN_}*{CF}!$B$125-{CF}!$B$122*{g_}/(1+{g_}))'
                ev = (f'SUMPRODUCT({rg(31)},{rg(35)},(1+{w})^(-({rg(19)}-{CF}!$B$13)))'
                      f'+SUMPRODUCT({CF}!$C$114:${flc}$114-{CF}!$C$115:${flc}$115*({st}-{CF}!$B$120),{CF}!$C$112:${flc}$112,(1+{w})^(-({CF}!$C$101:${flc}$101-{CF}!$B$13)))'
                      f'+({CF}!${flc}$106-IF({CF}!$B$123,{CF}!${flc}$110*(1-{CF}!$B$118),0))*(1+{g_})*(1-{g_}/{RN_})/({w}-{g_})/(1+{w})^({T}-{CF}!$B$13)')
                put(SE, f'{c}{rr}', f'=IF({w}-{g_}<=0.01,"n/a",(({ev})-{CF}!$B$50-{CF}!$B$51+{CF}!$B$52)/{CF}!$B$53)', F_PS, BOLD if i_ == 2 and j == 2 else None)
    if not ctx and not NODCF: put(SE, 'A3', 'DCF value per share: WACC (down) x ' + ('exit EV/EBITDA multiple' if exit_tv else 'terminal growth') + ' (across)', font=BOLD)
    steps = [-0.01, -0.005, 0, 0.005, 0.01]; xsteps = [-2, -1, 0, 1, 2]
    if not ctx and not NODCF: put(SE, 'A4', 'WACC \\ exit multiple' if exit_tv else 'WACC \\ growth', font=BOLD)
    for j, s_ in enumerate(steps if not ctx and not NODCF else []):
        if exit_tv: put(SE, f'{L(2 + j)}4', f'={A["exit"]}+({xsteps[j]})', '0.0"x"', BOLD)
        else: put(SE, f'{L(2 + j)}4', f'={A["g"]}+({s_})', F_PCT, BOLD)
    for i_, s_ in enumerate(steps if not ctx and not NODCF else []):
        rr = 5 + i_; put(SE, f'A{rr}', f'={A["wacc"]}+({s_})', F_PCT, BOLD)
        for j in range(5):
            c = L(2 + j); w, gg = f'$A{rr}', f'{c}$4'
            ev = (f'SUMPRODUCT({rg(31)},{rg(35)},(1+{w})^(-({rg(19)}-{CF}!$B$13)))'
                  + (f'+{gg}*{CF}!${lastc}$32' if exit_tv else f'+{CF}!${lastc}$31*(1+{gg})/({w}-{gg})') + f'/(1+{w})^({CF}!$B$16-{CF}!$B$13)')
            put(SE, f'{c}{rr}', (f'=(({ev})-{CF}!$B$50-{CF}!$B$51+{CF}!$B$52)/{CF}!$B$53' if exit_tv else
                                 f'=IF({w}-{gg}<=0.01,"n/a",(({ev})-{CF}!$B$50-{CF}!$B$51+{CF}!$B$52)/{CF}!$B$53)'), F_PS, BOLD if i_ == 2 and j == 2 else None)
    # 2. Research target (12m): first multiple x its metric
    if A['hm_rows']:
        ir_ = A['hm_rows'][0]; hm0 = hms[0]; lr = 68
        put(SE, 'A11', f'Research target (12m) per share: {hm0["metric"]} multiple (down) x ' + ('stated EPS' if hm0['metric'] == 'P/E' and hm0.get('eps') is not None else ('model EPS, next 12 months (quarter EPS)' if bool(QL) and hm0['metric'] == 'P/E' else 'metric at target date')) + ' (across)', font=BOLD)
        put(SE, 'A12', 'Multiple \\ metric', font=BOLD)
        msteps = [-3, -2, -1, 0, 1, 2, 3] if hm0['metric'] != 'FCF yield' else [-0.015, -0.01, -0.005, 0, 0.005, 0.01, 0.015]
        _td = (CQ or {}).get('row', {}).get('tdef') if QL else None  # 2026-11-30 (T): cash-tax deferral on the base Calc tab (FCF yield leg)
        _fo = (CQ or {}).get('row', {}).get('fother') if QL else None
        TDS_ = '+'.join(f'IF({IN}!H{ir_},IF({IN}!D{ir_}="ltm",{CF}!${L(3 + 4 * N)}${r0},{CF}!$B${r0}),0)' for r0 in (_td, _fo) if r0) or '0'
        ssteps = [0.9, 0.95, 1.0, 1.05, 1.1]
        stated = f'{IN}!F{ir_}' if hm0['metric'] == 'P/E' else f'{IN}!G{ir_}'
        qpe = bool(QL) and hm0['metric'] == 'P/E' and hm0.get('eps') is None  # ONE EPS (2026-11-30): the quarter EPS (Calc column I) is what the multiple applies to
        for j, s_ in enumerate(ssteps):
            put(SE, f'{L(2 + j)}12', f'={CF}!$I${lr}*{s_}' if qpe else (f'={stated}*{s_}' if (hm0['metric'] in ('P/E', 'FCF yield') and (hm0.get('eps') if hm0['metric'] == 'P/E' else hm0.get('fcf_per_share')) is not None) else f'={CF}!$E${lr}*{s_}'),
                F_EPS if qpe or (hm0['metric'] in ('P/E', 'FCF yield') and (hm0.get('eps') or hm0.get('fcf_per_share')) is not None) else F_M, BOLD)
        others = f'(SUMPRODUCT({CF}!$F${a_}:$F${z_},{CF}!$G${a_}:$G${z_})-{CF}!$F${lr}*{CF}!$G${lr})'
        per = lambda ev: f'(({ev})-{CF}!$B$50-{CF}!$B$51+{CF}!$B$52)/{CF}!$B$53'
        for i_, s_ in enumerate(msteps):
            rr = 13 + i_; put(SE, f'A{rr}', f'={IN}!$B${ir_}+({s_})', '0.0"x"' if hm0['metric'] != 'FCF yield' else F_PCT, BOLD)
            for j in range(5):
                c = L(2 + j); m, X = f'$A{rr}', f'{c}$12'
                met = hm0['metric']
                if met in ('EV/EBITDA', 'EV/sales', 'EV/EBIT', 'EV/gross profit', 'EV/FCF'): lv = per(f'{m}*{X}')
                elif met == 'P/E': lv = (f'{m}*{X}' if (hm0.get('eps') is not None or qpe) else f'{m}*({X}-{CF}!$B$54)/{CF}!$B$53') + f'+{CF}!$B$52/{CF}!$B$53'
                else: lv = (f'{X}/{m}' if hm0.get('fcf_per_share') is not None else f'({X}+{TDS_}-IF({IN}!H{ir_},{CF}!$B$54,0))/{m}/{CF}!$B$53') + f'+{CF}!$B$52/{CF}!$B$53'
                put(SE, f'{c}{rr}', f'=({others}+{CF}!$G${lr}*({lv}))/SUM({CF}!$G${a_}:$G${z_})', F_PS, BOLD if i_ == 3 and j == 2 else None)
    # 3. EPS in the second projected year: growth delta x margin delta
    k2 = min(1, N - 1); yl = yrs[k2].get('label', f'Y{k2 + 1}')
    put(SE, 'A22', f'{yl}E diluted EPS: revenue growth change in every year (down) x EBIT margin change (across)', font=BOLD)
    put(SE, 'A23', 'Growth Δ \\ margin Δ', font=BOLD)
    dms = [-0.01, -0.005, 0, 0.005, 0.01]; dgs = [-0.02, -0.01, 0, 0.01, 0.02]
    for j, s_ in enumerate(dms): put(SE, f'{L(2 + j)}23', s_, '+0.0%;-0.0%;0.0%', BOLD)
    for i_, s_ in enumerate(dgs):
        rr = 24 + i_; put(SE, f'A{rr}', s_, '+0.0%;-0.0%;0.0%', BOLD)
        for j in range(5):
            c = L(2 + j); gprod = '*'.join(f'(1+Model!{pcol(t)}{R["drv_revenue_growth"]}+$A{rr})' for t in range(k2 + 1))
            col = pcol(k2)
            ebit_ = f'{A["rev0"]}*{gprod}*(Model!{col}{R["drv_ebit_margin"]}+{c}$23)'
            if sbl:  # segment build: the deltas move every segment's growth and margin, as the engine's scenarios do
                ebit_ = '+'.join(f'{IN}!$B${A["sb_rows"][s]}*' + '*'.join(f'(1+Model!{pcol(t)}{R[f"seg{s}_g"]}+$A{rr})' for t in range(k2 + 1))
                                 + f'*(Model!{col}{R[f"seg{s}_m"]}+{c}$23)' for s in range(len(sbl))) + f'+Model!{col}{R["corp"]}'
            put(SE, f'{c}{rr}', f'=({ebit_}+Model!{col}{R["netint"]})*(1-Model!{col}{R["drv_tax_rate"]})/Model!{col}{R["shares"]}',
                F_EPS, BOLD if i_ == 2 and j == 2 else None)
    put(SE, 'A30', 'Net interest and the share count are held at the base case in table 3.', font=GREY)
    SE.column_dimensions['A'].width = 30
    for c in range(2, 8): SE.column_dimensions[L(c)].width = 13

    # ================= Summary (cover) =================
    fv_sup = sup.get('fair_value'); fv_sup = fv_sup.get('value') if isinstance(fv_sup, dict) else fv_sup
    _drv = bool((ME.extract(sup) or {}).get('drivers'))  # Kilian 2026-11-14: name the model by what it is
    put(S, 'A1', f'{sym} {"driver model" if _drv else "standard model (deprecated line-item set)"} · research run {date}', font=TITLE)
    put(S, 'A2', ('The reconciled driver-led assumption set as a live model; it is the research leg of the page target. ' if _drv else
                  'The reconciled line-item assumption set (deprecated standard model) as a live model. ') +
                 'Edit blue cells on Model (drivers) and Valuation (assumptions).', font=GREY)
    # Kilian 2026-11-23 (Claude Sheets have no GOOGLEFINANCE): the box shows the run price and run date, not a live quote under =NOW()
    box = [('Price at the run', f'={A["spot"]}', F_PS, None),
           ('Price as of (run date)', dt.date.fromisoformat(date), F_D, None),
           ('Model target (12m, deal-weighted)' if DEAL else 'Model target (12-month median)', f'={Q[0.5]}', F_PS, BOLD),
           ('Upside to model target from the run price', '=B6/B4-1', F_PCT, BOLD),
           ('Research target (12m) (no scenario deltas)', f'={FVRT}', F_PS, None),
           ('Mean', f'={MEANREF}', F_PS, None),
           ('10th percentile', f'={Q[0.1]}', F_PS, None), ('25th percentile', f'={Q[0.25]}', F_PS, None),
           ('75th percentile', f'={Q[0.75]}', F_PS, None), ('90th percentile', f'={Q[0.9]}', F_PS, None),
           ('Target date', f'={A["H"]}', F_D, None), ('Price at the run', f'={A["spot"]}', F_PS, None)]
    header(S, 3, ['Price target box', 'Value'])
    for j, (lab, f, fm, ft) in enumerate(box): put(S, f'A{4 + j}', lab); put(S, f'B{4 + j}', f, fm, ft or GREEN if '!' in str(f) else ft)
    r = 4 + len(box)
    extra = [('Blended page target (options 50% + research 50%, not live)', rs.get('target'), F_PS), ('Supervisor research target (12m) (its own methods)', fv_sup, F_PS),
             ('Supervisor confidence', sup.get('confidence'), None)]
    for lab, v, fm in extra:
        if v is not None: put(S, f'A{r}', lab); put(S, f'B{r}', v, fm); r += 1
    r += 1; header(S, r, ['Key estimates', f'FY{hy[-1]}A' if hy else ''] + [f'=Model!{pcol(i)}5' for i in range(min(2, N))]); r += 1
    for lab, key, fm in [('Net sales', 'sales', F_M), ('  % YoY', 'sales_yoy', F_PCT), ('Pretax margin', 'pretax_m', F_PCT), ('Diluted EPS (model)', 'eps', F_EPS),
                         ('  % YoY', 'eps_yoy', F_PCT), ('Free cash flow to firm', 'fcff', F_M)]:
        put(S, f'A{r}', lab, font=ITAL if lab.startswith('  ') else None)
        if hy: put(S, f'B{r}', f'=IF(Model!{hcol(nh - 1)}{R[key]}="","",Model!{hcol(nh - 1)}{R[key]})', fm, GREEN)
        for i in range(min(2, N)): put(S, f'{L(3 + i)}{r}', f'=Model!{pcol(i)}{R[key]}', fm, GREEN)
        r += 1
    for kind in ('guidance', 'consensus'):
        for e in (ref.get(kind) or []):
            if 'eps' not in (e.get('metric') or '').lower(): continue
            col = [i for i, y in enumerate(yrs[:2]) if y.get('label') == e.get('fy')]
            if not col: continue
            v = (e.get('low') + e.get('high')) / 2 if kind == 'guidance' and e.get('low') is not None and e.get('high') is not None else e.get('value')
            put(S, f'A{r}', f'{"Guidance midpoint" if kind == "guidance" else "Consensus"}: EPS ({e.get("basis", "")})', font=Font(color='7030A0' if kind == 'guidance' else 'C55A11'))
            put(S, f'{L(3 + col[0])}{r}', v, F_EPS, Font(color='7030A0' if kind == 'guidance' else 'C55A11')); r += 1
    r += 1; header(S, r, ['Valuation method', 'Value per share', 'Weight']); r += 1
    for k in range(n_legs - (1 if NODCF else 0)):
        put(S, f'A{r}', f'=Valuation!A{4 + k}', font=GREEN); put(S, f'B{r}', f'=Valuation!D{4 + k}', F_PS, GREEN); put(S, f'C{r}', f'=Valuation!E{4 + k}', F_PCT, GREEN); r += 1
    r += 1; header(S, r, ['Case', 'Percentile', 'Value at target date', 'What has to happen']); r += 1
    for j in range(3):
        put(S, f'A{r}', f'=Distribution!A{4 + j}', font=GREEN); put(S, f'B{r}', f'=Distribution!B{4 + j}', F_PCT, GREEN)
        put(S, f'C{r}', f'=Distribution!C{4 + j}', F_PS, GREEN); put(S, f'D{r}', f'=Distribution!D{4 + j}', font=GREEN, wrap=True); r += 1
    r += 1; header(S, r, ['Price at target date', 'Probability above']); r += 1
    for mult in (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.5):
        put(S, f'A{r}', f'=ROUND({A["spot"]}*{mult},0)', F_PS); put(S, f'B{r}', '=' + PkX(f'A{r}'), F_PCT); r += 1
    # checks
    r += 1; header(S, r, ['Model checks', 'Status']); r += 1; c0r = r
    eng_s = (eng.get('sets', {}).get('supervisor') or {})
    checks = [('Downside below base and upside above base', f'=IF(AND(Distribution!C{rS}="",Distribution!C{rS + 1}=""),"ok","FLAG")'),
              ('WACC exceeds terminal growth by 1 point or more', f'=IF({CF}!B55="ok","ok","FLAG")'),
              ('Projection runs a full year past the target date', f'=IF({CF}!B56="ok","ok","FLAG")'),
              ('Method weights add up to more than zero', f'=IF(SUM(Valuation!E4:E{3 + n_legs})>0,"ok","FLAG")'),
              ('Terminal value under 85% of the DCF', f'=IF({CF}!B46<0.85,"ok","note: "&TEXT({CF}!B46,"0%")&" of the DCF is terminal value")')]
    if NODCF: checks = [c for c in checks if 'WACC' not in c[0] and 'DCF' not in c[0]]
    if sbl: checks.append(('Segment base revenues tie to the last reported net sales (within 2%)', f'=IF(ABS({A["sb_sum"]}/{A["rev0"]}-1)<=0.02,"ok","FLAG")'))
    if eng_s.get('median'):
        checks.append(('Matches the engine run at publication (target, research target (12m))',
                       f'=IF(AND(ABS({Q[0.5]}-{eng_s["median"]:.4f})<0.01,ABS({FVRT}-{((eng_s.get("deal") or {}).get("fair_value") or eng_s["base"]["horizon_value"]):.4f})<0.01),"ok","inputs edited since publication")'))
    for lab, f in checks: put(S, f'A{r}', lab); put(S, f'B{r}', f); r += 1
    put(S, f'A{r}', 'All checks', font=BOLD); put(S, f'B{r}', f'=IF(COUNTIF(B{c0r}:B{r - 1},"ok")={len(checks)},"all ok",{len(checks)}-COUNTIF(B{c0r}:B{r - 1},"ok")&" to look at")', font=BOLD)
    S.column_dimensions['A'].width = 58; S.column_dimensions['B'].width = 16; S.column_dimensions['C'].width = 16; S.column_dimensions['D'].width = 70

    # ================= Agents (static) =================
    put(G, 'A1', f'{sym}: each forecaster\'s own assumption set through the same engine (from model_engine.json, not live)', font=TITLE)
    header(G, 3, ['Set', 'Research target (12m)', 'Median', '25th pct', '75th pct', 'WACC', 'Y1 growth', 'Y1 margin', 'Terminal growth', 'DCF weight', 'Years', 'Multiples', 'Supervisor\'s note'])
    review = {x.get('agent'): x for x in ((sup.get('model') or {}).get('set_review') or [])}
    r = 4
    for nm in sorted(eng.get('sets', {}), key=lambda x: (x == 'supervisor', x)):
        s = eng['sets'][nm]; f = f'{rd}/{nm}.json'
        try: smi = ME.resolve_drivers(ME.extract(ME.load(f)))
        except Exception: smi = {}
        y1 = (smi.get('years') or [{}])[0]
        hm = smi.get('horizon_multiples') or ([smi['horizon_multiple']] if smi.get('horizon_multiple') else [])
        vals = [nm.replace('_', ' '), s['base']['horizon_value'], s['median'], s['quantiles']['q25'], s['quantiles']['q75'],
                s['base']['wacc'], y1.get('revenue_growth'), y1.get('ebit_margin'), (smi.get('terminal') or {}).get('growth'),
                ((s['base']['legs'].get('dcf') or {}).get('weight', 0.0) if V2 else (smi.get('dcf_weight', 0.0) if ME.dcf_allowed(sym) else 0.0)), len(smi.get('years') or []), '; '.join(f"{x['metric']} {x['value']} ({x.get('basis', 'ntm')})" for x in hm),
                (review.get(nm) or {}).get('main_issue', '') + (f" [{eng['warnings'][nm]}]" if nm in (eng.get('warnings') or {}) else '')]
        fm = [None, F_PS, F_PS, F_PS, F_PS, F_PCT, F_PCT, F_PCT, F_PCT, F_PCT, None, None, None]
        for c, (v, fmt) in enumerate(zip(vals, fm)): put(G, f'{L(1 + c)}{r}', v, fmt, wrap=c == 12)
        r += 1
    for nm, e in (eng.get('errors') or {}).items():  # Kilian 2026-11-30: "make the sheet agents tabs stop erroring"
        own = agent_own_view(f'{rd}/{nm}.json') if e == 'no model_inputs found' else None
        put(G, f'A{r}', nm.replace('_', ' '))
        if own:
            for c, k in ((2, 'fv'), (3, 'q50'), (4, 'q25'), (5, 'q75')):
                if own.get(k) is not None: put(G, f'{L(c)}{r}', own[k], F_PS)
            put(G, f'M{r}', own['note'], wrap=True)
        else: put(G, f'M{r}', 'engine error: ' + e, wrap=True)
        r += 1
    G.column_dimensions['A'].width = 14; G.column_dimensions['L'].width = 34; G.column_dimensions['M'].width = 70

    # ================= Sources =================
    put(R_, 'A1', f'{sym}: where each input comes from (source numbers point to the list below; F ids to the SEC fact table)', font=TITLE)
    header(R_, 3, ['Input', 'Value', 'Basis', 'Sources', 'SEC fact ids', 'Derivation'])
    r = 4
    for x in mi.get('inputs_detail') or []:
        vals = [x.get('input', ''), str(x.get('value', '')), x.get('basis', ''), ', '.join(str(i) for i in x.get('source_ids') or []),
                ', '.join(str(i) for i in x.get('fact_ids') or []), x.get('derivation', '')]
        for c, v in enumerate(vals): put(R_, f'{L(1 + c)}{r}', v, wrap=c in (0, 5))
        r += 1
    r += 1; header(R_, r, ['#', 'Source', 'Date', 'Link']); r += 1
    for i, s in enumerate(srcs, 1):
        put(R_, f'A{r}', i); put(R_, f'B{r}', s.get('title', ''), wrap=True); put(R_, f'C{r}', s.get('date', ''))
        u = s.get('url', '')
        if u: c = put(R_, f'D{r}', _hl(u)); c.hyperlink = u
        r += 1
    if fx:
        r += 1; header(R_, r, ['Fact id', 'Figure', 'Value', 'Filing']); r += 1
        for x in fx.values():
            put(R_, f'A{r}', x.get('id')); put(R_, f'B{r}', x.get('label')); put(R_, f'C{r}', x.get('value'), '#,##0.00' if isinstance(x.get('value'), (int, float)) else None)
            u = x.get('url') or ''
            if u: c = put(R_, f'D{r}', _hl(u)); c.hyperlink = u
            r += 1
    R_.column_dimensions['A'].width = 34; R_.column_dimensions['B'].width = 50; R_.column_dimensions['D'].width = 40; R_.column_dimensions['F'].width = 70
    if QL: pass  # built before the Calc tabs
    elif e0.get('quarters'):  # quarterly set (model_drivers, 2026-10-29): the quarter build the fiscal years add up from
        Qt = wb.create_sheet('Quarters', index=wb.sheetnames.index('Model') + 1); qr = e0['quarters']; QS = mi.get('quarters') or {}
        put(Qt, 'A1', f'{sym} quarter build (engine values: model_engine.quarter_rows; fiscal years on Model are the sums)', font=TITLE)
        put(Qt, 'A2', 'Actual quarters are as reported (filings / XBRL); forecast quarters come from the drivers below through driver_build.quarters.', font=GREY)
        header(Qt, 4, ['Line item'] + [q_['label'] for q_ in qr])
        for j, q_ in enumerate(qr): put(Qt, f'{L(2 + j)}5', 'actual' if q_['actual'] else 'forecast', font=GREY if q_['actual'] else BLUE)
        put(Qt, 'A5', 'Reported / forecast'); put(Qt, 'A6', 'Quarter end')
        for j, q_ in enumerate(qr): put(Qt, f'{L(2 + j)}6', d(q_['end']), F_D)
        r__ = 7; segn = list((qr[0].get('segments') or {}).keys())
        for nm_ in segn:
            for kk, t in (('revenue', 'revenue'), ('ebit', 'EBIT')):
                put(Qt, f'A{r__}', f'{nm_}: {t}')
                for j, q_ in enumerate(qr): put(Qt, f'{L(2 + j)}{r__}', (q_.get('segments') or {}).get(nm_, {}).get(kk), F_M)
                r__ += 1
        for kk, t, f_ in (('revenue', 'Revenue', F_M), ('ebit', 'EBIT', F_M), (None, 'EBIT margin', F_PCT), ('da', 'D&A', F_M), ('capex', 'Capex', F_M),
                          ('sbc', 'Stock comp', F_M), ('fcff', 'Free cash flow to firm', F_M), ('eps', 'Model EPS (EBIT - interest, model tax and shares)', F_EPS)):
            put(Qt, f'A{r__}', t, font=BOLD if kk in ('revenue', 'ebit', 'eps') else None)
            for j, q_ in enumerate(qr):
                put(Qt, f'{L(2 + j)}{r__}', q_[kk] if kk else (q_['ebit'] / q_['revenue'] if q_['revenue'] else None), f_)
            r__ += 1
        r__ += 1; put(Qt, f'A{r__}', 'Drivers by quarter', font=BOLD); r__ += 1
        lab_all = QS.get('labels') or []; off = 4  # the base year's quarters come first in the set
        for x in raw.get('drivers') or []:
            if not x.get('quarters'): continue
            put(Qt, f'A{r__}', f"{x.get('label', x['id'])} ({x.get('unit', '')}, {x.get('agg', 'mean')})")
            for j, q_ in enumerate(qr):
                k_ = lab_all.index(q_['label']) if q_['label'] in lab_all else j + off
                put(Qt, f'{L(2 + j)}{r__}', x['quarters'][k_], '#,##0.0000' if abs(x['quarters'][k_]) < 10 else F_M, BLUE)
            r__ += 1
        Qt.column_dimensions['A'].width = 50
        for j in range(len(qr)): Qt.column_dimensions[L(2 + j)].width = 12
        Qt.freeze_panes = 'B5'
    for ws in wb.worksheets: ws.sheet_view.showGridLines = False
    out = out or f'{rd}/{"driver_model" if _drv else "std_model"}_{sym}.xlsx'
    wb.save(out); print('wrote', out)
    return out


def _pkey(path, adjs, hms, segs, cus, sop, yrs):
    """The Calc tab key of a driver_build.set / .ntm path (as drv_shift names the line-item shifts), or None."""
    parts = re.findall(r'([^.\[\]]+)(\[[^\]]+\])?', path); k0 = [p_[0] for p_ in parts]
    def pick(lst, sel):
        sel = sel[1:-1]
        if '=' in sel:
            f_, v_ = sel.split('=', 1); hit = [k for k, x in enumerate(lst) if str(x.get(f_)) == v_]
            return hit[0] if len(hit) == 1 else None
        return int(sel)
    if k0 == ['shares', 'annual_change']: return ('shchg',)
    if k0 == ['balance', 'net_debt_horizon']: return ('ndh',)
    if len(parts) == 2 and parts[0][1]:
        lst = {'adjustments': adjs, 'horizon_multiples': hms, 'segments': segs, 'custom': cus, 'years': yrs}.get(parts[0][0])
        if lst is None: return None
        k = pick(lst, parts[0][1])
        if k is None: return None
        f = parts[1][0]
        if parts[0][0] == 'adjustments' and f == 'value': return ('adj', k)
        if parts[0][0] == 'horizon_multiples' and f in ('eps', 'fcf_per_share', 'value'): return ('hm', k, f)
        if parts[0][0] == 'segments' and f in ('ntm_metric', 'multiple'): return ('seg', k, f)
        if parts[0][0] == 'custom' and f == 'value_per_share': return ('cus', k)
        if parts[0][0] == 'years': return ('y', k, f)
        return None
    if k0[:2] == ['sotp', 'parts'] and len(parts) == 3 and parts[1][1]:
        k = pick(sop, parts[1][1]); return ('sp', k, parts[2][0]) if k is not None else None
    return None

def _quarters_live(wb, sym, mi, raw, e0, P, qb, A, R, M, IN, pcol, N, yrs, unit, H_, V, adjs, hms, segs, cus, sop, CQ, case=None):
    """Live Quarters tab (2026-11-09, Kilian "yes fix it"): drivers, constants and named lines are the inputs; every forecast
    quarter's segment revenue / EBIT, revenue, EBIT, D&A, capex, SBC, tax, FCFF and model EPS are formulas over them (the
    driver_build.quarters EXPRs); actual quarters are as reported. driver_build.set / .ntm numbers become formulas over the
    drivers by fiscal year and the cells they set (Valuation / Model) link here.
    case = dict(name, title, calc, moves) (2026-11-09, Kilian "change upside and downside as well ... no discrepancies at all"):
    the downside / upside quarter tab: the same build over the base drivers moved by the case's driver deltas (blue move
    columns at the right; forecast quarters only, as model_drivers._quarter_drivers), reported quarters and constants linked to
    Quarters. Returns {Calc key: cell} for the set / .ntm numbers this case's Calc tab reads."""
    import model_drivers as MD
    RQ = P['R']; nq, na, labs = P['nq'], P['na'], P['labs']; qc = lambda j: L(2 + j)
    QN = case['name'] if case else 'Quarters'; CALC = case['calc'] if case else CQ['base_calc']; CALCq = f"'{CALC}'"
    Qt = wb.create_sheet(QN, index=(max(i_ for i_, n_ in enumerate(wb.sheetnames) if n_.startswith('Quarters')) + 1) if case else wb.sheetnames.index('Model') + 1)
    MC, AC = L(2 + nq), L(3 + nq)  # case: the driver move columns (pct, add)
    if case:
        put(Qt, 'A1', f'{sym} quarter build, {case["title"]}: the Quarters tab\'s build over the drivers moved by this case (blue move columns at the right)', font=TITLE)
        put(Qt, 'A2', f'Forecast quarter = base quarter (Quarters tab) x (1 + move %) + move add (a flow driver takes a quarter of the annual add). Reported quarters and constants link to Quarters. Fiscal years feed {CALC}.', font=GREY)
    else:
        put(Qt, 'A1', f'{sym} quarter build: forecast quarters are formulas over the drivers below (driver_build.quarters); fiscal years on Model are the sums', font=TITLE)
        put(Qt, 'A2', 'Change a blue driver or constant and the quarter, the fiscal year on Model and the targets recalculate. Actual quarters are as reported (filings / XBRL).', font=GREY)
    put(Qt, 'A3', 'Blue = input · black = formula · green = link · base-year columns hold the drivers\' history only (p_ = quarter before, ly_ = same quarter a year before)', font=GREY)
    header(Qt, 4, ['Line item'] + labs + (['Move %', 'Move add (annual units)'] if case else []))
    put(Qt, 'A5', 'Base year / reported / forecast'); put(Qt, 'A6', 'Quarter end'); put(Qt, 'A7', 'Fiscal quarter (q)'); put(Qt, 'A8', 'Model year (fy; 0 = base year)')
    for j in range(nq):
        put(Qt, f'{qc(j)}5', 'base year' if j < 4 else ('actual' if j < na else 'forecast'), font=GREY if j < na else BLUE)
        if case: put(Qt, f'{qc(j)}6', f'=Quarters!{qc(j)}6', F_D, GREEN)
        else: put(Qt, f'{qc(j)}6', d(P['ends'][j]), F_D)
        put(Qt, f'{qc(j)}7', j % 4 + 1); put(Qt, f'{qc(j)}8', j // 4)
    section(Qt, 9, 'Quarter build', 1 + nq)
    for nm in P['qseg']:
        put(Qt, f'A{RQ[("srev", nm)]}', f'{nm}: revenue'); put(Qt, f'A{RQ[("sebit", nm)]}', f'{nm}: EBIT')
    for k, t in (('rev', 'Revenue'), ('corp', 'Corporate / unallocated EBIT'), ('ebit', 'EBIT'), ('ebit_m', 'EBIT margin'), ('da', 'D&A'), ('capex', 'Capex'),
                 ('sbc', 'Stock comp'), ('gp', 'Gross profit'), ('tax', 'Tax rate (quarter)'), ('fcff', 'Free cash flow to firm'),
                 ('int', 'Interest expense ex swap marks (pre-tax, driver_build.quarters.interest)'), ('oth', 'Interest income and other non-operating income (pre-tax, driver_build.quarters.other_income)'),
                 ('pref', 'Preferred dividends (driver_build.quarters.preferred)'),
                 ('fo', 'Other cash items of the company FCF (driver_build.quarters.fcf_other, + = cash; FCF yield leg only; reported quarters = filed FCF less the lines above)'),
                 ('ctax', 'Cash income taxes paid as a share of book tax (driver_build.quarters.cash_tax_share; FCF yield leg only, blank = book tax)' if P.get('ctsh') else 'Cash income taxes paid (driver_build.quarters.cash_tax; FCF yield leg only, blank = book tax)'),
                 ('eps', 'Model EPS ((EBIT - interest + other income) x (1 - tax) - preferred, over shares)' if P['nonop'] else 'Model EPS (EBIT - interest on net debt, model tax and shares)')):
        if k not in RQ: continue
        if case and (k in ('fcff', 'eps') or (k in ('da', 'capex', 'sbc') and k not in P['opt'])):
            put(Qt, f'A{RQ[k]}', f'{t}: on {CALC} (engine quarter rows, row {CQ["row"][k]}+)' if k != 'eps' else f'{t}: base case only (Quarters tab)', font=GREY); continue
        put(Qt, f'A{RQ[k]}', t, font=BOLD if k in ('rev', 'ebit', 'eps') else None)
    nfmt = lambda v: '#,##0.0000' if abs(v) < 10 else F_M
    section(Qt, RQ['h_drv'], 'Drivers by quarter (blue = input; reported values in the actual quarters)' if not case else
            'Drivers by quarter: Quarters tab values moved by this case in the forecast quarters (blue move columns at the right)', 1 + nq)
    for x in P['drv']:
        rr = RQ[('drv', x['id'])]; put(Qt, f'A{rr}', f"{x.get('label', x['id'])} [{x['id']}] ({x.get('unit', '')}, {x.get('agg', 'mean')})")
        if case:
            m = (case['moves'] or {}).get(x['id']) or {}; dv = '/4' if x.get('agg', 'mean') == 'sum' else ''
            put(Qt, f'{MC}{rr}', float(m.get('pct', 0) or 0), F_PCT, BLUE); put(Qt, f'{AC}{rr}', float(m.get('add', 0) or 0), '0.0000', BLUE)
            for j in range(nq):
                gs = float((case['moves'] or {}).get('_guided_scale', 1.0)); gf = '' if j != na or gs == 1 else f'*{gs!r}'  # guided quarter: the engine's share (model_engine.guided_cap)
                put(Qt, f'{qc(j)}{rr}', f'=Quarters!{qc(j)}{rr}' if j < na else f'=Quarters!{qc(j)}{rr}*(1+${MC}{rr}{gf})+${AC}{rr}{dv}{gf}', nfmt(float(x['quarters'][j])), GREEN if j < na else None)
        elif (CQ.get('bb') or {}).get('mode') == 'path' and x['id'] == CQ['shp']['id']:  # 2026-11-24: buyback re-price (Buybacks tab)
            bq = CQ['bb']['rows']; put(Qt, f'A{rr}', f"{x.get('label', x['id'])} [{x['id']}] ({x.get('unit', '')}, {x.get('agg', 'mean')}; forecast quarters = Buybacks tab research path + re-price extra)")
            for j, v in enumerate(x['quarters']):
                if j < na: put(Qt, f'{qc(j)}{rr}', float(v), nfmt(float(v)), BLUE)
                else: put(Qt, f'{qc(j)}{rr}', f"=Buybacks!{qc(j)}{bq['res']}+Buybacks!{qc(j)}{bq['ext']}", nfmt(float(v)), GREEN)
        else:
            for j, v in enumerate(x['quarters']): put(Qt, f'{qc(j)}{rr}', float(v), nfmt(float(v)), BLUE)
    if P['consts']:
        section(Qt, RQ['h_const'], 'Constants by quarter (cited per-quarter inputs, not drivers; scenarios do not move them)', 1 + nq)
        for k, vs in P['consts'].items():
            rr = RQ[('const', k)]; put(Qt, f'A{rr}', f'[{k}] (constant)')
            for j, v in enumerate(vs):
                if case: put(Qt, f'{qc(j)}{rr}', f'=Quarters!{qc(j)}{rr}', nfmt(float(v)), GREEN)
                else: put(Qt, f'{qc(j)}{rr}', float(v), nfmt(float(v)), BLUE)
    # names an EXPR can use, in the order model_drivers._quarter_build adds them: drivers (p_ / ly_), q, fy, constants, lines, segments, rev
    base_ns = {}
    for x in P['drv']:
        rr = RQ[('drv', x['id'])]; base_ns[x['id']] = (rr, 0); base_ns['p_' + x['id']] = (rr, -1); base_ns['ly_' + x['id']] = (rr, -4)
    base_ns['q'] = (7, 0); base_ns['fy'] = (8, 0)
    for k in P['consts']: base_ns[k] = (RQ[('const', k)], 0)
    def fx(expr, ns, j):
        def ref(nm):
            rr, dj = ns[nm]; return f'{qc(j + dj)}{rr}'
        return '=' + xl(expr, ref)
    if P['lines']:
        section(Qt, RQ['h_line'], 'Named quarter lines (driver_build.quarters.lines: history in the actual quarters, formulas after)', 1 + nq)
        for nm, f in P['lines'].items():
            rr = RQ[('line', nm)]; put(Qt, f'A{rr}', f'[{nm}] = {f["expr"]}')
            for j in range(min(na, nq)): put(Qt, f'{qc(j)}{rr}', f'={qc(j)}{RQ[("const", f["history"])]}', F_M, GREEN)
    reported = qb.get('reported') or {}; corp_live = P['qseg'] and 'ebit' not in qb and 'ebit_margin' not in qb
    rev_sum = P['qseg'] and (bool(mi.get('segment_build')) or 'revenue' not in qb)
    for j in range(4, nq):
        c = qc(j); i = j // 4 - 1; pc = pcol(i); lab = labs[j]; ns = dict(base_ns); yc = L(3 + i)
        for nm, f in P['lines'].items():  # lines first (forecast quarters), each sees the lines before it
            rr = RQ[('line', nm)]; ns['p_' + nm] = (rr, -1); ns['ly_' + nm] = (rr, -4)
            if j >= na: put(Qt, f'{c}{rr}', fx(f['expr'], ns, j), F_M)
            ns[nm] = (rr, 0)
        segsum = lambda kind: '+'.join(f'{c}{RQ[(kind, nm)]}' for nm in P['qseg'])
        if j < na:  # reported quarter
            r_ = reported[lab]; sg = r_.get('segments') or {}
            if case:
                for k in [('srev', nm) for nm in P['qseg']] + [('sebit', nm) for nm in P['qseg']] + ['rev', 'ebit'] + list(P['opt']) + (['gp'] if P['gp'] else []):
                    put(Qt, f'{c}{RQ[k]}', f'=Quarters!{c}{RQ[k]}', F_M, GREEN)
            else:
                for nm in P['qseg']:
                    put(Qt, f'{c}{RQ[("srev", nm)]}', float(sg[nm]['revenue']), F_M); put(Qt, f'{c}{RQ[("sebit", nm)]}', float(sg[nm]['ebit']), F_M)
                put(Qt, f'{c}{RQ["rev"]}', float(r_['revenue']), F_M); put(Qt, f'{c}{RQ["ebit"]}', float(r_['ebit']), F_M)
                for k in P['opt']: put(Qt, f'{c}{RQ[k]}', float(r_[k]), F_M)
                if P['gp']: put(Qt, f'{c}{RQ["gp"]}', float(r_['gross_profit']), F_M)
            if 'corp' in RQ: put(Qt, f'{c}{RQ["corp"]}', f'={c}{RQ["ebit"]}-({segsum("sebit")})', F_M)
            if r_.get('tax_rate') is not None: put(Qt, f'{c}{RQ["tax"]}', f'=Quarters!{c}{RQ["tax"]}' if case else float(r_['tax_rate']), F_PCT, GREEN if case else None)
            else: put(Qt, f'{c}{RQ["tax"]}', f"={CALCq}!{yc}25" if case else f'=Model!{pc}{R["drv_tax_rate"]}', F_PCT, GREEN)
        else:
            for nm, f in qb['segments'].items() if P['qseg'] else ():
                rr, re_ = RQ[('srev', nm)], RQ[('sebit', nm)]
                put(Qt, f'{c}{rr}', fx(f['revenue'], ns, j), F_M)
                put(Qt, f'{c}{re_}', fx(f['ebit'], ns, j) if 'ebit' in f else f'={c}{rr}*' + fx(f['ebit_margin'], ns, j)[1:], F_M)
                ns['seg_' + MD._key(nm)] = (rr, 0)
            put(Qt, f'{c}{RQ["rev"]}', ('=' + segsum('srev')) if rev_sum else fx(qb['revenue'], ns, j), F_M, BOLD)
            ns['rev'] = (RQ['rev'], 0)
            if corp_live:
                put(Qt, f'{c}{RQ["corp"]}', fx(qb['corporate_ebit'], ns, j) if 'corporate_ebit' in qb else 0, F_M)
                put(Qt, f'{c}{RQ["ebit"]}', f'={segsum("sebit")}+{c}{RQ["corp"]}', F_M, BOLD)
            else:
                put(Qt, f'{c}{RQ["ebit"]}', fx(qb['ebit'], ns, j) if 'ebit' in qb else f'={c}{RQ["rev"]}*' + fx(qb['ebit_margin'], ns, j)[1:], F_M, BOLD)
                if 'corp' in RQ: put(Qt, f'{c}{RQ["corp"]}', f'={c}{RQ["ebit"]}-({segsum("sebit")})', F_M)
            for k in P['opt']: put(Qt, f'{c}{RQ[k]}', fx(qb[k], ns, j), F_M)
            if P['gp']: put(Qt, f'{c}{RQ["gp"]}', fx(qb['gross_profit'], ns, j), F_M)
            put(Qt, f'{c}{RQ["tax"]}', fx(qb['tax_rate'], ns, j) if 'tax_rate' in qb else (f"={CALCq}!{yc}25" if case else f'=Model!{pc}{R["drv_tax_rate"]}'), F_PCT, None if 'tax_rate' in qb else GREEN)
        put(Qt, f'{c}{RQ["ebit_m"]}', f'=IF({c}{RQ["rev"]}=0,"",{c}{RQ["ebit"]}/{c}{RQ["rev"]})', F_PCT, ITAL)
        if case and P['nonop']:  # 2026-11-23: the case's own non-operating lines (its drivers move them, as in the engine's case quarter rows)
            for k_, src_ in (('int', 'interest'), ('oth', 'other_income'), ('pref', 'preferred')):
                if j < na: put(Qt, f'{c}{RQ[k_]}', f'=Quarters!{c}{RQ[k_]}', F_M, GREEN)
                elif src_ in qb: put(Qt, f'{c}{RQ[k_]}', fx(qb[src_], ns, j), F_M)
                else: put(Qt, f'{c}{RQ[k_]}', 0, F_M)
        if case and P['fo']: put(Qt, f'{c}{RQ["fo"]}', f'=Quarters!{c}{RQ["fo"]}', F_M, GREEN)  # cited constants: scenarios do not move them
        if case and P['ctax']: put(Qt, f'{c}{RQ["ctax"]}', f'=IF(Quarters!{c}{RQ["ctax"]}="","",Quarters!{c}{RQ["ctax"]})', F_PCT if P.get('ctsh') else F_M, GREEN)  # cited, scenarios do not move it
        if case: continue
        for k in ('da', 'capex', 'sbc'):  # not built by quarter: the fiscal year's figure by the quarter's revenue share (model_engine.quarter_rows)
            if k not in P['opt']: put(Qt, f'{c}{RQ[k]}', f'=Model!{pc}{R[k]}*{c}{RQ["rev"]}/Model!{pc}{R["sales"]}', F_M, GREEN)
        t_ = f'{c}{RQ["tax"]}'
        wc_ = f'Model!{pc}{R["dnwc"]}*{c}{RQ["rev"]}/Model!{pc}{R["sales"]}'; yq_ = range(4 * (j // 4), 4 * (j // 4) + 4); done_ = [k_ for k_ in yq_ if k_ < na]; sn_ = qb.get('nwc_season')  # source: standard (four quarters a year)
        used_ = [(reported.get(labs[k_]) or {}).get('nwc_change') for k_ in done_]  # model_engine.quarter_rows nwc
        if done_ and len(done_) < 4 and None not in used_:  # source: standard (four quarters a year)
            wc_ = repr(float(used_[done_.index(j)])) if j in done_ else f'(Model!{pc}{R["dnwc"]}-({"+".join(repr(float(u_)) for u_ in used_)}))*{c}{RQ["rev"]}/(' + '+'.join(f'{qc(k_)}{RQ["rev"]}' for k_ in yq_ if k_ >= na) + ')'
        elif sn_ and not done_: wc_ += f'+{float(sn_[j % 4])!r}*Model!{pc}{R["sales"]}'  # source: standard (four quarters a year)
        put(Qt, f'{c}{RQ["fcff"]}', f'={c}{RQ["ebit"]}*(1-{t_})+{c}{RQ["da"]}-{c}{RQ["capex"]}-({wc_})'
                                     f'-IF(AND({A["ebit_basis"]}="adjusted",{A["sbc_t"]}="cost"),{c}{RQ["sbc"]}*(1-{t_}),0)', F_M)
        if P['nonop']:  # 2026-11-20 (VST): the quarter's own interest / preferred lines (filed in reported quarters)
            for k_, src_ in (('int', 'interest'), ('oth', 'other_income'), ('pref', 'preferred')):
                if j < na: v_ = reported[lab].get(src_); put(Qt, f'{c}{RQ[k_]}', float(v_) if v_ is not None else None, F_M)
                elif src_ in qb: put(Qt, f'{c}{RQ[k_]}', fx(qb[src_], ns, j), F_M)
                else: put(Qt, f'{c}{RQ[k_]}', 0, F_M)
        if P['ctax']:  # 2026-11-30 (T): cash taxes paid (reported quarters: reported[LABEL].cash_tax when filed; forecast: {LABEL: $M} or EXPR); blank = no line
            ck_ = 'cash_tax_share' if P.get('ctsh') else 'cash_tax'; ct_ = qb[ck_]; fm_ = F_PCT if P.get('ctsh') else F_M  # NVDA 2026-11-30: share of book tax
            if j < na: v_ = reported[lab].get(ck_); put(Qt, f'{c}{RQ["ctax"]}', float(v_) if v_ is not None else None, fm_)
            elif isinstance(ct_, dict): put(Qt, f'{c}{RQ["ctax"]}', float(ct_[lab]) if lab in ct_ else None, fm_, BLUE)
            else: put(Qt, f'{c}{RQ["ctax"]}', fx(ct_, ns, j), fm_)
        if P['fo']:  # 2026-11-30 (T): reported quarters carry the filed remainder; forecast quarters the EXPR over cited constants
            if j < na: v_ = (reported.get(lab) or {}).get('fcf_other'); put(Qt, f'{c}{RQ["fo"]}', float(v_) if v_ is not None else None, F_M)
            else: put(Qt, f'{c}{RQ["fo"]}', fx(qb['fcf_other'], ns, j), F_M)
        sh_f = f'({A["sh0"]}*(1+{A["shchg"]})^MAX(({c}6-{A["sh_asof"]})/365.25,0))'
        if j < na and reported[lab].get('eps') is not None: put(Qt, f'{c}{RQ["eps"]}', float(reported[lab]['eps']), F_EPS)
        elif j >= 4: put(Qt, f'{c}{RQ["eps"]}', f"={CALCq}!{L(j - 1)}{CQ['row']['eps']}", F_EPS, GREEN)  # ONE EPS (2026-11-30): the engine quarter EPS on the Calc tab
        elif P['nonop']: put(Qt, f'{c}{RQ["eps"]}', f'=(({c}{RQ["ebit"]}-{c}{RQ["int"]}+{c}{RQ["oth"]})*(1-{t_})-{c}{RQ["pref"]})/{sh_f}', F_EPS)
        else: put(Qt, f'{c}{RQ["eps"]}', f'=({c}{RQ["ebit"]}-{A["ir"]}*{A["nd"]}/4)*(1-{t_})/{sh_f}', F_EPS)
    # wmean weights that are EXPRs of drivers / constants (model_drivers._quarter_drivers: constants, then the drivers)
    ids = {x['id'] for x in P['drv']}
    if P['wx']:
        section(Qt, RQ['h_w'], 'Weights for the fiscal-year driver figures (agg wmean:EXPR)', 1 + nq)
        wns = {k: (RQ[('const', k)], 0) for k in P['consts']}; wns.update({x['id']: (RQ[('drv', x['id'])], 0) for x in P['drv']})
        for x in P['wx']:
            rr = RQ[('w', x['id'])]; put(Qt, f'A{rr}', f"weight for {x['id']}: {x['agg'][6:]}")
            for j in range(nq): put(Qt, f'{qc(j)}{rr}', fx(x['agg'][6:], wns, j), '#,##0.0000')
    section(Qt, RQ['h_yr'], 'Drivers by fiscal year (aggregates of the quarters: sum / end / mean / weighted mean): what driver_build.set and .ntm read', 1 + nq)
    header(Qt, RQ['yr_head'], ['Driver', 'Base year'] + [y.get('label', f'Y{i + 1}') for i, y in enumerate(yrs)])
    for x in P['drv']:
        rr = RQ[('yr', x['id'])]; vr = RQ[('drv', x['id'])]; how = x.get('agg', 'mean'); put(Qt, f'A{rr}', f"[{x['id']}] ({how})")
        for i in range(N + 1):
            rg = f'{qc(4 * i)}{vr}:{qc(4 * i + 3)}{vr}'
            if how == 'sum': f = f'=SUM({rg})'
            elif how == 'end': f = f'={qc(4 * i + 3)}{vr}'
            elif how.startswith('wmean:'):
                wr = RQ[('drv', how[6:])] if how[6:] in ids else RQ[('w', x['id'])]; wg = f'{qc(4 * i)}{wr}:{qc(4 * i + 3)}{wr}'
                f = f'=IF(ABS(SUM({wg}))>1E-12,SUMPRODUCT({rg},{wg})/SUM({wg}),AVERAGE({rg}))'
            else: f = f'=AVERAGE({rg})'
            put(Qt, f'{L(2 + i)}{rr}', f, '#,##0.0000')
    # driver_build.set / .ntm: formulas over the fiscal-year drivers; the cell each sets links here
    b = mi.get('driver_build') or {}
    SM = {f"segmult_{MD._key(re.split(r'\\W', g['name'].strip(), maxsplit=1)[0])}": j for j, g in enumerate(segs) if 'multiple' in g}
    def flat_ref(nm):
        if nm in SM and nm in MD.seg_mults(dict(segments=segs)): return f"'{V.title}'!$D${A['seg_rows'][SM[nm]]}"  # a segment multiple (model_drivers.seg_mults)
        m = re.fullmatch(r'(.+)_(base|y(\d+))', nm)
        if not m or m.group(1) not in ids: raise KeyError(nm)
        return f'${L(2 + (int(m.group(3)) if m.group(3) else 0))}${RQ[("yr", m.group(1))]}'
    flat = MD.seg_mults(dict(segments=segs))
    for x in mi.get('drivers') or []:
        flat[f"{x['id']}_base"] = x['base']
        for i, v in enumerate(x.get('years') or []): flat[f"{x['id']}_y{i + 1}"] = v
    def tcell(path):
        parts = re.findall(r'([^.\[\]]+)(\[[^\]]+\])?', path)
        def pick(lst, sel):
            sel = sel[1:-1]
            if '=' in sel:
                f_, v_ = sel.split('=', 1); hit = [k for k, x in enumerate(lst) if str(x.get(f_)) == v_]
                return hit[0] if len(hit) == 1 else None
            return int(sel)
        ab = lambda ref: (wb[ref.split('!')[0].strip("'")], ref.split('!')[1].replace('$', ''))
        k0 = [p_[0] for p_ in parts]
        if k0 == ['shares', 'annual_change']: return ab(A['shchg'])
        if k0 == ['balance', 'net_debt_horizon']: return ab(A['ndh'])
        if len(parts) == 2 and parts[0][1]:
            col = {('adjustments', 'value'): ('B', A['adj_rows'], adjs), ('horizon_multiples', 'eps'): ('F', A['hm_rows'], hms),
                   ('horizon_multiples', 'fcf_per_share'): ('G', A['hm_rows'], hms), ('horizon_multiples', 'value'): ('B', A['hm_rows'], hms),
                   ('segments', 'ntm_metric'): ('B', A['seg_rows'], segs), ('segments', 'multiple'): ('D', A['seg_rows'], segs),
                   ('custom', 'value_per_share'): ('B', A['cus_rows'], cus)}.get((parts[0][0], parts[1][0]))
            if col:
                k = pick(col[2], parts[0][1]); return (V, f'{col[0]}{col[1][k]}') if k is not None else None
            if parts[0][0] == 'years' and parts[1][0] in {k for k, _, _ in DRIVERS + [GP_DRV]} and ('drv_' + parts[1][0]) in R:
                k = pick(yrs, parts[0][1]); return (M, f'{pcol(k)}{R["drv_" + parts[1][0]]}') if k is not None else None
        if k0[:2] == ['sotp', 'parts'] and len(parts) == 3 and parts[1][1]:
            col = {'metric_value': 'D', 'multiple': 'E', 'value': 'G'}.get(parts[2][0]); k = pick(sop, parts[1][1])
            return (V, f'{col}{A["sp_rows"][k]}') if col and k is not None else None
        return None
    r = P['r_next']; done = []; OVR = {}
    def link(path, val, row):
        if case:  # the case's Calc tab reads this cell in place of the base cell
            k = _pkey(path, adjs, hms, segs, cus, sop, yrs)
            if k is None or tcell(path) is None: print(f'WARNING {sym} {case["title"]}: driver_build path {path} has no Calc key; the case keeps the engine shift')
            else: OVR[k] = f"'{QN}'!$B${row}"
            return
        tc = tcell(path)
        if tc is None: print(f'NOTE {sym}: driver_build path {path} has no Sheet cell to link; left as a value'); return
        ws, co = tc; cur = ws[co].value
        if not isinstance(cur, (int, float)) or not same.float_eq(cur, val):
            print(f'WARNING {sym}: {path}: Sheet cell {ws.title}!{co} = {cur!r} but the drivers give {val}; left unlinked'); return
        put(ws, co, f"=Quarters!$B${row}", ws[co].number_format, GREEN); done.append(f'{path} -> {ws.title}!{co}')
    sets, ntms = b.get('set') or {}, b.get('ntm') or {}
    if sets or ntms:
        section(Qt, r, 'driver_build.set / .ntm: numbers the drivers set elsewhere in the model (' + (f'{CALC} reads them' if case else 'the cell named links here') + ')', 1 + nq); r += 1
    for path, ex in sets.items():
        try: f = '=' + xl(ex, flat_ref)
        except (KeyError, ValueError) as e: print(f'NOTE {sym}: set {path}: {e}; left as a value'); continue
        put(Qt, f'A{r}', f'set {path}'); put(Qt, f'B{r}', f, '#,##0.0000'); link(path, MD._ev(ex, flat, f'set {path}'), r); r += 1
    if ntms:
        import copy as _cp; mi_r = ME.resolve_drivers(_cp.deepcopy(raw))
    for path, spec in ntms.items():
        ys = spec.get('years') if isinstance(spec, dict) else spec; key = (spec.get('weight') if isinstance(spec, dict) else None) or 'time'
        W = _ntm_weights(mi_r, H_, key); wr = CQ['ntmw'].get(path)
        if W is None or wr is None: print(f'NOTE {sym}: ntm {path}: no quarter rows; left as a value'); continue
        try: terms = [None if ex is None else '=' + xl(ex, flat_ref) for ex in ys]
        except (KeyError, ValueError) as e: print(f'NOTE {sym}: ntm {path}: {e}; left as a value'); continue
        put(Qt, f'A{r}', f'ntm {path} (next 12 months at the target date = weights x year terms)')
        put(Qt, f'A{r + 1}', f'  weight of each fiscal year in the window ({key}; model_engine.ntm_set; from the quarter rows on {CALC}, row {wr})')
        put(Qt, f'A{r + 2}', '  (columns C.. = the fiscal years as in the block above; a year with weight 1E-6 or less is left out, as the engine does)', font=GREY)
        val = 0.0
        for i in range(N):
            t = terms[i] if i < len(terms) else None
            if t: put(Qt, f'{L(3 + i)}{r}', t, '#,##0.0000'); val += W[i] * MD._ev(ys[i], flat, f'ntm {path}')
            put(Qt, f'{L(3 + i)}{r + 1}', f"={CALCq}!{L(3 + i)}{wr}", '0.000000', GREEN)
        put(Qt, f'B{r}', f'=SUMPRODUCT((C{r + 1}:{L(2 + N)}{r + 1}>0.000001)*C{r + 1}:{L(2 + N)}{r + 1},C{r}:{L(2 + N)}{r})', '#,##0.0000', BOLD)
        link(path, val, r); r += 3
    if done: print(f'{sym}: linked {len(done)} driver_build path(s): ' + '; '.join(done))
    Qt.column_dimensions['A'].width = 52
    for j in range(nq + (2 if case else 0)): Qt.column_dimensions[L(2 + j)].width = 12
    Qt.freeze_panes = 'B5'
    return OVR


def xlsx_path(rd, sym):
    """The round's model workbook: driver_model_SYM.xlsx (since 2026-11-14), else std_model_SYM.xlsx (older builds, line-item sets)."""
    for p in (f'{rd}/driver_model_{sym}.xlsx', f'{rd}/std_model_{sym}.xlsx'):
        if os.path.exists(p): return p
    return f'{rd}/driver_model_{sym}.xlsx'

# RULES 54: the Sheet ties to the engine exactly; the only gap allowed is two arithmetic engines' operation order (same.float_eq, 64 ulp)

def fcff_terms(q): return [q[k] for k in ('nopat', 'da', 'capex', 'dnwc', 'sbc') if isinstance(q.get(k), (int, float))]  # what the quarter's free cash flow is summed from


def verify(date, sym, path=None):
    """Recalculate the workbook in LibreOffice and compare with model_engine.json."""
    rd = f'{HERE}/runs/{date}/{sym}'; path = path or xlsx_path(rd, sym)
    eng = json.load(open(f'{rd}/model_engine.json'))['sets']['supervisor']
    tmp = tempfile.mkdtemp(); shutil.copy(path, tmp); fn = os.path.join(tmp, os.path.basename(path))
    env = dict(os.environ, HOME=tmp)
    subprocess.run(['soffice', '--headless', '--norestore', '--convert-to', 'xlsx', '--outdir', tmp + '/out', fn], env=env,
                   capture_output=True, timeout=300)
    wb = openpyxl.load_workbook(tmp + '/out/' + os.path.basename(path), data_only=True); S = wb['Summary']
    got = {S.cell(r, 1).value: S.cell(r, 2).value for r in range(3, 26)}
    mt = next((k for k in got if isinstance(k, str) and k.startswith('Model target (12')), 'Model target (12-month median)')  # 2026-11-13: deal-weighted label
    pairs = [(mt, eng['median']), ('Research target (12m) (no scenario deltas)', (eng.get('deal') or {}).get('fair_value') or eng['base']['horizon_value']),
             ('25th percentile', eng['quantiles']['q25']), ('75th percentile', eng['quantiles']['q75'])]
    if eng.get('deal'):  # 2026-11-16: a deal mixture ties on its tails and mean too
        pairs += [('10th percentile', eng['quantiles']['q10']), ('90th percentile', eng['quantiles']['q90']), ('Mean', eng['mean'])]
    ok = True
    for k, want in pairs:
        g = got.get(k)  # 2026-11-09 (Kilian "there shouldn't be discrepancies at all"); RULES 54: the engine figure as the Sheet stores it, ==
        bad = not isinstance(g, (int, float)) or not same.float_eq(want, g)
        ok &= not bad; print(f'{k}: sheet {g} vs engine {want:.6f}' + (f' (diff {g - want:.2e})' if isinstance(g, (int, float)) else '') + ('  MISMATCH' if bad else ''))
    Dw = wb['Distribution']; dcase = {Dw.cell(r, 1).value: Dw.cell(r, 3).value for r in (4, 6)}
    if (eng.get('deal') or {}).get('p_mkt') is not None:  # 2026-11-16 odds rule: the Sheet's p_mkt ties to the engine's
        g = next((Dw.cell(r, 2).value for r in range(1, Dw.max_row + 1) if Dw.cell(r, 1).value == 'Market-implied p (p_mkt)'), None); want = eng['deal']['p_mkt']
        bad = not isinstance(g, (int, float)) or not same.float_eq(want, g); ok &= not bad
        print(f'deal p_mkt: sheet {g} vs engine {want:.6f}' + ('  MISMATCH' if bad else ''))
    for k, s in (eng.get('scenarios') or {}).items():  # 2026-11-09: the downside / upside cases must tie too (they set the spread)
        g = dcase.get(k); want = s['value']
        if k in dcase and isinstance(g, (int, float)):
            bad = not same.float_eq(want, g); ok &= not bad
            print(f'scenario {k}: sheet {g:.6f} vs engine {want:.6f} (diff {g - want:.2e})' + ('  MISMATCH' if bad else ''))
        else: print(f'scenario {k}: engine {want:.4f}')
    errs = [f'{w.title}!{c.coordinate}={c.value}' for w in wb for row in w.iter_rows() for c in row
            if isinstance(c.value, str) and c.value.startswith(('#VALUE', '#NAME', '#REF', '#DIV', '#N/A', 'Err:', '#NUM'))]
    if errs: ok = False; print('ERROR CELLS', len(errs), errs[:30])
    eq = (json.load(open(f'{rd}/model_engine.json'))['sets']['supervisor']['base'].get('quarters') or [])
    if 'Quarters' in wb.sheetnames and eq:  # 2026-11-09: the live quarter build must tie to the engine's quarter rows
        Qw = wb['Quarters']; col = {Qw.cell(4, c).value: c for c in range(2, Qw.max_column + 1)}
        rowf = {Qw.cell(r, 1).value: r for r in range(9, Qw.max_row + 1) if isinstance(Qw.cell(r, 1).value, str)}
        keys = [('Revenue', 'revenue'), ('EBIT', 'ebit'), ('D&A', 'da'), ('Capex', 'capex'), ('Stock comp', 'sbc'), ('Free cash flow to firm', 'fcff'),
                ('Tax rate (quarter)', 'tax'), ('Model EPS (EBIT - interest, model tax and shares)', 'eps'), ('Model EPS ((EBIT - interest + other income) x (1 - tax) - preferred, over shares)', 'eps'),
                ('Model EPS (EBIT - interest on net debt, model tax and shares)', 'eps'), ('Gross profit', 'gross_profit')]  # 2026-11-30: every live EPS label ties (the non-op label was never checked)
        bad, n_ = [], 0
        for q in eq:
            c = col.get(q['label'])
            if c is None: bad.append(f"{q['label']}: no column"); continue
            want = [(t, q.get(k)) for t, k in keys] + [(f'{nm}: {t}', v_[k]) for nm, v_ in (q.get('segments') or {}).items() for t, k in (('revenue', 'revenue'), ('EBIT', 'ebit'))]
            for t, w in want:
                if w is None or t not in rowf: continue
                g = Qw.cell(rowf[t], c).value; n_ += 1
                if not isinstance(g, (int, float)) or not same.float_eq(w, g, fcff_terms(q) if t == 'Free cash flow to firm' else ()): bad.append(f"{q['label']} {t}: sheet {g} vs engine {w}")  # 2026-12-16: segment rows are unrounded in the engine too (they feed the P/E ex_segments leg), so every row is same.float_eq
        print(f'Quarters vs engine quarter rows: {n_} cells, {len(bad)} off' + (f': {bad[:12]}' if bad else ''))
        if bad: ok = False
    print('VERIFY', 'OK' if ok else 'FAILED'); return ok

if __name__ == '__main__':
    import cli_words; cli_words.only('verify D SYM [PATH]', 'D SYM [PATH]')
    a = sys.argv[1:]
    if a and a[0] == 'verify': sys.exit(0 if verify(a[1], a[2].upper(), a[3] if len(a) > 3 else None) else 1)
    elif len(a) >= 2: build(a[0], a[1].upper(), a[2] if len(a) > 2 else None)
    else: print(__doc__); sys.exit(1)

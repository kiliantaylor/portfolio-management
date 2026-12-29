"""Pre-gate diff explanations are verified BEFORE a gate round starts (Kilian 2026-11-30: "does this ensure no real stale
figures make it to the gate").

pregate_diff.py lets a stale hit be explained instead of fixed. Explanations were used to wave real stale figures through (NVDA
2026-11-27: 106 explained, real ones among them, found only inside counted rounds). From 2026-11-30 they went to an independent
checker, but inside the round, so a wrong one still cost a round. Here the check runs first and costs none:

  name_update.py gate  ->  refuse(U, s): every explanation not yet verified is written to gate/brief_explain_pre_N.md and the gate
                           is REFUSED (no round is counted). An independent checker agent (never the agent that wrote the
                           explanations) follows each brief and writes gate/explain_pre_N.json. The next `gate` call applies it:
                           ok              -> the explanation is marked checked and is not sent to a checker again
                           stale_explained -> the explanation is deleted; the hit is open again and must be FIXED (pregate-diff refuses)
RULES 56 (Kilian 2026-12-14, "each fix also takes too much usage"): no separate checker agents any more. Unverified explanations
go into the gate round's main text part (run_digest.py), which writes the ok / stale_explained rows; refuse() still applies a
leftover gate/explain_pre_N.json and refuses on a rejected one. brief() is kept for status / old round folders only.
There is no bypass and no explain route for a rejected hit: re-explaining it sends it to the checker again.
CLI: python3 explain_pre.py status U SYM
"""
import hashlib, json, os, sys, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
OK, BAD = 'ok', 'stale_explained'
import re
RES_RE = re.compile(r'explain_pre(_\d+)?\.json$'); BRIEF_RE = re.compile(r'brief_explain_pre_\d+\.md$')


def _gd(U, s): return os.path.join(RUNS, U, s, 'gate')
def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d
def _sha(e): return hashlib.sha1(f"{e['id']}|{e['figure']}|{e['path']}|{e['why']}".encode()).hexdigest()[:12]
def _now(): return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def pending(U, s):
    """Explained stale hits of the current set with no independent `ok` yet."""
    import gate_text_split as GTS
    pd = _j(os.path.join(_gd(U, s), 'pregate_diff.json'), {}) or {}
    ex = pd.get('explained') or {}
    return [e for e in GTS.explanations(os.path.join(RUNS, U, s), None, all_=True) if (ex.get(e['id'], {}).get('checked') or {}).get('sha') != _sha(e)
            or (ex.get(e['id'], {}).get('checked') or {}).get('result') != OK]


def apply(U, s):
    """Read the checker's gate/explain_pre.json (results: [{id, result, note}]) against what was asked; mark or delete explanations.
    Returns (ok ids, rejected ids). The result file is consumed into gate/explain_pre_log.json."""
    gd = _gd(U, s); ap, pp = (os.path.join(gd, f) for f in ('explain_pre_asked.json', 'pregate_diff.json'))
    rps = [os.path.join(gd, f) for f in sorted(os.listdir(gd)) if RES_RE.match(f)] if os.path.isdir(gd) else []
    asked, pd = _j(ap, {}) or {}, _j(pp)
    if not rps or pd is None: return [], []
    by = {}
    for rp in rps:
        res = _j(rp, {}) or {}
        by.update({str(r.get('id')): r for r in (res.get('results') if isinstance(res, dict) else res) or [] if isinstance(r, dict)})
    ex = pd.get('explained') or {}; okd, bad = [], []
    for e in pending(U, s):
        r = by.get(e['id'])
        if not r or asked.get(e['id']) != _sha(e): continue  # not answered, or the explanation changed since the brief: asked again
        if r.get('result') == OK and e['id'] in ex: ex[e['id']]['checked'] = dict(result=OK, sha=_sha(e), utc=_now(), note=str(r.get('note') or '')[:300]); okd.append(e['id'])
        else:
            ex.pop(e['id'], None); bad.append(e['id'])
            for h in pd.get('stale') or []:
                if h.get('id') == e['id']: h['explained'] = None; h['explain_rejected'] = dict(utc=_now(), why=e['why'], note=str(r.get('note') or '')[:300])
    pd['explained'] = ex; json.dump(pd, open(pp, 'w'), indent=1)
    lp = os.path.join(gd, 'explain_pre_log.json'); log = _j(lp, []) or []
    log.append(dict(utc=_now(), ok=okd, rejected=[dict(id=i, note=str(by[i].get('note') or '')[:300]) for i in bad])); json.dump(log, open(lp, 'w'), indent=1)
    for rp in rps: os.remove(rp)
    return okd, bad


def brief(U, s, P):
    """One brief per part of at most gate_text_split.EXPLAIN_PER_PART explanations (checkers run in parallel). Returns the brief names."""
    import gate_text_split as GTS, project_rules
    gd = _gd(U, s); rd = os.path.join(RUNS, U, s); names = []
    for f in os.listdir(gd):
        if BRIEF_RE.match(f): os.remove(os.path.join(gd, f))
    k = GTS.EXPLAIN_PER_PART
    for n, i in enumerate(range(0, len(P), k), 1):
        Q = P[i:i + k]
        t = (f"INDEPENDENT CHECK before a gate round: {s} update {U}. You must not be the agent that wrote these explanations. Do " + GTS.EXPLAIN_DO
             + f"\n\nSet: {rd}/supervisor.json. Diff: {gd}/pregate_diff.json.\n\nExplanations to verify ({len(Q)}):\n"
             + '\n'.join(f"- [{e['id']}] {e['figure']} at {e['path']} (equals old value of {e['old_of']}): \"...{e['snippet']}...\" EXPLANATION: {e['why']}" for e in Q)
             + f"\n\nWrite {gd}/explain_pre_{n}.json: {{\"results\": [{{\"id\": \"<id>\", \"result\": \"ok\" | \"stale_explained\", \"note\": \"what the text / source shows\"}}, ...]}} "
               "with one entry per id above. Change nothing else: do not edit supervisor.json or pregate_diff.json, and do not fix the figure.\n\n"
             + project_rules.text(short=True))
        open(os.path.join(gd, f'brief_explain_pre_{n}.md'), 'w').write(t); names.append(f'brief_explain_pre_{n}.md')
    json.dump({e['id']: _sha(e) for e in P}, open(os.path.join(gd, 'explain_pre_asked.json'), 'w'), indent=1)
    return names


def refuse(U, s):
    """Called by name_update.py gate before a round is counted."""
    if not os.path.exists(os.path.join(_gd(U, s), 'pregate_diff.json')): return
    okd, bad = apply(U, s)
    if okd or bad: print(f'explain-pre: independent checker confirmed {len(okd)} explanation(s), rejected {len(bad)}')
    if bad:
        sys.exit(f'REFUSED (explain-pre, the gate-round cap (gate_rounds.py) l): {s} {U}: the independent checker rejected {len(bad)} explanation(s) ({", ".join(bad[:12])}): '
                 f'each is a real stale figure. FIX the text (notes in runs/{U}/{s}/gate/explain_pre_log.json), then run gate again. No round was counted.')
    P = pending(U, s)
    if P:  # RULES 56 (Kilian 2026-12-14): no separate checker agents; the round's main text part verifies them (run_digest.py)
        print(f'explain-pre: {len(P)} explanation(s) not yet verified go to the gate round\'s main text part (RULES 56); no separate checker.')


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'status':
        P = pending(sys.argv[2], sys.argv[3]); print(f'{len(P)} explanation(s) not yet verified'); [print(' ', e['id'], e['figure'], e['path'][:80]) for e in P]
    else: sys.exit(__doc__)

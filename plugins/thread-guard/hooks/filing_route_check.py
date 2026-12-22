#!/usr/bin/env python3
"""PreToolUse hook (RULES 42): send every "did SYM file FORM" lookup to valuation/edgar_filings.py before any other fetch
(Kilian 2026-12-07: fix it "so it never makes the mistake in the first place", "cause i don't want to burn extra tokens").

Refused with a one-line redirect, before the fetch runs:
  - WebFetch, browser navigate / browser_batch, Agent / Task prompts, and Bash fetches (curl, wget, urllib, requests, httpx,
    playwright, chromium) of an SEC filing LIST: sec.gov/cgi-bin/browse-edgar or srch-edgar, sec.gov/edgar/browse or
    /edgar/search, efts.sec.gov, data.sec.gov/submissions, Archives/edgar/{daily,full}-index, a company's
    Archives/edgar/data/CIK/ folder listing, or a Wayback copy of any of those.
  - Write / Edit of a code file (.py .sh .js .mjs .ts) that puts one of those URLs in a scratch script.
  - WebSearch, Agent or Task asking whether a company filed a form ("did X file an 8-K", "whether ... filed", "filing history").
Allowed: edgar_filings.py itself (running, testing or editing it), single filing documents (Archives/edgar/data/CIK/ACC/...;
update_speed_check.py handles those), XBRL facts (data.sec.gov/api/xbrl), and this plugin's own files.
Prints nothing for any other call; fails open on any error.
Tests: python3 plugins/thread-guard/hooks/test_filing_route_check.py
"""
import json, re, sys
import shell_writes

LIST_URL = re.compile(
    r'(?:www\.)?sec\.gov/cgi-bin/(?:browse-edgar|srch-edgar)'
    r'|(?:www\.)?sec\.gov/edgar/(?:browse|search)\b'
    r'|efts\.sec\.gov'
    r'|data\.sec\.gov/submissions'
    r'|sec\.gov/Archives/edgar/(?:daily-index|full-index)'
    r'|sec\.gov/Archives/edgar/data/\d+/?(?:index\.json|index\.xml)?(?=$|[\s"\'<>?#)\]])', re.I)
FETCHY = re.compile(r'\b(?:curl|wget|urlopen|urllib|requests|httpx|aiohttp|playwright|chromium|lynx|w3m)\b')
ASK = re.compile(
    r'\b(?:whether|did|has|have|if)\b[^.?\n]{0,80}\bfiled?\b[^.?\n]{0,60}(?:\b8-?K\b|\b10-?[QK]\b|\bNT\b|\b20-?F\b|\b6-?K\b|'
    r'\bS-[13]\b|\bForm\s+\w+|\bSC\s*13|\bDEF\s*14A\b|\bitem\s+\d\.\d\d)'
    r'|(?:\b8-?K\b|\b10-?[QK]\b|\bNT 10-?[QK]\b|\bitem\s+\d\.\d\d\b)[^.?\n]{0,60}\b(?:was|were|been|got|is)\s+(?:filed|not filed)\b'
    r'|\bfiling (?:history|list|index)\b|\b(?:list|recent|latest|new) (?:SEC |EDGAR )?filings\b|\bEDGAR filings? (?:for|of|list)\b', re.I)
OWN = re.compile(r'edgar_filings\.py|test_edgar_filings\.py|filing_route_check\.py|wording_check\.py|update_speed_check\.py'
                 r'|thread-guard/hooks/')
CODE = re.compile(r'\.(?:py|sh|js|mjs|ts)$')
MSG = ('RULES 42: filing lookups go through the script first. Run: python3 /mnt/project-files/valuation/edgar_filings.py '
       'check SYM --form FORM [--item N.NN] --since DATE, and state its YES/NO/FAILED.')


def _bash_hit(cmd, cwd=None):
    """A Bash command that fetches a filing list, with edgar_filings.py's own run, test or edit taken out."""
    rest = [s for s in re.split(r'&&|\|\||;|\n', cmd) if not OWN.search(s)]
    rest = '\n'.join(rest)
    return bool(LIST_URL.search(rest) and FETCHY.search(rest)) and shell_writes.acts(cmd, FETCHY, cwd)


def check(tool, ti, cwd=None):
    if not isinstance(ti, dict): return None
    if tool == 'Bash':
        return MSG if _bash_hit(str(ti.get('command') or ''), cwd) else None
    if tool in ('Write', 'Edit', 'MultiEdit'):
        p = str(ti.get('file_path') or '')
        if OWN.search(p) or not CODE.search(p): return None
        body = ' '.join(str(ti.get(k) or '') for k in ('content', 'new_string'))
        body += ' '.join(str(e.get('new_string') or '') for e in ti.get('edits') or [] if isinstance(e, dict))
        return MSG if LIST_URL.search(body) else None
    if tool == 'WebSearch':
        return MSG if ASK.search(str(ti.get('query') or '')) else None
    if tool in ('Agent', 'Task'):
        t = ' '.join(str(ti.get(k) or '') for k in ('prompt', 'description'))
        if OWN.search(t): return None
        return MSG if (LIST_URL.search(t) or ASK.search(t)) else None
    if tool == 'WebFetch' or 'navigate' in tool or tool.endswith('browser_batch'):
        return MSG if LIST_URL.search(json.dumps(ti)) else None
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                   'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'filing_route_check error: {e}\n')

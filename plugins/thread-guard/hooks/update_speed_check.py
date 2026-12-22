#!/usr/bin/env python3
"""PreToolUse hook: RULES.md 16-18 (Kilian 2026-11-20, after the VST non-op update: "implement all three for all work going
forward and make sure no future claudes can bypass this without telling me what they are doing").

1. XBRL FIRST. A fetch of an SEC filing document (www.sec.gov/Archives/..., the ix viewer, cgi-bin/viewer) by WebFetch,
   a browser tool, or curl/wget/urllib in Bash is refused unless that filing was registered with
   `python3 /mnt/project-files/valuation/secfacts.py untagged SYM URL --item "..."`. Registration runs the XBRL lookup on the
   item first; a tagged match needs --why and is then a logged bypass listed to Kilian. data.sec.gov (the XBRL API) and
   EDGAR full-text search are not filing documents and pass.
2. NO EXCEL FILES IN DRIVE (rule 17). Kilian 2026-12-16 reversed the 11-24 Claude-Sheets-only rule: "alright move back
   to the google sheets if you can do it cheaply now" (model Sheets are Google Sheets, refreshed by the GitHub job with no
   session). Google Sheets writes pass. Still refused: a Drive create/copy/update that keeps an .xlsx/Excel file as Excel
   (disableConversionToGoogleType, or an Excel mime type as the target).
Prints nothing for any other call.
"""
import json, os, re, sys
import shell_writes

VAL = os.environ.get('SPEED_CHECK_VAL_DIR', '/mnt/project-files/valuation')
REG = os.path.join(VAL, 'data', 'sec_text_fetches.jsonl')
DOC = re.compile(r'(?:https?://)?(?:www\.)?sec\.gov/(?:Archives/edgar/data/|ix\?doc=/?Archives/edgar/data/|cgi-bin/viewer\?)[^\s"\'<>]*', re.I)
FETCHY = re.compile(r'\b(curl|wget|urlopen|urllib|requests|httpx)\b')
SHEET_TITLE = re.compile(r'^\s*([A-Z][A-Z0-9.\-]{0,9}) driver model \((\d{4}-\d{2}-\d{2})\)\s*$')


def filing_key(url):
    m = re.search(r'Archives/edgar/data/0*(\d+)/(\d{10}-?\d{2}-?\d{6})', url)
    if m: return f"{m.group(1)}/{m.group(2).replace('-', '')}"
    a = re.search(r'accession_number=(\d{10}-?\d{2}-?\d{6})', url, re.I); c = re.search(r'cik=0*(\d+)', url, re.I)
    if a and c: return f"{c.group(1)}/{a.group(1).replace('-', '')}"
    return None


def registered():
    out = set()
    try: shards = sorted(os.path.join(REG + '.d', f) for f in os.listdir(REG + '.d') if f.endswith('.jsonl'))
    except OSError: shards = []
    for p in [REG] + shards:  # base file + one shard file per row (valuation/shared_log.py)
        try:
            for l in open(p):
                try: k = json.loads(l).get('filing')
                except ValueError: continue
                if k: out.add(k)
        except OSError: pass
    return out


def deny(reason):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason': reason}}))


def sec_check(tool, inp, cwd=None):
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        if not FETCHY.search(cmd) or re.search(r'secfacts\.py\s+(untagged|lookup)', cmd): return None
        text = cmd
    else: text = json.dumps(inp)
    urls = DOC.findall(text)
    if not urls: return None
    reg = registered()
    bad = [u for u in urls if filing_key(u) not in reg]
    if not bad or tool == 'Bash' and not shell_writes.acts(cmd, FETCHY, cwd): return None
    u = bad[0]
    return ('FILING FETCH REFUSED (RULES.md 18, Kilian 2026-11-20: XBRL first, no bypass without telling him). '
            f'{u[:160]} is a filing document. Take figures from the fact pack or '
            f'`python3 {VAL}/secfacts.py lookup SYM <words> [--period YYYY-MM-DD]`. If you need text the tags do not carry, '
            f'register it first: `python3 {VAL}/secfacts.py untagged SYM "{u[:200]}" --item "<what you need>" [--update U]`; '
            'if the lookup finds a tagged figure that registration needs --why and is listed to Kilian as a bypass.')


GS_READ = ('mcp__Google_Sheets__get_values', 'mcp__Google_Sheets__get_spreadsheet')
DRIVE_WRITE = ('mcp__Google_Drive__create_file', 'mcp__Google_Drive__copy_file', 'mcp__Google_Drive__update_file')
SHEETY = re.compile(r'spreadsheet|\.xlsx?\b|\.xlsm\b|ms-excel|driver model', re.I)


def sheet_check(tool, inp):
    excel = re.compile(r'spreadsheetml|ms-excel|\.xlsx?\b|\.xlsm\b', re.I)
    if tool in DRIVE_WRITE and ((inp.get('disableConversionToGoogleType') and excel.search(json.dumps(inp)))
                                or excel.search(str(inp.get('mimeType') or ''))):
        return ('EXCEL WRITE REFUSED (rule 17): model Sheets are Google Sheets (Kilian 2026-12-16); upload an xlsx only '
                'converted to a Google Sheet, never kept as an Excel file in Drive.')
    return None


def main():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    tool, inp = ev.get('tool_name') or '', ev.get('tool_input') or {}
    if tool in DRIVE_WRITE or tool.startswith('mcp__Google_Sheets__'): r = sheet_check(tool, inp)
    else: r = sec_check(tool, inp, ev.get('cwd'))
    if r: deny(r)


if __name__ == '__main__':
    try: main()
    except Exception: pass  # a broken check never blocks unrelated work

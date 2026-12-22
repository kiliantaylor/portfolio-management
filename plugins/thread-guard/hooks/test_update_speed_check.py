"""Tests for update_speed_check.py (RULES.md 17/18). Run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_update_speed_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, subprocess, sys, tempfile
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'update_speed_check.py')
T = tempfile.mkdtemp(); os.makedirs(f'{T}/data'); os.makedirs(f'{T}/runs/2026-11-20/VST')
URL = 'https://www.sec.gov/Archives/edgar/data/1692819/000169281926000025/vistra-20260930.htm'


def run(tool, inp, **ev):
    r = subprocess.run([sys.executable, H], input=json.dumps(dict(tool_name=tool, tool_input=inp, **ev)), capture_output=True, text=True,
                       env=dict(os.environ, SPEED_CHECK_VAL_DIR=T))
    return 'deny' in r.stdout


fails = 0
def check(name, got, want):
    global fails
    if got != want: fails += 1; print('FAIL', name, got, want)

check('webfetch filing doc refused', run('WebFetch', dict(url=URL, prompt='x')), True)
check('ix viewer refused', run('WebFetch', dict(url='https://www.sec.gov/ix?doc=/Archives/edgar/data/1692819/000169281926000025/vistra.htm')), True)
check('chrome navigate refused', run('mcp__claude-in-chrome__navigate', dict(url=URL, tabId=1)), True)
check('curl refused', run('Bash', dict(command=f'curl -s -A x "{URL}" | head')), True)
check('data.sec.gov passes', run('WebFetch', dict(url='https://data.sec.gov/api/xbrl/companyfacts/CIK0001692819.json')), False)
check('efts passes', run('WebFetch', dict(url='https://efts.sec.gov/LATEST/search-index?q=x')), False)
check('secfacts untagged passes', run('Bash', dict(command=f'python3 /mnt/project-files/valuation/secfacts.py untagged VST "{URL}" --item "x"')), False)
check('non-fetch bash passes', run('Bash', dict(command=f'echo {URL}')), False)
open(f'{T}/data/sec_text_fetches.jsonl', 'w').write(json.dumps(dict(filing='1692819/000169281926000025')) + '\n')
check('registered filing passes', run('WebFetch', dict(url=URL)), False)
check('registered filing, other doc passes', run('WebFetch', dict(url=URL.replace('vistra-20260930.htm', 'ex99.htm'))), False)
check('other filing still refused', run('WebFetch', dict(url=URL.replace('000169281926000025', '000169281926000019'))), True)
os.makedirs(f'{T}/data/sec_text_fetches.jsonl.d')  # a row in its own shard file (valuation/shared_log.py) counts too
open(f'{T}/data/sec_text_fetches.jsonl.d/20261213T000000.000000-h-1-x.jsonl', 'w').write(json.dumps(dict(filing='1692819/000169281926000019')) + '\n')
check('filing registered in a shard passes', run('WebFetch', dict(url=URL.replace('000169281926000025', '000169281926000019'))), False)
sheet = dict(title='VST driver model (2026-11-20)', parentId='x', contentMimeType='application/vnd.google-apps.spreadsheet')
check('google sheet create passes (Kilian 12-16)', run('mcp__Google_Drive__create_file', sheet), False)
check('xlsx upload refused', run('mcp__Google_Drive__create_file', dict(title='model_VST.xlsx', contentMimeType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')), False)
check('xlsx kept as Excel refused', run('mcp__Google_Drive__create_file', dict(title='model_VST.xlsx', contentMimeType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', disableConversionToGoogleType=True)), True)
check('driver model copy refused', run('mcp__Google_Drive__copy_file', dict(fileId='abc', title='VST driver model (2026-11-24)')), False)
check('update_formulas refused', run('mcp__Google_Sheets__update_formulas', dict(spreadsheetId='abc')), False)
check('google doc create passes', run('mcp__Google_Drive__create_file', dict(title='VST memo', contentMimeType='application/vnd.google-apps.document')), False)
check('append_values refused', run('mcp__Google_Sheets__append_values', dict(spreadsheetId='abc', range='Fills!A1')), False)
check('update_values refused', run('mcp__Google_Sheets__update_values', dict(spreadsheetId='abc', range='A1')), False)
check('batch_clear refused', run('mcp__Google_Sheets__batch_clear_values', dict(spreadsheetId='abc')), False)
check('xlsx update_file refused', run('mcp__Google_Drive__update_file', dict(fileId='x', title='m.xlsx')), False)
check('get_values passes', run('mcp__Google_Sheets__get_values', dict(spreadsheetId='abc', range='A1')), False)
check('other doc passes', run('mcp__Google_Drive__create_file', dict(title='notes', contentMimeType='text/plain')), False)
_u = 'https://www.sec.gov/Archives/edgar/data/1692819/000169281926000031/vistra-20260930.htm'
check('a note naming a fetch', run('Bash', dict(command="cat > /tmp/zq/n.md <<'E'\ncurl " + _u + "\nE")), False)
check('a fetch of a listed address', run('Bash', dict(command="while read u; do curl \"$u\"; done <<'E'\n" + _u + "\nE")), True)
check('a fetch script written by echo', run('Bash', dict(command="echo 'curl " + _u + "' > /tmp/zq/f.sh")), True)
open(f'{T}/r.py', 'w').write('print(1)')
_n = dict(command="python3 r.py && git commit -m 'curl " + _u + "'")
check('a commit message naming a fetch, beside a script of this folder', run('Bash', _n, cwd=T), False)
print('ok' if not fails else f'{fails} failed'); sys.exit(1 if fails else 0)

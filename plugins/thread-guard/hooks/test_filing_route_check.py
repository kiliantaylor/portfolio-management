"""Tests for filing_route_check.py: python3 plugins/thread-guard/hooks/test_filing_route_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import filing_route_check as h
C = h.check
# refused: every other route to a filing list
assert C('WebFetch', {'url': 'https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=VST&type=8-K'})
assert C('WebFetch', {'url': 'https://efts.sec.gov/LATEST/search-index?q=%22x%22&forms=8-K'})
assert C('WebFetch', {'url': 'https://data.sec.gov/submissions/CIK0001692819.json'})
assert C('WebFetch', {'url': 'https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/form.20261204.idx'})
assert C('WebFetch', {'url': 'https://www.sec.gov/Archives/edgar/data/1692819/'})
assert C('WebFetch', {'url': 'https://web.archive.org/web/2026/https://data.sec.gov/submissions/CIK0001692819.json'})
assert C('WebFetch', {'url': 'https://www.sec.gov/edgar/browse/?CIK=1692819'})
assert C('mcp__claude-in-chrome__navigate', {'url': 'https://www.sec.gov/cgi-bin/browse-edgar?CIK=NVDA', 'tabId': 1})
assert C('mcp__claude-in-chrome__browser_batch', {'actions': [{'url': 'https://efts.sec.gov/LATEST/search-index?q=x'}]})
assert C('Bash', {'command': 'curl -s -A "$SEC_UA" "https://data.sec.gov/submissions/CIK0000320193.json" | jq .'})
assert C('Bash', {'command': "python3 -c \"import urllib.request; urllib.request.urlopen('https://efts.sec.gov/LATEST/search-index?q=a')\""})
assert C('Bash', {'command': 'python3 valuation/edgar_filings.py check VST --form 8-K --since 2026-11-01; curl https://www.sec.gov/cgi-bin/browse-edgar?CIK=VST'})
assert C('Write', {'file_path': '/tmp/x/check_8k.py', 'content': "u = 'https://data.sec.gov/submissions/CIK%010d.json'"})
assert C('Agent', {'prompt': 'Fetch https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=SNOW and list 8-Ks', 'description': 'x'})
assert C('Agent', {'prompt': 'Check whether Vistra filed an 8-K Item 4.02 since November 1.', 'description': 'check'})
assert C('WebSearch', {'query': 'did Snowflake file an 8-K item 5.02 in December 2026'})
assert C('WebSearch', {'query': 'VST recent SEC filings'})
r = C('WebFetch', {'url': 'https://efts.sec.gov/LATEST/search-index?q=x'}); assert 'edgar_filings.py check' in r and len(r) < 220, r
# allowed: the script itself, single documents, XBRL facts, other work
assert C('Bash', {'command': 'python3 /mnt/project-files/valuation/edgar_filings.py check VST --form 8-K --item 4.02 --since 2026-11-01'}) is None
assert C('Bash', {'command': 'cd /mnt/project-files && python3 valuation/test_edgar_filings.py'}) is None
assert C('Bash', {'command': "grep -n 'efts.sec.gov' valuation/edgar_filings.py"}) is None
assert C('Bash', {'command': 'git log --oneline -3'}) is None
assert C('Edit', {'file_path': '/mnt/project-files/valuation/edgar_filings.py', 'old_string': 'a', 'new_string': "'https://efts.sec.gov/LATEST/'"}) is None
assert C('Write', {'file_path': '/tmp/notes.md', 'content': 'efts.sec.gov is one route'}) is None
assert C('WebFetch', {'url': 'https://www.sec.gov/Archives/edgar/data/1692819/000169281926000025/vistra-20260930.htm'}) is None
assert C('WebFetch', {'url': 'https://data.sec.gov/api/xbrl/companyfacts/CIK0001692819.json'}) is None
assert C('WebSearch', {'query': 'Vistra Q3 2026 earnings call transcript'}) is None
assert C('WebSearch', {'query': 'NVDA 10-K 2026 data center revenue'}) is None
assert C('Agent', {'prompt': 'Read the VST 10-Q MD&A and summarize capex', 'description': 'read'}) is None
assert C('Agent', {'prompt': 'Run python3 /mnt/project-files/valuation/edgar_filings.py check VST --form 8-K --since 2026-11-01', 'description': 'run'}) is None
# 2026-12-22: words a command only stores are no fetch; where a fetch tool runs, or a script is written, the whole text counts
_u = 'https://data.sec.gov/submissions/CIK0001692819.json'; _h = lambda c: C('Bash', {'command': c})
for c in ("cat > /tmp/zq/n.md <<'E'\ncurl " + _u + "\nE", 'git commit -m "why: curl ' + _u + '"', 'echo "curl ' + _u + '"'): assert _h(c) is None, c
for c in ('curl ' + _u, "while read u; do curl \"$u\"; done <<'E'\n" + _u + "\nE", "cat > /tmp/zq/urls.txt <<'E'\n" + _u + "\nE\ncurl $(cat /tmp/zq/urls.txt)", "echo 'curl " + _u + "' > /tmp/zq/f.sh", "echo 'curl " + _u + "' > /tmp/zq/run; chmod +x /tmp/zq/run",
          "cat > /tmp/zq/urls.txt <<'E'\n" + _u + "\nE\npython3 - <<'E'\nimport urllib.request\nfor u in open('/tmp/zq/urls.txt'): urllib.request.urlopen(u)\nE", "cat > /tmp/zq/f.py <<'E'\nimport requests\nrequests.get('" + _u + "')\nE"): assert _h(c), c
for c in ('echo "curl ' + _u + '" > /tmp/zq/run; sh /tmp/zq/run', "watch 'curl " + _u + "'", "awk 'BEGIN{system(\"curl " + _u + "\")}'", "setsid sh -c 'curl " + _u + "'", 'node -e "require(\'playwright\').chromium.launch().then(b => b.goto(\'' + _u + '\'))"'): assert _h(c), c
print('filing_route_check tests passed')

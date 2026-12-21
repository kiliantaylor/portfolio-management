"""Tests for fetch_fail_nudge.py: python3 plugins/thread-guard/hooks/test_fetch_fail_nudge.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_fail_nudge as h
N = h.nudge
r = N('WebFetch', {'url': 'https://www.sec.gov/Archives/edgar/data/1/000000000126000001/x.htm'}, 'Request failed with status code 403')
assert r and 'edgar_filings.py check' in r and '$SEC_UA' in r, r
r = N('Bash', {'command': 'curl -s https://www.sec.gov/cgi-bin/browse-edgar?CIK=VST'}, {'stdout': 'Your Request Originates from an Undeclared Automated Tool', 'stderr': ''})
assert r and 'edgar_filings.py' in r, r
r = N('WebFetch', {'url': 'https://www.barrons.com/articles/x'}, {'is_error': True, 'error': 'timeout'})
assert r and 'source_ladder.py exhaust https://www.barrons.com/articles/x' in r, r
r = N('mcp__claude-in-chrome__navigate', {'url': 'https://example.com/a'}, 'net::ERR_CONNECTION_RESET connection reset'); assert r and 'source_ladder' in r, r
assert N('WebFetch', {'url': 'https://www.sec.gov/x.htm'}, 'Item 2.02 Results of Operations ... revenue rose') is None   # opened fine
assert N('Bash', {'command': 'curl -s https://example.com/a'}, {'stdout': '404 Not Found error'}) is None                # non-SEC Bash: quiet
assert N('Bash', {'command': 'ls /tmp'}, {'stdout': '403 forbidden error'}) is None
assert N('Read', {'file_path': '/x'}, 'timed out') is None
assert len(N('WebFetch', {'url': 'https://www.sec.gov/a'}, '429 Too Many Requests')) < 220
print('fetch_fail_nudge tests passed')

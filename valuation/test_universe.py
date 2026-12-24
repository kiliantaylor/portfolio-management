"""RULES 1: universe.reason refuses defense, financials (hand list and GICS) and removed names; an in-bounds name passes.
Scratch data folder. python3 test_universe.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import universe as u

T = tempfile.mkdtemp(); os.makedirs(f'{T}/data'); u.HERE = T
json.dump({'ZBNK': 'Financials', 'ZIND': 'Industrials'}, open(f'{T}/data/sectors.json', 'w'))
json.dump({'removed_names': ['ZCUT']}, open(f'{T}/data/review_settings.json', 'w'))
assert 'defense' in u.reason('lmt') and 'defense' in u.reason('KTOS')
assert 'financials' in u.reason('V') and 'financials' in u.reason('ZBNK')
assert 'removed_names' in u.reason('ZCUT')
assert u.reason('ZIND') is None
print('test_universe: ok')

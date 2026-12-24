"""Tests for sheet_sync.py: engine key, record, and the link/check staleness logic (no LibreOffice needed)."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sheet_sync as S


def _round(tmp, sup):
    rd = os.path.join(tmp, 'runs', '2026-12-01', 'XYZ'); os.makedirs(rd)
    json.dump({'sets': {'supervisor': sup}}, open(os.path.join(rd, 'model_engine.json'), 'w'))
    return rd


def test_engine_key_follows_engine():
    with tempfile.TemporaryDirectory() as tmp:
        rd = _round(tmp, {'median': 1.0, 'b': [1, 2]})
        k1 = S.engine_key(rd)
        json.dump({'sets': {'supervisor': {'b': [1, 2], 'median': 1.0}}}, open(os.path.join(rd, 'model_engine.json'), 'w'))
        assert S.engine_key(rd) == k1  # key order does not matter
        json.dump({'sets': {'supervisor': {'b': [1, 2], 'median': 1.01}}}, open(os.path.join(rd, 'model_engine.json'), 'w'))
        assert S.engine_key(rd) != k1


def test_record_and_no_workbook():
    with tempfile.TemporaryDirectory() as tmp:
        old = S.HERE; S.HERE = tmp
        try:
            rd = _round(tmp, {'median': 2.0})
            assert S.rebuild('2026-12-01', 'XYZ') is None  # no driver-model workbook: nothing to keep in step
            assert S.record('2026-12-01', 'XYZ', True, 'VERIFY OK') is True
            r = json.load(open(os.path.join(rd, 'sheet_sync.json')))
            assert r['engine_key'] == S.engine_key(rd) and r['verified'] is True
        finally: S.HERE = old


if __name__ == '__main__':
    test_engine_key_follows_engine(); test_record_and_no_workbook(); print('OK')

"""Tests for one_target.py (one research target (12m) per name; 2026-12-16)."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import one_target as OT

SET = ('{\n "summary": "fair_value \\"value\\": 9",\n "model": {"reconciled_inputs": {"base": {"value": 5}},\n  "fair_value": {"value": 7}},\n'
       ' "alts": [{"fair_value": {"value": 8}}],\n "fair_value": {\n  "reason": "x {\\"value\\": 1}",\n  "value": 118.16,\n  "src": "s"\n },\n'
       ' "tail": {"value": 3}\n}\n')


def test_only_the_top_level_number_changes():
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, 'supervisor.json'); open(p, 'w', newline='').write(SET.replace('\n', '\r\n'))
        assert OT.set_fair_value(p, 113.59562775) == 118.16
        b = open(p, 'rb').read()
        assert b == SET.replace('\n', '\r\n').replace('118.16', '113.6').encode()
        d = json.loads(b)
        assert d['fair_value']['value'] == 113.6 and d['model']['fair_value']['value'] == 7 and d['alts'][0]['fair_value']['value'] == 8
        assert OT.set_fair_value(p, 113.6) is None  # equal at cents: untouched


def test_no_fair_value_is_left_alone():
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, 'supervisor.json'); open(p, 'w').write('{"fair_value": {"reason": "none"}, "value": 4}')
        assert OT.set_fair_value(p, 10.0) is None and open(p).read() == '{"fair_value": {"reason": "none"}, "value": 4}'
        assert OT.set_fair_value(os.path.join(t, 'missing.json'), 10.0) is None


def test_problems_flags_any_figure_off_the_engine():
    with tempfile.TemporaryDirectory() as t:
        here = OT.HERE; OT.HERE = t
        try:
            rd = os.path.join(t, 'runs', '2026-11-27', 'ABT'); nd = os.path.join(t, 'runs', '2026-12-15', 'ABT')
            os.makedirs(rd); os.makedirs(nd)
            json.dump(dict(model_target=113.5956, model_fair_value=113.5956), open(os.path.join(rd, 'model_engine.json'), 'w'))
            open(os.path.join(rd, 'supervisor.json'), 'w').write('{"fair_value": {"value": 118.16}}')
            json.dump(dict(research_leg=dict(source='driver_model', file='runs/2026-11-27/ABT/model_engine.json', model_target=113.5956)),
                      open(os.path.join(nd, 'result.json'), 'w'))
            P = OT.problems('2026-12-15')
            assert len(P) == 1 and 'engine 113.60' in P[0] and 'stored 118.16' in P[0]
            os.makedirs(os.path.join(t, 'data')); cfg = os.path.join(t, 'data', 'review_settings.json')
            json.dump(dict(removed_names=['ABT']), open(cfg, 'w')); assert OT._rounds('2026-12-15') == {}  # off the live list
            json.dump({}, open(cfg, 'w')); assert list(OT._rounds('2026-12-15')) == ['ABT']
            assert OT.sync('2026-12-15') and OT.problems('2026-12-15') == []
        finally: OT.HERE = here


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)

"""RULES.md 26 (Kilian 2026-11-30): a full run on a new name builds its own driver model and distribution; no hand-off.
    python3 test_own_model.py"""
import importlib.util, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load(name):
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, f'{name}.py'))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m


C = _load('combine'); NU = _load('name_update')
LAD = [dict(K=k, p=p) for k, p in ((50, .95), (80, .8), (100, .5), (120, .2), (150, .05))]
DM = dict(kind='driver_model', model_ladder=LAD, model_target=100.0)


def test_combine():
    F = C.own_model_problem
    assert F('2026-12-01', False, dict(DM), False) is None                                   # own driver model + distribution
    assert F('2026-12-01', False, None, False, 'no model_engine.json')                       # no model: refused
    assert 'no model_engine.json' in F('2026-12-01', False, None, False, 'no model_engine.json')
    assert F('2026-12-01', False, dict(DM, kind='standard_model'), False)                    # line-item set: refused
    assert F('2026-12-01', False, dict(DM, model_ladder=None), False)                        # no own distribution: refused
    assert F('2026-12-01', False, dict(DM, model_ladder=LAD[:3]), False)
    assert F('2026-11-30', False, None, False) is not None                                   # rule date itself counts
    assert F('2026-11-29', False, None, False) is None                                       # older rounds keep their models
    assert F('2026-12-01', True, None, False) is None                                        # update rounds: name_update's own checks
    assert F('2026-12-01', False, None, True) is None                                        # special situation: target_definition


def test_name_update():
    F = NU.own_model_refusal
    assert F('build', '2026-12-01', False) and 'RULES.md 26' in F('build', '2026-12-01', False)
    assert F('build', '2026-11-29', False) is None                                           # legacy names still build
    assert F('build', '2026-12-01', True) is None                                            # base is an update round
    assert F('update', '2026-12-01', False) is None


if __name__ == '__main__':
    test_combine(); test_name_update(); print('test_own_model: ok')

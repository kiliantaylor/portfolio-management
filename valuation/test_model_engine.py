"""RULES 9: model_engine.peer_note flags a thin peer set with no count flag, a peer with no fit, and a segment-only peer
(under PEER_MIN_SHARE of revenue) in the whole-company median; a sound set of 10 passes. python3 test_model_engine.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_engine as me

row = lambda t, sh=0.8: dict(peer=t, fit=dict(segment='core', revenue_share=sh))
mi = lambda rows, **cs: dict(quarters=[{}], horizon_multiples={}, comps_summary=dict(rows=rows, peers=[r['peer'] for r in rows], **cs))
TEN = [row(f'P{i}') for i in range(10)]

assert me.peer_note(mi(TEN)) == []                                                   # 10 genuine peers: no flag
f = me.peer_note(mi(TEN[:6])); assert any('6 peers' in x for x in f), f              # 6 and no flag: caught
assert me.peer_note(mi(TEN[:6], peer_count_flag='only 6 make the same parts')) == []  # flagged, not padded: passes
f = me.peer_note(mi(TEN[:9] + [dict(peer='PAD')])); assert any('PAD: no fit' in x for x in f), f
f = me.peer_note(mi(TEN[:9] + [row('QCOM', 0.1)])); assert any('QCOM' in x and 'segment-only' in x for x in f), f
assert any('no comps_summary peers' in x for x in me.peer_note(dict(quarters=[{}], horizon_multiples={'pe': 20})))
assert 'peers' in (me.guidance_note(dict(mi(TEN[:6]), guidance_check=[])) or '')     # flags reach the gate's guidance note
print('test_model_engine: ok')

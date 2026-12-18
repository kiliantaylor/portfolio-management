import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stop_order import is_stop_order as S
# 12-18: the coordinator's stop order relaying Kilian's stop was refused as a fix brief
assert S('Kilian did not ask for the Intel card; I sent you his "repost the card" by mistake, it meant a different card. '
         'Stop: withdraw your card, take nothing live, and do no more work here.')
assert S('Please stop. Kilian said "stop".')
assert S('Withdraw the INTC card now and do nothing more.')
# not stop orders: new work, or stopping a check's refusals (a fix brief)
assert not S('Stop the wording check refusing status lines.')
assert not S('Withdraw the card, then fix the sizing bug in the INTC round.')
assert not S('Kilian flagged a wrong figure in the AVGO round. Please look into it.')
assert not S('The round stopped yesterday; finish it.')
print('stop_order tests passed')

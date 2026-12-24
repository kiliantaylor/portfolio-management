import json,statistics as st
d=json.load(open('/mnt/project-files/valuation/data/preprint_log.json'))['rows']
growth=set()
cc=json.load(open('/mnt/project-files/valuation/scoring/consensus_calls.json'))
for c in cc['calls'] if isinstance(cc['calls'],list) else cc['calls'].values():
    if isinstance(c,dict) and c.get('growth_name'): growth.add(c['symbol'])
act_over={'XEL 2026-10-29':1.52}
clean=['GOOGL 2026-10-28','AMZN 2026-10-29','XEL 2026-10-29','BKNG 2026-11-03','MOD 2026-11-03','APP 2026-11-04','COHR 2026-11-04','MCHP 2026-11-05','AMAT 2026-11-12']
flag={'LEU 2026-11-04':None,'IONQ 2026-11-05':None,'AMBQ 2026-11-10':-0.22}
def unit(k,actual=None,ours_key='ours_eps',goog_ex=False):
    r=d[k]; c=r['street_eps']; o=r[ours_key] if r.get(ours_key) is not None else r['ours_eps']
    a=actual if actual is not None else act_over.get(k,r.get('actual_eps'))
    if goog_ex and r.get('actual_ex_marks'): a=r['actual_ex_marks']
    return dict(k=k,sym=r['symbol'],o=(o-c)/abs(c),a=(a-c)/abs(c),ours=o,cons=c,act=a,wh=r.get('whisper_eps'),eo=abs(o-a)/abs(c),ec=abs(c-a)/abs(c),ew=abs(r['whisper_eps']-a)/abs(c))
def summ(U,lab):
    f=sum(u['o']*u['a'] for u in U)/sum(u['a']**2 for u in U)
    dirn=sum((u['o']>0)==(u['a']>0) for u in U if u['a']!=0)
    mo,mc,mw=st.median(u['eo'] for u in U),st.median(u['ec'] for u in U),st.median(u['ew'] for u in U)
    print(f"{lab}: n={len(U)} capture f={f:.2f} direction {dirn}/{len(U)} median|err| ours {mo:.1%} cons {mc:.1%} whisper {mw:.1%} cut vs cons {1-mo/mc:+.0%}")
U=[unit(k) for k in clean]
for u in U: print(f"{u['sym']:5} ours {u['ours']:.2f} cons {u['cons']:.2f} wh {u['wh']:.2f} act {u['act']:.2f}  ours-vs-cons {u['o']:+.1%} actual-vs-cons {u['a']:+.1%} own-f {u['o']/u['a'] if u['a'] else float('nan'):+.2f} {'G' if u['sym'] in growth else ''}")
summ(U,'clean 9 (as filed)')
summ([unit(k,goog_ex=True) for k in clean],'clean 9, GOOGL ex equity marks')
summ([u for u in U if u['sym']!='MOD'],'clean 8 ex MOD hand number')
summ([unit(k,goog_ex=True) for k in clean if d[k]['symbol']!='MOD'],'8 ex MOD, GOOGL ex marks')
G=[u for u in U if u['sym'] in growth]; print('growth', [u['sym'] for u in G]); 
if G: summ(G,'growth')
summ([unit(k,goog_ex=True) for k in clean if d[k]['symbol'] in growth],'growth, GOOGL ex marks')
F=[unit(k,actual=v) for k,v in flag.items()]
for u in F: print('FLAG',u['sym'],round(u['ours'],2),u['cons'],u['act'],f"{u['o']:+.0%} {u['a']:+.0%}")
summ(U+F,'all 12 incl basis-flagged')
import random
from math import comb
H=[unit(k) for k in clean if d[k].get('held')]; print('held at print',[u['sym'] for u in H]); summ(H,'book (held at print)')
summ([unit(k,goog_ex=True) for k in clean if d[k].get('held')],'book, GOOGL ex marks')
print('P(<=5/9 | p=.8)=%.3f'%sum(comb(9,i)*.8**i*.2**(9-i) for i in range(6)))
random.seed(1); fs=[]
for _ in range(20000):
    S=[random.choice(U) for _ in U]; den=sum(u['a']**2 for u in S)
    if den: fs.append(sum(u['o']*u['a'] for u in S)/den)
fs.sort(); print('bootstrap f 80%% range %.2f to %.2f'%(fs[len(fs)//10],fs[9*len(fs)//10]))
N=[unit(k,ours_key='ours_eps_nonop') for k in clean]; summ(N,'clean 9 with 11-13 non-op restatement (hindsight)')

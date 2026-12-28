"""Does the phone alert's fixed 7-day exit match the tested Crowd ratio rule? (28 Dec 2026). Research only, NOT pre-registered.

The tested System v1 rule holds ONE trade per coin and restarts the 7-day clock each morning the signal repeats. The phone
alert (collector/entry_alert.py) counts every repeat as its own trade and exits 7 days after that message.
Results 28 Dec 2026: longs, tested rule +0.56R (51 trades, 2021-23) / +0.44R (48, 2024-26); fixed 7 days +0.15R (168) /
+0.10R (151). Shorts +0.69R (15) / +0.94R (32) vs +0.26R (23) / +0.35R (78).
Second part, context only: entering 10 hours late, all longs +0.63R (99); price 1.5% lower and crowd back above 1.5:
-0.41R, only 6 cases.
    python research/crowd_exit_check.py
"""
import sys,io,contextlib,inspect; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import pandas as pd, numpy as np
with contextlib.redirect_stdout(io.StringIO()):
    import arena, arena_chop as ch
    PS=[arena.prepare(s,live=True) for s in arena.COINS]
src=inspect.getsource(arena.simulate); a='pos[key]["k"] = k; continue'; assert src.count(a)==1
ns=dict(arena.__dict__); exec(src.replace(a,"continue").replace("def simulate","def sim7"),ns)
t1=int(PS[0]["t"][-1])+3600; t0=pd.Timestamp("2021-01-01").timestamp()
kw=dict(daily=True,min_rank=3,filt=ch.f2)
def rep(T,l):
    m=T[(T.m=="M7")&(T.why!="end")]
    for d in (1,-1):
        for x,y,p in ((2021,2023,"2021-23"),(2024,2026,"2024-26")):
            yr=pd.to_datetime(m.t_entry,unit="s").dt.year; g=m[(m.d==d)&(yr>=x)&(yr<=y)]
            print(f"{l:<22}{'long' if d>0 else 'short':<6}{p} n={len(g)} win={100*(g.R>0).mean():.0f}% avg={g.R.mean():+.2f}R total={g.R.sum():+.1f}R")
A=pd.DataFrame(arena.simulate(PS,["M7"],t0,t1,**kw)["trades"]); rep(A,"extend (tested)")
B=pd.DataFrame(ns["sim7"](PS,["M7"],t0,t1,**kw)["trades"]); rep(B,"exit at 7 days")
# context: late entry 10h after the check, when price is >=1.5% lower and crowd back above 1.5 (rule fixed before looking)
rows=[]
for P in PS:
    s=P["sym"][:3]; t=np.array(P["t"]); C=np.array(P["C"]); L=np.array(P["L"])
    h=arena.load_live(P["sym"]); acc=h.acc_lsr.values
    for r in A[(A.d>0)&(A.coin==s)&(A.why!="end")].itertuples():
        k=int(np.searchsorted(t,r.t_entry))+10; kx=int(np.searchsorted(t,r.t_out))
        if k>=kx: continue
        rows.append((s,r.t_entry,C[k]/r.entry-1,acc[k] if len(acc)==len(t) else np.nan,(r.exit-C[k])/(C[k]-r.stop),r.R))
X=pd.DataFrame(rows,columns=["c","t","mv","acc","Rlate","R"])
for l,m in (("all",X.mv==X.mv),("down>=1.5% at +10h",X.mv<=-.015),("down>=1.5% & crowd>1.5",(X.mv<=-.015)&(X.acc>1.5)),("rest",X.mv>-.015)):
    g=X[m]; print(f"{l:<26} n={len(g)} late-entry win {100*(g.Rlate>0).mean():.0f}% avg {g.Rlate.mean():+.2f}R median {g.Rlate.median():+.2f} | original {g.R.mean():+.2f}R")

"""Does the reval's ZIP-level time adjustment leave drift by neighborhood? For houses and condo units, regress log(ratio in Jan 2026
terms) on years before Jan 2026 inside each neighborhood; then test, on held-out recent sales, whether removing it predicts better."""
import csv,math,collections,statistics as st,random,sys
import numpy as np
B=sys.argv[1] if len(sys.argv)>1 else 'reval/reval/'
S=list(csv.DictReader(open(B+'reval_sales.csv'))); L={r['block_lot']:r for r in csv.DictReader(open(B+'reval_lots.csv'))}
import json
hood=json.load(open('core/out/lot_hood.json')); ren=json.load(open('core/out/hood_rename.json'))
R=[]
for s in S:
    if s['comp_group'] not in('res','condo') or not s['ratio_jan2026']: continue
    k=s['block_lot'].split(' ')[0]; h=L[k]['neighborhood'] if k in L else ren.get(hood.get(k),hood.get(k))
    if not h: continue
    y,m=map(int,s['sale_month'].split('-')); R.append((s['comp_group'],h,2026-(y+(m-1)/12),math.log(float(s['ratio_jan2026'])),k,L.get(k,{}).get('zip')))
def slope(P):
    t=np.array([p[2] for p in P]);y=np.array([p[3] for p in P])
    if P[0][0]=='condo':   # within complex
        g=collections.defaultdict(list); [g[p[4]].append(i) for i,p in enumerate(P)]
        for ix in g.values(): t[ix]-=t[ix].mean(); y[ix]-=y[ix].mean()
    else: t=t-t.mean(); y=y-y.mean()
    b=(t@y)/(t@t); e=y-b*t; return b,math.sqrt((e*e*t*t).sum())/(t@t)
for g in('res','condo'):
    G=collections.defaultdict(list); [G[r[1]].append(r) for r in R if r[0]==g]
    out=[(h,len(P),*slope(P)) for h,P in G.items() if len(P)>=40]
    bs=np.array([o[2] for o in out]);se=np.array([o[3] for o in out]); w=1/se**2; mu=(w*bs).sum()/w.sum(); Q=(w*(bs-mu)**2).sum(); k=len(bs)
    tau2=max(0,(Q-(k-1))/(w.sum()-(w**2).sum()/w.sum())); print('\n',g,'areas',k,'mean drift/yr %.2f%%'%(100*mu),'true spread (sd) %.2f%%/yr'%(100*math.sqrt(tau2)),'Q',round(Q,1),'vs',k-1)
    for o in sorted(out,key=lambda o:-abs(o[2]/o[3]))[:12]: print('  %-28s n=%4d drift %.2f%%/yr t=%.1f'%(o[0],o[1],100*o[2],o[2]/o[3]))
# hold-out: predict last 12 months' sales from older sales in same area; with and without shrunk hood drift, fitted only on older sales
for g in('res','condo'):
    G=collections.defaultdict(list); [G[r[1] if g=='res' else r[4]].append(r) for r in R if r[0]==g]
    H=collections.defaultdict(list); [H[r[1]].append(r) for r in R if r[0]==g and r[2]>0.5]   # train: sold before mid-2025
    sl={h:slope(P) for h,P in H.items() if len(P)>=40}
    v=[b for b,_ in sl.values()]; w=[1/s**2 for _,s in sl.values()]; mu=sum(a*b for a,b in zip(v,w))/sum(w); Q=sum(b*(a-mu)**2 for a,b in zip(v,w)); t2=max(0,(Q-len(v)+1)/(sum(w)-sum(x*x for x in w)/sum(w)))
    sh={h:mu+(b-mu)*t2/(t2+s*s) if t2 else mu for h,(b,s) in sl.items()}
    A=[];C=[];n=0;by=collections.defaultdict(lambda:[[],[]])
    for key,P in G.items():
        tr=[p for p in P if p[2]>0.5]; te=[p for p in P if p[2]<=0.5]
        if len(tr)<8: continue
        for p in te:
            b=sh.get(p[1],mu); a=p[3]-st.median(q[3] for q in tr); c=(p[3]-b*p[2])-st.median(q[3]-b*q[2] for q in tr); A.append(a);C.append(c);by[p[1]][0].append(a);by[p[1]][1].append(c)
    print('\nholdout',g,len(A),'typical miss now %.4f with area drift %.4f'%(np.mean(np.abs(A)),np.mean(np.abs(C))),'bias now %.3f with %.3f'%(np.median(A),np.median(C)))
    print('  area bias, mean abs, 15+ sales: now %.3f with %.3f'%tuple(np.mean([abs(np.median(x[i])) for x in by.values() if len(x[0])>=15]) for i in(0,1)))

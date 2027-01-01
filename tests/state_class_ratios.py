"""Rebuild the State's 2026 ratio for Jersey City by class from its own usable sales (Jul 2025-Jun 2026): sum(assessed)/sum(price) per class,
class true value = class assessed / class ratio. Then compare class 2 vs class 4 with the model."""
import json,csv,collections,numpy as np
SR=json.load(open('reval/reval/sr1a_work/jc_sales.json')); f=float
d=json.load(open('core/out/jc_modiv.json'))
AG=collections.Counter()
for l in open('core/data/raw/Hudson 26 RE.txt',encoding='latin-1'):
    if l.startswith('0906') and l[438:447].strip().isdigit():
        c=l[55:58].strip(); AG['1' if c=='1' else '2' if c=='2' else '4' if c in('4A','4B','4C') else 'x']+=int(l[438:447])
print({k:round(v/1e9,2) for k,v in AG.items()})
cl=lambda r:'1' if r['cls']=='1' else '2' if r['cls']=='2' else '4' if r['cls'].startswith('4') or r['c4'].strip().startswith('4') else 'x'
print(collections.Counter((r['cls'],r['c4']) for r in SR if r['un']=='U').most_common(9))
def run(lo,hi,field='rec_date',drop=lambda r:False):
    G=collections.defaultdict(list); seen=set()
    for r in SR:
        if r['un']!='U' or not lo<=r[field]<=hi or r['ver']<=100: continue
        s=(r['block'],r['bsuf'],r['lot'],r['lsuf'],r['qual'],r['deed'],r['ver'])
        if s in seen or drop(r): continue
        seen.add(s); a=r['tot']+sum(x[3] for x in r['addl']); G[cl(r)].append((a,r['ver'],r))
    R={c:sum(a for a,_,_ in v)/sum(p for _,p,_ in v) for c,v in G.items() if c in '124'}
    tv={c:AG[c]/R[c] for c in R}; tot=sum(AG[c] for c in R)/sum(tv.values())
    return R,{c:len(v) for c,v in G.items()},tot,G
for y in(22,23,24,25,26):
    R,n,t,G=run(f'{y-1}0701',f'{y}0630'); print('sales year to Jun 20%d'%y,{c:round(v,3) for c,v in sorted(R.items())},n,'overall %.4f'%t,'medians',{c:round(float(np.median([a/p for a,p,_ in G[c]])),3) for c in sorted(R)})
R,n,t,G=run('250701','260630')
print('biggest class 4 sales in window'); 
for a,p,r in sorted(G['4'],key=lambda z:-z[1])[:14]: print(r['loc'],round(a/1e6,1),round(p/1e6,1),round(a/p,2),r['deed'])
# implied change by class under the state's classes
tv={c:AG[c]/R[c] for c in R}; cr=sum(AG[c] for c in R)/sum(tv.values()); print('State-method class change:',{c:'%+.1f%%'%(100*(cr/R[c]-1)) for c in R})
L=list(csv.DictReader(open('reval/reval/reval_lots.csv'))); N=collections.Counter();Mk=collections.Counter()
for r in L:
    if r['status']=='rated':
        c={'House (1-4 family)':'2','Condo building':'2','Vacant land':'1'}.get(r['type'],'4'); N[c]+=f(r['assessed_before_reval']); Mk[c]+=f(r['assessed_before_reval'])*(1+f(r['bill_change_pct'])/100)
print('Model class change:',{c:'%+.1f%%'%(100*(Mk[c]/N[c]-1)) for c in N})
rng=np.random.default_rng(1); o=[]
for _ in range(2000):
    Q={}
    for c in R:
        v=G[c]; i=rng.integers(0,len(v),len(v)); Q[c]=sum(v[j][0] for j in i)/sum(v[j][1] for j in i)
    cr=sum(AG[c] for c in Q)/sum(AG[c]/Q[c] for c in Q); o.append([cr/Q[c]-1 for c in '124'])
print('90% range classes 1,2,4',np.round(np.percentile(o,[5,95],axis=0),3))
h=[(a,p) for a,p,r in G['2'] if not r['qual'].startswith('C')]; q=[(a,p) for a,p,r in G['2'] if r['qual'].startswith('C')]
print('class 2 split: houses',len(h),round(sum(a for a,_ in h)/sum(p for _,p in h),3),'median',round(float(np.median([a/p for a,p in h])),3),'condos',len(q),round(sum(a for a,_ in q)/sum(p for _,p in q),3),'median',round(float(np.median([a/p for a,p in q])),3))

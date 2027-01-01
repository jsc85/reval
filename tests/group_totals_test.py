"""Does the median understate or overstate each group's total value? Leave-one-lot-out estimates from the model's own sale list, by group:
sum(estimate)/sum(price), with trimming, resampling, a time split, and composition re-weighted to the taxed stock."""
import csv,json,collections,sys
import numpy as np
from scipy.spatial import cKDTree
import os; W=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','')
S=[s for s in csv.DictReader(open(W+'reval/reval/reval_sales.csv')) if s['comp_group']!='own lots only']
L={r['block_lot']:r for r in csv.DictReader(open(W+'reval/reval/reval_lots.csv'))}
M={}
for ft in json.load(open(W+'core/out/lots.geojson'))['features']:
    c=ft['geometry']['coordinates']; c=c[0] if ft['geometry']['type']=='Polygon' else c[0][0]; c=np.array(c)
    M[f"{ft['properties']['block']}-{ft['properties']['lot']}"]=(c[:,0].mean()*0.7577*111320,c[:,1].mean()*110540)
RAD={"land":2500,"land:l":1e9,"res":1200,"apt":1200,"apt:l":1e9,"condo":1200,"com:s":1200,"com:m":2500,"com:l":1e9}
T=[]
for s in S:
    k=s['block_lot'].split(' ')[0]
    if k not in M or not s['price']: continue
    y,m=map(int,s['sale_month'].split('-')); T.append(dict(g=s['comp_group'],k=k,ra=float(s['ratio_jan2026']),A=float(s['assessed_at_sale']),t=(y-2026)*12+m-1,xy=M[k],P=float(s['price']),src=s['source'],note=s['note']))
def loo(T,test=None,train=None):
    out=collections.defaultdict(list)
    for g in RAD:
        v=[s for s in T if s['g']==g and (train is None or train(s))]; q=[s for s in T if s['g']==g and (test is None or test(s))]
        if len(v)<5 or not q: continue
        P=np.array([s['xy'] for s in v]); ra=np.array([s['ra'] for s in v]); cm=np.median(ra); ks=np.array([s['k'] for s in v]); tr=cKDTree(P)
        by=collections.defaultdict(list); [by[s['k']].append(i) for i,s in enumerate(v)]
        idx={id(s):i for i,s in enumerate(v)}
        for s in q:
            d,ii=tr.query(s['xy'],k=min(600 if g=='condo' else 80,len(v))); n=[(round(x,3),-v[j]['t'],j) for x,j in zip(np.atleast_1d(d),np.atleast_1d(ii)) if x<=RAD[g] and v[j]['k']!=s['k']]
            n=[j for *_,j in sorted(n)[:25]]; loc=np.median(ra[n]) if n else cm
            if len(n)<8: loc=len(n)/8*loc+(1-len(n)/8)*cm
            if g=='condo':
                u=[j for j in by[s['k']] if j!=idx.get(id(s))]
                if u: w=len(u)/(len(u)+3); loc=w*np.median(ra[u])+(1-w)*loc
            out[g].append((s['A']/loc,s['A']/s['ra'],s))
    return out
F=lambda x:sum(a for a,_,_ in x)/sum(b for _,b,_ in x)
def trim(x,k):
    r=np.log([b/a for a,b,_ in x]); q1,q3=np.percentile(r,[25,75]); i=q3-q1; return [z for z,v in zip(x,r) if q1-k*i<=v<=q3+k*i]
if __name__=='__main__':
    o=loo(T); rng=np.random.default_rng(1)
    print('group     n  est/price: all  [90% range]      trim3IQR  trim1.5IQR | median est/price')
    for g,x in o.items():
        b=[F([x[i] for i in rng.integers(0,len(x),len(x))]) for _ in range(1000)]
        print(f"{g:7}{len(x):5} {F(x):.3f} [{np.percentile(b,5):.3f}-{np.percentile(b,95):.3f}]  {F(trim(x,3)):.3f} ({len(x)-len(trim(x,3))} out)  {F(trim(x,1.5)):.3f} ({len(x)-len(trim(x,1.5))} out) | {np.median([a/b for a,b,_ in x]):.3f}")
    print('\nTime split: factor from sales before Jan 2024 (as history) and what sales since then show')
    a=loo([s for s in T if s['t']<-24]); b=loo(T,test=lambda s:s['t']>=-24,train=lambda s:s['t']<-24)
    for g in a:
        if g in b: print(g,len(a[g]),'before %.3f'%F(a[g]),'| after',len(b[g]),'%.3f'%F(b[g]),'trimmed %.3f'%F(trim(b[g],3)))
    print('\nBy price tier within group (est/price)')
    for g in('res','condo','com:m','com:s','apt'):
        x=sorted(o[g],key=lambda z:z[2]['A']); n=len(x)//5; print(g,'by assessment fifth',[round(F(x[i*n:(i+1)*n]),3) for i in range(5)])
    # effect on the class split
    rows=[r for r in L.values() if r['status']=='rated']; f=float
    nb=np.array([f(r['assessed_before_reval']) for r in rows]); after=nb*(1+np.array([f(r['bill_change_pct']) for r in rows])/100); gg=np.array([r['comp_group'] for r in rows]); ty=np.array([r['type'] for r in rows]); fin=np.array([abs(f(r['assessed_before_reval'])-f(r['assessed_2026']))>1 for r in rows])
    TY=['House (1-4 family)','Condo building','Apartment building','Commercial / industrial','Vacant land']
    def split(fac):
        m=after*np.array([1 if x else fac.get(a,1) for a,x in zip(gg,fin)]); m*=nb.sum()/m.sum(); return [100*(m[ty==t].sum()/nb[ty==t].sum()-1) for t in TY]
    def w(x):   # composition: est/price by assessment fifth, weighted by where the taxed stock's assessments sit
        g=x[0][2]['g']; A=np.array([z[2]['A'] for z in x]); e=np.array([z[0] for z in x]); p=np.array([z[1] for z in x])
        q=np.quantile(A,[.2,.4,.6,.8]); b=np.digitize(A,q); pop=np.array([f(r['assessed_2026']) for r in rows if r['comp_group']==g and not g=='condo']); 
        if g=='condo': return F(x)
        pb=np.digitize(pop,q); W_=[pop[pb==i].sum() for i in range(5)]; return sum(W_)/sum(W_[i]*(p[b==i].sum()/e[b==i].sum()) for i in range(5))
    print('\ncomposition-weighted est/price',{g:round(w(o[g]),3) for g in('res','apt','com:s','com:m')})
    sm=('res','condo','apt','com:s'); show=lambda t,fc:print(f'{t:62}',' '.join(f'{v:+6.1f}' for v in split(fc)))
    print(' '*62,[t[:9] for t in TY]); show('model',{})
    show('houses, condos, apt, small comm: sum/sum',{g:1/F(o[g]) for g in sm}); show('  same, trimmed 3 IQR',{g:1/F(trim(o[g],3)) for g in sm}); show('  same, composition weighted',{g:1/w(o[g]) for g in sm})
    show('+ mid commercial, all sales',{g:1/F(o[g]) for g in sm+('com:m',)}); show('+ mid commercial, trimmed 1.5 IQR',{**{g:1/F(o[g]) for g in sm},'com:m':1/F(trim(o['com:m'],1.5))})
    rd=lambda s:'redevel' in s['note'].lower() or 'canal crossing' in s['note'].lower() or 'zoned for' in s['note'].lower()
    x=[z for z in o['com:m'] if z[2]['src']!='news']; print('mid commercial w/o hand-added sales',len(x),round(F(x),3)); show('+ mid commercial without hand-added',{**{g:1/F(o[g]) for g in sm},'com:m':1/F(x)})
    show('all groups',{g:1/F(o[g]) for g in o})
    Z=[]
    for _ in range(1500): Z.append(split({g:1/F([o[g][i] for i in rng.integers(0,len(o[g]),len(o[g]))]) for g in sm}))
    print('90% range, four well-sampled groups',np.round(np.percentile(Z,[5,50,95],axis=0),1).tolist())

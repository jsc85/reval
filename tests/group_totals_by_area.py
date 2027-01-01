import contextlib,io,collections,numpy as np,json
import group_totals_test as G
T=G.T; o=G.loo(T); F=G.F; L=G.L; rng=np.random.default_rng(2)
Z={'07302':'Downtown 07302','07310':'Downtown 07302','07311':'Downtown 07302'}
hood=json.load(open(G.W+'core/out/lot_hood.json')); ren=json.load(open(G.W+'core/out/hood_rename.json'))
wd=lambda s:L.get(s['k'],{}).get('ward') or '?'
zp=lambda s:(lambda z:Z.get(z,z))(L.get(s['k'],{}).get('zip') or '?')
hd=lambda s:L.get(s['k'],{}).get('neighborhood') or ren.get(hood.get(s['k']),hood.get(s['k'])) or '?'
def ci(x): return np.percentile([F([x[i] for i in rng.integers(0,len(x),len(x))]) for _ in range(600)],[5,95])
def het(x,key,minn):
    g=collections.defaultdict(list); [g[key(z[2])].append(z) for z in x]; g={k:v for k,v in g.items() if len(v)>=minn and k!='?'}
    e=[];s=[]
    for k,v in g.items(): lo,hi=ci(v); e.append(F(v)); s.append((hi-lo)/3.29)
    e=np.array(e);s=np.array(s);w=1/s**2;m=(w*e).sum()/w.sum();Q=(w*(e-m)**2).sum();t2=max(0,(Q-len(e)+1)/(w.sum()-(w**2).sum()/w.sum())); return g,Q,len(e)-1,t2**.5
for q,n in(('res','houses'),('condo','condos'),('apt','apartments <$10M'),('com:s','small commercial')):
    print('\n==',n,'citywide %.3f'%F(o[q]))
    for lab,key,mn in(('ward',wd,20),('zip',zp,20),('neighborhood',hd,40)):
        g,Q,df,t=het(o[q],key,mn); print(f' by {lab}: spread beyond chance (sd) {t:.3f}; Q {Q:.1f} vs {df}')
        if lab!='neighborhood': print('   ',' | '.join(f"{k} n{len(v)} {F(v):.3f} [{ci(v)[0]:.2f}-{ci(v)[1]:.2f}]" for k,v in sorted(g.items())))
        else: print('    furthest:',' | '.join(f"{k} n{len(v)} {F(v):.3f}" for k,v in sorted(g.items(),key=lambda z:-abs(F(z[1])-F(o[q])))[:8]))
# does a regional factor learned on earlier sales beat one citywide factor on later sales?
print('\nLater-sales test: factor learned from sales before mid-2024, checked on sales since')
for q in('res','condo'):
    a=G.loo([s for s in T if s['t']<-18 and s['g']==q])[q]; b=G.loo(T,test=lambda s:s['t']>=-18,train=lambda s:s['t']<-18)[q]
    fc=F(a); print(q,'later sales',len(b),'no factor: total error %.1f%%'%(100*(F(b)-1)),'citywide factor %.1f%%'%(100*(F(b)/fc-1)))
    for lab,key,mn in(('ward',wd,20),('zip',zp,20),('neighborhood',hd,40)):
        g,Q,df,t=het(a,key,mn); fac={}
        for k,v in g.items(): lo,hi=ci(v); s2=((hi-lo)/3.29)**2; fac[k]=fc+(F(v)-fc)*(t*t/(t*t+s2) if t else 0)
        h=collections.defaultdict(list); [h[key(z[2])].append(z) for z in b]; h={k:v for k,v in h.items() if len(v)>=15 and k!='?'}
        W=[sum(p for _,p,_ in v) for v in h.values()]
        er=lambda f:np.average([abs(F(v)/f(k)-1) for k,v in h.items()],weights=W)
        print(f'   {lab:13} average error in a region\'s total: none {100*er(lambda k:1):.1f}%  citywide factor {100*er(lambda k:fc):.1f}%  regional factors {100*er(lambda k:fac.get(k,fc)):.1f}%  ({len(h)} areas)')

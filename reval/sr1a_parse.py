"""Parse the State SR-1A sales files (NJ Division of Taxation, statewide fixed-width deed records) for Jersey City (0906).
Usage: python3 sr1a_parse.py DIR   where DIR holds Sales2020.txt ... Sales2026.txt (each file's own year, from
https://www.nj.gov/treasury/taxation/lpt/statdata.shtml). Writes sr1a_work/jc_sales.json next to this script."""
import os,json,collections,sys
HERE=os.path.dirname(os.path.abspath(__file__))
BASE=sys.argv[1] if len(sys.argv)>1 else os.path.join(HERE,'sr1a_raw')
def _f(y):
    for p in (os.path.join(BASE,f'Sales{y}.txt'),os.path.join(BASE,f'y{y}',f'Sales{y}.txt')):
        if os.path.exists(p): return p
    sys.exit(f'missing Sales{y}.txt in {BASE}')
FILES=[(y,_f(y)) for y in (2026,2020,2021,2022,2023,2024,2025)]
def g(l,a,b): return l[a-1:b]
out=[]; c=collections.Counter()
for FY,F in FILES:
  with open(F,encoding='latin-1') as f:
    for l in f:
        l=l.rstrip('\n')
        if g(l,1,4)!='0906': continue
        def num(a,b):
            s=g(l,a,b).strip(); return int(s) if s.isdigit() else 0
        rec=dict(un=g(l,34,34), nu=g(l,35,37).strip(), rep=num(38,46), ver=num(47,55), land=num(56,64), bldg=num(65,73), tot=num(74,82),
                 loc=g(l,298,322).strip(), deed=g(l,339,344), rec_date=g(l,345,350), block=g(l,351,355).strip(), bsuf=g(l,356,359).strip(),
                 lot=g(l,360,364).strip(), lsuf=g(l,365,368).strip(), etc=g(l,369,369), qual=g(l,620,624).strip(), year=g(l,625,626),
                 cls=g(l,627,628).strip(), c4=g(l,629,631).strip(), anu=g(l,638,640).strip(), condo=g(l,649,649), appeal=g(l,650,650),
                 yb=g(l,652,655).strip(), sfla=num(656,662), grantee=g(l,204,238).strip(), grantor=g(l,110,144).strip(),
                 addl=[(g(l,370+50*i,378+50*i).strip(), g(l,379+50*i,387+50*i).strip(), g(l,388+50*i,392+50*i).strip(), int(g(l,411+50*i,419+50*i)) if g(l,411+50*i,419+50*i).strip().isdigit() else 0) for i in range(5) if g(l,370+50*i,378+50*i).strip().strip('0')])   # 2020-2024 files pad empty slots with zeros
        if FY <= 2024:
            # The 2020-2024 files (checked Oct 28 for 2020 and 2021: same 664-character records) order the main lot's assessment fields land, TOTAL, improvements (the 2025+
            # files: land, improvements, total). Their additional-lot fields sit where the 2025+ files have them, with the
            # total at the same place (Dec 13, 2026: land + improvements = total on 355 of 357 additional lots; until
            # then these deeds were marked unknown and skipped). A lot whose fields don't add up stays unknown.
            rec['tot'], rec['bldg'] = num(65,73), num(74,82)
            def _ok(i):
                a_, b_, t_ = (g(l,393+50*i,401+50*i), g(l,402+50*i,410+50*i), g(l,411+50*i,419+50*i))
                return all(x.strip().isdigit() for x in (a_, b_, t_)) and int(a_) + int(b_) == int(t_)
            _idx = [i for i in range(5) if g(l,370+50*i,378+50*i).strip()]
            if any(not _ok(i) for i in _idx if g(l,370+50*i,378+50*i).strip().strip('0')): rec['addl_unknown'] = True; rec['addl'] = []
        rec['file']=FY; out.append(rec); c[(rec['un'],rec['cls'])]+=1
json.dump(out,open(os.path.join(HERE,'sr1a_work','jc_sales.json'),'w'))
print(len(out)); print(sorted(c.items(),key=lambda t:-t[1])[:20])
yrs=collections.Counter(r['deed'][4:6] for r in out); print(sorted(yrs.items()))

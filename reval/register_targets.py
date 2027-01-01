import csv,pickle,collections,re
R={r['block_lot']:r for r in csv.DictReader(open('maynard/core/out/reval_lots.csv'))}
L={r['block_lot']:r for r in csv.DictReader(open('share/jc_population_handoff/jc_lots.csv'))}
P=pickle.load(open('/tmp/claude-0/-home-claude/2674efc4-4a2d-52f8-9902-dcdf3911bc1f/scratchpad/rs/all.pkl','rb'))
big=pickle.load(open('scratch/reg.pkl','rb'))[1]
def kp(b,s):
  b=b.strip().lstrip('0') or '0'; s=s.strip(); return b+('.'+s if s.strip('0') else '')
D=collections.defaultdict(dict); mx=''
for y in P:
  for r in P[y]:
    if r['dist']!='0906': continue
    mx=max(mx,r['rec'])
    if r['qual']: continue
    D[kp(r['block'],r['bsuf'])+'-'+kp(r['lot'],r['lsuf'])][(r['deed'],r['price'],r['nu'])]=r
print('latest recording date in State files',mx)
dt=lambda d:f"20{d[:2]}-{d[2:4]}-{d[4:]}"
CODE={'03':'affiliated parties','04':'convenience','05':'outside sampling period','06':'split-off','10':'executor','14':'code 14','15':'government','24':'zoning/approvals','25':'price $100 or less',"26":"not arm's length",'02':'love and affection','33':'exempt/abated'}
rows=[]
for k in big:
  r=R[k]; l=L.get(k,{}); y=(l.get('year_built_filled') or l.get('year_built') or '')[:4]; yb=int(y) if y.isdigit() else 0
  ds=sorted(D.get(k,{}).values(),key=lambda x:x['deed']); last=ds[-1] if ds else None
  ok=[x for x in ds if int('20'+x['deed'][:2])>=yb]
  nom=[x for x in ok if x['price']<=1000]; pr=[x for x in ok if x['price']>=1e6]
  if nom: t,x,why='A',nom[-1],'Deed at $10 or less: read the deed and any mortgage recorded with it to see whether it was a sale'
  elif pr: t,x,why='B',pr[-1],'Priced deed the model leaves out: read it to see what was sold, and whether other lots or an assumed loan were included'
  else: t,x,why='C',last,'No sale on file: search for deeds, mortgages, assignments or leases since Jan 1, 2019'
  if t=='A' and x['deed']>='230101' and x['nu'] in('25','14','04'): t='A1'
  elif t=='A': t='A2'
  o=re.split(r'\s*(?:%|C/O:?)\s*',l.get('owner',''))[0].strip(' ,')
  rows.append(dict(priority=t,block_lot=k,address=r['address'],property_type=r['type'],homes=r['homes'],year_built=yb or '',owner_on_tax_list=o,assessed_2026=int(float(r['assessed_2026'])),model_value_jan2026=int(float(r['est_market_jan2026'] or 0)),
   last_deed_date=dt(x['deed']) if x else '',last_deed_recorded=dt(x['rec']) if x else '',last_deed_price=x['price'] if x else '',state_code=(x['nu']+' '+CODE.get(x['nu'],'')).strip() if x else '',deed_book=(x['bookpage'].split()[0][-4:].lstrip('0') if x and x['bookpage'].split() else ''),deed_page=(x['bookpage'].split()[-1].lstrip('0') if x and len(x['bookpage'].split())>1 else ''),what_to_do=why,
   **{c:'' for c in ['found_doc_type','found_doc_number','found_date','found_from','found_to','found_deed_price','found_mortgage_amount','found_lender','loan_assumed_y_n','other_lots_on_deed','is_it_a_sale','notes']}))
for r in rows: 
  r['priority']={'A1':1,'A2':2,'C':3,'B':4}[r['priority']]
  if r['owner_on_tax_list'].startswith(('CIASULLI,','WESSON,')): r['owner_on_tax_list']='(individual)'
  r['owner_on_tax_list']=re.split(r'C/0',r['owner_on_tax_list'])[0]
rows.sort(key=lambda r:(r['priority'],-r['assessed_2026']))
c=collections.Counter(r['priority'] for r in rows); print(c,len(rows)); print(sum(not r['owner_on_tax_list'] for r in rows),'blank owners')
print(sorted({r['owner_on_tax_list'] for r in rows if not re.search(r'LLC|L\.L|INC|CORP|LP|L\.P|CO\b|ASSOC|TRUST|PARTN|LTD|REALTY|URBAN|OWNER',r['owner_on_tax_list'])}))
for r in rows:
  if r['priority']==1: print(r['address'],r['last_deed_recorded'],r['deed_book'],r['deed_page'])
print([ (x['rec'],x['bookpage']) for x in list(D['11605-1'].values())])
w=csv.DictWriter(open('/mnt/user-data/outputs/register_search/register_search_targets.csv','w',newline=''),rows[0].keys()); w.writeheader(); w.writerows(rows)

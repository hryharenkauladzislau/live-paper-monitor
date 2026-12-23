from decimal import Decimal as D, ROUND_DOWN
from fees import charge
from marathon import signals
import json
def check(mode,p,b,lp,lb,r):
 if r is None or lp is None:return
 p,b=D(str(p)),D(str(b))
 if min(p,b)<=1 or not 0<=r<=1:return
 u=D(100) if mode=='fixed' else D(str(round(200*float(b)/(float(p)+float(b)),2)))
 v=200-u
 if min(u,v)<=0 or D(str(lp))<u or (lb is not None and D(str(lb))<v):return
 fee=charge(u,p,r)
 floor=lambda n:n.quantize(D('.01'),rounding=ROUND_DOWN)
 x,y=floor(u*p)-200-fee,floor(v*b)-200-fee
 if min(x,y)<D('.01'):return
 return tuple(map(float,(u,v,fee,x,y)))
def init(db):
 db.executescript('''
 create table if not exists tariffs(id text primary key,market text,rate real);
 create table if not exists filtered(source text,id text,side text,mode text,t real,p real,b real,u real,v real,fee real,poly_net real,book_net real,active int,unique(source,id,side,mode,t));
 create table if not exists gate_start(t real);
 ''')
def apply(db,events,t,rates,source):
 seen=set()
 for e in events:
  for i,s,other,p,b,lp,lb,tp,tb in signals(e,t):
   for mode in ('fixed','balanced'):
    result=check(mode,p,b,lp,lb,rates.get(i))
    if not result:continue
    key=(i,s,mode)
    seen.add(key)
    if not db.execute('select 1 from filtered where source=? and id=? and side=? and mode=? and active',(source,*key)).fetchone():
     db.execute('insert or ignore into filtered values(?,?,?,?,?,?,?,?,?,?,?,?,1)',(source,*key,t,p,b,*result))
 for key in list(db.execute('select id,side,mode from filtered where source=? and mode!="dynamic" and active',(source,))):
  if key not in seen:db.execute('update filtered set active=0 where source=? and id=? and side=? and mode=?',(source,*key))
def replay(db):
 if db.execute('select count(*) from gate_start').fetchone()[0]:return
 rates=dict(db.execute('select id,rate from tariffs'))
 with db:
  for t,body in db.execute('select t,body from snapshots order by t'):
   apply(db,json.loads(body),t,rates,'replay')
  db.execute('update filtered set active=0 where source="replay"')
  db.execute("insert into gate_start values(unixepoch())")
 print('raw episodes, missing rates',db.execute('select count(*),count(*)-count(rate) from pairs left join tariffs using(id)').fetchone(),flush=True)
def summary(db):
 for mode in ('fixed','balanced'):
  for source in ('replay','live'):
   z=db.execute("""select count(*),count(distinct f.id),count(winner),round(sum(case when winner is null then null when winner=f.side then poly_net else book_net end),5),min(min(poly_net,book_net))
     from filtered f left join (select id,max(winner) winner from pairs group by id) using(id) where mode=? and source=?""",(mode,source)).fetchone()
   print('FILTER',mode,source,'accepted,markets,settled,net,min',z,flush=True)

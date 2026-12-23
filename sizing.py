import duration
import json,sqlite3
from decimal import Decimal as D, ROUND_DOWN, ROUND_UP, ROUND_HALF_UP
def down(x):return x.quantize(D('.01'),rounding=ROUND_DOWN)
def size(levels,b,r,limit=None):
 if r is None or not 0<=r<=1 or b<=1:return
 b=D(str(b));r=D(str(r))
 shares=cost=fee=D(0);best=None
 for index,(price,count) in enumerate(levels,1):
  p,n=D(str(price)),D(str(count))
  if not 0<p<1 or n<=0:return
  f=r*p*(1-p)
  if p+f+1/b>=1:break
  available=min(n,(200-cost-fee-shares/b)/(p+f+1/b))
  if limit is not None:available=min(available,D(str(limit))*b-shares)
  if available<=0:break
  top=down(available)
  for delta in (0,1,2,3,4,5):
   q=top-D(delta)/100
   if q<=0:continue
   total=shares+q
   u=(cost+p*q).quantize(D('.01'),rounding=ROUND_UP)
   tax=fee+(q*f).quantize(D('.00001'),rounding=ROUND_HALF_UP)
   for v in (down(total/b),down(total/b)+D('.01')):
    spend=u+v+tax
    if spend>200 or min(u,v)<1 or (limit is not None and v>D(str(limit))):continue
    x=down(total)-spend;y=down(v*b)-spend
    if min(x,y)>=D('.01') and (best is None or min(x,y)>min(best[3],best[4])):
     best=(u,v,tax,x,y,index,total)
  if available<n:break
  cost+=p*n;shares+=n;fee+=(n*f).quantize(D('.00001'),rounding=ROUND_HALF_UP)
 return tuple(map(float,best)) if best else None

def schema(db):
 duration.init(db)
 db.executescript('''
 create table if not exists observed(id text,side text,mode text,t real,last_seen real,samples integer,primary key(id,side,mode,t));
 create table if not exists fills(id text,side text,t real,levels integer,shares real,book text);
 create table if not exists availability(t real,matched integer,books integer);
 create view if not exists daily as
 with outcomes as (select id,max(winner) winner from pairs group by id),
 base as (select f.*,date(f.t,'unixepoch','+3 hours') day,substr(f.id,1,instr(f.id,':')-1) event,
 o.last_seen-f.t duration,o.samples,winner,
 case when winner is null then null when winner=f.side then poly_net else book_net end pnl
 from filtered f left join observed o using(id,side,mode,t) left join outcomes using(id) where source='live')
 select day,mode,count(*) entries,count(distinct event) matches,count(distinct id) markets,count(pnl) settled,
 round(sum(case when pnl is not null then u+v+fee end),2) turnover,round(sum(pnl),5) net,
 round(100*sum(pnl)/sum(case when pnl is not null then u+v+fee end),3) roi,
 round(avg(duration),1) seconds,count(duration) timed,round(min(min(poly_net,book_net)),5) worst
 from base group by day,mode;
 ''')
def daily(db):
 for row in db.execute('select * from daily order by day desc,mode limit 6'):
  print('DAY entries/matches/markets/settled/spend/net/roi/seconds/timed/min',*row,flush=True)
def observe(db,poly,events,t,rates):
 from marathon import signals
 values={}
 from marathon import stamp
 for e in events:
  pm,bk=e['bookmakers']
  polybook=pm['markets'][0];book=bk['markets'][0]
  odds={z['name']:z.get('price') for z in book['outcomes']}
  for z in polybook['outcomes']:
   side=z['name'];price=z.get('price');i=e['id']
   other=e['away_team'] if e['home_team']==side else e['home_team']
   b=odds.get(other)
   fresh=all(-0.001<=t-stamp(m['last_update'])<=15 for m in (polybook,book))
   reason='stale' if not fresh else 'missing' if not price or not b else 'unknown_fee' if rates.get(i) is None else 'no_edge' if 1/price+1/b>=1 else 'depth'
   values[i,side]=(b,1/price if price else None,0 if reason=='no_edge' else None,reason)
 seen=set();books=0;counts=dict(raw=0,depth=0,unknown_fee=0,fee=0,size=0,passable=0)
 for e in events:
  for i,s,other,p,b,lp,lb,tp,tb in signals(e,t):
   if values[i,s][3]=='stale':continue
   counts["raw"]+=1
   rows=list(poly.execute('select body from depth where id=? and side=? and ts between ? and ?',(i,s,t-60,t+1)))
   if len(rows)!=1:continue
   levels=json.loads(rows[0][0])
   if not levels or abs(1/p-levels[0][0])>1e-8:continue
   books+=1
   z=size(levels,b,rates.get(i),lb)
   if not z:
    rate=rates.get(i)
    if rate is None:counts["unknown_fee"]+=1
    elif (1+rate*(1-1/p))/p+1/b>=1:
     counts["fee"]+=1;values[i,s]=(b,1/p,0,"fee")
    else:counts["size"]+=1
    continue
   counts["passable"]+=1
   u,v,tax,x,y,k,q=z
   values[i,s]=(b,1/p,100*min(x,y)/(u+v+tax),'positive')
   seen.add((i,s))
   if not db.execute("select 1 from filtered where source='live' and mode='dynamic' and active=1 and id=? and side=?",(i,s)).fetchone():
    db.execute("insert into filtered values('live',?,?,'dynamic',?,?,?,?,?,?,?,?,1)",(i,s,t,q/u,b,u,v,tax,x,y))
    db.execute("insert into fills values(?,?,?,?,?,?)",(i,s,t,k,q,json.dumps(levels[:int(k)])))
    print('PAPER',i,'levels',k,'net both',x,y,flush=True)
 duration.tick(db,t,values)
 for i,s in list(db.execute("select id,side from filtered where source='live' and mode='dynamic' and active=1")):
  if (i,s) not in seen:db.execute("update filtered set active=0 where id=? and side=? and mode='dynamic'",(i,s))
 db.execute("insert into observed select id,side,mode,t,?,1 from filtered where source='live' and active=1 and t>=? on conflict(id,side,mode,t) do update set last_seen=excluded.last_seen,samples=samples+1",(t,t-86400))
 counts['depth']=counts['raw']-books
 if counts['raw']:print('AUDIT observations',counts,flush=True)
 db.execute('insert into availability values(?,?,?)',(t,len(events),books))

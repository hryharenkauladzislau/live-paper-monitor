import sqlite3,json,time,os
from datetime import datetime
from urllib.request import urlopen
from decimal import Decimal as D, ROUND_DOWN,ROUND_UP,ROUND_HALF_UP
def floor(x):return x.quantize(D('.01'),rounding=ROUND_DOWN)
def dec(x):return D(str(x))
def sized(levels,b,r,cap,equal):
 b,r=dec(b),dec(r)
 best=None;cost=fee=shares=D(0)
 for price,n in levels:
  p=dec(price);n=dec(n)
  f=p*(1-p)*r
  if p+f+1/b>=1 and not equal:break
  q=min(n,(cap-cost-fee)/(p+f))
  if not equal:q=min(q,cap*b-shares)
  if q<=0:break
  for delta in range(10):
   take=floor(q)-D(delta)/100
   if take<=0:continue
   u=(cost+take*p).quantize(D('.01'),rounding=ROUND_UP)
   tax=fee+(take*f).quantize(D('.00001'),rounding=ROUND_HALF_UP)
   gross=shares+take
   for v in ([D(cap)] if equal else [floor(gross/b),floor(gross/b)+D('.01')]):
    if min(u,v)<1 or u+tax>cap or v>cap:continue
    if equal and cap-u-tax>D('.02'):continue
    x=floor(gross)-u-tax-v;y=floor(v*b)-u-tax-v
    if min(x,y)>=D('.01') and (best is None or min(x,y)>min(best[3:])):
     best=(u,v,tax,x,y)
  if q<n:break
  shares+=n;cost+=n*p;fee+=(n*f).quantize(D('.00001'),rounding=ROUND_HALF_UP)
 return best
def replay(rows,bank,cap,slots,mode):
 a=b=D(bank);pending=[];log=[]
 def release(t):
  nonlocal a,b
  for z in sorted(pending[:],key=lambda x:x[0]):
   end,i,pm,book,paid=z
   if end<=t:
    a+=pm;b+=book;pending.remove(z)
    log.append([end,i,'paid',pm,book,a,b,pm+book-paid])
 for z in rows:
  i,t,w,side,closed,terms,depth,bk,rate=z
  release(t)
  if mode!='original':
   terms=sized(depth,bk,rate,cap,mode=='equal') if rate is not None else None
  if terms is None:log.append([t,i,'no_size']);continue
  u,v,f,x,y=terms
  reason='slots' if len(pending)>=slots else 'poly' if a<u+f else 'book' if b<v else ''
  if reason:log.append([t,i,reason]);continue
  a-=u+f;b-=v
  log.append([t,i,'open',u+f,v,a,b])
  total=u+f+v
  pending.append((closed if w and closed else 10**12,i,total+x if w==side else D(0),total+y if w and w!=side else D(0),total))
 release(time.time())
 locked=sum(z[4] for z in pending)
 return dict(freePoly=a,freeBK=b,locked=locked,pnl=a+b+locked-2*bank,opens=sum(z[2]=='open' for z in log),paid=sum(z[2]=='paid' for z in log)),log
def process(path,venue=None):
 db=sqlite3.connect(path,timeout=10)
 db.executescript('''create table if not exists settlement_seen(id text primary key,t real,src text);
 create table if not exists wallets(scenario text primary key,summary text,ledger text);
 create table if not exists bothbooks(id text,mode text,t real,body text,primary key(id,mode));''')
 rows=[]
 tagged=[]
 conflicts=set()
 if os.path.isfile('review.db'):
  from review import FILES
  with sqlite3.connect('file:review.db?mode=ro',uri=True) as a:
   if a.execute("select 1 from sqlite_master where name='results'").fetchone():
    conflicts={i for site,i in a.execute("select site,id from results where status='conflict'") if FILES.get(site)==path}
 for i,side,t,u,v,fee,x,y,b,other,r,market,winner,book,shares,confirm in list(db.execute("""select v.id,v.side,v.confirmed,v.stake,v.other,v.fee,v.pnet,v.bnet,f.b,
 (select other from pairs where id=v.id and side=v.side limit 1),rate,market,(select max(winner) from pairs where id=v.id),g.book,g.shares,c.body
 from verified v join filtered f on f.id=v.id and f.mode=v.mode and f.side=v.side and f.t=v.first and f.source='live'
 join fills g on g.id=v.id and g.side=v.side and g.t=v.first left join tariffs on tariffs.id=v.id
 left join bothbooks c on c.id=v.id and c.mode=v.mode where v.mode='dynamic' order by v.confirmed""")):
  if i in conflicts:winner=None
  rec=db.execute('select t from settlement_seen where id=?',(i,)).fetchone()
  if winner and not rec:
   closed=time.time();src='observed'
   try:
    with urlopen('https://gamma-api.polymarket.com/markets/'+market,timeout=6) as h:m=json.load(h)
    stamp=datetime.fromisoformat(m['closedTime'].replace('Z','+00:00')).timestamp()
    if t<stamp<=closed:closed=stamp;src='closedTime'
   except Exception:pass
   with db:db.execute('insert or ignore into settlement_seen values(?,?,?)',(i,closed,src))
   rec=(closed,)
  depth=[];left=dec(shares);avail=dict(json.loads(confirm)) if confirm else {}
  for p,n in json.loads(book):
   amount=min(dec(n),dec(avail.get(p,0)) if confirm else left)
   if amount>0:depth.append([p,float(amount)])
   left-=amount
  terms=tuple(map(dec,(u,v,fee,x,y)))
  rows.append((i,t,winner,side,rec[0] if rec else None,terms,depth,b,r))
  tagged.append(((venue or "Marathon") if path=="comparison.db" else (venue or "Maxline"),rows[-1],other,bool(confirm)))
  print('BET',path,json.dumps([i,side,other,int(t),u,v,fee,b,x,y,winner,int(rec[0]) if rec else None,bool(confirm)],ensure_ascii=False),flush=True)
 if venue:
  db.close();return tagged
 for bank,cap,slots in [(200,200,1),(1000,200,5)]:
  for mode in ('original','equal','scaled'):
   info,log=replay(rows,bank,cap,slots,mode)
   name=mode+str(bank)
   with db:db.execute('insert or replace into wallets values(?,?,?)',(name,json.dumps(info,default=str),json.dumps(log,default=str)))
   if rows:print('BANK',path,name,json.dumps(info,default=str),flush=True)
   if rows and mode=='original':print('SKIPS',bank,[(x[1],x[2]) for x in log if len(x)==3],flush=True)
 db.close()
 return tagged
if __name__=='__main__':
 while True:
  combined=[]
  complete=True
  for path in ('comparison.db','maxline.db'):
   if os.path.exists(path):
    try:combined.extend(process(path))
    except Exception as e:complete=False;print('wallet error',path,str(e),flush=True)
  try:
   import ledger
   if complete:ledger.report(combined)
  except Exception as e:print("FX error",repr(e),flush=True)
  time.sleep(120)

from verify import setup,show
from sizing import schema,daily
from filtering import init,summary
import sqlite3,json,time
from decimal import Decimal as D, ROUND_HALF_UP
from urllib.request import urlopen
def charge(u,p,r):
 return (D(str(u))*D(str(r))*(1-D(1)/D(str(p)))).quantize(D('.00001'),rounding=ROUND_HALF_UP)
def rate(m):
 if m.get('feesEnabled') is False:return 0
 f=m.get('feeSchedule') or {}
 if m.get('feesEnabled') is True and f.get('exponent')==1 and f.get('rate') is not None and 0<=float(f['rate'])<=1:return float(f['rate'])
def net(db):
 for mode in ('fixed','balanced'):
  n=missing=w=0
  gross=fees=D(0)
  for identity,side,p,b,lp,lb,winner,r in db.execute('select id,side,p,b,lp,lb,winner,rate from pairs left join tariffs using(id) where winner is not null'):
   u=100 if mode=='fixed' else round(200*b/(p+b),2)
   v=round(200-u,2)
   if lp is None or lp<u or (lb is not None and lb<v):continue
   if r is None:missing+=1;continue
   f=charge(u,p,r)
   g=D(str(round((u*p if side==winner else v*b)-200,2)))
   gross+=g;fees+=f;n+=1;w+=g>f
  print('NET',mode,'settled',n,'unknown',missing,'gross',gross,'fees',fees,'pnl',gross-fees,'roi%',round(100*(gross-fees)/(200*n+fees),3) if n else None,'positive',w,flush=True)
def run(path):
 from marathon import connect,report
 db=connect(path)
 db.execute('create table if not exists tariffs(id text primary key,market text,rate real)')
 poly=sqlite3.connect('file:poly.db?mode=ro',uri=True)
 end=(float('inf') if __import__('os').getenv('PAPER_CONTINUOUS')=='1' else sqlite3.connect('day.db').execute('select start+2678400 from run').fetchone()[0])
 while True:
  for identity, in list(db.execute('select distinct id from pairs left join tariffs using(id) where winner is null or rate is null')):
   slug,period=identity.rsplit(':',1)
   keys=list(poly.execute('select distinct market from tokens where event=? and period=?',(slug,period)))
   if len(keys)!=1:continue
   try:
    market=keys[0][0]
    with urlopen('https://gamma-api.polymarket.com/markets/'+market,timeout=15) as f:m=json.load(f)
    if str(m['id'])!=market:continue
    r=rate(m)
    print('fee rate',market,r,flush=True)
    if r is not None:
     with db:db.execute('insert or replace into tariffs values(?,?,?)',(identity,market,r))
    if not m.get('closed') or m.get('umaResolutionStatus') not in (None,'resolved'):continue
    prices=list(map(float,json.loads(m['outcomePrices'])))
    if sorted(prices)!=[0,1]:continue
    name=json.loads(m['outcomes'])[prices.index(1)]
    with db:db.execute('update pairs set winner=? where id=? and ? in (side,other)',(name,identity,name))
   except Exception as exc:print(type(exc).__name__)
  init(db);schema(db);setup(db);print(path,'summary');show(db)
  return
if __name__=='__main__':
 import glob
 while True:
  for path in glob.glob('feed_*.db')+glob.glob('onewin.db'):
   try:run(path)
   except Exception as exc:print(path,type(exc).__name__)
  time.sleep(120)

from decimal import Decimal as D, ROUND_DOWN
from collections import Counter
import time,os,json,sqlite3
def down(x):return x.quantize(D('.01'),rounding=ROUND_DOWN)
def run(rows,bank,cap,slots,fx,books):
 cash={'PM':D(bank),**{k:down(bank*fx) for k in books}}
 initial=sum(v if k=='PM' else v/fx for k,v in cash.items())
 pending=[];seen=set();log=[];skip=Counter();locked=D(0);paid=0;worst=D(0)
 def settle(t):
  nonlocal locked,paid
  for item in sorted(pending[:],key=lambda z:z[0]):
   end,i,k,cost,pm,by=item
   if end>t:break
   cash['PM']+=pm;cash[k]+=by;locked-=cost;paid+=1
   pending.remove(item)
   log.append([end,i,k,'model_settlement',pm,by,pm+by/fx-cost,cash.copy()])
 for k,row,other,ok in sorted(rows,key=lambda z:z[1][1]):
  if k not in books:continue
  i,t,w,s,end,terms,depth,b,r=row
  settle(t)
  if i in seen:continue
  if not ok or not other or other==s or r is None:skip['missing_checks']+=1;continue
  if len(pending)>=slots:skip['slots']+=1;continue
  a=cash['PM'] if bank==200 else min(D(cap),cash['PM']);vmax=cash[k] if bank==200 else min(down(cap*fx),cash[k])
  if a<1 or vmax<fx:skip['PM' if a<1 else k]+=1;continue
  b=D(str(b));r=D(str(r));q=u=f=D(0);best=None
  for p,n in depth:
   p=D(str(p));n=D(str(n));fee=r*p*(1-p)
   if p+fee+1/b>=1:break
   size=min(n,(a-u-f)/(p+fee),vmax*b/fx-q)
   if size<=0:break
   for j in range(10):
    h=down(size)-D(j)/100
    if h<=0:break
    pm=(u+h*p).quantize(D('.01'),rounding='ROUND_UP')
    tax=f+(h*fee).quantize(D('.00001'),rounding='ROUND_HALF_UP')
    ret=down(q+h)
    for by in (down(ret*fx/b),down(ret*fx/b)+D('.01')):
     if pm+tax>a or by>vmax or by<fx or pm<1:continue
     cost=pm+tax+by/fx;out=down(by*b)
     edge=min(ret,out/fx)-cost
     if edge>=D('.01') and (not best or edge>best[0]):best=edge,pm+tax,by,cost,ret,out
   if size<n:break
   q+=n;u+=p*n;f+=(fee*n).quantize(D('.00001'),rounding='ROUND_HALF_UP')
  if not best:skip['size_or_margin']+=1;continue
  edge,pm,by,cost,ret,out=best
  cash['PM']-=pm;cash[k]-=by;locked+=cost;seen.add(i)
  worst=max(worst,pm,by/fx)
  log.append([t,i,k,'paper_pair',pm,by,ret-cost,out/fx-cost,cash.copy()])
  close=end if end and end>t and w in (s,other) else float('1e12')
  pending.append((close,i,k,cost,ret if w==s else D(0),out if w==other else D(0)))
 settle(time.time())
 free=sum(cash[k]/fx for k in books)
 return dict(rate=fx,free=cash,lockedUSD=max(D(0),locked),modelNet=(cash['PM']+free+locked-initial).quantize(D('.01'),rounding='ROUND_HALF_UP'),opened=len(seen),settled=paid,skips=dict(skip),maxSingleExposureUSD=worst),log
def report(rows):
 fx=D(os.getenv('BYN_PER_USD','3.00'))
 if not fx.is_finite() or fx<=0:raise ValueError('BYN_PER_USD')
 db=sqlite3.connect('portfolio.db')
 db.execute('create table if not exists scenarios(name text primary key,summary text,ledger text)')
 db.executescript("""
 create table if not exists receipts(pair_id text,venue text,leg text check(leg in ('PM','BK')),status text check(status in ('filled','partial','rejected','cancelled','pending')),spent text,payout text,ref text not null,primary key(pair_id,venue,leg));
 create view if not exists receipt_status as
 select pair_id,venue,case
 when sum(status='filled')=2 and count(distinct ref)=2 then 'both_filled'
 when sum(status in ('partial','filled'))>0 then 'exposed'
 when sum(status in ('cancelled','rejected'))=2 then 'no_fill'
 else 'unconfirmed' end state from receipts group by pair_id,venue;
 """)
 print('RECEIPTS',list(db.execute('select state,count(*) from receipt_status group by state')),flush=True)
 for books in [('Marathon',),('Maxline',),('Marathon','Maxline')]:
  for bank,cap,slots in [(200,200,1),(1000,200,5)]:
   info,log=run(rows,bank,cap,slots,fx,books)
   name='+'.join(books)+'-'+str(bank)+'@'+str(fx)
   data=json.dumps(info,default=str)
   with db:db.execute('insert or replace into scenarios values(?,?,?)',(name,data,json.dumps(log,default=str)))
   print('PAPER_FX',name,data,flush=True)
 db.close()

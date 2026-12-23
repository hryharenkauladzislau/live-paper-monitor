from decimal import Decimal
import os,tempfile,sqlite3,time
from publiclines import prepare,ingest
from venues import metrics,wallet
os.chdir(tempfile.mkdtemp())
p=sqlite3.connect(':memory:')
p.executescript("""create table tokens(sport,event,period,side,opponent,start); create table depth(id,side,body,ts);create table live_rates(id,ts,rate);
insert into tokens values('tennis','test','match','A','B',null);""")
t=time.time()-60
for k in ('Shuffle','Stake'):
 db=prepare(k)
 for s in (t,t+5):
  p.execute("delete from depth");p.execute("delete from live_rates")
  p.execute("insert into depth values('test:match','A','[[0.45,400]]',?)",(s,))
  p.execute("insert into live_rates values('test:match',?,0.03)",(s,))
  assert ingest(db,p,k,'Tennis',[('A','B',1.8,2.1)],s)==1
 db.execute("insert into tariffs values('test:match','m',0.03)")
 db.execute("update pairs set winner='A'")
 db.execute('create table settlement_seen(id text primary key,t real,src text)')
 db.execute("insert into settlement_seen values('test:match',?,'test')",(t+10,));db.commit()
 rows=wallet.process('guest_'+k+'.db',k)
 for bank in [200,1000]:
  info,_=metrics(rows,k,bank,Decimal(1))
  print(info);assert info['settled']==1 and info['modelNet']>0
from publiclines import state
from coverage15 import collect
assert state('Suspended',[])=='suspension_visible'
assert state('Winner',[])=='no_valid_pair'
assert state('',[])=='unverified_page'
db.execute("attach database ':memory:' as g")
db.execute('create table g.snapshots(observed,site,sport,side,other)')
for ts in (t,t+5,t-999):
 db.execute("insert into g.snapshots values(?,'Stake','Tennis','A','B')",(ts,))
w=collect(db,'Stake',int(t)+10)
assert all(w[key]==1 for key in ['priced','events','markets','signals','verified']),w
assert collect(db,'Stake',int(t)+1000)['markets']==0
for site,table in [('Marathon','line'),('Maxline','mxline')]:
 db.execute('create table '+table+'(url,period,ts,p,q)')
 db.execute('insert into '+table+' values("url","match",?,2,2)',(t,))
 assert collect(db,site,int(t)+10)['priced']==1
a=sqlite3.connect('review.db')
a.execute("create table results(site,id,status)")
a.execute("insert into results values('Stake','test:match','conflict')");a.commit()
info,_=metrics(wallet.process('guest_Stake.db','Stake'),'Stake',200,Decimal(1))
assert info['settled']==0 and info['lockedUSD']>0

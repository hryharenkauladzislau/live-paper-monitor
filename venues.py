import duration
from coverage15 import collect
import os,time,json,sqlite3,glob
from decimal import Decimal as D
import ledger,wallet,one_result
def metrics(rows,k,bank,fx):
 info,log=ledger.run(rows,bank,200,1 if bank==200 else 5,fx,[k])
 paid={z[1]:z[6] for z in log if z[3]=='model_settlement'}
 spent=sum(z[4]+z[5]/fx for z in log if z[3]=='paper_pair' and z[1] in paid)
 info.update(turnoverUSD=round(spent,2),roi=round(100*sum(paid.values())/spent,3) if spent else None,winPct=round(100*sum(v>0 for v in paid.values())/len(paid),2) if paid else None)
 return info,log
def report(out,k,path,cutoff):
 if not os.path.exists(path):return
 if path.startswith('guest_'):one_result.run(path)
 db=sqlite3.connect(path,timeout=10)
 if k in ('Shuffle','Stake'):
  db.execute("attach database 'guestlines.db' as g")
  raw=db.execute("select count(*),max(observed) from (select sport,side,other,max(observed) observed from g.snapshots where site=? group by sport,side,other)",(k,)).fetchone()
 elif k in ('Marathon','Maxline'):
  table='line' if k=='Marathon' else 'mxline'
  raw=db.execute('select count(*),max(t) from (select url,period,max(ts) t from '+table+' where p>1 and q>1 group by url,period)').fetchone()
 else:raw=(None,None)
 pairs=db.execute("select count(distinct id) from pairs").fetchone()[0]
 matched=db.execute("select count(distinct json_extract(j.value,'$.id')) from snapshots s,json_each(s.body) j where s.body!='[]'").fetchone()[0]
 recent=collect(db,k,cutoff)
 if recent is not None:
  with out:out.execute('insert or replace into windows values(?,?,?)',(k,cutoff,json.dumps(recent)))
  print('WINDOW',k,cutoff,json.dumps(recent),flush=True)
 times=duration.report(db,cutoff) if db.execute("select 1 from sqlite_master where name='spans'").fetchone() else {}
 print('DURATION',k,json.dumps({z:times.get(z) for z in ['0','7']}),flush=True)
 db.close()
 rows=wallet.process(path,k)
 fx=D(os.getenv('BYN_PER_USD','3.00')) if k in ('Marathon','Maxline') else D(1)
 for bank in [200,1000]:
  info,log=metrics(rows,k,bank,fx)
  opened={z[1]:z for z in log if z[3]=='paper_pair'}
  waits=[z[0]-opened[z[1]][0] for z in log if z[3]=='model_settlement']
  info.update(times=times,meanHold=round(sum(waits)/len(waits)) if waits else None,openAge={i:round(cutoff-z[0]) for i,z in opened.items() if not any(a[1]==i and a[3]=='model_settlement' for a in log)})
  info.update(priced=raw[0],last=raw[1],matched=matched,candidates=pairs,checked=sum(bool(z[-1]) for z in rows))
  with out:out.execute('insert or replace into stats values(?,?,?,?,?,?)',(k,bank,str(fx),time.time(),json.dumps(info,default=str),json.dumps(log,default=str)))
  from tickets import tickets
  for a in tickets(log,info,{}):
   if 'profit' in a:print('SETTLED',k,bank,a['id'],a['pm'],a['bk'],a['payout'],a['profit'],a['winner'],flush=True)
  print('SUMMARY',json.dumps([k,bank,cutoff,{x:y for x,y in info.items() if x not in ('times','openAge')}],default=str),flush=True)
  print('VENUE',k,bank,raw[0],matched,pairs,info['checked'],info['opened'],info['settled'],info['modelNet'],info['roi'],flush=True)
if __name__=='__main__':
 out=sqlite3.connect('venues.db')
 out.execute('create table if not exists stats(site text,bank int,fx text,updated real,summary text,ledger text,primary key(site,bank,fx))')
 out.execute('create table if not exists windows(site text,cutoff integer,metrics text,primary key(site,cutoff))')
 while True:
  cutoff=int(time.time())
  paths={'Shuffle':'guest_Shuffle.db','Stake':'guest_Stake.db','Marathon':'comparison.db','Maxline':'maxline.db','1Win':'onewin.db'}
  for f in glob.glob('feed_*.db'):paths['API/'+bytes.fromhex(f[5:-3]).decode()]=f
  for k,path in paths.items():
   try:report(out,k,path,cutoff)
   except Exception as e:print('VENUE error',k,type(e).__name__,str(e)[:90])
  time.sleep(90)

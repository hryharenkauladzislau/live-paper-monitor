from collections import Counter
import statistics
GAP=9
def init(d):
 d.executescript("""
 create table if not exists ticks(id text,side text,t real,odd real,ask real,roi real,reason text,primary key(id,side,t));
 create table if not exists spans(id text,side text,threshold int,prior real,first real,last real,n int,peak real,after real,status text,primary key(id,side,threshold,first));
 create index if not exists open_span on spans(status);
 """)
def tick(d,t,values):
 active={(i,s,k):(first,last) for i,s,k,first,last in d.execute("select id,side,threshold,first,last from spans where status='live'")}
 for (i,s,k),(first,last) in active.items():
  v=values.get((i,s))
  state='gap' if t-last>GAP or t<=last else 'missing' if not v or v[2] is None else 'ended' if v[2]<=0 or v[2]<k else 'live'
  if state!='live':
   d.execute("update spans set status=?,after=? where id=? and side=? and threshold=? and first=?",(state,t if state=='ended' else None,i,s,k,first))
   continue
  d.execute('update spans set last=?,n=n+1,peak=max(peak,?) where id=? and side=? and threshold=? and first=?',(t,v[2],i,s,k,first))
 for (i,s),(b,p,r,reason) in values.items():
  if r is not None and r>0:
   prev=d.execute('select t,roi from ticks where id=? and side=? order by t desc limit 1',(i,s)).fetchone()
   for k in (0,7):
    if r<k:continue
    old=active.get((i,s,k))
    if old and 0<t-old[1]<=GAP:continue
    prior=prev[0] if prev and 0<t-prev[0]<=GAP and prev[1]!=None and (prev[1]<=0 or prev[1]<k) else None
    d.execute("insert or ignore into spans values(?,?,?,?,?,?,1,?,null,'live')",(i,s,k,prior,t,t,r))
  d.execute('insert or ignore into ticks values(?,?,?,?,?,?,?)',(i,s,t,b,p,r,reason))
def report(d,now):
 data={}
 for k in (0,7):
  spans=list(d.execute("select last-first,after-prior,n,case when status='live' and ?-last>? then 'gap' else status end from spans where threshold=?",(now,GAP,k)))
  lengths=[round(x,2) for x,y,n,state in spans if state=='ended' and y!=None]
  high=[round(y,2) for x,y,n,state in spans if state=='ended' and y!=None]
  data[str(k)]=dict(total=len(spans),bounded=len(high),median=[statistics.median(lengths),statistics.median(high)] if high else None,repeat=sum(n>1 for x,y,n,state in spans),maxSeen=round(max((x for x,y,n,state in spans),default=0),1),states=dict(Counter(v[3] for v in spans)))
 data['recent']=[list(z) for z in d.execute("select id,threshold,round(last-first,1),round(after-prior,1),n,round(peak,2),case when status='live' and ?-last>? then 'gap' else status end,first from spans order by first desc limit 15",(now,GAP))]
 data['reasons']=dict(d.execute("select reason,count(*) from ticks where t>? group by reason",(now-900,)))
 return data

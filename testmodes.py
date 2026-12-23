import os,tempfile,sqlite3,json,time
from decimal import Decimal as D
from datetime import datetime,timezone
from ledger import run
from tickets import tickets
from valpaper import scan,FILES
t=time.time()-100
def row(i):
 return ('Maxline',(str(i),t+i,'X','Y',t+60,None,[(.45,10000)],2,0),'X',True)
s,l=run([row(i) for i in range(6)],1000,200,5,D(3),['Maxline'])
assert s['opened']==5 and s['settled']==5 and s['skips']['slots']==1,s
v=tickets(l,s,{})
assert len(v)==5 and all(D(i['bk'])<=600 and D(i['pm'])<=200 for i in v)
assert D(v[-1]['before']['Maxline'])==3000 and D(v[-1]['deltaBK'])==600
s,l=run([row(i) for i in range(6)],200,200,1,D(3),['Maxline'])
assert s['opened']==1 and l[0][5]==600
os.chdir(tempfile.mkdtemp())
def iso(t):return datetime.fromtimestamp(t,timezone.utc).isoformat()
def book(a,b,t):return {'markets':[{'last_update':iso(t),'outcomes':[{'name':'A','price':a},{'name':'B','price':b}]}]}
for k,f in FILES.items():
 d=sqlite3.connect(f)
 d.execute('create table snapshots(t,body)')
 for i in range(4):
  now=t+i*4+(k=='Maxline')
  obj=dict(id='test:match',commence_time=iso(t-20),home_team='A',away_team='B',bookmakers=[book(1.98,1.98,now),book(2.2,1.75,now) if k=='Maxline' else book(1.9,1.9,now)])
  d.execute('insert into snapshots values(?,?)',(now,json.dumps([obj])))
 d.commit()
d=sqlite3.connect(':memory:')
scan(d);scan(d)
assert set(d.execute('select site,src,side from trials'))=={('Maxline','Stake','A'),('Maxline','Shuffle','A'),('Marathon','Maxline','B'),('Maxline','Polymarket','A'),('Maxline','Marathon','A')},list(d.execute('select * from trials'))
print('OK')

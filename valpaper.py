from valuebank import replay,SQL
from collections import Counter
import json,time,sqlite3,os
from datetime import datetime
from review import check,get
FILES={'Stake':'guest_Stake.db','Shuffle':'guest_Shuffle.db','Maxline':'maxline.db','Marathon':'comparison.db'}
def stamp(s):return datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def extract(t,e):
 try:
  pm,bk=[q['markets'][0] for q in e['bookmakers']]
  if not 0<=t-stamp(e['commence_time']):return
  ts=stamp(bk['last_update'])
  if not -.002<=t-ts<=6:return
  def prices(m):return {z['name']:float(z['price']) for z in m['outcomes'] if z.get('price') and 1<float(z['price'])<10000}
  b,p=prices(bk),prices(pm)
  if len(b)!=2 or set(b)!={e['home_team'],e['away_team']}:return
  norm=sum(1/x for x in b.values())
  if not .999<=norm<=1.30:return
  ref=None
  pt=stamp(pm['last_update'])
  if set(p)==set(b) and -.002<=t-pt<=15:
   spread=sum(1/o for o in p.values())-1
   if -1e-8<=spread<=.05:
    ref={name:1/o-spread/2 for name,o in p.items()}
  return e['id'],b,{name:1/o/norm for name,o in b.items()},ref,ts,pt
 except (KeyError,IndexError,ValueError,TypeError):return
def scan(db):
 db.executescript("""create table if not exists cursors_v2(k primary key,n);
 create table if not exists trials(site,src,id,side,other,t,odd,prob,edge,primary key(site,src,id));
 create table if not exists outcomes(id primary key,win,seen);
 create table if not exists samples(site,src,t,n,primary key(site,src));""")
 rows=[];ends={}
 for k,path in FILES.items():
  if not os.path.exists(path):continue
  start=(db.execute('select n from cursors_v2 where k=?',(k,)).fetchone() or (0,))[0]
  source=sqlite3.connect('file:'+path+'?mode=ro',uri=True)
  if not source.execute("select 1 from sqlite_master where name='snapshots'").fetchone():
   source.close();continue
  for n,t,body in source.execute('select rowid,t,body from snapshots where rowid>? order by rowid',(max(0,start-24),)):
   ends[k]=n
   rows.append((t,k,n,body,start))
  source.close()
 recent={};pending={};counts=Counter()
 with db:
  for t,k,n,body,start in sorted(rows):
   if body=='[]':
    for key in list(pending):
     if key[0]==k or key[1]==k:pending.pop(key,None)
    for key in list(recent):
     if key[0]==k:recent.pop(key,None)
    continue
   other='Marathon' if k=='Maxline' else 'Maxline'
   visible=set()
   for e in json.loads(body):
    z=extract(t,e)
    if not z:continue
    i,b,fair,pm,ts,pt=z
    visible.add(i);recent[k,i]=(ts,fair)
    if k not in ('Maxline','Marathon'):continue
    for src in ('Polymarket',other,'Stake','Shuffle'):
     st,ref=(pt,pm) if src=='Polymarket' else recent.get((src,i),(0,None))
     key=(k,src,i)
     if not ref or set(ref)!=set(b) or (src!= 'Polymarket' and not 0<=t-st<=5):
      pending.pop(key,None);continue
     if n>start:counts[k,src]+=1
     edge,x=max((ref[x]-1/b[x],x) for x in b)
     if edge<.02:
      pending.pop(key,None);continue
     prev=pending.get(key)
     if not prev or prev[1]!=x or t-prev[0]>12:
      pending[key]=(t,x,ts,st);continue
     if t-prev[0]>=3 and ts>prev[2] and st>prev[3] and n>start:
      y=next(v for v in b if v!=x)
      db.execute('insert or ignore into trials values(?,?,?,?,?,?,?,?,?)',(k,src,i,x,y,t,b[x],ref[x],edge))
   for key in list(pending):
    if key[0]==k and key[2] not in visible:del pending[key]
    elif key[1]==k and key[2] not in visible:del pending[key]
   for key in list(recent):
    if key[0]==k and key[1] not in visible:del recent[key]
  for k,n in ends.items():db.execute('insert or replace into cursors_v2 values(?,?)',(k,n))
  for (k,src),n in counts.items():db.execute('insert into samples values(?,?,?,?) on conflict(site,src) do update set n=n+excluded.n,t=excluded.t',(k,src,time.time(),n))
def settle(db):
 p=sqlite3.connect('file:poly.db?mode=ro',uri=True)
 for i,x,y in list(db.execute('select id,side,other from trials left join outcomes using(id) where win is null group by id')):
  keys=list(p.execute('select distinct market from tokens where event=? and period=?',i.rsplit(':',1)))
  if len(keys)!=1:continue
  market=keys[0][0]
  try:
   state,w=check(get('https://gamma-api.polymarket.com/markets/'+market),market,[x,y])
   if w:
    with db:db.execute('insert or ignore into outcomes values(?,?,?)',(i,w,time.time()))
  except Exception as e:print('VLOOKUP',type(e).__name__)
 p.close()
if __name__=='__main__':
 db=sqlite3.connect('valuepaper.db',timeout=10)
 db.execute('pragma journal_mode=WAL')
 while True:
  scan(db)
  print('VTEST',list(db.execute('select site,src,n from samples')),list(db.execute('select site,src,count(*),count(win),sum(case when win is null then null when win=side then odd-1 else -1 end) from trials left join outcomes using(id) group by site,src')),flush=True)
  settle(db)
  data=replay(list(db.execute(SQL)))
  for k,m in data.items():print('VBANK',k,json.dumps({a:b for a,b in m.items() if a!='history'}),flush=True)
  time.sleep(90)

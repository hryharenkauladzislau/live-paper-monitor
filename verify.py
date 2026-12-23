import re,unicodedata,json
from decimal import Decimal as D
def norm(x):
 s=''.join(c for c in unicodedata.normalize('NFKD',x.casefold()) if not unicodedata.combining(c))
 if s.count(',')==1:
  last,first=s.split(',')
  s=first.strip()+' '+last.strip()
 s=re.sub('[^0-9a-zа-я]+','',s.replace('ø','o').replace('ß','ss'))
 return s.replace('natusvincere','navi')
def compatible(sport,url,slug):
 if sport!='esports':return True
 codes={'counter-strike-2':'cs2','dota-2':'dota2','valorant':'val','league-of-legends':'lol','rainbow-six-siege':'r6siege'}
 game=url.split('/event/')[-1].split('/')[0]
 return game not in codes or slug.startswith(codes[game]+'-')
def setup(db):
 db.executescript('''
 create table if not exists bothbooks(id text,mode text,t real,body text,primary key(id,mode));
 create table if not exists verified(id text,mode text,side text,first real,confirmed real,stake real,other real,fee real,pnet real,bnet real,primary key(id,mode));
 create table if not exists pending(id text,mode text,side text,first real,b real,stake real,other real,fee real,pnet real,bnet real,levels text,rate real,primary key(id,mode));
 create table if not exists decisions(ts real,id text,mode text,reason text);
 create view if not exists strict_summary as
 with outcome as (select id,max(winner) winner from pairs group by id),
 base as (select v.*,date(first,'unixepoch','+3 hours') day,substr(id,1,instr(id,':')-1) event,
 case when winner is null then null when winner=side then pnet else bnet end pnl
 from verified v left join outcome using(id))
 select day,mode,count(distinct event),count(*),count(pnl),round(sum(pnl),4),
 round(100*sum(pnl)/sum(case when pnl is not null then stake+other+fee end),3),
 round(min(min(pnet,bnet)),4) from base group by day,mode;
 ''')
def show(db):
 for x in db.execute('select * from strict_summary'):print('STRICT day mode matches markets settled net roi min',*x,flush=True)
 print('CHECKS',list(db.execute('select reason,count(*) from decisions group by reason')),flush=True)
def verify(db,poly,events,t,rates):
 from marathon import signals,stamp
 fresh={}
 for e in events:
  for i,s,o,p,b,lp,lb,tp,tb in signals(e,t):
   row=poly.execute('select body,ts from depth where id=? and side=?',(i,s)).fetchone()
   if row and 0<=t-row[1]<=15 and rates.get(i)!=None:
    fresh[i,s]=(b,json.loads(row[0]),min(row[1],stamp(tb)))
 for i,mode,s,start,b,u,v,tax,x,y,body,r in list(db.execute('select * from pending')):
  if t-start<3:continue
  reason='no_second_quote'
  if t-start>12:reason='gap'
  elif (i,s) in fresh:
   current,levels,ts=fresh[i,s]
   if ts<=start:reason='unchanged_snapshot'
   elif current<b or rates[i]!=r:reason='terms_changed'
   else:
    available=dict(levels)
    reason='confirmed' if all(available.get(p,0)>=q for p,q in json.loads(body)) else 'insufficient_depth'
   if reason=='unchanged_snapshot' and t-start<8:continue
  if reason=='confirmed':
   db.execute('insert or ignore into bothbooks values(?,?,?,?)',(i,mode,t,json.dumps(levels)))
   db.execute('insert or ignore into verified values(?,?,?,?,?,?,?,?,?,?)',(i,mode,s,start,t,u,v,tax,x,y))
  db.execute('insert into decisions values(?,?,?,?)',(t,i,mode,reason))
  db.execute('delete from pending where id=? and mode=?',(i,mode))
 for i,mode,s,b,u,v,tax,x,y in db.execute("""select id,mode,side,b,u,v,fee,poly_net,book_net from filtered f where active and source='live' and not exists(select 1 from verified a where a.id=f.id and a.mode=f.mode) and not exists(select 1 from pending a where a.id=f.id and a.mode=f.mode)"""):
  if (i,s) not in fresh:continue
  cur,levels,ts=fresh[i,s]
  if b>cur or not levels:continue
  # Only test the entry snapshot. Never assume a previous size is still available.
  first=db.execute("select max(t) from filtered where id=? and mode=? and side=? and active and source='live'",(i,mode,s)).fetchone()[0]
  if first!=t:continue
  if mode=='dynamic':
   rec=db.execute('select book,shares from fills where id=? and side=? and t=?',(i,s,t)).fetchone()
   if not rec:continue
   levels=json.loads(rec[0]);left=D(str(rec[1]))
  else:left=D(str(u))/D(str(levels[0][0]))
  required=[]
  for price,n in levels:
   q=min(left,D(str(n)));required.append((price,float(q)));left-=q
   if left<=0:break
  if left>D('0.0000001'):continue
  db.execute('insert or ignore into pending values(?,?,?,?,?,?,?,?,?,?,?,?)',(i,mode,s,t,b,u,v,tax,x,y,json.dumps(required),rates[i]))
